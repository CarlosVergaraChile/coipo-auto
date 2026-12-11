"""Private HTTP backend for JARVIS v0.2 with token auth, persistent memory, and Gemini integration."""

from datetime import datetime, timezone
import hashlib
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
from pathlib import Path
import secrets
from urllib.parse import urlparse

from pmoa import jarvis_gemini

REPO_ROOT = Path(__file__).resolve().parents[1]
JARVIS_DIR = REPO_ROOT / "jarvis"
DEFAULT_STATE_FILE = REPO_ROOT / "pmoa/state/jarvis_state.json"
DEFAULT_MEMORY_FILE = REPO_ROOT / "pmoa/state/jarvis_memory.json"
ALLOWED_ORIGINS = {
    "https://carlosvergaradelrio.online",
    "https://www.carlosvergaradelrio.online",
}


def utc_now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def default_memory():
    return {
        "profile": {
            "owner": "Carlos Vergara del Río",
            "domains": ["carlosvergaradelrio.online", "ingenieriadegestion.cl", "glstrategic.cl"],
            "focus": [
                "Desarrollo profesional",
                "Consultoría y oportunidades comerciales",
                "Desarrollo de productos tecnológicos e IA aplicada",
                "Salud y Lean Management",
            ],
        },
        "permanent_rules": [
            "No sobrescribir versiones anteriores ni modificar HealthEye publicado.",
            "Distinguir hechos verificados, inferencias y acciones pendientes.",
            "No ejecutar gastos ni envíos externos sin autorización explícita.",
        ],
        "facts": [],
    }


def default_state():
    return {
        "decisions": [
            {
                "id": "DEC-HOSTINGER-DEPLOY",
                "title": "Configurar secretos SSH de Hostinger en GitHub para publicar /jarvis/",
                "status": "pending",
            }
        ],
        "results": [],
        "work_items": [
            {
                "id": "ISSUE-53",
                "title": "JARVIS v0.2 — interfaz privada y conexión real con Gemini",
                "status": "in_progress",
                "url": "https://github.com/CarlosVergaraChile/coipo-auto/issues/53",
            },
            {
                "id": "ISSUE-54",
                "title": "PMOA v1.2 — enrutamiento de encargos ejecutables",
                "status": "in_progress",
                "url": "https://github.com/CarlosVergaraChile/coipo-auto/issues/54",
            },
        ],
    }


def load_json(path, fallback_factory):
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    data = fallback_factory()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return data


def save_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def build_system_instruction(memory):
    rules = "\n".join(f"- {r}" for r in memory.get("permanent_rules", []))
    facts = "\n".join(
        f"- [{f.get('category', 'hecho')}] {f.get('text', '')}"
        for f in memory.get("facts", [])[-15:]
    )
    now_utc = utc_now()
    return (
        "Eres JARVIS, asistente personal estratégico de Carlos Vergara del Río.\n"
        f"Fecha y hora actual verificada (UTC): {now_utc}.\n"
        "Reglas permanentes:\n"
        f"{rules}\n"
        + (f"Hechos verificados recientes:\n{facts}\n" if facts else "")
        + "Responde en español, de forma directa y concreta. "
        "Distingue claramente hechos verificados, propuestas y acciones pendientes."
    )


class JarvisApp:
    def __init__(self, *, env=None, state_file=None, memory_file=None, ask_fn=None):
        self.env = os.environ if env is None else env
        self.state_file = Path(state_file) if state_file else DEFAULT_STATE_FILE
        self.memory_file = Path(memory_file) if memory_file else DEFAULT_MEMORY_FILE
        self.ask_fn = ask_fn or jarvis_gemini.ask
        self.signing_secret = (
            self.env.get("JARVIS_SIGNING_SECRET") or secrets.token_hex(32)
        ).encode("utf-8")

    def access_token(self):
        return (self.env.get("JARVIS_ACCESS_TOKEN") or "").strip()

    def gemini_configured(self):
        return bool(self.env.get("GEMINI_API_KEY") or self.env.get("GEMINI_KEY"))

    def issue_session_token(self):
        exp = int(datetime.now(timezone.utc).timestamp()) + 12 * 3600
        nonce = secrets.token_hex(8)
        payload = f"{exp}.{nonce}".encode("utf-8")
        sig = hmac.new(self.signing_secret, payload, hashlib.sha256).hexdigest()
        return f"{exp}.{nonce}.{sig}"

    def verify_bearer(self, header_value):
        if not header_value or not header_value.startswith("Bearer "):
            return False
        token = header_value[7:].strip()
        if not token:
            return False
        master = self.access_token()
        if master and hmac.compare_digest(token, master):
            return True
        parts = token.split(".")
        if len(parts) != 3:
            return False
        exp_s, nonce, sig = parts
        try:
            exp = int(exp_s)
        except ValueError:
            return False
        if exp < int(datetime.now(timezone.utc).timestamp()):
            return False
        expected = hmac.new(self.signing_secret, f"{exp_s}.{nonce}".encode("utf-8"), hashlib.sha256).hexdigest()
        return hmac.compare_digest(sig, expected)

    def handle_login(self, body):
        master = self.access_token()
        if not master:
            return 503, {"ok": False, "error": "server_auth_not_configured"}
        passcode = str(body.get("passcode") or "")
        if not passcode or not hmac.compare_digest(passcode, master):
            return 401, {"ok": False, "error": "invalid_credentials"}
        return 200, {
            "ok": True,
            "token": self.issue_session_token(),
            "gemini_configured": self.gemini_configured(),
        }

    def handle_state(self):
        state = load_json(self.state_file, default_state)
        memory = load_json(self.memory_file, default_memory)
        return 200, {
            "ok": True,
            "gemini_configured": self.gemini_configured(),
            "decisions": state.get("decisions", []),
            "results": state.get("results", [])[-10:],
            "work_items": state.get("work_items", []),
            "memory_count": len(memory.get("facts", [])),
        }

    def handle_memory_add(self, body):
        text = str(body.get("text") or "").strip()
        category = str(body.get("category") or "hecho").strip()[:40]
        if not text or len(text) > 1000:
            return 400, {"ok": False, "error": "invalid_memory_entry"}
        memory = load_json(self.memory_file, default_memory)
        entry = {"id": f"MEM-{secrets.token_hex(4)}", "category": category, "text": text, "created_at": utc_now()}
        memory.setdefault("facts", []).append(entry)
        save_json(self.memory_file, memory)
        return 200, {"ok": True, "entry": entry}

    def handle_ask(self, body):
        prompt = str(body.get("prompt") or "").strip()
        if not prompt:
            return 400, {"ok": False, "error": "empty_prompt"}
        memory = load_json(self.memory_file, default_memory)
        state = load_json(self.state_file, default_state)
        system_instruction = build_system_instruction(memory)
        try:
            answer = self.ask_fn(prompt, env=self.env, system_instruction=system_instruction)
        except Exception as exc:
            return 502, {"ok": False, "error": str(exc)}
        record = {
            "id": f"RES-{secrets.token_hex(4)}",
            "prompt": prompt,
            "answer": answer,
            "created_at": utc_now(),
        }
        state.setdefault("results", []).append(record)
        state["results"] = state["results"][-50:]
        save_json(self.state_file, state)
        return 200, {
            "ok": True,
            "result": record,
            "decisions": state.get("decisions", []),
            "work_items": state.get("work_items", []),
        }


def is_allowed_origin(origin):
    if not origin:
        return False
    if origin in ALLOWED_ORIGINS:
        return True
    parsed = urlparse(origin)
    return parsed.scheme == "http" and parsed.hostname in {"localhost", "127.0.0.1"}


def make_handler(app):
    class JarvisHandler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            return

        def _send_cors(self):
            origin = self.headers.get("Origin", "")
            if is_allowed_origin(origin):
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Vary", "Origin")
                self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
                self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")

        def _send_json(self, status, payload):
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self._send_cors()
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _read_json(self):
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                return None
            if length <= 0 or length > 65536:
                return None
            try:
                return json.loads(self.rfile.read(length).decode("utf-8"))
            except Exception:
                return None

        def do_OPTIONS(self):
            self.send_response(204)
            self._send_cors()
            self.end_headers()

        def do_GET(self):
            path = urlparse(self.path).path
            if path == "/health":
                return self._send_json(200, {
                    "ok": True,
                    "service": "jarvis-v0.2",
                    "gemini_configured": app.gemini_configured(),
                    "auth_configured": bool(app.access_token()),
                })
            if path == "/api/state":
                if not app.verify_bearer(self.headers.get("Authorization")):
                    return self._send_json(401, {"ok": False, "error": "unauthorized"})
                status, payload = app.handle_state()
                return self._send_json(status, payload)
            if path in {"/", "/jarvis", "/jarvis/", "/jarvis/index.html", "/jarvis/styles.css", "/jarvis/app.js"}:
                rel = "index.html" if path in {"/", "/jarvis", "/jarvis/"} else path.removeprefix("/jarvis/")
                target = (JARVIS_DIR / rel).resolve()
                if not target.is_relative_to(JARVIS_DIR.resolve()) or not target.is_file():
                    return self._send_json(404, {"ok": False, "error": "not_found"})
                ctype, _ = mimetypes.guess_type(str(target))
                raw = target.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", f"{ctype or 'application/octet-stream'}; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
            return self._send_json(404, {"ok": False, "error": "not_found"})

        def do_POST(self):
            path = urlparse(self.path).path
            body = self._read_json()
            if not isinstance(body, dict):
                return self._send_json(400, {"ok": False, "error": "invalid_json"})
            if path == "/api/login":
                status, payload = app.handle_login(body)
                return self._send_json(status, payload)
            if not app.verify_bearer(self.headers.get("Authorization")):
                return self._send_json(401, {"ok": False, "error": "unauthorized"})
            if path == "/api/ask":
                status, payload = app.handle_ask(body)
                return self._send_json(status, payload)
            if path == "/api/memory":
                status, payload = app.handle_memory_add(body)
                return self._send_json(status, payload)
            return self._send_json(404, {"ok": False, "error": "not_found"})

    return JarvisHandler


def run_server(host="0.0.0.0", port=None):
    port = int(port or os.environ.get("PORT", "8080"))
    app = JarvisApp()
    server = ThreadingHTTPServer((host, port), make_handler(app))
    server.serve_forever()


if __name__ == "__main__":
    run_server()
