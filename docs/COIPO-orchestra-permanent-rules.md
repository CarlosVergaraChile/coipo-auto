# COIPO — Reglas permanentes de la orquesta

Complementa docs/COIPO-universal-delegation.md y la política económica vigente. Harvest/JARVIS deben evolucionar como un único ecosistema, preservando capacidades verificadas.

1. Un orquestador lógico y un registro común de encargos; GitHub Projects como vista de cartera cuando esté disponible.
2. Registro extensible de ChatGPT, Dot, Codex, Gemini CLI, Gemini, Claude, Harvest, DeepSeek, Grok, Manus, Ollama, OpenHands, Playwright y otros. Diferenciar registrados, conectados y verificados.
3. Interruptores persistentes OFF/AUTO/ON: OFF no recibe nuevos encargos y drena trabajos activos; AUTO permite selección dinámica; ON prioriza disponibilidad sin saltarse permisos, costos o capacidad. El orquestador controla la activación operativa; respetar exclusiones explícitas del usuario.
4. Selección según capacidad, disponibilidad, calidad, costo, latencia, carga y conflictos. Activar mínimo necesario; respaldo selectivo. No nuevos gastos.
5. Cola persistente, identificadores idempotentes, reservas de recursos con expiración y fencing, dependencias, recuperación, reintentos acotados y trazabilidad. Evitar modificaciones incompatibles y duplicados entre todos los agentes.
6. Delegación automática por canales verificados; no usar al usuario como mensajero. No afirmar recepción o ejecución sin evidencia.
7. Verificación independiente, pruebas funcionales y regresión, publicación comprobada. No confundir adaptadores declarados con integraciones funcionales.
8. Aprender de métricas de resultados, costos y tiempos; evaluar tecnologías maduras antes de agregar complejidad. No activar servicios facturables sin autorización.
9. Panel Android claro con estados reales, controles y evidencia; distinguir configuración de ejecución.
10. Antes de cualquier cambio comprobar trabajos activos de Dot y otros agentes; ramas aisladas, integración coordinada, rollback. Preservar versiones y sitios existentes.

Estas reglas son transversales y permanentes para proyectos presentes y futuros. Implementar incrementalmente y comprobar mediante pruebas de concurrencia, persistencia, fallos y selección de agentes.