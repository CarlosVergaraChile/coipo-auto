# Publicación de JARVIS v0.2 en Hostinger

JARVIS se publica desde el commit de `main` de la ejecución de [PMOA JARVIS deploy](https://github.com/CarlosVergaraChile/coipo-auto/actions/workflows/pmoa-jarvis-deploy.yml). El workflow reutiliza el bloqueo de concurrencia, el transporte SSH con huella verificada y la transacción con respaldo y rollback de PMOA. El archivo de distribución contiene únicamente `index.html`, `styles.css` y `app.js` del directorio `jarvis/`.

1. En [hPanel](https://hpanel.hostinger.com/websites), abre la administración de `carlosvergaradelrio.online`. Verifica el directorio de documentos exacto, los datos SSH para esa cuenta y la huella ed25519 a través de un canal de confianza. El despliegue admite el esquema de Hostinger `$HOME/domains/carlosvergaradelrio.online/public_html` y comprueba que el destino sea canónico. Si hPanel muestra otro esquema, el destino requiere revisión antes de desplegar.
2. En [Settings → Environments](https://github.com/CarlosVergaraChile/coipo-auto/settings/environments), configura `hostinger-production` para `main` y aplica la revisión de producción prevista. Añade las variables de la tabla y guarda `JARVIS_HOSTINGER_SSH_KEY` como secreto de ese entorno. Usa una clave autorizada para esa cuenta. El directorio de respaldo `$HOME/.pmoa-backups/jarvis` queda fuera del webroot, en el mismo sistema de archivos y con permisos `700`.
3. Tras revisar y fusionar el PR, la cuenta autorizada aplica `pmoa:production-approved` al PR ya integrado. Esa aprobación inicia **PMOA JARVIS deploy** automáticamente; el workflow comprueba que la etiqueta siga vigente, que pertenezca a la cuenta autorizada y que el commit aprobado continúe en `main`. No requiere `workflow_dispatch`. Si el entorno `hostinger-production` tiene revisores obligatorios, GitHub todavía solicitará esa aprobación. La ejecución verifica por HTTPS `/jarvis/` y ambos recursos contra los hashes del paquete. El artefacto `pmoa-jarvis-result` conserva el commit fuente, el hash del paquete, el identificador del respaldo y el resultado.

| Variable | Valor |
| --- | --- |
| `JARVIS_HOSTINGER_HOST`, `JARVIS_HOSTINGER_PORT`, `JARVIS_HOSTINGER_USER` | Datos SSH verificados para la cuenta del dominio. |
| `JARVIS_HOSTINGER_FINGERPRINT` | Huella SSH ed25519 en formato `SHA256:`. |
| `JARVIS_HOSTINGER_WEBROOT` | Ruta absoluta y canónica del webroot verificado. |
| `JARVIS_HOSTINGER_BACKUP_ROOT` | Ruta absoluta y canónica de `$HOME/.pmoa-backups/jarvis`. |

Cada despliegue conserva el contenido anterior de `/jarvis/` en `before` en el respaldo privado. Si la subruta estaba ausente, conserva el marcador `absent`. Ante un fallo de HTTP o de hash, la transacción restaura automáticamente el estado anterior. Para volver a una versión anterior después de una publicación exitosa, restaura su contenido mediante un PR revisado y ejecuta el mismo workflow con el commit resultante.
