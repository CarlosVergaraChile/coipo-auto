"""Extrae adjudicaciones OCDS e indicadores de espera de PDFs de MINSAL."""
import argparse
import csv
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path
from urllib.request import urlretrieve

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "01_fuentes_originales" / "acceso"
OCDS = "https://apis.mercadopublico.cl/OCDS/data"
REPORTS = "2107-117-LQ25"
REPORTS_V1 = f"https://api.mercadopublico.cl/servicios/v1/publico/licitaciones.json?codigo={REPORTS}"
MIN = "https://www.minsal.cl/wp-content/uploads/2026"
UDD_T3 = "https://gobierno.udd.cl/cips/files/2026/11/lista-de-espera_tercer_trimestre_2026_version26-11.pdf"
GLOSAS = {
    "2025_t4": ("2025-12-31", f"{MIN}/02/Glosa-06-LE-IV-trimestre.pdf"),
    "2026_t1": ("2026-03-31", f"{MIN}/07/Glosa-06-letra-a-b-c-i-j-k-comun-a-la-partida-1er-trimestre-1.pdf"),
    "2026_t2": ("2026-06-30", f"{MIN}/08/Glosa-06-LE-II-trimestre.pdf"),
}
CODES = {
    "2107-195-LE24": ("Santa Cruz", "Resonancia magnética", "lote", "Revocada, antecedente de 2107-17-LE25"),
    "2107-17-LE25": ("Santa Cruz", "Resonancia magnética", "lote", "Convenio ambulatorio No GES, exámenes individuales sin cuantificar"),
    "2107-58-LE26": ("Santa Cruz", "Resonancia magnética", "lote", "Convenio para hospitalizados No GES, exámenes individuales sin cuantificar"),
    "1398-32-LE25": ("Servicio de Salud O’Higgins", "Imagenología sin desglose", "exámenes referenciales", "Desierta"),
    "1398-53-LE25": ("Servicio de Salud O’Higgins", "Imagenología sin desglose", "exámenes referenciales", "La ficha no desagrega la modalidad"),
    "2107-117-LQ25": ("Santa Cruz", "Informes radiológicos", "informes", "Servicio de interpretación a 24 meses; total reconstruido a partir de los cuatro ítems API v1"),
    "2107-108-LP26": ("Santa Cruz", "TAC", "lote", "Mantención Siemens SOMATOM Scope; no es compra de exámenes"),
    "2565-5-LE26": ("Chépica", "Imagenología sin desglose", "lote", "Programa de imágenes diagnósticas"),
    "3039-2-LE24": ("Lolol", "Imagenología sin desglose", "lote", "Programa de imágenes diagnósticas"),
    "3039-2-LE26": ("Lolol", "Mamografía y ecografía", "lote", "300 mamografías, 10 magnificaciones, 100 ecografías mamarias y 35 abdominales"),
    "4142-8-LE25": ("Palmilla", "Mamografía, ecografía y radiografía", "lote", "CLP 6 es monto nominal de portal; las cantidades convocadas sí aparecen en OCDS; valor contractual sin confirmar"),
    "3793-14-LE26": ("Nancagua", "Mamografía y ecografía", "lote", "Programa municipal; volumen no especificado en ítem OCDS"),
    "1624-23-L126": ("Nancagua", "Mamografía y ecografía", "exámenes referenciales", "Programa hospitalario; proyecciones complementarias figuran a CLP 1"),
    "552757-8-LE26": ("Pichilemu", "Mamografía, ecografía y radiografía", "lote", "200 mamografías, 3 magnificaciones, 85 ecografías mamarias, 40 abdominales y 30 radiografías"),
    "3944-3-LE24": ("Peralillo", "Mamografía, ecografía y radiografía", "exámenes referenciales", "Programa APS"),
    "3944-6-LE25": ("Peralillo", "Mamografía, ecografía y radiografía", "exámenes referenciales", "Programa APS"),
    "3944-4-LE26": ("Peralillo", "Mamografía, ecografía y radiografía", "exámenes referenciales", "Programa APS"),
    "4584-8-L125": ("Marchigüe", "Imagenología sin desglose", "lote", "Programa APS 2025"),
    "580075-12-L126": ("Litueche", "Imagenología sin desglose", "lote", "Licitación 2026 desierta"),
    "1743-68-LE24": ("Litueche", "Ecografía y radiografía", "lote", "Programa APS hospitalario 2024"),
    "3718-4-L122": ("Pumanque", "Mamografía, ecografía y radiografía", "exámenes referenciales", "Antecedente histórico 2022"),
    "1213444-7-LE26": ("San Fernando", "Imagenología sin desglose", "exámenes referenciales", "Proceso revocado"),
    "1213444-11-LE26": ("San Fernando", "Mamografía, ecografía y radiografía", "exámenes referenciales", "Segundo llamado, prestaciones en San Fernando"),
    "557639-34-LE26": ("Rancagua", "Ecografía", "exámenes referenciales", "Ecografía abdominal en APS"),
    "557639-9-LP26": ("Rancagua", "Mamografía y ecografía", "exámenes referenciales", "Prestaciones para CESFAM municipales"),
    "557639-19-LQ25": ("Rancagua", "Imagenología y endoscopia", "unidades referenciales mixtas", "El monto total incluye endoscopias; no sumar íntegro como imagenología"),

}
EXTRA = {
    f"api_v1_{REPORTS}.json": REPORTS_V1,
    "udd_cips_espera_2026_t3.pdf": UDD_T3,
    "visor_minsal_respuesta_csv.html": "https://public.tableau.com/views/PortadaLE/PortadaLE.csv",
    "visor_minsal_portada.html": "https://public.tableau.com/views/PortadaLE/PortadaLE?:showVizHome=no",
    "ocds_record_2107-58-LE26.json": f"{OCDS}/record/2107-58-LE26",
    "minsal_tiempos_de_espera.html": "https://www.minsal.cl/eje-tiempos-de-espera/",
    "chilecompra_procesos_ocds.html": "https://datos-abiertos.chilecompra.cl/descargas/procesos-ocds",
    "espejo_2107-117-LQ25.html": "https://static.todolicitaciones.cl/licitacion/2107-117-LQ25",
}
MIRROR = "https://www.todolicitaciones.cl/licitacion"
MIRRORS = {
    "1398-32-LE25": "examenes-de-imagenologia",
    "1398-53-LE25": "examenes-de-imagenologia",
    "2107-195-LE24": "convenio-de-suministro-por-compra-de-resonancias-magneticas-de-caracter-ambulatorio-sin-anestesia",
    "2107-17-LE25": "convenio-de-suministro-por-compra-de-resonancias-magneticas-de-caracter-ambulatorio-a-pacienets-no-ges",
    "2107-58-LE26": "convenio-de-suministro-por-compra-de-prestaciones-ambulatorias-de-resonancias-magneticas-para-pacientes-hospitalizados-no-ges",
}
SOURCES = {
    **{f"glosa06_{key}.pdf": url for key, (_, url) in GLOSAS.items()},
    **{f"ocds_{kind}_{code}.json": f"{OCDS}/{kind}/{code}" for code in CODES for kind in ("tender", "award")},
    **{f"espejo_{code}.html": f"{MIRROR}/{code}/{slug}" for code, slug in MIRRORS.items()},
    **EXTRA,
}


def write_csv(path, records):
    with (ROOT / path).open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)


def load_ocds(kind, code):
    with (RAW / f"ocds_{kind}_{code}.json").open(encoding="utf-8") as file:
        return json.load(file)


def reports_award():
    with (RAW / f"api_v1_{REPORTS}.json").open(encoding="utf-8") as file:
        detail, = json.load(file)["Listado"]
    awarded = [item for item in detail["Items"]["Listado"] if item.get("Adjudicacion")]
    total = sum(item["Adjudicacion"]["Cantidad"] * item["Adjudicacion"]["MontoUnitario"] for item in awarded)
    suppliers = sorted({item["Adjudicacion"]["NombreProveedor"] for item in awarded})
    return {
        "date": detail["Fechas"]["FechaAdjudicacion"], "value": {"amount": total},
        "suppliers": [{"name": supplier} for supplier in suppliers],
        "items": [{
            "id": str(item["Correlativo"]),
            "description": item["Descripcion"],
            "quantity": item["Adjudicacion"]["Cantidad"],
            "unit": {"value": {"amount": item["Adjudicacion"]["MontoUnitario"]}},
        } for item in awarded],
    }


def extract_purchases():
    purchases, items = [], []
    for code, (territory, modality, unit, note) in CODES.items():
        tender_releases = load_ocds("tender", code)["releases"]
        tender = tender_releases[-1]["tender"]
        first_date = tender_releases[0]["date"][:10]
        award_document = load_ocds("award", code)
        awards = [award for release in award_document.get("releases", []) for award in release["awards"]]
        assert len(awards) <= 1, f"{code} requiere revisar múltiples adjudicaciones"
        award = reports_award() if code == REPORTS else next(iter(awards), {})
        award_url = REPORTS_V1 if code == REPORTS else f"{OCDS}/award/{code}"
        value = award.get("value") or {}
        tender_items = tender.get("items") or []
        buyer = tender["procuringEntity"]["name"].split(" | ", 1)[0]
        purchases.append({
            "licitacion": code, "territorio_comprador": territory, "comprador": buyer,
            "prestacion": modality, "titulo": tender["title"], "fecha_primer_release": first_date,
            "estado_ocds": award.get("statusDetails") or tender.get("statusDetails") or tender["status"],
            "fecha_adjudicacion": (award.get("date") or "")[:10] if value else "",
            "proveedor": " | ".join(s["name"] for s in (award.get("suppliers") or [])),
            "cantidad_unidades_convocadas": sum(i["quantity"] for i in tender_items) if tender_items else None,
            "tipo_unidad": unit, "monto_adjudicado_portal_clp": value.get("amount"),
            "monto_contractual_interpretable": "sí" if value and code != "4142-8-LE25" else "no",
            "nota": note, "url_convocatoria": f"{OCDS}/tender/{code}", "url_adjudicacion": award_url,
        })
        requested_quantity = {item["id"]: item["quantity"] for item in tender_items}
        if code == REPORTS:
            requested_quantity = {str(index): item["quantity"] for index, item in enumerate(tender_items, 1)}
        for item in award.get("items") or []:
            item_price = item.get("unit", {}).get("value", {})
            items.append({
                "licitacion": code, "territorio_comprador": territory, "prestacion": modality,
                "id_item": item["id"], "descripcion": " ".join(item["description"].split()),
                "cantidad_convocada_portal": requested_quantity.get(item["id"]),
                "cantidad_adjudicada_portal": item["quantity"], "tipo_unidad": unit,
                "monto_unitario_portal_clp": item_price.get("amount"), "url_adjudicacion": award_url,
            })
    write_csv("02_datos_filtrados/compras_externas.csv", purchases)
    write_csv("02_datos_filtrados/compras_externas_items.csv", items)


def extract_referrals():
    rows = []
    for code in ("2107-195-LE24", "2107-58-LE26"):
        tender = load_ocds("tender", code)["releases"][-1]["tender"]
        evidence = tender["description"].casefold()
        assert "derivados a otros recintos asistenciales" in evidence
        rows.append({
            "licitacion": code, "establecimiento_origen": "Hospital de Santa Cruz",
            "prestacion": "Resonancia magnética", "evidencia_derivacion": "Confirmada en justificación del comprador",
            "establecimiento_destino": "", "cantidad_derivada": "", "dias_espera_rm": "",
            "url": f"{OCDS}/tender/{code}",
        })
    write_csv("02_datos_filtrados/derivaciones_evidencia.csv", rows)


def extract_waiting():
    rows = []
    pattern = re.compile(r"^\s*O.Higgins\s+([\d.]+)\s+([\d.]+)\s+(\d,\d+)\s+(\d+)\s+(\d+)\s*$", re.MULTILINE | re.IGNORECASE)
    for key, (date, url) in GLOSAS.items():
        pdf = RAW / f"glosa06_{key}.pdf"
        text = subprocess.check_output(["pdftotext", "-layout", str(pdf), "-"], text=True)
        for table, group in ((12, "Consulta nueva de especialidad"), (18, "Intervención quirúrgica")):
            pages = [(page_number, page) for page_number, page in enumerate(text.split("\f"), 1)
                     if re.search(fr"Tabla\s+{table}\.", page, re.IGNORECASE) and pattern.search(page)]
            assert len(pages) == 1, (key, table, len(pages))
            page_number, page = pages[0]
            records, people, _, mean, median = pattern.search(page).groups()
            rows.append({
                "fecha_corte": date, "servicio": "O’Higgins", "grupo_no_ges": group,
                "registros": int(records.replace(".", "")), "personas": int(people.replace(".", "")),
                "promedio_dias": int(mean), "mediana_dias": int(median),
                "tabla": table, "pagina_pdf": page_number, "url": f"{url}#page={page_number}",
            })
    write_csv("03_estadisticas/espera_no_ges_contexto_regional.csv", rows)


def extract_waiting_t3():
    pdf = RAW / "udd_cips_espera_2026_t3.pdf"
    text = subprocess.check_output(["pdftotext", "-layout", str(pdf), "-"], text=True)
    row_pattern = re.compile(r"^Servicio de Salud O.Higgins\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)$", re.MULTILINE)
    page_number, match = next((page_number, match)
                              for page_number, page in enumerate(text.split("\f"), 1)
                              if (match := row_pattern.search(page)))
    iq, cne, iq_rate, cne_rate = (int(value.replace(".", "")) for value in match.groups())
    rows = []
    for group, total, rate in (("Consulta nueva de especialidad", cne, cne_rate), ("Intervención quirúrgica", iq, iq_rate)):
        rows.append({
            "periodo": "2026-T3", "servicio": "O’Higgins", "grupo_no_ges": group,
            "cantidad_informada": total, "tasa_100000_fuente": rate,
            "fuente": "CIPS-UDD, a partir del Visor Ciudadano MINSAL", "pagina_pdf": page_number,
            "url": f"{UDD_T3}#page={page_number}",
        })
    write_csv("03_estadisticas/espera_no_ges_2026_t3_fuente_secundaria.csv", rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--descargar-faltantes", action="store_true")
    parser.add_argument("--fecha-descarga", default="2026-12-04", help="Fecha del lote de archivos originales")
    args = parser.parse_args()
    if args.descargar_faltantes:
        RAW.mkdir(parents=True, exist_ok=True)
        for filename, url in SOURCES.items():
            path = RAW / filename
            if not path.exists():
                if url == REPORTS_V1:
                    ticket = os.environ.get("MERCADO_PUBLICO_TICKET")
                    if not ticket:
                        parser.error("Define MERCADO_PUBLICO_TICKET para descargar el respaldo de la API v1")
                    url = f"{url}&ticket={ticket}"
                urlretrieve(url, path)
    extract_purchases()
    extract_referrals()
    extract_waiting()
    extract_waiting_t3()
    write_csv("06_evidencias/fuentes_acceso.csv", [
        {"archivo": str(path.relative_to(ROOT)), "url": url, "fecha_descarga": args.fecha_descarga,
         "cobertura": path.stem, "bytes": path.stat().st_size,
         "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
         "acceso": {"ocds_award_2107-117-LQ25.json": "Error API 500 en cuerpo de respuesta",
                   "visor_minsal_respuesta_csv.html": "Respondió página HTML de verificación"}.get(filename, "descargado")}
        for filename, url in SOURCES.items() if (path := RAW / filename).exists()
    ])


if __name__ == "__main__":
    main()
