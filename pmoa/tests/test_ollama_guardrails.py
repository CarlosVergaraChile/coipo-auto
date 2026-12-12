"""Unit tests for pmoa.ollama_guardrails without requiring a live Ollama daemon."""

import io
import json
import os
import unittest
from unittest import mock
from urllib.error import URLError
from urllib.request import ProxyHandler, Request

from pmoa.agent_mailbox import PROTOCOL
from pmoa import ollama_guardrails as og


class _MockResponse:
    def __init__(self, payload):
        self._stream = io.BytesIO(json.dumps(payload).encode("utf-8"))

    def read(self, amt=-1):
        return self._stream.read(amt)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class _MockOpener:
    def __init__(self, handler):
        self.handler = handler
        self.requests = []

    def open(self, req, timeout=None):
        body = json.loads(req.data.decode("utf-8")) if req.data else None
        self.requests.append({"url": req.full_url, "method": req.get_method(), "timeout": timeout, "body": body})
        result = self.handler(req, body)
        if isinstance(result, Exception):
            raise result
        return _MockResponse(result)


class LoopbackSecurityTests(unittest.TestCase):
    def test_accepts_loopback_hosts(self):
        self.assertEqual(og.validate_ollama_url("http://127.0.0.1:11434"), "http://127.0.0.1:11434")
        self.assertEqual(og.validate_ollama_url("http://localhost:11434/"), "http://localhost:11434")
        self.assertEqual(og.validate_ollama_url("http://LOCALHOST:11434"), "http://localhost:11434")
        self.assertEqual(og.validate_ollama_url("http://127.0.0.1"), "http://127.0.0.1")

    def test_rejects_exposed_lan_and_remote_urls(self):
        bad_urls = [
            "http://0.0.0.0:11434",
            "http://192.168.1.25:11434",
            "http://10.0.0.2:11434",
            "http://127.0.0.2:11434",
            "http://[::1]:11434",
            "https://127.0.0.1:11434",
            "https://ollama.example.com",
            "http://user:pass@127.0.0.1:11434",
            "http://127.0.0.1:11434/api/generate",
            "http://127.0.0.1:11434?x=1",
            "",
            None,
        ]
        for url in bad_urls:
            with self.assertRaises(ValueError, msg=f"Expected rejection for {url!r}"):
                og.validate_ollama_url(url)

    def test_direct_opener_bypasses_proxies(self):
        with mock.patch.dict(os.environ, {"HTTP_PROXY": "http://192.0.2.1:8888", "http_proxy": "http://192.0.2.1:8888"}):
            opener = og._direct_opener()
        proxy_handlers = [h for h in opener.handlers if isinstance(h, ProxyHandler)]
        self.assertTrue(all(h.proxies == {} for h in proxy_handlers))
        req = Request("http://127.0.0.1:11434/api/tags")
        for handler in opener.process_request.get("http", []):
            req = handler.http_request(req)
        self.assertEqual(req.host, "127.0.0.1:11434")


class DeterministicCalcTests(unittest.TestCase):
    def test_valid_arithmetic_expressions(self):
        self.assertEqual(og.deterministic_calc("2 + 3 * 4"), 14)
        self.assertEqual(og.deterministic_calc("(100 - 25) / 3"), 25.0)
        self.assertEqual(og.deterministic_calc("17 // 5 + 17 % 5"), 5)
        self.assertEqual(og.deterministic_calc("-2 ** 4 + +3"), -13)
        self.assertAlmostEqual(og.deterministic_calc("1250 * 0.19"), 237.5)

    def test_rejects_code_injection_and_non_numeric_literals(self):
        unsafe = [
            "__import__('os').system('echo pwned')",
            "open('secret.txt').read()",
            "eval('1+1')",
            "(lambda x: x + 1)(2)",
            "abs(-5)",
            "[1, 2, 3]",
            "'123'",
            "True + 1",
            "x + 2",
            "",
            "1 / 0",
        ]
        for expr in unsafe:
            with self.assertRaises(ValueError, msg=f"Expected rejection for {expr!r}"):
                og.deterministic_calc(expr)

    def test_rejects_huge_exponents_and_overflow_risks(self):
        for expr in ("2 ** 5000", "10 ** 101", "2 ** -101", "10000000 ** 11", "1 + " * 40 + "1"):
            with self.assertRaises(ValueError, msg=f"Expected rejection for {expr!r}"):
                og.deterministic_calc(expr)


class MailboxValidationTests(unittest.TestCase):
    def test_valid_task_and_report_envelopes(self):
        task_raw = json.dumps({
            "protocol": PROTOCOL,
            "recipient": "codex",
            "sender": "antigravity",
            "task": "Extract structured metadata",
            "operation": "extract",
            "request_id": "coipo-135_ok",
        })
        res_task = og.validate_mailbox_json(task_raw)
        self.assertTrue(res_task["valid"])
        self.assertEqual(res_task["kind"], "task")
        self.assertEqual(res_task["envelope"]["recipient"], "codex")

        report_raw = json.dumps({
            "protocol": PROTOCOL,
            "agent": "jarvis",
            "status": "completed",
            "evidence": {"sha256": "abc"},
        })
        res_report = og.validate_mailbox_json(report_raw)
        self.assertTrue(res_report["valid"])
        self.assertEqual(res_report["kind"], "report")

    def test_rejects_invalid_envelopes(self):
        invalid_cases = [
            "not json",
            "[]",
            "{}",
            json.dumps({"protocol": "wrong-v1", "recipient": "codex", "sender": "a", "task": "x"}),
            json.dumps({"protocol": PROTOCOL}),
            json.dumps({"protocol": PROTOCOL, "recipient": "codex", "sender": "a"}),
            json.dumps({"protocol": PROTOCOL, "recipient": "codex", "sender": "a", "task": "x", "extra": 1}),
            json.dumps({"protocol": PROTOCOL, "recipient": "codex", "sender": "a", "task": "x", "request_id": "bad id!"}),
            json.dumps({"protocol": PROTOCOL, "agent": "jarvis", "status": "unknown", "evidence": "ok"}),
            json.dumps({"protocol": PROTOCOL, "agent": "jarvis", "status": "completed", "evidence": ""}),
        ]
        for raw in invalid_cases:
            res = og.validate_mailbox_json(raw)
            self.assertFalse(res["valid"], msg=f"Expected invalid for {raw}")
            self.assertIsNotNone(res["error"])


class RoutingTests(unittest.TestCase):
    def test_blocks_carlos_solar_and_unconfirmed_repos(self):
        for kw in (
            {"task": "Review repo", "repo": "CarlosSolar/demo"},
            {"task": "Inspect carlos-solar project", "repo": "CarlosVergaraChile/coipo-auto", "repo_confirmed": True},
            {"task": "Format JSON", "repo": "external/unknown"},
            {"task": "Format JSON", "repo": "CarlosVergaraChile/coipo-auto", "repo_confirmed": False},
        ):
            res = og.classify_and_route(**kw)
            self.assertEqual(res["decision"], "block", msg=f"Expected block for {kw}")

    def test_escalates_critical_security_pr_prod_billing_and_oversized(self):
        escalate_tasks = [
            "Deploy update to Hostinger production",
            "Approve and merge pull request with pmoa:approved",
            "Inspect OAuth token and GEMINI_API_KEY in .env",
            "Perform security vulnerability audit on auth flow",
            "Redesign system architecture and build new orchestrator",
            "Enable paid billing plan and AI credit overage",
            "Run destructive rm -rf cleanup on workspace",
            "x " * 2000,
        ]
        for task in escalate_tasks:
            res = og.classify_and_route(task, repo="CarlosVergaraChile/coipo-auto")
            self.assertEqual(res["decision"], "escalate", msg=f"Expected escalate for {task!r}")
            self.assertEqual(res["target"], "antigravity_or_codex")

    def test_allows_routine_bounded_local_tasks(self):
        res = og.classify_and_route(
            "Extract recipient, sender, and task into coipo-mailbox-v1 JSON",
            repo="CarlosVergaraChile/coipo-auto",
            operation="format_json",
        )
        self.assertEqual(res["decision"], "local_ok")
        self.assertEqual(res["target"], "ollama_local")


class BoundedOllamaRunnerTests(unittest.TestCase):
    def test_bounded_execution_and_payload_options(self):
        valid_body = json.dumps({
            "protocol": PROTOCOL,
            "recipient": "codex",
            "sender": "antigravity",
            "task": "Format status summary",
            "request_id": "req-1",
        })
        opener = _MockOpener(lambda req, body: {
            "response": valid_body,
            "eval_count": 32,
            "eval_duration": 1_000_000_000,
            "total_duration": 1_500_000_000,
            "load_duration": 100_000_000,
            "prompt_eval_count": 24,
            "done_reason": "stop",
        })

        res = og.run_local_ollama_bounded(
            "Return mailbox JSON",
            model="qwen2.5:1.5b",
            repo="CarlosVergaraChile/coipo-auto",
            expect_mailbox_json=True,
            opener=opener,
        )
        self.assertEqual(res["status"], "ok")
        self.assertFalse(res["escalated"])
        self.assertEqual(res["parsed"]["recipient"], "codex")
        self.assertEqual(res["metrics"]["tokens_per_sec"], 32.0)

        sent = opener.requests[0]["body"]
        self.assertEqual(sent["keep_alive"], "2m")
        self.assertEqual(sent["format"], "json")
        self.assertFalse(sent["stream"])
        self.assertEqual(sent["options"]["num_ctx"], 2048)
        self.assertEqual(sent["options"]["num_thread"], 4)
        self.assertEqual(sent["options"]["num_predict"], 200)

    def test_blocks_or_escalates_before_http_call(self):
        opener = _MockOpener(lambda req, body: AssertionError("HTTP should not be called"))

        blocked = og.run_local_ollama_bounded("Check", repo="CarlosSolar/x", opener=opener)
        self.assertEqual(blocked["status"], "blocked")
        self.assertEqual(opener.requests, [])

        escalated = og.run_local_ollama_bounded(
            "Deploy to Cloud Run production",
            repo="CarlosVergaraChile/coipo-auto",
            opener=opener,
        )
        self.assertEqual(escalated["status"], "escalated")
        self.assertTrue(escalated["escalated"])
        self.assertEqual(opener.requests, [])

        with self.assertRaises(ValueError):
            og.run_local_ollama_bounded("Routine summary", base_url="http://0.0.0.0:11434", opener=opener)

    def test_escalates_on_schema_violation_or_network_failure(self):
        bad_schema_opener = _MockOpener(lambda req, body: {"response": '{"protocol":"wrong"}', "eval_count": 5})
        res_bad = og.run_local_ollama_bounded(
            "Return mailbox JSON",
            repo="CarlosVergaraChile/coipo-auto",
            expect_mailbox_json=True,
            opener=bad_schema_opener,
        )
        self.assertEqual(res_bad["status"], "escalated")
        self.assertTrue(res_bad["escalated"])
        self.assertTrue(res_bad["reason"].startswith("schema_validation_failed:"))

        err_opener = _MockOpener(lambda req, body: URLError("connection refused"))
        res_err = og.run_local_ollama_bounded(
            "Return mailbox JSON",
            repo="CarlosVergaraChile/coipo-auto",
            expect_mailbox_json=True,
            opener=err_opener,
        )
        self.assertEqual(res_err["status"], "escalated")
        self.assertTrue(res_err["escalated"])
        self.assertTrue(res_err["reason"].startswith("local_execution_failed:"))

    def test_benchmark_runner_with_mocked_ollama(self):
        def handler(req, body):
            if req.full_url.endswith("/api/tags"):
                return {
                    "models": [
                        {
                            "name": "qwen2.5:1.5b",
                            "size": 986061892,
                            "capabilities": ["completion", "tools"],
                            "details": {"parameter_size": "1.5B", "quantization_level": "Q4_K_M"},
                        }
                    ]
                }
            if "coipo-mailbox-v1" in body["prompt"]:
                text = json.dumps({
                    "protocol": PROTOCOL,
                    "recipient": "codex",
                    "sender": "antigravity",
                    "task": "Summarize issue 135 guardrail checks",
                    "request_id": "coipo-135-bench",
                })
            else:
                text = json.dumps({"category": "docs", "summary": "Update README typo and test note"})
            return {"response": text, "eval_count": 20, "eval_duration": 1_000_000_000, "total_duration": 1_100_000_000}

        report = og.run_benchmark(opener=_MockOpener(handler))
        self.assertEqual(report["deterministic_checks"]["passed"], report["deterministic_checks"]["total"])
        self.assertEqual(report["installed_models"], ["qwen2.5:1.5b"])
        self.assertEqual(report["missing_reference_models"], ["llama3.2:3b"])
        self.assertEqual(report["benchmarks"][0]["summary"]["passed"], 2)


if __name__ == "__main__":
    unittest.main()
