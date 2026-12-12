"""Mailbox transport and durable worker tested together without network traffic."""

import base64
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import threading
import unittest

from pmoa import agent_mailbox, jarvis_coordination, jarvis_github, jarvis_mailbox_worker
from pmoa.scripts import run_jarvis_mailbox

ENV = {
    "JARVIS_COORDINATION_BRANCH": "jarvis-coordination",
    "GITHUB_TOKEN": "fixture",
}


class GitHub:
    def __init__(self):
        self.document = b'{"modes":{},"queue":[]}'
        self.issues = {}
        self.comments = {}
        self.lock = threading.Lock()
        self.drop_report = False

    def __call__(self, method, path, token, body=None):
        path = path.split("?", 1)[0]
        with self.lock:
            if path.endswith("/orchestra.json"):
                sha = hashlib.sha1(self.document).hexdigest()
                if method == "GET":
                    return 200, {"sha": sha, "content": base64.b64encode(self.document).decode()}
                if body["sha"] != sha:
                    raise jarvis_github.GitHubRequestError(409, "stale")
                self.document = base64.b64decode(body["content"])
                return 200, {}
            if path.endswith("/comments"):
                number = int(path.split("/")[-2])
                comments = self.comments.setdefault(number, [])
                if method == "GET":
                    return 200, list(comments)
                comments.append({"user": {"login": "github-actions[bot]"}, **body})
                if self.drop_report:
                    self.drop_report = False
                    raise OSError("response lost after delivered")
                return 201, comments[-1]
            if path.endswith("/issues"):
                if method == "GET":
                    return 200, list(self.issues.values())
                number = len(self.issues) + 86
                issue = {**body, "number": number, "state": "open", "user": {"login": "CarlosVergaraChile"}}
                self.issues[number] = issue
                return 201, issue
            return 200, self.issues[int(path.rsplit("/", 1)[1])]


class MailboxE2E(unittest.TestCase):
    def setUp(self):
        self.github = GitHub()
        self.store = jarvis_coordination.CoordinationStore(ENV, request=self.github)
        self.mailbox = agent_mailbox.Mailbox(self.store.repo, self.store.token, request=self.github)
        self.now = 1000
        self.calls = 0

    def verify(self):
        self.calls += 1
        return {"sha": "test-sha"}

    def send(self, request_id=None, task="Verificar"):
        issue = self.mailbox.send("jarvis", task, "chatgpt", operation="verify", request_id=request_id)
        return next(self.mailbox.receive("jarvis", issue_number=issue["number"]))

    def worker(self, handler=None):
        return jarvis_mailbox_worker.Worker(
            self.store, self.mailbox, {"verify": handler or self.verify}, clock=lambda: self.now,
        )

    def reports(self, number):
        return [result["report"] for result in self.mailbox.results(number)]

    def test_operations_from_issues_107_and_108_use_existing_handlers(self):
        handlers = run_jarvis_mailbox.mailbox_handlers("fixture")
        self.assertIs(handlers["verify_repository"], handlers["verify"])
        self.assertIs(handlers["research_catalog"], handlers["research"])

    def test_lost_receipt_does_not_starve_later_requests(self):
        batch = [self.send("first"), self.send("second")]
        self.github.drop_report = True
        with self.assertRaisesRegex(RuntimeError, "issues .86."):
            run_jarvis_mailbox.process_batch(self.worker(), iter(batch))
        self.assertEqual(self.reports(87)[-1]["status"], "completed")
        self.now += jarvis_mailbox_worker.LEASE_SECONDS + 1
        run_jarvis_mailbox.process_batch(self.worker(), batch)
        for number, _ in batch:
            self.assertEqual([r["status"] for r in self.reports(number)], ["accepted", "completed"])
        self.assertEqual(self.calls, 2)

    def test_snapshot_checks_each_reservation_and_fence(self):
        state = {"queue": [], "modes": {}, "mailbox": {}, "mailbox_reservations": {}}
        for number, fence, until in [(1, "valid", 10**12), (2, "old", 10**12), (3, "valid", 1)]:
            key = str(number)
            state["mailbox"][key] = {"issue_number": number, "fence": "valid"}
            state["mailbox_reservations"][key] = {"fence": fence, "until": until}
        queue = jarvis_coordination.snapshot(state)["queue"]
        self.assertEqual([row["status"] for row in queue], ["running", "queued", "queued"])

    def test_receive_dispatch_and_return_with_idempotency(self):
        first = self.send("same")
        second = self.send("same")
        self.worker().process(*first)
        self.worker().process(*first)
        self.worker().process(*second)
        self.assertEqual(self.calls, 1)
        self.assertEqual([item["status"] for item in self.reports(first[0])], ["accepted", "completed"])
        self.assertEqual(self.reports(second[0])[0]["evidence"], {"sha": "test-sha", "duplicate_of": first[0]})

    def test_untrusted_sender_and_request_id_collision(self):
        first = self.send("same")
        second = self.send("same", "Distinto")
        self.github.issues[second[0]]["user"]["login"] = "untrusted"
        self.assertEqual([number for number, _ in self.mailbox.receive("jarvis")], [first[0]])
        self.worker().process(*first)
        self.worker().process(*second)
        self.assertEqual(self.reports(second[0])[0]["evidence"]["reason"], "request_id_collision")
        self.assertEqual(self.calls, 1)

    def test_reservation_blocks_duplicate_but_allows_independent_task(self):
        first, second = self.send(), self.send()
        entered, release = threading.Event(), threading.Event()

        def wait_then_verify():
            entered.set()
            if not release.wait(5):
                raise RuntimeError("test timed out")
            return self.verify()

        with ThreadPoolExecutor(max_workers=2) as executor:
            active = executor.submit(self.worker(wait_then_verify).process, *first)
            try:
                self.assertTrue(entered.wait(5))
                self.worker().process(*first)
                self.assertEqual(self.calls, 0)
                self.worker().process(*second)
                self.assertEqual(self.calls, 1)
            finally:
                release.set()
            active.result(timeout=5)
        self.worker().process(*second)
        self.assertEqual(self.calls, 2)

    def test_expiry_and_fencing(self):
        number, body = self.send()
        worker = self.worker()
        key = jarvis_mailbox_worker.request_key(number, body)
        worker._reserve(key, number, body, "expired")
        self.now += jarvis_mailbox_worker.LEASE_SECONDS + 1
        worker._reserve(key, number, body, "current")
        self.assertFalse(worker._complete(key, "expired", {"status": "completed", "evidence": {}}))
        self.assertTrue(worker._complete(key, "current", {"status": "completed", "evidence": {}}))
        worker.process(number, body)
        self.assertEqual([r["status"] for r in self.reports(number)], ["completed"])

    def test_off_and_lost_ack_recover_without_duplicate(self):
        task = self.send()
        self.store.mutate(lambda state: state["modes"].update(jarvis="OFF") or True)
        self.worker().process(*task)
        self.assertEqual(self.reports(task[0]), [])
        self.store.mutate(lambda state: state["modes"].update(jarvis="AUTO") or True)
        self.github.drop_report = True
        with self.assertRaises(OSError):
            self.worker().process(*task)
        self.now += jarvis_mailbox_worker.LEASE_SECONDS + 1
        self.worker().process(*task)
        self.assertEqual([r["status"] for r in self.reports(task[0])], ["accepted", "completed"])
        self.assertEqual(self.calls, 1)

    def test_browser_dependencies_only_for_eligible_outstanding_work(self):
        task = (88, {"operation": "browser", "task": "Verify browser", "sender": "owner"})
        state = {"modes": {}}
        self.assertTrue(run_jarvis_mailbox.browser_needed(state, [task]))
        state["modes"]["playwright"] = "OFF"
        self.assertFalse(run_jarvis_mailbox.browser_needed(state, [task]))
        state["modes"]["playwright"] = "ON"
        state["mailbox"] = {"issue:88": {"result": {"status": "completed"}}}
        self.assertFalse(run_jarvis_mailbox.browser_needed(state, [task]))

    def test_periodic_review_uses_same_store_and_deduplicates_evidence(self):
        catalog = {"example/repo": {"license": None, "archived": False, "pushed_at": "today"}}
        review = run_jarvis_mailbox.periodic_review(self.store, lambda _token: catalog, self.verify)
        self.assertEqual(review["review_required"], ["example/repo"])
        self.assertEqual(run_jarvis_mailbox.periodic_review(self.store, lambda _token: catalog, self.verify), {})
        state, _ = self.store.read()
        self.assertEqual(state["research"], review)
