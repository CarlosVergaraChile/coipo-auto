# COIPO — Estándar permanente de ingeniería y evolución de aplicaciones

## Alcance
Norma transversal para aplicaciones web, escritorio, móviles, APIs, simuladores, datos, automatizaciones y agentes, existentes y futuros. JARVIS es el orquestador lógico, no un sistema de gestión paralelo. Complementa las reglas de orquesta, delegación y política económica existentes.

## Principios obligatorios
1. Resultados verificables antes que informes de intención. Cada ciclo produce código, pruebas, despliegue o evidencia de un bloqueo concreto.
2. Reutilizar soluciones maduras, gratuitas, abiertas y suscripciones existentes antes de desarrollar componentes propios. Evaluar seguridad, mantenimiento, licencia, interoperabilidad, rendimiento y costo total.
3. Separar lugar de solicitud, ejecución, almacenamiento y alojamiento. Elegir infraestructura por conveniencia técnica y económica; evitar dependencia innecesaria de proveedores.
4. GitHub y GitHub Projects constituyen el registro común de código, encargos, dependencias, decisiones y evidencias. Evitar carteras paralelas y duplicidades.
5. Cualquier agente autorizado puede iniciar una actualización por un canal autenticado común, independientemente de su ubicación. No eludir permisos, pruebas ni aprobaciones económicas.
6. JARVIS mantiene registro extensible de agentes, capacidades y estados verificados; OFF/AUTO/ON persistentes, selección por capacidad, calidad, disponibilidad, costo y carga. No confundir registro con conexión efectiva.
7. Paralelizar trabajos independientes; usar ramas aisladas, reservas de recursos con expiración, identificadores idempotentes, dependencias explícitas, reintentos limitados y recuperación durable. Evitar modificaciones concurrentes incompatibles.
8. Delegar por canales reales, con contexto, criterios de aceptación, restricciones, confirmación de recepción y evidencia de resultados. No utilizar al usuario como mensajero si existe un canal operativo.
9. Aplicar pruebas unitarias, integración, regresión, seguridad y aceptación independientes según riesgo. Para web, verificar navegador, móvil Android, accesibilidad, rendimiento y contratos API. Para aplicaciones no web, verificar instalación, ejecución, datos, compatibilidad y recuperación.
10. Publicar versiones reproducibles desde una revisión identificada, con comprobaciones previas y posteriores, respaldo, rollback y trazabilidad. Coordinar frontend/backend y migraciones; preservar producción hasta validar el reemplazo.
11. No generar nuevos gastos, contratar servicios, ampliar permisos o exponer credenciales sin autorización. Verificar costo antes de ejecutar modelos o infraestructura; detenerse si no se puede acotar.
12. Seguridad por diseño: mínimos privilegios, secretos fuera del código y del cliente, autenticación, validación de entradas, registros sin secretos, dependencias revisadas.
13. Experiencia de usuario: claridad, utilidad, lenguaje natural, diseño profesional, accesibilidad y adaptación al dispositivo. Priorizar decisiones y resultados sobre complejidad visual.
14. Investigación y mejora continua: comparar alternativas maduras, medir resultados, registrar aprendizajes y aplicar mejoras comprobadas sin duplicar sistemas.
15. Supervisión humana: mostrar hechos, cambios, pruebas, responsables, bloqueos y decisiones pendientes. No afirmar ejecución, disponibilidad o publicación sin evidencia. Pedir intervención solo cuando sea indispensable.

## Tecnologías y alojamiento
Evaluar LangGraph para flujos recuperables, LiteLLM para enrutamiento y presupuesto, OpenHands para desarrollo y Playwright para pruebas de navegador. Adoptar solo cuando aporten valor comprobado y respeten el presupuesto. GitHub Actions para CI/CD y paralelismo. Hostinger y Cloud Run son opciones actuales de JARVIS, no requisitos universales. No migrar por moda ni introducir nuevos gastos.

## Aplicación a sistemas existentes
Inventariar repositorios, versiones publicadas, dependencias, propietarios, datos, pruebas y costos. Identificar brechas respecto a esta norma. Priorizar por impacto, riesgo, esfuerzo y dependencias. Ejecutar mejoras independientes en paralelo, conservar versiones funcionales, verificar y publicar incrementalmente. No reescribir ni eliminar sistemas sin justificar y validar reemplazos.

## Criterio de terminado
Código integrado, pruebas pertinentes exitosas, seguridad y costo revisados, versión identificable, publicación o distribución comprobada cuando corresponda, evidencia registrada y recuperación disponible. Una propuesta, un commit aislado o una declaración de integración no constituyen por sí solos una entrega terminada.

## Activación y gobernanza
Este estándar se aplica a todo encargo COIPO. Incorporarlo a las instrucciones de agentes, plantillas de repositorio, criterios de aceptación y controles CI/CD. Las excepciones deben documentarse y justificarse; no implican autorización de gastos. Su publicación documental no demuestra que los controles estén implementados: verificar su adopción por cada sistema.
