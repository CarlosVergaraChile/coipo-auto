# Estándar Científico Transversal para Simuladores COIPO (Auditoría y Slot Normativo Claude)

**Estado:** `ORIGINALES BORRADOR v1.0 INGESTADOS — UMBRALES PROPUESTOS PENDIENTES DE APROBACIÓN TÉCNICA`  
**Issues de referencia:** `#129` (`coipo-r7-independent-validation`), `#136` (`metodologia-piloto-validacion`)  
**Alcance:** `HealthEye`, `QxFlow`, `AquaEye` (requiere separación acuícola vs. hidráulico/sanitario), `PostalEye` y módulos de Optimización.  
**Última actualización:** `2026-12-12` (rama `gemini/ingest-bundle-20261212` tras entrega directa de originales).

---

## 1. Auditoría verificada de fuentes (GitHub y Google Drive)

| Fuente inspeccionada | Identificador / Ruta | Resultado verificado |
|---|---|---|
| **GitHub Issue `#129`** | `CarlosVergaraChile/coipo-auto#129` | Abierta. Contiene auditoría independiente de ChatGPT (`#issuecomment-7657526442`, `7657834973`, `7657849615`, `7658087488`) contra Fase 3 de DeepSeek y `F1–F9`. **Sin entregas comprometidas de Claude en GitHub.** |
| **GitHub Issue `#136`** | `CarlosVergaraChile/coipo-auto#136` | Abierta (`coipo-metodologia-piloto-validacion-20261212`). Sin comentarios ni archivos de Claude en GitHub (`GH_TOKEN` inválido reportado en `#138#issuecomment-7660125849`). |
| **Google Drive — Carpeta estándares/traspaso** | `153n0_D9FaVwqAczYdiCEXCsuL3nJKjr2` | En la raíz del corte `LEEME_COIPO.md` (`2026-12-12T18:44:45`) y en `COIPO_respaldo_20261212.zip`, los originales `estandar_cientifico_simuladores_COIPO.md` y `matriz_pruebas_COIPO.csv` **NO estaban incluidos** (`46 NO EJECUTADAS`). |
| **Google Drive — Carpeta entregables** | `1CQaTU5SNPxvfCpY-mFlrcxQN_IoXe1hA` | Pendiente de conciliación binaria en repositorio Git; sin artefactos de código ejecutables de Claude vinculados a `#129`/`#136`. |
| **Google Drive — Entregables privados** | `1a8lKMzNAR0G6iG_o1AsOqDi0AXUF9p1Y` | Referencia exclusiva a carpeta privada de entregables (sin acceso de difusión pública; prohibido copiar correos o PII al repositorio). |
| **Sincronización local Google Drive (`02 · Validación científica · Claude`)** | `COIPO · Continuidad y traspaso · 2026-12-12\02 · Validación científica · Claude\` | Sincronizada a las `2026-12-12T18:52`: se localizaron dos borradores locales de Claude: `estandar_cientifico_simuladores_COIPO.md` (`9.512` bytes, SHA-256 `d77cfcdfdc2ff8d6305f0dc01e00c64ae41ff44fb538187476c43ec691c487b9`) y `matriz_pruebas_COIPO.csv` (`5.175` bytes, SHA-256 `9a51afeb19d2775ca8467a1d10541f35e38da9d234b966544b952c2f4240a6c9`, `40` pruebas `NO EJECUTADA`). |

### Hallazgo crítico de conciliación
1. **Ingesta directa verificada y discrepancia de conteo:** Con fecha `2026-12-12`, los archivos originales de Claude (`docs/standards/estandar_cientifico_simuladores_COIPO.md`, SHA-256 `d77cfcdfdc2ff8d6305f0dc01e00c64ae41ff44fb538187476c43ec691c487b9`, y `docs/standards/matriz_pruebas_COIPO.csv`, SHA-256 `9a51afeb19d2775ca8467a1d10541f35e38da9d234b966544b952c2f4240a6c9`) quedaron incorporados en el repositorio. Contienen exactamente **40 filas** (`HE-*`: 10, `QX-*`: 8, `AQ-*`: 8, `PE-*`: 6, `OP-*`: 8), frente a `46` mencionadas originalmente en `LEEME_COIPO.md`; la diferencia de `6` casos corresponde a los slots `SLOT-41`..`SLOT-46` preservados en `docs/standards/matriz-pruebas-claude-slot.csv`.
2. **Desajuste de dominio en `AQ-*` y error CSV en `OP-E1`:**
   - Las 8 pruebas `AQ-*` de `matriz_pruebas_COIPO.csv` suponen un dominio hidráulico de embalses/tuberías (`AQ-C1 Balance de masa hídrica`, `AQ-A1 Tanque`, `AQ-U1 Demanda y precipitación`), mientras que el producto `CarlosVergaraChile/AquaEye` implementa evaluación económica/operacional de **salmonicultura** (FCR, mortalidad, cosecha, EBITDA). Antes de ejecutar las pruebas `AQ-*`, debe separarse explícitamente el conjunto **AquaEye-Salmonicultura** de un eventual vertical **Sanitarias (SISS)**.
   - En el CSV crudo `matriz_pruebas_COIPO.csv`, la fila `OP-E1` contiene `Diferencia ≤0,01 % con calculo a mano` sin comillas, desplazando `prioridad` (`bloqueante`) hacia la columna `estado`. Se acompaña `docs/standards/Claude_matriz_40_normalizada.csv` con comillas corregidas (para parsers usar siempre la versión normalizada).
3. **Sin contraste contra código real y carácter provisional:** El propio estándar `estandar_cientifico_simuladores_COIPO.md` declara explícitamente que no hubo acceso a GitHub, no se contrastaron `F1–F9` ni `PR #36/#37` (nota: `F1, F2, F5, F6, F9` ya fueron fusionados en `healtheye-lab/main` vía PR `#36`), y todas las pruebas inician como `NO EJECUTADA`. Todos los umbrales numéricos (`1 %`, `1e-9`, `30 réplicas`, `IC 95 %`, `0,01 %` VAN, `1e-6` TIR) siguen siendo **propuestas pendientes de aprobación técnica**.

---

## 2. Parámetros provisionales registrados (`PROPUESTA PENDIENTE DE ORIGINALES Y REVISIÓN`)

> **ADVERTENCIA:** Ninguno de los valores de la tabla siguiente está aprobado ni verificado en ejecución contra los repositorios actuales; se documentan exclusivamente como referencia provisional heredada de `LEEME_COIPO.md` y del borrador `estandar_cientifico_simuladores_COIPO.md`.

| Parámetro / Criterio | Valor propuesto (`PROPUESTA PENDIENTE DE ORIGINALES Y REVISIÓN`) | Estado actual |
|---|---|---|
| **Cantidad de pruebas de matriz** | `46 pruebas` reportadas en `LEEME_COIPO.md` / `40 filas` en `matriz_pruebas_COIPO.csv` local (`6` sin respaldo CSV) | `NO EJECUTADA` (`0/46` ejecutadas) |
| **Error relativo en casos analíticos cerrados** | `≤ 1 %` (p. ej. cola `M/M/1` con `L = ρ/(1−ρ)` en simulación larga) | `PROPUESTA PENDIENTE DE ORIGINALES Y REVISIÓN` |
| **Tolerancia de balance / conservación** | `≤ 1e-9` relativa en pruebas de punto flotante (`entradas − salidas − Δalmacenamiento = 0`) | `PROPUESTA PENDIENTE DE ORIGINALES Y REVISIÓN` |
| **Réplicas estocásticas independientes** | Mínimo `30 réplicas` independientes con semillas distintas (o convergencia demostrada) | `PROPUESTA PENDIENTE DE ORIGINALES Y REVISIÓN` |
| **Nivel de confianza estadística** | `IC 95 %` calculado entre réplicas independientes (normal o bootstrap; nunca sobre pasos autocorrelacionados) | `PROPUESTA PENDIENTE DE ORIGINALES Y REVISIÓN` |
| **Consistencia económica (VAN / TIR)** | Diferencia `≤ 0,01 %` en VAN vs cálculo manual; `VAN(TIR) = 0` con tolerancia `1e-6` relativa | `PROPUESTA PENDIENTE DE ORIGINALES Y REVISIÓN` |

---

## 3. Estructura metodológica propuesta (síntesis auditada del borrador de Claude)

Todos los puntos siguientes heredan la etiqueta **`PROPUESTA PENDIENTE DE ORIGINALES Y REVISIÓN`**:

1. **Principios (Sección 0):**
   - Ninguna cifra se declara validada sin prueba reproducible (`id`, entrada, salida esperada, resultado).
   - Separar estrictamente **verificación** (implementación vs modelo), **validación** (modelo vs realidad/referencia) y **decisión** (utilidad operativa).
   - Etiquetar siempre datos **públicos**, **sintéticos** e **internos**; prohibido presentar datos sintéticos como reales.
   - Todo resultado estocástico se entrega con incertidumbre (`IC 95 %`), nunca como valor puntual aislado.
2. **Verificación del código (Sección 1):**
   - `V1` Determinismo bit a bit con misma semilla, entrada y versión.
   - `V2` Pruebas unitarias con cálculo manual para funciones financieras, hidráulicas, epidemiológicas o de colas.
   - `V3` Cero constantes mágicas incrustadas; parámetros externos versionados con fuente y fecha.
   - `V4` Manejo explícito de errores para negativos inválidos, `NaN` o unidades inconsistentes.
   - `V5` Unidades declaradas y conversiones probadas.
3. **Conservación de flujos y recursos (Sección 3):**
   - Balance de masa/cantidad (`± 1e-9` relativo — `PROPUESTA PENDIENTE DE ORIGINALES Y REVISIÓN`).
   - Conservación discreta (`llegadas = atendidas + en espera + en servicio + perdidas`).
   - Capacidad acotada, no negatividad de colas/inventarios y consistencia entre totales agregados y suma de componentes.
4. **Reproducibilidad y sensibilidad (Secciones 5–6):**
   - Registro de commit hash, dependencias, hash de configuración, semilla maestra y semillas derivadas.
   - Warm-up documentado con criterio explícito de selección.
   - Sensibilidad local (OAT) y global (Latin Hypercube / Sobol) con reporte de media, mediana y percentiles 5 y 95.
5. **Validación económica (Sección 7) y trazabilidad (Secciones 8–10):**
   - Separación CAPEX/OPEX sin doble conteo de depreciación; advertencia ante múltiples raíces de TIR; payback simple y descontado (`"no recuperado"` si no recupera en horizonte).
   - Criterios de aceptación/rechazo clasificados en **Bloqueante**, **Importante** y **Mejora posterior**.

---

## 4. Prohibición vigente de código DeepSeek Fase 3 sin corregir (`#129`)

Se mantiene de forma estricta la prohibición establecida en **Issue `#129`** (`#issuecomment-7657526442`, `#issuecomment-7657834973`, `#issuecomment-7657849615` y `#issuecomment-7658087488`):

- **NO integrar ni ejecutar sin límites el código Python original de Fase 3 entregado por DeepSeek**, debido a defectos graves confirmados por cálculo independiente:
  1. **Tabla Erlang C `P0` errónea:** DeepSeek declaró `0,089427` para `c = 5`, valor incompatible con su propio código y con la verificación analítica independiente (`P0 = 0.0449438202` para `c = 3`, `0.0736949846` para `c = 4`, `0.08010012515644556` para `c = 5`; `Wq = 21.06741573`, `3.19856704`, `0.7822277847309136` min).
  2. **Prioridades sin conservación:** La fórmula original (`[5.117707267, 13.647219379]`) viola la ley de conservación ponderada al no multiplicar `Wq` base por `(1 - rho_total)` antes de dividir por factores acumulados.
  3. **Warm-up defectuoso:** Filtra por duración `w >= 1000` en lugar de filtrar por tiempo de llegada del cliente/entidad.
  4. **BAS (`C4`) peligroso / no acotado:** Genera procesos infinitos por llegada sin limitar trabajos esperando recurso (**prohibido ejecutar `C4` original sin timeouts y cotas estrictas**).
  5. **Redes de colas (`C5`) y `C7` defectuosos:** `C5` falla al resolver `(I - R^T)` (tasas correctas verificadas: `[10.638297872340425, 6.382978723404256, 7.446808510638299]`); `C7` no ejecuta simulación real y omite intervalos inestables.
  6. **Errores estándar inválidos y mezcla de unidades:** Usa errores estándar `i.i.d.` sobre esperas autocorrelacionadas y mezcla horizontes en horas (código) con minutos (texto).
- **Referencia independiente autorizada:** Para validación de `HealthEye` / `R7` y casos analíticos, utilizar exclusivamente **`healtheye-lab` PR `#37`** y la ejecución verificada de GitHub Actions **`run 49013156138`** (junto con `PR #38`).

---

## 5. Checklist de ingesta drop-in y validación cuando lleguen los originales completos

Antes de promover `docs/standards/matriz-pruebas-claude-slot.csv` o aprobar umbrales:

1. **Verificación de origen y SHA-256:** Confirmar entrega oficial de Claude en `#129` / `#136` o carpeta Drive verificada, registrando SHA-256 de `estandar_cientifico_simuladores_COIPO.md` y `matriz_pruebas_COIPO.csv` completos.
2. **Conciliación de inventario (`40` vs `46` pruebas):** Verificar si existen 6 casos adicionales en otra entrega de Claude 2 o si la matriz definitiva consta de 40 casos, actualizando `matriz-pruebas-claude-slot.csv` sin omitir ni inventar identificadores.
3. **Aprobación técnica de umbrales (`PROPUESTA -> VIGENTE`):** Revisión explícita por Carlos Vergara del Río y validación estratégica de ChatGPT sobre los umbrales propuestos (`1 %`, `1e-9`, `30 réplicas`, `IC 95 %`, `0,01 %` VAN, `1e-6` TIR).
4. **Mapeo a código real de repositorios:**
   - Mapear hallazgos `F1–F9` y `healtheye-lab` PRs `#31–#38` a los casos `HE-*` de la matriz.
   - Vincular casos de referencia `M/M/c`, prioridades, `BAS`/`PSA` y redes `(I - R^T)` con `healtheye-lab` PR `#37` (`run 49013156138`).
   - Enlazar `QX-*` (`QxFlow`), `AQ-*` (`AquaEye`) y `PE-*` (`PostalEye`) con comandos reproducibles sin conexión y reporte de incertidumbre.
5. **Ejecución en CI / entorno autorizado:** Ejecutar cada prueba con semilla fijada y timeout estricto, registrar logs y SHA-256 en `pmoa/evidence/`, y mantener bloqueo sobre cualquier código DeepSeek Fase 3 no corregido.
6. **Protocolo retrospectivo (`#136`):** Antes de validar con datos hospitalarios reales (`HEC 111101`, `INCA`), verificar separación estricta entre datasets públicos DEIS y datos reservados anonimizados (Ley N° 20.584 y Ley N° 21.719).
