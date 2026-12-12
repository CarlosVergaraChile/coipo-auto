import json
from pathlib import Path
import tempfile
import unittest
import zipfile

from pmoa.bibliotecaria import convert_file, main as bibliotecaria_main, process_directory


def _make_minimal_xlsx(path: Path):
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr(
            "xl/workbook.xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            '<sheets><sheet name="Prioridad" sheetId="1" r:id="rId1"/></sheets></workbook>',
        )
        zf.writestr(
            "xl/_rels/workbook.xml.rels",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
            "</Relationships>",
        )
        zf.writestr(
            "xl/sharedStrings.xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            "<si><t>Empresa</t></si><si><t>Prioridad</t></si><si><t>Chilexpress</t></si><si><t>A</t></si></sst>",
        )
        zf.writestr(
            "xl/worksheets/sheet1.xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
            '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row>'
            '<row r="2"><c r="A2" t="s"><v>2</v></c><c r="B2" t="s"><v>3</v></c></row>'
            "</sheetData></worksheet>",
        )


def _make_minimal_docx(path: Path):
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr(
            "word/document.xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            "<w:body><w:p><w:r><w:t>Propuesta ejecutiva COIPO</w:t></w:r></w:p></w:body></w:document>",
        )


def _make_minimal_pptx(path: Path):
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr(
            "ppt/slides/slide1.xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
            'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
            "<p:cSld><p:spTree><p:sp><p:txBody><a:p><a:r><a:t>Diapositiva Resumen</a:t></a:r></a:p></p:txBody></p:sp></p:spTree></p:cSld></p:sld>",
        )


class BibliotecariaTests(unittest.TestCase):
    def test_converts_xlsx_csv_docx_pptx_and_logs_legacy_non_convertible(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "src"
            out = root / "converted"
            src.mkdir()

            _make_minimal_xlsx(src / "LinkedIn_demo.xlsx")
            _make_minimal_docx(src / "Resumen.docx")
            _make_minimal_pptx(src / "Deck.pptx")
            (src / "tabla.csv").write_text("col1;col2\nval1;val2\n", encoding="utf-8")
            (src / "antiguo.xls").write_bytes(b"binary-legacy-office")
            (src / "broken.pdf").write_bytes(b"%PDF-corrupt")
            (src / "secret_token.csv").write_text("a,b\n", encoding="utf-8")

            summary = process_directory(src, out)
            self.assertEqual(summary["total_archivos"], 7)
            self.assertEqual(summary["completos"], 4)
            self.assertEqual(summary["no_convertibles"], 3)

            xlsx_md = (out / "LinkedIn_demo_CONVERTIDO.md").read_text(encoding="utf-8")
            self.assertIn("Pestaña: Prioridad", xlsx_md)
            self.assertIn("| Empresa | Prioridad |", xlsx_md)
            self.assertIn("| Chilexpress | A |", xlsx_md)

            self.assertIn("Propuesta ejecutiva COIPO", (out / "Resumen_CONVERTIDO.md").read_text(encoding="utf-8"))
            self.assertIn("Diapositiva Resumen", (out / "Deck_CONVERTIDO.md").read_text(encoding="utf-8"))
            self.assertIn("| col1 | col2 |", (out / "tabla_CONVERTIDO.md").read_text(encoding="utf-8"))

            idx = json.loads((out / "indice_bibliotecaria.json").read_text(encoding="utf-8"))
            statuses = {r["archivo_original"]: r["estado"] for r in idx["registros"]}
            self.assertEqual(statuses["antiguo.xls"], "NO_CONVERTIBLE")
            self.assertEqual(statuses["broken.pdf"], "NO_CONVERTIBLE")
            self.assertEqual(statuses["secret_token.csv"], "NO_CONVERTIBLE")

            md_index = (out / "INDICE_BIBLIOTECARIA.md").read_text(encoding="utf-8")
            self.assertIn("`LinkedIn_demo_CONVERTIDO.md`", md_index)
            self.assertIn("NO_CONVERTIBLE", md_index)

    def test_originals_remain_unmodified(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "a.csv"
            out = root / "out"
            src.write_text("a,b\n1,2\n", encoding="utf-8")
            res = convert_file(src, out)
            self.assertEqual(res["estado"], "COMPLETA")
            self.assertEqual(src.read_text(encoding="utf-8"), "a,b\n1,2\n")

    def test_cli_self_test(self):
        self.assertEqual(bibliotecaria_main(["--self-test"]), 0)


if __name__ == "__main__":
    unittest.main()
