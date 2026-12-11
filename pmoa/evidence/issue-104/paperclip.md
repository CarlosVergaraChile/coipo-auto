# JARVIS con Paperclip 2026.1207.0 · candidato 1

Entorno Linux x64, Node 24, servidor local privado en 127.0.0.1:3100 y PostgreSQL integrado 18.1. La instalación normal falló en OpenCode. Se omitieron los scripts generales y se reconstruyó únicamente el paquete de PostgreSQL para enlazar ICU. Dependencias transitivas sin bloqueo.

## Reproducción

Desde la raíz, en un operador Linux aislado con puerto 3100 libre, ejecutar:

```bash
python3 -m unittest discover -s pmoa/tests
node --check jarvis/app.js
bash -n pmoa/scripts/hostinger_transaction.sh
bash pmoa/scripts/check_paperclip.sh
```

El workflow manual paperclip-integration usa ese último script. Para reutilizar una instalación local, definir PAPERCLIP_BIN con la ruta absoluta al ejecutable. Para el buzón, instalar fuera del checkout y mantener el directorio privado entre lotes.

```bash
npm install --prefix "$RUNTIME" --ignore-scripts --no-audit --no-fund paperclipai@2026.1207.0
npm rebuild --prefix "$RUNTIME" @embedded-postgres/linux-x64
export PAPERCLIP_BIN="$RUNTIME/node_modules/.bin/paperclipai"
export JARVIS_PAPERCLIP_HOME="$RUNTIME/board"
export GITHUB_REPOSITORY=CarlosVergaraChile/coipo-auto
export JARVIS_COORDINATION_BRANCH=jarvis-coordination
bash pmoa/scripts/paperclip_local.sh --init-only
```

RUNTIME debe ser una ruta absoluta privada. Con GITHUB_TOKEN del bot de Actions y permisos de escritura de issues y contenidos, ejecutar el mismo script con --issue N para un sobre del propietario. Sin filtro procesa el lote. El script arranca y detiene el servicio por lote. No exponer el puerto. Para revertir, usar la entrada original sin JARVIS_PAPERCLIP_COMPANY y conservar el directorio. El workflow de producción sigue sin activar este modo.

## Resultados y límites

94 pruebas unitarias correctas. Se actualizó la expectativa de exclusión global previa para exigir exclusión por encargo. El ensayo local comprobó salud, creación, checkout concurrente con un 409, release, cambio low a critical, dos operaciones simultáneas, deduplicación y respuesta accepted/completed con GitHub simulado. Tras reiniciar, ffbf8fb8-8277-40c6-9549-e499b7511ea1 conservó done.

GitHub conserva la reserva con vencimiento y el resultado. Paperclip asigna mediante checkout y refleja el resultado. El lote ordena por priority antes de enviar hasta cuatro trabajos. No hay interrupción de trabajos en curso. Un reintento con reserva GitHub renovada puede liberar el checkout previo en la compañía dedicada. No compartir esa compañía con otros operadores. Si Paperclip falla durante la reserva se depende del vencimiento en GitHub. El estado terminal se vuelve a sincronizar al repetir la entrega.

Las identidades process no ejecutan modelos y tienen los despertares apagados. JARVIS invoca sus rutas restringidas existentes de Actions, Playwright y Gemini con facturación deshabilitada. codex-status comprueba solo el acceso del CLI. Sin prueba de inferencia, ejecución autónoma nativa, despliegue ni medición de costos del proveedor.
