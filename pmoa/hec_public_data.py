"""Hardened public-data recovery & ETL for Hospital El Carmen de Maipu (DEIS 111101).

Strict engineering invariants (COIPO Issue #130):
1. Public-only provenance: strictly separate official public datasets (DEIS/MINSAL/
   datos.gob.cl) from any internal HEC, private portfolio, or synthetic data.
2. No global establishment blocklisting: target selection for 111101 must never
   globally block or poison valid peer establishments such as 109101.
3. Explicit metric separation: never conflate ``camas_dotadas`` vs
   ``camas_disponibles``, ``pabellones_electivos_dotados`` vs
   ``pabellones_electivos_activos``, or ``metas`` vs ``observaciones``.
4. Mandatory TLS verification: always use ``ssl.create_default_context()`` with
   certificate verification and hostname checks enabled.
5. Atomic updates & non-zero failure exit codes: write via temp file +
   ``os.replace`` only when valid target records exist; abort before touching
   any existing output and return exit code 1 or 2 on critical download/parse
   failure or 0 target records.
"""

from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import html as html_lib
from html.parser import HTMLParser
import io
import json
import os
from pathlib import Path
import re
import ssl
import sys
import tempfile
from typing import Any, Callable, Iterable, Mapping, Sequence
import urllib.error
import urllib.parse
import urllib.request

TARGET_ESTABLISHMENT_CODE = "111101"
TARGET_ESTABLISHMENT_NAME_HINT = "El Carmen"
OFFICIAL_CKAN_REM20_URL = (
    "https://datos.gob.cl/api/3/action/package_show?id=indicadores-hospitalarios-rem20"
)
OFFICIAL_CKAN_ESTAB_URL = (
    "https://datos.gob.cl/api/3/action/package_show?id=establecimientos-de-salud-vigentes"
)
OFFICIAL_DEIS_HOME_URL = "https://deis.minsal.cl/"
OFFICIAL_MINSAL_HOME_URL = "https://www.minsal.cl/"

OFFICIAL_DEIS_RESOURCES = (
    {
        "id": "deis_rem20_2024_xlsx",
        "kind": "rem20_xlsx",
        "year": 2024,
        "url": "https://repositoriodeis.minsal.cl/ContenidoSitioWeb2020/REM20/Estadísticas Hospitalarias Año 2024.xlsx",
    },
    {
        "id": "deis_rem20_2025_xlsx",
        "kind": "rem20_xlsx",
        "year": 2025,
        "url": "https://repositoriodeis.minsal.cl/ContenidoSitioWeb2020/REM20/2025/Estadísticas Hospitalarias año 2025-_16042026.xlsx",
    },
    {
        "id": "deis_rem20_2026_xlsx",
        "kind": "rem20_xlsx",
        "year": 2026,
        "url": "https://repositoriodeis.minsal.cl/ContenidoSitioWeb2020/REM20/2026/Estadísticas Hospitalarias Octubre 2026.xlsx",
    },
    {
        "id": "deis_dotacion_camas_snss_xlsx",
        "kind": "camas_dotadas_xlsx",
        "year": "2010-2025",
        "url": "https://repositoriodeis.minsal.cl/ContenidoSitioWeb2020/Estadisticas/DOTACION_CAMAS/Dotación de camas 2010-2025 Establecimientos Pertenecientes al SNSS_01-12-2025.xlsx",
    },
    {
        "id": "deis_serie_rem_2024_zip",
        "kind": "serie_rem_zip",
        "year": 2024,
        "url": "https://repositoriodeis.minsal.cl/DatosAbiertos/REM/SERIE_REM_2024.zip",
    },
    {
        "id": "deis_serie_rem_2025_zip",
        "kind": "serie_rem_zip",
        "year": 2025,
        "url": "https://repositoriodeis.minsal.cl/DatosAbiertos/REM/SERIE_REM_2025.zip",
    },
    {
        "id": "deis_serie_rem_2026_zip",
        "kind": "serie_rem_zip",
        "year": 2026,
        "url": "https://repositoriodeis.minsal.cl/DatosAbiertos/REM/SERIE_REM_2026.zip",
    },
)

DEFAULT_USER_AGENT = "Mozilla/5.0 (compatible; COIPO-HEC-PublicETL/1.0)"
PUBLIC_ALLOWED_DOMAINS = (
    "datos.gob.cl",
    "deis.minsal.cl",
    "repositoriodeis.minsal.cl",
    "www.minsal.cl",
    "minsal.cl",
)
RESERVED_OR_SYNTHETIC_TOKENS = (
    "internal",
    "interno",
    "privado",
    "private",
    "reserved",
    "reservado",
    "synthetic",
    "sintetico",
    "sintético",
    "portfolio",
    "cartera",
    "confidencial",
    "confidential",
)

REM20_REQUIRED_COLUMNS = (
    "PERIODO",
    "MES",
    "CODIGO_ESTABLECIMIENTO",
    "COD_AREA_FUNCIONAL",
    "DIAS_CAMAS_OCUPADAS",
    "DIAS_CAMAS_DISPONIBLES",
    "DIAS_ESTADA",
    "NUMERO_EGRESOS",
)

REM_A21_OR_CODES = {
    "21220100": "cirugia_electiva",
    "21220200": "urgencia",
    "21220600": "indiferenciado",
    "21220700": "obstetrico",
}

REM_A21_SUSPENSION_CODES = {
    "21700701": "paciente",
    "21700702": "administrativas",
    "21700703": "unidad_apoyo_clinico",
    "21700704": "equipo_quirurgico",
    "21700705": "infraestructura",
    "21700706": "emergencias",
    "21700709": "unidad_apoyo_logistico",
    "21800890": "gremiales",
}


class PublicDataError(RuntimeError):
    """Base error for public HEC ETL failures."""


class DownloadFailureError(PublicDataError):
    """Raised when critical public downloads fail."""


class ZeroTargetRecordsError(PublicDataError):
    """Raised when zero records match the target establishment."""


class SchemaValidationError(PublicDataError):
    """Raised when schema or provenance invariants are violated."""


class AtomicWriteAborted(PublicDataError):
    """Raised when atomic write refuses to overwrite a dataset."""


def create_verified_ssl_context() -> ssl.SSLContext:
    """Create a strict default TLS context with certificate & hostname verification."""
    ctx = ssl.create_default_context()
    if ctx.verify_mode != ssl.CERT_REQUIRED or not ctx.check_hostname:
        raise SchemaValidationError("TLS verification must remain strictly enabled")
    return ctx


def encode_url_path(url: str) -> str:
    """Percent-encode non-ASCII characters and spaces in URL paths safely."""
    parts = urllib.parse.urlsplit(url.strip())
    encoded_path = urllib.parse.quote(urllib.parse.unquote(parts.path), safe="/%:")
    return urllib.parse.urlunsplit(
        (parts.scheme, parts.netloc, encoded_path, parts.query, parts.fragment)
    )


def validate_public_provenance(
    source_url_or_label: str,
    provenance_tier: str = "public_official",
    *,
    is_public: bool = True,
    contains_reserved: bool = False,
) -> dict[str, Any]:
    """Validate that a record originates strictly from public non-reserved sources."""
    if provenance_tier != "public_official" or not is_public or contains_reserved:
        raise SchemaValidationError(
            "Reserved, internal, or synthetic provenance is prohibited in public HEC outputs"
        )
    lowered = (source_url_or_label or "").strip().lower()
    if not lowered:
        raise SchemaValidationError("Missing source_url_or_label for public provenance")
    for token in RESERVED_OR_SYNTHETIC_TOKENS:
        if token in lowered:
            raise SchemaValidationError(
                f"Source marker {token!r} is disallowed in public HEC dataset provenance"
            )
    if lowered.startswith(("http://", "https://")):
        host = urllib.parse.urlsplit(lowered).hostname or ""
        if not any(host == d or host.endswith("." + d) for d in PUBLIC_ALLOWED_DOMAINS):
            raise SchemaValidationError(
                f"Untrusted or non-official domain {host!r} for public official source"
            )
    return {
        "tier": "public_official",
        "source": source_url_or_label,
        "is_public": True,
        "reserved_or_synthetic_excluded": True,
    }


def _parse_number(raw: Any) -> float | None:
    if raw is None:
        return None
    text = str(raw).strip()
    if not text:
        return None
    normalized = text.replace(",", ".")
    return float(normalized)


def _parse_int(raw: Any) -> int | None:
    val = _parse_number(raw)
    if val is None:
        return None
    return int(round(val))


def build_rem20_record(
    *,
    periodo: int,
    mes: int,
    codigo_establecimiento: str,
    establecimiento: str,
    cod_sss: str,
    cod_area_funcional: int,
    area_funcional: str,
    dias_camas_ocupadas: int,
    dias_camas_disponibles: int,
    dias_estada: int,
    numero_egresos: int,
    camas_disponibles: float | None,
    camas_dotadas: float | None = None,
    indice_ocupacional: float | None = None,
    promedio_dias_estada: float | None = None,
    source_url: str,
    source_sha256: str = "",
    metas: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Construct a schema-validated REM20 record keeping beds and goals separated."""
    provenance = validate_public_provenance(source_url, "public_official")
    if source_sha256:
        provenance["source_sha256"] = source_sha256
    record = {
        "schema_version": "hec-public-rem20-v1",
        "dataset": "REM20",
        "provenance": provenance,
        "establishment": {
            "codigo_establecimiento": str(codigo_establecimiento).strip(),
            "establecimiento": establecimiento.strip(),
            "cod_sss": str(cod_sss).strip(),
        },
        "period": {"year": int(periodo), "month": int(mes)},
        "area_funcional": {
            "codigo": int(cod_area_funcional),
            "nombre": area_funcional.strip(),
        },
        "camas": {
            "camas_dotadas": camas_dotadas,
            "camas_disponibles": camas_disponibles,
        },
        "observaciones": {
            "dias_camas_ocupadas": int(dias_camas_ocupadas),
            "dias_camas_disponibles": int(dias_camas_disponibles),
            "dias_estada": int(dias_estada),
            "numero_egresos": int(numero_egresos),
            "indice_ocupacional_pct": indice_ocupacional,
            "promedio_dias_estada": promedio_dias_estada,
        },
        "metas": {
            "definidas_en_fuente": bool(metas),
            "valores": dict(metas) if metas else {},
        },
    }
    validate_public_record(record)
    return record


def build_rem_a21_record(
    *,
    periodo: int,
    mes: int,
    codigo_establecimiento: str,
    id_servicio: str,
    codigo_prestacion: str,
    tipo_quirofano: str,
    pabellones_electivos_dotados: float | None,
    pabellones_electivos_habilitados: float | None,
    pabellones_electivos_activos: float | None,
    horas_mensuales_habilitados: float | None = None,
    horas_mensuales_en_trabajo: float | None = None,
    horas_programadas_tabla: float | None = None,
    horas_ocupadas_habil: float | None = None,
    source_url: str,
    source_sha256: str = "",
    metas: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Construct a schema-validated REM A21 OR record keeping dotados vs activos separated."""
    provenance = validate_public_provenance(source_url, "public_official")
    if source_sha256:
        provenance["source_sha256"] = source_sha256
    record = {
        "schema_version": "hec-public-rema21-v1",
        "dataset": "REM_A21",
        "provenance": provenance,
        "establishment": {
            "codigo_establecimiento": str(codigo_establecimiento).strip(),
            "id_servicio": str(id_servicio).strip(),
        },
        "period": {"year": int(periodo), "month": int(mes)},
        "prestacion": {
            "codigo": str(codigo_prestacion).strip(),
            "tipo": tipo_quirofano,
        },
        "pabellones": {
            "pabellones_electivos_dotados": pabellones_electivos_dotados,
            "pabellones_electivos_habilitados": pabellones_electivos_habilitados,
            "pabellones_electivos_activos": pabellones_electivos_activos,
        },
        "observaciones": {
            "horas_mensuales_habilitados": horas_mensuales_habilitados,
            "horas_mensuales_en_trabajo": horas_mensuales_en_trabajo,
            "horas_programadas_tabla": horas_programadas_tabla,
            "horas_ocupadas_habil": horas_ocupadas_habil,
        },
        "metas": {
            "definidas_en_fuente": bool(metas),
            "valores": dict(metas) if metas else {},
        },
    }
    validate_public_record(record)
    return record


def validate_public_record(record: Mapping[str, Any]) -> None:
    """Enforce strict separation of provenance, beds, ORs, and goals vs observations."""
    prov = record.get("provenance")
    if not isinstance(prov, Mapping) or prov.get("tier") != "public_official":
        raise SchemaValidationError("Record provenance.tier must be 'public_official'")
    if prov.get("is_public") is not True or prov.get("reserved_or_synthetic_excluded") is not True:
        raise SchemaValidationError("Record must explicitly exclude reserved/synthetic sources")
    if "observaciones" not in record or "metas" not in record:
        raise SchemaValidationError("Record must separate 'observaciones' and 'metas'")
    if record["observaciones"] is record["metas"]:
        raise SchemaValidationError("'observaciones' and 'metas' cannot alias the same object")

    dataset = record.get("dataset")
    if dataset == "REM20":
        camas = record.get("camas")
        if not isinstance(camas, Mapping) or "camas_dotadas" not in camas or "camas_disponibles" not in camas:
            raise SchemaValidationError("REM20 record must expose separate camas_dotadas and camas_disponibles")
        obs = record["observaciones"]
        if obs["dias_camas_ocupadas"] < 0 or obs["dias_camas_disponibles"] < 0:
            raise SchemaValidationError("REM20 bed days cannot be negative")
    elif dataset == "REM_A21":
        pab = record.get("pabellones")
        if (
            not isinstance(pab, Mapping)
            or "pabellones_electivos_dotados" not in pab
            or "pabellones_electivos_activos" not in pab
        ):
            raise SchemaValidationError(
                "REM_A21 record must expose separate pabellones_electivos_dotados and pabellones_electivos_activos"
            )
    else:
        raise SchemaValidationError(f"Unsupported dataset type: {dataset!r}")


def extract_ckan_resources(payload: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Extract downloadable resource descriptors from a CKAN package_show or package_search JSON."""
    if not payload.get("success"):
        return []
    result = payload.get("result")
    packages: list[Mapping[str, Any]]
    if isinstance(result, Mapping) and isinstance(result.get("results"), list):
        packages = [p for p in result["results"] if isinstance(p, Mapping)]
    elif isinstance(result, Mapping):
        packages = [result]
    else:
        return []

    resources: list[dict[str, Any]] = []
    for pkg in packages:
        pkg_name = str(pkg.get("name") or pkg.get("id") or "")
        for res in pkg.get("resources") or []:
            if not isinstance(res, Mapping):
                continue
            url = str(res.get("url") or "").strip()
            if not url:
                continue
            resources.append(
                {
                    "package": pkg_name,
                    "resource_id": str(res.get("id") or ""),
                    "name": str(res.get("name") or ""),
                    "format": str(res.get("format") or "").strip().lower(),
                    "url": encode_url_path(url),
                    "last_modified": res.get("last_modified"),
                }
            )
    return resources


class _ResourceHTMLParser(HTMLParser):
    """Lightweight HTML parser for anchors and table rows without external dependencies."""

    def __init__(self, base_url: str) -> None:
        super().__init__()
        self.base_url = base_url
        self.links: list[dict[str, str]] = []
        self.tables: list[list[list[str]]] = []
        self._in_a = False
        self._cur_href = ""
        self._cur_a_text: list[str] = []
        self._in_table = False
        self._cur_table: list[list[str]] = []
        self._in_tr = False
        self._cur_row: list[str] = []
        self._in_cell = False
        self._cur_cell: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        t = tag.lower()
        if t == "a" and attr_map.get("href"):
            self._in_a = True
            self._cur_href = urllib.parse.urljoin(self.base_url, attr_map["href"].strip())
            self._cur_a_text = []
        elif t == "table":
            self._in_table = True
            self._cur_table = []
        elif t == "tr" and self._in_table:
            self._in_tr = True
            self._cur_row = []
        elif t in ("td", "th") and self._in_tr:
            self._in_cell = True
            self._cur_cell = []

    def handle_data(self, data: str) -> None:
        if self._in_a:
            self._cur_a_text.append(data)
        if self._in_cell:
            self._cur_cell.append(data)

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t == "a" and self._in_a:
            text = re.sub(r"\s+", " ", "".join(self._cur_a_text)).strip()
            self.links.append({"text": text, "url": encode_url_path(self._cur_href)})
            self._in_a = False
        elif t in ("td", "th") and self._in_cell:
            cell = re.sub(r"\s+", " ", "".join(self._cur_cell)).strip()
            self._cur_row.append(cell)
            self._in_cell = False
        elif t == "tr" and self._in_tr:
            if self._cur_row:
                self._cur_table.append(self._cur_row)
            self._in_tr = False
        elif t == "table" and self._in_table:
            if self._cur_table:
                self.tables.append(self._cur_table)
            self._in_table = False


def extract_html_resources(html_text: str, base_url: str) -> dict[str, Any]:
    """Extract links, HTML tables, and DEIS NinjaTables AJAX endpoints from HTML."""
    parser = _ResourceHTMLParser(base_url)
    parser.feed(html_text)
    parser.close()

    ninja_endpoints: list[str] = []
    for raw in re.findall(r'"data_request_url"\s*:\s*"([^"]+)"', html_text):
        unescaped = html_lib.unescape(raw.replace("\\/", "/").replace("\\u0026", "&"))
        ninja_endpoints.append(urllib.parse.urljoin(base_url, unescaped))

    file_links = [
        item
        for item in parser.links
        if any(
            ext in item["url"].lower()
            for ext in (".csv", ".tsv", ".xlsx", ".xls", ".zip", ".parquet", "powerbi.com", "sasvisualanalytics")
        )
    ]
    return {
        "links": parser.links,
        "file_links": file_links,
        "tables": parser.tables,
        "ninja_ajax_urls": ninja_endpoints,
    }


def extract_deis_ninjatable_resources(rows: Sequence[Mapping[str, Any]]) -> list[dict[str, str]]:
    """Extract downloadable resource metadata from DEIS NinjaTables JSON rows."""
    extracted: list[dict[str, str]] = []
    for row in rows:
        val = row.get("value") if isinstance(row.get("value"), Mapping) else row
        if not isinstance(val, Mapping):
            continue
        url = str(val.get("ver") or "").strip()
        if not url:
            continue
        extracted.append(
            {
                "category": str(val.get("estadistica") or val.get("filtro_1") or "").strip(),
                "period": str(val.get("filtro_2") or "").strip(),
                "format": str(val.get("formato") or "").strip().lower(),
                "name": str(val.get("nombre") or "").strip(),
                "url": encode_url_path(html_lib.unescape(url)),
            }
        )
    return extracted


def detect_delimiter(header_line: str) -> str:
    """Detect CSV/TSV delimiter among ';', '\\t', and ','."""
    counts = {d: header_line.count(d) for d in (";", "\t", ",")}
    best = max(counts, key=counts.get)
    if counts[best] == 0:
        raise SchemaValidationError("Unable to detect delimiter in CSV/TSV header")
    return best


@dataclass
class ParseResult:
    dataset: str
    target_code: str
    records: list[dict[str, Any]]
    total_rows_scanned: int
    target_rows_matched: int
    other_establishments_seen: dict[str, int] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


def _decode_bytes(raw: bytes) -> tuple[str, str]:
    for enc in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            return raw.decode(enc), enc
        except UnicodeDecodeError:
            continue
    raise SchemaValidationError("Unable to decode CSV/TSV payload with utf-8 or latin-1")


def parse_rem20_text(
    payload: str | bytes,
    *,
    target_code: str = TARGET_ESTABLISHMENT_CODE,
    years: Sequence[int] | None = (2024, 2025, 2026),
    source_url: str = "https://datos.gob.cl/dataset/indicadores-hospitalarios-rem20",
    source_sha256: str = "",
    camas_dotadas_by_key: Mapping[tuple[int, int], float] | None = None,
) -> ParseResult:
    """Parse official REM20 CSV/TSV text without globally blocking any establishment code."""
    validate_public_provenance(source_url, "public_official")
    text = _decode_bytes(payload)[0] if isinstance(payload, bytes) else payload.lstrip("\ufeff")
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if not lines:
        raise SchemaValidationError("Empty REM20 CSV/TSV payload")

    delimiter = detect_delimiter(lines[0])
    reader = csv.DictReader(lines, delimiter=delimiter)
    fieldnames = [f.strip() for f in (reader.fieldnames or [])]
    missing = [col for col in REM20_REQUIRED_COLUMNS if col not in fieldnames]
    if missing:
        raise SchemaValidationError(f"REM20 CSV/TSV missing required columns: {missing}")

    year_filter = set(int(y) for y in years) if years is not None else None
    records: list[dict[str, Any]] = []
    other_seen: dict[str, int] = {}
    total_rows = 0

    for raw_row in reader:
        total_rows += 1
        row = {k.strip(): (v.strip() if isinstance(v, str) else "") for k, v in raw_row.items() if k}
        estab_code = row.get("CODIGO_ESTABLECIMIENTO", "")
        if not estab_code:
            continue
        if estab_code != target_code:
            # Never block peer establishments (e.g., 109101); track them cleanly.
            other_seen[estab_code] = other_seen.get(estab_code, 0) + 1
            continue

        periodo = _parse_int(row.get("PERIODO"))
        mes = _parse_int(row.get("MES"))
        area_code = _parse_int(row.get("COD_AREA_FUNCIONAL"))
        if periodo is None or mes is None or area_code is None:
            raise SchemaValidationError(f"Invalid REM20 key fields in row {total_rows}")
        if year_filter is not None and periodo not in year_filter:
            continue

        dotadas = None
        if camas_dotadas_by_key is not None:
            dotadas = camas_dotadas_by_key.get((periodo, area_code))

        rec = build_rem20_record(
            periodo=periodo,
            mes=mes,
            codigo_establecimiento=estab_code,
            establecimiento=row.get("ESTABLECIMIENTO", ""),
            cod_sss=row.get("COD_SSS", ""),
            cod_area_funcional=area_code,
            area_funcional=row.get("AREA_FUNCIONAL", ""),
            dias_camas_ocupadas=_parse_int(row.get("DIAS_CAMAS_OCUPADAS")) or 0,
            dias_camas_disponibles=_parse_int(row.get("DIAS_CAMAS_DISPONIBLES")) or 0,
            dias_estada=_parse_int(row.get("DIAS_ESTADA")) or 0,
            numero_egresos=_parse_int(row.get("NUMERO_EGRESOS")) or 0,
            camas_disponibles=_parse_number(row.get("PROMEDIO_CAMAS_DISPONIBLE")),
            camas_dotadas=dotadas,
            indice_ocupacional=_parse_number(row.get("INDICE_OCUPACIONAL")),
            promedio_dias_estada=_parse_number(row.get("PROMEDIO_DIAS_ESTADA")),
            source_url=source_url,
            source_sha256=source_sha256,
        )
        records.append(rec)

    return ParseResult(
        dataset="REM20",
        target_code=target_code,
        records=records,
        total_rows_scanned=total_rows,
        target_rows_matched=len(records),
        other_establishments_seen=other_seen,
    )


def parse_rem_a21_text(
    payload: str | bytes,
    *,
    target_code: str = TARGET_ESTABLISHMENT_CODE,
    years: Sequence[int] | None = (2024, 2025, 2026),
    source_url: str = "https://repositoriodeis.minsal.cl/DatosAbiertos/REM/SERIE_REM_2026.zip",
    source_sha256: str = "",
) -> ParseResult:
    """Parse official REM Serie A CSV/TSV extracting REM A21 OR capacity without blocking peers."""
    validate_public_provenance(source_url, "public_official")
    text = _decode_bytes(payload)[0] if isinstance(payload, bytes) else payload.lstrip("\ufeff")
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if not lines:
        raise SchemaValidationError("Empty REM A21 CSV/TSV payload")

    delimiter = detect_delimiter(lines[0])
    reader = csv.DictReader(lines, delimiter=delimiter)
    fieldnames = [f.strip() for f in (reader.fieldnames or [])]
    required = ("Mes", "Ano", "IdEstablecimiento", "CodigoPrestacion", "Col01", "Col02", "Col03")
    missing = [col for col in required if col not in fieldnames]
    if missing:
        raise SchemaValidationError(f"REM A21 CSV/TSV missing required columns: {missing}")

    year_filter = set(int(y) for y in years) if years is not None else None
    records: list[dict[str, Any]] = []
    other_seen: dict[str, int] = {}
    total_rows = 0

    for raw_row in reader:
        total_rows += 1
        row = {k.strip(): (v.strip() if isinstance(v, str) else "") for k, v in raw_row.items() if k}
        estab_code = row.get("IdEstablecimiento", "")
        if not estab_code:
            continue
        code_prest = row.get("CodigoPrestacion", "")
        if code_prest not in REM_A21_OR_CODES:
            continue
        if estab_code != target_code:
            other_seen[estab_code] = other_seen.get(estab_code, 0) + 1
            continue

        ano = _parse_int(row.get("Ano"))
        mes = _parse_int(row.get("Mes"))
        if ano is None or mes is None:
            raise SchemaValidationError(f"Invalid REM A21 period in row {total_rows}")
        if year_filter is not None and ano not in year_filter:
            continue

        is_elective = code_prest == "21220100"
        dotados = _parse_number(row.get("Col01"))
        habilitados = _parse_number(row.get("Col02"))
        activos = _parse_number(row.get("Col03"))

        rec = build_rem_a21_record(
            periodo=ano,
            mes=mes,
            codigo_establecimiento=estab_code,
            id_servicio=row.get("IdServicio", ""),
            codigo_prestacion=code_prest,
            tipo_quirofano=REM_A21_OR_CODES[code_prest],
            pabellones_electivos_dotados=dotados if is_elective else None,
            pabellones_electivos_habilitados=habilitados if is_elective else None,
            pabellones_electivos_activos=activos if is_elective else None,
            horas_mensuales_habilitados=_parse_number(row.get("Col04")),
            horas_mensuales_en_trabajo=_parse_number(row.get("Col05")),
            horas_programadas_tabla=_parse_number(row.get("Col06")),
            horas_ocupadas_habil=_parse_number(row.get("Col07")),
            source_url=source_url,
            source_sha256=source_sha256,
        )
        # Preserve non-elective OR counts inside observaciones rather than conflating into elective fields.
        if not is_elective:
            rec["observaciones"]["quirofanos_no_electivos_dotados"] = dotados
            rec["observaciones"]["quirofanos_no_electivos_habilitados"] = habilitados
            rec["observaciones"]["quirofanos_no_electivos_activos"] = activos
        records.append(rec)

    return ParseResult(
        dataset="REM_A21",
        target_code=target_code,
        records=records,
        total_rows_scanned=total_rows,
        target_rows_matched=len(records),
        other_establishments_seen=other_seen,
    )


def write_atomic(
    dest_path: Path | str,
    content: bytes | str,
    *,
    require_non_empty_records: Sequence[Any] | None = None,
    critical_failure: bool = False,
) -> Path:
    """Atomically write bytes/text via temp file + os.replace; never clobber on failure."""
    if critical_failure:
        raise AtomicWriteAborted("Critical failure flagged; refusing to overwrite existing dataset")
    if require_non_empty_records is not None and len(require_non_empty_records) == 0:
        raise AtomicWriteAborted("Zero target records; refusing to overwrite existing dataset")

    dest = Path(dest_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    raw = content.encode("utf-8") if isinstance(content, str) else content

    fd, tmp_name = tempfile.mkstemp(prefix=f".{dest.name}.", suffix=".tmp", dir=str(dest.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, dest)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise
    return dest


def write_atomic_json(
    dest_path: Path | str,
    payload: Mapping[str, Any],
    *,
    records_key: str = "records",
    critical_failure: bool = False,
) -> Path:
    """Atomically serialize JSON payload only when non-empty target records are present."""
    records = payload.get(records_key) if isinstance(payload, Mapping) else None
    if not isinstance(records, Sequence) or isinstance(records, (str, bytes)):
        records = []
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    return write_atomic(
        dest_path,
        text,
        require_non_empty_records=records,
        critical_failure=critical_failure,
    )


def write_atomic_csv(
    dest_path: Path | str,
    fieldnames: Sequence[str],
    rows: Sequence[Mapping[str, Any]],
    *,
    delimiter: str = ";",
    critical_failure: bool = False,
) -> Path:
    """Atomically write normalized CSV only when rows are non-empty and no failure occurred."""
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(fieldnames), delimiter=delimiter, lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow(row)
    return write_atomic(
        dest_path,
        buf.getvalue(),
        require_non_empty_records=rows,
        critical_failure=critical_failure,
    )


def _default_transport(
    url: str,
    *,
    method: str = "GET",
    headers: Mapping[str, str] | None = None,
    timeout: int = 30,
    ssl_context: ssl.SSLContext | None = None,
) -> tuple[int, str, dict[str, str], bytes]:
    ctx = ssl_context or create_verified_ssl_context()
    req_headers = {"User-Agent": DEFAULT_USER_AGENT, **(dict(headers) if headers else {})}
    req = urllib.request.Request(encode_url_path(url), headers=req_headers, method=method)
    with urllib.request.urlopen(req, context=ctx, timeout=timeout) as resp:
        data = b"" if method == "HEAD" else resp.read()
        resp_headers = {k: v for k, v in resp.headers.items()}
        return int(resp.status), str(resp.geturl()), resp_headers, data


TransportFn = Callable[..., tuple[int, str, dict[str, str], bytes]]


def probe_online(
    *,
    target_code: str = TARGET_ESTABLISHMENT_CODE,
    years: Sequence[int] = (2024, 2025, 2026),
    download_rem20_csv: bool = True,
    transport: TransportFn | None = None,
    ssl_context: ssl.SSLContext | None = None,
) -> tuple[int, dict[str, Any]]:
    """Probe official MINSAL/DEIS/datos.gob.cl endpoints and optionally parse live REM20 CSV.

    Returns ``(exit_code, report_dict)`` where ``exit_code`` is:
      - 0: critical official endpoints reachable and (when downloaded) >= 1 target record parsed.
      - 1: critical download/network failure (e.g. 0/N probes succeeded or CSV download failed).
      - 2: downloaded/parsed successfully but 0 target records matched or schema validation failed.
    """
    ctx = ssl_context or create_verified_ssl_context()
    active_transport = transport or _default_transport
    probes: list[dict[str, Any]] = []
    ckan_resources: list[dict[str, Any]] = []
    deis_resources: list[dict[str, str]] = []
    parsed_records: list[dict[str, Any]] = []
    other_codes_seen: dict[str, int] = {}
    csv_sha256 = ""
    csv_url = ""
    critical_errors: list[str] = []

    def _record_probe(name: str, url: str, method: str = "GET", headers: Mapping[str, str] | None = None, timeout: int = 30):
        try:
            st, final_url, hdrs, body = active_transport(
                url, method=method, headers=headers, timeout=timeout, ssl_context=ctx
            )
            entry = {
                "name": name,
                "url": encode_url_path(url),
                "final_url": final_url,
                "method": method,
                "status": st,
                "ok": 200 <= st < 300,
                "content_type": hdrs.get("Content-Type", ""),
                "content_length": hdrs.get("Content-Length", ""),
                "last_modified": hdrs.get("Last-Modified", ""),
                "bytes_read": len(body),
            }
            probes.append(entry)
            return entry, body
        except urllib.error.HTTPError as exc:
            err_body = b""
            try:
                err_body = exc.read(300)
            except Exception:
                pass
            entry = {
                "name": name,
                "url": encode_url_path(url),
                "method": method,
                "status": int(exc.code),
                "ok": False,
                "error": f"HTTP {exc.code} {exc.reason}",
                "preview": err_body[:160].decode("utf-8", "replace"),
            }
            probes.append(entry)
            return entry, b""
        except Exception as exc:
            entry = {
                "name": name,
                "url": encode_url_path(url),
                "method": method,
                "status": None,
                "ok": False,
                "error": f"{type(exc).__name__}: {exc}",
            }
            probes.append(entry)
            return entry, b""

    # 1. CKAN API (datos.gob.cl REM20)
    ckan_entry, ckan_body = _record_probe("ckan_rem20", OFFICIAL_CKAN_REM20_URL)
    if ckan_entry["ok"] and ckan_body:
        try:
            ckan_resources = extract_ckan_resources(json.loads(ckan_body.decode("utf-8")))
            for res in ckan_resources:
                if res["format"] == "csv" and "rem20" in res["url"].lower():
                    csv_url = res["url"]
                    break
        except Exception as exc:
            critical_errors.append(f"CKAN JSON parse failure: {exc}")
    else:
        critical_errors.append(f"CKAN REM20 probe failed: {ckan_entry.get('error')}")

    # 2. DEIS homepage + NinjaTables AJAX (Estadisticas 2736 & Datos Abiertos 2889)
    deis_entry, deis_body = _record_probe("deis_home", OFFICIAL_DEIS_HOME_URL)
    if deis_entry["ok"] and deis_body:
        deis_html = deis_body.decode("utf-8", "replace")
        html_info = extract_html_resources(deis_html, OFFICIAL_DEIS_HOME_URL)
        for ajax_url in html_info["ninja_ajax_urls"]:
            if "table_id=2736" in ajax_url or "table_id=2889" in ajax_url:
                tname = "deis_table_2736" if "table_id=2736" in ajax_url else "deis_table_2889"
                aj_entry, aj_body = _record_probe(
                    tname, ajax_url, headers={"Referer": OFFICIAL_DEIS_HOME_URL}
                )
                if aj_entry["ok"] and aj_body:
                    try:
                        rows = json.loads(aj_body.decode("utf-8"))
                        if isinstance(rows, list):
                            deis_resources.extend(extract_deis_ninjatable_resources(rows))
                    except Exception:
                        pass

    # 3. Direct HEAD checks on official repositoriodeis.minsal.cl REM20 / Dotacion / SERIE_REM URLs
    for res in OFFICIAL_DEIS_RESOURCES:
        _record_probe(res["id"], res["url"], method="HEAD")

    # 4. MINSAL homepage reachability
    _record_probe("minsal_home", OFFICIAL_MINSAL_HOME_URL, method="HEAD")

    # 5. Live download & parse of REM20 CSV (when enabled and discovered)
    exit_code = 0
    if download_rem20_csv:
        if not csv_url:
            critical_errors.append("No REM20 CSV resource discovered from CKAN")
            exit_code = 1
        else:
            dl_entry, csv_bytes = _record_probe("download_rem20_csv", csv_url, timeout=120)
            if not dl_entry["ok"] or not csv_bytes:
                critical_errors.append(f"REM20 CSV download failed: {dl_entry.get('error')}")
                exit_code = 1
            else:
                csv_sha256 = hashlib.sha256(csv_bytes).hexdigest()
                try:
                    parsed = parse_rem20_text(
                        csv_bytes,
                        target_code=target_code,
                        years=years,
                        source_url=csv_url,
                        source_sha256=csv_sha256,
                    )
                    parsed_records = parsed.records
                    other_codes_seen = parsed.other_establishments_seen
                    if not parsed_records:
                        critical_errors.append(
                            f"Zero target records matched establishment {target_code}"
                        )
                        exit_code = 2
                except PublicDataError as exc:
                    critical_errors.append(f"REM20 parse/schema error: {exc}")
                    exit_code = 2
    else:
        if not any(p["ok"] for p in probes):
            exit_code = 1

    ok_count = sum(1 for p in probes if p["ok"])
    if ok_count == 0 and exit_code == 0:
        exit_code = 1

    report = {
        "schema_version": "hec-public-probe-v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "provenance": validate_public_provenance(OFFICIAL_CKAN_REM20_URL, "public_official"),
        "tls_verified": True,
        "target_establishment_code": target_code,
        "years_requested": list(years),
        "probes_total": len(probes),
        "probes_ok": ok_count,
        "probes": probes,
        "ckan_resources_count": len(ckan_resources),
        "deis_resources_count": len(deis_resources),
        "rem20_csv_url": csv_url,
        "rem20_csv_sha256": csv_sha256,
        "other_establishments_seen_count": len(other_codes_seen),
        "peer_109101_seen_rows": other_codes_seen.get("109101", 0),
        "critical_errors": critical_errors,
        "records_count": len(parsed_records),
        "records": parsed_records,
    }
    return exit_code, report


def run_offline_check(
    *,
    input_rem20: Path | None = None,
    input_a21: Path | None = None,
    target_code: str = TARGET_ESTABLISHMENT_CODE,
    years: Sequence[int] | None = (2024, 2025, 2026),
) -> tuple[int, dict[str, Any]]:
    """Run deterministic offline parsing and schema checks against files or built-in fixture."""
    records: list[dict[str, Any]] = []
    other_seen: dict[str, int] = {}

    if input_rem20 is not None:
        raw = input_rem20.read_bytes()
        parsed = parse_rem20_text(
            raw,
            target_code=target_code,
            years=years,
            source_url="https://datos.gob.cl/dataset/indicadores-hospitalarios-rem20",
            source_sha256=hashlib.sha256(raw).hexdigest(),
        )
        records.extend(parsed.records)
        for k, v in parsed.other_establishments_seen.items():
            other_seen[k] = other_seen.get(k, 0) + v

    if input_a21 is not None:
        raw_a21 = input_a21.read_bytes()
        parsed_a21 = parse_rem_a21_text(
            raw_a21,
            target_code=target_code,
            years=years,
            source_url="https://repositoriodeis.minsal.cl/DatosAbiertos/REM/SERIE_REM_2026.zip",
            source_sha256=hashlib.sha256(raw_a21).hexdigest(),
        )
        records.extend(parsed_a21.records)
        for k, v in parsed_a21.other_establishments_seen.items():
            other_seen[k] = other_seen.get(k, 0) + v

    if input_rem20 is None and input_a21 is None:
        sample_rem20 = (
            "PERIODO;TIPO_PERTENENCIA;COD_SSS;GLOSA_SSS;CODIGO_ESTABLECIMIENTO;"
            "ESTABLECIMIENTO;COD_AREA_FUNCIONAL;AREA_FUNCIONAL;MES;DIAS_CAMAS_OCUPADAS;"
            "DIAS_CAMAS_DISPONIBLES;DIAS_ESTADA;NUMERO_EGRESOS;INDICE_OCUPACIONAL;"
            "PROMEDIO_CAMAS_DISPONIBLE;PROMEDIO_DIAS_ESTADA\n"
            "2026;1;11;Metropolitano Central;111101;Hospital Clínico Metropolitano El Carmen;"
            "404;Área Médico-Quirúrgico Cuidados Medios;10;3213;3286;3651;300;97.78;106.0;12.17\n"
            "2026;1;09;Metropolitano Norte;109101;Hospital Clínico de Niños Dr. Roberto del Río;"
            "407;Área Médica Pediátrica;10;1200;1500;1100;220;80.0;48.39;5.0\n"
        )
        sample_a21 = (
            "Mes;IdServicio;Ano;IdEstablecimiento;CodigoPrestacion;IdRegion;IdComuna;Col01;Col02;Col03;Col04;Col05;Col06;Col07\n"
            "10;11;2026;111101;21220100;13;13119;7;6;6;1008;1008;1008;1008\n"
            "10;09;2026;109101;21220100;13;13108;4;4;4;672;672;672;672\n"
        )
        p20 = parse_rem20_text(sample_rem20, target_code=target_code, years=years)
        pa21 = parse_rem_a21_text(sample_a21, target_code=target_code, years=years)
        records.extend(p20.records)
        records.extend(pa21.records)
        for k, v in {**p20.other_establishments_seen, **pa21.other_establishments_seen}.items():
            other_seen[k] = other_seen.get(k, 0) + v

    exit_code = 0 if records else 2
    payload = {
        "schema_version": "hec-public-offline-check-v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "tls_verified": bool(create_verified_ssl_context()),
        "target_establishment_code": target_code,
        "peer_109101_seen_rows": other_seen.get("109101", 0),
        "records_count": len(records),
        "records": records,
    }
    return exit_code, payload


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Official public REM20 / REM A21 recovery & hardened ETL for HEC (111101)."
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--probe-online", action="store_true", help="Probe official DEIS/MINSAL/datos.gob.cl endpoints.")
    mode.add_argument("--offline-check", action="store_true", help="Run deterministic offline schema & parser checks.")
    parser.add_argument("--target-code", default=TARGET_ESTABLISHMENT_CODE, help="DEIS establishment code (default: 111101).")
    parser.add_argument("--input-rem20", type=Path, default=None, help="Local REM20 CSV/TSV path for --offline-check.")
    parser.add_argument("--input-a21", type=Path, default=None, help="Local REM Serie A CSV/TSV path for --offline-check.")
    parser.add_argument("--output", type=Path, default=None, help="Atomic JSON output path.")
    parser.add_argument("--skip-csv-download", action="store_true", help="Probe metadata only without downloading REM20 CSV.")
    args = parser.parse_args(argv)

    if args.probe_online:
        exit_code, result = probe_online(
            target_code=args.target_code,
            download_rem20_csv=not args.skip_csv_download,
        )
    else:
        exit_code, result = run_offline_check(
            input_rem20=args.input_rem20,
            input_a21=args.input_a21,
            target_code=args.target_code,
        )

    if args.output is not None:
        try:
            write_atomic_json(args.output, result, critical_failure=(exit_code != 0))
        except AtomicWriteAborted as exc:
            print(f"ATOMIC WRITE ABORTED: {exc}", file=sys.stderr)
            return exit_code if exit_code != 0 else 2

    summary = {k: v for k, v in result.items() if k != "records"}
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
