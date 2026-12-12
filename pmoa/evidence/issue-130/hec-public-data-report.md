# Issue #130 — Front D: Official Public Data Recovery & Hardened ETL (HEC 111101)

- **Branch:** `gemini/130-hec-official-data`
- **Target Establishment:** Hospital Clínico Metropolitano El Carmen Doctor Luis Valentín Ferrada (`CODIGO_ESTABLECIMIENTO = 111101`, `COD_SSS = 11` Servicio de Salud Metropolitano Central)
- **Peer Control Verified Unblocked:** Hospital Clínico de Niños Dr. Roberto del Río (`CODIGO_ESTABLECIMIENTO = 109101`, `COD_SSS = 09` Servicio de Salud Metropolitano Norte)
- **Scope:** Strictly public official data (`datos.gob.cl`, `deis.minsal.cl`, `repositoriodeis.minsal.cl`, `www.minsal.cl`). Zero internal HEC files, zero private portfolio data, zero synthetic mixing, zero CAPTCHA/login bypasses, zero paid APIs.

---

## 1. Compliance Matrix (Issue #130 & Comment `7658803191`)

| Requirement | Implementation in `pmoa/hec_public_data.py` | Verification |
|---|---|---|
| Public vs reserved/synthetic separation | `validate_public_provenance` and `validate_public_record` enforce `provenance.tier == "public_official"`, `is_public == True`, `reserved_or_synthetic_excluded == True`, official domain allowlist, and reject internal/private/reserved/synthetic markers. | `test_reserved_or_synthetic_provenance_is_rejected` |
| Never globally block `109101` | Target selection filters explicitly for `target_code` (`111101` by default) while counting/reporting peer codes (`other_establishments_seen["109101"]`); `109101` can also be selected directly as `target_code="109101"`. | `test_offline_parsing_rem20_and_a21_separates_fields_and_keeps_109101_unblocked`, `test_109101_can_be_selected_directly_without_global_block`, live probe (`peer_109101_seen_rows: 943`) |
| Separate `camas_dotadas` vs `camas_disponibles` | Stored as distinct fields under `record["camas"]` (`camas_dotadas` from SNSS endowment vs `camas_disponibles` from REM20 `PROMEDIO_CAMAS_DISPONIBLE`). | `test_offline_parsing_rem20_and_a21_separates_fields_and_keeps_109101_unblocked` |
| Separate `pabellones_electivos_dotados` vs `pabellones_electivos_activos` | Extracted from REM A21 `21220100` (`Col01` dotados, `Col02` habilitados, `Col03` activos/en trabajo) under `record["pabellones"]`; non-elective ORs (`21220200`, `21220600`, `21220700`) never overwrite elective fields. | `test_offline_parsing_rem20_and_a21_separates_fields_and_keeps_109101_unblocked` |
| Separate `metas` vs `observaciones` | Enforced as non-aliasing sibling objects in every REM20/REM A21 record (`validate_public_record` rejects aliasing or missing keys). | `test_reserved_or_synthetic_provenance_is_rejected` |
| TLS verification enabled | `create_verified_ssl_context()` returns `ssl.create_default_context()` and asserts `verify_mode == ssl.CERT_REQUIRED` and `check_hostname is True`. | `test_tls_verification_is_strictly_enabled` |
| Atomic writes & non-zero failure exit codes | `write_atomic` / `write_atomic_json` / `write_atomic_csv` write via `tempfile.mkstemp` + `os.fsync` + `os.replace`, aborting before touching existing valid output on `critical_failure=True` or `0` target records; CLI exits `1` on download failure and `2` on `0` target records/schema error. | `test_total_download_failure_returns_nonzero_and_preserves_existing_output`, `test_atomic_write_refuses_zero_records_and_updates_atomically_on_valid_data` |

---

## 2. Real Online Retrieval Findings (2026-12-12 UTC)

All requests executed over verified TLS (`ssl.create_default_context()`, no CAPTCHA or login bypass).

### 2.1 Reachable Official Endpoints & Verified SHA-256 Digests

| Source | Exact URL | Method / Status | Size (bytes) | `Last-Modified` | SHA-256 (verified on download) |
|---|---|---|---|---|---|
| `datos.gob.cl` CKAN REM20 metadata | `https://datos.gob.cl/api/3/action/package_show?id=indicadores-hospitalarios-rem20` | GET / 200 | 6,043 | — | JSON metadata |
| `datos.gob.cl` REM20 CSV | `https://datos.gob.cl/dataset/a756323f-85ba-4759-87dc-f5d5e63868cc/resource/657cc933-eac8-4bfc-b004-c4d6dcd988a8/download/indicadores_rem20_20261125.csv` | GET / 200 | 27,625,935 | Wed, 25 Nov 2026 15:06:30 GMT | `355540c029d1ba139f5e5abbca702ef68840635f2f08b83a7257a20272d81085` |
| `datos.gob.cl` REM20 Dictionary XLSX | `https://datos.gob.cl/dataset/a756323f-85ba-4759-87dc-f5d5e63868cc/resource/6c7c8a9d-204d-4947-9c8e-82a893fc3f2e/download/diccionario-rem20.xlsx` | GET / 200 | 31,584 | — | `6feebecdce70cf9f850054c37d07a292183747d9df1323084d15abf97be26c9a` |
| `datos.gob.cl` Establecimientos vigentes CSV | `https://datos.gob.cl/dataset/3bf4cf7c-f638-4735-9a01-f65faae4beca/resource/2c44d782-3365-44e3-aefb-2c8b8363a1bc/download/establecimientos_20261208.csv` | GET / 200 | 5,888 lines | — | Verified `111101` (SSMC) & `109101` (SSMN) |
| `deis.minsal.cl` homepage + NinjaTables AJAX | `https://deis.minsal.cl/` & `/deisajax?action=wp_ajax_ninja_tables_public_action&table_id=2736\|2889` | GET / 200 | 278,902 + 153,250 + 28,843 | — | 413 cataloged DEIS resources |
| DEIS Estadísticas Hospitalarias 2024 XLSX | `https://repositoriodeis.minsal.cl/ContenidoSitioWeb2020/REM20/Estad%C3%ADsticas%20Hospitalarias%20A%C3%B1o%202024.xlsx` | GET / 200 | 1,602,568 | Fri, 09 Jan 2026 12:19:06 GMT | `4c4578b81f87c4ea85086750815ea05903bd12b6fca1ec78529ce9f27ee9e06f` |
| DEIS Estadísticas Hospitalarias 2025 XLSX | `https://repositoriodeis.minsal.cl/ContenidoSitioWeb2020/REM20/2025/Estad%C3%ADsticas%20Hospitalarias%20a%C3%B1o%202025-_16042026.xlsx` | GET / 200 | 1,556,072 | Fri, 17 Apr 2026 13:31:43 GMT | `71e3a3a7c035eeb624162635ca8f4ea2fa24e5e47061c91b554e3e1278284d5c` |
| DEIS Estadísticas Hospitalarias Oct 2026 XLSX | `https://repositoriodeis.minsal.cl/ContenidoSitioWeb2020/REM20/2026/Estad%C3%ADsticas%20Hospitalarias%20Octubre%202026.xlsx` | GET / 200 | 1,370,429 | Tue, 24 Nov 2026 13:22:26 GMT | `cbd1f10ec2607688e45e2bca666ac2be86c2943425b4d8bbaae6f3a58d721d98` |
| DEIS Dotación de Camas SNSS 2010–2025 XLSX | `https://repositoriodeis.minsal.cl/ContenidoSitioWeb2020/Estadisticas/DOTACION_CAMAS/Dotaci%C3%B3n%20de%20camas%202010-2025%20Establecimientos%20Pertenecientes%20al%20SNSS_01-12-2025.xlsx` | GET / 200 | 179,409 | Mon, 01 Dec 2025 19:56:00 GMT | `9f4257b69c6f5370a3ac5b6ad8ecbfef85ac071e09416c6f8623b063750bfac8` |
| DEIS `SERIE_REM_2024.zip` (`Datos/SerieA2024.csv`) | `https://repositoriodeis.minsal.cl/DatosAbiertos/REM/SERIE_REM_2024.zip` | HEAD 200 / Range 206 | 245,710,315 (zip) | Mon, 04 Aug 2025 19:43:23 GMT | Streamed `SerieA2024.csv` (6,559,081 lines; 209 `111101` A21 rows; 52 `109101` A21 rows) |
| DEIS `SERIE_REM_2025.zip` (`Datos/SerieA2025.csv`) | `https://repositoriodeis.minsal.cl/DatosAbiertos/REM/SERIE_REM_2025.zip` | HEAD 200 / Range 206 | 154,998,562 (zip) | Thu, 22 Oct 2026 15:03:40 GMT | Streamed `SerieA2025.csv` (7,127,194 lines; 176 `111101` A21 rows; 48 `109101` A21 rows) |
| DEIS `SERIE_REM_2026.zip` (`Datos/SerieA2026.csv`, preliminar) | `https://repositoriodeis.minsal.cl/DatosAbiertos/REM/SERIE_REM_2026.zip` | HEAD 200 / Range 206 | 126,664,448 (zip) | Tue, 24 Nov 2026 16:32:43 GMT | Streamed `SerieA2026.csv` (6,175,879 lines; 161 `111101` A21 rows; 40 `109101` A21 rows) |
| `www.minsal.cl` | `https://www.minsal.cl/` | HEAD / 200 | — | — | Reachable over TLS |

### 2.2 Technical Blockers Observed on Interactive / Non-REST Sub-Endpoints

- `https://deis.minsal.cl/wp-json/` -> **HTTP 403 Forbidden** (`Server: cloudflare`, HTML `"Just a moment..."` JS challenge). Bypassing Cloudflare challenges is prohibited; non-challenge NinjaTables AJAX (`/deisajax`) and direct `repositoriodeis.minsal.cl` file downloads succeed cleanly with HTTP 200.
- `https://informesdeis.minsal.cl/SASVisualAnalytics/?reportUri=...` -> **HTTP 302 redirect loop** (`Server: cloudflare`) under non-interactive `urllib`.
- `https://repositoriodeis.minsal.cl/` (root index) -> **HTTP 403 Forbidden** (directory listing disabled), while direct file paths linked from DEIS NinjaTables return HTTP 200 / 206.
- `https://deis.minsal.cl/estadisticas/`, `/datos-abiertos/`, `/manuales-rem/`, `/rem/`, `/serie-rem/` -> **HTTP 404 Not Found** (content lives on `deis.minsal.cl` homepage tabs `#estadisticas`, `#datosabiertos`, `#tableros`).
- `app.powerbi.com/view?r=...` links on `deis.minsal.cl` / `minsal.cl` -> interactive PowerBI dashboards (not raw tabular APIs).
- `Dotación de camas` workbook only covers `2010–2025` as of 2026-12-12 (no separate 2026 annual endowment workbook published yet).

---

## 3. Observed HEC (`111101`) 2024–2026 Official Metrics & Contrast vs `healtheye-lab` PR #32

### 3.1 Binary & Numeric Verification vs `healtheye-lab` (`origin/codex/125-rem20`)

1. **Binary hash reconciliation:** In PR #32 (`calibration/rem20/base.json`), `origin/codex/125-rem20` noted `"Copias locales, sin cotejo binario con datos.gob.cl"` because its sandbox proxy returned HTTP 403. Our direct TLS download from `datos.gob.cl` confirms **exact SHA-256 identity**:
   - `indicadores_rem20_20261125.csv` == `indicadores_rem20_20260725_355540c0.csv`: `355540c029d1ba139f5e5abbca702ef68840635f2f08b83a7257a20272d81085`
   - `diccionario-rem20.xlsx`: `6feebecdce70cf9f850054c37d07a292183747d9df1323084d15abf97be26c9a`
2. **REM20 Area 404 (Jan–Oct 2026) cross-check:** `Indicadores_REM20.csv`, `Estadísticas Hospitalarias Octubre 2026.xlsx`, and PR #32 `calibration/rem20/base.json` match identically:
   - `DIAS_CAMAS_OCUPADAS = 32,226`, `DIAS_CAMAS_DISPONIBLES = 33,511`, `DIAS_ESTADA = 34,746`, `NUMERO_EGRESOS = 3,096`
   - `camas_disponibles` mean (`33,511 / 304`) = `110.233553` (`110.23` in DEIS XLSX), occupancy = `96.17%`, mean stay = `11.222868` days.
3. **Additional Official 2024–2026 Coverage Recovered Beyond PR #32:**
   - **REM20 Full Hospital (`111101`, all areas):**
     - `2024` (144 rows, 12 months): `dias_camas_disponibles = 174,514`, `dias_camas_ocupadas = 153,678`, `egresos = 16,344`, `dias_estada = 144,971` (Area 404: `41,611` avail, `40,604` occ, `3,177` exits, `41,858` stay days, mean `13.175323`).
     - `2025` (144 rows, 12 months): `dias_camas_disponibles = 150,191`, `dias_camas_ocupadas = 137,762`, `egresos = 16,446`, `dias_estada = 133,681` (Area 404: `42,903` avail, `42,519` occ, `4,669` exits, `46,512` stay days, mean `9.961876`).
     - `2026` (120 rows, months 1–10): `dias_camas_disponibles = 127,924`, `dias_camas_ocupadas = 116,414`, `egresos = 12,520`, `dias_estada = 108,853` (`camas_disponibles = 420.8`).
   - **`camas_dotadas` (SNSS Bed Endowment `Dotacion_camas_2010_2025_SNSS.xlsx`):**
     - `2024`: `451` total (`106` in Area 404).
     - `2025`: `451` total (`120` in Area 404) — distinct from `camas_disponibles` (`110.23` in 2026 Jan–Oct).
   - **REM A21 (`SERIE_REM_2024/2025/2026.zip`, `21220100` Elective ORs & Section F Suspensions):**
     - `2024` (12 months): `pabellones_electivos_dotados = 7`, `pabellones_electivos_activos = 5..7` (7 in H2), total elective suspensions (`Col01`) = `497`.
     - `2025` (12 months): `pabellones_electivos_dotados = 6..7`, `pabellones_electivos_activos = 5..7` (`6.5` in Oct), total elective suspensions (`Col01`) = `319`.
     - `2026` (Jan–Oct preliminary): `pabellones_electivos_dotados = 7`, `pabellones_electivos_activos = 5..7` (`6` in Mar–May and Jul–Oct; `7` in Jun, `5` in Feb), plus Urgencia (`21220200`: `3` dotados / `3` activos) and Obstétrico (`21220700`: `1` dotado / `1` activo) = `11` total ORs (`7` elective dotados vs `6` elective activos), total elective suspensions (`Col01`) = `269`.

### 3.2 Engineering Hardening vs PR #32 `build.py`

- PR #32's `calibration/rem20/build.py` is a single-purpose REM20 script (`urlopen` with no explicit `ssl.create_default_context()` check, direct `open(..., 'w')` non-atomic file writes, no REM A21 / `camas_dotadas` separation, and no `metas` vs `observaciones` schema).
- `pmoa/hec_public_data.py` fixes these gaps and also avoids DataLib v2's silent `exit 0` on `0/4` downloads by enforcing non-zero exit codes (`1` or `2`) and atomic `os.replace` preservation.

---

## 4. Verification Outputs

- `python -m py_compile pmoa/hec_public_data.py pmoa/tests/test_hec_public_data.py` -> **exit 0**
- `python -m unittest pmoa/tests/test_hec_public_data.py pmoa/tests/test_jarvis_mailbox.py -v` -> **Ran 17 tests in 0.287s — OK (exit 0)** (7 new tests in `test_hec_public_data.py` + 10 existing tests in `test_jarvis_mailbox.py`)
- `python -m pmoa.hec_public_data --offline-check` -> **exit 0** (`tls_verified: true`, `peer_109101_seen_rows: 1`, `records_count: 2`)
- `python -m pmoa.hec_public_data --probe-online` -> **exit 0** (`probes_total: 13`, `probes_ok: 13`, `ckan_resources_count: 2`, `deis_resources_count: 413`, `rem20_csv_sha256: 355540c029d1ba139f5e5abbca702ef68840635f2f08b83a7257a20272d81085`, `other_establishments_seen_count: 207`, `peer_109101_seen_rows: 943`, `records_count: 408` for `111101` 2024–2026)
