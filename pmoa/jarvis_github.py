"""Live GitHub integration for JARVIS v0.2 (stdlib-only)."""

import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

DEFAULT_REPO = "CarlosVergaraChile/coipo-auto"
API_BASE = "https://api.github.com"
DEFAULT_GIST_DESCRIPTION = "JARVIS v0.2 Private Memory Backup"
DEFAULT_GIST_FILENAME = "jarvis_memory.json"


def github_token(env=None):
    env = os.environ if env is None else env
    return (env.get("JARVIS_GITHUB_TOKEN") or env.get("GITHUB_TOKEN") or "").strip()


def github_repo(env=None):
    env = os.environ if env is None else env
    return (env.get("JARVIS_GITHUB_REPO") or DEFAULT_REPO).strip()


def gist_id(env=None):
    env = os.environ if env is None else env
    return (env.get("JARVIS_GIST_ID") or "").strip()


class GitHubRequestError(RuntimeError):
    def __init__(self, status, detail):
        self.status = status
        super().__init__(f"GitHub HTTP {status}" + (f": {detail}" if detail else ""))


def _request(method, path, token, body=None, transport=urlopen, timeout=15):
    url = f"{API_BASE}{path}"
    headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "User-Agent": "jarvis-coipo-v02",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = Request(url, data=data, headers=headers, method=method)
    try:
        with transport(req, timeout=timeout) as resp:
            raw = resp.read(1048576)
            return resp.status, (json.loads(raw.decode("utf-8")) if raw else {})
    except HTTPError as exc:
        detail = ""
        try:
            detail = json.loads(exc.read(4096).decode("utf-8", "replace")).get("message", "")
        except Exception:
            pass
        raise GitHubRequestError(exc.code, detail) from None
    except URLError as exc:
        raise RuntimeError(f"GitHub network error: {exc.reason}") from None


def fetch_repo_overview(env=None, transport=urlopen):
    token = github_token(env)
    if not token:
        return None
    repo = github_repo(env)
    _, pulls = _request("GET", f"/repos/{repo}/pulls?state=open&per_page=20",
                        token, transport=transport, timeout=5)
    _, issues = _request("GET", f"/repos/{repo}/issues?state=open&per_page=30",
                         token, transport=transport, timeout=5)
    if not isinstance(pulls, list) or not isinstance(issues, list):
        raise RuntimeError("GitHub overview returned an unexpected response")

    def rows(items, prefix):
        groups = {}
        result = []
        comment_budget = 2
        for item in items:
            if not isinstance(item, dict) or item.get("state") not in (None, "open"):
                continue
            if prefix == "ISSUE" and "pull_request" in item:
                continue
            number = item.get("number")
            if type(number) is not int or number < 1:
                continue
            title = str(item.get("title") or "")
            body = str(item.get("body") or "")
            labels = {str(label.get("name", "")).strip().casefold()
                      for label in (item.get("labels") or []) if isinstance(label, dict)}
            status = ("draft" if item.get("draft") else "review_required") if prefix == "PR" else (
                "jarvis_improve" if "jarvis:improve" in labels else "open")
            comments = []
            if comment_budget and item.get("comments") != 0:
                comment_budget -= 1
                try:
                    _, data = _request("GET", f"/repos/{repo}/issues/{number}/comments?per_page=3",
                                       token, transport=transport, timeout=2)
                    if isinstance(data, list):
                        comments = [str(c.get("body") or "")[:1000] for c in data[:3] if isinstance(c, dict)]
                except (RuntimeError, TimeoutError, ValueError):
                    pass
            tag = next(iter(sorted(labels & {"obsoleto", "deprecado", "superseded"})), "")
            row = {
                "id": f"{prefix}-{number}",
                "title": (f"Aprobar/revisar PR #{number}: " if prefix == "PR" else "") + title[:256],
                "status": status,
                "url": item.get("html_url", ""),
                "body": body[:4000],
                "comments": comments,
                "obsolete_evidence": f"Etiqueta de GitHub: {tag}" if tag else "",
            }
            # Annotate exact matches within a category; each item retains its own action ID and link.
            key = (" ".join(title.casefold().split()), body, status, tag)
            group = groups.setdefault(key, [])
            group.append(row)
            result.append(row)
        for group in groups.values():
            if len(group) > 1 and group[0]["title"]:
                for row in group:
                    row["references"] = [other["id"] for other in group if other["id"] != row["id"]]
        return result

    return {"decisions": rows(pulls, "PR"), "work_items": rows(issues, "ISSUE")}


def create_issue(title, body, labels=None, env=None, transport=urlopen):
    token = github_token(env)
    if not token:
        raise RuntimeError("github_token_not_configured")
    repo = github_repo(env)
    payload = {"title": title, "body": body}
    if labels:
        payload["labels"] = list(labels)
    _, data = _request("POST", f"/repos/{repo}/issues", token, body=payload, transport=transport)
    return {
        "number": data.get("number"),
        "url": data.get("html_url", ""),
        "title": data.get("title", title),
    }


def perform_github_action(action, item_id, comment="", env=None, transport=urlopen):
    token = github_token(env)
    if not token:
        raise RuntimeError("github_token_not_configured")
    repo = github_repo(env)
    action = action.lower().strip()

    if item_id.startswith("PR-"):
        pr_number = item_id.removeprefix("PR-")
        if action == "approve":
            status, _ = _request("POST", f"/repos/{repo}/pulls/{pr_number}/reviews", token, body={"event": "APPROVE"}, transport=transport)
            return {"ok": status in (200, 201), "action": action, "item_id": item_id}
        if action == "merge":
            status, _ = _request("PUT", f"/repos/{repo}/pulls/{pr_number}/merge", token, body={"commit_title": f"Merged PR #{pr_number} via JARVIS"}, transport=transport)
            return {"ok": status in (200, 204), "action": action, "item_id": item_id}

    if item_id.startswith("ISSUE-"):
        issue_number = item_id.removeprefix("ISSUE-")
        if action == "comment" and comment:
            status, _ = _request("POST", f"/repos/{repo}/issues/{issue_number}/comments", token, body={"body": comment}, transport=transport)
            return {"ok": status in (200, 201), "action": action, "item_id": item_id}
        if action == "close_issue":
            status, _ = _request("PATCH", f"/repos/{repo}/issues/{issue_number}", token, body={"state": "closed"}, transport=transport)
            return {"ok": status in (200, 204), "action": action, "item_id": item_id}

    if action == "reject":
        if item_id.startswith("PR-"):
            pr_number = item_id.removeprefix("PR-")
            status, _ = _request("PATCH", f"/repos/{repo}/pulls/{pr_number}", token, body={"state": "closed"}, transport=transport)
            return {"ok": status in (200, 204), "action": action, "item_id": item_id}
        elif item_id.startswith("ISSUE-"):
            iss_num = item_id.removeprefix("ISSUE-")
            status, _ = _request("PATCH", f"/repos/{repo}/issues/{iss_num}", token, body={"state": "closed"}, transport=transport)
            return {"ok": status in (200, 204), "action": action, "item_id": item_id}

    if action == "cancel_run" and item_id.startswith("RUN-"):
        run_id = item_id.removeprefix("RUN-")
        status, _ = _request("POST", f"/repos/{repo}/actions/runs/{run_id}/cancel", token, transport=transport)
        return {"ok": status in (200, 202), "action": action, "item_id": item_id}

    raise RuntimeError(f"Acción {action} no soportada para {item_id}")


def dispatch_workflow(workflow_file, inputs=None, ref="main", env=None, transport=urlopen):
    token = github_token(env)
    if not token:
        raise RuntimeError("github_token_not_configured")
    repo = github_repo(env)
    payload = {"ref": ref}
    if inputs:
        payload["inputs"] = inputs
    status, _ = _request(
        "POST",
        f"/repos/{repo}/actions/workflows/{workflow_file}/dispatches",
        token,
        body=payload,
        transport=transport,
    )
    return status in (200, 201, 204)


def load_memory_from_gist(env=None, transport=urlopen):
    """Unlisted Gists do not provide the required access control."""
    return None


def save_memory_to_gist(memory_data, env=None, transport=urlopen):
    """Disabled: never transmit personal memory to an unlisted Gist."""
    return False
