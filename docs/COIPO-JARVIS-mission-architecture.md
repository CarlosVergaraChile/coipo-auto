# Arquitectura de Misión JARVIS (COIPO)

**Identidad oficial:** **COIPO** es la organización y metodología operativa (`CarlosVergaraChile/coipo-auto`). **JARVIS** es la única identidad de producto activa (evolución de PMOA).

---

## 1. Los 3 Motores Integrados

1. **Radar de Oportunidades ([`pmoa/jarvis_opportunities.py`](../pmoa/jarvis_opportunities.py)):**
   - Consolida cuentas de [`docs/commercial/cartera-20-pilotos.json`](../docs/commercial/cartera-20-pilotos.json) y fuentes públicas de [`docs/data-library/catalog.json`](../docs/data-library/catalog.json).
   - Consulta en modo solo lectura APIs públicas CKAN (`datos.gob.cl`) sin gasto adicional ni scraping con evasión.
   - Aplica guardas deterministas Poka-Yoke: excluye `MOP` suspendido, repositorios/cuentas de `Carlos Solar` y cualquier PII (RUT/RUN, ficha clínica, correos personales).
   - Puntúa de 0 a 100 con desglose auditable (`priority_score`, `product_fit_score`, `evidence_score`, `freshness_score`) y persiste atómicamente en `pmoa/state/opportunities.json`.

2. **Fábrica de Productos y Paquetes ([`pmoa/jarvis_product_factory.py`](../pmoa/jarvis_product_factory.py)):**
   - Transforma oportunidades calificadas en paquetes reproducibles bajo `pmoa/deliverables/<opportunity_id>/`:
     - `opportunity-brief.md` con banner `[BORRADOR INTERNO — NO ENVIAR SIN APROBACIÓN HUMANA]` y separación explícita de **Evidencia verificada real / Demo simulada / Hipótesis comerciales no aprobadas**.
     - `product-blueprint.json` con contrato mínimo sin PII (Leyes N° 20.584 y N° 21.719) y criterios de aceptación.
     - `prototype/index.html` offline autocontenido (cero CDNs externos, CSP estricta, cero `localStorage`/`sessionStorage`).
     - `delivery-manifest.json` + `SHA256SUMS.txt` verificados determinísticamente por `verify_product_package()`.

3. **Automejora Permanente DMAIC en Capacidad Ociosa ([`pmoa/jarvis_kaizen.py`](../pmoa/jarvis_kaizen.py)):**
   - **Nunca compite con trabajo de negocio (`business`) ni operaciones (`ops`):** exige cola prioritaria vacía, `available_ram_mb >= 2048`, cooldown (`>= 3600s`), tope diario (`<= 4`) y, cuando un candidato usa LLM, cuota verificada en `agy usage` (`>= 35%` 5h y `>= 25%` semanal).
   - Ejecuta mejoras deterministas con `0%` de cuota cloud y registra métricas reales observadas antes/después en `pmoa/state/kaizen_history.json`.
   - Para experimentos de código (`run_isolated_kaizen_experiment`), crea un worktree git efímero y revierte automáticamente si las pruebas fallan.

---

## 2. Operación Unificada (CLI, Worker Lenovo y MCP)

- **CLI local:**
  - `python -m pmoa.jarvis_mission --status`
  - `python -m pmoa.jarvis_mission --scan-opportunities [--offline]`
  - `python -m pmoa.jarvis_mission --build-product <opportunity_id>`
  - `python -m pmoa.jarvis_mission --kaizen-tick [--dry-run]`
  - `python -m pmoa.jarvis_mission --tick` (prioriza negocio > producto P1 > Kaizen solo si está libre)
- **Worker Lenovo (`mission_ops`) y MCP (`Cloud Run`):**
  - Herramientas MCP: `jarvis_mission_status`, `jarvis_opportunities_list`, `jarvis_mission_run`.
  - Prioridad automática de cola en `jarvis_mission_run`: `work_class="business"` para oportunidades/productos y `work_class="idle_improvement"` para Kaizen.
