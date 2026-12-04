"""Extrae los registros públicos de RM y TAC de O'Higgins desde la copia FEN Chile."""

import argparse
import csv
import json
import re
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--origen",
        type=Path,
        default=BASE / "01_fuentes_originales/mercado/fenchile_informe_equipo.html",
    )
    parser.add_argument(
        "--destino",
        type=Path,
        default=BASE / "02_datos_filtrados/equipo_publico_ohiggins.csv",
    )
    args = parser.parse_args()
    source = args.origen.read_text(encoding="utf-8")
    payload = re.search(r"window\.DATOS\s*=\s*({.+?})\s*;", source)
    if payload is None:
        raise SystemExit("El HTML no contiene el catastro publicado en window.DATOS")

    document = json.loads(payload[1])
    rows = [
        {**equipment, "fecha_publicacion_derivado": document["generado"]}
        for equipment in document["equipos"]
        if equipment["region"] == "O'Higgins"
        and equipment["equipo"].startswith(("Resonador ", "Tomografo "))
    ]
    if not rows:
        raise SystemExit("La publicación no devolvió registros RM/TAC para O’Higgins")

    with args.destino.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
