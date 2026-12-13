[BORRADOR INTERNO — NO ENVIAR SIN APROBACIÓN HUMANA]

# Paquete de Oportunidad y Producto — Hospital El Carmen de Maipú (HEC) — HealthEye + QxFlow

- **ID de oportunidad:** `opp-hec-healtheye-qxflow`
- **Entidad objetivo:** Hospital El Carmen de Maipú (HEC)
- **Código DEIS / Referencia:** `111101`
- **Prioridad cartera:** `priority_1`
- **Puntaje determinista JARVIS:** `100/100` (`{"priority_score": 35, "product_fit_score": 25, "evidence_score": 25, "freshness_score": 15}`)
- **Nivel de evidencia primario:** `verified_real`
- **Generado (UTC):** `2026-12-13T17:36:44Z`

---

## 1. Separación Obligatoria (Evidencia Real vs Demo Simulada vs Hipótesis)

| Plano | Contenido en este paquete | Regla obligatoria |
| :--- | :--- | :--- |
| **1. Evidencia verificada real** | Código fuente/pruebas citadas en catálogo COIPO, metadatos CKAN/DEIS enlazados abajo y checksums `SHA256SUMS.txt` de este paquete. | Citable como capacidad comprobada y fuente pública con limitaciones explícitas. |
| **2. Demo simulada offline** | Tablero interactivo `prototype/index.html` con parámetros editables de capacidad, demanda y sensibilidad. | **Nunca** presentar como ahorro garantizado ni operación observada del cliente. |
| **3. Hipótesis comerciales no aprobadas** | Referencias internas `UF 120–250` (diagnóstico), `UF 350–700` (piloto), `UF 80–220/mes`. | **HIPÓTESIS COMERCIALES INTERNAS NO APROBADAS. No son precios vigentes ni cotizaciones.** |

---

## 2. Encaje de Producto y Requisitos de Datos (Cero PII)

### Producto candidato: HealthEye
- **Repositorio base:** `CarlosVergaraChile/healtheye-lab`
- **Comprador objetivo:** Dirección Médica, Subdirección de Operaciones/Pabellón, Control de Gestión/Finanzas
- **Dolor operativo:** Listas de espera quirúrgicas bloqueadas por camas/URPA/UCI, suspensiones evitables y CAPEX/OPEX sin trazabilidad.
- **Activos verificados:**
  - HealthEye-Visual-20.3.html (tablero 24 meses, exportación PDF/CSV)
  - hospital_intake.v1.json (contrato agregado y seudonimizado PAC-/CEN-)
  - Bloque 2B cerrado · CERTIFICACIÓN_R7_2A2
- **Ingesta mínima sin PII (Ley 20.584 / 21.719):** Snapshot agregado y seudonimizado (OR/URPA/UCI/WARD, lista espera opaca PAC-, censo CEN-, estancias y costos unitarios locales; cero RUT/RUN).
- **Resguardo de simulación:** Escenario sintético semilla 42; no constituye ahorro garantizado ni producción hospitalaria observada.

### Producto candidato: QxFlow
- **Repositorio base:** `CarlosVergaraChile/QxFlow`
- **Comprador objetivo:** Subdirección Quirúrgica, Jefatura de Pabellones, Dirección Hospitalaria
- **Dolor operativo:** Impacto de ampliar programación (p. ej. CRR 3,4 -> 5,3) sobre suspensiones, lista de espera y cuello de camas.
- **Activos verificados:**
  - demo/QxFlow.html offline + src/engine/rem20Engine.ts
  - pmoa/evidence/issue-134/check.txt (5/5 pruebas + Chromium 1440/390/320px)
- **Ingesta mínima sin PII (Ley 20.584 / 21.719):** Tabla agregada REM-20 / A21 o series semanales agregadas de pabellones activos, cirugías por día hábil, suspensiones y ocupación UCI/sala (sin RUT/RUN).
- **Resguardo de simulación:** Promedios sintéticos semilla 42; campos sin fuente local permanecen marcados en 'sin dato'.

---

## 3. Señales de Fuentes Públicas Trazables

- `deis-rem20-2024-2026` (REM20 (Indicadores Hospitalarios)) — estado: `VERIFICADO_PR_148` — URL: https://datos.gob.cl/dataset/indicadores-hospitalarios-rem20
- `deis-rem-a21-2024` (REM A21 (Serie REM 2024)) — estado: `VERIFICADO_PARCIAL_PR_148_RANGE_206` — URL: https://repositoriodeis.minsal.cl/DatosAbiertos/REM/SERIE_REM_2024.zip
- `deis-rem-a21-2025` (REM A21 (Serie REM 2025)) — estado: `VERIFICADO_PARCIAL_PR_148_RANGE_206` — URL: https://repositoriodeis.minsal.cl/DatosAbiertos/REM/SERIE_REM_2025.zip
- `deis-rem-a21-2026` (REM A21 (Serie REM 2026 preliminar)) — estado: `VERIFICADO_PARCIAL_PR_148_RANGE_206` — URL: https://repositoriodeis.minsal.cl/DatosAbiertos/REM/SERIE_REM_2026.zip
- `deis-dotacion-camas-snss-2010-2025` (Dotación de camas SNSS 2010-2025) — estado: `VERIFICADO_PR_148` — URL: https://repositoriodeis.minsal.cl/ContenidoSitioWeb2020/Estadisticas/DOTACION_CAMAS/Dotaci%C3%B3n%20de%20camas%202010-2025%20Establecimientos%20Pertenecientes%20al%20SNSS_01-12-2025.xlsx
- `deis-establecimientos-vigentes` (Establecimientos de salud vigentes) — estado: `VERIFICADO_PARCIAL_PR_148` — URL: https://datos.gob.cl/dataset/establecimientos-de-salud-vigentes
- `hec-cuenta-publica-2026` (Cuenta Pública Final Hospital El Carmen de Maipú 2026) — estado: `VERIFICADO_HTTP_200_TLS` — URL: https://www.hospitalelcarmen.cl/hec/wp-content/uploads/2026/07/CUENTA-FINAL-2026.pdf
- `deis-rem20-2024-2026` (REM20 (Indicadores Hospitalarios)) — estado: `ckan_live_probe` — URL: https://datos.gob.cl/api/3/action/package_show?id=indicadores-hospitalarios-rem20

---

## 4. Cadencia Recomendada por Hitos

1. **Etapa 1 · Diagnóstico acotado (2–3 semanas):** ingesta seudonimizada, línea base auditable, replay retrospectivo y compuerta de factibilidad.
2. **Etapa 2 · Piloto por hitos (4–8 semanas):** comparación controlada vs programación habitual sin intervenir sistemas críticos en producción.
3. **Etapa 3 · Continuidad (revisión trimestral):** recalibración mensual y seguimiento de KPIs acordados.

---

## 5. Compuerta de Validación y Aprobación Humana (Carlos)

- [x] Cuenta Prioridad 1 confirmada en cartera interna (sujeta a aprobación humana antes de envío).
- [ ] Confirmar contraparte nominal y canal autorizado por Carlos Vergara del Río.
- [ ] Aprobar alcance, modalidad de contratación y tarifas oficiales (nunca usar hipótesis sin aprobación).
- [ ] Autorizar expresamente antes de cualquier contacto externo o despliegue.
