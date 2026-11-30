import json
from collections import Counter
from pathlib import Path

DATA = Path("/data")

puntero = json.loads((DATA / "current.json").read_text(encoding="utf-8"))
snapshot = DATA / puntero["snapshot"]
rechazos = json.loads(
    (snapshot / "quarantine/rejections.json").read_text(encoding="utf-8")
)

print("Ejecución:", puntero["run_id"])
print("Total de rechazos:", len(rechazos))

print("\nPor motivo:")
for motivo, n in Counter(r["reason"] for r in rechazos).most_common():
    print(f"  {motivo}: {n}")

print("\nDetalle (máximo 10):")
for r in rechazos[:10]:
    print(f"- {r['source_file']}, línea {r['source_line']} -> {r['reason']}")
    print("   ", r["raw"][:150])