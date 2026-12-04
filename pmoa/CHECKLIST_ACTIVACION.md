# Checklist de activación de PMOA v1.1

## Antes del merge

1. Revisa el Pull Request desde `feat/pmoa-v1-core` hacia `main`. Desde la raíz del checkout ejecuta `python3 -W error -m unittest discover -s pmoa/tests -v` y `bash -n pmoa/scripts/hostinger_transaction.sh`.
2. En **Issues → Labels** de `CarlosVergaraChile/coipo-auto`, crea `pmoa:approved` y `pmoa:rejected`. Son las dos etiquetas de decisión. Para aplicarlas, usa una cuenta humana con permiso de escritura, mantenimiento o administración.
3. En **Settings → Environments**, crea `hostinger-production` y limítalo a `main`. Configura un revisor requerido si el plan de GitHub lo permite. Configura en ese entorno los siguientes valores, con la cuenta y el destino ya autorizados.

| Tipo | Nombre | Valor |
|---|---|---|
| Secreto obligatorio para desplegar | `HOSTINGER_SSH_KEY` | Clave privada de la cuenta SSH de despliegue. |
| Secreto condicional | `HOSTINGER_SOURCE_TOKEN` | Token de solo lectura para `CarlosVergaraChile/cartera-staging` si el token automático no puede leer la fuente. |
| Variables | `HOSTINGER_HOST`, `HOSTINGER_PORT`, `HOSTINGER_USER` | Host, puerto y usuario SSH. |
| Variable | `HOSTINGER_FINGERPRINT` | Huella SHA256 ed25519, confirmada por un canal de confianza. |
| Variables | `HOSTINGER_WEBROOT`, `HOSTINGER_BACKUP_ROOT` | Rutas absolutas en el mismo sistema de archivos. El respaldo queda fuera del directorio público y es propiedad del usuario SSH, con modo `700`. |
| Variable | `HOSTINGER_ORIGIN` | Origen HTTPS público sin ruta. |
| Variable | `HOSTINGER_SOURCE_SHA` | SHA completo, de 40 caracteres, de la versión revisada de `cartera-staging`. |

GitHub suministra el token del router mediante `github.token`. La planificación y la auditoría deterministas funcionan sin secretos adicionales. Para habilitar la comprobación cruzada P3, crea la etiqueta `pmoa:audit-llm`, configura el secreto de repositorio `GEMINI_KEY` y establece la variable de repositorio `PMOA_AUDIT_LLM_ENABLED=true`. Aplica esa etiqueta solo a Issues cuyas evidencias se puedan enviar a Gemini. La opción de planificación `--gemini` sigue deshabilitada en Actions.

## Primera prueba real del router tras el merge

1. Abre un Issue de prueba en `coipo-auto` con el siguiente bloque. Anota su número y verifica en **Actions → PMOA router** que recibió el evento `opened`. La primera ejecución puede consumir un intento si aún falta el archivo.

   ````markdown
   ```pmoa
   [
     {
       "id": "smoke",
       "title": "Verificar la evidencia de activación",
       "depends_on": [],
       "assigned_agent": "qa",
       "requires_approval": true,
       "acceptance_criteria": [{"path": "smoke.txt", "contains": "PMOA QA PASS"}]
     }
   ]
   ```
   ````

2. En un cambio revisado para la prueba, agrega `pmoa/evidence/issue-N/smoke.txt` con una línea `PMOA QA PASS`. Sustituye `N` por el número del Issue. Una vez que el archivo esté en `main`, ejecuta **Actions → PMOA router → Run workflow** en `main` con `issue_number=N`. Mientras se prepara la evidencia, evita disparar reintentos adicionales.
3. Confirma que el comentario muestra `needs_approval`, el SHA256 y el commit de la evidencia. Abre el artefacto `pmoa-cockpit` y revisa que `pending_approvals` incluya `smoke`. Aplica `pmoa:approved` desde una cuenta con permiso y comprueba que el comentario registra su usuario, la decisión y `done`. La solicitud debe desaparecer de `pending_approvals` en el nuevo artefacto.

## Primera prueba controlada del workflow de Hostinger

1. En **Actions → PMOA Hostinger deploy → Run workflow**, usa `main`, selecciona la ruta autorizada y deja `confirm_production=false`. Comprueba que el control termina antes del job `deploy` y que el artefacto `pmoa-hostinger-blocked` registra `production_not_confirmed`.
2. Para la primera ejecución autorizada con cambios, verifica el origen, la huella, las herramientas del servidor indicadas en [la guía operativa](README.md), el espacio para el respaldo y el SHA fuente. Elige una ruta aislada del selector que tenga tráfico controlado y una versión de bajo impacto. Ejecuta el workflow con `confirm_production=true` y completa la revisión del entorno cuando esté configurada.
3. Abre `pmoa-hostinger-result` y revisa `pmoa/state/hostinger_deploy_evidence.json`. El resultado esperado es `success`, `backup_verified: true`, HTTP 200 y las páginas esperadas en `verified_probes`. Verifica que `backup_id` corresponde al respaldo retenido. Si aparece `rollback`, comprueba que la ruta sirve la versión anterior. Si aparece `rollback_failed` o `remote_result_unconfirmed`, comprueba el estado de la ruta y el respaldo antes de reintentar. Reproduce los fallos HTTP deliberados con la suite local.
