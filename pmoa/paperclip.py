from pmoa import agent_catalog
"""Trusted local Paperclip board. GitHub owns admission, leases and final results."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
import threading
from uuid import UUID
from urllib.parse import urlencode, urlsplit
from urllib.request import ProxyHandler, Request, build_opener

PRIORITIES = ("critical", "high", "medium", "low")
DEFAULT_API_URL = "http://127.0.0.1:3100/api"
DEFAULT_AGENTS = agent_catalog.PAPERCLIP_AGENTS
_LOOPBACK_OPENER = build_opener(ProxyHandler({}))


def priority(body):
    value = body.get("priority")
    return value if value in PRIORITIES else "medium"


def _resolve_api_url(base_url=None):
    url = (base_url or os.environ.get("JARVIS_PAPERCLIP_URL") or DEFAULT_API_URL).strip().rstrip("/")
    parsed = urlsplit(url)
    if parsed.scheme != "http" or parsed.hostname not in ("127.0.0.1", "localhost"):
        raise ValueError("Paperclip API URL must use loopback http://127.0.0.1 or http://localhost")
    return url


def api(path, payload=None, method=None, base_url=None):
    data = None if payload is None else json.dumps(payload).encode()
    request = Request(_resolve_api_url(base_url) + path, data, method=method,
                      headers={"Content-Type": "application/json"})
    with _LOOPBACK_OPENER.open(request, timeout=15) as response:
        return json.load(response)


class Board:
    def __init__(self, company, base_url=None):
        self.base_url = base_url
        self._lock = threading.Lock()
        self.path = "/companies/" + str(UUID(company))
        self.agents = {item["name"]: item["id"] for item in api(self.path + "/agents", base_url=self.base_url)}

    def ensure_agent(self, agent_name):
        name = agent_name or "github-actions"
        with self._lock:
            if name in self.agents:
                return self.agents[name]
            refreshed = {item["name"]: item["id"] for item in api(self.path + "/agents", base_url=self.base_url)}
            self.agents.update(refreshed)
            if name in self.agents:
                return self.agents[name]
            created = api(self.path + "/agents", {
                "name": name, "role": "engineer", "adapterType": "process",
                "adapterConfig": {"command": "/usr/bin/false"},
                "runtimeConfig": {"heartbeat": {"enabled": False, "wakeOnDemand": False}},
            }, base_url=self.base_url)
            self.agents[name] = created["id"]
            return created["id"]

    def claim(self, record, body):
        number = record["issue_number"]
        title = f"COIPO GitHub #{number}"
        path = self.path + "/issues"
        matches = [x for x in api(path + "?" + urlencode({"q": title}), base_url=self.base_url) if x["title"] == title]
        if len(matches) > 1:
            raise RuntimeError("Ambiguous Paperclip issue")
        fields = {"priority": priority(body)}
        if matches:
            issue = matches[0]
            if issue["status"] == "in_progress" and record["attempt"] > 1:
                api("/issues/" + issue["id"] + "/release", {}, base_url=self.base_url)
            elif issue["status"] != "todo":
                raise RuntimeError("Unexpected Paperclip state")
            api("/issues/" + issue["id"], fields, "PATCH", base_url=self.base_url)
        else:
            issue = api(path, dict(fields, title=title, status="todo",
                                   description=f"https://github.com/CarlosVergaraChile/coipo-auto/issues/{number}"),
                        base_url=self.base_url)
        agent_id = self.ensure_agent(record.get("agent") or "github-actions")
        return api("/issues/" + issue["id"] + "/checkout", {
            "agentId": agent_id,
            "expectedStatuses": ["todo"],
        }, base_url=self.base_url)

    def release(self, issue_id):
        path = "/issues/" + str(UUID(issue_id))
        issue = api(path, base_url=self.base_url)
        if issue["companyId"] != self.path.split("/")[-1]:
            raise RuntimeError("Wrong Paperclip company")
        if issue["status"] == "in_progress":
            return api(path + "/release", {}, base_url=self.base_url)
        return issue

    def finish(self, issue_id, result):
        status = "done" if result["status"] == "completed" else "blocked"
        path = "/issues/" + str(UUID(issue_id))
        issue = api(path, base_url=self.base_url)
        if issue["companyId"] != self.path.split("/")[-1]:
            raise RuntimeError("Wrong Paperclip company")
        if issue["status"] != status:
            return api(path, {"status": status}, "PATCH", base_url=self.base_url)
        return issue

    def dispatch(self, worker, tasks):
        ordered = sorted(tasks, key=lambda item: PRIORITIES.index(priority(item[1])))
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(lambda item: worker.process(*item), ordered))


def provision(name, base_url=None, agents=DEFAULT_AGENTS):
    company = api("/companies", {"name": name, "requireBoardApprovalForNewAgents": False}, base_url=base_url)
    for agent in agents:
        api("/companies/" + company["id"] + "/agents", {
            "name": agent, "role": "engineer", "adapterType": "process",
            "adapterConfig": {"command": "/usr/bin/false"},
            "runtimeConfig": {"heartbeat": {"enabled": False, "wakeOnDemand": False}},
        }, base_url=base_url)
    return company["id"]
