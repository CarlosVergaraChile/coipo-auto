"""Durable optimistic concurrency store for JARVIS coordination."""
import base64
import json
import urllib.request
import urllib.error

class Conflict(RuntimeError):
    pass

class CoordinationStore:
    def __init__(self, repository, token, branch="jarvis-coordination"):
        self.url = "https://api.github.com/repos/" + repository + "/contents/orchestra.json"
        self.token = token
        self.branch = branch

    def request(self, url, method="GET", payload=None):
        req = urllib.request.Request(url, method=method, headers={
            "Authorization": "Bearer " + self.token,
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json"
        }, data=None if payload is None else json.dumps(payload).encode())
        with urllib.request.urlopen(req, timeout=15) as response:
            return json.load(response)

    def read(self):
        try:
            obj = self.request(self.url + "?ref=" + self.branch)
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return {"agents": [], "queue": [], "reservations": []}, None
            raise
        return json.loads(base64.b64decode(obj["content"])), obj["sha"]

    def write(self, state, sha):
        payload = {"message": "Update coordination state", "branch": self.branch,
                   "content": base64.b64encode(json.dumps(state).encode()).decode()}
        if sha is not None:
            payload["sha"] = sha
        try:
            return self.request(self.url, "PUT", payload)
        except urllib.error.HTTPError as exc:
            if exc.code in (409, 422):
                raise Conflict("Coordination state changed; reload before retry") from exc
            raise

    def mutate(self, operation, retries=3):
        for _ in range(retries):
            state, sha = self.read()
            result = operation(state)
            try:
                self.write(state, sha)
                return result
            except Conflict:
                continue
        raise Conflict("Coordination retry limit reached")
