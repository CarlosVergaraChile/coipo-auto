"""Shared agent mailbox using GitHub issues; no provider API calls."""
import json
import urllib.request
import urllib.parse

class Mailbox:
    def __init__(self, repo, token):
        self.url = "https://api.github.com/repos/" + repo
        self.token = token

    def request(self, path, data=None):
        req = urllib.request.Request(self.url + path,
            data=None if data is None else json.dumps(data).encode(),
            headers={"Authorization": "Bearer " + self.token,
                     "Accept": "application/vnd.github+json",
                     "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=20) as response:
            return json.load(response)

    def send(self, recipient, task, sender):
        if not all(isinstance(x, str) and x.strip() for x in (recipient, task, sender)):
            raise ValueError("recipient, task and sender required")
        return self.request("/issues", {"title": "[COIPO mailbox] " + recipient,
            "body": json.dumps({"protocol": "coipo-mailbox-v1", "recipient": recipient,
                                "sender": sender, "task": task}, ensure_ascii=False)})

    def receive(self, recipient):
        page = 1
        while True:
            items = self.request("/issues?state=open&per_page=100&page=" + str(page))
            for item in items:
                if "pull_request" in item or item["title"] != "[COIPO mailbox] " + recipient:
                    continue
                try:
                    body = json.loads(item["body"])
                    if body.get("protocol") == "coipo-mailbox-v1" and body.get("recipient") == recipient:
                        yield item["number"], body
                except (ValueError, TypeError, AttributeError):
                    continue
            if len(items) < 100:
                break
            page += 1

    def report(self, number, agent, status, evidence):
        if status not in ("accepted", "blocked", "completed"):
            raise ValueError("invalid status")
        return self.request("/issues/" + str(int(number)) + "/comments",
            {"body": json.dumps({"protocol": "coipo-mailbox-v1", "agent": agent,
                                 "status": status, "evidence": evidence}, ensure_ascii=False)})

    def results(self, number):
        page = 1
        while True:
            items = self.request("/issues/" + str(int(number)) + "/comments?per_page=100&page=" + str(page))
            for item in items:
                try:
                    body = json.loads(item["body"])
                    if body.get("protocol") == "coipo-mailbox-v1":
                        yield {"author": item["user"]["login"], "report": body}
                except (ValueError, TypeError, AttributeError):
                    continue
            if len(items) < 100:
                break
            page += 1
