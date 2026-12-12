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


def dispatch(prompt, request_id, env):
    command = prompt.casefold().strip(" ¿?!.")
    operation = COMMANDS.get(command)
    match = re.fullmatch(r"estado #([1-9][0-9]{0,9})", command)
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
    if not re.search(r"pendiente|trabajo|decisi[oó]n|estado|encargo", prompt, re.I):
        return HELP
    lines = ["GitHub en línea" if live else "Último estado local, sin verificación en GitHub"]
    for label, items in (("Decisiones", decisions), ("Trabajos", work)):
        lines.append(f"{label} ({len(items)})")
        lines.extend(f"• {i.get('id', '')} {i.get('title', '')}" for i in items[:6])
    return "\n".join(lines)
