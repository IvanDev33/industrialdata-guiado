
"""TU TRABAJO. Los contratos completos y ejemplos están en docs/GUIA.md.
No importes soluciones externas ni leas escenarios_esperados.json desde el detector.
Las funciones deben trabajar con los argumentos recibidos, sin valores fijos de la demo.
"""

import math
from numbers import Real

from .common import timestamp, iso



def normalizar(row, sensor, catalog):
    """A1. Devuelve una COPIA validada y con fechas UTC, o lanza ValueError.
    Comprueba máquina/variable/unidad contra sensor; fechas con zona; ventana
    inclusiva del catálogo; valor numérico finito (no bool), rango FÍSICO y rejilla.
    Una superación del rango operativo se conserva. No modifiques row.
    """

    # Trabajamos sobre una copia para no modificar la fila original.
    resultado = row.copy()

    # 1. Comprobar que máquina, variable y unidad coinciden con el sensor.
    if row["machine_id"] != sensor["machine_id"]:
        raise ValueError("invalid_machine_id")

    if row["variable"] != sensor["variable"]:
        raise ValueError("invalid_variable")

    if row["unit"] != sensor["unit"]:
        raise ValueError("invalid_unit")

    # 2. Normalizar las fechas a UTC.
    # timestamp() comprueba que la fecha sea válida y tenga zona horaria.
    # iso() devuelve su representación normalizada.
    fecha = timestamp(row["timestamp_utc"])
    resultado["timestamp_utc"] = iso(fecha)

    # La fecha de recepción puede ser posterior al periodo observado.
    if "ingested_at_utc" in row and row["ingested_at_utc"] is not None:
        fecha_ingesta = timestamp(row["ingested_at_utc"])
        resultado["ingested_at_utc"] = iso(fecha_ingesta)

    # 3. Comprobar que la observación está dentro de la ventana del catálogo.
    inicio = timestamp(catalog["start"])
    fin = timestamp(catalog["end"])

    if fecha < inicio or fecha > fin:
        raise ValueError("outside_window")

    # 4. Comprobar que value es un número y no un booleano.
    valor = row["value"]

    if isinstance(valor, bool) or not isinstance(valor, Real):
        raise ValueError("numeric_value_required")

    valor = float(valor)

    # 5. Comprobar que el valor es finito y está dentro del rango físico.
    # Los límites físicos pertenecen al sensor, no al catálogo.
    minimo = sensor["physical_min"]
    maximo = sensor["physical_max"]

    if (
        not math.isfinite(valor)
        or valor < minimo
        or valor > maximo
    ):
        raise ValueError("physical_range")

    resultado["value"] = valor

    # 6. Comprobar que la observación está alineada con la rejilla temporal.
    periodo = sensor["expected_period_s"]

    segundos = (fecha - inicio).total_seconds()

    # Se utiliza una tolerancia pequeña para evitar errores de precisión
    # al trabajar con fechas y segundos representados como números flotantes.
    resto = segundos % periodo

    if not (
        math.isclose(resto, 0, abs_tol=1e-6)
        or math.isclose(resto, periodo, abs_tol=1e-6)
    ):
        raise ValueError("off_grid")

    return resultado



def clasificar(row, previous, event_collision=False):
    """A2. Devuelve 'new' o 'duplicate'; conflicto -> ValueError.
    event_collision -> event_id_collision. Si previous existe, comparar
    machine_id, variable, unit y value; diferencia -> conflicting_value.
    Mismo contenido de negocio = duplicado aunque cambien event_id o recepción.
    """

    # 1. Una colisión del identificador de evento siempre es un error.
    if event_collision:
        raise ValueError("event_id_collision")

    # 2. Si no existe una observación anterior, es una observación nueva.
    if previous is None:
        return "new"

    # 3. Comparar los campos que determinan el contenido de negocio.
    campos = ("machine_id", "variable", "unit", "value")

    for campo in campos:
        if row[campo] != previous[campo]:
            raise ValueError("conflicting_value")

    # 4. Si coinciden los campos de negocio, es un duplicado.
    # No importa que cambien event_id o ingested_at_utc.
    return "duplicate"


def superaciones(values, limit):
    """A3. Lista de bool: valor estrictamente mayor que limit.
    La agrupación temporal, 5/3 muestras y corte de huecos ya están proporcionados.
    """

    # Una igualdad con el límite no se considera superación.
    return [valor > limit for valor in values]


def estados(known_zero, values, planned, idle_kw):
    """A4. Dict con listas bool: idle_consumption, planned_stop, unplanned_stop.
    known_zero implica producción conocida y cero unidades (correctas+rechazadas).
    Consumo improductivo: cero producción y potencia > umbral.
    Parada: cero producción y potencia <= umbral; dividir según planned.
    No afirmar parada/consumo improductivo cuando producción es desconocida.
    """

    idle_consumption = []
    planned_stop = []
    unplanned_stop = []

    # Recorrer las muestras aplicando las condiciones de producción y potencia.
    for cero_conocido, valor, mantenimiento in zip(
        known_zero, values, planned
    ):

        # Si no conocemos la producción, no podemos clasificar el estado.
        if not cero_conocido:
            idle_consumption.append(False)
            planned_stop.append(False)
            unplanned_stop.append(False)
            continue

        # Producción conocida y cero unidades:
        # potencia superior al umbral -> consumo improductivo.
        if valor > idle_kw:
            idle_consumption.append(True)
            planned_stop.append(False)
            unplanned_stop.append(False)

        # Potencia igual o inferior al umbral -> parada.
        else:
            idle_consumption.append(False)

            # La parada se clasifica según exista mantenimiento programado.
            if mantenimiento:
                planned_stop.append(True)
                unplanned_stop.append(False)
            else:
                planned_stop.append(False)
                unplanned_stop.append(True)

    return {
        "idle_consumption": idle_consumption,
        "planned_stop": planned_stop,
        "unplanned_stop": unplanned_stop
    }


def energia(times, values, start, end, cadence=60):
    """A5. Devuelve (kWh, segundos cubiertos) para [start,end).
    Fechas ordenadas con zona. Retención del valor izquierdo entre muestras.
    Solo huecos positivos <= 1.5*cadence; recortar al periodo; no extrapolar.
    """

    # Normalizar las fechas del periodo que queremos integrar.
    inicio = timestamp(start)
    fin = timestamp(end)

    if fin <= inicio:
        return 0.0, 0.0

    # Emparejar fechas y valores y ordenarlos cronológicamente.
    muestras = sorted(
        zip(times, values),
        key=lambda muestra: timestamp(muestra[0])
    )

    energia_kwh = 0.0
    segundos_cubiertos = 0.0

    # Es necesario disponer de dos muestras para calcular un intervalo.
    for i in range(len(muestras) - 1):

        fecha_izquierda = timestamp(muestras[i][0])
        fecha_derecha = timestamp(muestras[i + 1][0])

        potencia = muestras[i][1]

        # Duración real entre las dos muestras consecutivas.
        duracion = (fecha_derecha - fecha_izquierda).total_seconds()

        # Ignorar intervalos negativos, nulos o con huecos demasiado grandes.
        if duracion <= 0 or duracion > 1.5 * cadence:
            continue

        # Recortar el segmento al periodo [start, end).
        segmento_inicio = max(fecha_izquierda, inicio)
        segmento_fin = min(fecha_derecha, fin)

        segundos = (segmento_fin - segmento_inicio).total_seconds()

        # Si el segmento no intersecta el periodo, no se integra.
        if segundos <= 0:
            continue

        # Potencia expresada en kW y duración en horas.
        energia_kwh += potencia * (segundos / 3600)

        # Acumular únicamente el tiempo realmente cubierto.
        segundos_cubiertos += segundos

    return energia_kwh, segundos_cubiertos


def intensidad(kwh, units_ok, energy_coverage, production_coverage, crossing):
    """A6. kWh/pieza correcta o None si no es evaluable.
    Requiere cobertura energética >= .95, producción >= .999999,
    ausencia de intervalos cruzados y units_ok > 0. No inventar ceros.
    """

    # 1. Comprobar que existe producción correcta.
    if units_ok is None or units_ok <= 0:
        return None

    # 2. Comprobar que las coberturas cumplen los requisitos.
    if energy_coverage is None or energy_coverage < 0.95:
        return None

    if production_coverage is None or production_coverage < 0.999999:
        return None

    # 3. No calcular el indicador si existen intervalos cruzados.
    if crossing:
        return None

    # 4. Comprobar que la energía es válida.
    if kwh is None or not math.isfinite(kwh) or kwh < 0:
        return None

    # 5. Calcular el consumo energético por pieza correcta.
    return kwh / units_ok
