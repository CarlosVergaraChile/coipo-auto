"""Parallel multi-AI and web-grounded research orchestrator for JARVIS v0.2."""

from concurrent.futures import ThreadPoolExecutor
import json
import os
from urllib.request import Request, urlopen

from pmoa import jarvis_gemini
from pmoa import jarvis_sources

DEFAULT_CLAUDE_MODEL = "claude-sonnet-4-20250514"
DEFAULT_OPENAI_MODEL = "gpt-4o-mini"
DEFAULT_DEEPSEEK_MODEL = "deepseek-chat"
DEFAULT_PERPLEXITY_MODEL = "sonar"


def _call_claude(prompt, system_instruction, env, transport=urlopen):
    key = (env.get("ANTHROPIC_API_KEY") or env.get("ANTHROPIC_APY_KEY") or "").strip()
    if not key:
        return None
    model = (env.get("ANTHROPIC_MODEL") or DEFAULT_CLAUDE_MODEL).strip()
    payload = {
        "model": model,
        "max_tokens": 2048,
        "system": system_instruction,
        "messages": [{"role": "user", "content": prompt}],
    }
    req = Request(
        "https://api.anthropic.com/v1/messages",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "x-api-key": key,
            "anthropic-version": "2023-06-01",
        },
        method="POST",
    )
    with transport(req, timeout=45) as resp:
        data = json.loads(resp.read(1048576).decode("utf-8"))
    parts = [b.get("text", "") for b in data.get("content", []) if isinstance(b, dict)]
    return {"provider": f"Claude ({model})", "text": "".join(parts).strip()}


def _call_openai(prompt, system_instruction, env, transport=urlopen):
    key = (env.get("OPENAI_API_KEY") or "").strip()
    if not key:
        return None
    model = (env.get("OPENAI_MODEL") or DEFAULT_OPENAI_MODEL).strip()
    payload = {
        "model": model,
        "max_tokens": 2048,
        "messages": [
            {"role": "system", "content": system_instruction},
            {"role": "user", "content": prompt},
        ],
    }
    req = Request(
        "https://api.openai.com/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
        method="POST",
    )
    with transport(req, timeout=45) as resp:
        data = json.loads(resp.read(1048576).decode("utf-8"))
    choices = data.get("choices") or []
    text = choices[0].get("message", {}).get("content", "") if choices else ""
    return {"provider": f"OpenAI ({model})", "text": text.strip()}


def _call_deepseek(prompt, system_instruction, env, transport=urlopen):
    key = (env.get("DEEPSEEK_API_KEY") or "").strip()
    if not key:
        return None
    model = (env.get("DEEPSEEK_MODEL") or DEFAULT_DEEPSEEK_MODEL).strip()
    payload = {
        "model": model,
        "max_tokens": 2048,
        "messages": [
            {"role": "system", "content": system_instruction},
            {"role": "user", "content": prompt},
        ],
    }
    req = Request(
        "https://api.deepseek.com/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
        method="POST",
    )
    with transport(req, timeout=45) as resp:
        data = json.loads(resp.read(1048576).decode("utf-8"))
    choices = data.get("choices") or []
    text = choices[0].get("message", {}).get("content", "") if choices else ""
    return {"provider": f"DeepSeek ({model})", "text": text.strip()}


def ask_deepseek(prompt, system_instruction, env=None, transport=urlopen):
    """Public wrapper to use DeepSeek as a text-only ask provider."""
    env = os.environ if env is None else env
    res = _call_deepseek(prompt, system_instruction, env, transport=transport)
    if not res:
        return None
    return (res.get("text") or "").strip() or None




DEFAULT_GROQ_MODEL = "openai/gpt-oss-120b"


def _call_groq(prompt, system_instruction, env, transport=urlopen):
    key = (env.get("GROQ_API_KEY") or "").strip()
    if not key:
        return None
    model = (env.get("GROQ_MODEL") or DEFAULT_GROQ_MODEL).strip()
    payload = {
        "model": model,
        "max_tokens": 2048,
        "messages": [
            {"role": "system", "content": system_instruction},
            {"role": "user", "content": prompt},
        ],
    }
    req = Request(
        "https://api.groq.com/openai/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}", "User-Agent": "coipo-jarvis/1.0"},
        method="POST",
    )
    with transport(req, timeout=45) as resp:
        data = json.loads(resp.read(1048576).decode("utf-8"))
    choices = data.get("choices") or []
    text = choices[0].get("message", {}).get("content", "") if choices else ""
    return {"provider": f"Groq ({model})", "text": text.strip()}


def ask_groq(prompt, system_instruction, env=None, transport=urlopen):
    env = os.environ if env is None else env
    res = _call_groq(prompt, system_instruction, env, transport=transport)
    if not res:
        return None
    return (res.get("text") or "").strip() or None

def _call_perplexity(prompt, system_instruction, env, transport=urlopen):
    key = (env.get("PERPLEXITY_API_KEY") or "").strip()
    if not key:
        return None
    model = (env.get("PERPLEXITY_MODEL") or DEFAULT_PERPLEXITY_MODEL).strip()
    payload = {
        "model": model,
        "max_tokens": 2048,
        "messages": [
            {"role": "system", "content": system_instruction},
            {"role": "user", "content": prompt},
        ],
    }
    req = Request(
        "https://api.perplexity.ai/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
        method="POST",
    )
    with transport(req, timeout=45) as resp:
        data = json.loads(resp.read(1048576).decode("utf-8"))
    choices = data.get("choices") or []
    text = choices[0].get("message", {}).get("content", "") if choices else ""
    citations = [
        {"title": c, "url": c}
        for c in (data.get("citations") or [])
        if isinstance(c, str) and c.startswith("http")
    ]
    return {"provider": f"Perplexity ({model})", "text": text.strip(), "sources": citations}


def verified_no_cost_providers(env):
    # An API key is not evidence of a verified, zero-additional-cost quota.
    return {
        item.strip().lower()
        for item in env.get("JARVIS_RESEARCH_VERIFIED_NO_COST", "").split(",")
        if item.strip()
    }


def run_research(
    prompt,
    system_instruction,
    *,
    env=None,
    transport=urlopen,
    gemini_sources_fn=None,
    gemini_ask_fn=None,
    gather_sources_fn=None,
):
    env = os.environ if env is None else env
    gemini_sources_fn = gemini_sources_fn or jarvis_gemini.ask_with_sources
    gemini_ask_fn = gemini_ask_fn or jarvis_gemini.ask
    gather_sources_fn = gather_sources_fn or jarvis_sources.gather_sources

    active_models = []
    model_errors = []
    perspectives = []
    web_sources = []
    cloud_result = {"items": [], "active_sources": [], "unconfigured_sources": [], "errors": []}

    def _run_gemini_web():
        return gemini_sources_fn(
            prompt,
            env=env,
            transport=transport,
            system_instruction=system_instruction,
            max_output_tokens=4096,
            web_search=True,
        )

    def _run_gemini_critic():
        critic_prompt = (
            "Actúa como revisor técnico y estratégico crítico. Identifica supuestos, riesgos, "
            "vacíos de información y criterios de decisión concretos para:\n\n" + prompt
        )
        return {
            "provider": "Gemini (Analista crítico)",
            "text": gemini_ask_fn(
                critic_prompt,
                env=env,
                transport=transport,
                system_instruction=system_instruction,
                max_output_tokens=2048,
                web_search=False,
            ),
        }

    enabled = verified_no_cost_providers(env)
    if not enabled.intersection({"gemini", "gemini-search", "claude", "openai", "deepseek", "perplexity", "cloud-sources"}):
        raise RuntimeError("research_no_verified_no_cost_provider")

    with ThreadPoolExecutor(max_workers=7) as pool:
        fut_web = pool.submit(_run_gemini_web) if "gemini-search" in enabled else None
        fut_critic = pool.submit(_run_gemini_critic) if "gemini" in enabled else None
        fut_cloud = pool.submit(gather_sources_fn, prompt, env, transport) if "cloud-sources" in enabled else None
        fut_claude = (
            pool.submit(_call_claude, prompt, system_instruction, env, transport)
            if "claude" in enabled and (env.get("ANTHROPIC_API_KEY") or env.get("ANTHROPIC_APY_KEY") or "").strip()
            else None
        )
        fut_openai = (
            pool.submit(_call_openai, prompt, system_instruction, env, transport)
            if "openai" in enabled and (env.get("OPENAI_API_KEY") or "").strip()
            else None
        )
        fut_deepseek = (
            pool.submit(_call_deepseek, prompt, system_instruction, env, transport)
            if "deepseek" in enabled and (env.get("DEEPSEEK_API_KEY") or "").strip()
            else None
        )
        fut_perplexity = (
            pool.submit(_call_perplexity, prompt, system_instruction, env, transport)
            if "perplexity" in enabled and (env.get("PERPLEXITY_API_KEY") or "").strip()
            else None
        )

        if fut_web is not None:
            try:
                web_res = fut_web.result()
                web_sources = web_res.get("sources") or []
                if (web_res.get("text") or "").strip():
                    active_models.append("Gemini + Google Search")
                    perspectives.append({"provider": "Gemini + Google Search", "text": web_res["text"]})
            except Exception as exc:
                model_errors.append(f"Gemini Web: {type(exc).__name__}")

        if fut_critic is not None:
            try:
                crit_res = fut_critic.result()
                if (crit_res.get("text") or "").strip():
                    active_models.append(crit_res["provider"])
                    perspectives.append(crit_res)
            except Exception as exc:
                model_errors.append(f"Gemini Crítico: {type(exc).__name__}")

        for label, fut in [
            ("Claude", fut_claude),
            ("OpenAI", fut_openai),
            ("DeepSeek", fut_deepseek),
            ("Perplexity", fut_perplexity),
        ]:
            if fut is None:
                continue
            try:
                res = fut.result()
                if res and res.get("text"):
                    active_models.append(res["provider"])
                    perspectives.append(res)
                    for src in res.get("sources") or []:
                        if src.get("url") and not any(w.get("url") == src["url"] for w in web_sources):
                            web_sources.append(src)
            except Exception as exc:
                model_errors.append(f"{label}: {type(exc).__name__}")

        if fut_cloud is not None:
            try:
                cloud_result = fut_cloud.result()
            except Exception as exc:
                cloud_result["errors"].append(type(exc).__name__)

    if not perspectives and not web_sources and not cloud_result.get("items"):
        raise RuntimeError("; ".join(model_errors) or "no_research_sources_available")

    cloud_lines = "\n".join(
        f"- [{item.get('source')}] {item.get('title')} ({item.get('url')})"
        for item in cloud_result.get("items", [])
    )
    web_lines = "\n".join(f"- {s.get('title')}: {s.get('url')}" for s in web_sources[:10])
    persp_blocks = "\n\n".join(f"### {p['provider']}\n{p['text']}" for p in perspectives)

    synth_prompt = (
        f"Pregunta del usuario:\n{prompt}\n\n"
        f"Aportes recopilados en paralelo:\n{persp_blocks}\n\n"
        + (f"Documentos encontrados en tus nubes:\n{cloud_lines}\n\n" if cloud_lines else "")
        + (f"Fuentes web consultadas:\n{web_lines}\n\n" if web_lines else "")
        + "Sintetiza un informe estructurado, claro y accionable en español, comparando hallazgos, "
        "riesgos, recomendaciones y próximos pasos. No inventes datos ni fuentes."
    )
    final_text = ""
    if "gemini" in enabled and perspectives:
        try:
            final_text = gemini_ask_fn(
                synth_prompt, env=env, transport=transport,
                system_instruction=system_instruction,
                max_output_tokens=8192, web_search=False,
            )
        except Exception as exc:
            model_errors.append(f"Síntesis Gemini: {type(exc).__name__}")
    if not (final_text or "").strip():
        final_text = "Resultados parciales, sin síntesis automática.\n\n" + (
            persp_blocks or cloud_lines or web_lines
        )

    footer_parts = []
    if active_models:
        footer_parts.append(f"Motores activos: {', '.join(active_models)}.")
    if cloud_result.get("active_sources"):
        footer_parts.append(f"Nubes consultadas: {', '.join(cloud_result['active_sources'])}.")
    if cloud_result.get("unconfigured_sources"):
        footer_parts.append(
            f"Nubes sin token en Cloud Run: {', '.join(cloud_result['unconfigured_sources'])}."
        )
    if web_sources:
        links = "\n".join(f"- {s['title']} ({s['url']})" for s in web_sources[:6])
        footer_parts.append(f"Fuentes web:\n{links}")

    return {
        "answer": final_text.strip() + "\n\n---\n" + "\n".join(footer_parts),
        "active_models": active_models,
        "web_sources": web_sources,
        "cloud_sources": cloud_result,
        "errors": model_errors,
    }
