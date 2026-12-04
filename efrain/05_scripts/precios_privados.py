"""Extraer el arancel particular RM de IntegraMédica Rancagua desde su PDF."""
import csv
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
PDF = ROOT / "01_fuentes_originales/precios_privados/integramedica_rancagua_2026.pdf"
OUTPUT = ROOT / "03_estadisticas/precios_privados_rm_2026.csv"
URL = "https://www.integramedica.cl/integramedica/site/docs/20180212/20180212164438/arancel_particular_2026_ira.pdf"
LINE = re.compile(r"^\s*IRA\s+(405\d{3})\s+(\d{6})\s+([^\n$]*?)\s*\$([\d.]+)", re.M)
LABELS = {
    "405009": "Resonancia magnética de tórax",
    "405011": "Resonancia magnética de pelvis",
}


def main():
    document = subprocess.check_output(["pdftotext", "-layout", str(PDF), "-"], text=True)
    rows = []
    for page_number, page in enumerate(document.split("\f"), start=1):
        for match in LINE.finditer(page):
            fonasa, internal, label, amount = match.groups()
            rows.append((2026, "IntegraMédica", "Rancagua", fonasa.zfill(7),
                         internal, LABELS.get(fonasa, label.strip()),
                         int(amount.replace(".", "")), page_number, URL))
    by_code = {row[3]: row[6] for row in rows}
    if len(rows) != 29 or len(by_code) != len(rows) or by_code.get("0405013") != 481_825:
        raise ValueError("Cambió la cobertura o el formato del PDF")
    with OUTPUT.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(("anio", "prestador", "comuna", "codigo_fonasa", "codigo_interno",
                         "prestacion", "arancel_particular_clp", "pagina_pdf", "url"))
        writer.writerows(rows)


if __name__ == "__main__":
    main()
