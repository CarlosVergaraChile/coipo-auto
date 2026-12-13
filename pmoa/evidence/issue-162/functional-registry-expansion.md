# Expansión Funcional de Capacidades COIPO (`#162`)

- **Fecha:** 2026-12-13
- **Ticket de referencia:** `CarlosVergaraChile/coipo-auto#162` (ampliación de alcance `2026-12-13T03:16:12Z`)
- **Artefacto principal:** [`playbook/functional-capability-registry.json`](../../../playbook/functional-capability-registry.json) (`schema: coipo-functional-capability-registry-v1`)
- **Prueba automatizada:** [`pmoa/tests/test_functional_capability_registry.py`](../../../pmoa/tests/test_functional_capability_registry.py)

## Qué integra

Consolida los 10 dominios funcionales solicitados en `#162` sin abrir tickets redundantes ni duplicar el frente de Paperclip (`Gemini`, `#164`/`#167`) ni el frente comercial de Codex (`#160`):

1. Investigación de mercados y competencia (`#132`, `#163`)
2. Marketing, SEO y visibilidad en IA (`#132`, `#48`)
3. Diseño de productos y sistemas (`#160`)
4. Escritura de libros y publicaciones (`#171`)
5. Gestión documental y biblioteca (`#165`, `#159`)
6. Consultoría cuantitativa y modelamiento (`#160`)
7. Mantenimiento web y cartera de sitios (`#48`)
8. Inventario y reutilización lícita de repositorios externos (`#162`, `#174`)
9. CRM y gestión del capital social (`#173`)
10. Calidad Lean/Six Sigma, finanzas y cumplimiento SII (`#166`, `#168`, `#170`)

## Reglas de gobierno aplicadas

- **Cero gasto adicional (`cost_policy: zero_extra_cost`):** ningún candidato externo queda habilitado por defecto (`enabled: false`).
- **Compuerta DMAIC obligatoria:** cada dominio define su verificación reproducible antes de adoptar cualquier herramienta nueva.
- **Desacoplamiento cloud vs. Lenovo:** los frentes `#168`, `#170`, `#171` y `#173` quedan habilitados para avanzar con conectores cloud autorizados sin bloquearse por el worker local de Lenovo.
- **Privacidad estricta:** sin PII, sin correos personales y sin contenido privado de Gmail/LinkedIn/WhatsApp en GitHub.
