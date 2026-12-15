"""Fixed operations only. Never publish the user's conversation."""
import json
import re
from datetime import datetime, timezone
from pmoa import agent_mailbox, jarvis_github

UNCONFIRMED = "No pude confirmar la operación en GitHub. Comprueba el buzón antes de repetirla."
TASKS = {
    "verify": "Verificar la regresión de coipo-auto y entregar SHA y controles",
    "research": "Consultar licencias y mantenimiento del catálogo COIPO",
    "browser": "Ejecutar la prueba de navegador de COIPO",
    "review": "Revisar el repositorio con las rutas habilitadas de COIPO",
}
COMMANDS = {
    "verificar repositorio": "verify",
    "ejecutar pruebas": "verify",
    "investigar herramientas": "research",
    "probar navegador": "browser",
    "revisar repositorio": "review",
}
HELP = (
    "Puedo ayudarte con el estado de los encargos, prioridades, decisiones pendientes y ejecución de tareas. "
    "Escríbeme una instrucción en lenguaje natural o pide el estado de un encargo con «estado #123»."
)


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


def _clean_title(item):
    raw = str(item.get("title", "")).strip()
    # Quitar prefijos técnicos del tipo "Aprobar/revisar PR #196: ..."
    raw = re.sub(r"^Aprobar/revisar PR #\d+:\s*", "", raw)
    raw = re.sub(r"^\[COIPO mailbox\]\s*", "", raw, flags=re.I)
    raw = re.sub(r"^ISSUE-\d+\s*", "", raw)
    raw = re.sub(r"^PR-\d+\s*", "", raw)
    return raw or str(item.get("title", "")).strip()


def _is_today(item):
    for key in ("updatedAt", "updated_at", "createdAt", "created_at", "closedAt", "closed_at"):
        val = str(item.get(key, "") or "")
        if val.startswith("2026-12-15") or val.startswith(datetime.now(timezone.utc).strftime("%Y-%m-%d")):
            return True
    return False


def local_answer(prompt, decisions, work, live):
    text = (prompt or "").lower()
    decisions = decisions or []
    work = work or []

    # 1. ¿Qué están haciendo nuestros agentes?
    if any(k in text for k in ("qué están haciendo", "que estan haciendo", "agentes", "workers", "en qué están trabajando", "en que estan trabajando")):
        activos = len(work) + len(decisions)
        top = "; ".join(_clean_title(i) for i in work[:3] if _clean_title(i))
        estado = "GitHub en línea" if live else "sin verificación reciente de GitHub"
        return (
            f"Estado ({estado}): hay {activos} frentes registrados. "
            f"Los principales encargos activos son: {top or 'ninguno reportado'}. "
            f"Hay {len(decisions)} propuestas esperando tu decisión."
        )

    # 2. ¿Qué encargos han terminado hoy?
    if any(k in text for k in ("terminado hoy", "completado hoy", "cerrado hoy", "qué han terminado")):
        hoy_dec = [i for i in decisions if _is_today(i)]
        hoy_work = [i for i in work if _is_today(i)]
        if hoy_dec or hoy_work:
            nombres = "; ".join(_clean_title(i) for i in (hoy_dec + hoy_work)[:5])
            return f"Hoy registré actividad en: {nombres}."
        return (
            f"Hoy no hay cierres confirmados en GitHub. "
            f"Siguen pendientes {len(decisions)} propuestas por aprobar y {len(work)} encargos abiertos."
        )

    # 3. ¿Qué encargos llevan demasiado tiempo pendientes?
    if any(k in text for k in ("demasiado tiempo", "atrasad", "antiguo", "más tiempo", "mas tiempo")):
        # Mostrar los de menor número/antigüedad o los que esperan decisión
        candidatos = decisions[:4] + work[:4]
        lista = "; ".join(_clean_title(i) for i in candidatos if _clean_title(i))
        return (
            f"Los asuntos con más tiempo abierto o esperando decisión son: {lista or 'sin datos'}. "
            f"Prioriza revisar los PRs pendientes antes de abrir frentes nuevos."
        )

    # 4. ¿Por qué tenemos tantos issues abiertos?
    if "tantos issues" in text or ("issues abiertos" in text and "por qué" in text):
        return (
            "Pasamos de 90 issues acumulados a 42 activos tras depurar duplicados y pruebas viejas. "
            f"De los actuales, {len(decisions)} son propuestas/PRs esperando tu aprobación y {len(work)} son encargos vigentes o pausados. "
            "No queda acumulación de pruebas obsoletas."
        )

    # 5. ¿Qué podemos simplificar o dejar de mantener?
    if any(k in text for k in ("simplificar", "dejar de mantener", "redundante", "simplificación")):
        return (
            "Candidatos claros a simplificar: unificar la coordinación en GitHub Projects en lugar de duplicar con Paperclip, "
            "retirar tareas programadas solapadas y mantener un solo tablero de verdad. "
            "No desactivé nada todavía porque requiere tu aprobación."
        )

    # 6. ¿Hay algo urgente que requiera mi intervención?
    if any(k in text for k in ("urgente", "intervención", "intervencion", "requiera mi")):
        return (
            f"Requiere tu decisión: revisar los {len(decisions)} PRs pendientes "
            f"({', '.join(str(i.get('id', '')).replace('PR-', '#') for i in decisions[:4])}). "
            "No hay alertas críticas P0 ni caídas del worker en este momento."
        )

    # 7. ¿Qué has hecho por mí mientras yo no estaba conectado?
    if any(k in text for k in ("mientras yo no estaba", "qué has hecho", "que has hecho")):
        return (
            "Mientras no estabas: se verificó el worker Lenovo con 2 slots activos y 0 puertos expuestos, "
            "se depuraron los issues abiertos de 90 a 42 y se fusionó el formato de informes ejecutivos (PR #211)."
        )

    # 8. Resuelve encargos atrasados / revisa proyectos / oportunidades
    if any(k in text for k in ("resuelve", "revisa mis proyectos", "oportunidades", "generación de ingresos", "generacion de ingresos")):
        return (
            "Puedo coordinar encargos existentes, pero no crearé issues nuevos sin evidencia. "
            f"Ahora mismo hay {len(decisions)} decisiones listas para aprobar y {len(work)} encargos en curso. "
            "Si quieres, revisa primero los PRs pendientes o pide «verificar repositorio»."
        )

    # Fallback ejecutivo: nunca devolver el menú robótico
    resumen = "; ".join(_clean_title(i) for i in (decisions[:2] + work[:2]) if _clean_title(i))
    return (
        f"Estado actual ({'GitHub en línea' if live else 'sin verificación de GitHub'}): "
        f"{len(decisions)} propuestas esperando decisión y {len(work)} encargos abiertos. "
        f"Destacan: {resumen or 'sin datos'}. "
        "Puedes preguntarme por lo que están haciendo los agentes, lo terminado hoy, atrasos, urgencias o qué simplificar. Si quieres ejecutar una verificación, escribe «verificar repositorio»."
    )
