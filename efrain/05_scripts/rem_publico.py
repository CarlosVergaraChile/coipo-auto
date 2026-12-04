"""Procesa los ZIP oficiales REM y los diccionarios incluidos en cada edición."""
import argparse
import hashlib
import io
import itertools
import json
import unicodedata
import urllib.request
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from zipfile import ZipFile

import pandas as pd
from openpyxl import load_workbook


ROOT = Path(__file__).resolve().parents[1]
ORIGINAL = ROOT / "01_fuentes_originales" / "deis"
FILTRADO = ROOT / "02_datos_filtrados"
ESTADISTICAS = ROOT / "03_estadisticas"
EVIDENCIAS = ROOT / "06_evidencias"
COMUNAS = {
    6301: ("San Fernando", "Polo"),
    6302: ("Chépica", "Primaria"),
    6304: ("Lolol", "Primaria"),
    6305: ("Nancagua", "Primaria"),
    6306: ("Palmilla", "Primaria"),
    6307: ("Peralillo", "Primaria"),
    6310: ("Santa Cruz", "Primaria"),
    6101: ("Rancagua", "Polo"),
    6201: ("Pichilemu", "Ampliada"),
    6203: ("Litueche", "Ampliada"),
    6204: ("Marchigüe", "Ampliada"),
    6309: ("Pumanque", "Ampliada"),
}
BASE = "https://repositoriodeis.minsal.cl/"
DOCS = BASE + "ContenidoSitioWeb2020/"
SOURCES = {
    **{f"SERIE_REM_{y}.zip": BASE + f"DatosAbiertos/REM/SERIE_REM_{y}.zip" for y in range(2024, 2027)},
    "establecimientos25.xlsx": DOCS + "Establecimientos/Base%20de%20Establecimientos%202025.xlsx",
    "establecimientos_20261201.csv": "https://datos.gob.cl/dataset/3bf4cf7c-f638-4735-9a01-f65faae4beca/resource/2c44d782-3365-44e3-aefb-2c8b8363a1bc/download/establecimientos_20261201.csv",
    "rem_manual26.pdf": DOCS + "REM/2026/SERIE/Manual%20Series%20REM%202026%20SERIE%20A%20BS%20BM%20DV1.2.pdf",
    "remasep_manual26.pdf": DOCS + "REMASEP/2026/MANUAL%20REMASEP%202026%20V1.0.pdf",
    "SA_25.xlsm": DOCS + "REM/2025/SERIE/SA_25_V1.5.xlsm",
    "SA_26.xlsm": DOCS + "REM/2026/SERIE/SA_26_V1.2.xlsm",
    "SBS_25.xlsm": DOCS + "REM/2025/SERIE/SBS_25_V1.3.xlsm",
    "SBS_26.xlsm": DOCS + "REM/2026/SERIE/SBS_26_V1.3.xlsm",
    "REMASEP_24.xlsm": DOCS + "REMASEP/2024/REMASEP%202024%20V1.2.xlsm",
    "REMASEP_25.xlsm": DOCS + "REMASEP/2025/DICCIONARIO%20REMASEP%202025_V1.0.xlsm",
    "REMASEP_26.xlsm": DOCS + "REMASEP/2026/DICCIONARIO%20DATOS%20REMASEP%202026_V1.0.xlsm",
}
B17 = {
    "17011001": "Radiológicos simples", "17011002": "Radiológicos complejos",
    "17011003": "Tomografía computarizada", "17011004": "Ecografía",
    "17011005": "Ecografía", "17181000": "Ecografía",
    "17019999": "Resonancia magnética",
}
A29 = {
    "29000007": ("Mamografía", "solicitadas"), "29000008": ("Mamografía", "informadas"),
    "29000014": ("Ecografía", "solicitadas"), "29000015": ("Ecografía", "informadas"),
    "29000017": ("Ecografía", "solicitadas"), "29000018": ("Ecografía", "informadas"),
    "29101170": ("Ecografía", "solicitadas"), "29101180": ("Ecografía", "informadas"),
    "29000049": ("Radiografía", "solicitadas"), "29000050": ("Radiografía", "realizadas"),
    "29000030": ("Radiografía", "solicitadas"), "29000031": ("Radiografía", "informadas"),
}
A30 = {
    "30000058": "Ecografía", "30000065": "Radiografía", "30000066": "Radiografía dental",
    "30000067": "Tomografía computarizada", "30000068": "Resonancia magnética",
    "30000069": "Ecografía", "30000070": "Mamografía",
}
A30AR = {"30100180": "Tomografía computarizada", "32101717": "Resonancia magnética", "30100190": "Mamografía"}
DATA_COLUMNS = [
    "anio", "mes", "codigo_comuna", "comuna", "zona", "codigo_establecimiento",
    "establecimiento", "tipo_sistema", "serie", "hoja", "seccion", "codigo_rem",
    "codigo_arancel", "prestacion", "modalidad", "indicador", "columna_rem", "valor",
]


def normalize(value):
    return "".join(c for c in unicodedata.normalize("NFKD", str(value).strip().upper())
                   if not unicodedata.combining(c))


def download(item):
    name, url = item
    path = ORIGINAL / name
    partial = path.with_suffix(path.suffix + ".part")
    with urllib.request.urlopen(url, timeout=60) as response, partial.open("wb") as file:
        while block := response.read(1024 * 1024):
            file.write(block)
    if path.suffix in {".zip", ".xlsx", ".xlsm"}:
        with ZipFile(partial) as archive:
            if not archive.namelist():
                raise ValueError(f"Archivo comprimido vacío: {name}")
    partial.replace(path)


def source_manifest():
    records = []
    for name, url in SOURCES.items():
        path = ORIGINAL / name
        if not path.exists():
            continue
        with path.open("rb") as file:
            digest = hashlib.file_digest(file, "sha256").hexdigest()
        timestamp = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat()
        records.append({
            "archivo": str(path.relative_to(ROOT)), "url_exacta": url,
            "fecha_descarga_utc": timestamp, "bytes": path.stat().st_size, "sha256": digest,
            "cobertura_edicion": name.removeprefix("SERIE_REM_").removesuffix(".zip"),
        })
    pd.DataFrame(records).to_csv(EVIDENCIAS / "fuentes_deis_rem.csv", index=False)


def dictionary(archive, year, series, supplemental=False):
    token = {"BS": "SBS", "BM": "SBM", "A": "SA_"}[series]
    name = next(n for n in archive.namelist() if token in n and n.endswith(".xlsm"))
    workbook = load_workbook(io.BytesIO(archive.read(name)), data_only=True, read_only=True)
    rules = {}

    def add(ws, row_number, code, arancel, label, modality, section, measures):
        if code in rules:
            raise ValueError(f"Código duplicado {year} {series} {code}")
        code_index = 3 if ws in {"B", "B17", "BM18A", "A29"} else 2
        row = sheet_rows[ws][row_number - 1]
        columns = [f"COL{col:02}" for cols in measures.values() for col in cols]
        if not set(columns).issubset(set(row[code_index:])):
            raise ValueError(f"El diccionario no contiene todas las columnas {year} {ws} {code}: {columns}")
        rules[code] = (ws, section, str(arancel or ""), " ".join(label.split()), modality, measures, name, row_number)

    sheets = {"BS": ("B", "B17"), "BM": ("BM18A",), "A": ("A29", "A30", "A30AR")}[series]
    if supplemental:
        sheets = ("A07", "A09")
    sheet_rows = {ws: list(workbook[ws].values) for ws in sheets}
    if supplemental:
        for i, (code, label, *_) in enumerate(sheet_rows["A07"], 1):
            if str(code) == "09600400":
                add("A07", i, str(code), None, label, "Especialidad Imagenología",
                    "A.1 Atributos de las atenciones de especialidad",
                    {"interconsultas_pertinentes_especialidad": (1,),
                     "interconsultas_pertinentes_desde_APS": (2,),
                     "interconsultas_generadas_en_APS": (30, 31),
                     "contrarreferencias_iniciales": (13,),
                     "contrarreferencias_alta": (16, 17)})
        lo, hi = (146, 154) if year == 2024 else (163, 172)
        for i in range(lo, hi + 1):
            code, label, *_ = sheet_rows["A09"][i - 1]
            if "TOMOGRAFIA" in normalize(label):
                modality = "Tomografía dental cone beam"
            elif "RADIOGRAFIA" in normalize(label):
                modality = "Radiografía dental"
            else:
                modality = "Otros procedimientos maxilofaciales"
            add("A09", i, str(code), None, label, modality,
                "F.1 Imagenología oral y maxilofacial" if year == 2024 else "F.2 Imagenología oral y maxilofacial",
                {"actividad_odontologica_propia": (1,), "compra_odontologica": (43,)})
    elif series == "BS":
        modality = None
        section = None
        for i, row in enumerate(sheet_rows["B"], 1):
            code, arancel, label = row[:3]
            if not code:
                header = normalize(label or arancel)
                if "OTROS EXAMENES DE IMAGENES" in header:
                    break
                if "RADIOLOGICOS SIMPLES" in header:
                    modality, section = "Radiografía", "I.A Radiológicos simples"
                elif "RADIOLOGICOS COMPLEJOS" in header:
                    modality, section = "Radiografía", "I.B Radiológicos complejos"
                elif "TOMOGRAFIA" in header:
                    modality, section = "Tomografía computarizada", "II Tomografía computarizada"
                elif "ULTRASONOGRAFIA" in header:
                    modality, section = "Ecografía", "III Ultrasonografía"
                elif "RESONANCIA MAGNETICA" in header:
                    modality, section = "Resonancia magnética", "IV Resonancia magnética"
            elif modality and label:
                item_modality = "Mamografía" if "MAMOGRAF" in normalize(label) else modality
                add("B", i, str(code), arancel, label, item_modality, section,
                    {"produccion_propia": (1,), "compra_sistema": (32,), "compra_extrasistema": (33,)})
        for i, (code, _, label, *_) in enumerate(sheet_rows["B17"], 1):
            if str(code) in B17:
                add("B17", i, str(code), None, label, B17[str(code)], "I Exámenes de diagnóstico",
                    {"control_resumen_B17": (1,)})
    elif series == "BM":
        for i, row in enumerate(sheet_rows["BM18A"], 1):
            code, arancel, label = row[:3]
            if code and str(arancel).startswith(("0401", "0404")):
                modality = ("Mamografía" if "MAMOGRAF" in normalize(label)
                            else "Ecografía" if str(arancel).startswith("0404") else "Radiografía")
                add("BM18A", i, str(code), arancel, label, modality, "A Exámenes de diagnóstico",
                    {"produccion_propia": (1,), "compra_sin_desglose": (4,)})
    else:
        for ws, selected in [("A29", A29), ("A30", A30), ("A30AR", A30AR)]:
            previous = ""
            for i, row in enumerate(sheet_rows[ws], 1):
                code, title, label = row[:3]
                if ws == "A29" and title and code:
                    previous = str(title)
                if str(code) not in selected:
                    continue
                if ws == "A29":
                    modality, indicator = selected[str(code)]
                    add(ws, i, str(code), None, f"{previous} - {label}", modality,
                        "B Resolutividad diagnóstica APS", {f"APS_{indicator}": (1,)})
                elif ws == "A30":
                    by_age = list(range(1, 7)) + list(range(10, 16)) if year == 2024 else list(range(1, 9)) + list(range(12, 20))
                    add(ws, i, str(code), None, title, selected[str(code)], "C Teleinformes de la red",
                        {"teleinformes_red": tuple(by_age),
                         "teleinformes_compra_sistema": (8, 17) if year == 2024 else (10, 21),
                         "teleinformes_compra_extrasistema": (9, 18) if year == 2024 else (11, 22)})
                else:
                    add(ws, i, str(code), None, title, selected[str(code)], "B Teleinformes Hospital Digital",
                        {"teleinformes_hospital_digital": (1, 2, 3, 4)})
    workbook.close()
    return rules


def process(job):
    year, series, *supplemental = job
    arc = ORIGINAL / f"SERIE_REM_{year}.zip"
    selected_comunas = {str(c).encode(): c for c in COMUNAS}
    coverage = Counter()
    result = []
    raw_keys = set()
    repeated = 0
    with ZipFile(arc) as archive:
        rules = dictionary(archive, year, series, bool(supplemental))
        key_bytes = {k.encode(): k for k in rules}
        filename = next(n for n in archive.namelist() if n.endswith(f"/Serie{series}{year}.csv"))
        with archive.open(filename) as stream:
            header = stream.readline().decode("utf-8-sig").rstrip().split(";")
            assert header[:7] == ["Mes","IdServicio","Ano","IdEstablecimiento","CodigoPrestacion","IdRegion","IdComuna"]
            for line in stream:
                month, _, row_year, establishment, code, region, comarca, values = line.split(b";", 7)
                if comarca not in selected_comunas or region != b"6":
                    continue
                coverage[int(month)] += 1
                if code not in key_bytes:
                    continue
                if int(row_year) != year:
                    raise ValueError(f"Año inesperado en {filename}: {row_year}")
                key = month, establishment, comarca, code
                if key in raw_keys:
                    repeated += 1
                raw_keys.add(key)
                code = key_bytes[code]
                sheet, section, arancel, label, modality, measures, _, _ = rules[code]
                values = values.rstrip().split(b";")
                cid = selected_comunas[comarca]
                comuna, zone = COMUNAS[cid]
                for metric, cols in measures.items():
                    components = [values[col - 1].strip() for col in cols]
                    if not any(components):
                        continue
                    value = sum(int(x) for x in components if x)
                    if value < 0:
                        raise ValueError(f"Conteo negativo {filename} {key}")
                    result.append((year, int(month), cid, comuna, zone, int(establishment),
                                   series, sheet, section, code, arancel, label, modality, metric,
                                   "+".join(f"COL{x:02}" for x in cols), value))
    print(year, series, f"{len(result):,} observaciones", "meses", sorted(coverage), "duplicados", repeated, flush=True)
    rules_table = [{
        "anio": year, "serie": series, "hoja": ws, "seccion": section, "codigo_rem": code,
        "codigo_arancel": arancel, "prestacion": label, "modalidad": modality, "indicador": metric,
        "columna_rem": "+".join(f"COL{n:02}" for n in cols), "diccionario_en_zip": source, "fila_diccionario": row,
    } for code, (ws, section, arancel, label, modality, measures, source, row) in rules.items()
      for metric, cols in measures.items()]
    return result, rules_table, [
        {"anio": year, "serie": series, "mes": month, "filas_fuente_territorio": count}
        for month, count in sorted(coverage.items())
    ], repeated


def load_master():
    fields = {"EstablecimientoCodigo": "codigo_establecimiento",
              "EstablecimientoGlosa": "establecimiento", "TipoSistemaSaludGlosa": "tipo_sistema"}
    current = pd.read_csv(ORIGINAL / "establecimientos_20261201.csv", sep=";", usecols=list(fields))
    historic = pd.read_excel(ORIGINAL / "establecimientos25.xlsx", usecols=list(fields))
    current = current.rename(columns=fields)
    historic = historic.rename(columns=fields)
    return current, historic


def aggregate(data, key):
    return (data.groupby(key, dropna=False, as_index=False)
            .agg(valor=("valor", "sum"), filas_con_valor=("valor", "size")))



def write_validation_outputs(df):
    compare_modalities = ["Ecografía", "Resonancia magnética", "Tomografía computarizada"]
    bs = df.loc[df["serie"].eq("BS") & df["modalidad"].isin(compare_modalities)]
    indicators = ["produccion_propia", "control_resumen_B17"]
    keys = ["anio", "mes", "codigo_establecimiento", "establecimiento", "comuna", "modalidad"]
    reconciliation = (bs.loc[bs["indicador"].isin(indicators)]
                      .groupby(keys + ["indicador"])["valor"].sum().unstack().reset_index())
    both = reconciliation[indicators].notna().all(axis=1)
    different = reconciliation[indicators[0]].ne(reconciliation[indicators[1]])
    reconciliation["verificacion"] = "una_base_sin_registro"
    reconciliation.loc[both & ~different, "verificacion"] = "concuerda"
    reconciliation.loc[both & different, "verificacion"] = "diferencia"
    reconciliation.to_csv(EVIDENCIAS / "rem_bs_reconciliacion_b_b17.csv", index=False)
    unexpected = (~both & reconciliation[indicators].fillna(0).sum(axis=1).gt(0)) | (both & different)
    if unexpected.any():
        raise ValueError("Diferencias entre BS B y B17 en valores positivos.")

    source = df.loc[df["indicador"].isin(["produccion_propia", "compra_sistema",
                                         "compra_extrasistema", "compra_sin_desglose"])]
    group_key = ["anio", "serie", "zona", "comuna", "modalidad", "indicador"]
    summaries = []
    for label, months in [("publicado", source), ("ene_oct", source[source["mes"].le(10)])]:
        summary = (months.groupby(group_key, as_index=False)
                   .agg(valor=("valor", "sum"), meses_con_registro=("mes", "nunique"),
                        establecimientos_con_registro=("codigo_establecimiento", "nunique")))
        summary.insert(0, "ventana", label)
        summaries.append(summary)
    pd.concat(summaries, ignore_index=True).to_csv(ESTADISTICAS / "rem_publico_comunas_series.csv", index=False)

    rm = df.loc[df["serie"].eq("BS") & df["modalidad"].eq("Resonancia magnética")]
    rm_monthly = (rm.groupby(["anio", "mes", "codigo_establecimiento", "indicador"])["valor"]
                  .sum().unstack().reset_index())
    hospitals = {}
    names = df.set_index("codigo_establecimiento")["establecimiento"]
    for name in ["Hospital de Santa Cruz", "Hospital Dr. Franco Ravera Zunino",
                 "Hospital San Juan de Dios de San Fernando"]:
        code = names.loc[names.eq(name)].index.unique().item()
        hospitals[code] = name
    periods = pd.DataFrame(itertools.product((2024, 2025, 2026), range(1, 13), hospitals),
                           columns=["anio", "mes", "codigo_establecimiento"])
    rm_hospitals = periods.merge(rm_monthly, how="left", validate="1:1")
    rm_hospitals.insert(3, "establecimiento", rm_hospitals["codigo_establecimiento"].map(hospitals))
    rm_hospitals["mes_bs_publicado"] = (rm_hospitals["anio"].lt(2026) | rm_hospitals["mes"].le(10))
    rm_hospitals.to_csv(ESTADISTICAS / "rem_rm_hospitales_mes.csv", index=False)
    return {
        "comparaciones_bs_b_b17_con_ambas_fuentes": int(both.sum()),
        "comparaciones_bs_b_b17_discrepancias_positivas": int(unexpected.sum()),
    }

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--descargar", action="store_true", help="Descarga archivos que todavía faltan")
    parser.add_argument("--complementos", action="store_true", help="Extrae derivaciones a especialidad A07 e imagenología dental A09")
    args = parser.parse_args()
    for directory in (ORIGINAL, FILTRADO, ESTADISTICAS, EVIDENCIAS):
        directory.mkdir(parents=True, exist_ok=True)
    if args.descargar:
        missing = [(name, url) for name, url in SOURCES.items() if not (ORIGINAL / name).exists()]
        with ThreadPoolExecutor(max_workers=4) as executor:
            list(executor.map(download, missing))
    jobs = [(year, series) for year in (2026, 2025, 2024) for series in ("BS", "BM", "A")]
    if args.complementos:
        jobs = [(year, "A", True) for year in (2026, 2025, 2024)]
    with ProcessPoolExecutor(max_workers=4) as workers:
        outputs = list(workers.map(process, jobs))
    all_data, all_rules, all_coverage = [], [], []
    for data, rules, coverage, repeated in outputs:
        if repeated:
            raise ValueError(f"Hay {repeated} claves repetidas en el ZIP de {coverage[0]}")
        all_data.extend(data)
        all_rules.extend(rules)
        all_coverage.extend(coverage)

    df = pd.DataFrame(all_data, columns=[c for c in DATA_COLUMNS if c not in {"establecimiento", "tipo_sistema"}])
    current, historic = load_master()
    current, historic = [m.drop_duplicates("codigo_establecimiento") for m in (current, historic)]
    df = df.merge(current, on="codigo_establecimiento", validate="m:1", how="left")
    unmatched = df["establecimiento"].isna()
    for col in ("establecimiento", "tipo_sistema"):
        df.loc[unmatched, col] = df.loc[unmatched, "codigo_establecimiento"].map(historic.set_index("codigo_establecimiento")[col])
    df = df[DATA_COLUMNS].sort_values(DATA_COLUMNS[:6] + ["serie", "codigo_rem", "indicador"])
    if args.complementos:
        df.to_csv(FILTRADO / "rem_publico_especialidad_odontologia.csv", index=False)
        pd.DataFrame(all_rules).to_csv(EVIDENCIAS / "rem_publico_mapa_codigos_complementos.csv", index=False)
        aggregate(df, DATA_COLUMNS[:7] + ["hoja", "modalidad", "indicador"]).to_csv(
            ESTADISTICAS / "rem_publico_especialidad_odontologia_mes.csv", index=False)
        return
    df.to_csv(FILTRADO / "rem_publico_imagenologia_detalle.csv", index=False)
    for modality, name in {"Mamografía": "mamografia", "Radiografía": "radiografia", "Tomografía computarizada": "tac",
                           "Ecografía": "ecografia", "Resonancia magnética": "rm"}.items():
        df.loc[df["modalidad"].eq(modality)].to_csv(FILTRADO / f"rem_publico_{name}.csv", index=False)
    key = DATA_COLUMNS[:7] + ["modalidad", "indicador"]
    monthly = aggregate(df, key)
    annual = aggregate(df, [c for c in key if c != "mes"])
    monthly.to_csv(ESTADISTICAS / "rem_publico_establecimiento_mes.csv", index=False)
    annual.to_csv(ESTADISTICAS / "rem_publico_establecimiento_anio.csv", index=False)
    (df.loc[df["establecimiento"].isna(), ["codigo_establecimiento", "comuna"]]
     .drop_duplicates().to_csv(EVIDENCIAS / "rem_publico_establecimientos_sin_nombre.csv", index=False))
    pd.DataFrame(all_rules).to_csv(EVIDENCIAS / "rem_publico_mapa_codigos.csv", index=False)
    pd.DataFrame(all_coverage).sort_values(["anio", "serie", "mes"]).to_csv(EVIDENCIAS / "rem_publico_cobertura.csv", index=False)
    source_manifest()
    validation = {
        "filas_valor": len(df),
        "filas_cero_explicito": int(df["valor"].eq(0).sum()),
        "filas_sin_nombre_maestro": int(df["establecimiento"].isna().sum()),
        "total_control_reconciliacion_detalle_mensual": int(monthly["valor"].sum()),
        **write_validation_outputs(df),
    }
    assert monthly["valor"].sum() == annual["valor"].sum() == df["valor"].sum()
    (EVIDENCIAS / "rem_publico_validacion.json").write_text(json.dumps(validation, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
