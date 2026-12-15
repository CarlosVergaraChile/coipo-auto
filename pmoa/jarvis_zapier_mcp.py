"""Zapier MCP Streamable HTTP client for JARVIS (stdlib-only)."""

import json
import os
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

DEFAULT_ZAPIER_MCP_URL = "https://mcp.zapier.com/api/v1/connect"


def zapier_mcp_token(env=None):
    env = os.environ if env is None else env
    return (env.get("ZAPIER_MCP_TOKEN") or "").strip()


def zapier_mcp_url(env=None):
    env = os.environ if env is None else env
    raw = (env.get("ZAPIER_MCP_URL") or DEFAULT_ZAPIER_MCP_URL).strip()
    parsed = urlparse(raw)
    if parsed.scheme != "https" or not parsed.netloc:
        raise ValueError("ZAPIER_MCP_URL must use https://")
    return raw


def _parse_mcp_body(raw_bytes, content_type=""):
    text = (raw_bytes or b"").decode("utf-8", errors="replace").strip()
    if not text:
        return {}
    if "text/event-stream" in (content_type or "").lower() or text.startswith("event:") or text.startswith("data:"):
        last_obj = {}
        for line in text.splitlines():
            line = line.strip()
            if line.startswith("data:"):
                payload_str = line[5:].strip()
                if not payload_str or payload_str == "[DONE]":
                    continue
                try:
                    parsed = json.loads(payload_str)
                    if isinstance(parsed, dict):
                        last_obj = parsed
                except Exception:
                    continue
        if last_obj:
            return last_obj
    return json.loads(text)


def _rpc_post(url, token, payload, *, session_id=None, transport=urlopen, timeout=20):
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "Authorization": f"Bearer {token}",
        "User-Agent": "jarvis-coipo-v02",
    }
    if session_id:
        headers["Mcp-Session-Id"] = session_id
    req = Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with transport(req, timeout=timeout) as resp:
            ctype = resp.headers.get("Content-Type", "") if getattr(resp, "headers", None) else ""
            new_sid = resp.headers.get("Mcp-Session-Id") if getattr(resp, "headers", None) else None
            raw = resp.read(1048576)
            data = _parse_mcp_body(raw, ctype)
            return data, (new_sid or session_id)
    except HTTPError as exc:
        detail = exc.read(2048).decode("utf-8", errors="replace") if hasattr(exc, "read") else ""
        raise RuntimeError(f"Zapier MCP HTTP {exc.code}: {detail[:300]}") from None
    except URLError as exc:
        raise RuntimeError(f"Zapier MCP network error: {exc.reason}") from None


def _open_session(url, token, transport=urlopen, timeout=15):
    init_payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "jarvis-coipo", "version": "0.2"},
        },
    }
    init_res, sid = _rpc_post(url, token, init_payload, transport=transport, timeout=timeout)
    if isinstance(init_res, dict) and init_res.get("error"):
        raise RuntimeError(f"Zapier MCP init error: {init_res['error']}")
    try:
        _rpc_post(
            url,
            token,
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            session_id=sid,
            transport=transport,
            timeout=timeout,
        )
    except Exception:
        pass
    return sid


def list_tools(env=None, transport=urlopen, timeout=15):
    token = zapier_mcp_token(env)
    if not token:
        return {"ok": False, "configured": False, "tools": []}
    url = zapier_mcp_url(env)
    sid = _open_session(url, token, transport=transport, timeout=timeout)
    res, _ = _rpc_post(
        url,
        token,
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        session_id=sid,
        transport=transport,
        timeout=timeout,
    )
    if isinstance(res, dict) and res.get("error"):
        raise RuntimeError(f"Zapier MCP tools/list error: {res['error']}")
    raw_tools = ((res or {}).get("result") or {}).get("tools") or []
    tools = [
        {
            "name": str(t.get("name") or ""),
            "description": str(t.get("description") or "")[:240],
        }
        for t in raw_tools
        if isinstance(t, dict) and t.get("name")
    ]
    return {"ok": True, "configured": True, "tools": tools}


def call_tool(tool_name, arguments=None, env=None, transport=urlopen, timeout=25):
    token = zapier_mcp_token(env)
    if not token:
        return {"ok": False, "configured": False, "error": "zapier_mcp_not_configured"}
    url = zapier_mcp_url(env)
    sid = _open_session(url, token, transport=transport, timeout=timeout)
    res, _ = _rpc_post(
        url,
        token,
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": str(tool_name),
                "arguments": arguments if isinstance(arguments, dict) else {},
            },
        },
        session_id=sid,
        transport=transport,
        timeout=timeout,
    )
    if isinstance(res, dict) and res.get("error"):
        raise RuntimeError(f"Zapier MCP tools/call error: {res['error']}")
    result = (res or {}).get("result") or {}
    return {
        "ok": not bool(result.get("isError")),
        "configured": True,
        "result": result,
    }
