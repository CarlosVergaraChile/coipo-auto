"""Fixed operations only. Never publish the user's conversation."""
import json
import re
from pmoa import agent_mailbox, jarvis_github

UNCONFIRMED = "No pude confirmar la operación en GitHub. Comprueba el buzón antes de repetirla."
TASKS = {
    "verify": "Verificar la regresión de coipo-auto y entregar SHA y controles",
    "research": "Consultar licencias y mantenimiento del catálogo COIPO",
    "browser": "Ejecutar la prueba de navegador de COIPO",
    "review": "Revisar el repositorio con las rutas habilitadas de COIPO",
}
COMMANDS = {"verificar repositorio": "verify", "ejecutar pruebas": "verify",
            "investigar herramientas": "research", "probar navegador": "browser",
            "revisar repositorio": "review"}
HELP = ("JARVIS 0.7 · Modo local. Puedo consultar pendientes y decisiones. "
        "Para ejecutar un encargo escribe «verificar repositorio», «revisar repositorio», "
        "«investigar herramientas» o «probar navegador». Consulta el resultado con «estado #123».")


def pending_query(prompt):
    query = " ".join(prompt.casefold().strip(" ¿?!.").split())
    return bool(re.fullmatch(
        r"(?:hola[, ]+)?(?:jarvis[, ]+)?(?:qu[eé] (?:encargos|trabajos|tareas) "
        r"(?:(?:tienes|tengo|tenemos|hay) )?pendientes(?: hay)?|qu[eé] (?:tienes|tenemos) pendiente"
        r"|(?:mis )?(?:encargos )?pendientes)(?:,? por favor)?", query))


def dispatch(prompt, request_id, env):
    command = prompt.casefold().strip(" ¿?!.")
    command = re.sub(r"^(?:jarvis[, ]+)?(?:por favor[, ]+)?", "", command)
    command = re.sub(r",? por favor$", "", command)
    operation = None
    if "?" not in prompt and "¿" not in prompt:
        operation = COMMANDS.get(command) or {
            "ejecuta las pruebas": "verify", "verifica el repositorio": "verify",
            "prueba el navegador": "browser", "investiga las herramientas": "research",
            "revisa el repositorio": "review",
        }.get(command)
    match = re.fullmatch(r"(?:estado|c[oó]mo va el encargo|c[oó]mo va) #([1-9][0-9]{0,9})", command)
    if not operation and not match:
        return None
    token = jarvis_github.github_token(env)
    repo = jarvis_github.github_repo(env)
    if not token or repo != jarvis_github.DEFAULT_REPO:
        return "Buzón COIPO sin configurar. No se envió ningún encargo."
    box = agent_mailbox.Mailbox(repo, token)
    try:
        if match:
            number = int(match[1])
            if not next(box.receive("jarvis", issue_number=number), None):
                return "No encontré ese encargo abierto de JARVIS."
            reports = [r["report"] for r in box.results(number)
                       if r["author"] == "github-actions[bot]" and r["report"].get("agent") == "jarvis"
                       and r["report"].get("status") in agent_mailbox.STATUSES]
            if not reports:
                return f"#{number} registrado, sin acuse de recibo."
            last = reports[-1]
            status = {"accepted": "aceptado", "completed": "completado", "blocked": "bloqueado"}
            return f"#{number} {status[last['status']]} · " + json.dumps(last.get("evidence"), ensure_ascii=False)[:3000]
        if not isinstance(request_id, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{8,48}", request_id):
            return "Falta un identificador válido. Actualiza el panel antes de enviar."
        issue = box.send("jarvis", TASKS[operation], "jarvis-ui", operation=operation,
                         request_id="ui-" + str(request_id))
        number = int(issue["number"])
        if (issue.get("user") or {}).get("login") != repo.split("/")[0]:
            return f"#{number} registrado con un autor no autorizado para ejecución."
        return f"Registrado, pendiente de confirmación. Escribe «estado #{number}». https://github.com/{repo}/issues/{number}"
    except (RuntimeError, OSError, ValueError, KeyError, TypeError):
        return UNCONFIRMED


def local_answer(prompt, decisions, work, live):
    if not pending_query(prompt) and not re.search(r"pendiente|trabajo|decisi[oó]n|estado|encargo", prompt, re.I):
        return HELP
    lines = ["GitHub en línea" if live else "Último estado local, sin verificación en GitHub"]
    for label, items in (("Decisiones", decisions), ("Trabajos", work)):
        lines.append(f"{label} ({len(items)})")
        lines.extend(f"• {i.get('id', '')} {i.get('title', '')}" for i in items[:6])
    return "\n".join(lines)

def pending_answer(decisions, work, store):
    """Open issues are not proof that a mailbox job is still running."""
    records = {}
    if store.configured:
        try:
            state, _ = store.read()
            records = state.get("mailbox", {})
        except (RuntimeError, OSError, ValueError):
            pass
    rows = []
    for item in work:
        title = item.get("title", "")
        envelope = agent_mailbox.envelope(item.get("body"))
        if title.startswith(agent_mailbox.PREFIX) and envelope:
            number = item["id"].removeprefix("ISSUE-")
            task = str(envelope.get("task", "")).strip()[:160]
            title = f"{title} · {task}"
            if envelope.get("recipient") == "jarvis":
                from pmoa.jarvis_mailbox_worker import fingerprint, request_key
                key = request_key(number, envelope) if isinstance(envelope.get("request_id", ""), str) else None
                record = records.get(key, {}) if isinstance(records, dict) else {}
                status = None
                if (isinstance(record, dict) and record.get("digest") == fingerprint(envelope)
                        and isinstance(record.get("result"), dict)):
                    status = record["result"].get("status")
                if status == "completed":
                    continue
                title += " (bloqueado)" if status == "blocked" else " (sin resultado confirmado)"
        rows.append({**item, "title": title})
    lines = [f"GitHub en línea · Encontré {len(rows)} asuntos abiertos en la muestra reciente. "
             f"Hay {len(decisions)} PR por revisar. Un asunto abierto puede estar en revisión."]
    lines.extend(f"• {row['id']} {row['title']}" for row in rows[:6])
    return "\n".join(lines)
