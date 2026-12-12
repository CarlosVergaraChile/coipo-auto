# Operación de JARVIS v0.2 (Hostinger + Google Cloud Run)

## Arquitectura
- **Frontend (`jarvis/`):** `index.html`, `styles.css` y `app.js` publicados en `https://carlosvergaradelrio.online/jarvis/` mediante `PMOA JARVIS deploy`.
- **Backend (`pmoa/jarvis_server.py` + `pmoa/jarvis_gemini.py`):** Contenedor Python sin dependencias externas en Google Cloud Run (`lithe-catbird-498815-t0`), autenticado mediante `JARVIS_ACCESS_TOKEN` y `Bearer` HMAC en memoria.

## Variables de entorno requeridas en el servidor
- `GEMINI_API_KEY`: Clave de Google AI Studio / Gemini API (nunca en HTML, JS, `localStorage` ni repositorio).
- `JARVIS_ACCESS_TOKEN`: Clave privada del titular para iniciar sesión desde `/jarvis/`.
- `JARVIS_SIGNING_SECRET` (opcional): Secreto HMAC para firmar tokens de sesión de 12 h.

## Coordinación y control económico

La orquesta usa una rama de datos del repositorio privado de JARVIS. Para
habilitarla, inicializa `orchestra.json` en una rama dedicada
`jarvis-coordination` con `{"modes":{},"queue":[]}`. Configura
`JARVIS_COORDINATION_BRANCH` con el nombre de esa rama y reutiliza el token
existente solo si ya permite leer asuntos y escribir en esa rama. Conserva el
historial de la rama de datos al desplegar o revertir el contenedor.

La API autenticada `GET /api/orchestra` muestra modos y encargos en cola.
`POST /api/orchestra` acepta `update_agent` con `agent_id` y `mode`, o
`enqueue` con el `issue_number` de un asunto abierto. La cola conserva solo
el número del asunto. Los conflictos de escritura se vuelven a intentar hasta
tres veces. Un almacén inaccesible devuelve HTTP 503.

La cuota y el costo de cada agente aparecen como desconocidos hasta contar
con evidencia verificable. Esta versión permite registrar modos y asuntos.
El despacho y las reservas para agentes externos siguen
pendientes de un canal de ejecución con cuota y costo comprobados.

Las consultas privadas a Gemini respetan la lista explícita existente
`JARVIS_RESEARCH_VERIFIED_NO_COST`. Para habilitar el chat, confirma que el
proyecto y modelo permiten consumo sin cargos y agrega `gemini` a la lista.
Retira la habilitación si cambia la condición comprobada. La lista funciona
como autorización operativa y no consulta ni reserva cuota del proveedor.

## Pruebas locales
```bash
node --check jarvis/app.js
python3 -m unittest discover -s pmoa/tests -v
```

Con Playwright y Chromium ya disponibles, el flujo local de navegador se
comprueba con `python3 -m pmoa.tests.browser.jarvis_smoke --chromium-path /usr/bin/chromium`.
Usa un servidor local, un proveedor simulado y vistas de escritorio y Android.

## Costos efectivos y potenciales
- **Hostinger:** Ya contratado (\$0 adicional).
- **Google Cloud Run (`us-central1`, 256 MiB, máx. 2 instancias):** \$0 dentro de la capa gratuita mensual (2 millones de solicitudes, 180.000 vCPU-s, 360.000 GiB-s).
- **Gemini API (`gemini-2.5-flash`):** \$0 en capa gratuita de AI Studio o pago por uso bajo Tier 1 según consumo.

## Rollback
- **Frontend:** `PMOA JARVIS deploy` conserva respaldo en `$HOME/.pmoa-backups/jarvis` y revierte automáticamente si falla la verificación HTTPS/SHA-256.
- **Backend:** En Cloud Run, revertir tráfico a la revisión anterior desde `gcloud run services update-traffic` o la consola de Cloud Run.

## Buzón de encargos

El workflow **JARVIS mailbox** recibe asuntos abiertos del titular con título
`[COIPO mailbox] jarvis`. El cuerpo JSON incluye `protocol: coipo-mailbox-v1`,
`recipient: jarvis`, `sender`, `task` y `operation`. Las operaciones
habilitadas son `verify` (regresión local sobre la revisión de `main`) y
`research` (metadatos del catálogo aprobado). La entrada `task` se conserva
como contexto del asunto y nunca se interpreta como comando. Un `request_id`
opcional permite deduplicar encargos idénticos entre asuntos.

El workflow procesa nuevos encargos, vuelve a consultar el buzón cada seis
horas y ejecuta una revisión semanal del catálogo y la regresión. El registro
de resultados y reservas con vencimiento queda en `orchestra.json`, y los
comentarios `accepted`, `completed` o `blocked` se publican en el asunto.
El modo OFF pausa nuevos despachos. La investigación conserva cambios del
catálogo y señala licencias sin confirmar y proyectos archivados. Los cambios
de código que resulten de la revisión siguen el proceso COIPO de PR.

## Agentes y mantenimiento del portafolio

El buzón admite `operation: review` para una revisión acotada de herramientas
públicas por Gemini. Usa exclusivamente el secreto dedicado del nivel gratuito
ya definido por PMOA. El encargo privado nunca se envía al proveedor. La
respuesta debe ajustarse al contrato de salida y solo se registra el agente
como verificado después de una ejecución exitosa. OFF prevalece sobre la
selección. Los demás agentes necesitan un canal autorizado y comprobable para
recibir encargos sin intervención.

**COIPO portfolio maintenance** consulta semanalmente los repositorios COIPO
conocidos y el catálogo de herramientas. El flujo registra accesos no
verificables y decisiones de evaluación. Si cambia el catálogo, un trabajo
independiente vuelve a obtener las fuentes y ejecuta la regresión. La
integración automática abre una rama y un PR, y solo puede publicar
`docs/coipo-maintenance.json`. El PR identifica la ejecución que lo verificó.
Puede revertirse desde GitHub con el flujo habitual de revisión. Los cambios
de código, permisos, configuración y despliegue de otros repositorios
requieren sus respectivos canales y controles.

La operación `browser` reserva el agente Playwright y ejecuta la prueba
de aceptación local en el runner, con escritorio y Android emulado. Chromium
se prepara solo cuando existe un encargo elegible. En `review`, cuando
Gemini carece de un canal gratuito habilitado, GitHub Actions puede verificar
determinísticamente la licencia y el estado del repositorio público de
Playwright, y devuelve la fuente utilizada.

Para compatibilidad con #107 y #108, verify_repository equivale a verify y
research_catalog equivale a research. Las respuestas guardadas son definitivas
para su request_id. Una nueva ejecución requiere un identificador nuevo.
