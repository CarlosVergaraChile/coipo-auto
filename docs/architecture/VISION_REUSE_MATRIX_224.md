# Matriz de Reutilización Multisectorial — Ecosistema Vision (`#224` / `#225`)

**Fecha:** 2026-12-19  
**Clasificación:** Público / técnico (rutas de código y contratos verificados; cero datos de clientes, cero PII).  
**Objetivo:** Consolidar lo verificado en código real antes de desarrollar nuevas plataformas, preservando motores probados y separando fronteras de marca/IP.

## 1. Inventario Verificado a Nivel de Código

| Activo / Repositorio | Visibilidad | Estado real verificado | Rutas clave inspeccionadas | Motor / Tecnología | Pruebas verificadas | Contrato entrada / salida | Frontera IP / Marca |
|---|---|---|---|---|---|---|---|
| **`healtheye-lab`** | Privado | Motor activo (CP-SAT + DES + UI visual) | `STATE.md`, `HealthEye-Visual-20.3.html`, `decision201.js`, `brief203.js`, `calibration/rem20/*` | JS autocontenido + Python (`CP-SAT` / `DES`) | Documentadas en `STATE.md`: OPS-01 7/7, DATA-01 10/10, UX 36/36, Node 10/10, R7 31/31 | CSV/JSON clínico sintético/agregado → KPIs pabellones, camas, listas de espera | Ingeniería de Gestión SpA (propio; no tocar `/healtheye/` original) |
| **`AquaEye`** | Público | Demo autónoma y validadores deterministas | `decision-desk/model.js`, `decision-desk/import-csv.js`, `decision-desk/brief.js`, `decision-desk/index.html`, `docs/FICHA_TECNICA.md` | JS modular offline + CSV validator | `tests/decision-desk.test.mjs`, `tests/import-csv.test.mjs`, `tests/browser-smoke.mjs` (`14/14` en `FICHA_TECNICA.md`) | CSV (`;` / comillas, sin fórmulas) → rangos conservador/central/optimista + CSV | Ingeniería de Gestión SpA (salmonicultura; datos demo ficticios) |
| **`salmon`** | Privado | Calibración y arquitectura modular HealthEye | `docs/health/HEALTHEYE-REUSE-ARCHITECTURE.md`, `calibration/ingest.js`, `calibration/data_dictionary.md`, `assumptions/base.yaml` | YAML + JS ingesta + documentación | Workflows CI en `.github/workflows/` (`market-library-qa.yml`, `portfolio-browser-qa.yml`) | Plantilla CSV empresa + diccionario → escenarios calibrables | Verificar frontera de marca antes de uso comercial externo |
| **`ingenieriadegestion-web/postal`** | Privado | Simulador operacional V31 offline | `postal/index.html`, `postal/demo.js`, `postal/FICHA_TECNICA.md`, `tests/postal_demo.py`, `tests/postal_demo_node.mjs` | JS (`simulate(inp)` sin mutar `localStorage` en `?demo`) | `tests/postal_demo.py` + `tests/postal_demo_node.mjs` | Parámetros diarios/flota/escenario → backlog, entregas, resultado CLP, SLA %, lead time h, CSV | Ingeniería de Gestión SpA (PostalEye V31; ruta histórica en respaldo no define titularidad) |
| **`gl-strategic-engine`** | Público | Núcleo modular JS/Node multivertical | `engine.js`, `chassis.js`, `body.js`, `core/simulation.js`, `verticals/{finops,it_staffing,retail}/*`, `server.js` | Node.js / JS | Sin suite automatizada identificada en inspección superficial | Config vertical + parámetros → simulación HTML por vertical | **Alerta de marca:** rotulado bajo **GL Strategic** — requerir acuerdo escrito antes de reutilizar comercialmente |
| **`shared-libs`** | Público | Utilidades mínimas compartidas | `go.mod`, `package.json`, `python/educore/models.py` | Go / Node / Python | No se asume motor matemático | Modelos de dominio generales (`educore`) | Revisar titularidad y dependencia antes de acoplar |
| **`coipo-auto` · `pilots/loss_audit_224`** | Público | Piloto sintético SQL (PR `#235`, CI verde) | `pilots/loss_audit_224/synthetic_data.py`, `audit_engine.py`, `test_loss_audit.py` | `DuckDB 2.0.1` (MIT) + paridad `SQLite3` | `4/4 unittest OK`, `50/50 TP`, `0 FP`, `Precision/Recall/F1=1.0`, `FPR=0.0` | `contracts`, `purchase_orders`, `invoices_receipts` → hallazgos CLP + `manifest_sha256` | Ingeniería de Gestión SpA (100% sintético, 0 PII) |
| **`coipo-auto` · `pilots/loss_audit_224_web`** | Público | App offline sin backend (este PR) | `pilots/loss_audit_224_web/index.html`, `test_web_parity.mjs` | JS cliente puro (sin CDN, sin `fetch()`) | Paridad exacta vs `DuckDB 2.0.1` (`50` hallazgos, `$106.661.395 CLP`) + control limpio `0 FP` | 3 CSV locales (`;` o `,`) o demo sintética → tabla auditada, CSV seguro, JSON + SHA-256 | Ingeniería de Gestión SpA (privacidad por diseño Ley 21.719) |

## 2. Tres Patrones Reutilizables Estandarizados (Sin Nueva Plataforma)

1. **Ingesta CSV Local Segura (sin backend):**
   - Estandariza lo ya probado en `AquaEye/decision-desk/import-csv.js` y `pilots/loss_audit_224_web/index.html`: detección automática `;`/`,`, soporte RFC 4180, normalización ISO de fechas, rechazo/neutralización de fórmulas CSV (`=`, `+`, `-`, `@`, `\t`, `\r`) y `escapeHtml()` en toda celda DOM.
   - Permite ofrecer diagnósticos preliminares sin recibir bases personales en servidores propios (**Ley N° 21.719**).
2. **Motor Determinista + Paridad Dual (CLI ↔ Navegador):**
   - `pilots/loss_audit_224` (`DuckDB 2.0.1` / `SQLite3`) y `pilots/loss_audit_224_web` (`JS`) comparten exactitud al peso sobre la misma semilla `20261219`.
   - `PostalEye V31` separa simulación pura (`simulate(inp)`) del modo `?demo` sin efectos laterales en `localStorage`.
3. **Simulación Discreta y Reoptimización Prescriptiva:**
   - `healtheye-lab` concentra la lógica probada de agenda quirúrgica dinámica (`CP-SAT` + `DES`) y `salmon/docs/health/HEALTHEYE-REUSE-ARCHITECTURE.md` define el contrato común para módulos de consultas/boxes e imagenología.

## 3. Hoja de Ruta de Integración Incremental (`$0` gasto adicional)

| Fase | Acción mínima verificable | Prerrequisito |
|---|---|---|
| **Fase 1 (hecha en #235 + este PR)** | Motor `DuckDB`/`SQLite3` (`pilots/loss_audit_224`) + `AuditEye` offline sin backend (`pilots/loss_audit_224_web`) + `docs/capabilities/registry.csv` | Ninguno (100% sintético) |
| **Fase 2 (piloto sectorial aislado)** | Adaptar esquema CSV de `AuditEye` para perfiles **Salud** (insumos/implantes) y **Acuicultura** (alimento/redes) mediante mapeo de columnas sin bifurcar reglas | Datos anonimizados bajo acuerdo y revisión comercial |
| **Fase 3 (motores analíticos)** | Evaluar `Pandera` (esquemas), `Splink` (deduplicación proveedores) y `StatsForecast` (series temporales) solo donde SQL determinista no baste | Evidencia real de brecha sobre baseline SQL |
| **Compuerta de marca/IP** | Mantener separados activos de `Ingeniería de Gestión SpA` respecto de repositorios/materiales rotulados `GL Strategic` (`gl-strategic-engine`) | Acuerdo escrito previo a comercialización |
