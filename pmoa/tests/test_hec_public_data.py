"""Offline unit tests for pmoa.hec_public_data (COIPO Issue #130)."""

import json
from pathlib import Path
import ssl
import tempfile
import unittest
from unittest import mock
import urllib.error

from pmoa import hec_public_data


SAMPLE_REM20_CSV = (
    "\ufeffPERIODO;TIPO_PERTENENCIA;COD_SSS;GLOSA_SSS;CODIGO_ESTABLECIMIENTO;"
    "ESTABLECIMIENTO;COD_AREA_FUNCIONAL;AREA_FUNCIONAL;MES;DIAS_CAMAS_OCUPADAS;"
    "DIAS_CAMAS_DISPONIBLES;DIAS_ESTADA;NUMERO_EGRESOS;INDICE_OCUPACIONAL;"
    "PROMEDIO_CAMAS_DISPONIBLE;PROMEDIO_DIAS_ESTADA\n"
    "2026;1;11;Metropolitano Central;111101;Hospital Clínico Metropolitano El Carmen;"
    "404;Área Médico-Quirúrgico Cuidados Medios;10;3213;3286;3651;300;97,78;106,0;12,17\n"
    "2026;1;09;Metropolitano Norte;109101;Hospital Clínico de Niños Dr. Roberto del Río;"
    "407;Área Médica Pediátrica;10;1200;1500;1100;220;80,00;48,39;5,00\n"
)

SAMPLE_REM_A21_TSV = (
    "Mes\tIdServicio\tAno\tIdEstablecimiento\tCodigoPrestacion\tIdRegion\tIdComuna\t"
    "Col01\tCol02\tCol03\tCol04\tCol05\tCol06\tCol07\n"
    "10\t11\t2026\t111101\t21220100\t13\t13119\t7\t6\t6\t1008\t1008\t1008\t1008\n"
    "10\t11\t2026\t111101\t21220200\t13\t13119\t3\t3\t3\t2232\t2232\t2232\t2232\n"
    "10\t09\t2026\t109101\t21220100\t13\t13108\t4\t4\t4\t672\t672\t672\t672\n"
)


class HecPublicDataTests(unittest.TestCase):
    def test_tls_verification_is_strictly_enabled(self):
        ctx = hec_public_data.create_verified_ssl_context()
        self.assertEqual(ctx.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(ctx.check_hostname)

    def test_offline_parsing_rem20_and_a21_separates_fields_and_keeps_109101_unblocked(self):
        rem20 = hec_public_data.parse_rem20_text(
            SAMPLE_REM20_CSV.encode("utf-8"),
            target_code="111101",
            camas_dotadas_by_key={(2026, 404): 120.0},
        )
        self.assertEqual(rem20.target_rows_matched, 1)
        self.assertEqual(rem20.other_establishments_seen.get("109101"), 1)

        rec20 = rem20.records[0]
        self.assertEqual(rec20["camas"]["camas_dotadas"], 120.0)
        self.assertEqual(rec20["camas"]["camas_disponibles"], 106.0)
        self.assertNotEqual(rec20["camas"]["camas_dotadas"], rec20["camas"]["camas_disponibles"])
        self.assertEqual(rec20["observaciones"]["promedio_dias_estada"], 12.17)
        self.assertFalse(rec20["metas"]["definidas_en_fuente"])
        self.assertEqual(rec20["metas"]["valores"], {})

        rema21 = hec_public_data.parse_rem_a21_text(SAMPLE_REM_A21_TSV, target_code="111101")
        self.assertEqual(rema21.target_rows_matched, 2)
        self.assertEqual(rema21.other_establishments_seen.get("109101"), 1)

        elective = [r for r in rema21.records if r["prestacion"]["codigo"] == "21220100"][0]
        urgent = [r for r in rema21.records if r["prestacion"]["codigo"] == "21220200"][0]
        self.assertEqual(elective["pabellones"]["pabellones_electivos_dotados"], 7.0)
        self.assertEqual(elective["pabellones"]["pabellones_electivos_habilitados"], 6.0)
        self.assertEqual(elective["pabellones"]["pabellones_electivos_activos"], 6.0)
        self.assertIsNone(urgent["pabellones"]["pabellones_electivos_dotados"])
        self.assertEqual(urgent["observaciones"]["quirofanos_no_electivos_dotados"], 3.0)

    def test_109101_can_be_selected_directly_without_global_block(self):
        rem20_109101 = hec_public_data.parse_rem20_text(SAMPLE_REM20_CSV, target_code="109101")
        self.assertEqual(rem20_109101.target_rows_matched, 1)
        self.assertEqual(rem20_109101.records[0]["establishment"]["codigo_establecimiento"], "109101")
        self.assertEqual(rem20_109101.other_establishments_seen.get("111101"), 1)

        a21_109101 = hec_public_data.parse_rem_a21_text(SAMPLE_REM_A21_TSV, target_code="109101")
        self.assertEqual(a21_109101.target_rows_matched, 1)
        self.assertEqual(a21_109101.records[0]["pabellones"]["pabellones_electivos_dotados"], 4.0)

    def test_reserved_or_synthetic_provenance_is_rejected(self):
        for bad_tier in ("reserved", "internal", "synthetic"):
            with self.assertRaises(hec_public_data.SchemaValidationError):
                hec_public_data.validate_public_provenance(
                    "https://datos.gob.cl/dataset/indicadores-hospitalarios-rem20",
                    provenance_tier=bad_tier,
                )
        for bad_source in ("hec_internal_capacity.xlsx", "https://example.com/private_portfolio.csv"):
            with self.assertRaises(hec_public_data.SchemaValidationError):
                hec_public_data.validate_public_provenance(bad_source, provenance_tier="public_official")

        valid = hec_public_data.parse_rem20_text(SAMPLE_REM20_CSV).records[0]
        valid["metas"] = valid["observaciones"]
        with self.assertRaises(hec_public_data.SchemaValidationError):
            hec_public_data.validate_public_record(valid)

    def test_total_download_failure_returns_nonzero_and_preserves_existing_output(self):
        def failing_transport(url, **kwargs):
            raise urllib.error.URLError("network down")

        exit_code, report = hec_public_data.probe_online(transport=failing_transport)
        self.assertNotEqual(exit_code, 0)
        self.assertEqual(exit_code, 1)
        self.assertEqual(report["probes_ok"], 0)
        self.assertGreater(report["probes_total"], 0)

        with tempfile.TemporaryDirectory() as tmpdir:
            dest = Path(tmpdir) / "hec_public.json"
            original_payload = '{"preserved": true, "records": [{"id": 1}]}\n'
            dest.write_text(original_payload, encoding="utf-8")

            with mock.patch.object(hec_public_data, "_default_transport", side_effect=failing_transport):
                cli_exit = hec_public_data.main(["--probe-online", "--output", str(dest)])
            self.assertNotEqual(cli_exit, 0)
            self.assertEqual(dest.read_text(encoding="utf-8"), original_payload)
            self.assertEqual(list(Path(tmpdir).glob("*.tmp")), [])

    def test_atomic_write_refuses_zero_records_and_updates_atomically_on_valid_data(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            json_dest = Path(tmpdir) / "rem20.json"
            csv_dest = Path(tmpdir) / "rem20.csv"
            sentinel = '{"keep": "valid"}\n'
            json_dest.write_text(sentinel, encoding="utf-8")

            with self.assertRaises(hec_public_data.AtomicWriteAborted):
                hec_public_data.write_atomic_json(json_dest, {"records": []})
            self.assertEqual(json_dest.read_text(encoding="utf-8"), sentinel)

            # Offline CLI with non-matching code must exit non-zero and preserve sentinel.
            rem20_in = Path(tmpdir) / "input.csv"
            rem20_in.write_text(SAMPLE_REM20_CSV, encoding="utf-8")
            cli_exit = hec_public_data.main(
                ["--offline-check", "--input-rem20", str(rem20_in), "--target-code", "999999", "--output", str(json_dest)]
            )
            self.assertEqual(cli_exit, 2)
            self.assertEqual(json_dest.read_text(encoding="utf-8"), sentinel)

            # Valid offline run replaces output atomically with no leftover temp files.
            cli_ok = hec_public_data.main(
                ["--offline-check", "--input-rem20", str(rem20_in), "--target-code", "111101", "--output", str(json_dest)]
            )
            self.assertEqual(cli_ok, 0)
            written = json.loads(json_dest.read_text(encoding="utf-8"))
            self.assertEqual(written["records_count"], 1)
            self.assertEqual(written["peer_109101_seen_rows"], 1)

            hec_public_data.write_atomic_csv(
                csv_dest,
                ["codigo", "camas_dotadas", "camas_disponibles"],
                [{"codigo": "111101", "camas_dotadas": 120, "camas_disponibles": 106}],
            )
            self.assertIn("111101;120;106", csv_dest.read_text(encoding="utf-8"))
            self.assertEqual(list(Path(tmpdir).glob("*.tmp")), [])

    def test_ckan_html_and_ninjatable_extractors(self):
        ckan_payload = {
            "success": True,
            "result": {
                "name": "indicadores-hospitalarios-rem20",
                "resources": [
                    {
                        "id": "res-1",
                        "name": "Indicadores_REM20.csv",
                        "format": "CSV",
                        "url": "https://datos.gob.cl/dataset/x/download/indicadores_rem20_20261125.csv",
                    }
                ],
            },
        }
        ckan_res = hec_public_data.extract_ckan_resources(ckan_payload)
        self.assertEqual(len(ckan_res), 1)
        self.assertEqual(ckan_res[0]["format"], "csv")

        html_sample = """
        <html><body>
          <table><tr><th>Año</th><th>Enlace</th></tr>
          <tr><td>2026</td><td><a href="/DatosAbiertos/REM/SERIE_REM_2026.zip">SERIE REM 2026</a></td></tr></table>
          <script>var cfg = {"data_request_url":"https:\\/\\/deis.minsal.cl\\/deisajax?action=wp_ajax_ninja_tables_public_action\\u0026table_id=2889"};</script>
        </body></html>
        """
        html_info = hec_public_data.extract_html_resources(html_sample, "https://deis.minsal.cl/")
        self.assertEqual(len(html_info["tables"]), 1)
        self.assertEqual(
            html_info["file_links"][0]["url"],
            "https://deis.minsal.cl/DatosAbiertos/REM/SERIE_REM_2026.zip",
        )
        self.assertEqual(
            html_info["ninja_ajax_urls"][0],
            "https://deis.minsal.cl/deisajax?action=wp_ajax_ninja_tables_public_action&table_id=2889",
        )

        ninja_rows = [
            {
                "value": {
                    "estadistica": "Dotacion de Camas",
                    "filtro_2": "2010-2025",
                    "formato": "xlsx",
                    "nombre": "Dotación camas SNSS",
                    "ver": "https://repositoriodeis.minsal.cl/ContenidoSitioWeb2020/Estadisticas/DOTACION_CAMAS/Dotación de camas.xlsx",
                }
            }
        ]
        extracted = hec_public_data.extract_deis_ninjatable_resources(ninja_rows)
        self.assertEqual(len(extracted), 1)
        self.assertIn("Dotaci%C3%B3n%20de%20camas.xlsx", extracted[0]["url"])


if __name__ == "__main__":
    unittest.main()
