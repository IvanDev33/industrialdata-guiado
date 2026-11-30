"""Pruebas propias de A1, A2 y A5. Los resultados esperados están calculados a mano."""
from datetime import timedelta

import pytest

from industrialdata import alumno as a
from industrialdata.common import timestamp

pytestmark = pytest.mark.alumno


def sample():
    sensor = dict(machine_id='M01', variable='temperature', unit='°C',
                  expected_period_s=60, physical_min=-40, physical_max=200)
    catalog = dict(start='2026-01-01T00:00:00Z', end='2026-01-01T01:00:00Z')
    row = dict(event_id='e1', machine_id='M01', variable='temperature', unit='°C',
               timestamp_utc='2026-01-01T00:10:00Z',
               ingested_at_utc='2026-01-01T00:11:00Z', value=50)
    return row, sensor, catalog


# ---------------------------------------------------------------- A1
def test_A1_fecha_sin_zona_se_rechaza():
    """Detecta: aceptar una fecha sin zona horaria, que podría interpretarse mal."""
    row, s, c = sample()
    with pytest.raises(ValueError, match='timezone_required'):
        a.normalizar(row | {'timestamp_utc': '2026-01-01T00:10:00'}, s, c)


def test_A1_limites_fisicos_son_inclusivos():
    """Detecta: usar < en lugar de <= en el rango físico (-40 y 200 son válidos)."""
    row, s, c = sample()
    assert a.normalizar(row | {'value': 200}, s, c)['value'] == 200
    assert a.normalizar(row | {'value': -40}, s, c)['value'] == -40
    with pytest.raises(ValueError, match='physical_range'):
        a.normalizar(row | {'value': 200.5}, s, c)
    with pytest.raises(ValueError, match='physical_range'):
        a.normalizar(row | {'value': -40.5}, s, c)


def test_A1_recepcion_tardia_no_se_rechaza():
    """Detecta: limitar ingested_at_utc al periodo observado y perder datos tardíos."""
    row, s, c = sample()
    out = a.normalizar(row | {'ingested_at_utc': '2026-01-05T08:00:00+02:00'}, s, c)
    assert out['ingested_at_utc'] == '2026-01-05T06:00:00Z'


def test_A1_ventana_del_catalogo_incluye_extremos():
    """Detecta: excluir el punto final (necesario para integrar energía) o dejar pasar fuera de ventana."""
    row, s, c = sample()
    assert a.normalizar(row | {'timestamp_utc': '2026-01-01T00:00:00Z'}, s, c)
    assert a.normalizar(row | {'timestamp_utc': '2026-01-01T01:00:00Z'}, s, c)
    with pytest.raises(ValueError, match='outside_window'):
        a.normalizar(row | {'timestamp_utc': '2026-01-01T01:01:00Z'}, s, c)


# ---------------------------------------------------------------- A2
def test_A2_mismo_contenido_distinto_event_id_es_duplicado():
    """Detecta: deduplicar por event_id o por recepción en vez de por contenido de negocio."""
    row, _, _ = sample()
    previous = row | {'event_id': 'otro', 'ingested_at_utc': '2026-01-01T09:00:00Z', 'value': 50.0}
    assert a.clasificar(row, previous) == 'duplicate'


def test_A2_valor_distinto_es_conflicto():
    """Detecta: tratar como duplicado (y perder) una medición contradictoria."""
    row, _, _ = sample()
    with pytest.raises(ValueError, match='conflicting_value'):
        a.clasificar(row | {'value': 51}, row)


def test_A2_unidad_distinta_es_conflicto():
    """Detecta: comparar solo el valor y no la unidad."""
    row, _, _ = sample()
    with pytest.raises(ValueError, match='conflicting_value'):
        a.clasificar(row | {'unit': 'K'}, row)


# ---------------------------------------------------------------- A5
START = timestamp('2026-01-01T00:00:00Z')


def t(minutes, seconds=0):
    return START + timedelta(minutes=minutes, seconds=seconds)


def test_A5_dos_kw_media_hora_son_un_kwh():
    """P07. Detecta: errores de unidades (kW·s sin dividir entre 3600) o de extremos."""
    times = [t(i) for i in range(31)]
    assert a.energia(times, [2] * 31, t(0), t(30)) == pytest.approx((1.0, 1800))


def test_A5_hueco_largo_no_se_rellena():
    """Detecta: rellenar un hueco de 8 min con el último valor, o extrapolar tras la última muestra."""
    times = [t(0), t(1), t(2), t(10), t(11)]
    assert a.energia(times, [6] * 5, t(0), t(12)) == pytest.approx((0.3, 180))


def test_A5_usa_la_potencia_de_la_izquierda():
    """Detecta: usar la media de los dos extremos o el valor derecho de cada tramo."""
    times = [t(0), t(1), t(2)]
    # tramo 1: 2 kW x 60 s; tramo 2: 4 kW x 60 s -> (120 + 240) / 3600 = 0,1 kWh
    assert a.energia(times, [2, 4, 6], t(0), t(2)) == pytest.approx((0.1, 120))


def test_A5_segmento_que_cruza_el_limite_horario_se_reparte():
    """Detecta: contar el tramo entero en una sola hora o duplicarlo en las dos."""
    times = [t(59, 30), t(60, 30)]            # tramo de 60 s: 30 s antes y 30 s después de las 01:00
    antes = a.energia(times, [6, 6], t(0), t(60))
    despues = a.energia(times, [6, 6], t(60), t(120))
    assert antes == pytest.approx((0.05, 30))   # 6 kW x 30 s / 3600
    assert despues == pytest.approx((0.05, 30))
    assert antes[0] + despues[0] == pytest.approx(0.1)   # total conservado: 6 kW x 60 s / 3600