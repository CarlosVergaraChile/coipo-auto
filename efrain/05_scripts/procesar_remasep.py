"""Extract observed private imaging counts from DEIS REMSAS/REMASEP ZIPs.

Run from any directory: python efrain/05_scripts/procesar_remasep.py.
The default input snapshot is documented in 06_evidencias/fuentes_remasep.csv.
"""
import csv
import json
import re
import unicodedata
from collections import Counter, defaultdict
from io import TextIOWrapper
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "01_fuentes_originales" / "remasep"
DATA = ROOT / "02_datos_filtrados"
EVIDENCE = ROOT / "06_evidencias"
TERRITORIES = {
    "primaria": ("Santa Cruz", "Nancagua", "Chépica", "Palmilla", "Peralillo", "Lolol"),
    "ampliada_adicional": ("Pumanque", "Marchigüe", "Pichilemu", "Litueche"),
    "polo": ("San Fernando", "Rancagua"),
}
CODES = {
    "012461": ("resonancia_magnetica", "Resonancia magnética"),
    "012458": ("tomografia_computarizada", "Tomografía axial computarizada"),
    "030001": ("ecografia", "Ultrasonografía total"),
    "030014": ("mamografia", "Mamografía bilateral"),
    "030015": ("mamografia", "Mamografía unilateral"),
    "012456": ("radiografia", "Radiológicos simples, excluidas mamografías"),
    "012457": ("radiografia", "Radiológicos complejos según REMASEP"),
}
FIELDS = (
    "anio", "mes", "codigo_establecimiento", "establecimiento", "comuna",
    "territorio", "modalidad", "codigo_prestacion", "prestacion", "cantidad",
    "sector", "fuente", "clase_dato",
)


def canonical(text):
    return "".join(
        c for c in unicodedata.normalize("NFKD", text.casefold().strip())
        if not unicodedata.combining(c)
    )


def establishments():
    areas = {
        canonical(town): (town, area)
        for area, towns in TERRITORIES.items() for town in towns
    }
    result = {}
    with (RAW / "establecimientos_20261201.csv").open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f, delimiter=";"):
            code = row["EstablecimientoCodigo"]
            town = areas.get(canonical(row["ComunaGlosa"]))
            region = row["RegionCodigo"].lstrip("0")
            result[code] = (row["EstablecimientoGlosa"], town if region == "6" else None)
    return result


def extract(archive, facilities, audit, unmatched, radiology):
    year = int(re.search(r"(20\d{2})\.zip$", archive.name)[1])
    year_audit = audit[year]
    chosen = {}
    with ZipFile(archive) as zip_file:
        member = next(name for name in zip_file.namelist() if name.lower().endswith(".csv"))
        with TextIOWrapper(zip_file.open(member), encoding="utf-8-sig", newline="") as source:
            reader = csv.DictReader(source, delimiter=";")
            for row in reader:
                code = row["CodigoPrestacion"]
                if code not in CODES or row["IdSeremi"].lstrip("0") != "6":
                    continue
                year_audit["filas_codigos_objetivo_seremi_6"] += 1
                facility_code = row["IdEstablecimiento"]
                if facility_code not in facilities:
                    unmatched[(year, facility_code, code)] += 1
                    continue
                if facilities[facility_code][1] is None:
                    continue
                if row["Col01"] in ("", None):
                    year_audit["filas_col01_vacia"] += 1
                    continue
                quantity = int(row["Col01"])
                row_year = int(row["Ano"])
                month = int(row["Mes"])
                if row_year != year or month not in range(1, 13) or quantity < 0:
                    raise ValueError(f"Fila fuera del dominio esperado: {archive.name} {row}")
                key = (month, facility_code, code)
                if key in chosen:
                    prior_quantity = chosen[key]
                    if prior_quantity != quantity:
                        raise ValueError(f"Duplicado con Col01 divergente: {year} {key}")
                    year_audit["duplicados_col01_identicos"] += 1
                chosen[key] = quantity
    for (month, facility_code, code), quantity in sorted(chosen.items()):
        modality, label = CODES[code]
        source_code = code
        kind = "observado"
        if code == "012456":
            name, (town, area) = facilities[facility_code]
            radiology.append((year, month, facility_code, name, town, area,
                              "radiologicos_simples_incluye_mamografia", code,
                              "Radiológicos simples, incluye mamografías",
                              quantity, "privado", member, "observado"))
            mammos = [chosen.get((month, facility_code, m)) for m in ("030014", "030015")]
            if any(value is None for value in mammos):
                year_audit["rx_simples_sin_desglose_mamografia"] += 1
                continue
            if sum(mammos) > quantity:
                year_audit["discordancia_mamografias_superiores_a_radiologicos_simples"] += 1
                continue
            quantity -= sum(mammos)
            source_code = "012456-030014-030015"
            kind = "derivado_de_observados"
        name, (town, area) = facilities[facility_code]
        year_audit["filas_exportadas"] += 1
        yield (year, month, facility_code, name, town, area, modality,
               source_code, label, quantity, "privado", member, kind)


def main():
    facilities = establishments()
    audit = defaultdict(Counter)
    unmatched = Counter()
    radiology = []
    archives = sorted(RAW.glob("private_*.zip"), key=lambda p: p.stem[-4:])
    if not archives:
        raise FileNotFoundError(f"Sin archivos de producción en {RAW}")
    with (DATA / "produccion_privada_remasep.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(FIELDS)
        for archive in archives:
            writer.writerows(extract(archive, facilities, audit, unmatched, radiology))
    with (DATA / "remasep_radiologicos_simples_inclusivos.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(FIELDS)
        writer.writerows(radiology)
    with (EVIDENCE / "remasep_codigos_sin_cruce.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(("anio", "codigo_establecimiento", "codigo_prestacion", "filas"))
        writer.writerows((*key, count) for key, count in sorted(unmatched.items()))
    (EVIDENCE / "remasep_validacion.json").write_text(
        json.dumps(audit, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
