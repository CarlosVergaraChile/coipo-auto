# Evidencia de coordinación de JARVIS

- Encargos #83, #79 y #78. Propuestas consultadas #84 (`441790a`) y #81 (`33844bc`).
- Base `ba4c5a6c900ff413fc3b5ab19cff6fb7d118d526`. Código comprobado `3f255605310ddee79bd6ff52c480fcc2906f3df4`.
- Se reutilizó el control de concurrencia por SHA de #84 y se conectó al servidor. La escritura requiere una rama de datos y un documento existentes. El registro muestra disponibilidad y cuota sin verificar. Solo admite números de asuntos abiertos.
- La propuesta #81 publicaba estados descriptivos. Playwright sí se ejecutó con Chromium existente. LangGraph queda pendiente de un flujo con tareas, dependencias y checkpoints que justifique un motor adicional. LiteLLM queda pendiente de proveedores realmente elegibles y su presupuesto. OpenHands requiere un canal aislado y cuota de modelo comprobada.
- El historial de GitHub confirma que #74 y #75 se fusionaron en `bb6a7a453ba5ea2398c6b4b6921c03d34e2456fa`. La portada de Hostinger respondió HTTP 200 el 11 de diciembre de 2026 y sirvió el título JARVIS v0.5 con `app.js?v=050`.
- Resultado determinista local: 84 pruebas unitarias y de integración aprobadas, incluido rechazo de acceso anónimo, escrituras concurrentes, conflictos acotados, lectura tras recrear la aplicación, deduplicación y bloqueo del chat sin habilitación económica. Sintaxis JavaScript y shell, y `git diff --check` aprobados. Playwright pasó en escritorio y Android emulado con el backend verdadero en localhost y el proveedor del modelo simulado.
- Pendientes: revisión humana COIPO, activación de la rama de datos en Cloud Run, saldos y condiciones vigentes de GitHub Actions y Google Cloud, prueba autenticada en producción, despacho y reservas con un canal verificado. No se iniciaron despliegues ni llamadas de modelos. La integración remota omite CI para evitar minutos con cuota sin verificar.

## SHA-256 de archivos comprobados

```text
86c86e8288f1e75e78d979a6dfbc2aabbbadeb9f42ec9aabb855d1bd26c64c85  docs/jarvis-operacion.md
75c5e5ad4a4f184d28a653340f81497d38a6a14259cadcfa350aef1ecdf599a6  jarvis/app.js
15f5bf128cf4cb59fdb4d50763069023a97ea3b9ab988a6725b0e03f1ef7312a  jarvis/index.html
bd3617bd4fb96b0a5c8e20b44a46eebd992ad4dda31799ea951b6d7e9142e5cc  pmoa/jarvis_coordination.py
0ce314066db05247a8d00f7c6f1c5d933710ea51dda37f7c2685474cb7d0a6ce  pmoa/jarvis_github.py
f91e10fab39f336bf3d7b7534a7ed5406388d566b4ab51a39468f8c03f570cf2  pmoa/jarvis_orchestrator.py
d9b4b35744fe93ed80a36ef30397ce5c75b517db6ffc8e76364ac3d1bf38b233  pmoa/jarvis_server.py
e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855  pmoa/tests/browser/__init__.py
10147ea9b06c24d5af5538a8ea1c1d7008f55aed7c3ff734cef1cc20a3be6226  pmoa/tests/browser/jarvis_smoke.py
89745600d163ca30f17807ee1960cdfb22166b60d4180cbbc2c56e80ceb5b1ff  pmoa/tests/test_jarvis_coordination.py
e322c4faebaec6f306c34211782b4b96a73353c59b008da32d2e3db95f18595e  pmoa/tests/test_jarvis_server.py
```
