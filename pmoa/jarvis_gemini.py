"""Server-side Jarvis Gemini adapter. No automatic privileged actions."""

import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

DEFAULT_SYSTEM_INSTRUCTION = (
    "Eres JARVIS, asistente personal estratégico de Carlos Vergara del Río. "
    "Distingue siempre entre hechos verificados, propuestas/inferencias y acciones pendientes. "
    "No afirmes haber ejecutado acciones externas ni inventes datos o resultados."
)
DEFAULT_MODEL = "gemini-3.5-flash-lite"


def _extract_http_error(exc):
    try:
        raw = exc.read(4096).decode("utf-8", "replace")
        detail = json.loads(raw).get("error", {}).get("message", "")
        if detail:
            return f"Gemini HTTP {exc.code}: {detail}"
    except Exception:
        pass
    return f"Gemini HTTP {exc.code}"


def ask(prompt, env=None, transport=urlopen, *, system_instruction=None, max_output_tokens=1024):
    env = os.environ if env is None else env
    key = (env.get("GEMINI_API_KEY") or env.get("GEMINI_KEY") or "").strip()
    if not key:
        raise RuntimeError("Gemini credential unavailable")
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt.encode("utf-8")) > 32000:
        raise ValueError("Invalid prompt")
    model = (env.get("GEMINI_MODEL") or DEFAULT_MODEL).strip()
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    instruction = system_instruction.strip() if isinstance(system_instruction, str) and system_instruction.strip() else DEFAULT_SYSTEM_INSTRUCTION
    payload = {
        "systemInstruction": {"parts": [{"text": instruction}]},
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"maxOutputTokens": max_output_tokens},
    }
    req = Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "x-goog-api-key": key},
    )
    try:
        with transport(req, timeout=30) as response:
            raw = response.read(1048577)
    except HTTPError as exc:
        raise RuntimeError(_extract_http_error(exc)) from None
    except URLError as exc:
        raise RuntimeError("Gemini network error: " + str(exc.reason)) from None
    if len(raw) > 1048576:
        raise RuntimeError("Gemini response too large")
    result = json.loads(raw)
    candidates = result.get("candidates") or []
    if not candidates:
        raise RuntimeError("Gemini returned no candidates")
    parts = candidates[0].get("content", {}).get("parts", [])
    return "".join(p.get("text", "") for p in parts)
