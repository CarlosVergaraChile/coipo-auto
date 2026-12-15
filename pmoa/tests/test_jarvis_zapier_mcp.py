import json
from tempfile import TemporaryDirectory
import unittest

from pmoa import jarvis_server, jarvis_sources, jarvis_zapier_mcp


class _FakeHeaders:
    def __init__(self, data):
        self._data = data

    def get(self, key, default=None):
        for k, v in self._data.items():
            if k.lower() == key.lower():
                return v
        return default


class _FakeResp:
    def __init__(self, body, headers=None):
        self._body = body.encode("utf-8")
        self.headers = _FakeHeaders(headers or {})

    def read(self, _n=-1):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class ZapierMcpTests(unittest.TestCase):
    def test_capabilities_reports_zapier_mcp(self):
        self.assertTrue(jarvis_sources.capabilities({"ZAPIER_MCP_TOKEN": "tok"})["zapier_mcp"])
        self.assertFalse(jarvis_sources.capabilities({})["zapier_mcp"])

    def test_list_tools_handles_sse_and_session_id(self):
        seen_sessions = []

        def fake_transport(req, timeout=15):
            seen_sessions.append(req.headers.get("Mcp-session-id"))
            body = json.loads(req.data.decode("utf-8"))
            method = body.get("method")
            if method == "initialize":
                return _FakeResp(
                    json.dumps({"jsonrpc": "2.0", "id": 1, "result": {"protocolVersion": "2025-06-18"}}),
                    {"Content-Type": "application/json", "Mcp-Session-Id": "sid-123"},
                )
            if method == "notifications/initialized":
                return _FakeResp("", {"Content-Type": "application/json"})
            if method == "tools/list":
                sse = 'event: message\ndata: {"jsonrpc": "2.0", "id": 2, "result": {"tools": [{"name": "discover_zapier_actions", "description": "Find actions"}]}}\n\n'
                return _FakeResp(sse, {"Content-Type": "text/event-stream"})
            raise AssertionError(f"unexpected method: {method}")

        res = jarvis_zapier_mcp.list_tools({"ZAPIER_MCP_TOKEN": "secret"}, transport=fake_transport)
        self.assertTrue(res["ok"])
        self.assertEqual(res["tools"][0]["name"], "discover_zapier_actions")
        self.assertEqual(seen_sessions[-1], "sid-123")

    def test_server_blocks_mutating_zapier_call_without_confirm(self):
        with TemporaryDirectory() as tmp:
            app = jarvis_server.JarvisApp(
                env={"JARVIS_ACCESS_TOKEN": "pw", "ZAPIER_MCP_TOKEN": "zmcp"},
                state_file=f"{tmp}/state.json",
                memory_file=f"{tmp}/mem.json",
            )
            st, body = app.handle_zapier_call({"tool": "execute_zapier_write_action", "arguments": {}})
            self.assertEqual(st, 409)
            self.assertEqual(body["error"], "confirmation_required")
