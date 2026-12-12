"""Shared orchestration state on an explicitly configured private GitHub branch."""

import base64
import binascii
import json
import re
import time
from urllib.parse import quote

from pmoa import jarvis_github

AGENTS = (
    "JARVIS", "Dot", "ChatGPT", "Codex", "Gemini CLI", "Gemini", "Claude",
    "Harvest", "DeepSeek", "Grok", "Manus", "Ollama", "OpenHands", "Playwright", "GitHub Actions",
)
AGENT_NAMES = {name.lower().replace(" ", "-"): name for name in AGENTS}
MODES = {"OFF", "AUTO", "ON"}


class Conflict(RuntimeError):
    pass


class InvalidAction(ValueError):
    pass


class CoordinationStore:
    """Use GitHub's contents SHA check to serialize writes across replicas."""

    def __init__(self, env, request=jarvis_github._request):
        self.repo = jarvis_github.github_repo(env)
        self.token = jarvis_github.github_token(env)
        self.branch = env.get("JARVIS_COORDINATION_BRANCH", "").strip()
        self.request = request

    @property
    def configured(self):
        return bool(self.token and re.fullmatch(r"jarvis-coordination(?:-[a-z0-9-]+)?", self.branch))

    @property
    def path(self):
        return f"/repos/{self.repo}/contents/orchestra.json"

    def read(self):
        # Require an existing document. A 404 can also mean a missing ref or access.
        _, document = self.request("GET", f"{self.path}?ref={quote(self.branch, safe='')}", self.token)
        try:
            state = json.loads(base64.b64decode(document["content"]))
            modes = state["modes"]
            queue = state["queue"]
            sha = document["sha"]
            if (not isinstance(modes, dict) or not isinstance(queue, list)
                    or not all(isinstance(mode, str) and mode in MODES for mode in modes.values())
                    or not all(type(issue) is int and issue > 0 for issue in queue)
                    or not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{40}", sha)):
                raise ValueError
        except (KeyError, TypeError, ValueError, binascii.Error) as exc:
            raise RuntimeError("invalid coordination document") from exc
        return state, sha

    def write(self, state, sha):
        body = {
            "message": "Update JARVIS coordination",
            "branch": self.branch,
            "sha": sha,
            "content": base64.b64encode(json.dumps(state, sort_keys=True).encode()).decode(),
        }
        try:
            self.request("PUT", self.path, self.token, body=body)
        except jarvis_github.GitHubRequestError as exc:
            if exc.status == 409:
                raise Conflict from exc
            raise

    def check_issue(self, number):
        try:
            _, issue = self.request("GET", f"/repos/{self.repo}/issues/{number}", self.token)
        except jarvis_github.GitHubRequestError as exc:
            if exc.status == 404:
                raise InvalidAction("issue_not_found") from exc
            raise
        if (not isinstance(issue, dict) or issue.get("number") != number
                or issue.get("state") != "open" or "pull_request" in issue):
            raise InvalidAction("issue_not_open")

    def mutate(self, operation):
        for _ in range(3):
            state, sha = self.read()
            if not operation(state):
                return state, False
            try:
                self.write(state, sha)
                return state, True
            except Conflict:
                continue
        raise Conflict


def snapshot(state):
    queue = {issue: "queued" for issue in state["queue"]}
    legacy = state.get("mailbox_reservation") or {}
    reservations = state.get("mailbox_reservations", {})
    verified_agents = set()
    for key, record in state.get("mailbox", {}).items():
        active = reservations.get(key, legacy)
        result = record.get("result")
        if result and result["status"] == "completed" and record.get("agent"):
            verified_agents.add(record["agent"])
        running = active.get("fence") == record["fence"] and active.get("until", 0) > time.time()
        queue[record["issue_number"]] = result["status"] if result else ("running" if running else "queued")

    return {
        "status": "available",
        "agents": [
            {"id": agent_id, "name": name, "mode": state["modes"].get(agent_id, "AUTO"),
             "connection": "verified" if agent_id in verified_agents else "unverified",
             "allocation": "last_run_verified" if agent_id in verified_agents else "blocked_unverified_quota",
             "remaining_quota": None, "max_marginal_cost": 0 if agent_id in verified_agents else None}
            for agent_id, name in AGENT_NAMES.items()
        ],
        "queue": [
            {"issue_number": issue, "status": status} for issue, status in queue.items()
        ],
    }


def operation_for(body, check_issue):
    action = body.get("action")
    if action == "update_agent":
        agent_id, mode = body.get("agent_id"), body.get("mode")
        if not isinstance(agent_id, str) or agent_id not in AGENT_NAMES:
            raise InvalidAction("invalid_agent")
        if not isinstance(mode, str) or mode not in MODES:
            raise InvalidAction("invalid_mode")

        def update_mode(state):
            if state["modes"].get(agent_id, "AUTO") == mode:
                return False
            state["modes"][agent_id] = mode
            return True

        return update_mode

    if action == "enqueue":
        issue = body.get("issue_number")
        if type(issue) is not int or issue < 1:
            raise InvalidAction("invalid_issue_number")

        issue_checked = False

        def enqueue(state):
            nonlocal issue_checked
            queue = state["queue"]
            if issue in queue:
                return False
            if len(queue) >= 1000:
                raise InvalidAction("queue_full")
            if not issue_checked:
                check_issue(issue)
                issue_checked = True
            queue.append(issue)
            return True

        return enqueue

    raise InvalidAction("unknown_orchestra_action")
