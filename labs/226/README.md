# Laboratorio comercial 226

Recomendación para #225 y #226. Validar ventas unitarias con WooCommerce y Tutor gratuito. Cotizar licencias institucionales manualmente hasta definir plazas, vigencia y bajas. No habilitar ventas reales con esta evidencia.

## Reproducción

Se reutilizó Cloud con Docker interno, sin puertos publicados, SMTP ni acceso a producción. Sin cambios en Hostinger. WordPress 7.2, WooCommerce 11.4.1, Tutor 4.2.4, Flow 3.0.10 y MariaDB 11.4.14. Gasto cero.

En Linux con Docker, curl, unzip y UID 1000 copiar solo [lab.sh](lab.sh) a un directorio vacío y ejecutar **bash lab.sh** con nombres de contenedor libres. Script consolidado a partir de pasos ejecutados individualmente y verificado con bash -n. Descarga versiones actuales, comparar hashes abajo. Contraseña local desechable exclusiva de la red interna. No subir volcados ni archivos generados. Detener con **docker stop wp226 db226 restore226**.

## Evidencia y límites

- Pedidos por API WooCommerce y confirmación local payment_complete con referencias SIM. [Plugin Flow](https://developers.flow.cl/docs/plugins/woocommerce/latest) activo y modo TEST comprobado. Sin credenciales de [Sandbox](https://sandbox.flow.cl) ni callback HTTPS accesible. Pendientes checkout web, rechazo, aprobación, confirmación duplicada y devolución externa. Verificar estado, monto, moneda y referencia con Flow antes de conceder acceso.
- Libro y kit con límite de dos descargas. Las cuatro respuestas por producto son ruta directa bloqueada por router, enlace anónimo redirigido, sesión autorizada con contenido y enlace revocado tras reembolso. Servidor de prueba limitado a la raíz en loopback. Comprobar bloqueo directo en hosting antes de desplegar.
- Curso 17 vinculado al producto 24. Matrícula activa confirmada en proceso nuevo porque Tutor conservaba el estado anterior en caché. Evaluación verdadero/falso corregida por Tutor. Matrícula final refunded. Sin prueba de interfaz.
- **Constancia manual DEMO 226-01**. El participante ficticio Alumno aprobó la evaluación de Costos ficticios con 1/1 en el intento 1. Sin validez oficial. Anulada por devolución del pedido 25. Emisión automática y verificación pública sin probar.
- Tres pagos simulados por CLP 6.000 y devoluciones contables por igual monto. Neto cero. Licencia virtual cancelada antes del pago, sin emisión de claves. Pendiente conciliación con liquidación y comisiones externas y cancelación posterior al pago.
- Respaldo SQL y tar. Restauración en otra MariaDB sin red y extracción separada. diff sin diferencias en archivos ni consultas de pedidos, matrícula y notas. Falta arranque integral restaurado y copia externa cifrada.

## Comparación para Chile

|Alternativa|Decisión y costo incremental|
|---|---|
|[WooCommerce](https://woocommerce.com/) + [Tutor](https://wordpress.org/plugins/tutor/) + [Flow](https://web.flow.cl/es-cl/plugins-ecommerce)|CLP verificado localmente. Sin licencias adicionales en el ensayo. Confirmar capacidad de Hostinger, alta comercial, cuenta bancaria, comisión, IVA, abonos y emisión de DTE con SII. Mantener parches y respaldos. Afiliación aparte.|
|[Hotmart](https://hotmart.com/es)|Alojamiento, afiliados y suscripciones con menor administración y tarifas por operación. Verificar retiro en Chile, conversión, devoluciones y portabilidad de alumnos.|
|[Moodle](https://docs.moodle.org/)|Libre, útil para cohortes y evaluación. Certificados mediante complemento. Otro servicio por mantener y sincronizar con ventas y bajas.|
|[HubSpot](https://www.hubspot.com/) y [n8n](https://docs.n8n.io/)|CRM y automatización opcionales. Revisar cuotas y retención. Transferir solo identificadores y estados necesarios, excluir respuestas. Supervisar duplicados y errores.|

[License Manager for WooCommerce](https://wordpress.org/plugins/license-manager-for-woocommerce/) ofrece activación y revocación de claves por API. Para plazas educativas evaluar [Teams](https://woocommerce.com/products/teams-woocommerce-memberships/) y comprobar bajas en Tutor. Para recurrencia comparar [Subscriptions for WooCommerce](https://wordpress.org/plugins/subscriptions-for-woocommerce/) con [WooCommerce Subscriptions](https://woocommerce.com/products/woocommerce-subscriptions/) y [Flow](https://developers.flow.cl/). No se acreditó compatibilidad del gateway con cobros automáticos. Exigir renovación, impago, reintento y baja en Sandbox antes de elegir. Sin compras ni desarrollo de un gestor propio. Tarifas y condiciones comerciales pendientes de verificación.

## Salida observada

Se omiten avisos SMTP rechazados y trazas de pedidos ajenos a Tutor. Al final figuran las consultas restauradas y hashes de instaladores.

~~~
Libro digital #18 pedido 19 CLP 1000.00
pending descargas=0 curso=0 devuelto=0
completed descargas=1 curso=0 devuelto=0
403 material=0
302 material=0
200 material=1
403 material=0
refunded descargas=0 curso=0 devuelto=1000
Kit profesional #21 pedido 22 CLP 2000.00
pending descargas=0 curso=0 devuelto=0
completed descargas=1 curso=0 devuelto=0
403 material=0
302 material=0
200 material=1
403 material=0
refunded descargas=0 curso=0 devuelto=2000
Curso asincrónico #24 pedido 25 CLP 3000.00
pending descargas=0 curso=0 devuelto=0
completed descargas=0 curso=1 devuelto=0
Acceso Tutor confirmado
stdClass Object
(
    [attempt_id] => 1
    [earned_marks] => 1.00
    [total_marks] => 1.00
    [attempt_status] => attempt_ended
)
refunded descargas=0 curso=0 devuelto=3000
Licencia institucional #30 pedido 31 CLP 4000.00
pending descargas=0 curso=0 devuelto=0
cancelled descargas=0 curso=0 devuelto=0
id	status	total_amount	currency	transaction_id
19	wc-refunded	1000.00000000	CLP	SIM-18
20	wc-completed	-1000.00000000	CLP	NULL
22	wc-refunded	2000.00000000	CLP	SIM-21
23	wc-completed	-2000.00000000	CLP	NULL
25	wc-refunded	3000.00000000	CLP	SIM-24
29	wc-completed	-3000.00000000	CLP	NULL
31	wc-cancelled	4000.00000000	CLP	
post_status
refunded
earned_marks	total_marks
1.00	1.00
1c2cc8b25bf47aedc0bf5efcdd3188280cadab326ef40f2f90f84940517889a7  latest.zip
6070f03b539574e8f74e1fecbe46f310f8319bdc5b75e67f2c080c1f0834b478  woocommerce.latest-stable.zip
93349dd414f18b5ab9a5f9ab6ba70fe975a89ab215f3b49fb653b62c30834209  tutor.latest-stable.zip
ca65391b7ef6123fea7b6dfe43f0a23a107a28f20f13862492c9d7913f5ef6f4  flow.zip
~~~
