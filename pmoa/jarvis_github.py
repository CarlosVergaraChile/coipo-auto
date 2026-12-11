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
    _, pulls = _request("GET", f"/repos/{repo}/pulls?state=open&per_page=20", token, transport=transport)
    _, issues = _request("GET", f"/repos/{repo}/issues?state=open&per_page=30", token, transport=transport)

    # Recuperar cuerpos y comentarios pertinentes si es posible
    # Agrupar duplicados conservando referencias y requisitos
    # Excluir cerrados (filtrados por state=open)
    # Separar decisiones ejecutivas de tareas técnicas

    decisions = []
    work_items = []
    seen_titles = {}

    def normalize_title(t):
        return " ".join(t.lower().strip().split())

    def fetch_comments_and_body(item_type, number):
        try:
            if item_type == "issue":
                _, comments_data = _request("GET", f"/repos/{repo}/issues/{number}/comments?per_page=5", token, transport=transport)
                return [c.get("body", "") for c in comments_data if isinstance(c, dict)]
            elif item_type == "pull":
                _, comments_data = _request("GET", f"/repos/{repo}/issues/{number}/comments?per_page=5", token, transport=transport)
                return [c.get("body", "") for c in comments_data if isinstance(c, dict)]
        except Exception:
            pass
        return []

    # Procesar Pull Requests (Decisiones ejecutivas)
    for pr in pulls if isinstance(pulls, list) else []:
        if pr.get("state") == "closed" or pr.get("state") == "merged":
            continue
        number = pr.get("number")
        title = pr.get("title", "")
        body = pr.get("body", "") or ""
        norm_t = normalize_title(title)
        
        comments = fetch_comments_and_body("pull", number)
        
        # Identificar obsoletos con evidencia en comentarios o cuerpo
        obsolete_evidence = ""
        lower_body_comments = (body + " " + " ".join(comments)).lower()
        if "obsoleto" in lower_body_comments or "deprecado" in lower_body_comments or "superseded" in lower_body_comments:
            obsolete_evidence = "Evidencia de obsolescencia detectada"

        decision_item = {
            "id": f"PR-{number}",
            "title": f"Aprobar/revisar PR #{number}: {title}",
            "status": "draft" if pr.get("draft") else "review_required",
            "url": pr.get("html_url", ""),
            "body": body,
            "comments": comments,
            "obsolete_evidence": obsolete_evidence,
        }

        if norm_t in seen_titles:
            # Duplicado encontrado: conservar referencias y requisitos
            existing = seen_titles[norm_t]
            existing.setdefault("references", []).append(decision_item["id"])
            if body and body not in existing.get("body", ""):
                existing["body"] = existing.get("body", "") + "\n" + body
            existing.setdefault("comments", []).extend(comments)
        else:
            seen_titles[norm_t] = decision_item
            decisions.append(decision_item)

    # Procesar Issues (Tareas técnicas)
    for issue in issues if isinstance(issues, list) else []:
        if "pull_request" in issue:
            continue
        if issue.get("state") == "closed":
            continue
        number = issue.get("number")
        title = issue.get("title", "")
        body = issue.get("body", "") or ""
        norm_t = normalize_title(title)
        labels = [lbl.get("name", "") for lbl in issue.get(
            "labels", []) if isinstance(lbl, dict)]
        status = "jarvis_improve" if "jarvis:improve" in labels else "open"

        comments = fetch_comments_and_body("issue", number)

        obsolete_evidence = ""
        lower_body_comments = (body + " " + " ".join(comments)).lower()
        if "obsoleto" in lower_body_comments or "deprecado" in lower_body_comments or "superseded" in lower_body_comments:
            obsolete_evidence = "Evidencia de obsolescencia detectada"

        work_item = {
            "id": f"ISSUE-{number}",
            "title": title,
            "status": status,
            "url": issue.get("html_url", ""),
            "body": body,
            "comments": comments,
            "obsolete_evidence": obsolete_evidence,
        }

        if norm_t in seen_titles:
            existing = seen_titles[norm_t]
            existing.setdefault("references", []).append(work_item["id"])
            if body and body not in existing.get("body", ""):
                existing["body"] = existing.get("body", "") + "\n" + body
            existing.setdefault("comments", []).extend(comments)
        else:
            seen_titles[norm_t] = work_item
            work_items.append(work_item)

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


load_memory_from_gist = lambda env=None, transport=urlopen: None
save_memory_to_gist = lambda memory_data, env=None, transport=urlopen: True
