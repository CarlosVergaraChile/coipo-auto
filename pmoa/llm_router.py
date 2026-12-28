"""Context-preserving, task-aware router for the authenticated JARVIS ask API.

No SDK dependencies; providers are considered only after explicit cost authorization.
The router is read-only: never sends tools or retries an individual model.
"""
from dataclasses import dataclass
from http.client import RemoteDisconnected
import json
import os
import re
import socket
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from pmoa import jarvis_gemini, jarvis_orchestrator

MAX_ATTEMPT_SECONDS = 45
MAX_TOTAL_SECONDS = 90
LONG_CONTEXT_CHARS = 12000
MAX_HISTORY_BYTES = 240000
MAX_RESPONSE_BYTES = 2097152

# Existing, configurable model IDs: no invented model availability.
@dataclass(frozen=True)
class Provider:
    id: str
    label: str
    key_names: tuple
    model_env: str
    default_model: str
    endpoint: str

PROVIDERS = {
    "openai": Provider("openai", "OpenAI", ("OPENAI_API_KEY",), "OPENAI_MODEL",
                       jarvis_orchestrator.DEFAULT_OPENAI_MODEL, "https://api.openai.com/v1/chat/completions"),
    "deepseek": Provider("deepseek", "DeepSeek", ("DEEPSEEK_API_KEY",), "DEEPSEEK_MODEL",
                         jarvis_orchestrator.DEFAULT_DEEPSEEK_MODEL, "https://api.deepseek.com/chat/completions"),
    "gemini": Provider("gemini", "Gemini", ("GEMINI_API_KEY", "GEMINI_KEY"), "GEMINI_MODEL",
                       jarvis_gemini.DEFAULT_MODEL, ""),
    "groq": Provider("groq", "Groq", ("GROQ_API_KEY",), "GROQ_MODEL",
                     jarvis_orchestrator.DEFAULT_GROQ_MODEL, "https://api.groq.com/openai/v1/chat/completions"),
}

CHAINS = {
    "code": ("openai", "deepseek", "gemini", "groq"),
    "long_context": ("gemini", "deepseek", "openai", "groq"),
    "quick": ("gemini", "deepseek", "groq", "openai"),
}

SAFE_REASONS = {
    "rate_limit": "límite de cuota en un modelo previo",
    "context_length": "ventana de contexto excedida",
    "authentication": "autenticación no disponible",
    "server_error": "servicio no disponible",
    "timeout": "tiempo de espera agotado",
    "empty_response": "respuesta vacía",
    "invalid_response": "respuesta inválida",
    "request_rejected": "solicitud rechazada",
    "provider_error": "error de proveedor",
    "time_budget": "presupuesto de tiempo agotado",
}


def _truthy(value):
    return str(value or "").strip().lower() in ("1", "true", "yes")


def configured_key(provider, env):
    return next((str(env.get(k) or "").strip() for k in provider.key_names
                 if str(env.get(k) or "").strip()), "")


def authorized(provider_id, env):
    # Credentials alone do not authorize spending or sharing context.
    return (
        provider_id in jarvis_orchestrator.verified_no_cost_providers(env)
        or _truthy(env.get("JARVIS_ALLOW_" + provider_id.upper() + "_ASK"))
        or (provider_id == "gemini" and _truthy(env.get("PMOA_GEMINI_BILLING_DISABLED")))
    )


def _model(provider, env):
    model = str(env.get(provider.model_env) or provider.default_model).strip()
    # Restrict path characters and prevent malformed model metadata disclosure.
    return model if re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.:/-]{0,127}", model) and ".." not in model else None


def normalize_messages(messages):
    """Return immutable role/content tuples; never truncate or reorder context."""
    if not isinstance(messages, (list, tuple)) or not messages:
        raise ValueError("invalid_messages")
    normalized = []
    for item in messages:
        if not isinstance(item, dict) or item.get("role") not in ("system", "user", "assistant"):
            raise ValueError("invalid_messages")
        content = item.get("content")
        if not isinstance(content, str) or not content.strip():
            raise ValueError("invalid_messages")
        normalized.append((item["role"], content))
    if normalized[0][0] != "system" or any(role == "system" for role, _ in normalized[1:]):
        raise ValueError("invalid_messages")
    conversation = normalized[1:]
    if not conversation or any(role != ("user" if i % 2 == 0 else "assistant")
                               for i, (role, _) in enumerate(conversation)) or conversation[-1][0] != "user":
        raise ValueError("invalid_messages")
    return tuple(normalized)


def request_history(body):
    """Accept legacy prompt or full user/assistant messages ending in the current user turn.

    User-supplied system roles are rejected so the backend controls active memory.
    """
    supplied = body.get("messages")
    prompt = body.get("prompt")
    if supplied is None:
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("empty_prompt")
        supplied = [{"role": "user", "content": prompt.strip()}]
    if not isinstance(supplied, list) or not supplied:
        raise ValueError("invalid_messages")
    # Validate without imposing or replacing content in client messages.
    history = normalize_messages([{"role": "system", "content": "validation"}] + supplied)[1:]
    if prompt is not None and (not isinstance(prompt, str) or prompt.strip() != history[-1][1].strip()):
        raise ValueError("prompt_messages_mismatch")
    if sum(len(content.encode("utf-8")) for _, content in history) > MAX_HISTORY_BYTES:
        raise ValueError("history_too_large")
    return history


def classify_task(messages):
    turns = [(role, content) for role, content in messages if role != "system"]
    latest = turns[-1][1].lower() if turns else ""
    if sum(len(content) for _, content in turns) >= LONG_CONTEXT_CHARS or re.search(
        r"\b(contexto largo|lectura masiva|long context|documentos extensos|large document)\b", latest):
        return "long_context"
    if re.search(r"\b(código|codigo|code|programar|programación|programacion|refactor\w*|pull request|prs?|debug\w*|bug|pytest|python|javascript|backend|frontend|dockerfile|commit|github|sql|unit tests?)\b", latest):
        return "code"
    return "quick"


def _classify_error(exc):
    if isinstance(exc, HTTPError):
        if exc.code == 429:
            return "rate_limit", True
        if exc.code == 401:
            return "authentication", True
        if exc.code in (500, 502, 503):
            return "server_error", True
        if exc.code == 400:
            try:
                raw = exc.read(16384).decode("utf-8", "replace").lower()
            except Exception:
                raw = ""
            # Do not retry unrelated malformed/bad requests.
            if any(marker in raw for marker in (
                "context_length_exceeded", "context length", "context window",
                "maximum context", "input token count", "input tokens exceed",
                "token limit", "too many input tokens", "prompt is too long",
            )):
                return "context_length", True
        return "request_rejected", False
    if isinstance(exc, (TimeoutError, socket.timeout)):
        return "timeout", True
    if isinstance(exc, URLError) and isinstance(exc.reason, (TimeoutError, socket.timeout)):
        return "timeout", True
    if isinstance(exc, (ConnectionError, RemoteDisconnected)):
        return "server_error", True
    # Errors and response bodies are never returned raw to the UI.
    return "provider_error", False


def _provider_call(provider, model, key, messages, timeout, transport):
    grouped = [{"role": role, "content": content} for role, content in messages]
    if provider.id == "gemini":
        payload = {
            "systemInstruction": {"parts": [{"text": messages[0][1]}]},
            "contents": [{"role": "model" if role == "assistant" else "user", "parts": [{"text": content}]}
                         for role, content in messages[1:]],
            "generationConfig": {"maxOutputTokens": 4096},
        }
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        headers = {"Content-Type": "application/json", "x-goog-api-key": key}
    else:
        payload = {"model": model, "messages": grouped, "max_tokens": 2048}
        url = provider.endpoint
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {key}"}
        if provider.id == "groq":
            headers["User-Agent"] = "coipo-jarvis/1.0"
    req = Request(url, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"), headers=headers, method="POST")
    with transport(req, timeout=timeout) as resp:
        raw = resp.read(MAX_RESPONSE_BYTES + 1)
    if len(raw) > MAX_RESPONSE_BYTES:
        raise ValueError("response_too_large")
    data = json.loads(raw)
    if provider.id == "gemini":
        candidates = data.get("candidates") or []
        parts = (candidates[0].get("content") or {}).get("parts", []) if candidates else []
        return "".join(p["text"] for p in parts if isinstance(p, dict) and isinstance(p.get("text"), str))
    choices = data.get("choices") or []
    content = (choices[0].get("message") or {}).get("content") if choices else None
    return content if isinstance(content, str) else ""


def route(messages, *, env=None, transport=urlopen, clock=time.monotonic, legacy_gemini_ask=None):
    env = os.environ if env is None else env
    frozen = normalize_messages(messages)
    task_type = classify_task(frozen)
    attempts = []
    deadline = clock() + MAX_TOTAL_SECONDS
    for provider_id in CHAINS[task_type]:
        provider = PROVIDERS[provider_id]
        key, model = configured_key(provider, env), _model(provider, env)
        if not key or not model or not authorized(provider_id, env):
            continue
        remaining = deadline - clock()
        if remaining <= 0:
            break
        timeout = min(MAX_ATTEMPT_SECONDS, remaining)
        try:
            if provider_id == "gemini" and legacy_gemini_ask is not None:
                # Compatibility for existing injectable ask_fn clients/tests; production uses native messages.
                prior = frozen[1:-1]
                prompt = frozen[-1][1]
                if prior:
                    prompt = ("[HISTORIAL DE CONVERSACION]\n" + json.dumps(
                        [{"role": r, "content": c} for r, c in prior], ensure_ascii=False)
                        + "\n[ULTIMA INSTRUCCION]\n" + prompt)
                answer = legacy_gemini_ask(prompt, env=env, system_instruction=frozen[0][1])
            else:
                answer = _provider_call(provider, model, key, frozen, timeout, transport)
            if not isinstance(answer, str) or not answer.strip():
                attempts.append({"provider": provider.label, "status": "failed", "reason": "empty_response"})
                continue
            fallback = bool(attempts)
            attempts.append({"provider": provider.label, "status": "completed"})
            label = f"Ejecutado por {provider.label} ({model})"
            if fallback:
                label += " · respaldo automático tras " + SAFE_REASONS[attempts[0]["reason"]]
            return {"answer": answer, "mode": provider_id, "provider": provider.label, "model": model,
                    "fallback": fallback, "task_type": task_type, "attempts": attempts, "summary": label}
        except Exception as exc:
            reason, recoverable = _classify_error(exc)
            attempts.append({"provider": provider.label, "status": "failed", "reason": reason})
            if not recoverable:
                break
    return {"answer": None, "mode": "local", "provider": None, "model": None, "fallback": bool(attempts),
            "task_type": task_type, "attempts": attempts,
            "summary": "Respuesta local · sin modelo de IA disponible o autorizado"}


def public_metadata(result):
    """Filter returned metadata; answer and credentials are never included."""
    return {k: result.get(k) for k in ("mode", "provider", "model", "fallback", "task_type", "attempts", "summary")}
