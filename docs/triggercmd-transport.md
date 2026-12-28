# COIPO — TRIGGERcmd, canal alternativo (#244)

## Estado comprobado (2026-12-28)

La conexión ChatGPT → TRIGGERcmd → agente Windows fue comprobada con un comando fijo de diagnóstico y un encargo público de Perplexity Computer CLI que devolvió texto. No se publican nombres de dispositivo, prompts, resultados comerciales, runId ni URL de sesión. El canal independiente de Cloud Run está operativo desde ChatGPT; el nuevo adaptador de COIPO es candidato, desactivado por defecto y probado con transporte simulado. No equivale a JARVIS autónomo en producción.

## Integración local, no infraestructura nueva

En clientes MCP compatibles, preferir OAuth en el servidor oficial https://www.triggercmd.com/mcp. Documentación: https://docs.triggercmd.com/MCPServer.md y https://docs.triggercmd.com/Commands.md. El plan gratuito tiene límites, no habilitar gasto.

Para un ejecutor local Python no interactivo, `python -m pmoa.triggercmd_transport dispatch` y `python -m pmoa.triggercmd_transport result` permiten un comando concreto configurado por su propietario. Requiere autorización y autenticación separadas:

- COIPO_TRIGGERCMD_ENABLED=1 solo durante un piloto explícito.
- TRIGGERCMD_TOKEN en entorno privado del proceso; no guardarlo en Git, logs ni chat. El token da acceso a toda la cuenta, no es una credencial de alcance mínimo. No habilitar si el entorno o la cuenta contiene comandos sensibles; OAuth o una cuenta aislada son preferibles.
- COIPO_TRIGGERCMD_COMPUTER y COIPO_TRIGGERCMD_FIXED_COMMAND seleccionados por el propietario, sin parámetros; nunca usar PowerShell arbitrario ni valores dictados por un LLM.
- COIPO_TRIGGERCMD_APPROVAL_ID nuevo únicamente tras autorización humana específica; la reserva local se guarda antes de enviar. Ante error ambiguo no se reintenta ni se cambia el identificador para saltar la reserva.
- En el agente Windows: comando fijo, foreground, Allow Parameters false, Return Output true. Sin administrador, sin scripts generales, sin credenciales en el comando.
- Para Perplexity usar únicamente investigación pública/sintética, cloud explícito, recarga desactivada, saldo promocional y fecha límite verificados. No activar API de pago ni reejecutar un encargo ya finalizado.

La consulta de resultado no dispara una nueva tarea. El retorno de texto se trata como datos no confiables; una aceptación no demuestra ejecución exitosa. Separar autorización de producción, fuentes y evaluación comercial. TRIGGERcmd limita tamaño de salida (consultar documentación); resultados extensos necesitan entrega segura privada. No añadir al selector AUTO ni Telegram. La reserva deduplica un encargo solamente en el mismo directorio de estado local; no coordina distintos equipos ni reemplaza la cola autoritativa. Antes de usar autónomamente desde JARVIS, validar auth y un comando diagnóstico fijo sin consumo y revisar el registro de aprobaciones y WIP.

## Reversión

Desactivar COIPO_TRIGGERCMD_ENABLED, revocar acceso del cliente y retirar los comandos autorizados en el agente. No borrar estado de reservas para reintentar una ejecución incierta.
