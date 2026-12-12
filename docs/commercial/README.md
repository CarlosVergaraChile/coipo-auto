# Paquete Maestro de Traspaso Comercial (Handover #141, #131, #133, #126, #134)

**Destinatarios:** ChatGPT (dirección estratégica y validación) y Carlos Vergara del Río (aprobación humana y decisión comercial).  
**Motivo del traspaso:** El flujo `work` no cuenta con un demonio automatizado activo sobre la issue `#141`, por lo que este paquete consolida el estado técnico verificado, las fichas comerciales operables, el protocolo de piloto y la lista de decisiones pendientes para continuidad humana y estratégica sin inventar clientes, precios aprobados ni resultados clínicos.

---

## 1. Regla de Separación Obligatoria (Evidencia vs Simulación vs Hipótesis)

Toda conversación, presentación o propuesta derivada de este paquete **debe distinguir explícitamente** tres planos:

| Nivel | Qué incluye en este paquete | Regla de uso |
| :--- | :--- | :--- |
| **1. Evidencia verificada real** | Código versionado, pruebas unitarias/E2E en Chromium offline, hashes SHA-256, actas `DEC-LAB-07/08/09`, registros secundarios DEIS REM-20 (`hospital.csv` 1.840 filas, área 404 ene–oct 2026) y contratos de datos (`hospital_intake.v1.json`). | Puede citarse como capacidad técnica comprobada en repositorio, indicando exactamente su alcance y limitaciones (ej. falta cotejo binario de REM-20 con `datos.gob.cl`; área 404 mezcla casos médicos y quirúrgicos). |
| **2. Resultados de demo simulados** | Escenarios sintéticos de `HealthEye-Visual-20.3.html`, `QxFlow.html` (semilla 42, promedios de 7 hospitales piloto CRR `3,4 → 5,3`), `hel_v10_ops_01` (semilla 42: +5.402.000 CLP GRD bruto / +3.052.000 CLP margen contable delta sintético), `AquaEye.html` (USD 9.000 vs USD 5.000 ficticios) y `PostalEye V31` (40.000 / 65.000 envíos simulados). | **Nunca presentar como ahorros garantizados, producción hospitalaria observada ni cotización real.** Deben exhibir siempre la etiqueta de escenario simulado/sintético. |
| **3. Hipótesis comerciales no aprobadas** | Cualquier rango de precios o modalidad comercial —incluyendo las referencias de trabajo `UF 120–250` (diagnóstico), `UF 350–700` (piloto por hitos) y `UF 80–220/mes` (continuidad)—, así como oportunidades externas sin enlace oficial verificado. | **NO son precios aprobados ni tarifas vigentes.** Son hipótesis internas sujetas a validación y aprobación expresa de Carlos antes de enviarse a cualquier tercero. |

> **Advertencia de envío y privacidad:** Todo borrador de carta o mensaje incluido en esta carpeta lleva el marcador **`[BORRADOR INTERNO — NO ENVIAR SIN APROBACIÓN HUMANA]`**. Ningún agente está autorizado a enviar correos, contactar prospectos ni publicar despliegues sin autorización explícita de Carlos. Prohibido ingresar datos personales identificables (RUT/RUN, ficha clínica, nombres de pacientes) en demostraciones o archivos compartidos (Ley N° 20.584 y Ley N° 21.719).

---

## 2. Matriz de Productos y Evidencia Verificada

| Producto | Repositorio y rama/PR verificado | Artefacto demo y evidencia P3 | Comprador objetivo | Dolor operativo que aborda | Datos mínimos requeridos del cliente | Estado real vs demo | Documento detalle |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **HealthEye** | `CarlosVergaraChile/healtheye-lab` (`origin/codex/124-informe`, `origin/feat/30-visual-20.3`) | `HealthEye-Visual-20.3.html` (24 meses, PDF/CSV); `hel_v10_data_01`; `hel_v10_ops_01`; `demo/v10/` (Three.js/WebGL); `r7_2a2/CERTIFICACION_R7_2A2.md` | Dirección Médica, Subdirección de Operaciones/Pabellón, Control de Gestión/Finanzas | Listas de espera quirúrgicas bloqueadas por camas/URPA/UCI, suspensiones evitables y evaluación CAPEX/OPEX sin trazabilidad. | Snapshot agregado y seudonimizado (`hospital_intake.v1.json`): capacidades OR/URPA/UCI/WARD, turnos, lista espera opaca (`PAC-`), censo (`CEN-`), estancias y costos reales locales. | Motor y contratos probados con datos sintéticos; REM-20 área 404 HEC usado solo como proxy exploratorio de estancia (`11,222868` días). Bloque 2B cerrado. | [healtheye-qxflow-pilot-pack.md](./healtheye-qxflow-pilot-pack.md) |
| **QxFlow** | `CarlosVergaraChile/QxFlow` (`origin/coipo/134-demo`, compatible con PR #1 `162bee7`) | `demo/QxFlow.html` offline; `src/engine/rem20Engine.ts`; `pmoa/evidence/issue-134/check.txt` (5/5 tests + Chromium 1440/390/320px) | Subdirección Quirúrgica, Jefatura de Pabellones, Dirección Hospitalaria | Dificultad para anticipar el impacto de ampliar programación (p. ej. referencia CRR `3,4 → 5,3`) sobre suspensiones, espera y cuellos de camas. | Tabla agregada REM-20 o series semanales agregadas de pabellones activos, cirugías por día hábil, suspensiones y ocupación UCI/sala (sin RUT/RUN). | Demo autónoma verificada con semilla 42 y promedios CRR de 7 hospitales piloto. Campos de pabellones/actividad en `sin dato` hasta cargar serie oficial local. | [healtheye-qxflow-pilot-pack.md](./healtheye-qxflow-pilot-pack.md) |
| **AquaEye** | `CarlosVergaraChile/AquaEye` (`origin/coipo/134-aquaeye`, PR #4 sobre `decision-desk/` de PR #3 `db1bc51`) | `pmoa/evidence/issue-134/AquaEye.html` offline; `tests/decision-desk.test.mjs` + `import-csv.test.mjs` (14/14 PASS); Chromium 390/1366px | Gerencia de Operaciones, Finanzas, Planificación Productiva (acuicultura/salmonicultura) | Decisiones de intervención evaluadas con cifras puntuales optimistas, sin visibilizar pérdidas ante sobrecostos ni exigir trazabilidad de fuentes. | CSV estricto en una sola moneda y horizonte (`alternativa;moneda;horizonte;beneficio_min/base/max;costo_min/base/max;fuente;supuestos`), máx. 10 alternativas. | Decision Desk verificado offline con 2 alternativas ficticias y sensibilización de sobrecosto (+50 % / empate +25 %). No es modelo biológico ni financiero predictivo. | [aquaeye-postaleye-commercial-sheets.md](./aquaeye-postaleye-commercial-sheets.md) |
| **PostalEye** | `CarlosVergaraChile/ingenieriadegestion-web` (`origin/codex/134-postaleye`, PR #4 sobre base PR #1 `e1cb643`) | `postal/index.html?demo` (vista aislada V31 + simulador completo); `pmoa/evidence/issue-134/postal.txt` (Chromium 1440/820/390/320px) | Gerencia de Operaciones Postales, Logística de Distribución y Última Milla | Brecha de cobertura diaria y desbalance entre dotación de carteros y flota especializada bajo demanda base o peak. | CSV opcional de calibración (`dailyVolume`, `massShare`, `preclassified`, `manifestQuality`, `branchDaily`, `ocrAuto`, `ocrManualOps`, `classOps`, `carters`, `deliveryRate`) + costos unitarios reales. | Demo V31 verificada offline (3 escenarios y exportación CSV). Todas las cifras son simuladas y el resultado CLP diario excluye inversión e implementación. | [aquaeye-postaleye-commercial-sheets.md](./aquaeye-postaleye-commercial-sheets.md) |

---

## 3. Priorización de Cartera y Compuerta de Validación Externa

### Prioridad 1 — Relaciones existentes y propiedad confirmada (listo para revisión de borradores)
1. **Hospital El Carmen de Maipú (HEC) / Instituto (HealthEye + QxFlow):** Ya existe calibración exploratoria con registros secundarios REM-20 DEIS `111101` (`calibration/rem20/`) y protocolo listo para validación retrospectiva con datos locales anonimizados.
2. **Hospital Clínico Universidad de Chile (HealthEye + QxFlow):** Relación prioritaria para contraste metodológico de capacidad quirúrgica y gestión de listas de espera bajo política estricta de datos agregados.
3. **Correos / operación postal vinculada (PostalEye V31):** Relación prioritaria directa para calibración con volúmenes reales de admisión, clasificación, carteros y flota.
4. **Concesiones y operaciones de propiedad confirmada de Carlos Vergara del Río:** Aplicables para evaluación interna mediante el formato de decisión por rangos (`AquaEye Decision Desk`) o capacidad operativa. *(Exclusión estricta: nunca intervenir repositorios o cuentas vinculadas a Carlos Solar ni proyectos de propiedad incierta.)*

### Prioridad 2 — Cuentas públicas / externas sujetas a verificación oficial previa (BLOQUEADAS para outreach)
Las siguientes organizaciones requieren **validación previa de enlaces oficiales vigentes** (portales institucionales, Mercado Público, licitaciones públicas o bases de transparencia verificables) **antes** de redactar propuestas personalizadas o iniciar cualquier contacto:
- **Hospital Dr. Sótero del Río** (salud pública — requiere vínculo oficial/contraparte verificada).
- **Hospital Barros Luco Trudeau** (salud pública — requiere vínculo oficial/contraparte verificada).
- **Intervial** (concesiones viales — requiere vínculo/necesidad y ficha oficial verificada).
- **Aguas Andinas** (sanitaria — requiere vínculo/licitación oficial verificada).
- **Aguas del Valle** (sanitaria — requiere vínculo/licitación oficial verificada).

---

## 4. Cadencia Comercial Propuesta por Hitos

Para evitar promesas de resultados no medidos y acotar el riesgo del cliente, la cadencia propuesta se estructura en tres etapas secuenciales con compuerta de salida entre cada una:

1. **Etapa 1 · Diagnóstico acotado (2 a 3 semanas)**
   - **Objetivo:** Ingestar datos agregados/anonimizados del cliente, establecer línea base auditable y ejecutar validación retrospectiva ("replay") sobre historia real.
   - **Entregable:** Informe de brechas de datos, tablero calibrado en modo local/aislado y definición conjunta de KPIs de piloto.
   - **Compuerta de avance:** Si los datos mínimos no permiten calibrar o el diagnóstico muestra que la restricción no es modelable por la herramienta, se cierra el diagnóstico sin compromiso de piloto.
2. **Etapa 2 · Piloto por hitos (4 a 8 semanas)**
   - **Objetivo:** Operar comparación controlada entre programación habitual y escenarios alternativos (sin modificar sistemas productivos clínicos/operativos críticos), contrastando semanalmente contra resultados observados.
   - **Entregable:** Bitácora de hitos cumplidos, conciliación de métricas reales vs simuladas (incluyendo registro de variación descriptiva) y caso económico validado con Finanzas del cliente.
   - **Compuerta de avance:** Solo se habilita continuidad si se cumplen los criterios de éxito acordados en el acta de inicio del piloto.
3. **Etapa 3 · Continuidad mensual (revisión trimestral)**
   - **Objetivo:** Recalibración periódica con nuevos cortes mensuales, soporte operativo, actualización de supuestos y acompañamiento a comité ejecutivo.

### Nota obligatoria sobre rangos de precio (HIPÓTESIS NO APROBADAS)
Las bandas referenciales que han aparecido como hipótesis de trabajo interno:
- **Diagnóstico:** `UF 120–250` *(hipótesis comercial NO aprobada)*
- **Piloto por hitos:** `UF 350–700` *(hipótesis comercial NO aprobada)*
- **Continuidad mensual:** `UF 80–220/mes` *(hipótesis comercial NO aprobada)*

**Advertencia:** Estos rangos **NO constituyen precios aprobados, tarifas oficiales ni cotizaciones autorizadas**. Permanecen en estado de hipótesis hasta que Carlos defina el tarifario oficial, moneda, impuestos, forma de pago y condiciones de compra pública o privada para cada producto.

---

## 5. Checklist de Decisiones Pendientes para Carlos

- [ ] **Aprobar o ajustar los rangos comerciales** (`UF 120–250` diagnóstico / `UF 350–700` piloto / `UF 80–220` mensual) diferenciando sector público (licitación / trato directo / convenio) y privado.
- [ ] **Confirmar institución prioritaria para primer piloto HealthEye + QxFlow:** ¿HEC / Instituto, Hospital Clínico UChile o ambos en paralelo?
- [ ] **Definir contraparte nominal y canal autorizado** para cada borrador (`HEC / Instituto`, `Correos`, `AquaEye`) antes de autorizar cualquier envío.
- [ ] **Autorizar (o descartar) la verificación oficial externa** de enlaces de contratación pública para `Sótero`, `Barros Luco`, `Intervial`, `Aguas Andinas` y `Aguas del Valle`.
- [ ] **Decidir estado de PRs pendientes (#4 en `AquaEye`, #4 en `ingenieriadegestion-web`, rama `coipo/134-demo` en `QxFlow`, ramas Visual/Informe en `healtheye-lab`)** mediante `pmoa:approved` o revisión humana en GitHub.
- [ ] **Resolver custodia en `healtheye-lab`:** mantener **Bloque 2B cerrado** durante el diagnóstico inicial de HEC/Instituto o autorizar su apertura por separado tras validación retrospectiva.
