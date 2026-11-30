# Modelo y contrato de datos · H1–H2

Estado: completo por Iván Burgos.
Código propio: scripts/explorar_fuentes.py, ver_rechazos.py, ver_reconciliacion.py y ver_cobertura.py.

## Preguntas del responsable de planta

1. **¿Qué máquinas presentan anomalías?** Útil para decidir qué revisar primero. Datos: telemetría de temperatura y vibración, y los límites operativos del catálogo.
2. **¿Cuándo se producen las paradas y cuáles son planificadas?** Útil para separar paradas previstas de imprevistas. Datos: potencia, producción y mantenimiento.
3. **¿Qué equipos consumen más energía por unidad correcta?** Útil para comparar eficiencia entre máquinas. Datos: potencia (energía en kWh) y unidades correctas de producción.
4. **¿Qué conclusiones están limitadas por datos incompletos?** Útil para saber hasta dónde fiarse de cada resultado. Datos: cobertura por sensor, rechazos, duplicados y conflictos.

## Modelo

### Diagrama entidad–relación

```mermaid
erDiagram
    MACHINES ||--o{ SENSORS : "tiene"
    SENSORS ||--o{ TELEMETRY : "mide"
    MACHINES ||--o{ PRODUCTION : "fabrica"
    MACHINES ||--o{ MAINTENANCE : "recibe"

    MACHINES {
        text machine_id PK
        text machine_type
        text location
    }
    SENSORS {
        text sensor_id PK
        text machine_id FK
        text variable
        text unit
        int expected_period_s
        float operational_min
        float operational_max
        float physical_min
        float physical_max
    }
    TELEMETRY {
        text event_id
        text sensor_id FK
        text machine_id
        text timestamp_utc
        text variable
        float value
        text unit
        text ingested_at_utc
    }
    PRODUCTION {
        text production_id PK
        text machine_id FK
        text start_utc
        text end_utc
        text product_id
        int units_ok
        int units_rejected
    }
    MAINTENANCE {
        text maintenance_id PK
        text machine_id FK
        text start_utc
        text end_utc
        bool planned
        text intervention_type
    }
```

- `MACHINES` y `SENSORS` están en PostgreSQL. `TELEMETRY`, `PRODUCTION` y `MAINTENANCE` son ficheros (JSONL y CSV), que luego se convierten en Parquet.
- Cardinalidades: una máquina tiene muchos sensores, muchas producciones y muchas intervenciones; un sensor tiene muchas observaciones.
- La clave de una observación no es `event_id`, sino la pareja `sensor_id + timestamp_utc`. Una máquina nunca se usa sola como clave.
- `machine_id` en telemetría es redundante con el sensor: A1 comprueba que coincidan.
- Producción y telemetría se relacionan por **intervalo temporal** [inicio, fin), no por una clave. Como el código rechaza solapes de producción por máquina, cada observación cae como mucho en un intervalo y el join no multiplica filas.

### Relación máquina–sensor

- Una máquina tiene varios sensores (3 en los motores, 4 en bombas y compresores). Un sensor pertenece a una sola máquina: `sensors.machine_id` es clave foránea de `machines`.
- Cardinalidad: máquina 1 — N sensor.
- Sensor → máquina **es una función**: cada sensor da una única máquina.
- Máquina → sensor **no es una función**: una máquina tiene varios sensores.
- La restricción `UNIQUE(machine_id, variable)` hace que, dentro de una máquina, cada variable la mida un solo sensor. Por eso la pareja (máquina, variable) identifica un sensor.
- Los motores no tienen sensor de presión: el catálogo define qué variables tiene cada equipo.

### Máquinas presentes en cada fuente

| Fuente | Máquinas |
|---|---|
| Catálogo (PostgreSQL) | M01–M06 |
| Telemetría (JSONL) | M01–M06 y M999 |
| Producción (CSV) | M01–M06 |
| Mantenimiento (CSV) | M05, M06 |

- **Intersección de las cuatro fuentes:** M05 y M06.
- **Huérfana:** M999 aparece en la telemetría y no existe en el catálogo. La fila (línea 31696 de `telemetry_001.jsonl`) se rechaza con motivo `invalid_machine_id` y queda en cuarentena con su archivo, línea y hash; no entra en Silver.
- **Sin datos de mantenimiento:** M01–M04. La ausencia de registros de mantenimiento significa que no hay intervenciones registradas, no que esas máquinas no se hayan parado.
- **Línea ilegible:** la línea 31697 no es JSON válido. Cuenta como entrada y se registra como rechazo con su motivo, en lugar de perderse.
- **Otros rechazos de la carga:** un conflicto (`conflicting_value`, línea 31693), una fecha inválida (31694) y una unidad desconocida (31695). Total: 5 rechazos.
- Script usado: `scripts/explorar_fuentes.py` (código propio).

## Diccionario

| Fuente / tabla | Campo | Tipo | Unidad / zona | Obligatorio | Restricciones | Procedencia |
|---|---|---|---|---|---|---|
| Telemetría (JSONL) | event_id | texto | – | sí | identidad del evento; dos claves distintas no pueden compartirlo | telemetry_001.jsonl (simulador) |
| Telemetría | sensor_id | texto | – | sí | debe existir en la tabla sensors | idem |
| Telemetría | machine_id | texto | – | sí | debe coincidir con la máquina del sensor | idem |
| Telemetría | timestamp_utc | fecha-hora ISO 8601 | UTC (termina en Z) | sí | con zona horaria; alineada a la rejilla de 60 s | idem |
| Telemetría | variable | texto | – | sí | temperature, vibration, power o pressure; coincide con la del sensor | idem |
| Telemetría | value | número | °C, mm/s, kW o bar según la variable | sí | finito y dentro del rango físico del sensor | idem |
| Telemetría | unit | texto | – | sí | igual a la unidad del sensor | idem |
| Telemetría | ingested_at_utc | fecha-hora ISO 8601 | UTC | sí | puede ser posterior al instante observado (datos tardíos) | idem |
| Producción (CSV) | production_id | texto | – | sí | identifica cada intervalo de producción | production.csv (simulador) |
| Producción | machine_id | texto | – | sí | debe existir en la tabla machines | idem |
| Producción | start_utc, end_utc | fecha-hora ISO 8601 | UTC | sí | intervalo semiabierto [inicio, fin); inicio < fin; dentro de la ventana del catálogo; sin solapes por máquina | idem |
| Producción | product_id | texto | – | sí | producto fabricado | idem |
| Producción | units_ok, units_rejected | entero | unidades | sí | no negativos | idem |
| Mantenimiento (CSV) | maintenance_id | texto | – | sí | identifica cada intervención | maintenance.csv (simulador) |
| Mantenimiento | machine_id | texto | – | sí | debe existir en la tabla machines | idem |
| Mantenimiento | start_utc, end_utc | fecha-hora ISO 8601 | UTC | start sí, end no | si end_utc está vacío (intervención abierta), el código lo cierra con el fin del catálogo | idem |
| Mantenimiento | planned | booleano (true/false) | – | sí | cualquier otro valor se rechaza | idem |
| Mantenimiento | intervention_type | texto | – | sí | tipo de intervención | idem |

## Contratos por resolver

**Formatos y versión.** Telemetría en JSON Lines, producción y mantenimiento en CSV, y catálogo en PostgreSQL (con una copia `catalog.json`). La versión de esquema y la del catálogo son 1.0. El generador escribe `manifest.json` con semilla (42), número de máquinas (6), minutos (1440), inicio y fin, y para cada fichero su SHA256 y número de líneas. Con la misma semilla sale el mismo contenido; si el contenido difiriera, el generador se niega a sobrescribir.

**Identidad.** `event_id` identifica el evento. La observación se identifica por `sensor_id + timestamp_utc`. Mismo contenido de negocio (máquina, variable, unidad y valor) = duplicado, aunque cambie el `event_id` o la hora de recepción. Mismo `sensor_id + timestamp_utc` con otro valor = conflicto: se rechaza y se conserva la primera observación aceptada. Un `event_id` reutilizado con otra clave se rechaza como `event_id_collision`.

**Tiempo.** Todo en UTC con zona explícita. Los intervalos de producción y mantenimiento son semiabiertos [inicio, fin). Un mantenimiento sin `end_utc` (abierto) se cierra con el fin del catálogo. La cadencia esperada es de 60 s para todos los sensores.

**Huérfanos y totales.** En telemetría, una máquina o sensor inexistente se rechaza y va a cuarentena con archivo, línea, hash y motivo. En producción y mantenimiento es distinto: una máquina desconocida, un identificador repetido, un intervalo inválido, unidades negativas o `planned` inválido **abortan la carga entera**, y no se publica nada parcial. El control de totales es `entradas = nuevas + duplicadas + rechazadas`.

**Inválidos, anomalías y desconocidos.** Un dato inválido (fecha ilegible, unidad desconocida, valor fuera del rango físico, fuera de la rejilla) va a cuarentena. Una anomalía plausible, como 90 °C con máximo operativo 80, se conserva: no es un error de datos. La ausencia de datos no se rellena con cero: una producción desconocida no es una producción cero, y un hueco largo de telemetría genera un episodio de falta de datos, no una parada.

**Publicación y fallo.** Cada ejecución escribe su resultado en `snapshots/<run_id>/`. Solo al terminar todo correctamente se cambia `current.json` de forma atómica (`os.replace`). Si algo falla, se registra la ejecución como fallida y el puntero anterior se conserva. El panel lee `current.json`, así que nunca ve una ejecución a medias.

**Lotes tardíos.** Un fichero nuevo `telemetry_*.jsonl` se procesa contra lo ya aceptado: lo nuevo entra, lo ya conocido es duplicado. Los agregados y la cobertura se recalculan (ver P06).

## Indicadores

| Indicador | Unidad | Granularidad | Fórmula razonada | Datos necesarios | Cuándo no es evaluable | Prueba asociada |
|---|---|---|---|---|---|---|
| Cobertura por sensor | fracción (0–1) | sensor, sobre todo el periodo | marcas distintas presentes / marcas esperadas en la rejilla de 60 s. Una anomalía válida cuenta como presente; un registro rechazado no. No se usan las filas recibidas, porque los duplicados inflarían el resultado | telemetría validada, catálogo (cadencia, inicio y fin) | no aplica: siempre hay marcas esperadas | `test_quality_counts`, y `ver_cobertura.py` (P06) |
| Duplicados, rechazos y conflictos | número y % | carga (lote) | cada categoría / entradas del lote. Categorías excluyentes: nuevas + duplicadas + rechazadas = entradas. Un conflicto cuenta como rechazo | ficheros de telemetría, estado anterior | no aplica | `test_quality_counts`, `ver_reconciliacion.py` |
| Energía | kWh | máquina y hora | suma de potencia de la muestra izquierda × segundos del tramo / 3600, solo en tramos de hasta 1,5 cadencias (90 s) y recortados a [inicio, fin). Se acompaña de la cobertura energética = segundos cubiertos / segundos de la hora | potencia (kW) y su cadencia | con cobertura baja se muestra el kWh parcial con su cobertura; los huecos mayores de 90 s no se rellenan | `test_A5_constant_and_gap`, `test_constant_power_and_gap` |
| Energía por pieza (intensidad) | kWh / unidad correcta | máquina y hora | kWh / unidades correctas de esa hora | energía, cobertura energética, producción y su cobertura | cobertura energética < 0,95; cobertura de producción < 0,999999; intervalo de producción que cruza el límite horario; cero unidades correctas. Se devuelve «no evaluable», nunca 0 | `test_A6_denominators`, `test_zero_and_missing_production` |
| Paradas y consumo improductivo | minutos (duración de episodios) | máquina y regla | un episodio son 10 o más muestras seguidas con producción conocida igual a cero. Potencia > 0,1 kW → `idle_consumption`; potencia ≤ 0,1 kW → parada, `planned_stop` si el mantenimiento programado cubre toda la muestra y `unplanned_stop` si no. Las tres reglas son excluyentes por muestra | potencia, producción, mantenimiento planificado, umbral de reposo (0,1 kW) | producción desconocida: no se clasifica ni como parada ni como consumo improductivo | `test_A4_unknown_is_not_stop`, `test_expected_episodes` |
| Incidencias (episodios) | número y duración (s) | máquina, sensor y regla | una superación aislada no es un episodio: hacen falta 5 muestras seguidas por encima del límite operativo en temperatura y 3 en vibración. La secuencia se corta si el hueco supera 1,5 cadencias. Los huecos de datos (`missing_*`) exigen 10 muestras ausentes seguidas. Severidad: «didáctica» | telemetría validada, límites operativos | no aplica; si faltan datos, es `missing_*`, no una incidencia de proceso | `test_A3_threshold`, `test_expected_episodes` |
| Calidad de producción (tasa de rechazo) | fracción (0–1) | máquina y hora | unidades rechazadas / (correctas + rechazadas) | producción | denominador cero → «no evaluable» | `test_zero_and_missing_production` |

## Reconciliación y repetición de cargas

Cada carga cumple: entradas = nuevas aceptadas + duplicadas + rechazadas. El código lo comprueba con un `assert` en `ingest.py`; lo he verificado con mis datos:

| Ejecución | Entradas | Nuevas | Duplicadas | Rechazadas | Consolidadas | Episodios |
|---|---|---|---|---|---|---|
| Primera carga | 31697 | 31691 | 1 | 5 | 31691 | 6 |
| Segunda carga (mismo fichero) | 31697 | 0 | 31692 | 5 | 31691 | 6 |

- La segunda carga no modifica las observaciones consolidadas (31691) ni los episodios (6): la clave sensor_id + timestamp_utc detecta que ya existían y las clasifica como duplicadas.
- Los rechazos no se cuentan como duplicados ni como nuevos: las categorías son mutuamente excluyentes y cada rechazo conserva archivo, línea, hash y motivo.
- Script usado: `scripts/ver_reconciliacion.py` (código propio).

## Llegada de datos tardíos (P06)

El simulador deja fuera de `telemetry_001.jsonl` la medición de temperatura de M01 del minuto 30 y la entrega después en `telemetry_002.jsonl` (una línea). Al copiarla a `data/raw` y ejecutar el pipeline:

| Ejecución | Entradas | Nuevas | Duplicadas | Rechazadas | Consolidadas |
|---|---|---|---|---|---|
| Antes del lote tardío | 31697 | 0 | 31692 | 5 | 31691 |
| Con el lote tardío | 31698 | 1 | 31692 | 5 | 31692 |

Cobertura de M01_temperature (esperadas 1440): antes 1439 presentes (0,99931); después 1440 (1,00000).

- La observación tardía entra como nueva y no duplica nada: la clave sensor_id + timestamp_utc distingue lo ya aceptado.
- Los episodios se mantienen en 6: un hueco solo se convierte en episodio si son 10 o más muestras seguidas, y aquí faltaba una.
- Scripts usados: `scripts/ver_reconciliacion.py` y `scripts/ver_cobertura.py` (código propio).

## Persistencia (P09)

Comprobación con `scripts/persistence.py`, que captura el hash SHA256 de los ficheros (raw, late, snapshots y punteros) y el contenido de las tablas `machines`, `sensors`, `catalog_settings` y `runs` de PostgreSQL, antes y después de reiniciar.

Qué hice: `persistence.py before`, `docker compose down` (sin `-v`, así que el volumen `pgdata` se conserva), `docker compose up -d --wait db dashboard` y `persistence.py after`.

Resultado (`data/reports/persistence.json`):
- `passed: true`; captura antes 02:42:05 UTC y después 02:42:25 UTC (30-11-2026).
- 31692 observaciones consolidadas y 6 episodios, iguales antes y después.
- 45 ficheros con SHA256 idéntico; 6 máquinas, 22 sensores, 5 ajustes de catálogo y 3 ejecuciones en PostgreSQL.

Limitación: esto prueba que los datos sobreviven a **recrear los contenedores**. No prueba un reinicio de Docker Desktop ni del equipo, que no he hecho. El script solo compara estados.
