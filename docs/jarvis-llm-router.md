# Enrutamiento de conversación de JARVIS (Issue #240)

El backend de JARVIS vive en `pmoa/`; `jarvis/` contiene el sitio estático público. El nuevo `pmoa/llm_router.py` utiliza la biblioteca estándar de Python y el Dockerfile existente, sin dependencias ni cambios de CSP.

## Alcance y flujo

- `POST /api/ask` conserva su formato histórico `{"prompt":"..."}` y acepta un historial `messages` de textos, roles alternados `user` y `assistant`, terminado en el turno de usuario actual. Si también se incluye `prompt`, debe corresponder al último turno. El servidor mantiene el control del mensaje `system` y agrega como antes la memoria activa y contexto operativo al turno actual. No incluye automáticamente resultados de otras conversaciones.
- Dentro de cada ejecución se congela el historial normalizado y se vuelve a serializar íntegramente al proveedor alternativo; Gemini utiliza `systemInstruction` y roles `user/model`. No se recorta silenciosamente el historial: se rechazan más de 240.000 bytes de historia aportada.
- La HUD conserva los turnos en RAM de la sesión conectada, sin guardarlos en almacenamiento del navegador; recargar, desconectar o autenticar otra sesión los reinicia. Los clientes API pueden suministrar la historia completa en cada petición.
- Clasificación determinista: código/PR → OpenAI, DeepSeek, Gemini, Groq; contexto largo (12.000 caracteres de conversación o indicación explícita) → Gemini, DeepSeek, OpenAI, Groq; consulta rápida → Gemini, DeepSeek, Groq, OpenAI. No hay llamada LLM para clasificar.
- Se continúa con el siguiente proveedor elegible ante 429, 400 específicamente de contexto, 401, 500/502/503, timeout, desconexión o respuesta vacía. Un error 400 distinto detiene la ruta externa; el resultado local mantiene disponible la interfaz. No se repite un proveedor individual.
- El timeout pasado al transporte HTTP no supera 45 segundos y se reserva un presupuesto total nominal de 90 segundos para iniciar intentos. El timeout de urllib es de operaciones de red, no una garantía absoluta de tiempo de pared si un servidor remite datos lentamente.
- La respuesta incluye `routing` con modo, proveedor, modelo, respaldo, tipo de tarea, motivos normalizados e indicación legible en HUD/Orquesta. Nunca se incluye la excepción cruda ni la clave. El modo local se distingue de una respuesta de modelo. El buzón de agentes (mailbox) conserva su flujo previo.

La selección aquí aplica **a conversación HTTP de JARVIS**, no a ejecución remota del CLI, despachos del worker ni el piloto AGY de #234. El endpoint de OpenAI utiliza Chat Completions, no Codex CLI. Los modelos por defecto son los previamente definidos por los adaptadores existentes; no se ha comprobado disponibilidad de cuentas reales.

## Configuración de ejecución

Cada proveedor requiere una clave **y** autorización de política. Las claves se suministran únicamente al entorno del backend.

| Proveedor | Variable de clave | Modelo configurable | Autorización (además de clave) |
|---|---|---|---|
| OpenAI | OPENAI_API_KEY | OPENAI_MODEL | JARVIS_ALLOW_OPENAI_ASK |
| DeepSeek | DEEPSEEK_API_KEY | DEEPSEEK_MODEL | JARVIS_ALLOW_DEEPSEEK_ASK |
| Gemini | GEMINI_API_KEY / GEMINI_KEY | GEMINI_MODEL | JARVIS_ALLOW_GEMINI_ASK o PMOA_GEMINI_BILLING_DISABLED |
| Groq | GROQ_API_KEY | GROQ_MODEL | JARVIS_ALLOW_GROQ_ASK |

Alternativamente se acepta la lista preexistente `JARVIS_RESEARCH_VERIFIED_NO_COST` para proveedores cuya cuota sin costo adicional haya sido verificada y autorizada. Las banderas de autorización son decisiones operativas: no habilitar sin comprobar que el uso está permitido y dentro de presupuesto. La clave por sí sola no significa consentimiento para gastar. Esto endurece el fallback anterior de Groq. El PR no modifica variables, cuentas, cuotas ni producción.

La transferencia incluye texto de la conversación y memoria activa; no habilitar proveedores para datos que no tengan autorización de tratamiento. Las pruebas son simuladas y no consumen inferencia ni prueban credenciales de producción.

## Verificación

`python3 -m unittest discover -s pmoa/tests` y `python -m pytest -q pmoa/tests/test_llm_router.py` usan los mismos tests unitarios nativos. El segundo requiere pytest solo como herramienta de desarrollo, no en el Dockerfile. Para HUD: `node --check jarvis/app.js` y `node --test pmoa/tests/test_jarvis_result_rendering.js`. Ver evidencia de Issue #240.
