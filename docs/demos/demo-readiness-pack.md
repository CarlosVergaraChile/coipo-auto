# Demo Readiness Pack — AquaEye, PostalEye y QxFlow (COIPO #134)

Guía operativa verificada para lanzar y presentar las demostraciones comerciales locales de **AquaEye**, **PostalEye** y **QxFlow** sin modificar producción ni depender de servicios externos.

---

## Resumen de estado y verificación

| Producto | Repositorio / Rama / PR | Commit verificado | Archivo de entrada principal | Pruebas locales ejecutadas | Suites Playwright/Browser |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **AquaEye** | `CarlosVergaraChile/AquaEye` · `origin/coipo/134-aquaeye` · PR #4 | `51052ea26baaf98b00e8bd741815260ed64ffd8b` | `pmoa/evidence/issue-134/AquaEye.html` (offline) o `decision-desk/index.html` (HTTP) | `14/14` `node --test`, `node --check` (4 archivos), `python offline.py` idéntico a evidencia, HTTP 200 (6 rutas) | No ejecutadas en este host (`playwright` no instalado) |
| **PostalEye** | `CarlosVergaraChile/ingenieriadegestion-web` · `origin/codex/134-postaleye` · PR #4 | `c93a69f0eac99c23fb8763e269c0a0515ab40956` | `postal/index.html?demo` (vía HTTP) | `node --check` (`postal/demo.js` + script inline de `postal/index.html`), modelo Node VM (`BASE` / refuerzo), HTTP 200 (5 rutas) | No ejecutadas en este host (`playwright` no instalado) |
| **QxFlow** | `CarlosVergaraChile/QxFlow` · `origin/coipo/134-demo` · PR #2 + `origin/coipo/117-metricas` · PR #1 | `250a3677d716a364bced003493a9dc78f144eefd` + `162bee75fc1d590976f1113d35ef1f5895a1a097` | `demo/QxFlow.html` | Merge PR #2 + PR #1 limpio, `5/5` `node --test tests/rem20-import.test.mjs`, `node demo/build.mjs` idéntico (`git diff` vacío), `node --check`, HTTP 200 (2 rutas) | No ejecutadas en este host (`playwright` no instalado) |

---

## 1. AquaEye — Decision Desk (Comité de Inversión)

- **Repositorio y PR:** `https://github.com/CarlosVergaraChile/AquaEye.git` — rama `origin/coipo/134-aquaeye` (PR #4, commit `51052ea`).
- **Guion fuente:** `DEMO.md` en la raíz del repositorio.
- **Archivos de entrada verificados:**
  - Versión autónoma en un solo HTML: `pmoa/evidence/issue-134/AquaEye.html` (reproducible en la raíz ejecutando `python offline.py`, que genera `AquaEye.html`).
  - Versión modular ES (`type="module"`): `decision-desk/index.html` + `decision-desk/model.js`, `decision-desk/import-csv.js`, `decision-desk/brief.js`.

### Cómo lanzar la demo localmente
- **Opción A (servidor local HTTP recomendado, evita bloqueos de `file://` y habilita la versión modular):**
  ```sh
  python -m http.server 8128 --bind 127.0.0.1
  ```
  Abrir en el navegador:
  - `http://127.0.0.1:8128/pmoa/evidence/issue-134/AquaEye.html` (HTML autocontenido)
  - o `http://127.0.0.1:8128/decision-desk/` (módulos ES directos)
- **Opción B (archivo único sin servidor):** abrir `pmoa/evidence/issue-134/AquaEye.html` directamente en un navegador que permita archivos locales (`file://`), o generarlo en la raíz con `python offline.py`.

### Resultados de pruebas observados
- `node --test tests/*.test.mjs`: **14/14 aprobadas** (`tests/decision-desk.test.mjs` + `tests/import-csv.test.mjs`).
- `node --check` sobre `decision-desk/model.js`, `decision-desk/import-csv.js`, `decision-desk/brief.js`, script inline de `decision-desk/index.html` y `pmoa/evidence/issue-134/AquaEye.html`: **exit 0**.
- Reproducibilidad `python offline.py`: el `AquaEye.html` generado coincide byte a byte con `pmoa/evidence/issue-134/AquaEye.html` (`SHA-256` LF: `31f8e7812c4350a201bb571868017f19de01c25470f865adb1f8bb8654bc147a`).
- Smoke HTTP local (`python -m http.server 0 --bind 127.0.0.1`): **HTTP 200** en las 6 rutas verificadas y 0 referencias externas o faltantes.
- **Pendiente de entorno:** `tests/offline.mjs` y `tests/browser-smoke.mjs` requieren el paquete Node `playwright` y la variable `CHROMIUM` (no instalados en este host).

### Datos simulados vs. reales y limitaciones
- **Datos 100 % ficticios:** los valores precargados (Alternativa A: ajuste de alimentación USD 10.000/25.000/50.000 beneficio vs. USD 9.000/16.000/30.000 costo; Alternativa B: servicio externo USD 2.000/28.000/65.000 vs. USD 11.000/23.000/38.000) son inventados.
- **Alcance del modelo:** calcula rangos deterministas (`mín - máx` extremos), no intervalos probabilísticos ni Monte Carlo; no contiene pronóstico biológico, conectores, IA generativa ni base de datos. Los resultados observados opcionales calculan una diferencia descriptiva sin atribuir causalidad.
- **Gotcha operativo:** `AquaEye.html` en la raíz **no está versionado en Git**; la copia versionada está en `pmoa/evidence/issue-134/AquaEye.html` (o se genera con `python offline.py`). En Windows con `core.autocrlf`, el checkout CRLF cambia el SHA-256 en disco respecto al hash LF Linux registrado en `pmoa/evidence/issue-134/SHA256SUMS` (la verificación normalizada a LF coincide exactamente).

---

## 2. PostalEye V31 — Decisión de Reparto

- **Repositorio y PR:** `https://github.com/CarlosVergaraChile/ingenieriadegestion-web.git` — rama `origin/codex/134-postaleye` (PR #4, commit `c93a69f`).
- **Guion fuente:** `postal/DEMO.md`.
- **Archivos de entrada verificados:** `postal/index.html` (con query `?demo`), `postal/demo.js`, `postal/demo.css`.

### Cómo lanzar la demo localmente
Desde la raíz del repositorio:
```sh
python -m http.server 8013 --bind 127.0.0.1 --directory postal
```
Abrir en el navegador:
- **Vista demo guiada:** `http://127.0.0.1:8013/index.html?demo`
- **Simulador V31 completo (enlace en pie de demo):** `http://127.0.0.1:8013/index.html`

### Resultados de pruebas observados
- `node --check postal/demo.js` y sintaxis del bloque `<script>` de `postal/index.html`: **exit 0**.
- Validación funcional del motor en Node VM (`simulate`):
  - Escenario base (`40.000` envíos/día, `180` carteros, `3.200` flota): brecha `26.900` envíos sin capacidad, `12.314` entregas efectivas estimadas.
  - Con refuerzo (`+50` carteros, `+2.000` flota): brecha baja a `22.150`, entregas efectivas suben a `16.779` (`+4.465`), coincidiendo con `postal/DEMO.md`.
- Smoke HTTP local (`python -m http.server 0 --bind 127.0.0.1 --directory postal`): **HTTP 200** en `/index.html`, `/index.html?demo`, `/demo.js`, `/demo.css`, `/DEMO.md`; todos los activos relativos existen y no hay dependencias externas.
- **Pendiente de entorno:** `tests/postal_demo.py` requiere Python `playwright` y tiene `executable_path="/usr/bin/chromium"` codificado para Linux (no ejecutable en Windows sin instalar Playwright y adaptar esa ruta).

### Datos simulados vs. reales y limitaciones
- **Todas las cifras son simuladas** (`CorreoRed Chile` referencial). No existe conexión a proveedores externos ni persistencia entre recargas en modo `?demo` (no lee ni escribe `localStorage`).
- **Supuestos y límites del modelo:** las cifras en CLP excluyen inversión y tiempo de implementación. La capacidad de rutas de carteros y la de flota especializada son independientes: subir la flota por encima de `6.000` sin variar carteros no aumenta la cobertura del caso base.
- **Gotcha operativo:** abrir `postal/index.html` **sin `?demo`** carga el simulador V31 completo (con `localStorage`), no la vista demo simplificada; debe usarse siempre `index.html?demo` vía servidor HTTP local.

---

## 3. QxFlow — Planificación Quirúrgica (con compatibilidad REM-20 #117)

- **Repositorio y PRs:** `https://github.com/CarlosVergaraChile/QxFlow.git`
  - Demo standalone: `origin/coipo/134-demo` (PR #2, commit `250a367`)
  - Importador REM-20 multilínea: `origin/coipo/117-metricas` (PR #1, commit `162bee7`)
- **Guion fuente:** `demo/README.md` (política y fuentes en `DATA_SOURCES.md` y `docs/data-policy.md`).
- **Archivo de entrada verificado:** `demo/QxFlow.html` (generado deterministamente desde `demo/template.html` + `src/engine/rem20Engine.ts` mediante `node demo/build.mjs`).

### Cómo lanzar la demo localmente
- **Opción A (servidor local HTTP desde `demo/`):**
  ```sh
  python -m http.server 8080 --bind 127.0.0.1 --directory demo
  ```
  Abrir `http://127.0.0.1:8080/QxFlow.html`.
- **Opción B (archivo único sin servidor):** abrir `demo/QxFlow.html` directamente en un navegador (incluye CSP `default-src 'none'`, estilos y script en línea, cero activos externos).

### Resultados de pruebas observados
- **Compatibilidad PR #2 + PR #1:** merge de `origin/coipo/117-metricas` sobre `origin/coipo/134-demo` limpio sin conflictos (`exit 0`).
- `node --test tests/rem20-import.test.mjs` (sobre el árbol combinado PR #2 + PR #1 y sobre PR #1): **5/5 aprobadas**.
- Reproducibilidad `node demo/build.mjs` (en PR #2 solo y en árbol combinado PR #2 + PR #1): `git diff --exit-code -- demo/QxFlow.html` **exit 0** (salida byte a byte idéntica).
- Validación directa del motor `src/engine/rem20Engine.ts` bajo Node 24 (`4` pabellones, semilla `42`): `antes` `64` realizadas / `5` suspendidas / `35` min espera; `despues` `92` realizadas / `14` suspendidas / `104` min espera (coincide con `demo/README.md`).
- Smoke HTTP local (`python -m http.server 0 --bind 127.0.0.1 --directory demo`): **HTTP 200** en `/QxFlow.html` y `/README.md`; 0 activos relativos faltantes y 0 URLs externas.
- **Pendiente de entorno:** `demo/check.py` requiere Python `playwright` y tiene `executable_path='/usr/bin/chromium'` codificado para Linux. Además, la suite completa React/Vite (`npm run lint` / `tsc --noEmit` / `vite build`) no se ejecutó porque el clon no tiene `node_modules` instalados.

### Datos simulados vs. reales y limitaciones
- **Etiqueta obligatoria visible:** `Escenario simulado con estadísticas públicas de Chile`.
- **Casos y pacientes 100 % sintéticos** (`semilla = 42`, 16 escenarios precalculados para `1` a `8` pabellones). Los valores `3,4 → 5,3` cirugías/día/pabellón corresponden al promedio público de siete hospitales piloto CRR (MINSAL), no a producción observada de un hospital particular.
- **Principio "sin dato" REM-20:** en `demo/QxFlow.html` no se cargaron archivos REM-20 mensuales ni se aplicó escalado de días cama (`total mensual ÷ días del mes × 7`); período, código, ocupación UCI/hospitalaria, estada, pabellones y actividad real permanecen explícitamente como `sin dato`.
- **Limitación de escalado en demo:** al cambiar el selector de pabellones (`1` a `8`), el modelo multiplica el rendimiento de referencia por el número de pabellones (escala la demanda junto con las salas), por lo que no modela agregar un pabellón manteniendo demanda fija.
