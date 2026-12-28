# Issue #240 · verificación determinista del candidato

Base exacta: `744631175c3dcbb903b8062887f75aa220bd3ecd`. Snapshot materializado de blobs del repositorio; herramientas de prueba locales, sin servicios de IA ni despliegues. Se incorpora router nativo al backend existente y se mantienen los gates de gasto y autenticación.

| Comprobación | Resultado |
|---|---|
| `PYTHONPATH=/tmp/coipo-router-pytest:. python -m pytest -q pmoa/tests` | 297 pruebas aprobadas, 63 subtests aprobados, 1 aviso de deprecación de plugin AnyIO; 20,46 segundos |
| `PYTHONPATH=/tmp/coipo-router-pytest:. python -m pytest -q pmoa/tests/test_llm_router.py pmoa/tests/test_jarvis_server.py pmoa/tests/test_jarvis_groq.py pmoa/tests/test_jarvis_orchestrator.py pmoa/tests/test_jarvis_research_cost.py` | 29 pruebas aprobadas, 6 subtests aprobados; 3,91 segundos |
| `node --test pmoa/tests/test_jarvis_result_rendering.js` | 7/7 aprobadas |
| `node --check jarvis/app.js` | Sin errores |
| `python -m py_compile pmoa/llm_router.py pmoa/jarvis_server.py pmoa/tests/test_llm_router.py` | Sin errores |

El primer intento de suite completa identificó fixtures/scripts faltantes en el snapshot selectivo; se materializaron los archivos exactos desde el commit base y la repetición completa quedó en verde. La suite incluye pruebas de despliegue **offline** con temporales y transporte simulado, no un despliegue real.

Criterios comprobados con respuestas HTTP simuladas: fallback ante 429 y contexto excedido preservando igualdad exacta de messages; 401/500/502/503 y timeout; no reintentar error 400 ajeno al contexto; prioridad código/contexto largo/rápida; traducción de roles Gemini y preservación de mensajes en Gemini→DeepSeek; omitir claves ausentes y proveedores no autorizados; rechazo de rol system aportado por cliente; memoria activa y respuesta del endpoint con trazabilidad sin claves.

Decisiones: stdlib sin LiteLLM, historial de conversación en RAM, presupuesto nominal total 90 s y timeout HTTP máximo 45 s por intento, modelo final identificado sin afirmar ejecución Codex CLI. No se verificó facturación, modelos disponibles en cuentas reales ni tiempos de red reales; no se habilitaron nuevas variables, credenciales, proveedores o despliegues. El archivo de hashes identifica los contenidos verificados; el PR vincula los contenidos con el SHA de commit, pendiente de aprobación humana.
