# EFRAÍN · Extracción de imagenología

El [informe ejecutivo](04_analisis/informe_ejecutivo.md) resume los resultados y límites de cobertura. El [Excel](03_estadisticas/consolidado_imagenologia.xlsx) contiene tablas por establecimiento, año y mes. Los [CSV selectivos](02_datos_filtrados/) conservan prestaciones, compras, competencia y referencias tarifarias.

| Carpeta | Contenido |
|---|---|
| 01_fuentes_originales | Descargas conservadas localmente en el checkout Cloud |
| 02_datos_filtrados | Registros por prestación, territorio y fuente |
| 03_estadisticas | Consolidado Excel, indicadores, resultados financieros y cruces con anuarios |
| 04_analisis | Informe ejecutivo y notas de interpretación |
| 05_scripts | Extracción, procesamiento determinista y controles |
| 06_evidencias | Fuentes por tema, pruebas, cobertura y manifiesto de originales |

Los originales están en `/workspace/coipo-auto/efrain/01_fuentes_originales`. El [manifiesto](06_evidencias/manifiesto_originales.csv) conserva URL exacta, fecha UTC, cobertura, tamaño y SHA-256. El repositorio omite esa carpeta de originales.

## Reproducción

Los scripts se ejecutan desde la raíz con Python 3, pandas, openpyxl, curl y pdftotext. Los procesadores generan CSV locales deterministas. Consulte los argumentos de cada script de descarga antes de repetir un acceso y use el manifiesto para verificar los respaldos.

- `python efrain/05_scripts/rem_publico.py --complementos` y `python efrain/05_scripts/procesar_remasep.py` extraen y validan las series desde sus archivos de origen.
- `python efrain/05_scripts/resumir_remasep.py` verifica el cruce con anuarios.
- `python efrain/05_scripts/exportar_openrem.py` reproduce la descarga filtrada y `python efrain/05_scripts/validar_openrem.py` concilia las celdas de RM.
- `python efrain/05_scripts/poblacion_ine.py` extrae las dos series de población.
- `python efrain/05_scripts/evaluacion_financiera.py` reconcilia los nueve VAN históricos y genera las sensibilidades.
- `python efrain/05_scripts/consolidar.py` genera el libro y los indicadores.
- `python efrain/05_scripts/manifiesto.py` calcula las huellas de los originales y verifica las huellas individuales cuando están publicadas en los registros de extracción.

La consulta interactiva de OpenREM usó Choices.js para seleccionar el Servicio de Salud SS_15. La primera exportación por interfaz generó únicamente el TXT de resumen con nombre de archivo de datos indefinido. La ruta pública de exportación masiva devolvió HTTP 400 al enviar segmentación como la cadena «ninguna». Con segmentación nula, el servidor entregó 6.084 filas en CSV. El conteo coincide con `/contar_exportacion` y las 40 celdas de RM comparadas coinciden con los ZIP oficiales DEIS.
