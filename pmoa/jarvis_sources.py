"""Optional cloud-drive connectors (Google Drive, OneDrive, Dropbox) for JARVIS research."""

from concurrent.futures import ThreadPoolExecutor
import json
import os
from urllib.parse import quote
from urllib.request import Request, urlopen


def _get_json(url, headers, transport=urlopen):
    req = Request(url, headers=headers, method="GET")
    with transport(req, timeout=12) as resp:
        return json.loads(resp.read(524288).decode("utf-8"))


def _post_json(url, headers, body, transport=urlopen):
    req = Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={**headers, "Content-Type": "application/json"},
        method="POST",
    )
    with transport(req, timeout=12) as resp:
        return json.loads(resp.read(524288).decode("utf-8"))


def search_google_drive(query, env=None, transport=urlopen):
    env = os.environ if env is None else env
    token = (env.get("GOOGLE_DRIVE_TOKEN") or "").strip()
    if not token:
        return {"source": "Google Drive", "configured": False, "items": []}
    safe_q = query.replace("'", " ")[:80]
    q_param = quote(f"fullText contains '{safe_q}' and trashed = false")
    url = f"https://www.googleapis.com/drive/v3/files?q={q_param}&pageSize=5&fields=files(id,name,mimeType,webViewLink)"
    data = _get_json(url, {"Authorization": f"Bearer {token}"}, transport=transport)
    items = [
        {"source": "Google Drive", "title": f.get("name", ""), "url": f.get("webViewLink", "")}
        for f in data.get("files", [])
    ]
    return {"source": "Google Drive", "configured": True, "items": items}


def search_onedrive(query, env=None, transport=urlopen):
    env = os.environ if env is None else env
    token = (env.get("ONEDRIVE_ACCESS_TOKEN") or "").strip()
    if not token:
        return {"source": "OneDrive", "configured": False, "items": []}
    safe_q = quote(query.replace("'", " ")[:80])
    url = f"https://graph.microsoft.com/v1.0/me/drive/root/search(q='{safe_q}')?$top=5&$select=name,webUrl"
    data = _get_json(url, {"Authorization": f"Bearer {token}"}, transport=transport)
    items = [
        {"source": "OneDrive", "title": f.get("name", ""), "url": f.get("webUrl", "")}
        for f in data.get("value", [])
    ]
    return {"source": "OneDrive", "configured": True, "items": items}


def search_dropbox(query, env=None, transport=urlopen):
    env = os.environ if env is None else env
    token = (env.get("DROPBOX_ACCESS_TOKEN") or "").strip()
    if not token:
        return {"source": "Dropbox", "configured": False, "items": []}
    data = _post_json(
        "https://api.dropboxapi.com/2/files/search_v2",
        {"Authorization": f"Bearer {token}"},
        {"query": query[:120], "options": {"max_results": 5}},
        transport=transport,
    )
    items = []
    for match in data.get("matches", []):
        meta = (match.get("metadata") or {}).get("metadata") or {}
        if meta.get("name"):
            items.append({
                "source": "Dropbox",
                "title": meta.get("name", ""),
                "url": meta.get("path_display", ""),
            })
    return {"source": "Dropbox", "configured": True, "items": items}


def capabilities(env=None):
    env = os.environ if env is None else env
    return {
        "web_search": True,
        "claude": bool((env.get("ANTHROPIC_API_KEY") or env.get("ANTHROPIC_APY_KEY") or "").strip()),
        "openai": bool((env.get("OPENAI_API_KEY") or "").strip()),
        "deepseek": bool((env.get("DEEPSEEK_API_KEY") or "").strip()),
        "perplexity": bool((env.get("PERPLEXITY_API_KEY") or "").strip()),
        "google_drive": bool((env.get("GOOGLE_DRIVE_TOKEN") or "").strip()),
        "onedrive": bool((env.get("ONEDRIVE_ACCESS_TOKEN") or "").strip()),
        "dropbox": bool((env.get("DROPBOX_ACCESS_TOKEN") or "").strip()),
    }


def gather_sources(query, env=None, transport=urlopen):
    env = os.environ if env is None else env
    connectors = [search_google_drive, search_onedrive, search_dropbox]
    items = []
    active = []
    unconfigured = []
    errors = []
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = [pool.submit(fn, query, env, transport) for fn in connectors]
        for fut in futures:
            try:
                res = fut.result()
                if res.get("configured"):
                    active.append(res["source"])
                    items.extend(res.get("items", []))
                else:
                    unconfigured.append(res["source"])
            except Exception as exc:
                errors.append(str(exc))
    return {
        "items": items,
        "active_sources": active,
        "unconfigured_sources": unconfigured,
        "errors": errors,
    }
