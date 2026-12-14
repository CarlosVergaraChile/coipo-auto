# Administración Financiera y Cumplimiento Tributario Chile (`#168`)

- **Fecha:** `2026-12-14`
- **Alineamiento moratoria `#191` (`2026-12-13` – `2027-01-12`):** Cero desarrollo de motores financieros propios. Integración exclusiva de herramientas maduras, fuentes oficiales SII/TGR/CMF, calendarios existentes y conciliación de solo lectura con separación estricta entre finanzas personales y empresariales.
- **Coordinación con auditoría `#103`:** Inventario verificado sobre repositorios confirmados antes de proponer cualquier pieza nueva.
- **Privacidad estricta:** Cero RUTs, cuentas, saldos, contraseñas, certificados tributarios ni enlaces privados en este repositorio. El inventario real vive exclusivamente en entorno privado autorizado.

---

## 1. Auditoría Real de Activos Propios Existentes (No Confiar Solo en README)

| Repositorio | Estado real verificado | Qué contiene realmente (código vs. README) | Veredicto de reutilización en `#168` |
|---|---|---|---|
| `CarlosVergaraChile/payment-gateway-standard` | Público, no archivado (`2026-05-05`) | Solo `README.md`, `package.json`, `.env.example`, `LICENSE`, `SECURITY.md`, `.github`. **No existe carpeta `src/` ni implementaciones Flow/Global66/PayPal/Mercado Pago.** | Reutilizar únicamente especificación documental de abstracción; **no** depender de código inexistente. |
| `CarlosVergaraChile/gl-finanzas` | Privado, archivado (`2026-05-15`) | Subcarpetas `equifax/` (sitio estático) y `novis/` (prototipos HTML `novis_v12`..`novis_v16` + PDFs de ROI comercial). | Producto/demo comercial B2B, **no** tesorería personal/SII. |
| `CarlosVergaraChile/cartera-staging` (`finanzas/`) | Privado, activo | Copias estáticas `equifax/index.html` y `novis/novis_v16.html`. | Demo comercial B2B, **no** tesorería SII. |
| `CarlosVergaraChile/strategic-finance-navigator` | Privado, archivado (`2026-04-14`) | Plantilla frontend Vite/React/Shadcn de Lovable (`TODO: Document your project here`). | Archivar como referencia UI; **no** usar como motor contable. |
| `CarlosVergaraChile/NovisEye` | Público, archivado (`2026-04-03`) | Prototipo PHP/MySQL (`schema.sql` con tabla `roi_events` en USD). | Analítica de ROI comercial, **no** cumplimiento tributario Chile. |
| `CarlosVergaraChile/respaldo-webs-hostinger` | Privado, activo (`2026-12-07`) | Respaldos web (`glstrategic.cl`, `ingenieriadegestion.cl`). | Solo respaldo web estático; mantener separado de tesorería. |

---

## 2. Prioridad #1: Fintoc Connections Chile + Fuentes Oficiales SII / TGR / CMF

### A. Fintoc Connections (evaluar cuenta existente antes de contratar alternativas)
- **Sitio oficial:** <https://fintoc.com/cl> | Documentación: <https://docs.fintoc.com/>
- **Cobertura verificada relevante:**
  - **BancoEstado:** soporte en iniciación de pagos, transferencias directas y PAC; validar en panel si la cuenta personal vs. empresa opera bajo lectura `Movements` o `Transfers` según contrato vigente.
  - **Banco Security:** soporte en módulo `Movements (Data)` para **portales empresas** (historial hasta 12 meses). Confirmar si la cuenta a conciliar es empresa o persona antes de activar.
  - **SII (`cl_fiscal_sii` / Fiscal Links):** lectura directa de DTE (últimos 12 meses) y declaraciones (`F29`) mediante consentimiento explícito y solo lectura.
- **Modelo de costos y seguridad:** ambiente **Sandbox gratuito** para pruebas; producción cobra por volumen/plan según cuenta. Acceso **solo lectura** mediante widget y token autorizado (sin ejecución de pagos desde enlaces de lectura); revocable desde el dashboard o cambiando clave en institución origen.
- **Pasos mínimos de activación controlada (pendiente autorización humana):**
  1. Que Carlos inicie sesión directamente en su cuenta Fintoc existente (<https://app.fintoc.com/>) sin entregar claves en chat ni repos.
  2. Verificar qué instituciones (`BancoEstado`, `Banco Security`, `SII`) aparecen habilitadas en su plan actual y sin cargo extra.
  3. Mantener cualquier clave API únicamente en gestor de secretos local/Google Secret Manager, nunca en GitHub.

### B. Calendario Oficial SII — F29 Diciembre 2026 (Período Tributario Noviembre 2026) y Herramientas Base
> Cuando el día 12 (sábado 12 dic 2026) o día 20 (domingo 20 dic 2026) caen en fin de semana, los vencimientos hábiles verificados para diciembre 2026 son:
- **14 de diciembre de 2026:** Declaración y pago en formulario papel / modalidad general.
- **21 de diciembre de 2026:** Facturadores electrónicos de primera categoría y emisores de boletas electrónicas con **pago electrónico en línea (`PEL`)** en `sii.cl`.
- **28 de diciembre de 2026:** Declaraciones por internet **sin pago** (con remanente/crédito o **sin movimiento**).
- *(Nota: las fechas `13` y `20` aplican en meses donde `12` cae domingo o `20` cae en día hábil; verificar siempre el calendario vigente del mes en <https://www.sii.cl/> antes de declarar).*
- **Herramientas gratuitas oficiales:**
  - **RCV (Registro de Compras y Ventas) + Propuesta F29** en <https://www.sii.cl/>: fuente oficial fiscal (verificar aceptación/reclamo oportuno de facturas de proveedores antes de confirmar propuesta).
  - **Sistema de Facturación Gratuito del SII:** gratuito para emisión de facturas, boletas, notas de crédito/débito y sincronización automática con RCV.
  - **TGR (Tesorería General de la República):** <https://www.tgr.gob.cl/> — verificación de deudas fiscales, convenios y certificados de pago oficiales (comprobante obligatorio antes de marcar una obligación como `pagado`/`verificado`).
  - **CMF — Sistema de Finanzas Abiertas (SFA, Ley Fintec N° 21.521):** entrada en vigor gradual postergada a **julio de 2027** (<https://www.cmfchile.cl/>). Por ello hoy se requiere usar integradores con consentimiento explícito o exportación oficial CSV/OFX mientras el SFA entra en régimen.

---

## 3. Matriz Comparativa de Herramientas Maduras y Pasarelas (`$0` / Costo Real)

| Herramienta / Canal | Costo real | Lectura SII / RCV | Cobertura bancaria / reportes Chile | Separación Personal vs. Empresa | Uso recomendado en COIPO (`#168`) |
|---|---|---|---|---|---|
| **Portal SII + RCV + TGR** | `$0` (oficial) | Nativa (fuente de verdad) | N/A (tributario/tesorería) | Separado por RUT titular | **Obligatorio como fuente primaria tributaria** |
| **Fintoc Connections** | Sandbox `$0`; prod según plan | Sí (`cl_fiscal_sii`) | BancoEstado, Security (empresas), banca Chile | Por vínculo separado (token por entidad) | **Candidato #1** si plan existente ya cubre lectura |
| **LibreDTE (Comunidad)** | `$0` OSS (AGPL, self-host); SaaS pago | Nativa (RCV / DTE) | No concilia cartolas bancarias por sí solo | Por contribuyente | Evaluar solo si aumenta volumen DTE que supere Portal SII |
| **Chipax / Boufin / SIImplifica** | Planes comerciales de pago (UF/mensual) | Nativa (lectura RCV) | Conciliación bancaria Chile automatizada | Multi-empresa pagada | **No contratar** salvo decisión explícita posterior de Carlos |
| **Actual Budget / Firefly III** | `$0` OSS (self-hosted local/Docker) | **No compatible** con SII/RCV | Importación manual `CSV`/`OFX` | Excelente (múltiples libros/presupuestos) | Libro de control personal o caja interna sin exposición cloud |
| **Mercado Pago Chile** | `$0` reportes web / API | N/A | `.csv`/`.xlsx` en panel + Reporting API | Por cuenta titular | Conciliación de cobros y comisiones vía CSV o API oficial |
| **Global66 (Business vs. Personal)** | `$0` exportación; Business con API/webhooks | N/A | Multimoneda + webhooks/API en Global Business; exportación en personal | Cuentas separadas | Exportación oficial mensual o webhook solo si cuenta Business activa |
| **PayPal Chile** | `$0` descarga CSV/PDF | N/A | Reportes de actividad y comisiones por descarga | Por cuenta | Exportación periódica `.csv` sin scrapers |
| **Tenpo Chile** | `$0` consulta app/cartola | N/A | App móvil (sin API abierta masiva ERP) | Personal | Descarga de cartola oficial desde app para conciliación manual |
| **Banky MCP / Numio / FinTrace / Finthy / FacturaLibre** | Varía (sin estándar unificado SII) | No verificado / inmaduro para SII completo | Parcial o sin certificación directa SII 2026 | — | Mantener `disabled`; **no integrar** sin prueba aislada ni aprobación |

---

## 4. Protocolo Cero-Código de Obligaciones y Alertas (Ejemplo 100% Sintético)

Para evitar multas sin programar plataformas nuevas (`#191`):

1. **Estados obligatorios (fail-closed):** `pendiente` -> `preparado` -> `declarado` -> `pagado` -> `verificado`. **Prohibido** marcar `pagado` o `verificado` sin ID/PDF de comprobante SII o TGR archivado en el repositorio documental privado del titular.
2. **Ventanas de alerta (reutilizando Google Calendar existente):** recordatorios automáticos a **`-7 días`**, **`-3 días`**, **`-1 día`** y alerta de **`vencido`** (`+1 día` si estado distinto de `verificado`).
3. **Ejemplo sintético de tablero privado (datos ficticios):**

| Entidad (sintética) | Período | Obligación | Fecha límite | Estado | Evidencia comprobante |
|---|---|---|---|---|---|
| `PERSONA_TITULAR_EJEMPLO` | `2026-11` | Boletas / F29 sin movimiento o PEL | `2026-12-21` | `pendiente` | `POR VERIFICAR` |
| `EMPRESA_SPA_EJEMPLO` | `2026-11` | Revisión RCV + Propuesta F29 PEL | `2026-12-21` | `preparado` | `Borrador RCV revisado` |
| `EMPRESA_SPA_EJEMPLO` | `2026-11` | Imposiciones Previred (referencial) | `2026-12-13` (hábil sig.) | `verificado` | `Comprobante-SINTETICO-001.pdf` |
