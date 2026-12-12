"""Bibliotecaria COIPO: deterministic converter and index for non-AI-native documents.

Converts .xlsx, .csv, .docx, .pptx (pure stdlib) and text-layer .pdf (when pypdf/pdfplumber
is available) into Markdown files (<base>_CONVERTIDO.md) inside a separate output directory
without altering or deleting originals. Unconvertible or legacy binary files (.xls/.doc/.ppt,
scanned/locked PDFs) are logged honestly as NO_CONVERTIBLE without fabricating content.
"""

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile

from pmoa.continuity import SENSITIVE_CONTENT_RE, SENSITIVE_PATH_RE

CONVERTIBLE_EXTS = {".xlsx", ".csv", ".docx", ".pptx", ".pdf"}
LEGACY_BINARY_EXTS = {".xls", ".doc", ".ppt"}
SUPPORTED_EXTENSIONS = CONVERTIBLE_EXTS | LEGACY_BINARY_EXTS

XLSX_NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"


class NonConvertibleError(RuntimeError):
    """Raised when a document cannot be deterministically extracted into readable text."""


def _utc_now():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _md_escape(text):
    return str(text).replace("\r", " ").replace("\n", " ").replace("|", "\\|").strip()


def _col_ref_to_index(cell_ref):
    letters = "".join(ch for ch in cell_ref if ch.isalpha()).upper()
    idx = 0
    for ch in letters:
        idx = idx * 26 + (ord(ch) - ord("A") + 1)
    return max(0, idx - 1)


def _rows_to_markdown_table(rows):
    if not rows:
        return "_Sin filas._\n"
    width = max(len(r) for r in rows)
    if width == 0:
        return "_Sin columnas._\n"
    norm = [r + [""] * (width - len(r)) for r in rows]
    header = [_md_escape(c) or f"Col{i+1}" for i, c in enumerate(norm[0])]
    lines = [
        "| " + " | ".join(header) + " |",
        "| " + " | ".join(["---"] * width) + " |",
    ]
    for row in norm[1:]:
        lines.append("| " + " | ".join(_md_escape(c) for c in row) + " |")
    return "\n".join(lines) + "\n"


def _extract_xlsx(path):
    try:
        zf = zipfile.ZipFile(path)
    except zipfile.BadZipFile as exc:
        raise NonConvertibleError(f"Archivo .xlsx corrupto o cifrado: {exc}") from exc

    with zf:
        if "xl/workbook.xml" not in zf.namelist():
            raise NonConvertibleError("Estructura OOXML inválida (falta xl/workbook.xml)")
        wb = ET.fromstring(zf.read("xl/workbook.xml"))
        rels = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
        rmap = {r.attrib["Id"]: r.attrib["Target"] for r in rels}

        shared = []
        if "xl/sharedStrings.xml" in zf.namelist():
            sroot = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            t_tag = f"{{{XLSX_NS['m']}}}t"
            for si in sroot.findall("m:si", XLSX_NS):
                shared.append("".join(el.text or "" for el in si.iter(t_tag)))

        sections = [f"# {path.stem} — Versión Convertida (.xlsx)\n"]
        sheet_names = []
        total_rows = 0
        t_tag = f"{{{XLSX_NS['m']}}}t"

        for sh in wb.findall(".//m:sheet", XLSX_NS):
            name = sh.attrib.get("name", "Hoja")
            rid = sh.attrib.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
            target = rmap.get(rid, "").lstrip("/")
            if target and not target.startswith("xl/"):
                target = "xl/" + target
            if target not in zf.namelist():
                continue

            root = ET.fromstring(zf.read(target))
            rows = []
            for row_el in root.findall(".//m:row", XLSX_NS):
                vals = []
                for cell in row_el.findall("m:c", XLSX_NS):
                    ref = cell.attrib.get("r", "")
                    col_idx = _col_ref_to_index(ref) if ref else len(vals)
                    while len(vals) < col_idx:
                        vals.append("")
                    ctype = cell.attrib.get("t", "")
                    v_el = cell.find("m:v", XLSX_NS)
                    is_el = cell.find("m:is", XLSX_NS)
                    if ctype == "s" and v_el is not None and v_el.text is not None:
                        sidx = int(v_el.text)
                        vals.append(shared[sidx] if 0 <= sidx < len(shared) else "")
                    elif ctype == "inlineStr" and is_el is not None:
                        vals.append("".join(el.text or "" for el in is_el.iter(t_tag)))
                    elif ctype == "b" and v_el is not None:
                        vals.append("TRUE" if v_el.text == "1" else "FALSE")
                    elif v_el is not None and v_el.text is not None:
                        vals.append(v_el.text)
                    else:
                        vals.append("")
                if any(str(v).strip() for v in vals):
                    rows.append(vals)

            sheet_names.append(name)
            total_rows += len(rows)
            sections.append(f"\n## Pestaña: {name} ({len(rows)} filas con datos)\n\n")
            sections.append(_rows_to_markdown_table(rows))

        return "".join(sections), {
            "status": "COMPLETA",
            "units_summary": f"{len(sheet_names)} pestañas ({total_rows} filas)",
            "unit_count": len(sheet_names),
            "sheets": sheet_names,
        }


def _extract_csv(path):
    raw = Path(path).read_bytes()
    text = None
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        raise NonConvertibleError("No se pudo decodificar el archivo CSV")
    if SENSITIVE_CONTENT_RE.search(text):
        raise NonConvertibleError("Bloqueado por detección de posible credencial o token")

    sample = text[:4096]
    delim = ";" if sample.count(";") >= sample.count(",") and sample.count(";") >= sample.count("\t") else (
        "\t" if sample.count("\t") > sample.count(",") else ","
    )
    reader = csv.reader(io.StringIO(text), delimiter=delim)
    rows = [row for row in reader if any(cell.strip() for cell in row)]
    md = f"# {path.stem} — Versión Convertida (.csv, delimitador `{delim}`)\n\n" + _rows_to_markdown_table(rows)
    return md, {
        "status": "COMPLETA",
        "units_summary": f"{len(rows)} filas CSV",
        "unit_count": len(rows),
    }


def _extract_docx(path):
    try:
        zf = zipfile.ZipFile(path)
    except zipfile.BadZipFile as exc:
        raise NonConvertibleError(f"Archivo .docx corrupto: {exc}") from exc

    with zf:
        if "word/document.xml" not in zf.namelist():
            raise NonConvertibleError("Estructura .docx inválida (falta word/document.xml)")
        root = ET.fromstring(zf.read("word/document.xml"))
        p_tag = f"{{{W_NS}}}p"
        t_tag = f"{{{W_NS}}}t"
        paragraphs = []
        for p in root.iter(p_tag):
            txt = "".join(el.text or "" for el in p.iter(t_tag)).strip()
            if txt:
                paragraphs.append(txt)
        if not paragraphs:
            raise NonConvertibleError("Documento .docx sin texto extraíble")
        joined = "\n\n".join(paragraphs)
        if SENSITIVE_CONTENT_RE.search(joined):
            raise NonConvertibleError("Bloqueado por detección de posible credencial o token")
        md = f"# {path.stem} — Versión Convertida (.docx)\n\n{joined}\n"
        return md, {
            "status": "COMPLETA",
            "units_summary": f"{len(paragraphs)} párrafos",
            "unit_count": len(paragraphs),
        }


def _extract_pptx(path):
    try:
        zf = zipfile.ZipFile(path)
    except zipfile.BadZipFile as exc:
        raise NonConvertibleError(f"Archivo .pptx corrupto: {exc}") from exc

    with zf:
        slide_files = [
            name for name in zf.namelist()
            if re.fullmatch(r"ppt/slides/slide\d+\.xml", name)
        ]
        slide_files.sort(key=lambda s: int(re.search(r"(\d+)", s).group(1)))
        if not slide_files:
            raise NonConvertibleError("Presentación .pptx sin diapositivas legibles")

        t_tag = f"{{{A_NS}}}t"
        blocks = [f"# {path.stem} — Versión Convertida (.pptx)\n"]
        non_empty = 0
        for idx, sname in enumerate(slide_files, start=1):
            root = ET.fromstring(zf.read(sname))
            texts = [el.text.strip() for el in root.iter(t_tag) if el.text and el.text.strip()]
            if texts:
                non_empty += 1
            blocks.append(f"\n## Diapositiva {idx}\n\n" + ("\n".join(f"- {t}" for t in texts) if texts else "_Sin texto._") + "\n")

        md = "".join(blocks)
        if SENSITIVE_CONTENT_RE.search(md):
            raise NonConvertibleError("Bloqueado por detección de posible credencial o token")
        status = "COMPLETA" if non_empty == len(slide_files) else ("PARCIAL" if non_empty > 0 else "NO_CONVERTIBLE")
        if status == "NO_CONVERTIBLE":
            raise NonConvertibleError("Presentación sin texto extraíble")
        return md, {
            "status": status,
            "units_summary": f"{len(slide_files)} diapositivas ({non_empty} con texto)",
            "unit_count": len(slide_files),
        }


def _extract_pdf(path):
    try:
        import pypdf  # type: ignore
    except ImportError:
        pypdf = None

    if pypdf is None:
        raise NonConvertibleError("Sin extractor PDF (pypdf) disponible en este entorno")

    try:
        reader = pypdf.PdfReader(str(path))
        total_pages = len(reader.pages)
    except Exception as exc:
        raise NonConvertibleError(f"PDF ilegible o protegido: {exc}") from exc

    if total_pages == 0:
        raise NonConvertibleError("PDF sin páginas")

    parts = [f"# {path.stem} — Versión Convertida (.pdf)\n"]
    pages_with_text = 0
    for idx, page in enumerate(reader.pages, start=1):
        txt = (page.extract_text() or "").strip()
        if txt:
            pages_with_text += 1
        parts.append(f"\n## Página {idx}\n\n{txt or '_Página sin capa de texto extraíble._'}\n")

    if pages_with_text == 0:
        raise NonConvertibleError("PDF sin capa de texto (escaneado o solo imágenes; requiere OCR)")
    md = "".join(parts)
    if SENSITIVE_CONTENT_RE.search(md):
        raise NonConvertibleError("Bloqueado por detección de posible credencial o token")
    status = "COMPLETA" if pages_with_text == total_pages else "PARCIAL"
    return md, {
        "status": status,
        "units_summary": f"{total_pages} páginas ({pages_with_text} con texto)",
        "unit_count": total_pages,
    }


def convert_file(src_path, output_dir):
    """Convert one supported document into ``output_dir`` without touching the original."""
    src = Path(src_path)
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    ext = src.suffix.lower()
    rel_name = src.name

    if SENSITIVE_PATH_RE.search(rel_name):
        raise NonConvertibleError(f"Bloqueado por ruta sensible: {rel_name}")

    sha = _sha256_file(src)
    converted_at = _utc_now()
    base_entry = {
        "archivo_original": rel_name,
        "extension": ext,
        "sha256_original": sha,
        "fecha_conversion_utc": converted_at,
    }

    if ext in LEGACY_BINARY_EXTS:
        return {
            **base_entry,
            "archivo_convertido": None,
            "unidades": "N/A",
            "estado": "NO_CONVERTIBLE",
            "observacion": f"Formato binario Office heredado ({ext}); requiere conversión manual en Google Drive o LibreOffice",
        }

    extractors = {
        ".xlsx": _extract_xlsx,
        ".csv": _extract_csv,
        ".docx": _extract_docx,
        ".pptx": _extract_pptx,
        ".pdf": _extract_pdf,
    }
    extractor = extractors.get(ext)
    if extractor is None:
        return {
            **base_entry,
            "archivo_convertido": None,
            "unidades": "N/A",
            "estado": "NO_CONVERTIBLE",
            "observacion": f"Extensión no soportada por Bibliotecaria ({ext})",
        }

    try:
        md_text, meta = extractor(src)
        out_name = f"{src.stem}_CONVERTIDO.md"
        out_file = out_dir / out_name
        if out_file.exists():
            out_name = f"{src.stem}_{ext.lstrip('.')}_CONVERTIDO.md"
            out_file = out_dir / out_name
        out_file.write_text(md_text, encoding="utf-8")
        return {
            **base_entry,
            "archivo_convertido": out_name,
            "unidades": meta["units_summary"],
            "estado": meta["status"],
            "observacion": "Conversión determinista exitosa sin modificar original",
        }
    except NonConvertibleError as exc:
        return {
            **base_entry,
            "archivo_convertido": None,
            "unidades": "N/A",
            "estado": "NO_CONVERTIBLE",
            "observacion": str(exc),
        }


def process_directory(input_dir, output_dir):
    """Scan ``input_dir`` for supported documents, convert into ``output_dir``, and write indices."""
    in_root = Path(input_dir)
    out_root = Path(output_dir)
    out_root.mkdir(parents=True, exist_ok=True)

    candidates = sorted(
        (p for p in in_root.rglob("*") if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS),
        key=lambda p: p.as_posix().lower(),
    )

    records = []
    for path in candidates:
        if SENSITIVE_PATH_RE.search(path.name):
            records.append(
                {
                    "archivo_original": path.name,
                    "extension": path.suffix.lower(),
                    "sha256_original": _sha256_file(path),
                    "archivo_convertido": None,
                    "fecha_conversion_utc": _utc_now(),
                    "unidades": "N/A",
                    "estado": "NO_CONVERTIBLE",
                    "observacion": "Omitido por guardia anti-credenciales",
                }
            )
            continue
        records.append(convert_file(path, out_root))

    summary = {
        "schema_version": "coipo-bibliotecaria-v1",
        "generated_at_utc": _utc_now(),
        "total_archivos": len(records),
        "completos": sum(1 for r in records if r["estado"] == "COMPLETA"),
        "parciales": sum(1 for r in records if r["estado"] == "PARCIAL"),
        "no_convertibles": sum(1 for r in records if r["estado"] == "NO_CONVERTIBLE"),
        "registros": records,
    }
    (out_root / "indice_bibliotecaria.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    md_lines = [
        "# Índice de Bibliotecaria COIPO (`06_Biblioteca_Convertida`)",
        "",
        f"- **Fecha de generación:** `{summary['generated_at_utc']}`",
        f"- **Resumen:** `{summary['total_archivos']}` archivos procesados — `{summary['completos']}` completos, `{summary['parciales']}` parciales, `{summary['no_convertibles']}` `NO_CONVERTIBLE`.",
        "- **Garantía:** ningún archivo original fue modificado ni eliminado; los archivos `NO_CONVERTIBLE` registran el motivo exacto sin inventar contenido.",
        "",
        "| Archivo original | Archivo convertido | Fecha conversión (UTC) | Pestañas / páginas | Estado | Observación |",
        "|---|---|---|---|---|---|",
    ]
    for r in records:
        conv = f"`{r['archivo_convertido']}`" if r["archivo_convertido"] else "—"
        md_lines.append(
            f"| `{_md_escape(r['archivo_original'])}` | {conv} | `{r['fecha_conversion_utc']}` | "
            f"{_md_escape(r['unidades'])} | **{r['estado']}** | {_md_escape(r['observacion'])} |"
        )
    (out_root / "INDICE_BIBLIOTECARIA.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    return summary


def _run_self_test():
    with tempfile.TemporaryDirectory(prefix="coipo_bibliotecaria_test_") as tmp:
        root = Path(tmp)
        src = root / "in"
        out = root / "out"
        src.mkdir()
        (src / "sample.csv").write_text("empresa;estado\nChilexpress;Pendiente\n", encoding="utf-8")
        (src / "legacy.xls").write_bytes(b"binary-xls")
        res = process_directory(src, out)
        assert res["completos"] == 1 and res["no_convertibles"] == 1
        assert (out / "sample_CONVERTIDO.md").is_file()
        assert (out / "INDICE_BIBLIOTECARIA.md").is_file()
    return {"self_test": "ok"}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Bibliotecaria COIPO CLI")
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--input", help="Input directory with source documents")
    parser.add_argument("--output", help="Output directory for *_CONVERTIDO.md and index")
    args = parser.parse_args(argv)

    if args.self_test:
        print(json.dumps(_run_self_test(), sort_keys=True))
        return 0
    if not args.input or not args.output:
        parser.error("--input and --output are required unless --self-test is set")
    res = process_directory(args.input, args.output)
    print(json.dumps({k: v for k, v in res.items() if k != "registros"}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
