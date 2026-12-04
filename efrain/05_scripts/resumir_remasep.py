"""Read the DEIS annual tables and cross-check the regional REMASEP extraction."""
import csv
from collections import defaultdict
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "01_fuentes_originales" / "remasep"
STATS = ROOT / "03_estadisticas"
COLUMNS = ("sector", "unidad", "anio", "indicador", "cantidad", "archivo", "celda")
BOOKS = {
    "anuario_privado_2016_2020.xlsx": (
        "no_SNSS", "Región de O’Higgins", "Tabla 7",
        {"imagenologia_total": 315, "radiologicos_simples_incluye_mamografia": 316,
         "mamografia_bilateral": 317, "mamografia_unilateral": 318,
         "radiologicos_complejos": 319, "tomografia_computarizada": 320,
         "ecografia": 321, "resonancia_magnetica": 325, "otras_imagenes": 326},
    ),
    "anuario_rem_2020_2024.xlsx": (
        "SNSS", "Servicio de Salud O’Higgins", "Tabla 43",
        {"imagenologia_total": 293, "radiologicos_simples_incluye_mamografia": 294,
         "radiologicos_complejos": 295, "tomografia_computarizada": 296,
         "ecografia": 297, "resonancia_magnetica": 298, "otras_imagenes": 299},
    ),
}


def annual_stats():
    for filename, (sector, place, sheet, indicators) in BOOKS.items():
        book = load_workbook(RAW / filename, read_only=True, data_only=True)
        try:
            bounds = book[sheet].iter_rows(min_row=4, max_row=max(indicators.values()), min_col=4, max_col=8)
            years = tuple(cell.value for cell in next(bounds))
            selected = {row: indicator for indicator, row in indicators.items()}
            for number, cells in enumerate(bounds, start=5):
                if number in selected:
                    for year, cell in zip(years, cells):
                        yield sector, place, year, selected[number], cell.value, filename, f"{sheet}!{cell.coordinate}"
        finally:
            book.close()


def main():
    annual_rows = list(annual_stats())
    with (STATS / "anuarios_deis_ohiggins.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(COLUMNS)
        writer.writerows(annual_rows)
    establishments = defaultdict(lambda: [0, set()])
    totals = defaultdict(int)
    raw = ROOT / "02_datos_filtrados" / "produccion_privada_remasep.csv"
    with raw.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            year, modality, source_code = (row[k] for k in ("anio", "modalidad", "codigo_prestacion"))
            key = tuple(row[k] for k in ("anio", "territorio", "comuna", "codigo_establecimiento",
                                         "establecimiento", "modalidad"))
            quantity = int(row["cantidad"])
            establishments[key][0] += quantity
            establishments[key][1].add(row["mes"])
            if modality == "mamografia":
                modality = "mamografia_bilateral" if source_code == "030014" else "mamografia_unilateral"
            if source_code == "012457":
                modality = "radiologicos_complejos"
            totals[int(year), modality] += quantity
    with (STATS / "remasep_establecimiento_anio.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(("anio", "territorio", "comuna", "codigo_establecimiento", "establecimiento",
                         "modalidad", "cantidad", "meses_con_dato"))
        writer.writerows((*key, value, len(months)) for key, (value, months) in sorted(establishments.items()))
    inclusive = raw.with_name("remasep_radiologicos_simples_inclusivos.csv")
    with inclusive.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            totals[int(row["anio"]), "radiologicos_simples_incluye_mamografia"] += int(row["cantidad"])
    with (STATS / "remasep_contraste_anuario.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(("anio", "indicador", "territorio_estudio", "region_anuario", "diferencia"))
        for sector, _, year, indicator, quantity, _, _ in annual_rows:
            key = (year, indicator)
            if sector == "no_SNSS" and key in totals:
                writer.writerow((year, indicator, totals[key], quantity, totals[key] - quantity))


if __name__ == "__main__":
    main()
