# Evaluación de conversores documentales externos

Estado: candidato, no admitido aún al catálogo activo. Alcance: #165, #159. No instalar ni ejecutar paquetes sin revisión de seguridad y licencia.

## Decisión
Comparar el conversor existente pmoa/bibliotecaria.py con Microsoft MarkItDown (MIT, repositorio activo verificado mediante API GitHub) y Docling. No añadir un nuevo servicio. MarkItDown es candidato para extracción rápida; Docling para estructura compleja. El conversor propio conserva el registro y hash original hasta que una alternativa supere las pruebas. El código actual XLSX extrae valores cacheados pero no distingue fórmulas; un estado COMPLETA no equivale a fidelidad.

## Protocolo
- Corpus sintético exclusivamente: XLSX con dos hojas, celdas vacías, fórmulas y valores cacheados; DOCX con tabla y encabezados; PPTX con texto y notas; PDF textual y escaneado.
- Tras auditar dependencias y fijar versión, ejecutar localmente en entorno aislado sin secretos ni red, sin plugins, OCR cloud ni modelos remotos. No otorgar acceso a URL ni rutas arbitrarias. No enviar documentos a terceros.
- Comparar integridad de original SHA256, contenido, hojas/filas, fórmulas vs valores, estructura, tiempo y memoria. Registrar pérdidas de formato y abstenerse de clasificar como completa si no hay evidencia.
- Mantener índices y permisos existentes, almacenar resultados privados fuera de GitHub. No sobrescribir originales.
- Aceptar un motor externo solo si supera el baseline por formato y costo total futuro; usar fallback explícito si no. No realizar integración automática por popularidad.

Fuentes:
- https://github.com/microsoft/markitdown
- https://github.com/docling-project/docling
