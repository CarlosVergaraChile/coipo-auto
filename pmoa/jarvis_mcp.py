"""Authenticated MCP Streamable HTTP server, OAuth 2.1 (PKCE/DCR/CIMD), and durable worker relay for JARVIS."""

import base64
from datetime import datetime, timezone
import hashlib
import hmac
import html
import json
import os
from pathlib import Path
import secrets
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, quote, urlencode, urlparse, urlunparse
from urllib.request import ProxyHandler, Request, build_opener

from pmoa import agent_catalog
from pmoa import jarvis_mission
from pmoa import jarvis_opportunities
from pmoa import jarvis_sources

SUPPORTED_MCP_PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")
DEFAULT_RELAY_FILE = Path(__file__).resolve().parents[1] / "pmoa/state/jarvis_mcp_relay.json"
DEFAULT_RELAY_OBJECT = "jarvis-mcp-relay/state.json"
METADATA_TOKEN_URL = (
    "http://metadata.google.internal/computeMetadata/v1/"
    "instance/service-accounts/default/token"
)
DEFAULT_WORKER_ONLINE_TTL_S = 90.0
DEFAULT_GCS_READ_CACHE_S = 120.0
DEFAULT_HEARTBEAT_PERSIST_S = 1800.0
MAX_STORED_TASKS = 200
MAX_WAIT_SECONDS = 25.0
VOLATILE_CAPABILITY_KEYS = ("available_ram_mb", "memory_probe_ts")
WORK_CLASS_PRIORITY = {"business": 0, "ops": 1, "idle_improvement": 2}


def _stable_capabilities(capabilities):
    if not isinstance(capabilities, dict):
        return {}
    return {k: v for k, v in capabilities.items() if k not in VOLATILE_CAPABILITY_KEYS}


def utc_now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(text: str) -> bytes:
    pad = "=" * ((4 - len(text) % 4) % 4)
    return base64.urlsafe_b64decode((text + pad).encode("ascii"))


def _sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _sign_payload(secret: bytes, prefix: str, payload: dict) -> str:
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    body = _b64url_encode(raw)
    sig = hmac.new(secret, f"{prefix}.{body}".encode("utf-8"), hashlib.sha256).digest()
    return f"{prefix}.{body}.{_b64url_encode(sig)}"


def _verify_payload(secret: bytes, prefix: str, token: str):
    parts = (token or "").strip().split(".")
    if len(parts) != 3 or parts[0] != prefix:
        return None
    _, body, sig_b64 = parts
    expected = hmac.new(secret, f"{prefix}.{body}".encode("utf-8"), hashlib.sha256).digest()
    if not hmac.compare_digest(sig_b64, _b64url_encode(expected)):
        return None
    try:
        payload = json.loads(_b64url_decode(body).decode("utf-8"))
    except Exception:
        return None
    if not isinstance(payload, dict):
        return None
    exp = payload.get("exp")
    if isinstance(exp, (int, float)) and time.time() > float(exp):
        return None
    return payload


def _default_relay_state():
    return {
        "workers": {},
        "tasks": {},
        "oauth_clients": {},
        "used_codes": {},
        "telegram_updates": {},
        # Monotonic root counter of lease-expiry requeues (A2). Never pruned.
        "requeue_total": 0,
    }


def _normalize_relay_state(data):
    base = _default_relay_state()
    if isinstance(data, dict):
        for key in base:
            if key != "requeue_total" and isinstance(data.get(key), dict):
                base[key] = data[key]
        # Without this, the durable counter would be dropped on every read.
        try:
            base["requeue_total"] = max(0, int(data.get("requeue_total") or 0))
        except (TypeError, ValueError):
            base["requeue_total"] = 0
    return base


def _prune_relay_state(state, now_ts):
    used = state.get("used_codes", {})
    state["used_codes"] = {
        k: v for k, v in used.items()
        if isinstance(v, (int, float)) and float(v) > now_ts - 60.0
    }
    tg_updates = state.get("telegram_updates", {})
    if len(tg_updates) > 500:
        kept_tg = sorted(
            tg_updates.items(),
            key=lambda kv: float(kv[1]) if isinstance(kv[1], (int, float)) else 0.0,
            reverse=True,
        )[:500]
        state["telegram_updates"] = dict(kept_tg)
    tasks = state.get("tasks", {})
    if len(tasks) > MAX_STORED_TASKS:
        active = {
            tid: t for tid, t in tasks.items()
            if t.get("status") in ("queued", "running")
        }
        finished = sorted(
            ((tid, t) for tid, t in tasks.items() if tid not in active),
            key=lambda item: float(item[1].get("updated_at_ts") or 0.0),
            reverse=True,
        )
        kept = dict(active)
        for tid, t in finished[: max(0, MAX_STORED_TASKS - len(active))]:
            kept[tid] = t
        state["tasks"] = kept
    return state


class RelayStore:
    """Durable relay state using local JSON file or GCS JSON API (cost $0 Always Free)."""

    def __init__(
        self,
        *,
        env=None,
        relay_file=None,
        clock=time.time,
        opener=None,
    ):
        self.env = os.environ if env is None else env
        self.relay_file = Path(relay_file) if relay_file else DEFAULT_RELAY_FILE
        self.bucket = (self.env.get("JARVIS_RELAY_BUCKET") or "").strip() if not relay_file else ""
        self.object_name = (self.env.get("JARVIS_RELAY_OBJECT") or DEFAULT_RELAY_OBJECT).strip()
        self.clock = clock
        self._opener = opener or build_opener(ProxyHandler({}))
        self._lock = threading.RLock()
        self._cond = threading.Condition(self._lock)
        self._cache_state = None
        self._cache_generation = 0
        self._cache_fetched_ts = 0.0
        self._live_heartbeats = {}
        self._last_durable_heartbeat_ts = 0.0
        self._gcs_writes = 0
        self._gcs_writes_skipped = 0
        self._gcs_token = None
        self._gcs_token_exp = 0.0

    def stats(self):
        with self._lock:
            return {
                "gcs_writes": int(self._gcs_writes),
                "gcs_writes_skipped": int(self._gcs_writes_skipped),
            }

    def _merge_live_heartbeats(self, state):
        workers = state.setdefault("workers", {})
        for wid, live in self._live_heartbeats.items():
            cur = workers.get(wid) or {}
            if float(live.get("last_heartbeat_ts") or 0.0) >= float(cur.get("last_heartbeat_ts") or 0.0):
                workers[wid] = json.loads(json.dumps(live))
        return state

    def _record_live_heartbeats(self, state):
        for wid, w in state.get("workers", {}).items():
            if not isinstance(w, dict):
                continue
            prev = self._live_heartbeats.get(wid) or {}
            if float(w.get("last_heartbeat_ts") or 0.0) >= float(prev.get("last_heartbeat_ts") or 0.0):
                self._live_heartbeats[wid] = json.loads(json.dumps(w))

    def _get_gcs_token(self):
        now = float(self.clock())
        if self._gcs_token and now < self._gcs_token_exp - 60.0:
            return self._gcs_token
        req = Request(METADATA_TOKEN_URL, headers={"Metadata-Flavor": "Google"})
        with self._opener.open(req, timeout=5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        self._gcs_token = data["access_token"]
        self._gcs_token_exp = now + float(data.get("expires_in", 300))
        return self._gcs_token

    def _gcs_read(self):
        token = self._get_gcs_token()
        obj_q = quote(self.object_name, safe="")
        url = f"https://storage.googleapis.com/storage/v1/b/{self.bucket}/o/{obj_q}?alt=media"
        req = Request(url, headers={"Authorization": f"Bearer {token}"})
        try:
            with self._opener.open(req, timeout=10) as resp:
                gen = int(resp.headers.get("x-goog-generation") or 0)
                raw = resp.read().decode("utf-8")
            return _normalize_relay_state(json.loads(raw)), gen
        except HTTPError as exc:
            if exc.code == 404:
                return _default_relay_state(), 0
            raise

    def _gcs_write(self, state, generation):
        token = self._get_gcs_token()
        obj_q = quote(self.object_name, safe="")
        url = (
            f"https://storage.googleapis.com/upload/storage/v1/b/{self.bucket}/o"
            f"?uploadType=media&name={obj_q}&ifGenerationMatch={int(generation)}"
        )
        raw = json.dumps(state, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        req = Request(
            url,
            data=raw,
            method="POST",
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json; charset=utf-8",
            },
        )
        with self._opener.open(req, timeout=10) as resp:
            meta = json.loads(resp.read().decode("utf-8"))
        return int(meta.get("generation") or 0)

    def _local_read(self):
        if not self.relay_file.exists():
            return _default_relay_state(), 0
        try:
            data = json.loads(self.relay_file.read_text(encoding="utf-8"))
        except Exception:
            return _default_relay_state(), 0
        return _normalize_relay_state(data), 0

    def _local_write(self, state):
        self.relay_file.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.relay_file.with_name(f"{self.relay_file.name}.{secrets.token_hex(4)}.tmp")
        tmp.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(tmp, self.relay_file)

    def read(self, *, max_age=0.0):
        with self._lock:
            now = float(self.clock())
            if (
                max_age > 0.0
                and self._cache_state is not None
                and (now - self._cache_fetched_ts) < max_age
            ):
                return json.loads(json.dumps(self._merge_live_heartbeats(self._cache_state)))
            if self.bucket:
                state, gen = self._gcs_read()
                self._merge_live_heartbeats(state)
                self._cache_state = state
                self._cache_generation = gen
                self._cache_fetched_ts = now
                return json.loads(json.dumps(state))
            state, _ = self._local_read()
            self._merge_live_heartbeats(state)
            self._cache_state = state
            self._cache_fetched_ts = now
            return json.loads(json.dumps(state))

    def mutate(self, fn, *, persist=True):
        with self._lock:
            now = float(self.clock())
            if not self.bucket:
                state, _ = self._local_read()
                self._merge_live_heartbeats(state)
                result, changed = fn(state, now)
                self._record_live_heartbeats(state)
                if changed:
                    _prune_relay_state(state, now)
                    self._local_write(state)
                    self._cache_state = state
                    self._cache_fetched_ts = now
                    self._cond.notify_all()
                return result

            for attempt in range(4):
                now = float(self.clock())
                reused_cache = (
                    attempt == 0 and not persist and self._cache_state is not None
                    and 0 <= now - self._cache_fetched_ts < DEFAULT_GCS_READ_CACHE_S
                )
                if reused_cache:
                    state = json.loads(json.dumps(self._cache_state))
                    gen = self._cache_generation
                    fetched_ts = self._cache_fetched_ts
                else:
                    state, gen = self._gcs_read()
                    fetched_ts = now
                self._merge_live_heartbeats(state)
                # Only worker telemetry may be held in RAM. A claim, lease
                # renewal, requeue, result, or other durable change must never
                # be returned to the caller until its generation CAS succeeds.
                before = None if persist else json.dumps(
                    {k: v for k, v in state.items() if k != "workers"}, sort_keys=True)
                result, changed = fn(state, now)
                if not persist and changed and before != json.dumps(
                    {k: v for k, v in state.items() if k != "workers"}, sort_keys=True
                ):
                    # A task can become visible between the poll preview and
                    # this mutation. Re-evaluate against fresh durable state;
                    # do not return the speculative claim or its lease.
                    persist = True
                    continue
                if not changed:
                    self._cache_state = state
                    self._cache_generation = gen
                    self._cache_fetched_ts = fetched_ts
                    return result
                if not persist:
                    self._record_live_heartbeats(state)
                    self._cache_state = state
                    self._cache_generation = gen
                    # RAM activity is not a durable read; keep the original
                    # cache age, so a busy poll loop cannot hide another
                    # instance's newly queued tasks indefinitely.
                    self._cache_fetched_ts = fetched_ts
                    self._gcs_writes_skipped += 1
                    self._cond.notify_all()
                    return result
                _prune_relay_state(state, now)
                try:
                    new_gen = self._gcs_write(state, gen)
                    self._gcs_writes += 1
                    self._record_live_heartbeats(state)
                    self._cache_state = state
                    self._cache_fetched_ts = float(self.clock())
                    self._cache_generation = new_gen
                    self._cond.notify_all()
                    return result
                except Exception as exc:
                    # Never expose an uncommitted lease or heartbeat from a
                    # failed CAS/write. Force the next read to use durable state.
                    self._cache_state = None
                    self._cache_fetched_ts = 0.0
                    if isinstance(exc, HTTPError) and exc.code == 412 and attempt < 3:
                        continue
                    raise
            raise RuntimeError("relay_concurrency_conflict")

    def wait_for(self, predicate, timeout_seconds):
        deadline = float(self.clock()) + max(0.0, float(timeout_seconds))
        with self._lock:
            while True:
                state = self.read(max_age=3.0)
                val = predicate(state)
                if val is not None:
                    return val
                remaining = deadline - float(self.clock())
                if remaining <= 0:
                    return None
                self._cond.wait(timeout=min(remaining, 0.5))

    def should_persist_heartbeat(self, worker_existed, info_changed, now_ts):
        if not self.bucket or not worker_existed or info_changed:
            self._last_durable_heartbeat_ts = now_ts
            return True
        if (now_ts - self._last_durable_heartbeat_ts) >= DEFAULT_HEARTBEAT_PERSIST_S:
            self._last_durable_heartbeat_ts = now_ts
            return True
        return False


def _is_valid_redirect_uri(uri: str) -> bool:
    try:
        parsed = urlparse(uri)
    except Exception:
        return False
    if parsed.scheme == "https" and parsed.netloc:
        return True
    if parsed.scheme == "http" and parsed.hostname in {"localhost", "127.0.0.1"}:
        return True
    return False


def _append_query(uri: str, params: dict) -> str:
    parsed = urlparse(uri)
    query = dict(parse_qsl(parsed.query, keep_blank_values=True))
    query.update({k: v for k, v in params.items() if v is not None})
    return urlunparse(parsed._replace(query=urlencode(query)))


class OAuthProvider:
    """Self-contained OAuth 2.1 + PKCE S256 + RFC 7591 DCR + CIMD provider for JARVIS MCP."""

    def __init__(self, app, relay: RelayStore):
        self.app = app
        self.relay = relay
        self._cimd_cache = {}

    def public_base_url(self, headers=None):
        configured = (self.app.env.get("JARVIS_PUBLIC_URL") or "").strip().rstrip("/")
        if configured:
            return configured
        headers = headers or {}
        host = (headers.get("Host") or "").strip()
        if host:
            proto = (headers.get("X-Forwarded-Proto") or "").strip().lower()
            if not proto:
                proto = "http" if host.startswith(("127.0.0.1", "localhost")) else "https"
            return f"{proto}://{host}"
        return "https://jarvis-backend-3x2dlbf2pa-uc.a.run.app"

    def protected_resource_metadata(self, headers=None):
        base = self.public_base_url(headers)
        return 200, {
            "resource": f"{base}/mcp",
            "authorization_servers": [base],
            "bearer_methods_supported": ["header"],
            "scopes_supported": ["mcp:tools", "mcp:tasks", "mcp:memory"],
            "resource_name": "JARVIS COIPO MCP",
        }

    def authorization_server_metadata(self, headers=None):
        base = self.public_base_url(headers)
        return 200, {
            "issuer": base,
            "authorization_endpoint": f"{base}/oauth/authorize",
            "token_endpoint": f"{base}/oauth/token",
            "registration_endpoint": f"{base}/oauth/register",
            "response_types_supported": ["code"],
            "response_modes_supported": ["query"],
            "grant_types_supported": ["authorization_code", "refresh_token"],
            "code_challenge_methods_supported": ["S256"],
            "token_endpoint_auth_methods_supported": ["none", "client_secret_post"],
            "scopes_supported": ["mcp:tools", "mcp:tasks", "mcp:memory"],
            "client_id_metadata_document_supported": True,
        }

    def handle_register(self, body):
        if not isinstance(body, dict):
            return 400, {"error": "invalid_client_metadata", "error_description": "Expected JSON object"}
        redirects = body.get("redirect_uris")
        if not isinstance(redirects, list) or not redirects or not all(
            isinstance(u, str) and _is_valid_redirect_uri(u) for u in redirects
        ):
            return 400, {
                "error": "invalid_redirect_uri",
                "error_description": "redirect_uris must be a non-empty list of valid HTTPS or localhost URIs",
            }
        client_id = f"mcp_client_{secrets.token_hex(10)}"
        client_name = str(body.get("client_name") or "ChatGPT MCP Client")[:120]
        record = {
            "client_id": client_id,
            "client_name": client_name,
            "redirect_uris": redirects,
            "grant_types": body.get("grant_types") or ["authorization_code", "refresh_token"],
            "response_types": body.get("response_types") or ["code"],
            "token_endpoint_auth_method": "none",
            "client_id_issued_at": int(time.time()),
            "created_at_utc": utc_now(),
        }

        def save_client(state, _now):
            clients = state.setdefault("oauth_clients", {})
            if len(clients) >= 100:
                oldest = sorted(clients.items(), key=lambda kv: kv[1].get("client_id_issued_at", 0))
                for old_id, _ in oldest[:20]:
                    clients.pop(old_id, None)
            clients[client_id] = record
            return record, True

        self.relay.mutate(save_client, persist=True)
        return 201, record

    def _resolve_client(self, client_id: str, redirect_uri: str):
        if not client_id or not redirect_uri or not _is_valid_redirect_uri(redirect_uri):
            return None, "invalid_client_or_redirect"
        state = self.relay.read(max_age=10.0)
        client = state.get("oauth_clients", {}).get(client_id)
        if client:
            if redirect_uri in client.get("redirect_uris", []):
                return client, None
            return None, "unregistered_redirect_uri"

        # Support MCP Client ID Metadata Documents (CIMD: client_id is an https:// URL)
        parsed = urlparse(client_id)
        if parsed.scheme == "https" and parsed.netloc and parsed.path not in ("", "/"):
            doc = self._cimd_cache.get(client_id)
            if not doc:
                try:
                    req = Request(client_id, headers={"Accept": "application/json"})
                    with self.relay._opener.open(req, timeout=4) as resp:
                        doc = json.loads(resp.read(65536).decode("utf-8"))
                    if isinstance(doc, dict) and doc.get("client_id") == client_id:
                        self._cimd_cache[client_id] = doc
                    else:
                        doc = None
                except Exception:
                    doc = None
            if doc and isinstance(doc.get("redirect_uris"), list) and redirect_uri in doc["redirect_uris"]:
                return {"client_id": client_id, "client_name": str(doc.get("client_name") or parsed.hostname)}, None

        return None, "unknown_client_id"

    def _render_authorize_html(self, params, client_name, csrf_token, error_msg=None):
        err_html = (
            f'<p style="color:#b91c1c;background:#fee2e2;padding:10px;border-radius:6px;">'
            f'{html.escape(error_msg)}</p>'
            if error_msg else ""
        )
        redirect_host = urlparse(params["redirect_uri"]).netloc
        hidden_inputs = "\n".join(
            f'<input type="hidden" name="{html.escape(k)}" value="{html.escape(params.get(k, ""))}">'
            for k in ("client_id", "redirect_uri", "state", "code_challenge", "code_challenge_method", "scope", "resource")
        )
        return (
            "<!doctype html><html lang='es'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<title>Autorizar JARVIS MCP</title>"
            "<style>body{font-family:system-ui,sans-serif;background:#0f172a;color:#e2e8f0;margin:0;padding:24px;}"
            ".card{max-width:460px;margin:40px auto;background:#1e293b;padding:24px;border-radius:12px;"
            "border:1px solid #334155;}label{display:block;margin:12px 0 6px;font-weight:600;}"
            "input[type=password]{width:100%;box-sizing:border-box;padding:10px;border-radius:8px;"
            "border:1px solid #475569;background:#0f172a;color:#fff;}"
            "button{margin-top:16px;width:100%;padding:12px;border:0;border-radius:8px;"
            "background:#2563eb;color:#fff;font-weight:600;cursor:pointer;}"
            ".meta{font-size:13px;color:#94a3b8;line-height:1.45;}</style></head><body>"
            "<div class='card'><h2>Autorizar conexión directa a JARVIS</h2>"
            f"<p class='meta'>Aplicación: <strong>{html.escape(client_name)}</strong><br>"
            f"Destino OAuth: <code>{html.escape(redirect_host)}</code><br>"
            f"Permisos: <code>{html.escape(params.get('scope') or 'mcp:tools mcp:tasks mcp:memory')}</code></p>"
            f"{err_html}"
            "<form method='POST' action='/oauth/authorize'>"
            f"{hidden_inputs}"
            f"<input type='hidden' name='csrf_token' value='{html.escape(csrf_token)}'>"
            "<label for='passcode'>Clave de acceso JARVIS</label>"
            "<input id='passcode' name='passcode' type='password' required autofocus autocomplete='current-password'>"
            "<button type='submit'>Autorizar acceso MCP</button>"
            "</form></div></body></html>"
        )

    def handle_authorize_get(self, query_params):
        params = {k: str(v or "").strip() for k, v in query_params.items()}
        if params.get("response_type") != "code":
            return 400, "text/plain; charset=utf-8", "unsupported_response_type"
        if params.get("code_challenge_method", "S256") != "S256" or not params.get("code_challenge"):
            return 400, "text/plain; charset=utf-8", "pkce_s256_required"
        client, err = self._resolve_client(params.get("client_id", ""), params.get("redirect_uri", ""))
        if err:
            return 400, "text/plain; charset=utf-8", err
        csrf = _sign_payload(
            self.app.signing_secret,
            "csrf",
            {"exp": int(time.time()) + 600, "nonce": secrets.token_hex(8), "client_id": params["client_id"]},
        )
        body = self._render_authorize_html(params, client.get("client_name", params["client_id"]), csrf)
        return 200, "text/html; charset=utf-8", body

    def handle_authorize_post(self, form_params):
        params = {k: str(v or "").strip() for k, v in form_params.items()}
        client, err = self._resolve_client(params.get("client_id", ""), params.get("redirect_uri", ""))
        if err:
            return 400, "text/plain; charset=utf-8", {"body": err}
        csrf_data = _verify_payload(self.app.signing_secret, "csrf", params.get("csrf_token", ""))
        if not csrf_data or csrf_data.get("client_id") != params["client_id"]:
            return 400, "text/plain; charset=utf-8", {"body": "invalid_csrf_token"}
        if params.get("code_challenge_method", "S256") != "S256" or not params.get("code_challenge"):
            return 400, "text/plain; charset=utf-8", {"body": "pkce_s256_required"}

        master = self.app.access_token()
        passcode = params.get("passcode", "")
        if not master:
            return 503, "text/plain; charset=utf-8", {"body": "server_auth_not_configured"}
        if not passcode or not hmac.compare_digest(passcode, master):
            new_csrf = _sign_payload(
                self.app.signing_secret,
                "csrf",
                {"exp": int(time.time()) + 600, "nonce": secrets.token_hex(8), "client_id": params["client_id"]},
            )
            html_body = self._render_authorize_html(
                params,
                client.get("client_name", params["client_id"]),
                new_csrf,
                error_msg="Clave incorrecta. Verifica tu JARVIS_ACCESS_TOKEN.",
            )
            return 401, "text/html; charset=utf-8", {"body": html_body}

        code = _sign_payload(
            self.app.signing_secret,
            "mcp_code",
            {
                "exp": int(time.time()) + 300,
                "jti": secrets.token_hex(12),
                "client_id": params["client_id"],
                "redirect_uri": params["redirect_uri"],
                "code_challenge": params["code_challenge"],
                "scope": params.get("scope") or "mcp:tools mcp:tasks mcp:memory",
                "resource": params.get("resource") or "",
            },
        )
        location = _append_query(params["redirect_uri"], {"code": code, "state": params.get("state") or None})
        return 302, "text/plain; charset=utf-8", {"location": location, "body": ""}

    def handle_token(self, form_params):
        params = {k: str(v or "").strip() for k, v in form_params.items()}
        grant_type = params.get("grant_type")

        if grant_type == "authorization_code":
            code = params.get("code", "")
            code_verifier = params.get("code_verifier", "")
            client_id = params.get("client_id", "")
            redirect_uri = params.get("redirect_uri", "")
            payload = _verify_payload(self.app.signing_secret, "mcp_code", code)
            if not payload:
                return 400, {"error": "invalid_grant", "error_description": "Invalid or expired authorization code"}
            if client_id and payload.get("client_id") != client_id:
                return 400, {"error": "invalid_grant", "error_description": "client_id mismatch"}
            if redirect_uri and payload.get("redirect_uri") != redirect_uri:
                return 400, {"error": "invalid_grant", "error_description": "redirect_uri mismatch"}
            if not code_verifier or not (43 <= len(code_verifier) <= 128):
                return 400, {"error": "invalid_grant", "error_description": "Invalid code_verifier"}
            digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
            computed_challenge = _b64url_encode(digest)
            if not hmac.compare_digest(computed_challenge, payload.get("code_challenge", "")):
                return 400, {"error": "invalid_grant", "error_description": "PKCE verification failed"}

            jti = payload["jti"]
            exp = payload["exp"]

            def mark_used(state, _now):
                used = state.setdefault("used_codes", {})
                if jti in used:
                    return False, False
                used[jti] = exp
                return True, True

            if not self.relay.mutate(mark_used, persist=True):
                return 400, {"error": "invalid_grant", "error_description": "Authorization code already used"}

            return 200, self._issue_tokens(payload["client_id"], payload.get("scope", "mcp:tools mcp:tasks mcp:memory"))

        if grant_type == "refresh_token":
            rt = params.get("refresh_token", "")
            payload = _verify_payload(self.app.signing_secret, "mcp_rt", rt)
            if not payload:
                return 400, {"error": "invalid_grant", "error_description": "Invalid or expired refresh_token"}
            client_id = params.get("client_id", "")
            if client_id and payload.get("client_id") != client_id:
                return 400, {"error": "invalid_grant", "error_description": "client_id mismatch"}
            return 200, self._issue_tokens(payload["client_id"], payload.get("scope", "mcp:tools mcp:tasks mcp:memory"))

        return 400, {"error": "unsupported_grant_type"}

    def _issue_tokens(self, client_id, scope):
        now = int(time.time())
        access_ttl = 12 * 3600
        refresh_ttl = 30 * 24 * 3600
        access_token = _sign_payload(
            self.app.signing_secret,
            "mcp_at",
            {"exp": now + access_ttl, "sub": "carlos", "client_id": client_id, "scope": scope, "jti": secrets.token_hex(8)},
        )
        refresh_token = _sign_payload(
            self.app.signing_secret,
            "mcp_rt",
            {"exp": now + refresh_ttl, "sub": "carlos", "client_id": client_id, "scope": scope, "jti": secrets.token_hex(8)},
        )
        return {
            "access_token": access_token,
            "token_type": "Bearer",
            "expires_in": access_ttl,
            "refresh_token": refresh_token,
            "scope": scope,
        }


MCP_TOOLS = [
    {
        "name": "jarvis_status",
        "title": "Estado de JARVIS y Cola Directa",
        "description": "Obtiene el estado de JARVIS en Cloud Run, trabajadores conectados en Lenovo, resumen de tareas directas y memoria.",
        "annotations": {"readOnlyHint": True},
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "jarvis_list_workers",
        "title": "Listar Workers Locales Conectados",
        "description": "Lista los workers conectados por canal saliente desde el Lenovo, sus ejecutores disponibles (ollama, codex, gemini, claude, system_info, repo_readonly) y edad del heartbeat.",
        "annotations": {"readOnlyHint": True},
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "jarvis_dispatch_task",
        "title": "Ejecutar Encargo en Worker Lenovo",
        "description": (
            "Encola y opcionalmente espera el resultado de un encargo ejecutado directamente en el Lenovo por el worker saliente, "
            "sin pasar por Antigravity ni GitHub. Soporta agent='auto', 'system_info', 'ollama', 'codex', 'gemini', 'claude', 'repo_readonly'."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "agent": {
                    "type": "string",
                    "enum": list(agent_catalog.MCP_DISPATCH_AGENTS),
                    "default": "auto",
                    "description": "Ejecutor local en el Lenovo. 'system_info', 'ollama' y 'mission_ops' responden rápido.",
                },
                "prompt": {
                    "type": "string",
                    "description": "Instrucción o comando de solo lectura (para repo_readonly: git_status, git_log, capataz_status, branch_list).",
                },
                "working_dir": {
                    "type": "string",
                    "description": "Subruta o contexto opcional dentro del repositorio autorizado.",
                },
                "timeout_seconds": {
                    "type": "integer",
                    "minimum": 5,
                    "maximum": 240,
                    "default": 90,
                },
                "wait_seconds": {
                    "type": "number",
                    "minimum": 0,
                    "maximum": 25,
                    "default": 20,
                    "description": "Segundos a esperar respuesta sincrónica antes de devolver task_id.",
                },
                "dedup_key": {
                    "type": "string",
                    "description": "Clave opcional de idempotencia para evitar duplicar una tarea activa o en cola.",
                },
                "work_class": {
                    "type": "string",
                    "enum": ["business", "ops", "idle_improvement"],
                    "default": "ops",
                    "description": "Prioridad Lean de cola: business > ops > idle_improvement (solo capacidad ociosa).",
                },
                "max_attempts": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 3,
                    "default": 2,
                    "description": "Máximo de intentos antes de marcar lease_expired_max_attempts.",
                },
                "allowed_tools": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Lista opcional de herramientas autorizadas para ejecución con alcance mínimo (fail-closed).",
                },
                "context_checkpoint": {
                    "type": "object",
                    "description": "Checkpoint SHA-256 opcional validado y libre de secretos para relevo entre sesiones/proveedores.",
                },
            },
            "required": ["prompt"],
            "additionalProperties": False,
        },
    },
    {
        "name": "jarvis_get_task",
        "title": "Consultar Tarea de Worker",
        "description": "Consulta el estado, salida, error y SHA-256 de una tarea previamente despachada con jarvis_dispatch_task.",
        "annotations": {"readOnlyHint": True},
        "inputSchema": {
            "type": "object",
            "properties": {
                "task_id": {"type": "string", "description": "Identificador de la tarea (p. ej. TASK-...)"},
            },
            "required": ["task_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "jarvis_list_tasks",
        "title": "Listar Tareas Recientes",
        "description": "Lista las tareas directas despachadas entre ChatGPT/MCP, JARVIS y el worker del Lenovo.",
        "annotations": {"readOnlyHint": True},
        "inputSchema": {
            "type": "object",
            "properties": {
                "status": {
                    "type": "string",
                    "enum": ["all", "queued", "running", "completed", "failed"],
                    "default": "all",
                },
                "limit": {"type": "integer", "minimum": 1, "maximum": 50, "default": 15},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "jarvis_memory_read",
        "title": "Leer Memoria Persistente de JARVIS",
        "description": "Lee las reglas permanentes y hechos verificados guardados en JARVIS.",
        "annotations": {"readOnlyHint": True},
        "inputSchema": {
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 30},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "jarvis_memory_add",
        "title": "Guardar Hecho o Regla en JARVIS",
        "description": "Agrega un hecho o regla permanente en la memoria de JARVIS.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Texto concreto a memorizar (máx. 1000 caracteres)."},
                "kind": {"type": "string", "enum": ["fact", "rule"], "default": "fact"},
                "category": {"type": "string", "default": "mcp"},
            },
            "required": ["text"],
            "additionalProperties": False,
        },
    },
    {
        "name": "search",
        "title": "Buscar en Tareas, Workers y Memoria",
        "description": "Búsqueda compatible con ChatGPT Connectors sobre tareas directas, workers Lenovo y memoria JARVIS.",
        "annotations": {"readOnlyHint": True},
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Términos a buscar."},
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "fetch",
        "title": "Obtener Registro por ID",
        "description": "Recupera el contenido completo de un recurso devuelto por search (task:..., worker:..., memory:...).",
        "annotations": {"readOnlyHint": True},
        "inputSchema": {
            "type": "object",
            "properties": {
                "id": {"type": "string", "description": "Identificador devuelto por search."},
            },
            "required": ["id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "jarvis_mission_status",
        "title": "Estado de Misión JARVIS (Oportunidades, Productos y Kaizen)",
        "description": "Resume oportunidades calificadas, paquetes de producto P3 verificados y elegibilidad/último ciclo de automejora DMAIC.",
        "annotations": {"readOnlyHint": True},
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "jarvis_opportunities_list",
        "title": "Listar Oportunidades Calificadas",
        "description": "Lista oportunidades detectadas por JARVIS ordenadas por puntaje determinista (excluyendo MOP, Carlos Solar y PII).",
        "annotations": {"readOnlyHint": True},
        "inputSchema": {
            "type": "object",
            "properties": {
                "priority_tier": {"type": "string", "enum": ["priority_1", "priority_2", "new"]},
                "product": {"type": "string"},
                "status": {"type": "string"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 50, "default": 15},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "jarvis_mission_run",
        "title": "Ejecutar Acción de Misión JARVIS en Lenovo",
        "description": (
            "Despacha al worker Lenovo un comando validado de misión (scan_opportunities, "
            "build_product:<opp_id>, kaizen_tick, mission_tick) con prioridad automática business > idle_improvement."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "command": {
                    "type": "string",
                    "description": "Comando mission_ops válido (p.ej. scan_opportunities, build_product:opp-hec-healtheye-qxflow, kaizen_tick, mission_tick).",
                },
                "wait_seconds": {"type": "number", "minimum": 0, "maximum": 25, "default": 20},
                "timeout_seconds": {"type": "integer", "minimum": 5, "maximum": 240, "default": 120},
                "dedup_key": {"type": "string"},
            },
            "required": ["command"],
            "additionalProperties": False,
        },
    },
    {
        "name": "jarvis_route_context",
        "title": "Planificar Enrutamiento Dinámico y Relevo de Contexto",
        "description": (
            "Evalúa en modo solo lectura el selector dinámico de proveedores/herramientas mínimas, "
            "regla de rollover al 70% y sobre de relevo verificable (fresh_session o manual_handoff) "
            "sobre los workers online actuales, sin mutar permisos ni generar gasto."
        ),
        "annotations": {"readOnlyHint": True},
        "inputSchema": {
            "type": "object",
            "properties": {
                "task_class": {
                    "type": "string",
                    "enum": ["analysis", "code", "research", "document", "audit", "repo_inspect", "ops"],
                },
                "authorized_tools": {
                    "type": "array",
                    "items": {"type": "string"},
                    "default": [],
                },
                "switches": {
                    "type": "object",
                    "default": {},
                },
                "used_tokens": {"type": ["integer", "null"]},
                "limit_tokens": {"type": ["integer", "null"]},
                "boundary": {"type": "boolean", "default": False},
                "context_failure": {"type": "boolean", "default": False},
                "checkpoint_state": {"type": "object"},
                "target_provider": {"type": "string"},
            },
            "required": ["task_class"],
            "additionalProperties": False,
        },
    },
]


class McpGateway:
    """Implements authenticated MCP Streamable HTTP + Worker Relay over JarvisApp."""

    def __init__(
        self,
        app,
        *,
        relay_file=None,
        clock=time.time,
        mission_repo_root=None,
        opportunities_file=None,
        deliverables_root=None,
        kaizen_history_file=None,
    ):
        self.app = app
        self.clock = clock
        self.relay = RelayStore(env=app.env, relay_file=relay_file, clock=clock)
        self.oauth = OAuthProvider(app, self.relay)
        self._relay_refresh_lock = threading.Lock()
        self._relay_refresh_seen = {}
        self.mission_repo_root = Path(mission_repo_root) if mission_repo_root else jarvis_opportunities.DEFAULT_REPO_ROOT
        self.mission_controller = jarvis_mission.MissionController(
            self.mission_repo_root,
            opportunities_file=opportunities_file,
            deliverables_root=deliverables_root,
            kaizen_history_file=kaizen_history_file,
        )

    def worker_token(self):
        return (self.app.env.get("JARVIS_WORKER_TOKEN") or "").strip()

    def mcp_static_token(self):
        return (self.app.env.get("JARVIS_MCP_TOKEN") or "").strip()

    def verify_worker_bearer(self, header_value):
        if not header_value or not header_value.startswith("Bearer "):
            return False
        token = header_value[7:].strip()
        expected = self.worker_token()
        return bool(expected and token and hmac.compare_digest(token, expected))

    def verify_mcp_bearer(self, header_value):
        if not header_value or not header_value.startswith("Bearer "):
            return False
        token = header_value[7:].strip()
        if not token:
            return False
        # Strictly reject worker least-privilege credential on MCP endpoints.
        worker_tok = self.worker_token()
        if worker_tok and hmac.compare_digest(token, worker_tok):
            return False
        if _verify_payload(self.app.signing_secret, "mcp_at", token) is not None:
            return True
        dedicated = self.mcp_static_token()
        if dedicated and hmac.compare_digest(token, dedicated):
            return True
        return self.app.verify_bearer(header_value)

    def www_authenticate_header(self, headers=None):
        base = self.oauth.public_base_url(headers)
        return f'Bearer resource_metadata="{base}/.well-known/oauth-protected-resource"'

    # ---- Worker relay endpoints (/api/worker/*) ----

    def _enrich_worker(self, w, now_ts):
        age = max(0, int(now_ts - float(w.get("last_heartbeat_ts") or 0.0)))
        online = age <= DEFAULT_WORKER_ONLINE_TTL_S
        return {
            **w,
            "heartbeat_age_seconds": age,
            "online": online,
            "effective_status": (w.get("status") or "idle") if online else "offline",
        }

    def handle_worker_heartbeat(self, body):
        if not isinstance(body, dict):
            return 400, {"ok": False, "error": "invalid_json"}
        worker_id = str(body.get("worker_id") or "").strip()[:80]
        if not worker_id:
            return 400, {"ok": False, "error": "missing_worker_id"}
        executors = [str(e).strip() for e in (body.get("executors") or []) if str(e).strip()]
        host = str(body.get("host") or "unknown")[:80]
        status = str(body.get("status") or "idle")[:40]
        capabilities = body.get("capabilities") if isinstance(body.get("capabilities"), dict) else {}

        info_holder = {"persist": True}
        slot_index = capabilities.get("slot_index")
        parent_worker_id = capabilities.get("parent_worker_id")

        def check_and_update(state, now_ts):
            workers = state.setdefault("workers", {})
            worker_rec = {
                "worker_id": worker_id,
                "host": host,
                "executors": executors,
                "capabilities": capabilities,
                "status": status,
                "outbound_only": True,
                "listening_ports": 0,
                "last_heartbeat_ts": now_ts,
                "last_heartbeat_utc": utc_now(),
            }
            if slot_index is not None:
                worker_rec["slot_index"] = slot_index
            if parent_worker_id:
                worker_rec["parent_worker_id"] = parent_worker_id
            workers[worker_id] = worker_rec
            if status.startswith("running:"):
                active_tid = status.split(":", 1)[1].strip()
                t = state.get("tasks", {}).get(active_tid)
                if t and t.get("status") == "running" and t.get("worker_id") == worker_id:
                    # Do not trigger a durable task write when the lease
                    # already covers this keepalive's requested window.
                    if now_ts + 90.0 > float(t.get("leased_until_ts") or 0.0):
                        t["leased_until_ts"] = now_ts + 90.0
                        t["updated_at_ts"] = now_ts
                        t["updated_at_utc"] = utc_now()
            queued = sum(1 for t in state.get("tasks", {}).values() if t.get("status") == "queued")
            return {"ok": True, "queued_count": queued, "server_time_utc": utc_now()}, True

        # Fast-path: write-through only when stable metadata changes or every DEFAULT_HEARTBEAT_PERSIST_S
        state_preview = self.relay.read(max_age=DEFAULT_GCS_READ_CACHE_S)
        prev = state_preview.get("workers", {}).get(worker_id)
        now_preview = float(self.clock())
        info_changed = (
            prev is None
            or prev.get("executors") != executors
            or prev.get("host") != host
            or prev.get("status") != status
            or _stable_capabilities(prev.get("capabilities")) != _stable_capabilities(capabilities)
        )
        should_persist = self.relay.should_persist_heartbeat(prev is not None, info_changed, now_preview)
        res = self.relay.mutate(check_and_update, persist=should_persist)
        return 200, res

    def handle_worker_poll(self, body):
        if not isinstance(body, dict):
            return 400, {"ok": False, "error": "invalid_json"}
        worker_id = str(body.get("worker_id") or "").strip()[:80]
        if not worker_id:
            return 400, {"ok": False, "error": "missing_worker_id"}
        executors = [str(e).strip() for e in (body.get("executors") or []) if str(e).strip()]
        host = str(body.get("host") or "unknown")[:80]
        capabilities = body.get("capabilities") if isinstance(body.get("capabilities"), dict) else {}

        def _is_idle_ram_blocked():
            if capabilities.get("memory_guard_active"):
                return True
            avail_ram = capabilities.get("available_ram_mb")
            min_ram = capabilities.get("min_free_ram_mb")
            return (
                isinstance(avail_ram, (int, float))
                and isinstance(min_ram, (int, float))
                and float(avail_ram) < float(min_ram)
            )

        # A signed successor receipt from the just-completed parent may
        # bypass a stale queue on another instance exactly once per instance.
        # Ordinary worker polling retains the existing cache and cadence.
        refresh = self.relay.bucket and self._consume_relay_refresh_receipt(
            worker_id, body.get("relay_refresh_receipt"))
        cached = self.relay.read(max_age=0.0 if refresh else DEFAULT_GCS_READ_CACHE_S)
        now_ts = float(self.clock())
        tasks_map = cached.get("tasks", {})
        cached_idle_running = any(
            t.get("status") == "running" and (t.get("work_class") or "ops") == "idle_improvement"
            for t in tasks_map.values()
        )
        cached_prio_queued = any(
            t.get("status") == "queued"
            and (t.get("work_class") or "ops") in ("business", "ops")
            and (t.get("agent") == "auto" or t.get("agent") in executors)
            for t in tasks_map.values()
        )
        cached_ram_blocked = _is_idle_ram_blocked()
        has_claimable = any(
            (
                t.get("status") == "running"
                and float(t.get("leased_until_ts") or 0.0) < now_ts
            )
            or (
                t.get("status") == "queued"
                and (t.get("agent") == "auto" or t.get("agent") in executors)
                and (
                    (t.get("work_class") or "ops") != "idle_improvement"
                    or (not cached_prio_queued and not cached_idle_running and not cached_ram_blocked)
                )
            )
            for t in tasks_map.values()
        )
        prev_w = cached.get("workers", {}).get(worker_id)
        info_changed = (
            prev_w is None
            or prev_w.get("executors") != executors
            or prev_w.get("host") != host
            or _stable_capabilities(prev_w.get("capabilities")) != _stable_capabilities(capabilities)
        )
        persist_hb = has_claimable or self.relay.should_persist_heartbeat(
            prev_w is not None, info_changed, now_ts
        )

        requeued_now = []

        def claim_fn(state, now):
            workers = state.setdefault("workers", {})
            worker_rec = {
                "worker_id": worker_id,
                "host": host,
                "executors": executors,
                "capabilities": capabilities,
                "status": "idle",
                "outbound_only": True,
                "listening_ports": 0,
                "last_heartbeat_ts": now,
                "last_heartbeat_utc": utc_now(),
            }
            if capabilities.get("slot_index") is not None:
                worker_rec["slot_index"] = capabilities.get("slot_index")
            if capabilities.get("parent_worker_id"):
                worker_rec["parent_worker_id"] = capabilities.get("parent_worker_id")
            workers[worker_id] = worker_rec
            tasks = state.setdefault("tasks", {})
            requeued_now.clear()
            # Requeue expired leases up to max_attempts; fail poison-pill tasks deterministically.
            for t in tasks.values():
                if t.get("status") == "running" and float(t.get("leased_until_ts") or 0.0) < now:
                    attempts = int(t.get("attempt") or 1)
                    max_attempts = int(t.get("max_attempts") or 2)
                    prev_worker_id = t.get("worker_id")
                    prev_lease_id = t.get("lease_id")
                    # Keep the expired owner attributable after the lease fields are cleared.
                    t["last_expired_worker_id"] = prev_worker_id
                    t["last_expired_lease_id"] = prev_lease_id
                    t["lease_id"] = None
                    t["worker_id"] = None
                    t["leased_until_ts"] = None
                    t["updated_at_ts"] = now
                    t["updated_at_utc"] = utc_now()
                    if attempts < max_attempts:
                        t["status"] = "queued"
                        t["requeue_count"] = int(t.get("requeue_count") or 0) + 1
                        t["last_requeue_reason"] = "lease_expired"
                        # Durable monotonic counter at the state root: never derived from
                        # live task records, so pruning or task deletion cannot lower it.
                        state["requeue_total"] = int(state.get("requeue_total") or 0) + 1
                        requeued_now.append({
                            "task_id": str(t.get("task_id") or ""),
                            "previous_worker_id": prev_worker_id,
                            "previous_lease_id": prev_lease_id,
                            "attempt": attempts,
                        })
                    else:
                        t["status"] = "failed"
                        t["error"] = "lease_expired_max_attempts"
                        t["completed_at_ts"] = now
                        t["completed_at_utc"] = utc_now()

            # Enforce strict single-lease exclusivity per worker/slot ID
            active_for_slot = next(
                (
                    t for t in tasks.values()
                    if t.get("status") == "running" and t.get("worker_id") == worker_id
                ),
                None,
            )
            if active_for_slot is not None:
                workers[worker_id]["status"] = f"running:{active_for_slot['task_id']}"
                return {"ok": True, "task": None, "reason": "slot_busy", "server_time_utc": utc_now()}, True

            has_priority_queued = any(
                t.get("status") == "queued"
                and (t.get("work_class") or "ops") in ("business", "ops")
                and (t.get("agent") == "auto" or t.get("agent") in executors)
                for t in tasks.values()
            )
            idle_improvement_running = any(
                t.get("status") == "running" and (t.get("work_class") or "ops") == "idle_improvement"
                for t in tasks.values()
            )
            ram_blocked_for_idle = _is_idle_ram_blocked()

            eligible = []
            for t in tasks.values():
                if t.get("status") != "queued":
                    continue
                if not (t.get("agent") == "auto" or t.get("agent") in executors):
                    continue
                # A bounded relay may only be claimed on the isolated store by
                # a currently eligible, zero-cost local executor. Seed-time
                # eligibility alone is insufficient if capabilities changed.
                from pmoa.jarvis_relay_pilot import is_relay_managed_task
                if is_relay_managed_task(t):
                    from pmoa import jarvis_context_routing
                    agent = t.get("agent")
                    if self.relay.bucket or agent not in ("ollama", "repo_readonly"):
                        continue
                    profiles = jarvis_context_routing.profiles_from_workers(
                        {"workers": [worker_rec]}, now_ts=now)
                    task_class = "repo_inspect" if agent == "repo_readonly" else "analysis"
                    selected = jarvis_context_routing.select(
                        task_class, [p for p in profiles if p["id"] == agent],
                        t.get("allowed_tools") or (),
                    )
                    if selected is None:
                        continue
                wc = t.get("work_class") or "ops"
                if wc == "idle_improvement" and (
                    has_priority_queued or idle_improvement_running or ram_blocked_for_idle
                ):
                    continue
                eligible.append(t)

            candidates = sorted(
                eligible,
                key=lambda item: (
                    WORK_CLASS_PRIORITY.get(item.get("work_class") or "ops", 1),
                    float(item.get("created_at_ts") or 0.0),
                ),
            )
            if not candidates:
                return {"ok": True, "task": None, "server_time_utc": utc_now()}, True

            chosen = candidates[0]
            lease_id = f"lease_{secrets.token_hex(8)}"
            ttl = max(int(chosen.get("timeout_seconds") or 90) + 30, 120)
            chosen["status"] = "running"
            chosen["worker_id"] = worker_id
            chosen["lease_id"] = lease_id
            chosen["leased_until_ts"] = now + ttl
            chosen["attempt"] = int(chosen.get("attempt") or 0) + 1
            chosen["queue_wait_seconds"] = round(max(0.0, now - float(chosen.get("created_at_ts") or now)), 3)
            chosen["started_at_ts"] = now
            chosen["started_at_utc"] = utc_now()
            chosen["updated_at_ts"] = now
            chosen["updated_at_utc"] = utc_now()
            workers[worker_id]["status"] = f"running:{chosen['task_id']}"
            return {"ok": True, "task": dict(chosen), "server_time_utc": utc_now()}, True

        res = self.relay.mutate(claim_fn, persist=persist_hb or has_claimable)
        if requeued_now:
            # Additive, informational only: task selection and claim semantics are unchanged.
            res["requeued"] = [dict(item) for item in requeued_now]
        # RelayStore promotes any task mutation to generation-fenced durable
        # persistence before returning; no follow-up no-op write is needed.
        return 200, res

    def _consume_relay_refresh_receipt(self, worker_id, token):
        if not isinstance(token, str) or not token or len(token) > 1024:
            return False
        details = _verify_payload(self.app.signing_secret, "relay_refresh", token)
        now = time.time()
        if not details or details.get("worker_id") != worker_id or not details.get("successor"):
            return False
        exp = details.get("exp")
        if not isinstance(exp, (int, float)) or isinstance(exp, bool) or not now < exp <= now + 30.0:
            return False
        key = _sha256_hex(token)
        with self._relay_refresh_lock:
            self._relay_refresh_seen = {k: until for k, until in self._relay_refresh_seen.items() if until > now}
            if key in self._relay_refresh_seen or len(self._relay_refresh_seen) >= 256:
                return False
            self._relay_refresh_seen[key] = exp
            return True

    def handle_worker_result(self, body):
        if not isinstance(body, dict):
            return 400, {"ok": False, "error": "invalid_json"}
        worker_id = str(body.get("worker_id") or "").strip()
        task_id = str(body.get("task_id") or "").strip()
        lease_id = str(body.get("lease_id") or "").strip()
        status = str(body.get("status") or "").strip().lower()
        if not worker_id or not task_id or status not in ("completed", "failed"):
            return 400, {"ok": False, "error": "invalid_worker_result_payload"}

        def complete_fn(state, now):
            task = state.get("tasks", {}).get(task_id)
            if not task:
                return (404, {"ok": False, "error": "task_not_found"}), False
            if task.get("status") not in ("running", "queued"):
                return (409, {"ok": False, "error": "task_already_finished"}), False
            if task.get("worker_id") and task.get("worker_id") != worker_id:
                return (409, {"ok": False, "error": "worker_mismatch"}), False
            if task.get("lease_id") and lease_id and task.get("lease_id") != lease_id:
                return (409, {"ok": False, "error": "lease_mismatch"}), False

            from pmoa.jarvis_relay_pilot import (
                is_relay_managed_task,
                valid_relay_lease,
                enqueue_successor,
            )
            if is_relay_managed_task(task) and not valid_relay_lease(task, worker_id, lease_id, now):
                return (409, {"ok": False, "error": "invalid_relay_lease"}), False

            output_text = str(body.get("output") or "")
            stderr_text = str(body.get("stderr") or "")
            error_text = str(body.get("error") or "") if body.get("error") else None
            digest = body.get("result_sha256") or _sha256_hex(
                json.dumps({"task_id": task_id, "status": status, "output": output_text}, sort_keys=True)
            )
            task["status"] = status
            task["worker_id"] = worker_id
            task["executor_used"] = str(body.get("executor_used") or task.get("agent") or "auto")
            task["exit_code"] = body.get("exit_code")
            task["output"] = output_text[:32000]
            task["stderr"] = stderr_text[:4000]
            task["error"] = error_text
            task["metadata"] = body.get("metadata") if isinstance(body.get("metadata"), dict) else {}
            task["result_sha256"] = digest
            task["elapsed_seconds"] = round(
                max(0.0, now - float(task.get("started_at_ts") or task.get("created_at_ts") or now)), 3
            )
            task["completed_at_ts"] = now
            task["completed_at_utc"] = utc_now()
            task["updated_at_ts"] = now
            task["updated_at_utc"] = utc_now()
            if worker_id in state.get("workers", {}):
                state["workers"][worker_id]["status"] = "idle"
                state["workers"][worker_id]["last_heartbeat_ts"] = now
                state["workers"][worker_id]["last_heartbeat_utc"] = utc_now()
            successor = enqueue_successor(state, task, now)
            resp_payload = {
                "ok": True,
                "task_id": task_id,
                "status": status,
                "result_sha256": digest,
                "successor_task_id": successor,
            }
            if successor and successor in state.get("tasks", {}):
                succ_task = state["tasks"][successor]
                resp_payload["successor_session_mode"] = succ_task.get("session_mode")
                resp_payload["relay_refresh_receipt"] = _sign_payload(
                    self.app.signing_secret, "relay_refresh", {
                        "worker_id": worker_id, "successor": successor,
                        "exp": time.time() + 30.0,
                    },
                )
                succ_cp = succ_task.get("context_checkpoint")
                if isinstance(succ_cp, dict):
                    resp_payload["successor_checkpoint_sha256"] = succ_cp.get("sha256")
            return (200, resp_payload), True

        code, payload = self.relay.mutate(complete_fn, persist=True)
        return code, payload

    def seed_isolated_relay_pilot(
        self,
        *,
        authorized=False,
        task_id="RELAY-PILOT-001",
        task_class="analysis",
        authorized_tools=(),
        provider_switches=None,
        goal=None,
        require_live_provider=True,
        mode="ollama_chain",
    ):
        """Server-side isolated seed gate; blocked on GCS-backed production relay."""
        if authorized is not True:
            raise ValueError("pilot_authorization_required")
        if self.relay.bucket:
            raise ValueError("isolated_pilot_blocked_on_gcs_relay")
        if require_live_provider is not True:
            raise ValueError("live_provider_required")
        if mode not in ("ollama_chain", "cross_provider"):
            raise ValueError(f"unsupported_pilot_mode: {mode}")

        from pmoa import jarvis_context_routing, jarvis_relay_pilot

        def seed_fn(state, now):
            profiles = jarvis_context_routing.profiles_from_workers(
                state.get("workers") or {}, now_ts=now
            )
            ollama_selected = jarvis_context_routing.select(
                "analysis", [p for p in profiles if p["id"] == "ollama"], (),
                switches=provider_switches)
            if not ollama_selected:
                return (None, None), False
            if mode == "cross_provider":
                repo_selected = jarvis_context_routing.select(
                    "repo_inspect", [p for p in profiles if p["id"] == "repo_readonly"],
                    ("repo_read",), switches=provider_switches)
                if not repo_selected:
                    return (None, None), False
            tid = jarvis_relay_pilot.seed_pilot(
                state,
                now,
                authorized=True,
                local_executor_verified=True,
                task_id=task_id,
                task_class=task_class,
                authorized_tools=authorized_tools,
                provider_switches=provider_switches,
                goal=goal,
                require_live_provider=require_live_provider,
                mode=mode,
            )
            return (tid, dict(state["tasks"][tid])), True

        tid, task_dict = self.relay.mutate(seed_fn, persist=True)
        if not tid:
            raise RuntimeError("no_verified_idle_ollama_worker" if mode == "ollama_chain" else "no_verified_idle_cross_provider_worker")
        return tid, task_dict

    # ---- MCP JSON-RPC 2.0 (/mcp) ----

    def _tool_result(self, data, *, is_error=False):
        return {
            "content": [
                {
                    "type": "text",
                    "text": json.dumps(data, indent=2, ensure_ascii=False),
                }
            ],
            "structuredContent": data,
            "isError": is_error,
        }

    def _call_tool(self, name, args):
        args = args if isinstance(args, dict) else {}
        now_ts = float(self.clock())

        if name == "jarvis_status":
            state = self.relay.read(max_age=2.0)
            workers = [self._enrich_worker(w, now_ts) for w in state.get("workers", {}).values()]
            tasks = list(state.get("tasks", {}).values())
            _, mem_data = self.app.handle_memory_list()
            waits = [
                float(t["queue_wait_seconds"])
                for t in tasks
                if isinstance(t.get("queue_wait_seconds"), (int, float))
            ]
            relay_stats = self.relay.stats()
            by_work_class = {
                wc: sum(1 for t in tasks if (t.get("work_class") or "ops") == wc)
                for wc in ("business", "ops", "idle_improvement")
            }
            return self._tool_result({
                "ok": True,
                "service": "jarvis-coipo-mcp",
                "cloud_run_url": self.oauth.public_base_url(),
                "outbound_only_workers_online": sum(1 for w in workers if w["online"]),
                "workers_total": len(workers),
                "tasks": {
                    "queued": sum(1 for t in tasks if t.get("status") == "queued"),
                    "running": sum(1 for t in tasks if t.get("status") == "running"),
                    "completed": sum(1 for t in tasks if t.get("status") == "completed"),
                    "failed": sum(1 for t in tasks if t.get("status") == "failed"),
                },
                "flow_metrics": {
                    # None = no observation yet; never coerced to 0.
                    "avg_queue_wait_seconds": round(sum(waits) / len(waits), 3) if waits else None,
                    "requeued_tasks": sum(1 for t in tasks if int(t.get("requeue_count") or 0) > 0),
                    "requeued_total": int(state.get("requeue_total") or 0),
                    "by_work_class": by_work_class,
                    "gcs_writes": relay_stats["gcs_writes"],
                    "gcs_writes_skipped": relay_stats["gcs_writes_skipped"],
                },
                "memory_facts_count": len(mem_data.get("facts", [])),
                "permanent_rules_count": len(mem_data.get("permanent_rules", [])),
                "capabilities": jarvis_sources.capabilities(self.app.env),
                "server_time_utc": utc_now(),
            })

        if name == "jarvis_list_workers":
            state = self.relay.read(max_age=2.0)
            workers = [self._enrich_worker(w, now_ts) for w in state.get("workers", {}).values()]
            workers.sort(key=lambda w: (not w["online"], w.get("worker_id", "")))
            return self._tool_result({"ok": True, "workers": workers, "server_time_utc": utc_now()})

        if name == "jarvis_dispatch_task":
            prompt = str(args.get("prompt") or "").strip()
            if not prompt:
                return self._tool_result({"ok": False, "error": "empty_prompt"}, is_error=True)
            agent = str(args.get("agent") or "auto").strip()
            valid_agents = set(agent_catalog.MCP_DISPATCH_AGENTS)
            if agent not in valid_agents:
                return self._tool_result({"ok": False, "error": f"unsupported_agent: {agent}"}, is_error=True)
            work_class = str(args.get("work_class") or "ops").strip().lower()
            if work_class not in WORK_CLASS_PRIORITY:
                return self._tool_result({"ok": False, "error": f"unsupported_work_class: {work_class}"}, is_error=True)
            try:
                max_attempts = max(1, min(3, int(args.get("max_attempts") if args.get("max_attempts") is not None else 2)))
            except (TypeError, ValueError):
                max_attempts = 2
            timeout_s = max(5, min(240, int(args.get("timeout_seconds") or 90)))
            wait_s = max(0.0, min(MAX_WAIT_SECONDS, float(args.get("wait_seconds") if args.get("wait_seconds") is not None else 20.0)))
            working_dir = str(args.get("working_dir") or "").strip()
            dedup_key = str(args.get("dedup_key") or "").strip()[:120]
            allowed_tools = args.get("allowed_tools")
            if allowed_tools is not None:
                if not isinstance(allowed_tools, list) or not all(isinstance(x, str) for x in allowed_tools):
                    return self._tool_result({"ok": False, "error": "invalid_allowed_tools"}, is_error=True)
                allowed_tools = [x.strip() for x in allowed_tools if x.strip()][:20]
            context_cp = args.get("context_checkpoint")
            if context_cp is not None:
                from pmoa import jarvis_context_routing

                try:
                    jarvis_context_routing.verify_checkpoint(context_cp)
                except ValueError as exc:
                    return self._tool_result({"ok": False, "error": str(exc)}, is_error=True)
            task_id = f"TASK-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}-{secrets.token_hex(3)}"

            def enqueue_fn(state, now):
                if dedup_key:
                    existing = next(
                        (
                            t for t in state.get("tasks", {}).values()
                            if t.get("dedup_key") == dedup_key and t.get("status") in ("queued", "running")
                        ),
                        None,
                    )
                    if existing is not None:
                        return {"task": dict(existing), "deduplicated": True}, False
                task = {
                    "task_id": task_id,
                    "source": "chatgpt-mcp",
                    "agent": agent,
                    "work_class": work_class,
                    "prompt": prompt[:12000],
                    "working_dir": working_dir[:200],
                    "dedup_key": dedup_key or None,
                    "timeout_seconds": timeout_s,
                    "attempt": 0,
                    "max_attempts": max_attempts,
                    "requeue_count": 0,
                    "queue_wait_seconds": None,
                    "status": "queued",
                    "worker_id": None,
                    "lease_id": None,
                    "leased_until_ts": None,
                    "output": None,
                    "stderr": None,
                    "error": None,
                    "result_sha256": None,
                    "created_at_ts": now,
                    "created_at_utc": utc_now(),
                    "updated_at_ts": now,
                    "updated_at_utc": utc_now(),
                }
                if allowed_tools is not None:
                    task["allowed_tools"] = list(allowed_tools)
                if context_cp is not None:
                    task["context_checkpoint"] = dict(context_cp)
                state.setdefault("tasks", {})[task_id] = task
                return {"task": dict(task), "deduplicated": False}, True

            enqueued = self.relay.mutate(enqueue_fn, persist=True)
            created = enqueued["task"]
            actual_task_id = created["task_id"]
            if enqueued["deduplicated"]:
                return self._tool_result({"ok": True, "completed": False, "deduplicated": True, "task": created})
            if wait_s <= 0.0:
                return self._tool_result({"ok": True, "completed": False, "task": created})

            def is_done(state):
                t = state.get("tasks", {}).get(actual_task_id)
                if t and t.get("status") in ("completed", "failed"):
                    return dict(t)
                return None

            finished = self.relay.wait_for(is_done, wait_s)
            if finished:
                return self._tool_result(
                    {
                        "ok": finished["status"] == "completed",
                        "completed": True,
                        "task": finished,
                    },
                    is_error=(finished["status"] != "completed"),
                )
            latest = self.relay.read(max_age=0.0).get("tasks", {}).get(actual_task_id, created)
            return self._tool_result({
                "ok": True,
                "completed": False,
                "message": "Task dispatched to Lenovo worker; call jarvis_get_task to fetch completion.",
                "task": latest,
            })

        if name == "jarvis_get_task":
            task_id = str(args.get("task_id") or "").strip()
            if not task_id:
                return self._tool_result({"ok": False, "error": "missing_task_id"}, is_error=True)
            state = self.relay.read(max_age=0.0)
            task = state.get("tasks", {}).get(task_id)
            if not task:
                return self._tool_result({"ok": False, "error": "task_not_found", "task_id": task_id}, is_error=True)
            return self._tool_result({"ok": True, "task": task})

        if name == "jarvis_list_tasks":
            status_filter = str(args.get("status") or "all").strip().lower()
            limit = max(1, min(50, int(args.get("limit") or 15)))
            state = self.relay.read(max_age=2.0)
            tasks = sorted(
                state.get("tasks", {}).values(),
                key=lambda item: float(item.get("created_at_ts") or 0.0),
                reverse=True,
            )
            if status_filter != "all":
                tasks = [t for t in tasks if t.get("status") == status_filter]
            compact = [
                {
                    "task_id": t.get("task_id"),
                    "agent": t.get("agent"),
                    "executor_used": t.get("executor_used"),
                    "status": t.get("status"),
                    "worker_id": t.get("worker_id"),
                    "prompt_preview": (t.get("prompt") or "")[:140],
                    "elapsed_seconds": t.get("elapsed_seconds"),
                    "result_sha256": t.get("result_sha256"),
                    "created_at_utc": t.get("created_at_utc"),
                    "completed_at_utc": t.get("completed_at_utc"),
                }
                for t in tasks[:limit]
            ]
            return self._tool_result({"ok": True, "count": len(compact), "tasks": compact})

        if name == "jarvis_memory_read":
            limit = max(1, min(100, int(args.get("limit") or 30)))
            _, mem = self.app.handle_memory_list()
            return self._tool_result({
                "ok": True,
                "permanent_rules": mem.get("permanent_rules", []),
                "facts": mem.get("facts", [])[-limit:],
            })

        if name == "jarvis_memory_add":
            code, payload = self.app.handle_memory_add(args)
            return self._tool_result(payload, is_error=(code >= 400))

        if name == "search":
            query = str(args.get("query") or "").strip().lower()
            state = self.relay.read(max_age=2.0)
            _, mem = self.app.handle_memory_list()
            base = self.oauth.public_base_url()
            results = []
            for tid, t in state.get("tasks", {}).items():
                hay = f"{tid} {t.get('agent', '')} {t.get('prompt', '')} {t.get('output', '')}".lower()
                if not query or query in hay:
                    results.append({
                        "id": f"task:{tid}",
                        "title": f"[{t.get('status')}] {tid} ({t.get('agent')})",
                        "url": f"{base}/mcp#task:{tid}",
                        "text": (t.get("output") or t.get("prompt") or "")[:400],
                    })
            for wid, w in state.get("workers", {}).items():
                hay = f"{wid} {w.get('host', '')} {' '.join(w.get('executors', []))}".lower()
                if not query or query in hay:
                    ew = self._enrich_worker(w, now_ts)
                    results.append({
                        "id": f"worker:{wid}",
                        "title": f"Worker {wid} ({ew['effective_status']})",
                        "url": f"{base}/mcp#worker:{wid}",
                        "text": f"Host: {w.get('host')}; Executors: {', '.join(w.get('executors', []))}",
                    })
            for fact in mem.get("facts", []):
                hay = f"{fact.get('id', '')} {fact.get('category', '')} {fact.get('text', '')}".lower()
                if not query or query in hay:
                    fid = fact.get("id", "unknown")
                    results.append({
                        "id": f"memory:{fid}",
                        "title": f"Memory [{fact.get('category', 'hecho')}] {fid}",
                        "url": f"{base}/mcp#memory:{fid}",
                        "text": fact.get("text", "")[:400],
                    })
            return self._tool_result({"results": results[:20]})

        if name == "fetch":
            rid = str(args.get("id") or "").strip()
            base = self.oauth.public_base_url()
            state = self.relay.read(max_age=2.0)
            if rid.startswith("task:"):
                tid = rid[5:]
                task = state.get("tasks", {}).get(tid)
                if not task:
                    return self._tool_result({"error": "not_found", "id": rid}, is_error=True)
                return self._tool_result({
                    "id": rid,
                    "title": f"Task {tid} ({task.get('status')})",
                    "url": f"{base}/mcp#{rid}",
                    "text": json.dumps(task, indent=2, ensure_ascii=False),
                    "metadata": {"status": task.get("status"), "agent": task.get("agent")},
                })
            if rid.startswith("worker:"):
                wid = rid[7:]
                w = state.get("workers", {}).get(wid)
                if not w:
                    return self._tool_result({"error": "not_found", "id": rid}, is_error=True)
                ew = self._enrich_worker(w, now_ts)
                return self._tool_result({
                    "id": rid,
                    "title": f"Worker {wid}",
                    "url": f"{base}/mcp#{rid}",
                    "text": json.dumps(ew, indent=2, ensure_ascii=False),
                    "metadata": {"online": ew["online"], "host": ew.get("host")},
                })
            if rid.startswith("memory:"):
                fid = rid[7:]
                _, mem = self.app.handle_memory_list()
                match = next((f for f in mem.get("facts", []) if f.get("id") == fid), None)
                if not match:
                    return self._tool_result({"error": "not_found", "id": rid}, is_error=True)
                return self._tool_result({
                    "id": rid,
                    "title": f"Memory {fid}",
                    "url": f"{base}/mcp#{rid}",
                    "text": match.get("text", ""),
                    "metadata": match,
                })
            return self._tool_result({"error": "unsupported_resource_id", "id": rid}, is_error=True)

        if name == "jarvis_mission_status":
            state = self.relay.read(max_age=2.0)
            tasks = list(state.get("tasks", {}).values())
            q_snap = {
                "business_queued": sum(1 for t in tasks if t.get("status") == "queued" and (t.get("work_class") or "ops") == "business"),
                "ops_queued": sum(1 for t in tasks if t.get("status") == "queued" and (t.get("work_class") or "ops") == "ops"),
                "business_running": sum(1 for t in tasks if t.get("status") == "running" and (t.get("work_class") or "ops") == "business"),
                "ops_running": sum(1 for t in tasks if t.get("status") == "running" and (t.get("work_class") or "ops") == "ops"),
                "idle_improvement_running": sum(1 for t in tasks if t.get("status") == "running" and (t.get("work_class") or "ops") == "idle_improvement"),
            }
            return self._tool_result(self.mission_controller.status(queue_snapshot=q_snap))

        if name == "jarvis_opportunities_list":
            limit = max(1, min(50, int(args.get("limit") or 15)))
            opps = self.mission_controller.store.list_opportunities(
                priority_tier=args.get("priority_tier"),
                product=args.get("product"),
                status=args.get("status"),
                include_excluded=False,
            )
            return self._tool_result({
                "ok": True,
                "count": len(opps),
                "opportunities": opps[:limit],
            })

        if name == "jarvis_mission_run":
            cmd = str(args.get("command") or "").strip()
            if not jarvis_mission.is_mission_command(cmd):
                return self._tool_result({"ok": False, "error": f"unsupported_mission_ops_command: {cmd}"}, is_error=True)
            work_class = "idle_improvement" if cmd in ("kaizen_tick", "kaizen_dry_run") else "business"
            dispatch_args = {
                "agent": "mission_ops",
                "prompt": cmd,
                "work_class": work_class,
                "wait_seconds": args.get("wait_seconds", 20),
                "timeout_seconds": args.get("timeout_seconds", 120),
                "dedup_key": args.get("dedup_key") or f"mission:{cmd}",
            }
            return self._call_tool("jarvis_dispatch_task", dispatch_args)

        if name == "jarvis_route_context":
            from pmoa import jarvis_context_routing

            task_class = str(args.get("task_class") or "").strip()
            authorized_tools = list(args.get("authorized_tools") or [])
            switches = args.get("switches") if isinstance(args.get("switches"), dict) else {}
            state = self.relay.read(max_age=2.0)
            workers = [self._enrich_worker(w, now_ts) for w in state.get("workers", {}).values()]
            profiles = jarvis_context_routing.profiles_from_workers({"workers": workers}, now_ts=now_ts)
            try:
                selected = jarvis_context_routing.select(
                    task_class,
                    profiles,
                    authorized_tools,
                    switches=switches,
                )
            except ValueError as exc:
                return self._tool_result({"ok": False, "error": str(exc)}, is_error=True)

            should_rollover = jarvis_context_routing.rollover(
                args.get("used_tokens"),
                args.get("limit_tokens"),
                boundary=bool(args.get("boundary")),
                context_failure=bool(args.get("context_failure")),
            )
            cp_state = args.get("checkpoint_state")
            handoff = None
            if isinstance(cp_state, dict):
                try:
                    cp = jarvis_context_routing.checkpoint(cp_state)
                except ValueError as exc:
                    return self._tool_result({"ok": False, "error": str(exc)}, is_error=True)
                target_id = str(args.get("target_provider") or "").strip()
                if target_id:
                    target_prof = next(
                        (p for p in profiles if p["id"] == target_id),
                        {"id": target_id, "fresh_session": False},
                    )
                    handoff = jarvis_context_routing.build_handoff(cp, target_prof, selected_tools=())
                elif selected is not None:
                    sel_prof = next(p for p in profiles if p["id"] == selected["provider"])
                    handoff = jarvis_context_routing.build_handoff(
                        cp, sel_prof, selected_tools=selected["tools"]
                    )
            return self._tool_result({
                "ok": True,
                "task_class": task_class,
                "selected": selected,
                "rollover_recommended": should_rollover,
                "profiles": profiles,
                "handoff": handoff,
                "server_time_utc": utc_now(),
            })

        return self._tool_result({"ok": False, "error": f"unknown_tool: {name}"}, is_error=True)

    def handle_mcp_post(self, body, headers=None):
        headers = headers or {}
        if not isinstance(body, dict) or body.get("jsonrpc") != "2.0":
            return 400, {}, {
                "jsonrpc": "2.0",
                "id": body.get("id") if isinstance(body, dict) else None,
                "error": {"code": -32600, "message": "Invalid JSON-RPC 2.0 request"},
            }
        method = body.get("method")
        req_id = body.get("id")
        is_notification = "id" not in body or req_id is None
        session_id = (headers.get("Mcp-Session-Id") or f"jarvis-mcp-{secrets.token_hex(8)}").strip()
        resp_headers = {"Mcp-Session-Id": session_id}

        if method == "notifications/initialized" or (is_notification and str(method or "").startswith("notifications/")):
            return 202, resp_headers, None

        if method == "initialize":
            params = body.get("params") if isinstance(body.get("params"), dict) else {}
            req_proto = str(params.get("protocolVersion") or "").strip()
            negotiated = req_proto if req_proto in SUPPORTED_MCP_PROTOCOLS else "2025-03-26"
            return 200, resp_headers, {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": negotiated,
                    "capabilities": {
                        "tools": {"listChanged": False},
                    },
                    "serverInfo": {
                        "name": "jarvis-coipo-mcp",
                        "title": "JARVIS Direct MCP Bridge (COIPO)",
                        "version": "1.0.0",
                    },
                    "instructions": (
                        "Puente MCP directo entre ChatGPT y el Lenovo local de Carlos via Cloud Run. "
                        "Usa jarvis_list_workers para ver ejecutores activos (auto, system_info, ollama, codex, gemini, claude, repo_readonly) "
                        "y jarvis_dispatch_task para ejecutar tareas locales reales con entrega verificable."
                    ),
                },
            }

        if method == "ping":
            return 200, resp_headers, {"jsonrpc": "2.0", "id": req_id, "result": {}}

        if method == "tools/list":
            return 200, resp_headers, {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"tools": MCP_TOOLS},
            }

        if method == "tools/call":
            params = body.get("params") if isinstance(body.get("params"), dict) else {}
            tool_name = params.get("name")
            if not isinstance(tool_name, str) or not tool_name:
                return 200, resp_headers, {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32602, "message": "Missing tool name"},
                }
            known = {t["name"] for t in MCP_TOOLS}
            if tool_name not in known:
                return 200, resp_headers, {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32602, "message": f"Unknown tool: {tool_name}"},
                }
            result = self._call_tool(tool_name, params.get("arguments"))
            return 200, resp_headers, {"jsonrpc": "2.0", "id": req_id, "result": result}

        return 200, resp_headers, {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"},
        }
