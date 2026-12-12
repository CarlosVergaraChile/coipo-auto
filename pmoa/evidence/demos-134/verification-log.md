# Registro de Verificación — Demos AquaEye, PostalEye y QxFlow (COIPO #134)

- **Fecha de verificación:** 2026-12-12
- **Entorno local:** Windows (PowerShell 5.1), Node.js `v24.19.0`, Python `3.12.10`
- **Método de aislamiento:** worktrees separados en modo `detached` sobre los commits remotos sin modificar los repositorios base (`AquaEye`, `ingenieriadegestion-web`, `QxFlow`).

---

## 1. Commits verificados

| Producto | Rama / PR | Commit SHA |
| :--- | :--- | :--- |
| AquaEye | `origin/coipo/134-aquaeye` (PR #4) | `51052ea26baaf98b00e8bd741815260ed64ffd8b` |
| PostalEye | `origin/codex/134-postaleye` (PR #4) | `c93a69f0eac99c23fb8763e269c0a0515ab40956` |
| QxFlow (demo) | `origin/coipo/134-demo` (PR #2) | `250a3677d716a364bced003493a9dc78f144eefd` |
| QxFlow (REM-20) | `origin/coipo/117-metricas` (PR #1) | `162bee75fc1d590976f1113d35ef1f5895a1a097` |

---

## 2. Pruebas unitarias, sintaxis y reproducibilidad de build

### 2.1 AquaEye (`origin/coipo/134-aquaeye`)

```text
> node --test tests/*.test.mjs
✔ rango económico consistente sin Monte Carlo inventado (5.0133ms)
✔ faltan fuentes: nunca inferir confianza (1.8222ms)
✔ favorable solo bajo los supuestos incluso en extremo conservador (0.4013ms)
✔ rechazar rangos invertidos, negativos, no numéricos (1.3028ms)
✔ jamás mezclar NOK/USD o horizontes distintos (1.581ms)
✔ registro observado no atribuye causalidad (0.716ms)
✔ CSV funciona con comillas, números y valores observados (1.0143ms)
✔ rechazar alternativas duplicadas y más de 10 (0.6571ms)
✔ La plantilla contiene dos alternativas válidas, sin datos de empresa (5.5627ms)
✔ Acepta comillas y delimitador punto y coma (1.1036ms)
✔ Rechaza mezclas de moneda, horizonte, filas incompletas (1.7418ms)
✔ Rechaza importes ambiguos 1.000,00 y fórmulas (0.9498ms)
✔ Rechaza CSV grande, duplicados y más de 10 alternativas (0.9896ms)
✔ Rechaza CSV malformado sin alterar otras entradas (0.5275ms)
ℹ tests 14
ℹ suites 0
ℹ pass 14
ℹ fail 0
ℹ cancelled 0
ℹ skipped 0
ℹ todo 0
ℹ duration_ms 174.9045
ExitCode: 0

> node --check decision-desk/model.js        -> exit 0
> node --check decision-desk/import-csv.js   -> exit 0
> node --check decision-desk/brief.js        -> exit 0
> inline <script type="module"> decision-desk/index.html -> syntax OK
> inline <script> pmoa/evidence/issue-134/AquaEye.html  -> syntax OK

> python offline.py
Generated AquaEye.html SHA256 (CRLF disk): 8c16ae7db548327967a473bbfa48c696bb4fc2d515e4b2e81a4a4ea86f3d8b4c
Evidence  AquaEye.html SHA256 (CRLF disk): 8c16ae7db548327967a473bbfa48c696bb4fc2d515e4b2e81a4a4ea86f3d8b4c
Match: True
LF-normalized SHA256: 31f8e7812c4350a201bb571868017f19de01c25470f865adb1f8bb8654bc147a (coincide con pmoa/evidence/issue-134/SHA256SUMS)
```

### 2.2 PostalEye (`origin/codex/134-postaleye`)

```text
> node --check postal/demo.js               -> exit 0
> inline <script> postal/index.html         -> syntax OK

> Verificación del motor simulate() en Node VM (postal/index.html):
PostalEye base backlog: 26900 delivered: 12314 boost backlog: 22150 delivered: 16779
```

Hashes LF verificados respecto a `pmoa/evidence/issue-134/postal.txt`:
- `postal/index.html` LF SHA-256: `a1698129d1d7179d14b0937611ea7da1de9936fe8397cbc7e0a9fa963d44a68a` (coincide)
- `postal/demo.js` LF SHA-256: `bdaf430a06593950ba23c7d8f4b21c382767ff0aec611ecaf64a694f23fcbda3` (coincide)
- `postal/demo.css` LF SHA-256: `75997356ba88109168c517131a73a0e9ffe814f08f7293ec36e1de77cb12e71c` (coincide)
- `postal/DEMO.md` LF SHA-256: `73674830db4ade4e5b80668b80a4f80528a710e86396c7c40f058569fc0cddf9` (coincide)

### 2.3 QxFlow (`origin/coipo/134-demo` PR #2 + `origin/coipo/117-metricas` PR #1)

```text
> PR #1 solo (origin/coipo/117-metricas): node --test tests/rem20-import.test.mjs
✔ el separador dentro de una etiqueta entrecomillada no altera las columnas (6.0237ms)
✔ un campo TSV inicial vacío no desplaza el RUN a una columna pública (0.549ms)
✔ conserva BOM de entrada compatible, comillas dobles y separador chileno (2.2618ms)
✔ un RUN multilínea nunca genera una segunda fila pública (1.3569ms)
✔ rechaza el archivo incompleto si una comilla no se cierra (0.5754ms)
ℹ tests 5
ℹ pass 5
ℹ fail 0
ExitCode: 0

> PR #2 solo (origin/coipo/134-demo): node demo/build.mjs + git diff --exit-code -- demo/QxFlow.html
Original  QxFlow.html SHA256 (CRLF disk): b476d0922f82bffd9634a1f8380fc6f0d275d7f1d6825764fe377957d096fcac
Rebuilt   QxFlow.html SHA256 (CRLF disk): b476d0922f82bffd9634a1f8380fc6f0d275d7f1d6825764fe377957d096fcac
Match: True
git diff exit: 0
LF-normalized SHA256: 6ff3f2a9911119136cbdb8654bda71b78fd1ded772fcfea5073a2840cca39229 (coincide con pmoa/evidence/issue-134/check.txt)

> Merge temporal PR #2 + PR #1 (git merge --no-commit --no-ff origin/coipo/117-metricas):
Automatic merge went well; stopped before committing as requested (Merge exit: 0)
> node --test tests/rem20-import.test.mjs -> 5/5 pass (0 fail, exit 0)
> node demo/build.mjs && git diff --exit-code -- demo/QxFlow.html -> exit 0

> node --check demo/build.mjs               -> exit 0
> inline <script> demo/QxFlow.html          -> syntax OK
> Node 24 TypeScript import src/engine/rem20Engine.ts (4 rooms, semilla 42):
4 rooms antes: 64 5 35 despues: 92 14 104
```

---

## 3. Smoke checks HTTP 200 y verificación de activos relativos

Ejecutado mediante `python -m http.server 0 --bind 127.0.0.1` por cada directorio de demo, consultado vía `urllib.request` (sin proxy para loopback) y detenido limpiamente al finalizar cada lote.

```text
=== 1. HTTP 200 Smoke Checks ===
[AquaEye] HTTP 200 /pmoa/evidence/issue-134/AquaEye.html (27003 bytes, text/html) LF-SHA256=31f8e7812c43...
[AquaEye] HTTP 200 /decision-desk/index.html (16481 bytes, text/html) LF-SHA256=b6ba10f05f4d...
[AquaEye] HTTP 200 /decision-desk/model.js (4596 bytes, text/javascript) LF-SHA256=d4d7802a2785...
[AquaEye] HTTP 200 /decision-desk/import-csv.js (3854 bytes, text/javascript) LF-SHA256=f37aca633fe5...
[AquaEye] HTTP 200 /decision-desk/brief.js (2080 bytes, text/javascript) LF-SHA256=d29848dbf3b2...
[AquaEye] HTTP 200 /DEMO.md (1734 bytes, text/markdown) LF-SHA256=9b1bafa57f33...
[PostalEye] HTTP 200 /index.html (56171 bytes, text/html) LF-SHA256=a1698129d1d7...
[PostalEye] HTTP 200 /index.html?demo (56171 bytes, text/html) LF-SHA256=a1698129d1d7...
[PostalEye] HTTP 200 /demo.js (6992 bytes, text/javascript) LF-SHA256=bdaf430a0659...
[PostalEye] HTTP 200 /demo.css (3290 bytes, text/css) LF-SHA256=75997356ba88...
[PostalEye] HTTP 200 /DEMO.md (1833 bytes, text/markdown) LF-SHA256=73674830db4a...
[QxFlow] HTTP 200 /QxFlow.html (10836 bytes, text/html) LF-SHA256=6ff3f2a99111...
[QxFlow] HTTP 200 /README.md (1889 bytes, text/markdown) LF-SHA256=c840979c9e80...

=== 2. Relative Asset & External Network Reference Checks ===
AquaEye/decision-desk/index.html: relative=['./brief.js', './import-csv.js', './model.js'] missing=[] external=[]
AquaEye/pmoa/evidence/issue-134/AquaEye.html: relative=[] missing=[] external=[]
PostalEye/postal/index.html: relative=['./demo.js'] missing=[] external=[]
PostalEye/postal/demo.js: relative=['./demo.css', './index.html'] missing=[] external=[]
QxFlow/demo/QxFlow.html: relative=[] missing=[] external=[]

=== 3. Inline Script Syntax Checks (node --check) ===
AquaEye decision-desk/index.html: ok=True (syntax OK)
AquaEye AquaEye.html: ok=True (syntax OK)
PostalEye postal/index.html: ok=True (syntax OK)
QxFlow demo/QxFlow.html: ok=True (syntax OK)
```

---

## 4. Hallazgos y limitaciones detectadas durante la verificación

1. **Suites Playwright no ejecutadas localmente:** `playwright` no está instalado en Python ni en Node en este equipo Windows (`ModuleNotFoundError: No module named 'playwright'`, `ERR_MODULE_NOT_FOUND`). Adicionalmente, `tests/postal_demo.py` (línea 57) y `demo/check.py` (línea 8) fijan `executable_path='/usr/bin/chromium'` (ruta Linux). Por ello, las pruebas E2E de navegador quedan referenciadas únicamente por la evidencia upstream de cada PR y no se re-ejecutaron en este host.
2. **Chequeo completo TypeScript/Vite en QxFlow:** `npm run lint` (`tsc --noEmit`) y `vite build` no se ejecutaron porque el repositorio clonado no tiene `node_modules` ni `tsc` global; sí se ejecutó `src/engine/rem20Engine.ts` directamente con Node `v24.19.0`.
3. **Diferencia CRLF en checkout Windows vs. hashes LF upstream:** al hacer checkout en Windows, los archivos de texto tienen `\r\n`, lo que cambia el SHA-256 crudo respecto a los `SHA256SUMS` / `postal.txt` / `check.txt` generados en Linux; al normalizar a `\n`, todos los archivos verificados coinciden exactamente.
4. **Convención de arranque en PostalEye y AquaEye:**
   - En `PostalEye`, `postal/index.html` sin `?demo` abre el simulador V31 completo con `localStorage`; la demo requiere `?demo` y servidor HTTP.
   - En `AquaEye`, `AquaEye.html` no existe en la raíz del repo hasta ejecutar `python offline.py`; el artefacto versionado está en `pmoa/evidence/issue-134/AquaEye.html`.
