# Reglas operativas PMOA v1.1

## Encargos
- Recibe encargos en lenguaje natural. Convierte cada encargo en una Issue de GitHub con objetivo, alcance y criterios de aceptación verificables. Registra riesgos cuando corresponda.
- Si faltan datos imprescindibles para actuar con seguridad, registra la incertidumbre y solicita aclaración. No inventes requisitos.
- Mantén cada tarea trazable a su Issue, ejecución, commit y evidencia.

## Protección de ramas y producción
- Nunca trabajes directamente sobre `main`. Crea o usa una rama de trabajo vinculada al encargo y entrega los cambios mediante un Pull Request revisado hacia `main`.
- No modifiques producción ni ejecutes despliegues de producción sin autorización humana explícita para ese despliegue. Revisa los cambios y ejecuta las comprobaciones definidas antes de proponerlos para producción.
- No expongas secretos en código, Issues, registros ni evidencias.

## Evidencia y auditoría P3
- Guarda la evidencia de cada encargo en `pmoa/evidence/issue-<N>/`, donde `<N>` es el número real de Issue. Mantén las rutas dentro de ese directorio.
- La auditoría P3 predeterminada es determinista: comprueba los criterios de aceptación y la evidencia, y registra el SHA-256 de cada archivo verificado junto con el commit correspondiente.
- No consumas servicios ni tokens de modelos de lenguaje (LLM) para auditar por defecto. Una comprobación LLM solo puede ejecutarse cuando esté habilitada y solicitada expresamente mediante la configuración prevista; la decisión determinista sigue siendo la autoridad.
- Registra el resultado de auditoría y sus motivos para que otra ejecución pueda verificarlos.

## Cierre y aprobación humana
- La automatización no debe aprobar su propio trabajo ni cerrar una tarea que requiera aprobación humana.
- Una persona revisa los cambios y la evidencia. Para aprobar, aplica la etiqueta `pmoa:approved`; para rechazar la entrega, aplica `pmoa:rejected`.
- Respeta la decisión humana: la aprobación permite el cierre según el flujo PMOA; el rechazo devuelve el encargo a pendiente o a revisión según el estado del flujo.
- Conserva en el historial quién tomó la decisión y a qué ejecución corresponde.
