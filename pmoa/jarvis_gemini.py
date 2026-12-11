"""Server-side Jarvis Gemini adapter with structured JSON and Google Search grounding."""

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


def _extract_grounding_sources(candidate):
    meta = candidate.get("groundingMetadata") or {}
    chunks = meta.get("groundingChunks") or []
    sources = []
    seen = set()
    for ch in chunks:
        web = ch.get("web") if isinstance(ch, dict) else None
        if not isinstance(web, dict):
            continue
        url = (web.get("uri") or "").strip()
        title = (web.get("title") or url).strip()
        if url and url not in seen:
            seen.add(url)
            sources.append({"title": title, "url": url})
    return sources


def _call_gemini_raw(
    prompt,
    env=None,
    transport=urlopen,
    *,
    system_instruction=None,
    max_output_tokens=1024,
    response_schema=None,
    web_search=False,
    timeout=30,
):
    env = os.environ if env is None else env
    key = (env.get("GEMINI_API_KEY") or env.get("GEMINI_KEY") or "").strip()
    if not key:
        raise RuntimeError("Gemini credential unavailable")
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt.encode("utf-8")) > 120000:
        raise ValueError("Invalid prompt")
    model = (env.get("GEMINI_MODEL") or DEFAULT_MODEL).strip()
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    instruction = (
        system_instruction.strip()
        if isinstance(system_instruction, str) and system_instruction.strip()
        else DEFAULT_SYSTEM_INSTRUCTION
    )
    generation_config = {"maxOutputTokens": max_output_tokens}
    if response_schema is not None:
        generation_config["responseMimeType"] = "application/json"
        generation_config["responseSchema"] = response_schema
    payload = {
        "systemInstruction": {"parts": [{"text": instruction}]},
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": generation_config,
    }
    if web_search:
        payload["tools"] = [{"google_search": {}}]
    req = Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "x-goog-api-key": key},
    )
    try:
        with transport(req, timeout=timeout) as response:
            raw = response.read(2097153)
    except HTTPError as exc:
        raise RuntimeError(_extract_http_error(exc)) from None
    except URLError as exc:
        raise RuntimeError("Gemini network error: " + str(exc.reason)) from None
    if len(raw) > 2097152:
        raise RuntimeError("Gemini response too large")
    result = json.loads(raw)
    candidates = result.get("candidates") or []
    if not candidates:
        raise RuntimeError("Gemini returned no candidates")
    cand = candidates[0]
    parts = cand.get("content", {}).get("parts", [])
    text = "".join(p.get("text", "") for p in parts)
    return text, _extract_grounding_sources(cand)


def ask(prompt, env=None, transport=urlopen, *, system_instruction=None, max_output_tokens=1024, web_search=False):
    text, _ = _call_gemini_raw(
        prompt,
        env=env,
        transport=transport,
        system_instruction=system_instruction,
        max_output_tokens=max_output_tokens,
        web_search=web_search,
        timeout=45 if web_search else 30,
    )
    return text


def ask_with_sources(
    prompt,
    env=None,
    transport=urlopen,
    *,
    system_instruction=None,
    max_output_tokens=4096,
    web_search=True,
    timeout=60,
):
    text, sources = _call_gemini_raw(
        prompt,
        env=env,
        transport=transport,
        system_instruction=system_instruction,
        max_output_tokens=max_output_tokens,
        web_search=web_search,
        timeout=timeout,
    )
    return {"text": text, "sources": sources}


def ask_json(
    prompt,
    response_schema,
    env=None,
    transport=urlopen,
    *,
    system_instruction=None,
    max_output_tokens=4096,
    timeout=120,
):
    text, _ = _call_gemini_raw(
        prompt,
        env=env,
        transport=transport,
        system_instruction=system_instruction,
        max_output_tokens=max_output_tokens,
        response_schema=response_schema,
        timeout=timeout,
    )
    return json.loads(text)
