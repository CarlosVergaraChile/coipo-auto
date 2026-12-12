# Fichas Comerciales: AquaEye & PostalEye (#134, #133, #141)

Este documento consolida las fichas comerciales operables de **AquaEye** y **PostalEye** basadas exclusivamente en las entregas verificadas de la issue `#134`. Mantiene la separación estricta entre **evidencia verificada**, **demos simuladas** e **hipótesis comerciales no aprobadas**.

---

## Parte A · AquaEye — Decision Desk de Sensibilidad Económica y Sobrecostos

### 1. Referencia verificada de repositorio y PR
- **Repositorio:** `CarlosVergaraChile/AquaEye`
- **Rama / PR de entrega:** `origin/coipo/134-aquaeye` (**PR #4** para COIPO `#134`; reutiliza `decision-desk/` y pruebas de **PR #3** `db1bc51` sin alterar landing ni flujo de despliegue).
- **Commits inspeccionados:** `01fdc86`, `fa6cd4d`, `51052ea`.
- **Artefactos verificables:** `DEMO.md`, `offline.py`, `decision-desk/index.html`, `decision-desk/model.js`, `decision-desk/import-csv.js`, `decision-desk/brief.js`, `pmoa/evidence/issue-134/AquaEye.html`.
- **Pruebas verificadas (`pmoa/evidence/issue-134/tests.txt`):**
  - `node --test tests/*.test.mjs`: **14/14 PASS** (validación de rangos `mínimo <= base <= máximo`, rechazo de montos negativos/invertidos, rechazo de mezcla de monedas o horizontes, validación estricta de CSV e inmunidad ante inyección de fórmulas, exigencia obligatoria de fuente).
  - Playwright Chromium E2E offline en **390px** y **1366px**: carga, comparación, sobrecosto, importación CSV, registro de resultado observado, exportación CSV/TXT y restablecimiento **PASS**.

### 2. Problema y comprador objetivo
- **Problema:** Los equipos de operaciones y finanzas en acuicultura evalúan intervenciones (p. ej. cambio de estrategia alimentaria vs servicio externo) comparando promedios optimistas, ocultando el riesgo de pérdida ante sobrecostos y mezclando supuestos sin fuente verificable ni horizonte homogéneo.
- **Comprador objetivo:** Gerencia de Operaciones, Gerencia de Finanzas / Control de Gestión, Planificación Productiva en empresas salmoneras o acuícolas (con foco inicial en **relaciones existentes / propiedad confirmada**).

### 3. Qué hace la demo verificada (y qué NO hace)
- Compara de 1 a 10 alternativas bajo **una sola moneda** (`CLP`, `USD`, `NOK`, `EUR`) y **un solo horizonte** (p. ej. `12 meses`).
- Calcula neto conservador (`beneficio_min - costo_max`), neto base y neto optimista (`beneficio_max - costo_min`), además de un **choque de sobrecosto (+50 %)** y cálculo del **punto de empate**.
- Clasifica automáticamente cada alternativa (`EVIDENCIA_PENDIENTE`, `NO_FAVORABLE_EN_ESCENARIOS`, `FAVORABLE_BAJO_SUPUESTOS`, `INCIERTO`) y permite registrar un **resultado observado** al cierre del piloto.
- **Guardrail simulado vs real:** Los valores de `DEMO.md` (Intervención A neto base USD 9.000 vs Intervención B neto base USD 5.000; choque +50 % que lleva costo A de USD 16.000 a USD 24.000; empate en +25 % / USD 20.000) son **100 % ficticios**. Los rangos combinan extremos ingresados por el usuario, **no son probabilidades ni Monte Carlo**, no predicen biología ni reemplazan la evaluación sanitaria o de bienestar animal.

### 4. Datos mínimos requeridos del cliente
Archivo CSV (máximo 100 KB, hasta 10 alternativas, punto decimal `.` y separador `;` o `,`) con las 11 columnas exactas del contrato `decision-desk/import-csv.js`:
`alternativa;moneda;horizonte;beneficio_min;beneficio_base;beneficio_max;costo_min;costo_base;costo_max;fuente;supuestos`  
*(Toda fila sin `fuente` es rechazada por el importador; ninguna demo pública puede incluir cifras confidenciales reales.)*

### 5. Nota sobre hipótesis comerciales
Los rangos de referencia discutidos en cartera (`UF 120–250` diagnóstico, `UF 350–700` piloto por hitos, `UF 80–220/mes` continuidad) son **hipótesis comerciales NO aprobadas**. No constituyen oferta ni tarifa autorizada.

### 6. Brief de Acercamiento AquaEye (Borrador)

> **`[BORRADOR INTERNO — NO ENVIAR SIN APROBACIÓN HUMANA]`**

**Asunto:** Herramienta auditable para comparar intervenciones operacionales y sensibilidad a sobrecostos (`AquaEye`)  
**Destinatario:** `[Nombre y Cargo — Gerencia Operaciones / Finanzas]`  
**Remitente:** Carlos Vergara del Río (`[Canal autorizado]`)

Estimado/a `[Nombre]`:

Comparto una breve propuesta para revisar decisiones operacionales donde suelen compararse alternativas con presupuestos cerrados pero alta incertidumbre en costos y beneficios.

Preparamos una versión autónoma de **AquaEye Decision Desk** (funciona localmente en navegador sin conexión ni entrega de datos a terceros) que permite cargar en formato CSV hasta 10 alternativas bajo una misma moneda y horizonte, mostrar el rango conservador/base/optimista, probar choques de sobrecosto (por ejemplo +25 % o +50 % para ver dónde cambia la decisión) y exigir que cada cifra declare su fuente antes de pasar a comité.

Los ejemplos cargados en la demostración son sintéticos; nuestra propuesta es realizar una sesión de trabajo de 20 minutos para cargar un caso real acotado con sus propios supuestos de costo/beneficio y evaluar si aporta valor iniciar un diagnóstico o piloto con métricas observadas al cierre.

Atentamente,  
Carlos Vergara del Río  
`[Firma / Contacto autorizado]`

> **`[FIN BORRADOR INTERNO — NO ENVIAR SIN APROBACIÓN HUMANA]`**

---

## Parte B · PostalEye — Simulador V31 de Capacidad de Reparto y Comparación CSV

### 1. Referencia verificada de repositorio y PR
- **Repositorio:** `CarlosVergaraChile/ingenieriadegestion-web`
- **Rama / PR de entrega:** `origin/codex/134-postaleye` (**PR #4** para COIPO `#134`, sobre base **PR #1** `e1cb643`; no modifica portada raíz `index.html` ni `/cartera/`).
- **Commits inspeccionados:** `ed6c14a`, `c93a69f`.
- **Artefactos verificables:** `postal/DEMO.md`, `postal/index.html` (vista `?demo` y simulador completo sin `?demo`), `postal/demo.js`, `postal/demo.css`, `tests/postal_demo.py`.
- **Pruebas verificadas (`pmoa/evidence/issue-134/postal.txt`):**
  - `node --check postal/demo.js` y `git diff --cached --check` OK.
  - Playwright Chromium offline (`tests/postal_demo.py`) en **1440px, 820px, 390px y 320px**: carga aislada sin peticiones externas, verificación de 3 escenarios, exportación CSV comparativa, reinicio, ausencia de persistencia indebida en `localStorage` y retorno al simulador completo V31 **PASS**.

### 2. Problema, comprador y priorización
- **Problema:** En operación postal y de última milla, aumentar dotación de flota o carteros sin distinguir qué canal limita realmente el volumen genera sobrecostos y brechas de reparto sin resolver (por ejemplo, ampliar flota especializada cuando el cuello está en rutas de carteros).
- **Comprador objetivo:** Gerencia de Operaciones Postales, Planificación de Red / Distribución, Control de Gestión Logística.
- **Prioridad vigente:** **Correos** (relación prioritaria). Si se evaluara adaptar la lógica de capacidad/flujo para cuentas externas de infraestructura o sanitarias (**Intervial**, **Aguas Andinas**, **Aguas del Valle**), queda **bloqueado cualquier acercamiento** hasta contar con verificación oficial de enlaces públicos vigentes y validación de caso de uso específico.

### 3. Qué hace la demo V31 (y qué NO hace)
- Compara simultáneamente un plan de **referencia** y un plan **propuesto** en 3 escenarios (`base` Día habitual 40.000 envíos, `peak` Alta demanda 65.000 envíos, `distribution` Reparto restringido), ajustando en vivo `carteros activos` (40–500) y `flota especializada` (500–20.000 envíos/día).
- Calcula brecha sin capacidad, entregas efectivas estimadas, delta de resultado diario en CLP, cuello dominante (rutas de carteros vs flota) y descarga **CSV comparativo** (`PostalEye_V31_simulacion.csv`).
- **Guardrail simulado vs real:** Todas las cifras visibles en la demo —incluyendo en Día habitual `26.900 → 22.150` sin capacidad (`32,8 % → 44,6 %` cobertura y `+4.465` entregas efectivas al sumar 50 carteros y 2.000 cupos de flota) y en Alta demanda `50.750 → 46.000` sin capacidad (`13.395 → 17.860` entregas, resultado base `CLP 8.742.330`)— **son 100 % simuladas**. El resultado diario en CLP **excluye inversión (CAPEX) y tiempo de implementación**; requiere validación con tasas, productividad y costos reales de ruta antes de tomar decisiones operativas.

### 4. Datos mínimos requeridos del cliente
Para calibrar el simulador completo V31 (`postal/index.html` carga CSV):
- **Operación y volúmenes:** `dailyVolume` (envíos/día), `massShare` (% carga masiva), `preclassified` (%), `manifestQuality` (%).
- **Sucursales y clasificación:** `branchDaily`, `ocrAuto` (%), `ocrManualOps`, `classOps`.
- **Distribución:** `carters` (dotación activa), `deliveryRate` (% entrega efectiva), además de capacidad real de flota especializada y estructura local de costos unitarios (mano de obra, transporte, reintentos, almacenamiento y mermas).

### 5. Nota sobre hipótesis comerciales
Las bandas de referencia `UF 120–250` (diagnóstico), `UF 350–700` (piloto por hitos) y `UF 80–220/mes` (continuidad) son **hipótesis comerciales NO aprobadas** y no deben presentarse como precio aprobado sin autorización previa de Carlos.

### 6. Brief de Acercamiento PostalEye — Correos (Borrador)

> **`[BORRADOR INTERNO — NO ENVIAR SIN APROBACIÓN HUMANA]`**

**Asunto:** Simulador comparativo de capacidad de reparto y cuellos de distribución (`PostalEye V31`)  
**Destinatario:** `[Nombre y Cargo — Operaciones / Distribución Correos]`  
**Remitente:** Carlos Vergara del Río (`[Canal autorizado]`)

Estimado/a `[Nombre]`:

Junto con saludar, compartimos una actualización de **PostalEye (motor V31)** orientada a comparar rápidamente escenarios de dotación de carteros frente a capacidad de flota especializada en días habituales y de alta demanda.

La demostración local funciona de manera aislada en navegador, compara plan de referencia contra refuerzo, identifica cuándo el cuello está en rutas vs flota y exporta la comparación en CSV para revisión de operaciones y finanzas. Todas las cifras precargadas son simuladas y el cálculo excluye inversión inicial hasta calibrarlo con parámetros reales.

Proponemos una reunión breve de 20 minutos para revisar el simulador con sus volúmenes y tasas reales de ruta (en formato agregado, sin datos de clientes finales) y evaluar un diagnóstico acotado de calibración.

Atentamente,  
Carlos Vergara del Río  
`[Firma / Contacto autorizado]`

> **`[FIN BORRADOR INTERNO — NO ENVIAR SIN APROBACIÓN HUMANA]`**
