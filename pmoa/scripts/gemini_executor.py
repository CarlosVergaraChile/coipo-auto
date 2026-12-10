"""Generate scoped file changes using Gemini structured output."""

import json
from pathlib import Path

from pmoa.orchestrator import api_json

MODEL_URL = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent"
MAX_BYTES = 48_000
JARVIS_FILES = {"jarvis/index.html", "jarvis/styles.css", "jarvis/app.js"}
JARVIS_BRIEF = (
    "Create a neutral public Spanish landing page for a personal strategic assistant. "
    "Use four sections for instructions, decisions, results, and work or blockers. "
    "Support Android from 320px, accessible labels, local clipboard copy, and clear disclosure "
    "that the private backend is pending. No network requests, forms, external assets or storage. "
    "Use relative asset paths and these exact link placeholders: PMOA_CHAT_URL, PMOA_PROJECT_URL."
)
JARVIS_LINKS = {
    "PMOA_CHAT_URL": "https://chatgpt.com/",
    "PMOA_PROJECT_URL": "https://github.com/CarlosVergaraChile/coipo-auto/issues/54",
}


def apply_gemini(workspace, scope, issue, paths, env, *, public_jarvis_brief=False):
    key = env.get("PMOA_GEMINI_FREE_TIER_KEY")
    if not key or env.get("PMOA_GEMINI_BILLING_DISABLED") != "true":
        raise ValueError("gemini_free_tier_not_configured")

    if public_jarvis_brief:
        if issue != 53 or paths != JARVIS_FILES:
            raise ValueError("gemini_jarvis_scope_mismatch")
        task = json.dumps({"request": JARVIS_BRIEF, "files": sorted(paths)}, ensure_ascii=False)
    else:
        current = {}
        for relative in sorted(paths):
            path = checked_path(workspace, relative)
            current[relative] = path.read_bytes().decode() if path.exists() else None
        task = json.dumps({"issue": issue, "request": scope, "current_files": current}, ensure_ascii=False)
    if len(task.encode()) > MAX_BYTES:
        raise ValueError("gemini_input_limit")
    response = api_json(
        MODEL_URL,
        headers={"x-goog-api-key": key},
        body={
            "systemInstruction": {"parts": [{"text": (
                "Implement the public issue with only the listed files. "
                "Return complete UTF-8 contents for changed files. "
                "Do not return commands, credentials, private data, or extra files."
            )}]},
            "contents": [{"parts": [{"text": task}]}],
            "generationConfig": {
                "maxOutputTokens": 8192,
                "responseMimeType": "application/json",
                "responseSchema": {
                    "type": "OBJECT",
                    "required": ["files"],
                    "properties": {"files": {"type": "ARRAY", "items": {
                        "type": "OBJECT", "required": ["path", "content"],
                        "properties": {"path": {"type": "STRING"}, "content": {"type": "STRING"}},
                    }}},
                },
            },
        },
    )
    try:
        candidate, = response["candidates"]
        if candidate["finishReason"] != "STOP":
            raise ValueError("gemini_response_incomplete")
        part, = candidate["content"]["parts"]
        files = json.loads(part["text"])["files"]
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError("gemini_response_invalid") from error

    if not isinstance(files, list):
        raise ValueError("gemini_response_invalid")
    changes = {}
    for entry in files:
        if not isinstance(entry, dict):
            raise ValueError("gemini_response_invalid")
        relative = entry.get("path")
        content = entry.get("content")
        if (not isinstance(relative, str) or relative not in paths or relative in changes
                or not isinstance(content, str) or "\0" in content):
            raise ValueError("gemini_unapproved_output")
        changes[relative] = content
    if not changes or sum(len(item.encode()) for item in changes.values()) > MAX_BYTES:
        raise ValueError("gemini_output_limit")
    if public_jarvis_brief:
        if changes.keys() != JARVIS_FILES:
            raise ValueError("gemini_jarvis_incomplete")
        html = changes["jarvis/index.html"]
        for marker, url in JARVIS_LINKS.items():
            if f'href="{marker}"' not in html:
                raise ValueError("gemini_jarvis_missing_link")
            html = html.replace(f'href="{marker}"', f'href="{url}"')
        changes["jarvis/index.html"] = html
    for relative, content in changes.items():
        path = checked_path(workspace, relative)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return MODEL_URL.split("/")[-1].split(":")[0]


def checked_path(workspace, relative):
    path = workspace / Path(relative)
    if not path.is_relative_to(workspace) or path.resolve() != path or (path.exists() and not path.is_file()):
        raise ValueError("gemini_unsafe_path")
    if path.exists() and path.stat().st_size > MAX_BYTES:
        raise ValueError("gemini_input_limit")
    return path
