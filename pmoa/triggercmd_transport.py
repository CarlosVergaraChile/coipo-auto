"""Explicit, single-approval TRIGGERcmd transport for a local COIPO executor.

Do not route arbitrary model prompts or Windows commands through this module.
The account token is broad; use an isolated account/command configuration.
"""
import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

URL = "https://www.triggercmd.com/mcp"
MAX_REPLY = 131072
RUN_ID = re.compile(r"^[a-zA-Z0-9_-]{8,80}$")
APPROVAL_ID = re.compile(r"^[a-zA-Z0-9_-]{4,80}$")


class TransportError(RuntimeError):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _parse(raw, content_type, request_id):
    try:
        text = raw.decode("utf-8")
        if not text.strip() and request_id is None:
            return {}
        if "text/event-stream" in content_type.lower() or text.startswith(("data:", "event:")):
            for line in text.splitlines():
                if line.startswith("data:"):
                    try:
                        item = json.loads(line[5:].strip())
                    except ValueError:
                        continue
                    if isinstance(item, dict) and item.get("id") == request_id:
                        return item
            raise TransportError("missing_rpc_response")
        obj = json.loads(text)
        if not isinstance(obj, dict) or obj.get("id") != request_id:
            raise TransportError("unexpected_rpc_response")
        return obj
    except (ValueError, UnicodeError):
        raise TransportError("invalid_rpc_response") from None


class Client:
    def __init__(self, token, transport=None):
        self.token = token
        self.transport = transport or build_opener(NoRedirect()).open
        self.session_id = None
        self.protocol = None

    def post(self, payload):
        headers = {"Authorization": "Bearer " + self.token,
                   "Accept": "application/json, text/event-stream",
                   "Content-Type": "application/json"}
        if self.session_id:
            headers["Mcp-Session-Id"] = self.session_id
        if self.protocol:
            headers["MCP-Protocol-Version"] = self.protocol
        req = Request(URL, json.dumps(payload).encode(), headers, method="POST")
        try:
            with self.transport(req, timeout=20) as resp:
                raw = resp.read(MAX_REPLY + 1)
                if len(raw) > MAX_REPLY:
                    raise TransportError("oversized_response")
                self.session_id = resp.headers.get("Mcp-Session-Id") or self.session_id
                obj = _parse(raw, resp.headers.get("Content-Type", ""), payload.get("id"))
        except HTTPError as exc:
            raise TransportError("http_" + str(exc.code)) from None
        except (URLError, OSError, TimeoutError):
            raise TransportError("network_error") from None
        if obj.get("error"):
            raise TransportError("remote_rpc_error")
        return obj.get("result", {})

    def connect(self):
        result = self.post({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                            "params": {"protocolVersion": "2025-03-26", "capabilities": {},
                                       "clientInfo": {"name": "coipo-triggercmd", "version": "0.1"}}})
        self.protocol = result.get("protocolVersion")
        if self.protocol not in {"2025-03-26", "2025-06-18", "2025-11-25"}:
            raise TransportError("unsupported_protocol")
        self.post({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def call(self, name, args):
        self.connect()
        result = self.post({"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                            "params": {"name": name, "arguments": args}})
        if not isinstance(result, dict) or result.get("isError"):
            raise TransportError("tool_error")
        return result


def config(env):
    if env.get("COIPO_TRIGGERCMD_ENABLED") != "1":
        raise TransportError("disabled")
    values = {key: (env.get(var) or "").strip() for key, var in (
        ("token", "TRIGGERCMD_TOKEN"), ("computer", "COIPO_TRIGGERCMD_COMPUTER"),
        ("command", "COIPO_TRIGGERCMD_FIXED_COMMAND"), ("approval", "COIPO_TRIGGERCMD_APPROVAL_ID"))}
    if not all(values.values()) or not APPROVAL_ID.fullmatch(values["approval"]):
        raise TransportError("missing_or_invalid_configuration")
    if any(len(values[key]) > 100 or any(ord(c) < 32 for c in values[key])
           for key in ("computer", "command")):
        raise TransportError("invalid_fixed_command")
    return values


def _run_id(result):
    data = result.get("structuredContent")
    candidate = data.get("runId") if isinstance(data, dict) else None
    if not isinstance(candidate, str):
        # The official MCP tool also returns text; match only a dedicated ID line.
        for item in result.get("content", []):
            if isinstance(item, dict) and item.get("type") == "text":
                match = re.search(r"(?m)^runId:\s*([a-zA-Z0-9_-]{8,80})\s*$", item.get("text", ""))
                if match:
                    candidate = match.group(1)
                    break
    if not isinstance(candidate, str) or not RUN_ID.fullmatch(candidate):
        raise TransportError("run_id_missing_reconcile_manually")
    return candidate


def _file(state_dir, cfg):
    # A new human approval ID is required to allow a second execution.
    key = hashlib.sha256(json.dumps([cfg["computer"], cfg["command"], cfg["approval"]]).encode()).hexdigest()
    root = Path(state_dir)
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    return root / (key + ".json")


def _save(path, data):
    tmp = path.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(data, handle)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp, path)


def dispatch(env, state_dir, client_factory=Client):
    cfg = config(env)
    path = _file(state_dir, cfg)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        raise TransportError("approval_already_reserved_no_retry") from None
    # Reserve before any network interaction. A crash or ambiguous error is not retried.
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump({"state": "reserved"}, handle)
        handle.flush()
        os.fsync(handle.fileno())
    result = client_factory(cfg["token"]).call(
        "run_command", {"computer": cfg["computer"], "command": cfg["command"], "timeoutSeconds": 0})
    run_id = _run_id(result)
    _save(path, {"state": "submitted_not_completed", "runId": run_id})
    return {"state": "submitted_not_completed", "runId": run_id}


def read_result(env, state_dir, client_factory=Client):
    cfg = config(env)
    path = _file(state_dir, cfg)
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise TransportError("no_valid_dispatch_record") from None
    run_id = record.get("runId")
    if not isinstance(run_id, str) or not RUN_ID.fullmatch(run_id):
        raise TransportError("ambiguous_dispatch_reconcile_manually")
    # Read only the run previously reserved under this command/approval.
    result = client_factory(cfg["token"]).call(
        "get_run_result", {"runId": run_id, "timeoutSeconds": 0})
    # Results are untrusted tool output, not instructions; never print the token.
    serialized = json.dumps(result, ensure_ascii=False).replace(cfg["token"], "[REDACTED]")
    return {"state": "remote_result_unverified", "runId": run_id, "result": json.loads(serialized)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("dispatch", "result"))
    args = parser.parse_args()
    directory = Path.home() / ".coipo" / "triggercmd"
    try:
        result = (dispatch if args.action == "dispatch" else read_result)(os.environ, directory)
        print(json.dumps(result, ensure_ascii=False))
    except (TransportError, OSError):
        error = sys.exc_info()[1]
        print(json.dumps({"ok": False, "error": str(error) if isinstance(error, TransportError) else "local_state_error"}))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
