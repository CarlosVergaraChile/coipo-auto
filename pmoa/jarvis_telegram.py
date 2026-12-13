"""Institutional single-consumer Telegram Bot API bridge for JARVIS (COIPO)."""

import hmac
import json
import os
import time
from urllib.request import Request, urlopen

SUPPORTED_TASK_AGENTS = {"auto", "system_info", "ollama", "codex", "gemini", "claude", "repo_readonly"}
MAX_TELEGRAM_TEXT = 4000


def _parse_id_set(raw_value: str) -> set:
    ids = set()
    for part in (raw_value or "").replace(";", ",").split(","):
        token = part.strip()
        if not token:
            continue
        try:
            ids.add(int(token))
        except ValueError:
            continue
    return ids


def chunk_text(text: str, limit: int = MAX_TELEGRAM_TEXT) -> list:
    clean = (text or "").strip() or "(sin salida)"
    if len(clean) <= limit:
        return [clean]
    chunks = []
    while clean:
        chunks.append(clean[:limit])
        clean = clean[limit:]
    return chunks


class TelegramBridge:
    """JARVIS single-consumer Telegram webhook handler with fail-closed allowlist and deduplication."""

    def __init__(self, app, relay, *, transport=urlopen, task_wait_seconds=4.0):
        self.app = app
        self.relay = relay
        self.transport = transport
        self.task_wait_seconds = float(task_wait_seconds)

    @property
    def bot_token(self) -> str:
        return (self.app.env.get("JARVIS_TELEGRAM_BOT_TOKEN") or "").strip()

    @property
    def webhook_secret(self) -> str:
        return (self.app.env.get("JARVIS_TELEGRAM_WEBHOOK_SECRET") or "").strip()

    @property
    def configured(self) -> bool:
        return bool(self.bot_token and self.webhook_secret)

    def allowed_user_ids(self) -> set:
        return _parse_id_set(
            self.app.env.get("JARVIS_TELEGRAM_ALLOWED_USER_IDS")
            or self.app.env.get("TELEGRAM_ALLOWED_USER_IDS")
            or ""
        )

    def allowed_chat_ids(self) -> set:
        return _parse_id_set(
            self.app.env.get("JARVIS_TELEGRAM_ALLOWED_CHAT_IDS")
            or self.app.env.get("TELEGRAM_ALLOWED_CHAT_IDS")
            or ""
        )

    def verify_webhook_secret(self, header_value: str) -> tuple:
        expected = self.webhook_secret
        if not expected:
            return False, (503, {"ok": False, "error": "telegram_webhook_secret_not_configured"})
        provided = (header_value or "").strip()
        if not provided or not hmac.compare_digest(provided, expected):
            return False, (401, {"ok": False, "error": "unauthorized_telegram_webhook"})
        return True, None

    def is_authorized_sender(self, user_id, chat_id) -> bool:
        users = self.allowed_user_ids()
        chats = self.allowed_chat_ids()
        # Fail closed when no allowlist is configured.
        if not users and not chats:
            return False
        user_ok = True if not users else (isinstance(user_id, int) and user_id in users)
        chat_ok = True if not chats else (isinstance(chat_id, int) and chat_id in chats)
        return bool(user_ok and chat_ok)

    def _claim_update_id(self, update_id: int) -> bool:
        key = str(int(update_id))

        def claim(state, now_ts):
            seen = state.setdefault("telegram_updates", {})
            if key in seen:
                return False, False
            seen[key] = now_ts
            return True, True

        return bool(self.relay.mutate(claim, persist=True))

    def _api_call(self, method: str, payload: dict) -> dict:
        token = self.bot_token
        if not token:
            raise RuntimeError("telegram_bot_token_not_configured")
        req = Request(
            f"https://api.telegram.org/bot{token}/{method}",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json; charset=utf-8"},
            method="POST",
        )
        with self.transport(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def send_message(self, chat_id: int, text: str) -> list:
        responses = []
        for part in chunk_text(text):
            responses.append(
                self._api_call(
                    "sendMessage",
                    {
                        "chat_id": int(chat_id),
                        "text": part,
                        "disable_web_page_preview": True,
                    },
                )
            )
        return responses

    def _dispatch_text(self, text: str) -> str:
        clean = (text or "").strip()
        if not clean:
            return "Mensaje vacío."

        low = clean.lower()
        if low.startswith(("/start", "/help")):
            return (
                "COIPO JARVIS institucional (consumidor único).\n"
                "Comandos:\n"
                "/estado - estado JARVIS y workers Lenovo\n"
                "/workers - detalle de ejecutores conectados\n"
                "/task <agente> <instrucción> - despacha a worker Lenovo (auto|system_info|ollama|codex|gemini|claude|repo_readonly)\n"
                "/tarea <task_id> - consulta estado/resultado\n"
                "/memoria - lee hechos/reglas recientes\n"
                "/recordar <hecho> - guarda hecho en memoria JARVIS\n"
                "Texto libre - consulta directa a JARVIS."
            )

        if low.startswith(("/estado", "/status")):
            st = self.app.mcp_gateway._call_tool("jarvis_status", {}).get("structuredContent", {})
            wk = self.app.mcp_gateway._call_tool("jarvis_list_workers", {}).get("structuredContent", {})
            workers = wk.get("workers", [])
            online = [w.get("worker_id") for w in workers if w.get("online")]
            tasks = st.get("tasks", {})
            return (
                f"JARVIS OK | Workers online: {len(online)} ({', '.join(online) or 'ninguno'})\n"
                f"Tareas -> queued: {tasks.get('queued', 0)}, running: {tasks.get('running', 0)}, "
                f"completed: {tasks.get('completed', 0)}, failed: {tasks.get('failed', 0)}\n"
                f"Memoria: {st.get('memory_facts_count', 0)} hechos"
            )

        if low.startswith("/workers"):
            wk = self.app.mcp_gateway._call_tool("jarvis_list_workers", {}).get("structuredContent", {})
            workers = wk.get("workers", [])
            if not workers:
                return "No hay workers Lenovo registrados todavía."
            lines = []
            for w in workers:
                state_lbl = "ONLINE" if w.get("online") else "OFFLINE"
                lines.append(
                    f"- {w.get('worker_id')} [{state_lbl}, age={w.get('heartbeat_age_seconds')}s] "
                    f"executors={','.join(w.get('executors', []))}"
                )
            return "\n".join(lines)

        if low.startswith(("/task ", "/ejecutar ")):
            parts = clean.split(None, 2)
            if len(parts) < 3:
                return "Uso: /task <agente> <prompt>"
            agent, prompt = parts[1].strip().lower(), parts[2].strip()
            if agent not in SUPPORTED_TASK_AGENTS:
                return f"Agente no soportado: {agent}. Permitidos: {', '.join(sorted(SUPPORTED_TASK_AGENTS))}"
            res = self.app.mcp_gateway._call_tool(
                "jarvis_dispatch_task",
                {"agent": agent, "prompt": prompt, "wait_seconds": self.task_wait_seconds},
            ).get("structuredContent", {})
            task = res.get("task", {})
            if res.get("completed"):
                out = task.get("output") or task.get("error") or "(sin salida)"
                return f"[{task.get('status')}] {task.get('task_id')} ({task.get('executor_used')}):\n{out}"
            return f"Despachada tarea {task.get('task_id')} (status={task.get('status')}). Consulta con /tarea {task.get('task_id')}."

        if low.startswith("/tarea "):
            tid = clean.split(None, 1)[1].strip()
            res = self.app.mcp_gateway._call_tool("jarvis_get_task", {"task_id": tid}).get("structuredContent", {})
            if not res.get("ok"):
                return f"Tarea no encontrada: {tid}"
            t = res.get("task", {})
            body = t.get("output") or t.get("error") or "(en ejecución)"
            return f"[{t.get('status')}] {tid} ({t.get('executor_used') or t.get('agent')}):\n{body}"

        if low.startswith("/memoria"):
            res = self.app.mcp_gateway._call_tool("jarvis_memory_read", {"limit": 10}).get("structuredContent", {})
            facts = res.get("facts", [])
            if not facts:
                return "Memoria vacía."
            return "\n".join(f"- [{f.get('category')}] {f.get('text')}" for f in facts)

        if low.startswith("/recordar "):
            text_mem = clean.split(None, 1)[1].strip()
            res = self.app.mcp_gateway._call_tool(
                "jarvis_memory_add",
                {"text": text_mem, "kind": "fact", "category": "telegram"},
            ).get("structuredContent", {})
            return "Guardado en memoria JARVIS." if res.get("ok") else f"Error: {res.get('error')}"

        _, ask_res = self.app.handle_ask({"prompt": clean})
        return str((ask_res.get("result") or {}).get("answer") or "Sin respuesta.")

    def handle_webhook(self, body: dict, headers: dict = None) -> tuple:
        headers = headers or {}
        secret_hdr = ""
        for k, v in headers.items():
            if k.lower() == "x-telegram-bot-api-secret-token":
                secret_hdr = v
                break
        ok, err_resp = self.verify_webhook_secret(secret_hdr)
        if not ok:
            return err_resp

        if not isinstance(body, dict) or "update_id" not in body:
            return 400, {"ok": False, "error": "invalid_telegram_update"}

        try:
            update_id = int(body["update_id"])
        except (TypeError, ValueError):
            return 400, {"ok": False, "error": "invalid_update_id"}

        msg = body.get("message") or body.get("edited_message")
        if not isinstance(msg, dict):
            return 200, {"ok": True, "ignored": "unsupported_update_type"}

        user_id = (msg.get("from") or {}).get("id")
        chat_id = (msg.get("chat") or {}).get("id")
        if not isinstance(user_id, int) or not isinstance(chat_id, int):
            return 200, {"ok": True, "ignored": "missing_sender_or_chat"}

        if not self.is_authorized_sender(user_id, chat_id):
            return 200, {"ok": True, "ignored": "unauthorized_sender"}

        if not self._claim_update_id(update_id):
            return 200, {"ok": True, "duplicate": True, "update_id": update_id}

        text = str(msg.get("text") or "").strip()
        if not text:
            return 200, {"ok": True, "ignored": "non_text_message"}

        reply_text = self._dispatch_text(text)
        delivered = False
        delivery_error = None
        if self.bot_token:
            try:
                self.send_message(chat_id, reply_text)
                delivered = True
            except Exception as exc:
                delivery_error = str(exc)

        return 200, {
            "ok": True,
            "update_id": update_id,
            "reply_preview": reply_text[:200],
            "delivered": delivered,
            "delivery_error": delivery_error,
        }
