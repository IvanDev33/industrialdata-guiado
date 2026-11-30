import csv
import json
from pathlib import Path

DATA = Path("/data")

# Máquinas del catálogo
catalog = json.loads((DATA / "catalog.json").read_text(encoding="utf-8"))
catalogo = {m["machine_id"] for m in catalog["machines"]}

# Máquinas de la telemetría (una línea JSON por observación)
telemetria = set()
ilegibles = 0
with open(DATA / "raw/telemetry_001.jsonl", encoding="utf-8") as f:
    for linea in f:
        try:
            telemetria.add(json.loads(linea).get("machine_id"))
        except json.JSONDecodeError:
            ilegibles += 1

# Máquinas de producción y mantenimiento (CSV)
def maquinas_csv(nombre):
    with open(DATA / "raw" / nombre, encoding="utf-8", newline="") as f:
        return {fila["machine_id"] for fila in csv.DictReader(f)}

produccion = maquinas_csv("production.csv")
mantenimiento = maquinas_csv("maintenance.csv")

fuentes = {
    "catalogo": catalogo,
    "telemetria": telemetria,
    "produccion": produccion,
    "mantenimiento": mantenimiento,
}

for nombre, conjunto in fuentes.items():
    print(f"{nombre}: {sorted(conjunto, key=str)}")

print("\nLineas ilegibles en telemetria:", ilegibles)
print("\nIntersección de las cuatro fuentes:", sorted(set.intersection(*fuentes.values()), key=str))

print("\nHuérfanas (están en la fuente pero no en el catálogo):")
for nombre in ("telemetria", "produccion", "mantenimiento"):
    print(f"  {nombre}: {sorted(fuentes[nombre] - catalogo, key=str)}")

print("\nSin datos (están en el catálogo pero no en la fuente):")
for nombre in ("telemetria", "produccion", "mantenimiento"):
    print(f"  {nombre}: {sorted(catalogo - fuentes[nombre], key=str)}")