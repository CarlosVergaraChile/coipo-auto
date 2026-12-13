# Protocolo de validación técnica COIPO #129 (ejecución real Claude Sonnet 5.5 vía `agy CLI`)

**Fuentes leídas:** `docs/standards/claude-scientific-standard.md` y `docs/standards/deepseek-contraste-auditoria.md`.  
**Estado:** Todos los umbrales siguen como **PROPUESTA PENDIENTE** de aprobación técnica (`standard §2`). Ninguno está vigente.

## 1. Verificación reproducible F1–F9 (sin tocar código Codex)
- Mapear F1–F9 y los PR `healtheye-lab` #31–#38 a los casos `HE-*` (`standard §5.4`). Nota: F1, F2, F5, F6 y F9 ya están fusionados vía PR #36. El estándar de Claude no contrastó F1–F9 contra el código real.
- Cada prueba registra `id`, entrada, salida esperada y resultado, con semilla fija y timeout estricto (`§3.1`, `§5.5`).
- Verificaciones V1–V5 (`§3.2`): determinismo con la misma semilla, cálculo manual, cero constantes mágicas, manejo de `NaN` y negativos, y unidades declaradas.
- Casos analíticos con error ≤ 1 % (M/M/1, Erlang C). Referencia: `healtheye-lab` PR #37 y run `49013156138` (`§4`).
- Evidencia y SHA-256 en `pmoa/evidence/issue-129/`. Solo se parsea `Claude_matriz_40_normalizada.csv`, porque `OP-E1` está mal entrecomillado en el CSV crudo (`§1.2`).
- Pendiente: la matriz tiene 40 casos y no 46 (`§1.1`). El estado actual es `NO EJECUTADA`.

## 2. Invariante discreto de camas/UCI
- Por corrida y por periodo: `llegadas = atendidas + en_espera + en_servicio + perdidas`, exacto en enteros (`standard §3.3`).
- Además: `0 ≤ ocupadas ≤ capacidad`, colas y stocks no negativos, y totales iguales a la suma de componentes.
- Denominador: `días-cama ocupados / días-cama disponibles`, nunca camas dotadas (`auditoría §1`, fila Camas HEC).
- HEC `111101` como referencia: `2024 = 153.678 / 174.514`; `2025 = 137.762 / 150.191`. Las `451` camas dotadas explican la discrepancia con `~412`, que es el promedio disponible de 2025.
- Prohibido extrapolar el Área 404 al hospital completo.
- Balance continuo (días-cama, flujos): `≤ 1e-9` relativo (propuesta).

## 3. Separación contable (sin doble conteo)
- Tres cuentas disjuntas: **(a) ahorro de caja**, **(b) capacidad liberada** (horas de pabellón y camas, en unidades físicas) y **(c) beneficio social**. No se suman entre sí (`auditoría §1`, Evaluación económica).
- Palancas solapadas: TOT (4), horas recuperadas (1), productividad (3) y lista de espera (6). Cada efecto se asigna a una sola palanca, o se muestra el solapamiento explícito.
- Capacidad efectiva = turnos y horas disponibles, no el recuento bruto de 11 pabellones. Electivos: 7 dotados, 5–7 activos.
- No se usan Kuwait (`5.820.319 USD`) ni Perú (`VAN S/ 700.139`): no tienen cita verificable.
- Sin doble conteo de depreciación en CAPEX/OPEX. Datos etiquetados como públicos, sintéticos o internos.

## 4. Multisemilla y sensibilidad
- Mínimo 30 réplicas independientes con semillas derivadas de una semilla maestra. `IC 95 %` entre réplicas, nunca sobre pasos autocorrelacionados (`standard §2`, `§3.4`).
- Se registran commit, hash de configuración y warm-up. El warm-up filtra por tiempo de llegada, no por duración.
- Sensibilidad OAT (local) y global (LHS/Sobol). Se reportan media, mediana y percentiles 5 y 95.
- Las cotas de sensibilidad aún no están definidas: requieren aprobación de Carlos y de ChatGPT (`§5.3`).

## 5. Exclusión DeepSeek Fase 3 — **CONFIRMADA**
- Se mantiene la prohibición de integrar o ejecutar el código Fase 3 sin corregir, según `#129` (comentarios `7657526442`, `7657834973`, `7657849615`, `7658087488`). Fuentes: `standard §4` y `auditoría §3`.
- Defectos: Erlang C `P0` declarado `0,089427` para `c=5` (correcto `0,0801001`); prioridades sin factor `(1−ρ)`; warm-up filtrado por duración; BAS (`C4`) sin cotas; `C5` y `C7` defectuosos; errores estándar i.i.d. sobre datos autocorrelacionados y unidades mezcladas.
- Reemplazo autorizado: `healtheye-lab` PR `#37`, run `49013156138` y PR `#38`.

**Bloqueos:** `AQ-*` mezcla dominios (salmonicultura vs. hidráulico). Las citas 5, 6, 8, 9 y 10 de DeepSeek están bloqueadas por URL genérica.
