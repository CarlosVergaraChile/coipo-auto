"""Server-side Jarvis Gemini adapter. No automatic privileged actions."""
import os
import json
from urllib.request import Request, urlopen
from urllib.error import HTTPError

def ask(prompt, env=None, transport=urlopen):
    env = os.environ if env is None else env
    key = env.get("GEMINI_API_KEY") or env.get("GEMINI_KEY")
    if not key:
        raise RuntimeError("Gemini credential unavailable")
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt.encode()) > 16000:
        raise ValueError("Invalid prompt")
    payload = {"systemInstruction":{"parts":[{"text":"Eres JARVIS, asistente estratégico personal. Distingue hechos, propuestas y acciones pendientes. No afirmes haber ejecutado acciones externas."}]},"contents":[{"parts":[{"text":prompt}]}],"generationConfig":{"maxOutputTokens":1024}}
    req = Request("https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent", data=json.dumps(payload).encode(), headers={"Content-Type":"application/json","x-goog-api-key":key})
    try:
        with transport(req, timeout=30) as response:
            raw = response.read(1048577)
    except HTTPError as exc:
        raise RuntimeError("Gemini HTTP " + str(exc.code)) from None
    if len(raw)>1048576:
        raise RuntimeError("Gemini response too large")
    result = json.loads(raw)
    return "".join(p.get("text","") for p in result["candidates"][0]["content"]["parts"])
