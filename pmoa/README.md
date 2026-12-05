# PMOA v1.1

`python3 pmoa/scripts/cockpit.py` genera `pmoa/state/cockpit_summary.json` a partir de `pmoa/state/tasks.json`. El router también publica este resumen como artefacto por ejecución, con el estado del Issue procesado. El contador de correcciones excluye el intento inicial. El máximo total es de tres intentos.

Para solicitar aprobación, agrega `"requires_approval": true` a la especificación de la tarea en el bloque `pmoa` del Issue. Tras verificar la evidencia, el router deja una sola solicitud pendiente por Issue. Una persona con permiso de escritura, mantenimiento o administración puede aplicar `pmoa:approved` o `pmoa:rejected`. El comentario registra su usuario, la decisión y el intento. Si hay otro ciclo, vuelve a aplicar la etiqueta cuando aparezca la nueva solicitud. La aprobación cierra la tarea con la evidencia verificada. El rechazo la devuelve a pendiente para el próximo ciclo o la escala si consumió los tres intentos.

## Auditoría independiente P3

El auditor comprueba que los archivos de evidencia sean seguros, legibles y no vacíos, verifica cada criterio literal y calcula el SHA256 del contenido. El router registra el veredicto y la razón antes de completar la tarea o solicitar aprobación. Un paso separado vuelve a verificar los comprobantes deterministas de la ejecución antes de publicar el artefacto del panel.

La comprobación cruzada con Gemini es opcional. Requiere la etiqueta `pmoa:audit-llm`, la variable de repositorio `PMOA_AUDIT_LLM_ENABLED=true` y el secreto `GEMINI_KEY`. El modelo fijo recibe solo muestras acotadas de la evidencia y los criterios literales, sin el cuerpo del Issue. El router reserva como máximo una llamada por Issue antes de contactar al proveedor, con una entrada de hasta 4096 bytes, hasta 64 tokens de salida y sin reintento. Configura también una cuota apropiada en el proyecto de Gemini antes de habilitar esta opción a nivel de repositorio. El veredicto determinista prevalece ante falta de presupuesto, errores o desacuerdo del modelo. La comprobación cruzada puede generar consumo en el proyecto de Gemini.

## Workflow manual de Hostinger

Selecciona una ruta administrada y activa `confirm_production` para autorizar el despliegue. El job usa el entorno `hostinger-production`. La configuración pertenece a ese entorno.

| Ajuste | Valor esperado |
|---|---|
| `HOSTINGER_SOURCE_SHA` | SHA completo del commit de `CarlosVergaraChile/cartera-staging`. |
| `HOSTINGER_HOST`, `HOSTINGER_PORT`, `HOSTINGER_USER` | Destino SSH. |
| `HOSTINGER_FINGERPRINT` | Huella SHA256 de la clave ed25519 de Hostinger, obtenida por un canal de confianza. |
| `HOSTINGER_WEBROOT`, `HOSTINGER_BACKUP_ROOT` | Rutas absolutas en el mismo sistema de archivos. El respaldo debe quedar fuera del directorio público y tener permisos 700. |
| `HOSTINGER_ORIGIN` | Origen público HTTPS, sin ruta. |
| Secreto `HOSTINGER_SSH_KEY` | Clave privada del usuario de despliegue. |
| Secreto `HOSTINGER_SOURCE_TOKEN` | Token de lectura cuando el repositorio fuente exige credenciales adicionales. |

El servidor debe disponer de Bash, GNU coreutils, tar, curl, diff y flock. El despliegue conserva los archivos existentes ajenos al paquete y verifica HTTP 200 y el SHA256 del contenido de las páginas de control. Para `finanzas/` verifica Novis y Equifax. Un fallo de verificación activa la restauración en el servidor. Si la ruta era nueva, el respaldo registra su ausencia y el rollback restablece ese estado.

El artefacto del workflow contiene `pmoa/state/hostinger_deploy_evidence.json`. Si se pierde la confirmación del servidor, el resultado queda bloqueado con fase `remote_result_unconfirmed`, para distinguirlo de un rollback confirmado. El respaldo permanece en el servidor bajo el identificador de respaldo registrado.

## Encargos en lenguaje natural

Abre un Issue de texto libre desde una cuenta con permiso de escritura, mantenimiento o administración. La etiqueta `pmoa:natural` permite volver a procesar un Issue de texto libre. Los Issues con bloque `pmoa` siguen entrando al router de tareas. En Actions también puedes ejecutar **PMOA natural orchestrator** con `natural_request` y, opcionalmente, `issue_number`. Si omites el número, el resultado queda en el resumen de la ejecución y en su artefacto.

GitHub proporciona `GITHUB_TOKEN`. Los secretos opcionales `GEMINI_API_KEY` y `OPENAI_API_KEY` habilitan la clasificación externa. Si están ambos, se usa Gemini. Un encargo candidato a diagnóstico puede generar una llamada con el texto del Issue o del despacho. Evita incluir datos sensibles. Si falta el modelo o falla la llamada, se aplica la clasificación determinista. `HOSTINGER_API_TOKEN` habilita el inventario de sitios de la cuenta. La aprobación humana no habilita operaciones de escritura sobre repositorios ni sobre Hostinger en este flujo.

El diagnóstico audita estáticamente la documentación y Python de PMOA, lista la raíz del repositorio actual o consulta la primera página de sitios de Hostinger, según el alcance. El JSON contiene solo los resultados seleccionados y el estado de disponibilidad de las integraciones. Se genera en `pmoa/evidence/issue-N/` y se publica como artefacto con retención de 14 días. El comentario muestra el SHA-256 y un bloque de seguimiento. Para tramitarlo como tarea del router, copia ese bloque a la descripción del Issue, conserva el JSON en esa ruta en una rama de revisión y ejecuta **PMOA router** sobre dicha rama con el número del Issue.

### Entrevista y confirmación

Usa `pmoa:refine` al solicitar una entrevista. Los encargos ambiguos o que seleccionan varias integraciones también pasan por refinamiento. PMOA propone un prompt con agente, herramientas, alcance y criterios. Hace hasta cuatro preguntas y actualiza un único comentario de entrevista cuando recibe respuestas de colaboradores autorizados. Los comentarios de bots y Pull Requests quedan excluidos.

Tras recibir un alcance ejecutable, solo `CarlosVergaraChile` puede confirmarlo con un comentario que diga `ejecuta`, `ok` o `aprobado`. El flujo pasa a `pmoa:ready`, sella `pmoa/evidence/issue-N/prompt_final.md` con SHA-256 y ejecuta el diagnóstico permitido. El prompt y el diagnóstico quedan en el artefacto de esa ejecución. La confirmación autoriza el diagnóstico. El cierre de la tarea sigue dependiendo de la etiqueta humana `pmoa:approved`.
