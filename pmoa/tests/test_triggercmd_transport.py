import io
import json
import tempfile
import unittest
from pathlib import Path
from urllib.error import HTTPError

from pmoa import triggercmd_transport as tc

ENV = {"COIPO_TRIGGERCMD_ENABLED": "1", "TRIGGERCMD_TOKEN": "fake-secret",
       "COIPO_TRIGGERCMD_COMPUTER": "test-computer", "COIPO_TRIGGERCMD_FIXED_COMMAND": "Fixed-test",
       "COIPO_TRIGGERCMD_APPROVAL_ID": "human-001"}


class Fake:
    def __init__(self, token):
        self.token = token
    def call(self, name, args):
        if name == "run_command":
            assert args == {"computer": "test-computer", "command": "Fixed-test", "timeoutSeconds": 0}
            return {"content": [{"type": "text", "text": "Triggered.\nrunId: 123456789abcdef\n"}]}
        assert name == "get_run_result"
        assert args == {"runId": "123456789abcdef", "timeoutSeconds": 0}
        return {"content": [{"type": "text", "text": "result fake-secret"}]}


class TestTransport(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.path = Path(self.directory.name)
        self.addCleanup(self.directory.cleanup)

    def test_disabled(self):
        with self.assertRaisesRegex(tc.TransportError, "disabled"):
            tc.dispatch({}, self.path, Fake)
        self.assertFalse(list(self.path.iterdir()))

    def test_fixed_and_once_and_result(self):
        response = tc.dispatch(ENV, self.path, Fake)
        self.assertEqual(response["state"], "submitted_not_completed")
        self.assertEqual(response["runId"], "123456789abcdef")
        with self.assertRaisesRegex(tc.TransportError, "reserved"):
            tc.dispatch(ENV, self.path, Fake)
        result = tc.read_result(ENV, self.path, Fake)
        self.assertNotIn("fake-secret", json.dumps(result))
        self.assertIn("[REDACTED]", json.dumps(result))

    def test_uncertain_no_retry(self):
        class Uncertain(Fake):
            def call(self, name, args):
                raise tc.TransportError("network_error")
        with self.assertRaisesRegex(tc.TransportError, "network_error"):
            tc.dispatch(ENV, self.path, Uncertain)
        with self.assertRaisesRegex(tc.TransportError, "reserved"):
            tc.dispatch(ENV, self.path, Fake)
        with self.assertRaisesRegex(tc.TransportError, "ambiguous"):
            tc.read_result(ENV, self.path, Fake)

    def test_result_without_dispatch(self):
        with self.assertRaisesRegex(tc.TransportError, "no_valid"):
            tc.read_result(ENV, self.path, Fake)

    def test_sse_and_json(self):
        self.assertTrue(tc._parse(b'data: {"id":2,"result":{"ok":true}}\n', "text/event-stream", 2)["result"]["ok"])
        with self.assertRaises(tc.TransportError):
            tc._parse(b'{"id":3}', "application/json", 2)

    def test_http_failure_no_secret(self):
        def transport(req, timeout):
            self.assertEqual(req.full_url, tc.URL)
            raise HTTPError(tc.URL, 401, "bad", {}, io.BytesIO(b"fake-secret"))
        with self.assertRaisesRegex(tc.TransportError, "^http_401$"):
            tc.Client("fake-secret", transport).connect()

    def test_mcp_wire(self):
        requests = []
        class Response:
            def __init__(self, data, headers):
                self.data = data
                self.headers = headers
            def __enter__(self): return self
            def __exit__(self, *args): return None
            def read(self, n): return self.data
        def transport(req, timeout):
            payload = json.loads(req.data)
            requests.append(payload)
            if payload["method"] == "initialize":
                return Response(b'{"id":1,"result":{"protocolVersion":"2025-03-26"}}', {"Mcp-Session-Id":"sid"})
            self.assertEqual(req.get_header("Mcp-session-id"), "sid")
            if payload["method"] == "notifications/initialized":
                return Response(b"", {})
            return Response(b'{"id":2,"result":{"content":[]}}', {})
        tc.Client("fake-secret", transport).call("run_command", {"command": "fixed"})
        self.assertEqual([r["method"] for r in requests], ["initialize", "notifications/initialized", "tools/call"])


if __name__ == "__main__":
    unittest.main()
