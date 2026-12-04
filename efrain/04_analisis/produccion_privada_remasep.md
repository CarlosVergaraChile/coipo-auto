# Producción de imagenología de establecimientos no pertenecientes al SNSS

La última base de producción privada que publicó el catálogo de Datos Abiertos del DEIS durante la consulta del 4 de diciembre de 2026 corresponde a **2023**. Se descargaron y procesaron los siete archivos oficiales de 2017–2023. El DEIS publicó los instrumentos de registro 2024–2026. La búsqueda de bases de producción de esos años no permitió recuperar cifras correspondientes. [Datos Abiertos del DEIS](https://deis.minsal.cl/#datosabiertos), [Instrumentos REMASEP](https://deis.minsal.cl/sistemas/).

| Producción registrada en el territorio de estudio | 2021 | 2022 | 2023 |
|---|---:|---:|---:|
| Resonancia magnética | 9.431 | 14.923 | 21.770 |
| Tomografía computarizada | 29.082 | 31.658 | 33.414 |
| Ecografía | 82.227 | 92.255 | 102.489 |
| Mamografía | 14.331 | 16.061 | 26.266 |
| Radiológicos simples con mamografía incluida | 109.943 | 130.548 | 152.569 |
| Radiológicos complejos | 3 | 3 | 4 |

En 2023, Rancagua registró **12.599** RM y San Fernando **9.171**. En San Fernando, el Centro de Imagenología Médica ImagenSalud registró 4.244 en diez meses con observaciones y la Clínica San Francisco 4.927 en doce. El Centro Médico y Laboratorio Clínico Santa Cruz informó **9** en 2020. La comuna del establecimiento informante identifica el lugar registrado para el prestador. Estas cifras por sí solas no establecen dónde se realizó físicamente el examen, la propiedad del equipo, la residencia del usuario ni la demanda de la población del área.

## Prestaciones y control

Se usaron los totales Col01 de la sección de imagenología que figura en el diccionario de cada ZIP. En 2017 fue REMSAS 01 H, en 2018–2020 fue REMSAS/REMASEP 01 I y en 2021–2023 fue REMASEP B1 D. Los instrumentos 2024–2026 mantienen B1 D. La planilla 2026 V1.4 muestra que B1 D se alimenta de B2 ANEXO. B2 contiene el detalle por códigos de arancel y sumar ambas hojas duplicaría exámenes.

| Prestación | Código incluido |
|---|---|
| Resonancia magnética | 012461 |
| Tomografía computarizada | 012458 |
| Ecografía | 030001, subtotal de ultrasonografía |
| Mamografía | 030014 bilateral y 030015 unilateral |
| Radiológicos simples sin mamografía | 012456 menos 030014 y 030015, calculado únicamente cuando constan los tres valores |
| Radiológicos complejos | 012457, según clasificador REMASEP |

La radiografía del consolidado por establecimiento representa producción separable con el desglose disponible y es parcial. El archivo auxiliar entrega el subtotal observado de radiológicos simples que incluye mamografías. Para evitar duplicaciones, ese subtotal auxiliar se usa de forma independiente del consolidado de mamografía y radiografía. Las demás categorías de imagenología, el subtotal de todas las imágenes y los subtipos de ecografía se excluyeron de las sumas por modalidad.

Se cruzó el código DEIS con el catastro del 1 de diciembre de 2026 y se conservaron registros de los doce municipios en el alcance. Los establecimientos cerrados presentes en el catálogo pudieron conservarse en el cruce histórico. No hubo identificadores sin cruce para los códigos extraídos de la SEREMI 6. Una fila ausente se conserva como falta de registro. Los ceros explícitos del original se conservan. El recuento de meses por establecimiento y modalidad es de meses con datos y el total anual suma solo los valores observados.

El contraste con la Tabla 7 del Anuario de establecimientos no SNSS compara los totales extraídos para los doce municipios con los totales regionales publicados. Las 28 comparaciones para 2017–2020 coinciden, incluyendo radiológicos simples y complejos, las dos clases de mamografía, TAC, ultrasonografía y RM. El anuario público 2020–2024 es del SNSS y su Tabla 43 da un referente anual por servicio de salud, con **5.073** resonancias magnéticas informadas para el Servicio de Salud O’Higgins en 2024. [Publicaciones del DEIS](https://deis.minsal.cl/#publicaciones).

## Evidencia y reproducción

- El archivo fuentes_remasep.csv en 06_evidencias enumera las URLs exactas, las fechas UTC, el tamaño y los SHA-256.
- Los archivos catalogo_deis_2889.json, catalogo_deis_2736.json y catalogo_deis_2833.json conservan los catálogos oficiales de Datos Abiertos, Estadísticas y Publicaciones.
- El archivo remasep_validacion.json cuenta las filas originales seleccionadas, las exportadas y los registros radiológicos simples sin desglose explícito de las dos mamografías.
- El archivo anuarios_deis_ohiggins.csv en 03_estadisticas conserva la hoja y celda de cada cifra publicada, con el contraste puntual en remasep_contraste_anuario.csv.
- Los scripts descargar_remasep.py, procesar_remasep.py y resumir_remasep.py descargan, filtran y resumen. El último requiere Python con openpyxl.

La primera solicitud al endpoint de la tabla 2889 obtuvo HTTP 403. La configuración pública de la página indica el URL de la solicitud. Al repetir la solicitud con los encabezados de la consulta web, el endpoint respondió HTTP 200 y devolvió 83 entradas. La consulta pública de Estadísticas devolvió 330 entradas y la de Publicaciones 54. El catálogo consultado contiene 2023 como último ZIP privado y el último anuario privado en el catálogo abarca 2016–2020. Las rutas tentativas de ZIP para 2024–2026 bajo /DatosAbiertos/REMSAS/ y /DatosAbiertos/REMASEP/, con los patrones nominales de las publicaciones anteriores, devolvieron HTTP 404. Las planillas y manuales de registro disponibles se descargaron desde la página Sistemas de Información.
