import json
from pathlib import Path

DATA = Path("/data")


def mostrar(nombre, r):
    entrada = r["input"]
    nuevas = r["accepted_new"]
    dup = r["duplicates"]
    rech = r["rejected"]
    suma = nuevas + dup + rech
    estado = "OK" if entrada == suma else "NO CUADRA"
    print(f"{nombre}: entradas={entrada} | nuevas={nuevas} + duplicadas={dup} "
          f"+ rechazadas={rech} = {suma} -> {estado}")
    print(f"    consolidadas={r['canonical_rows']} | episodios={r['episodes']}")


puntero = json.loads((DATA / "current.json").read_text(encoding="utf-8"))
ultima = json.loads(
    (DATA / puntero["snapshot"] / "report.json").read_text(encoding="utf-8")
)
print("Última ejecución publicada:", puntero["run_id"][:8])
mostrar("última", ultima)

print("\nTodas las ejecuciones correctas, de la más antigua a la más reciente:")
informes = sorted((DATA / "reports").glob("*.json"), key=lambda p: p.stat().st_mtime)
for p in informes:
    r = json.loads(p.read_text(encoding="utf-8"))
    if isinstance(r, dict) and r.get("status") == "success" and "input" in r:
        mostrar(p.stem[:8], r)