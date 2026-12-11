"""Trusted local Paperclip board. GitHub owns admission, leases and final results."""
from concurrent.futures import ThreadPoolExecutor
import json
from uuid import UUID
from urllib.parse import urlencode
from urllib.request import Request, urlopen

PRIORITIES = ("critical", "high", "medium", "low")


def priority(body):
    value = body.get("priority")
    return value if value in PRIORITIES else "medium"


def api(path, payload=None, method=None):
    data = None if payload is None else json.dumps(payload).encode()
    request = Request("http://127.0.0.1:3100/api" + path, data, method=method,
                      headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=15) as response:
        return json.load(response)


class Board:
    def __init__(self, company):
        self.path = "/companies/" + str(UUID(company))
        self.agents = {item["name"]: item["id"] for item in api(self.path + "/agents")}

    def claim(self, record, body):
        number = record["issue_number"]
        title = f"COIPO GitHub #{number}"
        path = self.path + "/issues"
        matches = [x for x in api(path + "?" + urlencode({"q": title})) if x["title"] == title]
        if len(matches) > 1:
            raise RuntimeError("Ambiguous Paperclip issue")
        fields = {"priority": priority(body)}
        if matches:
            issue = matches[0]
            if issue["status"] == "in_progress" and record["attempt"] > 1:
                api("/issues/" + issue["id"] + "/release", {})
            elif issue["status"] != "todo":
                raise RuntimeError("Unexpected Paperclip state")
            api("/issues/" + issue["id"], fields, "PATCH")
        else:
            issue = api(path, dict(fields, title=title, status="todo",
                                   description=f"https://github.com/CarlosVergaraChile/coipo-auto/issues/{number}"))
        return api("/issues/" + issue["id"] + "/checkout", {
            "agentId": self.agents[record.get("agent", "github-actions")],
            "expectedStatuses": ["todo"],
        })

    def finish(self, issue_id, result):
        status = "done" if result["status"] == "completed" else "blocked"
        path = "/issues/" + str(UUID(issue_id))
        issue = api(path)
        if issue["companyId"] != self.path.split("/")[-1]:
            raise RuntimeError("Wrong Paperclip company")
        if issue["status"] != status:
            return api(path, {"status": status}, "PATCH")
        return issue

    def dispatch(self, worker, tasks):
        ordered = sorted(tasks, key=lambda item: PRIORITIES.index(priority(item[1])))
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(lambda item: worker.process(*item), ordered))


def provision(name):
    company = api("/companies", {"name": name, "requireBoardApprovalForNewAgents": False})
    for agent in ("github-actions", "gemini", "codex", "playwright"):
        api("/companies/" + company["id"] + "/agents", {
            "name": agent, "role": "engineer", "adapterType": "process",
            "adapterConfig": {"command": "/usr/bin/false"},
            "runtimeConfig": {"heartbeat": {"enabled": False, "wakeOnDemand": False}},
        })
    return company["id"]
