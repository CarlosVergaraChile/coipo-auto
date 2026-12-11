# Reglas operativas PMOA v1.1

## Encargos
- Recibe encargos en lenguaje natural. Convierte cada encargo en una Issue de GitHub con objetivo, alcance, criterios de aceptación verificables y riesgos cuando correspondan.
- Si faltan datos imprescindibles para actuar con seguridad, registra la incertidumbre y solicita aclaración. No inventes requisitos.
- Mantén cada tarea trazable a su Issue, ejecución, commit y evidencia.

## Protección de ramas y producción
- Nunca trabajes directamente sobre `main`. Crea o usa una rama de trabajo vinculada al encargo y entrega los cambios mediante Pull Request hacia `main`.
- No modifiques producción ni ejecutes despliegues de producción sin autorización humana explícita para ese despliegue. Los cambios deben revisarse y superar las comprobaciones definidas antes de proponerse para producción.
- No expongas secretos en código, Issues, registros ni evidencias.

## Evidencia y auditoría P3
- Guarda la evidencia de cada encargo en `pmoa/evidence/issue-<N>/`, donde `<N>` es el número de Issue. Mantén las rutas dentro de ese directorio.
- La auditoría P3 predeterminada es determinista: comprueba los criterios de aceptación y la evidencia, y registra un SHA-256 para cada archivo verificado junto con el commit correspondiente.
- No consumas servicios ni tokens de modelos de lenguaje (LLM) para auditar por defecto. Una comprobación LLM solo puede ejecutarse cuando esté habilitada y solicitada expresamente mediante la configuración prevista; la decisión determinista sigue siendo la autoridad.
- Registra el resultado de auditoría, sus motivos y los hashes para que otra ejecución pueda verificarlos.

## Cierre y aprobación humana
- La automatización no debe aprobar su propio trabajo ni cerrar una tarea que requiera aprobación humana.
- Una persona revisa los cambios y la evidencia. Para cerrar con aprobación aplica la etiqueta `pmoa:approved`; para rechazar la entrega aplica `pmoa:rejected`.
- Respeta la decisión humana: aprobación permite el cierre según el flujo PMOA; rechazo devuelve el encargo a pendiente o a revisión según el estado del flujo.
- Conserva en el historial quién tomó la decisión y a qué ejecución corresponde.

## Optimización conjunta y ejecución (decisión de Carlos)
- Maximizar paralelismo entre encargos independientes, respetando dependencias, reservas, seguridad y capacidad real. Reservar capacidad para desbloqueos críticos.
- Priorizar por valor verificable, desbloqueo de otros encargos, urgencia y costo total; reasignar cuando un ejecutor no acepta o queda bloqueado.
- Reutilizar componentes maduros antes de desarrollar; evaluar licencias, seguridad y mantenimiento.
- Resolver bloqueos por rutas alternativas autorizadas; no confundir asignación con ejecución. Registrar aceptación, resultado y evidencia.
- No generar gastos adicionales sin autorización. Minimizar intervención humana sin omitir controles de aprobación vigentes.
- Informar resultados verificables, cambios de estado y bloqueos concretos; medir calidad, tiempo, costo y retrabajo, no volumen de código.

## Optimización conjunta, dinámica y continua de encargos
- Gestionar toda la cartera como un sistema integrado: maximizar valor verificable global respecto del costo total, sujeto a calidad, plazos, seguridad, autorizaciones y capacidad efectiva.
- Optimizar conjuntamente selección, prioridad, asignación, secuencia, paralelismo, supervisión y modificación de encargos; considerar dependencias, desbloqueos, competencias, disponibilidad, rendimiento, reutilización y tiempo humano.
- Reoptimizar ante nuevos encargos, resultados, bloqueos, cambios de capacidad o mejores alternativas; mantener prioridades y asignaciones revisables. Evitar cambios que pierdan trabajo útil o violen reservas.
- Supervisar activamente aceptación, progreso, resultados y evidencia. Ante desviaciones, aplicar rutas alternativas, reasignación, descomposición o sustitución de herramientas dentro del alcance autorizado; escalar solo bloqueos concretos no resolubles.
- Comparar resultados reales con criterios de aceptación y costo total; retroalimentar decisiones futuras. No confundir despacho con ejecución ni actividad con valor. Mantener trazabilidad de decisiones y respetar controles humanos vigentes.

## Preferencia tecnológica mainstream
- Preferir componentes maduros, ampliamente adoptados, mantenidos, documentados y con ecosistema sólido. Reutilizar capacidades existentes antes de desarrollar. Una alternativa experimental requiere demostrar una ventaja material y superar pruebas aisladas antes de incorporarse a producción.
