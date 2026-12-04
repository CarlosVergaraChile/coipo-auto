# Centro de resonancia magnética en Santa Cruz

Evaluación financiera actualizada al 4 de diciembre de 2026. VAN del proyecto sin deuda frente a no invertir, en millones de pesos chilenos. La reproducción concilia los nueve VAN publicados en IMG-05 a dos decimales. [Flujos originales](https://github.com/CarlosVergaraChile/coipo-auto/issues/13#issuecomment-7394294232) · [Extensión original](https://github.com/CarlosVergaraChile/coipo-auto/issues/13#issuecomment-7402394328)

| Escenario | Inversión | VAN 5 años | VAN 7 años | VAN 10 años | TIR 5 años |
|---|---:|---:|---:|---:|---:|
| Pesimista | 785 | −1.101,64 | −1.167,11 | −1.236,63 | Sin TIR |
| Central | 685 | −405,75 | −301,48 | −190,75 | −7,11 % |
| Optimista | 590 | 324,53 | 605,08 | 903,01 | 31,66 % |

Los costos fijos mensuales originales son 19, 16 y 14 millones respectivamente. Se conserva el descuento anual del 15 %. Los horizontes de 7 y 10 años repiten el flujo operativo del quinto año y reconocen el residual nominal de 70, 100 o 130 millones una sola vez, al cierre de cada horizonte. Los flujos de año 0 a 5 se recuperaron de IMG-05. Las cifras representan aritmética verificada sobre supuestos históricos. [Acta de verificación](https://github.com/CarlosVergaraChile/coipo-auto/issues/13#issuecomment-7394294232)

Con tasa del 15 % y residual de cero, el VAN central baja a −455,47, −339,08 y −215,47 millones. El escenario optimista conserva un VAN positivo en los tres horizontes bajo esa prueba. Los CSV incluyen el contraste de tasas 12 %, 15 % y 18 %, con el residual original y con residual nulo. La caja central sigue siendo insuficiente para cubrir la inversión en todos los horizontes evaluados.

## Contraste con el arancel 2026

La sensibilidad ilustrativa usa inversión de 800 millones, fijo anual de 180 millones, costo variable de $45.000 por examen y descuento real del 12 %. Supone producción constante desde el primer año. [Sensibilidad original](https://github.com/CarlosVergaraChile/coipo-auto/issues/13#issuecomment-7399322680)

| Horizonte | Mínimo mensual a $180.000 por RM | Mínimo mensual a $215.350 por RM |
|---|---:|---:|
| 5 años | 249 | 197 |
| 7 años | 220 | 174 |
| 10 años | 199 | 158 |

$180.000 es un ingreso unitario supuesto. $215.350 es el arancel total publicado para los códigos MLE 0405001, 0405005 y 0405007. El copago publicado para esos códigos es $107.670. El arancel de rodilla 0405013 es $176.560, con un copago de $88.280. El ingreso medio exige conocer la mezcla de estudios y pagadores, el convenio del operador y la cobranza efectiva. Los umbrales son volúmenes de venta del proyecto. La producción REM es por establecimiento y sirve para caracterizar oferta observada. [Libro Arancel MLE 2026, pág. 38](https://redsalud.ssmso.cl/wp-content/uploads/2026/05/1-Libro-Arancel-MLE-2026.pdf#page=38) · [Pág. 39](https://redsalud.ssmso.cl/wp-content/uploads/2026/05/1-Libro-Arancel-MLE-2026.pdf#page=39)

## Arancel particular observado

El PDF 2026 de IntegraMédica Rancagua publica $502.616 para cráneo, columna cervical y lumbar, y $481.825 para rodilla. El tarifario incluye 29 códigos de RM, con valores entre $316.156 y $962.929. Son aranceles particulares publicados para Rancagua y quedan fuera del cálculo de los VAN por falta de evidencia sobre volumen y tarifas realizables para el proyecto en Santa Cruz. [Arancel IntegraMédica Rancagua 2026](https://www.integramedica.cl/integramedica/site/docs/20180212/20180212164438/arancel_particular_2026_ira.pdf)

## Alcance de la decisión

Los supuestos registrados excluyen impuestos, IVA, deuda, reposición, subsidios y recuperación adicional de capital de trabajo. La tasa del 15 % carece de una justificación empírica en los antecedentes recuperados. El caso optimista requiere validar contratos, inversión y capacidad de captar exámenes. Faltan cotizaciones comparables, calendario de caja, tratamiento tributario y condiciones de crédito para cuantificar VAN de socios, DSCR y VAN incremental entre propiedad, operación y leasing. El punto de comparación cuantificado es no invertir, con VAN incremental de cero. [Directriz económica](https://github.com/CarlosVergaraChile/coipo-auto/issues/13#issuecomment-7394100263) · [Modalidades de inversión](https://github.com/CarlosVergaraChile/coipo-auto/issues/13#issuecomment-7394124545)

El issue 17 mantiene el cofinanciamiento como condición contingente. El modelo no incorpora adjudicaciones de subsidios. [IMG-09](https://github.com/CarlosVergaraChile/coipo-auto/issues/17)

## Reproducción

Ejecutar `python efrain/05_scripts/evaluacion_financiera.py` desde la raíz del repositorio. El script usa la biblioteca estándar y genera flujos, VAN, sensibilidad y umbrales en CSV. La comprobación compara cada horizonte con el VAN registrado en IMG-05 y verifica que el flujo base de cinco años coincida con la fuente.
