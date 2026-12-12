**MANUAL METODOLÓGICO COIPO – OPTIMIZACIÓN HOSPITALARIA**

**Versión 1.0 | Documento profesional para aplicación en el Hospital El Carmen (HEC) y el Instituto de Neurocirugía (INCA)**

---

## Presentación

Este manual consolida la metodología COIPO para la optimización de la productividad hospitalaria, integrando **Lean Healthcare, Teoría de Restricciones (TOC), simulación de eventos discretos (DES), optimización matemática y evaluación económica**. Está diseñado para ser aplicado en el Hospital El Carmen de Maipú (HEC) y el Instituto de Neurocirugía (INCA), utilizando sus datos reales como punto de partida. No se atribuyen resultados no publicados a ninguna de las dos instituciones; todas las magnitudes de referencia provienen de fuentes oficiales o de la literatura científica verificable y deben ser calibradas con los registros internos de cada establecimiento antes de cualquier decisión de inversión.

---

## 1. Marco de referencia institucional

### 1.1. Hospital El Carmen de Maipú (HEC)

El HEC es un hospital autogestionado de alta complejidad, perteneciente a la red del Servicio de Salud Metropolitano Central. Según la ficha oficial de dotación, cuenta con **451 camas** (algunas fuentes consignan 412 camas para el año 2024), **11 pabellones quirúrgicos**, 25 box de urgencias, 46 box de especialidades y una dotación de más de 4.200 funcionarios. Su producción clínica en 2024 alcanzó las **15.080 intervenciones quirúrgicas totales** y **152.619 días-cama ocupados** sobre 173.017 días-cama disponibles, con una ocupación global en torno al **88 %**.

### 1.2. Instituto de Neurocirugía (INCA)

El INCA es un centro de referencia nacional para patologías neuroquirúrgicas. Su capacidad instalada actual es de **91 camas** (8 UCI adulto, 6 UCI infantil, 12 UTI y 47 camas medias adulto, entre otras) y **5 pabellones quirúrgicos** (4 electivos y 1 de urgencia). El instituto se encuentra en un proceso de expansión que lo llevará a **214 camas y 9 pabellones quirúrgicos**, con una inversión asociada a un nuevo contrato de concesión. En 2024 registró **3.560 egresos**, de los cuales el 79 % provino de la Región Metropolitana, lo que confirma su carácter de referente nacional.

---

## 2. Metodología COIPO: fases y herramientas

La metodología se articula en **siete fases secuenciales**, cada una con instrumentos editables y criterios de aceptación.

| Fase | Propósito | Herramienta principal | Entregable editable |
|---|---|---|---|
| **1. Diagnóstico** | Identificar desperdicios y restricciones primarias | VSM + matriz TOC | Mapa de flujo + matriz de restricciones |
| **2. Levantamiento de datos** | Calibrar el modelo con datos reales | Cuestionario de datos + ficha técnica | Base de datos de parámetros |
| **3. Simulación** | Validar estocásticamente escenarios | HealthEye (DES) o HCDESLib | Ranking de intervenciones por impacto |
| **4. Optimización** | Dimensionar recursos bajo restricciones | HealthEye (CP-SAT) o Pyomo | Plan óptimo de capacidad |
| **5. Evaluación económica** | Cuantificar valor de las mejoras | Modelo de 6 palancas + escenarios | Ficha de ROI y capacidad recuperada |
| **6. Implementación** | Desplegar las intervenciones priorizadas | Hoja de ruta y matriz de riesgos | Plan de implementación por olas |
| **7. Seguimiento** | Monitorizar indicadores post-intervención | Balanced Scorecard (BSC) | Tablero de control mensual |

---

## 3. Fase 1 – Diagnóstico (VSM + TOC)

### 3.1. Protocolo

1. **Mapear el flujo actual** con un Value Stream Map que incluya tiempos de ciclo, tiempos de espera y porcentaje de actividades de valor agregado (%VA). El caso documentado por Akbal y Doğan (2025) en un servicio de medicina interna utiliza exactamente esta secuencia y reporta una reducción del **44 % al 72 %** en tiempo sin valor agregado (NVAT) tras aplicar VSM + TOC + simulación.
2. **Identificar la restricción primaria** aplicando los cinco pasos de TOC: identificar, explotar, subordinar, elevar y repetir. La restricción es el nodo con mayor combinación de \(W_q\) alta, \(\rho\) alta y bajo %VA.
3. **Documentar la matriz de restricciones** (plantilla en §3.2).

### 3.2. Instrumento editable: Matriz de restricciones (TOC + Lean)

| Dimensión Lean | Pregunta de diagnóstico | Indicador | Umbral de alerta | Restricción probable |
|---|---|---|---|---|
| **Espera** | ¿Dónde se acumula el mayor tiempo de espera? | \(W_q\) por nodo | \(> 30\) min o \(> 50\) % del tiempo total | Capacidad insuficiente |
| **Inventario (colas)** | ¿Dónde hay más pacientes esperando? | \(L_q\) por nodo | \(> 5\) pacientes o crecimiento sostenido | Cuello de botella aguas arriba |
| **Sobreprocesamiento** | ¿Hay pasos redundantes o repetidos? | Pasos sin valor / total | \(> 40\) % | Diseño de proceso |
| **Movimiento** | ¿Hay traslados innecesarios? | Tiempo de traslado / total | \(> 15\) % | Layout o routing |
| **Defectos** | ¿Reingresos, cancelaciones, reprocesos? | Tasa de cancelación / rechazo | \(> 10\) % | Calidad de proceso |
| **Utilización** | ¿Qué recurso está más cerca de saturarse? | \(\rho_i\) | \(\rho_i > 0.85\) | Restricción de capacidad |

**Criterio de aceptación:** la restricción primaria debe ser validada con los datos de la Fase 2 y con la simulación de la Fase 3.

---

## 4. Fase 2 – Levantamiento de datos

### 4.1. Requisitos de información por institución

| Dato | HEC (fuente interna) | INCA (fuente interna) | Formato |
|---|---|---|---|
| Horas de pabellón programadas y efectivas | Registro de pabellón | Registro de pabellón | CSV/Excel |
| Cirugías programadas y suspendidas (por causa) | REM A21 | REM A21 | CSV |
| Tiempo de rotación entre cirugías (TOT) | Sensores o registro manual | Sensores o registro manual | Minutos/evento |
| Costo por hora de pabellón | Contabilidad de costos | Contabilidad de costos | CLP/hora |
| Costo por día-cama (por unidad) | Contabilidad de costos | Contabilidad de costos | CLP/día |
| Días-cama ocupados y disponibles | REM / sistema de hospitalización | REM / sistema de hospitalización | Días/mes |
| Estancia media por DRG o grupo | Sistema de altas / GRD | Sistema de altas / GRD | Días |
| Lista de espera quirúrgica y tiempo de espera | SIGTE | SIGTE | Registros |
| Ingreso medio por cirugía y costos variables | Finanzas | Finanzas | CLP/cirugía |

### 4.2. Instrumento editable: Cuestionario de levantamiento rápido

1. ¿Cuál es el volumen mensual de cirugías y egresos?
2. ¿Qué porcentaje de la capacidad de pabellón se utiliza realmente?
3. ¿Cuáles son las tres principales causas de suspensión de cirugías?
4. ¿Cuánto tiempo transcurre entre la salida de un paciente y la entrada del siguiente en el mismo pabellón?
5. ¿Qué servicios concentran las listas de espera más largas?
6. ¿Qué datos están disponibles en sistemas y con qué granularidad?

**Criterio de aceptación:** los parámetros deben ser validados por al menos dos fuentes independientes (p. ej., REM y registro de pabellón) antes de alimentar el modelo.

---

## 5. Fase 3 – Simulación

### 5.1. Herramientas disponibles

| Herramienta | Tipo | Licencia | Uso en COIPO |
|---|---|---|---|
| **HealthEye** | DES + Monte Carlo + CP-SAT | Propietaria (COIPO) | Motor principal de simulación y optimización |
| **HCDESLib** | DES genérico para salud | Código abierto (ver repositorio) | Validación cruzada y modelado de departamentos (urgencias, camas, consultas) |
| **SimPy** | DES en Python | MIT | Verificación de modelos analíticos y prototipos |
| **Ciw** | Redes de colas | MIT | Validación de redes con bloqueo |

### 5.2. Protocolo de simulación

1. **Construir el modelo base** con los parámetros de la Fase 2.
2. **Validar** comparando los resultados simulados con los datos históricos (error relativo < 5 % en métricas deterministas).
3. **Ejecutar escenarios** de intervención Lean–TOC: eliminación de esperas, estandarización de tiempos, redistribución de tareas.
4. **Calcular métricas** por escenario: \(W_q\), \(L_q\), \(\rho_i\), throughput y utilización.
5. **Aplicar réplicas independientes** (mínimo 30) o *batch means* para estimar intervalos de confianza al 95 %.

### 5.3. Instrumento editable: Ficha de escenario simulado

| Campo | Contenido |
|---|---|
| Nombre del escenario | |
| Intervención Lean–TOC aplicada | |
| Parámetros modificados (λ, μ, c, rutas) | |
| \(W_q\) antes / después | |
| \(L_q\) antes / después | |
| Throughput antes / después | |
| \(\rho_i\) del cuello de botella antes / después | |
| Intervalo de confianza (95 %) | |
| Decisión recomendada | |

---

## 6. Fase 4 – Optimización matemática

### 6.1. Formulación tipo (MILP/CP)

Una vez identificado el cuello de botella, se formula un modelo de programación entera mixta para dimensionar recursos bajo restricciones de presupuesto y equidad. Ejemplo simplificado para asignación de turnos:

\[
\min \sum_{i \in I}\sum_{j \in J} c_{ij} x_{ij}
\]

sujeto a:

\[
\sum_{i} x_{ij} \ge d_j \quad \forall j \qquad 
\sum_{j} x_{ij} \le 1 \quad \forall i \qquad 
x_{ij} \in \{0,1\}
\]

donde \(x_{ij}=1\) si el recurso \(i\) se asigna al turno \(j\), \(c_{ij}\) es el costo y \(d_j\) la demanda mínima.

**Herramienta:** HealthEye (CP-SAT) o Pyomo con solvers open source (CBC, GLPK).

### 6.2. Instrumento editable: Matriz de asignación óptima

| Recurso | Turno 1 | Turno 2 | Turno 3 | Costo total | Restricción activa |
|---|---|---|---|---|---|
| Enfermería | | | | | |
| Pabellón | | | | | |
| Camas | | | | | |

**Criterio de aceptación:** la solución óptima debe ser factible y verificable contra los casos analíticos de referencia (M/M/c, prioridades, bloqueo) antes de aplicarse a datos reales.

---

## 7. Fase 5 – Evaluación económica

### 7.1. Modelo de seis palancas (síntesis del documento previo)

| Palanca | Fórmula | Variable crítica | Fuente de calibración |
|---|---|---|---|
| **1. Horas de pabellón recuperadas** | \(V = H_{\text{lib}} \cdot C_{HP} \cdot f_r\) | \(H_{\text{lib}}\): horas liberadas | Registro de pabellón |
| **2. Reducción de suspensiones** | \(V = N_{\text{prog}} \cdot \Delta t_{\text{susp}} \cdot C_{\text{susp}}\) | \(\Delta t_{\text{susp}}\): reducción de tasa | REM |
| **3. Productividad quirúrgica** | \(V = \Delta P \cdot D_{\text{pab}} \cdot C_{\text{margen}}\) | \(\Delta P\): cirugías adicionales/día | Benchmark simulado |
| **4. Reducción de TOT** | \(V = N_{\text{rot}} \cdot \Delta TOT \cdot (C_{HP}/60) \cdot f_r\) | \(\Delta TOT\): minutos ahorrados | Sensores/registro |
| **5. Mejor uso de camas** | \(V = D_{\text{lib}} \cdot C_{\text{cama-día}} \cdot f_r\) | \(D_{\text{lib}}\): días-cama liberados | REM / GRD |
| **6. Reducción de lista de espera** | \(V = \Delta N_{\text{LE}} \cdot V_{\text{social}}\) | \(\Delta N_{\text{LE}}\): pacientes resueltos | SIGTE |

**Factor de realización \(f_r\):** conservador \(0,3\); central \(0,6\); optimista \(0,8\). **Regla de no doble contabilización:** no se suman horas de pabellón (1) y productividad (3) si miden el mismo recurso; no se suma lista de espera (6) con productividad (3) por el mismo paciente.

### 7.2. Referencia internacional de evaluación económica

Un estudio de Lean Six Sigma en un hospital privado de Kuwait (2025) utilizó simulación Arena para estimar un **valor presente del proyecto de 656.459 USD**, con **ahorros totales de 5.820.319 USD** hasta 2025. Otro estudio en un servicio de radiología en Perú reportó un **VAN de S/ 700.139** con un beneficio mensual de S/ 69.432. Estos valores son referencias de magnitud; no deben extrapolarse directamente a Chile sin ajuste por costos locales.

### 7.3. Instrumento editable: Ficha de cuantificación económica

| Concepto | Fórmula | Valor conservador | Valor central | Valor optimista | Fuente del dato |
|---|---|---|---|---|---|
| Horas de pabellón | | | | | |
| Suspensiones | | | | | |
| Productividad | | | | | |
| TOT | | | | | |
| Camas | | | | | |
| Lista de espera | | | | | |
| **Total (sin doble conteo)** | | | | | |

---

## 8. Fase 6 – Implementación

### 8.1. Hoja de ruta por olas

| Ola | Duración | Intervenciones | Responsable | Indicador de éxito |
|---|---|---|---|---|
| **Ola 1 (quick wins)** | 0–3 meses | Estandarización de TOT, redistribución de tareas, Kanban de insumos | Jefatura de pabellón | Reducción de TOT ≥ 5 min |
| **Ola 2 (capacidad)** | 3–6 meses | Reasignación de turnos, optimización de camas de recuperación | Dirección médica | \(W_q\) en cuello de botella −25 % |
| **Ola 3 (sostenibilidad)** | 6–12 meses | Monitorización con BSC, auditoría de suspensiones | Calidad y Finanzas | Sostenibilidad de indicadores |

### 8.2. Instrumento editable: Matriz de riesgos de implementación

| Riesgo | Probabilidad | Impacto | Mitigación | Responsable |
|---|---|---|---|---|
| Resistencia del personal | Media | Alto | Comunicación temprana y formación | RRHH |
| Falta de datos para calibrar | Alta | Medio | Plan de recolección paralelo | Estadística |
| Desplazamiento del cuello de botella | Media | Alto | Análisis de elasticidad de producción | COIPO |

---

## 9. Fase 7 – Seguimiento (Balanced Scorecard)

El sistema de seguimiento se alinea con el **Balanced Scorecard (BSC)** utilizado por el MINSAL para establecimientos autogestionados, que evalúa cuatro perspectivas: **sostenibilidad financiera, eficiencia operacional, gestión asistencial en red y calidad de la atención**. Para cada intervención se definen indicadores con frecuencia mensual, fuente del dato y meta.

### 9.1. Instrumento editable: Tablero de seguimiento

| Perspectiva BSC | Indicador | Fórmula | Meta | Frecuencia | Fuente |
|---|---|---|---|---|---|
| **Eficiencia operacional** | Ocupación de pabellón | Horas ocupadas / habilitadas | ≥ 90 % | Mensual | Registro de pabellón |
| **Eficiencia operacional** | Tasa de suspensión | Suspendidas / programadas | < 5 % | Mensual | REM |
| **Eficiencia operacional** | TOT | Minutos entre cirugías | ≤ 25 min | Semanal | Sensores |
| **Calidad** | Reingresos a 30 días | Reingresos / egresos | ≤ 5 % | Mensual | Sistema de altas |
| **Sostenibilidad financiera** | Costo por cirugía | Costo total / cirugías | Reducción ≥ 5 % | Trimestral | Finanzas |
| **Gestión asistencial** | Pacientes en lista de espera | Nº de registros | Reducción ≥ 10 % | Mensual | SIGTE |

---

## 10. Casos internacionales verificables

| Caso | Contexto | Intervención | Resultado cuantificado | Referencia |
|---|---|---|---|---|
| **Medicina interna (Turquía, 2025)** | Servicio de medicina interna de un hospital docente | VSM + TOC + simulación (Arena) | NVAT −44 % / −72 %; LoS −1 % / −12 %; tiempo de traslado −88 % / −92 % | Akbal & Doğan (2025), *IJMS* 32(1), 164–182 |
| **Radioterapia (Marruecos, 2025)** | Departamento de radioterapia, 945 pacientes | Lean Management + VSM | Retraso medio de inicio de tratamiento: 28,4 → 16,0 días (−43,7 %); no conformidad documental: 67,3 % → 10,7 % (−84,1 %) | Khalfi et al. (2025), *Oncology and Radiotherapy* |
| **Capacidad de camas (EE. UU., 2025)** | Hospital oncológico | Simulación DES para gestión de camas | Reducción de espera de admisión ≥ 30 min en 4 servicios (equivalente a 116 días/año) | Mokashi et al. (2025), *Journal of Medical Systems* |
| **Gestión de camas (Túnez, 2025)** | Unidad COVID-19 en hospital universitario | Simulación DES + optimización de recursos | Aumento de altas diarias del 40 % con reasignación de personal | Ben Said et al. (2025), *Taylor & Francis* |

**Nota:** estos resultados provienen de publicaciones revisadas por pares y son verificables en las fuentes citadas. No se atribuyen al HEC ni al INCA.

---

## 11. Consideraciones finales

1. **Datos del HEC y del INCA:** las cifras de capacidad y producción citadas provienen de fuentes oficiales (fichas de dotación, cuentas públicas). Cualquier valorización económica debe calibrarse con los costos internos de cada institución.
2. **No se inventan resultados:** este manual no reporta mejoras logradas en el HEC ni en el INCA; describe una metodología y ofrece instrumentos para que los equipos locales realicen su propio diagnóstico y cuantificación.
3. **Instrumentos editables:** todas las matrices y plantillas están diseñadas para ser completadas con datos reales y adaptadas a las particularidades de cada servicio.
4. **Herramientas open source:** HCDESLib, SimPy y Ciw están disponibles para validación cruzada; HealthEye se utiliza como motor principal de simulación y optimización, sin necesidad de desarrollar un simulador nuevo.

---

## Referencias verificables

1. Servicio de Salud Metropolitano Central. *Características del Hospital El Carmen de Maipú* (2025). https://ssmc.gob.cl/wp-content/uploads/2025/07/535976.pdf
2. Servicio Civil. *Ficha Hospital El Carmen de Maipú* (2025). https://adp.serviciocivil.cl/concursos-spl/opencms/permalink/382e5999-499d-11f0-ab94-6755d96a8f20
3. Instituto de Neurocirugía. *Cuenta Pública Participativa Gestión 2024* (2025). https://www.institutodeneurocirugia.cl/wp-content/uploads/2025/06/CUENTA-PUBLICA-2024.pdf
4. Akbal, H. & Doğan, N. Ö. (2025). Lean Process Improvement in Healthcare: A Study Using Value Stream Mapping, Theory of Constraints and Simulation. *International Journal of Management Studies*, 32(1), 164–182. https://doi.org/10.32890/ijms2025.32.1.9
5. Khalfi, S. et al. (2025). Improving Radiotherapy Department Performance through Lean Management: A Before-After Study. *Oncology and Radiotherapy*. https://www.oncologyradiotherapy.com
6. Mokashi, A. C. et al. (2025). A Simulation-Based Approach for Inpatient Capacity Management at a Hospital Dedicated for Cancer Treatment. *Journal of Medical Systems*. https://pubmed.ncbi.nlm.nih.gov
7. PROMSHA Methodology (2026). Process Mining and Simulation for Healthcare Analysis. *IEEE*. https://ieeexplore.ieee.org/document/11389744
8. HCDESLib (2024). Health Care Discrete Event Simulation Library. *TU Graz Repository*. https://repository.tugraz.at
9. MINSAL. *Indicadores Balanced Scorecard 2024* (2024). https://www.minsal.cl
10. Lean Six Sigma en hospital de Kuwait (2025). *ScienceDirect*. https://www.sciencedirect.com

---

**Fin del manual.**