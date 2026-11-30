import json
from pathlib import Path

import pyarrow.parquet as pq
from fastavro import reader

DATA = Path("/data")
puntero = json.loads((DATA / "current.json").read_text(encoding="utf-8"))
gold = DATA / puntero["snapshot"] / "gold"

avro = gold / "episodes.avro"
parquet = gold / "episodes.parquet"

with avro.open("rb") as f:
    lector = reader(f)
    esquema = lector.writer_schema
    registros = list(lector)

print("AVRO: esquema guardado dentro del propio fichero")
for campo in esquema["fields"]:
    print(f"  {campo['name']}: {campo['type']}")
print(f"  registros: {len(registros)} | bytes: {avro.stat().st_size}")

tabla = pq.read_table(parquet)
print("\nPARQUET: esquema")
for campo in tabla.schema:
    print(f"  {campo.name}: {campo.type}")
print(f"  filas: {tabla.num_rows} | bytes: {parquet.stat().st_size}")

print("\nPrimer registro leído de Avro:")
print(registros[0])