"""Integration probe against a disposable local board with a simulated GitHub."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from urllib.error import HTTPError
from uuid import uuid4

from pmoa.paperclip import Board, api, provision
from pmoa.tests.test_jarvis_mailbox import MailboxE2E


def check():
    health = api("/health")
    assert health["status"] == "ok" and health["version"] == "2026.1207.0"
    board = Board(provision("COIPO " + uuid4().hex[:8]))
    record = {"issue_number": 104, "attempt": 1}
    ticket = board.claim(record, {"priority": "low"})
    assert ticket["status"] == "in_progress"
    ticket = board.claim(dict(record, attempt=2), {"priority": "critical"})
    assert ticket["priority"] == "critical"
    path = "/issues/" + ticket["id"]
    api(path + "/release", {})

    def compete(agent):
        try:
            return api(path + "/checkout", {"agentId": board.agents[agent],
                                            "expectedStatuses": ["todo"]})["status"]
        except HTTPError as error:
            if error.code != 409:
                raise
            return "conflict"

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(compete, ["gemini", "codex"])) == ["conflict", "in_progress"]
    fixture = MailboxE2E()
    fixture.setUp()
    gate = Barrier(2)

    def verify():
        gate.wait(timeout=15)
        return fixture.verify()

    worker = fixture.worker(verify)
    worker.board = board
    first, second = fixture.send("first"), fixture.send("second")
    board.dispatch(worker, [first, second])
    worker.process(*fixture.send("first"))
    assert fixture.calls == 2
    for number, _ in (first, second):
        reports = fixture.reports(number)
        assert [r["status"] for r in reports] == ["accepted", "completed"]
        issue_id = reports[-1]["evidence"]["paperclip_id"]
        assert api("/issues/" + issue_id)["status"] == "done"
    print(issue_id)


if __name__ == "__main__":
    try:
        check()
    except HTTPError as exc:
        print(exc.code, exc.read()[:350])
        raise
