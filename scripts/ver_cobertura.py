import json
from pathlib import Path

import pandas as pd

DATA = Path("/data")
SENSOR = "M01_temperature"

ejecuciones = []
for carpeta in (DATA / "snapshots").iterdir():
    informe = carpeta / "report.json"
    if informe.exists():
        r = json.loads(informe.read_text(encoding="utf-8"))
        ejecuciones.append((r["finished_at"], carpeta))

print(f"Cobertura de {SENSOR} en cada ejecución (de la más antigua a la más reciente):\n")
for fin, carpeta in sorted(ejecuciones):
    calidad = pd.read_parquet(carpeta / "gold/quality.parquet")
    fila = calidad[calidad.sensor_id == SENSOR].iloc[0]
    print(
        f"{carpeta.name[:8]}  "
        f"esperadas={fila.expected}  presentes={fila.present}  "
        f"faltan={fila.missing}  cobertura={fila.coverage:.5f}"
    )