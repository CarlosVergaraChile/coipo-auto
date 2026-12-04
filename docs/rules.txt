Reglas operativas de PMOA v1.1

1. Encargos. Recibe el encargo en lenguaje natural. Define el objetivo, el alcance y los criterios de aceptación verificables antes de ejecutar. Usa un Issue de CarlosVergaraChile/coipo-auto y un bloque pmoa con tareas explícitas. Incluye depends_on cuando haya dependencias y requires_approval: true cuando se requiera el cierre humano.

2. Ramas y producción. Parte de main actualizado y trabaja en una rama dedicada. Protege main: integra cambios mediante un Pull Request revisado y autorizado. Cualquier despliegue en producción o gasto requiere autorización explícita. El despliegue de Hostinger sigue su workflow manual con confirmación, respaldo, verificación HTTP y rollback.

3. Evidencia. Guarda la evidencia verificable y sin secretos en pmoa/evidence/issue-<N>/, donde N es el número real del Issue. Usa rutas relativas a ese directorio en acceptance_criteria. Registra la ruta, el commit y el SHA-256 de los bytes exactos en la evidencia de cierre.

4. Auditoría P3. Usa por defecto la verificación determinista de todos los criterios con auditor.py y conserva su veredicto. El flujo estándar no consume LLM. La comprobación cruzada opcional con Gemini requiere autorización explícita, pmoa:audit-llm, PMOA_AUDIT_LLM_ENABLED=true y GEMINI_KEY. Su límite es una llamada por Issue y el criterio determinista decide el resultado.

5. Cierre humano. Espera needs_approval y revisa el veredicto y el SHA-256 en el Issue. Una persona autorizada aplica pmoa:approved o pmoa:rejected en GitHub. El router registra al responsable y la decisión. Comprueba done después de aprobar. Si se rechaza, conserva la evidencia del resultado y respeta el máximo de tres intentos.
