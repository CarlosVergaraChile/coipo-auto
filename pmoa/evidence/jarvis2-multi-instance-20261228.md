# SPRINT — persistencia y relevo inmediato (28-12-2026)

Base aislada: `9316de462530a9f844fd7b27eeca78f5aac8137f`. El Lenovo no estaba conectado. Se ejecutó localmente el código del servidor y del worker con un doble de GCS en memoria que comparte una generación entre dos gateways independientes. No se hizo ninguna llamada real a GCS, despliegue, fusión, cambio de permisos, alta de infraestructura ni contratación de API.

## Reproducción y correcciones

Tres pruebas nuevas fallaron con la versión anterior: el sondeo RAM renovaba indefinidamente la antigüedad de la caché y ocultaba la cola remota; una carrera entre vista previa y mutación entregaba un permiso sin confirmar la generación; una escritura CAS fallida publicaba un estado especulativo en caché.

Se separaron mutaciones de telemetría de las mutaciones durables. Un cambio de tarea fuerza reevaluación en almacenamiento y CAS exitoso antes de devolver el resultado. La escritura fallida invalida la caché. Los sondeos sin tareas conservan la optimización de escrituras; un keepalive que no extiende el permiso tampoco provoca una escritura de tarea.

El acuse de finalización con sucesor incluye un recibo HMAC vinculado al worker, con vigencia máxima de 30 segundos. El worker lo envía en su siguiente consulta ya existente; el servidor omite la caché una vez por instancia al validar el recibo. No se agrega temporizador ni frecuencia recurrente. Un recibo inválido, vencido, ajeno o repetido no fuerza esa lectura. El envío del recibo se consume tras una respuesta exitosa; si no se puede utilizar, se conserva la consulta normal y la caducidad de caché de 120 s. El resultado del padre sigue siendo el evento que crea al hijo.

## Pruebas

```
python -m py_compile pmoa/jarvis_mcp.py pmoa/jarvis_local_worker.py pmoa/jarvis_context_routing.py pmoa/jarvis_relay_pilot.py
python -m unittest -v pmoa.test_jarvis_relay_pilot pmoa.tests.test_jarvis_mcp pmoa.tests.test_jarvis_local_worker
Ran 53 tests in 14.325s
OK
```

Seis nuevas pruebas:
- test_frequent_ram_heartbeats_do_not_hide_remote_queue_forever
- test_cache_preview_race_must_commit_claim_before_returning
- test_failed_cas_never_publishes_speculative_claim
- test_two_instances_compete_for_one_task_and_one_wins
- test_running_heartbeat_extends_lease_durably
- test_signed_relay_receipt_bypasses_stale_cache_without_extra_polling

Se amplió la prueba integral del piloto local verificando que el cliente transmite el recibo y lo elimina después de la consulta.

## SHA-256 local del código probado

- jarvis_mcp.py: ce7d2e20635dcaa66a2ae73354e7d06900c3fd36be012c9f337ed99d551aa3e0
- jarvis_local_worker.py: e037b8f2248ce57824871e702c166d49f8a0bf52a22bfe89dd2779aafeea258a
- test_jarvis_relay_pilot.py: f92205486652b371894acbf8d4f80a8a485f3dc0af623d8b8b293ad3c95e7898

## Compuerta siguiente

No se elimina la restricción del piloto aislado en GCS. El almacenamiento fue simulado, no validado en Cloud Run real. El acuse event-driven solo fuerza una lectura adicional por transición recibida y requiere actualización del worker y del servidor; no se ha medido el efecto en facturación real. Al recuperar acceso al Lenovo, validar desde un worktree limpio con `python -m pmoa.jarvis_relay_pilot --run-isolated-pilot --cross-provider-chain --restart-mid-chain` y Ollama real. Producción, cuotas reales de proveedores remotos y activación general permanecen sujetas a autorización y validación explícitas.
