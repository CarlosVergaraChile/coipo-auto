import base64
from concurrent.futures import ThreadPoolExecutor
import hashlib
import threading
import unittest

from pmoa import jarvis_coordination, jarvis_github
from pmoa.jarvis_server import JarvisApp


class ContentsStore:
    def __init__(self):
        self.raw = b'{"modes":{},"queue":[]}'
        self.lock = threading.Lock()
        self.first_writes = threading.Barrier(2)
        self.attempts = 0

    def __call__(self, method, path, token, body=None):
        if method == "GET" and "/issues/" in path:
            number = int(path.rsplit("/", 1)[1])
            return 200, {"number": number, "state": "open" if number == 83 else "closed"}
        if method == "PUT":
            with self.lock:
                self.attempts += 1
                attempt = self.attempts
            if attempt <= 2:
                self.first_writes.wait(timeout=5)
        with self.lock:
            sha = hashlib.sha1(self.raw).hexdigest()
            if method == "GET":
                return 200, {"content": base64.b64encode(self.raw).decode(), "sha": sha}
            if sha != body["sha"]:
                raise jarvis_github.GitHubRequestError(409, "stale")
            self.raw = base64.b64decode(body["content"])
            return 200, {}


class CoordinationTest(unittest.TestCase):
    def setUp(self):
        self.contents = ContentsStore()
        self.env = {"JARVIS_COORDINATION_BRANCH": "jarvis-coordination", "JARVIS_GITHUB_TOKEN": "test"}

    def app(self):
        return JarvisApp(env=self.env, coordination_store=jarvis_coordination.CoordinationStore(
            self.env, request=self.contents,
        ))

    def test_concurrent_duplicate_and_restart(self):
        body = {"action": "enqueue", "issue_number": 83}
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda app: app.handle_orchestra(body), [self.app(), self.app()]))
        self.assertEqual([status for status, _ in results], [200, 200])
        self.assertEqual(sorted(result["changed"] for _, result in results), [False, True])
        self.assertEqual(self.app().handle_orchestra()[1]["orchestra"]["queue"], [
            {"issue_number": 83, "status": "queued"},
        ])

    def test_different_concurrent_writes_and_modes(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(self.app().handle_orchestra, [
                {"action": "update_agent", "agent_id": "dot", "mode": "OFF"},
                {"action": "enqueue", "issue_number": 83},
            ]))
        self.assertEqual([result[0] for result in results], [200, 200])
        orchestra = self.app().handle_orchestra()[1]["orchestra"]
        dot = next(agent for agent in orchestra["agents"] if agent["id"] == "dot")
        self.assertEqual(dot["mode"], "OFF")
        self.assertIsNone(dot["remaining_quota"])
        self.assertEqual(orchestra["queue"][0]["issue_number"], 83)

    def test_missing_or_corrupt_persistence_fails_closed(self):
        self.contents.raw = b'{}'
        self.assertEqual(self.app().handle_orchestra()[0], 503)
        self.assertEqual(self.app().handle_orchestra({"action": "enqueue", "issue_number": 83})[0], 503)
        self.assertEqual(self.contents.attempts, 0)
        self.env["JARVIS_COORDINATION_BRANCH"] = "main"
        self.assertEqual(self.app().handle_orchestra()[1]["error"], "coordination_not_configured")

    def test_rejects_untyped_input(self):
        self.assertEqual(self.app().handle_orchestra({"action": "enqueue", "issue_number": True})[0], 400)
        self.assertEqual(self.app().handle_orchestra({"action": "update_agent", "agent_id": []})[0], 400)

    def test_does_not_enqueue_a_closed_issue(self):
        result = self.app().handle_orchestra({"action": "enqueue", "issue_number": 82})
        self.assertEqual(result, (400, {"ok": False, "error": "issue_not_open"}))
        self.assertEqual(self.contents.attempts, 0)

    def test_conflict_retry_is_bounded(self):
        calls = []

        def always_conflicts(method, *args, **kwargs):
            calls.append(method)
            if method == "PUT":
                raise jarvis_github.GitHubRequestError(409, "stale")
            return self.contents(method, *args, **kwargs)

        store = jarvis_coordination.CoordinationStore(self.env, request=always_conflicts)
        app = JarvisApp(env=self.env, coordination_store=store)
        self.assertEqual(app.handle_orchestra({"action": "enqueue", "issue_number": 83})[0], 409)
        self.assertEqual(calls, ["GET", "GET", "PUT", "GET", "PUT", "GET", "PUT"])
