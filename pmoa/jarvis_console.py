"""Fixed operations only. Never publish the user's conversation."""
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


def mailbox_status(box, repo, number):
    owner = repo.split("/")[0]
    issue = box.request(f"/issues/{number}")
    recipient = (agent_mailbox.envelope(issue.get("body")) or {}).get("recipient")
    if recipient not in ("jarvis", "codex", "chatgpt", "work", "mobile") or not (
            agent_mailbox.parse_issue(issue, recipient, owner)):
        return "No encontré ese encargo abierto en el buzón COIPO."
    author = "github-actions[bot]" if recipient == "jarvis" else owner
    latest = None
    for result in box.results(number):
        report = result["report"]
        if (result["author"] == author and report.get("agent") == recipient
                and report.get("status") in agent_mailbox.STATUSES):
            latest = report
    link = f"https://github.com/{repo}/issues/{number}"
    if latest is None:
        return f"#{number} registrado para {recipient}, sin acuse de recibo. {link}"
    status = {"accepted": "aceptado", "completed": "completado", "blocked": "bloqueado"}
    evidence = latest.get("evidence")
    if not isinstance(evidence, dict):
        evidence = {}
    label = status[latest["status"]]
    if latest["status"] == "completed" and not evidence:
        label = "informado como completado, sin evidencia verificable"
    reason = {
        "verified_free_tier_credential_missing": "Falta una credencial con gratuidad verificada.",
        "unsupported_operation": "El ejecutor no reconoció la operación.",
        "verification_failed": "Falló la verificación.",
        "reservation_expired": "Venció la reserva de ejecución.",
    }.get(str(evidence.get("reason")), "")
    details = [reason] if reason else []
    sha = evidence.get("sha")
    if isinstance(sha, str) and re.fullmatch(r"[0-9a-f]{7,64}", sha):
        details.append(f"Revisión {sha}.")
    checks = evidence.get("checks")
    if isinstance(checks, list) and all(isinstance(c, str) for c in checks):
        details.append("Controles: " + ", ".join(checks)[:250])
    catalog = evidence.get("catalog")
    if isinstance(catalog, dict):
        details.append("Catálogo consultado: " + ", ".join(catalog)[:350])
    summary = evidence.get("resultado")
    if isinstance(summary, str):
        details.append(summary[:450])
    if not details and evidence:
        details.append("El informe está disponible en el hilo.")
    return " ".join([f"#{number} {label} según {recipient}.", *details, link])


def dispatch(prompt, request_id, env):
    command = " ".join(prompt.casefold().strip(" ¿?!.").split())
    command = re.sub(r"^(?:jarvis[, ]+)?(?:por favor[, ]+)?", "", command)
    command = re.sub(r",? por favor$", "", command)
    operation = None
    if "?" not in prompt and "¿" not in prompt:
        operation = COMMANDS.get(command) or {
            "ejecuta las pruebas": "verify", "verifica el repositorio": "verify",
            "prueba el navegador": "browser", "investiga las herramientas": "research",
            "revisa el repositorio": "review",
        }.get(command)
    match = re.fullmatch(
        r"(?:estado(?: del encargo)?|c[oó]mo (?:va|est[aá])(?: el encargo)?|"
        r"qu[eé] (?:pas[oó] con|resultado tuvo)(?: el encargo)?|"
        r"qu[eé] (?:bloquea|impide completar)(?: el encargo)?|por qu[eé] est[aá] bloqueado)"
        r" #([1-9][0-9]{0,9})", command)
    if not operation and not match:
        return None
    token = jarvis_github.github_token(env)
    repo = jarvis_github.github_repo(env)
    if not token or repo != jarvis_github.DEFAULT_REPO:
        return "Buzón COIPO sin configurar. No se envió ningún encargo."
    box = agent_mailbox.Mailbox(repo, token)
    try:
        if match:
            return mailbox_status(box, repo, int(match[1]))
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
