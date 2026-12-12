# Estándar científico transversal para simuladores COIPO

**Versión:** 1.0 (borrador de referencia)
**Alcance:** HealthEye, QxFlow, AquaEye, PostalEye y módulos de Optimización.
**Estado:** Documento normativo propuesto. No ha sido contrastado con el código de los repositorios, porque no hubo acceso (la cuenta de GitHub no está vinculada a la sesión). Los umbrales numéricos son propuestas que deben aprobarse por el responsable técnico.

---

## 0. Principios

1. **Ninguna cifra se declara validada sin evidencia reproducible.** Cada afirmación de validación debe apuntar a una prueba con identificador, entrada, salida esperada y resultado registrado.
2. **Separar tres niveles:** verificación (¿el código implementa lo que el modelo describe?), validación (¿el modelo describe bien el sistema real o un caso de referencia?) y decisión (¿el resultado sirve para la decisión que se quiere tomar?).
3. **Datos públicos y sintéticos se etiquetan siempre** (sección 9).
4. **Los resultados se entregan con incertidumbre.** Un valor puntual sin intervalo no cumple este estándar, salvo en pruebas de conservación exacta.

---

## 1. Verificación del código

| Criterio | Requisito | Evidencia exigida |
|---|---|---|
| V1. Determinismo | Con misma semilla, misma entrada y misma versión, la salida es idéntica bit a bit (o dentro de tolerancia de punto flotante declarada). | Dos ejecuciones con hash de salida idéntico. |
| V2. Pruebas unitarias | Cada función de cálculo financiero, hidráulico, epidemiológico o de colas tiene pruebas con valores calculados a mano. | Reporte de pruebas con casos y tolerancias. |
| V3. Sin valores codificados | Parámetros fuera del código, en archivos de configuración versionados con fuente y fecha. | Inventario de constantes con su origen. |
| V4. Manejo de errores | Entradas inválidas (negativos donde no corresponde, NaN, unidades inconsistentes) producen error explícito, no resultado silencioso. | Pruebas de entradas degeneradas. |
| V5. Unidades | Cada magnitud declara unidad; las conversiones se prueban. | Tabla de unidades por variable. |

## 2. Validación del modelo

- **Casos analíticos de referencia (sección 4)**: el simulador debe reproducir soluciones cerradas o resultados publicados dentro de tolerancia.
- **Validación de comportamiento**: el modelo debe responder en la dirección esperada a cambios controlados de parámetros (pruebas de signo y monotonía).
- **Validación contra datos reales**: solo cuando existan datos con permiso de uso. Se reporta el error (por ejemplo, MAPE, RMSE o sesgo) con su intervalo, y el conjunto de datos debe quedar identificado.
- **Límites de validez**: cada modelo declara el rango de parámetros donde ha sido probado. Fuera de ese rango, la salida lleva advertencia.

## 3. Conservación de flujos y recursos

Aplica especialmente a QxFlow (colas y flujos), AquaEye (flujos hídricos) y PostalEye (flujo de piezas y capacidades).

- **Balance de masa/cantidad:** entradas − salidas − variación de almacenamiento = 0 en cada paso, con tolerancia máxima de 1e-9 relativa en pruebas de punto flotante.
- **Conservación de entidades discretas** (clientes, piezas, personas): llegadas = atendidas + en espera + en servicio + perdidas, en cada instante de registro.
- **Restricciones de capacidad:** ningún flujo ni almacenamiento supera su capacidad declarada; se registra cualquier violación.
- **No negatividad:** stocks y colas nunca toman valores negativos.
- **Consistencia entre niveles:** totales agregados igual a la suma de componentes.

## 4. Casos analíticos de referencia

Cada módulo debe incluir al menos los siguientes tipos de caso:

| Tipo | Ejemplo | Criterio |
|---|---|---|
| Solución cerrada | Cola M/M/1 con λ y μ conocidos: L = ρ/(1−ρ) | Error relativo ≤ 1 % con simulación larga (intervalo de confianza del 95 %). |
| Caso trivial | Sin demanda: salida nula; capacidad infinita sin restricción: sin pérdidas | Igualdad exacta. |
| Estado estacionario de balance | Flujo entrante igual a saliente: stock constante | Variación ≤ tolerancia. |
| Caso de referencia publicado | Resultado de un artículo o norma con parámetros explícitos | Dentro del intervalo publicado; se cita la fuente. |
| Caso económico con flujo de caja conocido | CAPEX, OPEX y tasa conocidos; VAN y TIR calculables a mano | Diferencia ≤ 0,01 % en VAN. |

Los casos de referencia deben estar en el repositorio, con entradas, salida esperada y fuente.

## 5. Reproducibilidad y semillas aleatorias

- Cada ejecución registra: versión del código (hash de commit), versión de dependencias, archivo de configuración con hash, semilla maestra y semillas derivadas por componente.
- Las simulaciones estocásticas usan un generador con semilla explícita; no se usa reloj ni estado global.
- Para resultados reportados: mínimo **30 réplicas independientes** con semillas distintas, o el número que demuestre convergencia del intervalo de confianza.
- Se documenta el periodo de calentamiento (warm-up) y cómo se eligió.
- **Criterio de aceptación:** con las mismas entradas y semillas, dos ejecuciones producen salidas idénticas.

## 6. Sensibilidad e incertidumbre

- **Análisis de sensibilidad local** (variación de un parámetro a la vez) y **global** (muestreo de Latin Hypercube o Sobol) para los parámetros con mayor impacto declarado.
- **Propagación de incertidumbre:** los parámetros de entrada inciertos se representan como distribuciones con fuente, no como valores puntuales.
- **Reporte:** media, mediana y percentiles 5 y 95 de los indicadores clave.
- Los parámetros cuya variación no altera la decisión se señalan como no críticos.

## 7. Validación económica: CAPEX, OPEX, ROI y payback

- **CAPEX:** suma de inversiones iniciales con fuente o supuesto explícito; sin doble conteo de depreciación.
- **OPEX:** costos anuales con base de cálculo declarada (fija o variable, con inflación si aplica).
- **Flujo de caja:** ingresos − OPEX − impuestos (si aplica) − CAPEX en el año correspondiente. Convención de fin o inicio de año declarada.
- **VAN:** tasa de descuento explícita; se prueba con flujos de caja sintéticos cuyo VAN se calcula a mano.
- **TIR:** se reporta solo si existe cambio de signo único; si hay múltiples raíces, se advierte.
- **ROI:** definición explícita (beneficio neto acumulado sobre inversión, o equivalente) y horizonte temporal.
- **Payback:** simple y descontado, ambos declarados. Si el flujo no recupera la inversión dentro del horizonte, la salida debe ser "no recuperado", nunca un número extrapolado sin aviso.
- **Prueba de consistencia:** VAN a la tasa TIR debe ser cero (tolerancia 1e-6 relativa).

## 8. Intervalos de confianza

- Todo indicador estocástico reportado incluye intervalo de confianza del 95 % (método declarado: normal con error estándar de réplicas, o bootstrap).
- Los intervalos se calculan con las réplicas independientes, no con los pasos de una misma corrida (evita subestimar la varianza por autocorrelación).
- Si el intervalo cruza el umbral de decisión, la conclusión se reporta como "no concluyente".

## 9. Trazabilidad de datos públicos y sintéticos

Cada conjunto de datos debe tener un registro con:

| Campo | Contenido |
|---|---|
| ID | Identificador único. |
| Tipo | Público, sintético o interno. |
| Fuente | URL o cita, fecha de consulta y licencia. |
| Transformaciones | Script o pasos aplicados. |
| Generación (sintéticos) | Método, semilla y parámetros de generación. |
| Uso permitido | Pruebas, calibración, demostración o validación. |
| Restricciones | Privacidad, anonimización o limitaciones de uso. |

- Los datos sintéticos no pueden presentarse como datos reales.
- Ningún dato sin fuente trazable se usa para validar.

## 10. Criterios de aceptación y rechazo

**Un módulo se acepta para una versión** solo si cumple:
1. Todas las pruebas bloqueantes (clasificación de la matriz) pasan.
2. Ningún caso analítico excede su tolerancia.
3. Las ejecuciones son reproducibles (criterio 5).
4. Los indicadores tienen intervalos de confianza cuando son estocásticos.
5. Los datos tienen trazabilidad completa.
6. La documentación declara límites de validez.

**Se rechaza** si:
- Hay una violación de conservación sin explicación.
- Una salida es negativa donde no puede serlo.
- Un resultado se presenta como validado sin prueba registrada.
- Un valor económico depende de una constante no documentada.

**Clasificación de hallazgos:**
- **Bloqueante:** impide aceptar la versión (error de cálculo, violación de conservación, resultado no reproducible, afirmación de validación sin prueba).
- **Importante:** afecta la calidad o interpretación, pero no invalida la versión; debe corregirse en la siguiente.
- **Mejora posterior:** no retrasa la versión.

## 11. Matriz de pruebas

Ver el archivo `matriz_pruebas_COIPO.csv` en la misma carpeta. Cada prueba tiene identificador, módulo, categoría, criterio de aceptación, prioridad y estado. El estado inicial de todas las pruebas es **NO EJECUTADA**: no hay código accesible para ejecutarlas.

---

## Limitaciones de este documento

- No se verificó el código de ningún repositorio.
- No se sabe qué significan F1–F9 ni los PR36–37, así que no se han mapeado a este estándar.
- Los umbrales (1 %, 1e-9, 30 réplicas, 95 %) son propuestas que requieren aprobación del responsable técnico.
