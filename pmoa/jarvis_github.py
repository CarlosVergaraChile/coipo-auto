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


def _request(method, path, token, body=None, transport=urlopen):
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
        with transport(req, timeout=15) as resp:
            raw = resp.read(1048576)
            return resp.status, (json.loads(raw.decode("utf-8")) if raw else {})
    except HTTPError as exc:
        detail = ""
        try:
            detail = json.loads(exc.read(4096).decode("utf-8", "replace")).get("message", "")
        except Exception:
            pass
        raise RuntimeError(f"GitHub HTTP {exc.code}" + (f": {detail}" if detail else "")) from None
    except URLError as exc:
        raise RuntimeError(f"GitHub network error: {exc.reason}") from None


def fetch_repo_overview(env=None, transport=urlopen):
    token = github_token(env)
    if not token:
        return None
    repo = github_repo(env)
    _, pulls = _request("GET", f"/repos/{repo}/pulls?state=open&per_page=10", token, transport=transport)
    _, issues = _request("GET", f"/repos/{repo}/issues?state=open&per_page=15", token, transport=transport)

    decisions = []
    for pr in pulls if isinstance(pulls, list) else []:
        decisions.append({
            "id": f"PR-{pr.get('number')}",
            "title": f"Aprobar/revisar PR #{pr.get('number')}: {pr.get('title', '')}",
            "status": "draft" if pr.get("draft") else "review_required",
            "url": pr.get("html_url", ""),
        })

    work_items = []
    for issue in issues if isinstance(issues, list) else []:
        if "pull_request" in issue:
            continue
        labels = [lbl.get("name", "") for lbl in issue.get("labels", []) if isinstance(lbl, dict)]
        status = "jarvis_improve" if "jarvis:improve" in labels else "open"
        work_items.append({
            "id": f"ISSUE-{issue.get('number')}",
            "title": issue.get("title", ""),
            "status": status,
            "url": issue.get("html_url", ""),
        })

    return {"decisions": decisions, "work_items": work_items}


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
        # Close PR or Issue depending on prefix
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
    token = github_token(env)
    g_id = gist_id(env)
    if not token or not g_id:
        return None
    try:
        _, data = _request("GET", f"/gists/{g_id}", token, transport=transport)
        files = data.get("files", {})
        if DEFAULT_GIST_FILENAME in files:
            content = files[DEFAULT_GIST_FILENAME].get("content")
            if content:
                return json.loads(content)
    except Exception:
        pass
    return None


def save_memory_to_gist(memory_data, env=None, transport=urlopen):
    token = github_token(env)
    g_id = gist_id(env)
    if not token:
        return False
    content = json.dumps(memory_data, indent=2, ensure_ascii=False)
    payload = {
        "description": DEFAULT_GIST_DESCRIPTION,
        "files": {
            DEFAULT_GIST_FILENAME: {
                "content": content
            }
        }
    }
    try:
        if g_id:
            status, _ = _request("PATCH", f"/gists/{g_id}", token, body=payload, transport=transport)
            return status in (200, 201)
        else:
            payload["public"] = False
            status, data = _request("POST", "/gists", token, body=payload, transport=transport)
            new_id = data.get(
                "id"
            )
            if new_id and isinstance(env, dict):
                env["JARVIS_GIST_ID"] = new_id
            return status in (200, 201)
    except Exception:
        return False
