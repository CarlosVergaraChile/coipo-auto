# Ficha Comercial y Protocolo de Piloto: HealthEye + QxFlow (HEC / Instituto)

**Alcance PMOA:** `#141`, `#131`, `#126`, `#134`  
**Repositorios de referencia:** `CarlosVergaraChile/healtheye-lab` (`origin/codex/124-informe`, `origin/feat/30-visual-20.3`) y `CarlosVergaraChile/QxFlow` (`origin/coipo/134-demo`, compatible con PR #1 `162bee7`).

---

## 1. Separación Obligatoria: Evidencia Real vs Demo Simulada vs Hipótesis

| Categoría | Elementos exactos en los repositorios | Qué NO se puede afirmar |
| :--- | :--- | :--- |
| **Evidencia técnica verificada real** | - `HealthEye-Visual-20.3.html`: interfaz autónoma de 4 etapas con exportación CSV mensual (24 meses) y PDF conciliado (`tests/check_informe203.py` en Chromium 1366px y 390px).<br>- `hel_v10_data_01`: contrato JSON Schema Draft 2020-12 (`hospital_intake.v1.json`) con cortafuegos anti-PII (`pii_guard.py`) y salida verificada de 106 eventos / 9 plazas / 0 errores.<br>- `hel_v10_ops_01`: reoptimización dinámica ante disrupciones (`PREOP_CANCELLATION`, `DURATION_OVERRUN`, `EMERGENCY_ARRIVAL`) con 149 eventos / 15 plazas conciliadas y 0 errores.<br>- `r7_2a2/CERTIFICACION_R7_2A2.md`: cierre documental `COIPO-M7-CLOSE-2A2` (actas `DEC-LAB-07/08/09`, custodia R6 18/18 SHA-256).<br>- `calibration/rem20/`: copia local de 1.840 filas DEIS `111101` (HEC ene 2014–oct 2026) y agregado área 404 ene–oct 2026 (`32.226 / 33.511` días cama = `96,17 %` ocupación, `110,23` camas medias, `34.746 / 3.096 = 11,222868` días de estada).<br>- `QxFlow/demo/QxFlow.html`: demo offline verificada en Chromium 1440/390/320px (8 escenarios, CSV conciliado, PDF, 5/5 tests REM-20). | - No existe validación clínica ni hospitalaria en producción.<br>- La copia local REM-20 no tiene cotejo binario con `datos.gob.cl` (proxy 403 en entorno de prueba).<br>- El área 404 mezcla casos médicos y quirúrgicos; no acredita actividad quirúrgica real ni camas posoperatorias asignables.<br>- La razón CRN histórica (`0,764253`, IC 95 % `[0,588, 0,941]`) mantiene FAIL frente a `<0,20` (resuelta prospectivamente por `DEC-LAB-08`). El **Bloque 2B permanece CERRADO**. |
| **Resultados de demo simulados** | - `QxFlow.html` (semilla 42, 4 pabellones, promedios de 7 hospitales piloto CRR `3,4 → 5,3`): cirugías `64 → 92`, suspensiones `5 → 14`, espera promedio `35 → 104` min.<br>- `HealthEye-Visual-20.3.html` con escenario REM-20 (20 camas sintéticas, estancia `11,222868` días): capacidad cae de `250` a `66` cirugías/mes (`CAMAS` como cuello); sin intervención en 24 meses, lista simulada sube de `1.240` a `6.016`.<br>- `hel_v10_ops_01` (semilla 42 sintética): P1 `1 → 2`, electivos `3 → 6`, cancelaciones `2 → 1`, delta bruto GRD `+5.402.000 CLP` y margen delta `+3.052.000 CLP`. | **Ninguna de estas cifras representa ahorro real garantizado, producción observada del HEC ni recomendación clínica automática.** El P10 mostrado en Visual 20.3 proviene de simulaciones, no es un límite asegurado. |
| **Hipótesis comerciales no aprobadas** | - Bandas referenciales de trabajo: `UF 120–250` (diagnóstico), `UF 350–700` (piloto por hitos), `UF 80–220/mes` (continuidad).<br>- Expansión eventual a `Hospital Dr. Sótero del Río` y `Hospital Barros Luco Trudeau`. | **NO son precios aprobados.** `Sótero` y `Barros Luco` están **bloqueados para outreach** hasta contar con verificación oficial de enlaces/procesos públicos. |

---

## 2. Ficha Comercial del Conjunto HealthEye + QxFlow

### 2.1 Problema que resuelve
Los hospitales públicos de alta complejidad y clínicas universitarias enfrentan simultáneamente listas de espera quirúrgicas crecientes, suspensiones de último minuto y cuellos de botella acoplados entre **pabellones, URPA, UCI y camas médico-quirúrgicas**. Programar más cirugías sin modelar la restricción de camas postoperatorias y las disrupciones diarias aumenta las suspensiones y las demoras de traslado, mientras que evaluar ampliaciones (CAPEX) sin trazabilidad financiera impide justificar inversiones ante Finanzas o Servicios de Salud.

### 2.2 Comprador y contrapartes
- **Comprador institucional / patrocinador:** Dirección del Establecimiento, Subdirección Médica, Subdirección de Operaciones / Control de Gestión.
- **Usuarios técnicos y clínicos:** Jefatura de Pabellones Quirúrgicos, Enfermería Coordinadora de Tabla, Gestión de Camas, Finanzas / GRD.
- **Prioridad vigente:** **Hospital El Carmen de Maipú (HEC) / Instituto** y **Hospital Clínico Universidad de Chile**.

### 2.3 Datos mínimos de entrada (con privacidad estricta)
Conforme a `QxFlow/docs/data-policy.md` y `healtheye-lab/hel_v10_data_01/hospital_intake.v1.json` (en cumplimiento de la Ley N° 20.584 sobre derechos y deberes de los pacientes y la Ley N° 21.719 sobre protección de datos personales en Chile), **queda estrictamente prohibido** ingresar RUT, RUN, fichas clínicas, nombres de pacientes, fechas de nacimiento o datos de contacto:

1. **Bloque QxFlow / Calibración agregada (para diagnóstico rápido):**
   - Serie mensual oficial REM-20 del establecimiento (días cama disponibles, días cama ocupados, egresos y días de estada por área funcional, separando UCI de hospitalización médico-quirúrgica).
   - Dotación efectiva de pabellones habilitados por día hábil y rendimiento quirúrgico agregado observado (cirugías realizadas y suspensiones semanales por causal agregada).
2. **Bloque HealthEye Operacional (`hospital_intake.v1.json` — para piloto):**
   - **Capacidad:** número de pabellones (`OR`), cupos `URPA`, camas `UCI`, camas `WARD`, equipos de anestesia y enfermería.
   - **Turnos (`surgeon_shifts`):** identificador opaco (`SUR-xxx`), especialidad en mayúsculas, ventana horaria en minutos.
   - **Lista de espera seudonimizada (`waiting_list`):** código opaco (`PAC-xxx`), prioridad clínica (`1–3`), días en espera, duración estimada quirúrgica, URPA, días UCI y días sala.
   - **Censo inicial (`initial_census`):** código opaco (`CEN-xxx`), unidad (`UCI`/`WARD`), especialidad y día estimado de alta.
   - **Parámetros económicos institucionales (opcional para etapa Finanzas):** costo real por hora de pabellón/sobretiempo, costo cama/día, valorización GRD promedio por grupo de procedimiento y costo CAPEX de alternativas reales.

### 2.4 Entregables del paquete
1. **Vista ejecutiva rápida (`QxFlow`):** tablero offline de capacidad semanal por número de pabellones, espera media, suspensiones y exportación CSV/PDF bajo etiqueta oficial de simulación pública.
2. **Evaluador económico-operacional (`HealthEye Visual 20.3`):** proyección mensual a 12–24 meses separando costos de personal, variables, intervenciones y CAPEX, con conciliación de saldo de lista de espera.
3. **Prototipo de ingesta y reoptimización (`DATA-01` + `OPS-01`):** validación automática anti-PII, agenda CP-SAT + simulación DES determinista con eventos auditables y comparación de agenda estática vs dinámica ante contingencias.

---

## 3. Protocolo de Piloto HEC / Instituto (3 Fases)

### Fase 0 · Preparación y Gobierno de Datos (Pre-requisito)
- Designar contraparte institucional y aprobar entorno de ejecución local/aislado (sin transferencia de PII fuera del recinto autorizado).
- Verificar manualmente que ningún archivo de entrada contenga identificadores personales; ejecutar el filtro `pii_guard.py` y registrar `data_provenance = "ANONYMIZED_HOSPITAL_PILOT"`.
- Mantener **Bloque 2B cerrado** salvo autorización expresa posterior.

### Fase 1 · Línea Base y Validación Retrospectiva (Semanas 1 a 3)
1. **Cotejo REM-20 + REM A21:** Reemplazar el proxy exploratorio del área 404 (`11,222868` días) por la estancia postoperatoria quirúrgica real, camas efectivamente asignables a cirugía, dotación real de pabellones y tasa histórica de suspensiones del HEC / Instituto.
2. **Validación retrospectiva ("Shadow Replay"):** Tomar **4 semanas históricas cerradas** (agregadas y seudonimizadas) con sus eventos reales de urgencia, extensiones de tiempo quirúrgico y cancelaciones preoperatorias.
3. **Criterios de validación retrospectiva:**
   - **Integridad de datos:** `0` fugas PII (`pii_guard` 100 % limpio), `0` errores de conciliación de flujo (`verify_des_export.py` con conservación exacta de pacientes).
   - **Calibración física:** El modelo calibrado reproduce dentro de una banda acordada con el equipo clínico la utilización efectiva de pabellones, ocupación UCI/sala y volumen de suspensiones observadas en las 4 semanas históricas (identificando si el cuello principal fue pabellón, URPA o camas).
   - **Transparencia:** Cada brecha respecto de la realidad observada queda documentada (p. ej. ausentismo, preparación preoperatoria, disponibilidad de insumos o equipamiento no modelado).

### Fase 2 · Piloto Operacional en Sombra / Por Hitos (Semanas 4 a 8)
- **KPIs de línea base a medir semanalmente (comparados contra las 4–8 semanas previas del mismo servicio):**
  1. Tasa de suspensiones quirúrgicas atribuibles a falta de cama/URPA o sobrecupo de tabla (%).
  2. Producción quirúrgica efectiva (cirugías electivas y P1 completadas por semana).
  3. Horas de sobretiempo de pabellón y demoras por cama postoperatoria.
  4. Estabilidad de la programación ("nerviosismo" de cambios de día, pabellón o reprogramación de pacientes ya citados).
  5. Conciliación económica descriptiva (ingresos/producción GRD observada vs costo operacional directo, sin atribución causal automática).

### Compuertas de Éxito y Criterio de Detención (`Success Gates`)
| Compuerta | Criterio mínimo verificable | Acción si falla |
| :--- | :--- | :--- |
| **Gate 1 (Semana 2 · Datos)** | Entrega de corte histórico agregado/anonimizado completo y aprobación de `pii_guard.py` + `verify_des_export.py` con `0` errores. | Pausar simulación hasta corregir calidad/anonimización de fuente en origen. |
| **Gate 2 (Semana 3 · Retrospectivo)** | Validación retrospectiva aceptada por Jefatura de Pabellón/Control de Gestión como representación útil de los cuellos reales del centro. | Ajustar parámetros de estancia/recambio o cerrar el diagnóstico sin pasar a piloto. |
| **Gate 3 (Semana 8 · Piloto)** | Evidencia medible de utilidad operativa (ej. reducción verificada de suspensiones evitables o mejoras de programación aceptadas por el equipo clínico sin aumentar sobretiempo ni nerviosismo inaceptable) + informe financiero conciliado. | No avanzar a continuidad mensual; entregar informe de cierre y aprendizajes. |

---

## 4. Guardrail Obligatorio Simulado vs Real

1. Toda salida debe conservar la procedencia explícita (`SYNTHETIC_DEMO` vs `ANONYMIZED_HOSPITAL_PILOT`) y rotular simulaciones con `PREDICTIVE_SIMULATION` o `"Escenario simulado con estadísticas públicas de Chile"`.
2. Ninguna tabla comercial ni reunión con el HEC / Instituto puede mezclar el `+5.402.000 CLP` sintético de `OPS-01` ni el escalado REM-20 (`÷ días del mes × 7`) como si fueran resultados reales del hospital.
3. El modelo **no** certifica preparación clínica, consentimiento informado, ayuno ni esterilización; toda decisión sobre la tabla quirúrgica real pertenece exclusivamente al equipo clínico del hospital.
4. Los rangos comerciales de referencia (`UF 120–250` diagnóstico, `UF 350–700` piloto, `UF 80–220/mes` continuidad) **son hipótesis no aprobadas** y **no deben citarse como tarifa oficial** hasta aprobación de Carlos.

---

## 5. Carta de Acercamiento (Borrador)

> **`[BORRADOR INTERNO — NO ENVIAR SIN APROBACIÓN HUMANA]`**

**Asunto:** Propuesta de validación retrospectiva de capacidad quirúrgica y gestión de camas (sin datos personales) — HEC / Instituto  
**Destinatario:** `[Nombre y Cargo de Contraparte HEC / Instituto]`  
**Remitente:** Carlos Vergara del Río (`[Canal oficial autorizado]`)

Estimado/a `[Nombre]`:

Junto con saludar, me dirijo a usted para proponer una revisión técnica acotada de capacidad quirúrgica y flujo postoperatorio (`HealthEye` + `QxFlow`) orientada a apoyar la programación de pabellones y la anticipación de suspensiones por disponibilidad de camas.

A la fecha hemos validado nuestra plataforma en entorno de laboratorio con estándares públicos chilenos (estructura DEIS REM-20 y referencias públicas CRR) y un módulo de ingesta local con cortafuegos automático que **rechaza cualquier dato personal identificable** (sin RUT, nombres ni fichas clínicas; opera únicamente con registros agregados o códigos internos anónimos).

Antes de plantear cualquier implementación, proponemos comenzar con un **diagnóstico y validación retrospectiva de 2 a 3 semanas** sobre 4 semanas históricas cerradas del establecimiento (datos agregados/anonimizados), con el único objetivo de comprobar junto a su equipo clínico y de control de gestión:
1. Si el modelo reproduce con precisión los cuellos de botella reales entre pabellón, URPA, UCI y camas médico-quirúrgicas.
2. Qué impacto tendría anticipar contingencias diarias (urgencias, alargamientos y cancelaciones) sobre la estabilidad de la tabla y las suspensiones evitables.

Todas las cifras que hemos generado hasta ahora corresponden a demostraciones simuladas; el propósito de esta primera etapa es precisamente contrastar la herramienta con la realidad operativa del centro bajo criterios de éxito definidos conjuntamente y sin intervenir sus sistemas clínicos vigentes.

Si le parece pertinente, podemos agendar una breve reunión de 20 minutos para revisar el protocolo de datos mínimos y definir si existe interés en evaluar esta validación retrospectiva.

Atentamente,  
Carlos Vergara del Río  
`[Firma / Teléfono / Correo autorizado]`

> **`[FIN BORRADOR INTERNO — NO ENVIAR SIN APROBACIÓN HUMANA]`**
