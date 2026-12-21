# PMOA v1.2

## Gestión de compromisos

`python -m pmoa.continuity --commitments --github` imprime el inventario priorizado de tareas locales y Issues abiertos de GitHub usando el token de lectura ya configurado. Capataz actualiza la misma vista en su ciclo periódico; sin token, publica `github_token_not_configured` y conserva el inventario local. Incluye responsable, próxima acción, vencimiento, evidencia y bloqueos cuando esos datos están disponibles; los ausentes permanecen desconocidos. La puntuación combina valor/beneficio comercial ya usado por `coipo_dispatcher`, prioridades P0–P3 declaradas y urgencia determinista según vencimiento. Informa composición observada cuando hay categorías conocidas y mantiene el objetivo de 80% producción y 20% mejora continua.

Una tarea en ejecución solo puede recuperarse cuando su lease vence o se libera explícitamente con su `lease_id` y `fence`. Un heartbeat vencido por sí solo no autoriza reasignación. Las tareas pausadas quedan fuera del despacho; `plan_dispatch` mantiene las restricciones de cuota verificada, costo cero, capacidad y aislamiento de alcance. La reasignación vuelve a adquirir un lease cercado con request id determinista, para evitar ejecuciones duplicadas.

`record_result` registra el resultado como `awaiting_verification`. Para cerrar, el flujo llama `ContinuityCoordinator.verify_and_close_task(...)`, que ejecuta el auditor P3 local sobre los criterios y archivos de evidencia, calcula SHA-256 y exige un commit válido y veredicto `passed`. El acuse de CI, un nombre de agente o un resultado del ejecutor no sustituyen esta auditoría.

`python3 pmoa/scripts/cockpit.py` genera `pmoa/state/cockpit_summary.json` a partir de `pmoa/state/tasks.json`. El router también publica este resumen como artefacto por ejecución, con el estado del Issue procesado. El contador de correcciones excluye el intento inicial. El máximo total es de tres intentos.

Para solicitar aprobación, agrega `"requires_approval": true` a la especificación de la tarea en el bloque `pmoa` del Issue. Tras verificar la evidencia, el router deja una sola solicitud pendiente por Issue. Una persona con permiso de escritura, mantenimiento o administración puede aplicar `pmoa:approved` o `pmoa:rejected`. El comentario registra su usuario, la decisión y el intento. Si hay otro ciclo, vuelve a aplicar la etiqueta cuando aparezca la nueva solicitud. La aprobación cierra la tarea con la evidencia verificada. El rechazo la devuelve a pendiente para el próximo ciclo o la escala si consumió los tres intentos.

## Auditoría independiente P3

El auditor comprueba que los archivos de evidencia sean seguros, legibles y no vacíos, verifica cada criterio literal y calcula el SHA256 del contenido. El router registra el veredicto y la razón antes de completar la tarea o solicitar aprobación. Un paso separado vuelve a verificar los comprobantes deterministas de la ejecución antes de publicar el artefacto del panel.

La comprobación cruzada con Gemini es opcional. Requiere la etiqueta `pmoa:audit-llm`, la variable de repositorio `PMOA_AUDIT_LLM_ENABLED=true` y el secreto `GEMINI_KEY`. El modelo fijo recibe solo muestras acotadas de la evidencia y los criterios literales, sin el cuerpo del Issue. El router reserva como máximo una llamada por Issue antes de contactar al proveedor, con una entrada de hasta 4096 bytes, hasta 64 tokens de salida y sin reintento. Configura también una cuota apropiada en el proyecto de Gemini antes de habilitar esta opción a nivel de repositorio. El veredicto determinista prevalece ante falta de presupuesto, errores o desacuerdo del modelo. La comprobación cruzada puede generar consumo en el proyecto de Gemini.

## Workflow manual de Hostinger

Selecciona una ruta administrada y activa `confirm_production` para autorizar el despliegue. El job usa el entorno `hostinger-production`. La configuración pertenece a ese entorno. La ruta `portfolio/` publica el `portfolio/index.html` del commit fijado en `cartera-staging`.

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

GitHub proporciona `GITHUB_TOKEN`. La variable del repositorio `PMOA_NATURAL_LLM_ENABLED=true` y uno de los secretos opcionales `GEMINI_API_KEY` u `OPENAI_API_KEY` habilitan la clasificación externa. Si están ambos, se usa Gemini. Un encargo candidato a diagnóstico puede generar una llamada con el texto del Issue o del despacho. Evita incluir datos sensibles. Si falta el modelo o falla la llamada, se aplica la clasificación determinista. `HOSTINGER_API_TOKEN` habilita el inventario de sitios de la cuenta. La aprobación humana no habilita operaciones de escritura sobre repositorios ni sobre Hostinger en este flujo.

El diagnóstico audita estáticamente la documentación y Python de PMOA, lista la raíz del repositorio actual o consulta la primera página de sitios de Hostinger, según el alcance. El JSON contiene solo los resultados seleccionados y el estado de disponibilidad de las integraciones. Se genera en `pmoa/evidence/issue-N/` y se publica como artefacto con retención de 14 días. El comentario muestra el SHA-256 y un bloque de seguimiento. Para tramitarlo como tarea del router, copia ese bloque a la descripción del Issue, conserva el JSON en esa ruta en una rama de revisión y ejecuta **PMOA router** sobre dicha rama con el número del Issue.

### Entrevista y confirmación

Usa `pmoa:refine` al solicitar una entrevista. Los encargos ambiguos o que seleccionan varias integraciones también pasan por refinamiento. PMOA propone un prompt con agente, herramientas, alcance y criterios. Hace hasta cuatro preguntas y actualiza un único comentario de entrevista cuando recibe respuestas de colaboradores autorizados. Los comentarios de bots y Pull Requests quedan excluidos.

Tras recibir un alcance ejecutable, solo `CarlosVergaraChile` puede confirmarlo con un comentario que diga `ejecuta`, `ok` o `aprobado`. El flujo pasa a `pmoa:ready`, sella `pmoa/evidence/issue-N/prompt_final.md` con SHA-256 y ejecuta el diagnóstico permitido. El prompt y el diagnóstico quedan en el artefacto de esa ejecución. La confirmación autoriza el diagnóstico. El cierre de la tarea sigue dependiendo de la etiqueta humana `pmoa:approved`.

### Delegación de código a Codex

El router conserva las acciones afirmativas investigar, diseñar, construir, corregir, probar, publicar y monitorear. Una solicitud de cambios mantiene su intención y el Issue muestra si está pendiente de autorización o de ejecutor. El titular puede escribir `/pmoa ejecutar` en la primera línea de un Issue nuevo, como comentario en un Issue abierto, o en `natural_request` de **PMOA natural orchestrator** junto al número del Issue. El comentario persistente de GitHub Actions registra la cuenta del titular y el SHA-256 del título y cuerpo. Si cambia el encargo, se requiere una autorización para el nuevo alcance.

La vía seleccionada combina [Codex CLI no interactivo](https://learn.chatgpt.com/docs/non-interactive-mode) con Git y GitHub CLI en una máquina dedicada con sesión ChatGPT. El [GitHub Action de Codex](https://learn.chatgpt.com/docs/github-action) requiere configurar una clave API. La [integración de GitHub](https://learn.chatgpt.com/docs/third-party/github) documenta revisión de PR con `@codex review`. [Codex Cloud](https://learn.chatgpt.com/docs/cloud) es otra vía de delegación cuando existe un entorno habilitado. El adaptador actual invoca `codex exec` con sandbox de escritura limitada y red desactivada para las herramientas del agente. Requiere una máquina de ejecución sin datos privados, que tenga como únicos accesos los necesarios para el repositorio y la sesión de Codex. La sesión se trata como una dependencia y su disponibilidad y cuota dependen de la cuenta.

Ejecuta desde el repositorio con `gh` autenticado, Codex CLI compatible y un directorio de estado privado fuera del repositorio.

```sh
python3 -m pmoa.scripts.codex_executor 53 \
  --base SHA_COMPLETO \
  --state-dir /ruta/privada/pmoa/issue-53 \
  --allow jarvis/index.html --allow jarvis/styles.css --allow jarvis/app.js
```

El ejecutor comprueba el recibo antes de invocar el agente. Usa un clon independiente por intento con una lista exacta de archivos permitidos y conserva estado, revisión base, intento y commit de entrega. Los fallos quedan registrados y `--retry` abre un intento limpio, hasta un máximo de tres. Los comandos independientes pueden ejecutarse en paralelo con distintos directorios por Issue. Las dependencias y la auditoría P3 siguen en el router de tareas.

Después de revisar el commit preparado, repite la misma invocación con `--reviewed-commit SHA_REVISADO --branch fix/pmoa-v1.2-routing --pr 55` para entregar a un PR existente. Para un encargo independiente, una rama libre y sin `--pr` permiten crear un borrador hacia `main`. La entrega queda `review_pending`. El SHA del PR, el resultado de Actions y la revisión humana proporcionan la evidencia de aceptación. Las claves de OpenAI, GitHub y Hostinger quedan fuera del entorno del agente. La publicación en Hostinger mantiene su propio control en el [procedimiento de JARVIS](../docs/jarvis-hostinger.md).

### Alternativa con Google AI Studio

El mismo ejecutor admite `--provider gemini` con salida estructurada. Los cambios se escriben en el clon aislado, pasan la verificación de rutas y quedan como un commit para revisión. El modelo no ejecuta comandos ni recibe credenciales de GitHub. GitHub Actions conserva la verificación independiente.

La configuración del ejecutor exige `PMOA_GEMINI_FREE_TIER_KEY` de un proyecto dedicado sin facturación y la confirmación `PMOA_GEMINI_BILLING_DISABLED=true` del administrador que verificó ese proyecto. El segundo ajuste registra la comprobación administrativa. La API de generación no devuelve el estado de facturación. Las claves de los smoke tests y los proveedores de pago quedan fuera de esta vía. Cada intento hace una sola llamada. Los fallos siguen el mismo estado y límite de intentos.

Para #53 existe `--public-jarvis-brief`. Usa un directorio nuevo de estado para Gemini y las tres rutas `jarvis/index.html`, `jarvis/styles.css` y `jarvis/app.js` con `--allow`. Se reutiliza el recibo de autorización existente. Se envía una ficha pública genérica y los enlaces reales se insertan localmente después de recibir la respuesta. Otros proyectos requieren una revisión publicada en el repositorio público para enviar contexto. El commit preparado entra al flujo normal de revisión y CI.

Para probar #53 desde GitHub Actions, guarda la clave dedicada de un proyecto marcado **Free tier** y sin facturación en el secreto de repositorio `PMOA_GEMINI_FREE_TIER_KEY`. Guardarla bajo ese nombre confirma esa condición para este workflow. El titular puede iniciar **PMOA natural orchestrator** con `natural_request=/pmoa gemini` e `issue_number=53`. La ejecución usa el recibo vigente, produce un parche en un artefacto privado y requiere revisión antes de incorporarlo.
