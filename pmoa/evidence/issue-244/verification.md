# Evidencia issue #244

- Señales operativas observadas el 28-12-2026: listado de comandos de agente Windows, diagnóstico fijo devolvió True, encargo público de Perplexity Computer devolvió respuesta mediante consulta de runId. No se exponen identificadores o resultados privados en Git.
- Pruebas deterministas del nuevo adaptador: `python -m unittest -v pmoa.tests.test_triggercmd_transport`: 7/7 aprobadas. Simulan gate deshabilitado, despacho fijo sin parámetros, deduplicación durable, error ambiguo sin reintento, resultado de encargo reservado, transporte JSON/SSE y HTTP sin revelar token.
- El adaptador nuevo no ha recibido credenciales reales ni se ha probado contra la cuenta real. La conexión desde ChatGPT es distinta del adaptador Python. No se ha realizado despliegue ni fusionado.
- No hay pytest en este entorno; suite completa del repo no ejecutada aquí. El módulo usa biblioteca estándar y las pruebas son compatibles con descubrimiento de unittest/pytest.
- Hashes de los archivos nuevos en SHA256SUMS.txt.
