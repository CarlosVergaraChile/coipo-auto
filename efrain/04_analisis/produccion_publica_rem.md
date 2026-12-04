# Producción y compras de imagenología en la red pública

Cifras observadas en los archivos REM del DEIS, descargados el 4 de diciembre de 2026. El establecimiento que reporta el examen o la compra determina su comuna en el análisis. La residencia del paciente y los pares de establecimientos de origen y destino quedan fuera de las variables de estos registros. La serie BS cubre enero a diciembre de 2024 y 2025 y enero a octubre de 2026. La edición de 2026 es preliminar.

## Resonancia magnética

| Establecimiento e indicador | 2024 completo | 2025 completo | Ene–oct 2024 | Ene–oct 2025 | Ene–oct 2026 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Hospital de Santa Cruz, compra al extrasistema | 11 | 80 | 5 | 58 | 126 |
| Hospital Dr. Franco Ravera Zunino, producción propia | 5.073 | 5.179 | 4.315 | 4.277 | 5.127 |
| Hospital San Juan de Dios de San Fernando, producción propia | — | — | — | — | 2 |

El Hospital de Santa Cruz registró 68 compras adicionales de resonancia en enero a octubre de 2026 frente a la misma ventana de 2025 (+117,2%). La producción propia en Rancagua aumentó en 850 exámenes en esa ventana (+19,9%). San Fernando consignó un examen en septiembre y otro en octubre de 2026, ambos con código REM 01014495 y arancel MAI 0405037, correspondiente a cara, macizo facial o cavidades paranasales. Esas dos filas y sus resúmenes confirman el registro estadístico. La instalación de un equipo en el hospital exige evidencia de inventario.

En el calendario mensual de Hospital de Santa Cruz, se observan ceros en producción propia para los doce meses de 2024, once meses de 2025 y ocho meses de enero a octubre de 2026. El calendario conserva en blanco los meses restantes. Los guiones en la tabla representan ausencia de un registro de producción propia comparable.

## Otras modalidades en Santa Cruz

Número de exámenes propios del reporte BS en el Hospital de Santa Cruz para enero a octubre de 2026. Las cifras excluyen los registros estadísticos de compras del numerador de producción propia.

| Modalidad | Exámenes |
| --- | ---: |
| Radiografía y otros exámenes radiológicos del grupo I, salvo mamografía | 14.733 |
| Tomografía computarizada | 10.444 |
| Ecografía | 2.577 |
| Mamografía | 76 |

## Selección de códigos y control de dobles conteos

| Serie, hoja y sección | Uso |
| --- | --- |
| BS, B, grupos de imagenología I.A, I.B, II, III y IV | El diccionario de cada ZIP relaciona los códigos REM con aranceles MAI y glosas. El total propio usa COL01, las compras al Sistema COL32 y las compras a Extrasistema COL33. La categoría radiografía abarca el grupo radiológico simple/complejo con la mamografía reclasificada mediante la glosa. |
| BS, B17, sección I | Control de los totales de B. RM 17019999, TAC 17011003, radiológicos simples 17011001 y complejos 17011002, ecografías 17011004, 17011005 y 17181000. Los códigos radiológicos de B17 incluyen mamografía. Las cifras del control B17 se mantienen fuera del numerador de producción propia. |
| BM, BM18A, sección A | Imagenología municipal con códigos MAI de los grupos 0401 y 0404. COL01 registra la producción y COL04 las compras agrupadas. Los códigos de detalle en la planilla cambian de alcance desde 2025. BM18 contiene agregados y desgloses administrativos. |
| A, A29, sección B | Solicitudes e informes/realizaciones del Programa de Resolutividad APS. Incluye mamografía, ecografía y radiografía. COL01 es el total específico de cada indicador. |
| A, A30 C y A30AR B | Teleinformes. RM 30000068 en A30 y 32101717 en A30AR, este último propio de Hospital Digital a nivel central. La tabla conserva los teleinformes de la red y sus modalidades de compra fuera de los exámenes adquiridos o realizados. |
| A, A07, sección A.1 | El código 09600400 identifica interconsulta a la especialidad Imagenología. Contiene conteos pertinentes, originados en APS y contrarreferencias. La unidad es la interconsulta por especialidad, sin desagregación por modalidad o establecimiento de destino. |
| A, A09, sección F.1 en 2024 y F.2 en 2025–2026 | Imagenología oral y maxilofacial. Radiografías por placa, cone beam por adquisición y procedimientos de naturaleza mixta. El código 09600150 mezcla técnicas, por lo que se mantiene como otro procedimiento maxilofacial. |
| REMASEP, B1 sección D y anexos privados | B1 proporciona agregados de cada modalidad y B2 identifica prestaciones específicas. La explotación de REMASEP y su periodo de disponibilidad constan en el análisis de prestadores privados. |

El control de BS encontró 344 combinaciones establecimiento-mes-modalidad con valores en B y B17 y coincidencia en todas. Otras 307 combinaciones presentan una fila en solo una de las hojas y los valores observados allí son siempre cero. El Anuario REM 2020–2024, tabla 43, registra 5.073 resonancias y 83.817 TAC en O’Higgins en 2024. Los establecimientos de las comunas seleccionadas reúnen esos mismos totales en BS.

En las 12 comunas, el ZIP 2026 de BM aporta registros de octubre. Las cifras BM se conservan como periodo parcial y los resúmenes comparables de comuna muestran la serie de origen. A, BM y BS responden a programas, redes y criterios propios. Los resúmenes combinados ilustran el volumen observado, mientras las comparaciones por serie usan la cobertura especificada en cada tabla.

## Interconsultas y actividad maxilofacial

A07 informa 289 interconsultas generadas en APS para la especialidad Imagenología en 2024, con 163 en Palmilla y 126 en Rancagua. Los registros positivos de 2025 y enero a octubre de 2026 corresponden a Rancagua y suman 95 y 58, respectivamente. Las cifras describen el motivo general de interconsulta que informa cada establecimiento. El conteo de derivaciones para resonancia y los flujos por destino requieren un registro con esos campos.

A09 informa 17.058 actividades propias de imagenología oral y maxilofacial en 2024, 18.066 en 2025 y 15.366 en enero a octubre de 2026 en las comunas analizadas. Estos totales combinan unidades clínicas de la sección, como placas, adquisiciones y procedimientos. El CSV conserva el código y la glosa de cada actividad para su lectura por separado.

## Archivos y ejecución

El manifiesto `06_evidencias/fuentes_deis_rem.csv` registra las URL, fechas, tamaños y SHA-256. Los tres ZIP nacionales se conservan localmente en `01_fuentes_originales/deis/`. El maestro del DEIS de diciembre de 2026 permite recuperar la denominación de los establecimientos vigentes, con respaldo del maestro histórico de 2025. Las 12 comunas se filtran por código oficial.

`python efrain/05_scripts/rem_publico.py --descargar` descarga originales faltantes y reconstruye los CSV de producción, compras e informes. `python efrain/05_scripts/rem_publico.py --complementos` reconstruye los CSV de interconsultas de especialidad e imagenología dental. Ambos comandos usan Python 3.11+, pandas y openpyxl. Los CSV codificados en UTF-8 preservan los ceros observados, las filas presentes y los códigos de texto con ceros a la izquierda.
