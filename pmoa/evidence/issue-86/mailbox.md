# JARVIS · Buzón y despacho

El buzón original se verificó en `bdf543b8a979004cde2e9cf49ce9e97f995213c9`.
Se comprobó que el transporte recibe el encargo de Codex y descarta PR y
cuerpos malformados. El transporte original publicaba de nuevo cada envío
o resultado. La integración conserva el protocolo y añade estado durable.

La regresión integrada cubre remitente no autorizado, idempotencia entre
asuntos, devolución de estados, exclusión entre trabajadores, recuperación
tras perder la confirmación, vencimiento, protección frente a una reserva
anterior y deduplicación de la revisión del catálogo. Los resultados de la
prueba en GitHub quedan vinculados en los comentarios de los asuntos.
