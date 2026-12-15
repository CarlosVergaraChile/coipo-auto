"""Optional cloud-drive connectors (Google Drive, OneDrive, Dropbox) for JARVIS research."""

from concurrent.futures import ThreadPoolExecutor
import json
import os
from urllib.parse import quote, urlencode, urlparse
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


def _google_drive_access_token(env, transport=urlopen):
    cid = (env.get("GOOGLE_DRIVE_CLIENT_ID") or "").strip()
    csec = (env.get("GOOGLE_DRIVE_CLIENT_SECRET") or "").strip()
    rtok = (env.get("GOOGLE_DRIVE_REFRESH_TOKEN") or "").strip()
    if cid and csec and rtok:
        body = urlencode({
            "client_id": cid,
            "client_secret": csec,
            "refresh_token": rtok,
            "grant_type": "refresh_token",
        }).encode("utf-8")
        req = Request(
            "https://oauth2.googleapis.com/token",
            data=body,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        with transport(req, timeout=12) as resp:
            data = json.loads(resp.read(65536).decode("utf-8"))
        return (data.get("access_token") or "").strip()
    return (env.get("GOOGLE_DRIVE_TOKEN") or "").strip()


def search_google_drive(query, env=None, transport=urlopen):
    env = os.environ if env is None else env
    has_oauth = all(
        (env.get(k) or "").strip()
        for k in ("GOOGLE_DRIVE_CLIENT_ID", "GOOGLE_DRIVE_CLIENT_SECRET", "GOOGLE_DRIVE_REFRESH_TOKEN")
    )
    if not has_oauth and not (env.get("GOOGLE_DRIVE_TOKEN") or "").strip():
        return {"source": "Google Drive", "configured": False, "items": []}
    token = _google_drive_access_token(env, transport=transport)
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


def trigger_n8n_webhook(event, payload=None, env=None, transport=urlopen):
    env = os.environ if env is None else env
    url = (env.get("N8N_WEBHOOK_URL") or "").strip()
    if not url:
        return {"ok": False, "configured": False, "error": "n8n_not_configured"}
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.netloc:
        raise ValueError("N8N_WEBHOOK_URL must use https://")
    headers = {"User-Agent": "jarvis-coipo-v02"}
    token = (env.get("N8N_WEBHOOK_TOKEN") or "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    body = {"event": str(event or "")[:80], "payload": payload if isinstance(payload, dict) else {}}
    data = _post_json(url, headers, body, transport=transport)
    return {"ok": True, "configured": True, "response": data}


def capabilities(env=None):
    env = os.environ if env is None else env
    has_gdrive_oauth = all(
        (env.get(k) or "").strip()
        for k in ("GOOGLE_DRIVE_CLIENT_ID", "GOOGLE_DRIVE_CLIENT_SECRET", "GOOGLE_DRIVE_REFRESH_TOKEN")
    )
    return {
        "web_search": True,
        "claude": bool((env.get("ANTHROPIC_API_KEY") or env.get("ANTHROPIC_APY_KEY") or "").strip()),
        "openai": bool((env.get("OPENAI_API_KEY") or "").strip()),
        "deepseek": bool((env.get("DEEPSEEK_API_KEY") or "").strip()),
        "perplexity": bool((env.get("PERPLEXITY_API_KEY") or "").strip()),
        "google_drive": bool((env.get("GOOGLE_DRIVE_TOKEN") or "").strip() or has_gdrive_oauth),
        "onedrive": bool((env.get("ONEDRIVE_ACCESS_TOKEN") or "").strip()),
        "dropbox": bool((env.get("DROPBOX_ACCESS_TOKEN") or "").strip()),
        "groq": bool((env.get("GROQ_API_KEY") or "").strip()),
        "n8n": bool((env.get("N8N_WEBHOOK_URL") or "").strip()),
        "zapier": bool((env.get("ZAPIER_WEBHOOK_URL") or "").strip()),
        "zapier_mcp": bool((env.get("ZAPIER_MCP_TOKEN") or "").strip()),
        "hubspot": bool((env.get("HUBSPOT_ACCESS_TOKEN") or "").strip()),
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
