# Operación de JARVIS v0.2 (Hostinger + Google Cloud Run)

## Arquitectura
- **Frontend (`jarvis/`):** `index.html`, `styles.css` y `app.js` publicados en `https://carlosvergaradelrio.online/jarvis/` mediante `PMOA JARVIS deploy`.
- **Backend (`pmoa/jarvis_server.py` + `pmoa/jarvis_gemini.py`):** Contenedor Python sin dependencias externas en Google Cloud Run (`lithe-catbird-498815-t0`), autenticado mediante `JARVIS_ACCESS_TOKEN` y `Bearer` HMAC en memoria.

## Variables de entorno requeridas en el servidor
- `GEMINI_API_KEY`: Clave de Google AI Studio / Gemini API (nunca en HTML, JS, `localStorage` ni repositorio).
- `JARVIS_ACCESS_TOKEN`: Clave privada del titular para iniciar sesión desde `/jarvis/`.
- `JARVIS_SIGNING_SECRET` (opcional): Secreto HMAC para firmar tokens de sesión de 12 h.

## Pruebas locales
```bash
node --check jarvis/app.js
python3 -m unittest discover -s pmoa/tests -v
```

## Costos efectivos y potenciales
- **Hostinger:** Ya contratado (\$0 adicional).
- **Google Cloud Run (`us-central1`, 256 MiB, máx. 2 instancias):** \$0 dentro de la capa gratuita mensual (2 millones de solicitudes, 180.000 vCPU-s, 360.000 GiB-s).
- **Gemini API (`gemini-2.5-flash`):** \$0 en capa gratuita de AI Studio o pago por uso bajo Tier 1 según consumo.

## Rollback
- **Frontend:** `PMOA JARVIS deploy` conserva respaldo en `$HOME/.pmoa-backups/jarvis` y revierte automáticamente si falla la verificación HTTPS/SHA-256.
- **Backend:** En Cloud Run, revertir tráfico a la revisión anterior desde `gcloud run services update-traffic` o la consola de Cloud Run.
