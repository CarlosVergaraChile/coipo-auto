"""COIPO mailbox transport over GitHub Issues."""

import json
import re

from pmoa import jarvis_github

PROTOCOL = "coipo-mailbox-v1"
PREFIX = "[COIPO mailbox] "
STATUSES = {"accepted", "blocked", "completed"}


def envelope(raw):
    try:
        value = json.loads(raw)
    except (ValueError, TypeError):
        return None
    if isinstance(value, dict) and value.get("protocol") == PROTOCOL:
        return value
    return None


def parse_issue(issue, recipient, owner):
    if (issue.get("state") != "open" or "pull_request" in issue
            or issue.get("title") != PREFIX + recipient
            or (issue.get("user") or {}).get("login") != owner):
        return None
    body = envelope(issue.get("body"))
    if not body or body.get("recipient") != recipient:
        return None
    if not all(isinstance(body.get(k), str) and 0 < len(body[k].strip()) <= 5000
               for k in ("sender", "task")):
        return None
    key = body.get("request_id")
    if key is not None and (not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", key)):
        return None
    return body


class Mailbox:
    def __init__(self, repo, token, request=jarvis_github._request):
        self.path = f"/repos/{repo}"
        self.token = token
        self.transport = request

    def request(self, path, data=None):
        method = "GET" if data is None else "POST"
        _, result = self.transport(method, self.path + path, self.token, body=data)
        return result

    def _pages(self, path):
        for page in range(1, 51):
            separator = "&" if "?" in path else "?"
            items = self.request(f"{path}{separator}per_page=100&page={page}")
            if not isinstance(items, list):
                raise RuntimeError("Invalid GitHub mailbox response")
            yield from items
            if len(items) < 100:
                return
        raise RuntimeError("GitHub mailbox pagination limit exceeded")

    def send(self, recipient, task, sender, *, operation=None, request_id=None):
        if not all(isinstance(x, str) and x.strip() for x in (recipient, task, sender)):
            raise ValueError("recipient, task and sender required")
        body = {"protocol": PROTOCOL, "recipient": recipient, "sender": sender, "task": task}
        if operation is not None:
            body["operation"] = operation
        if request_id is not None:
            body["request_id"] = request_id
        return self.request("/issues", {"title": PREFIX + recipient, "body": json.dumps(body, ensure_ascii=False)})

    def receive(self, recipient, owner=None, issue_number=None):
        owner = owner or self.path.split("/")[2]
        items = ([self.request(f"/issues/{int(issue_number)}")] if issue_number
                 else self._pages("/issues?state=open&sort=created&direction=asc"))
        for issue in items:
            body = parse_issue(issue, recipient, owner)
            if body:
                yield issue["number"], body

    def report(self, number, agent, status, evidence):
        if status not in STATUSES:
            raise ValueError("invalid status")
        body = {"protocol": PROTOCOL, "agent": agent, "status": status, "evidence": evidence}
        return self.request(f"/issues/{int(number)}/comments",
                            {"body": json.dumps(body, ensure_ascii=False, sort_keys=True)})

    def results(self, number):
        for item in self._pages(f"/issues/{int(number)}/comments"):
            body = envelope(item.get("body"))
            if body:
                yield {"author": (item.get("user") or {}).get("login"), "report": body}

    def report_once(self, number, status, evidence):
        for result in self.results(number):
            report = result["report"]
            if (result["author"] == "github-actions[bot]" and report.get("agent") == "jarvis"
                    and report.get("status") == status and report.get("evidence") == evidence):
                return
        self.report(number, "jarvis", status, evidence)
