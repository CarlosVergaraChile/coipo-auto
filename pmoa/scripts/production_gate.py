"""Second-factor gate for production publication (stdlib only, read-only GitHub API).

Publication requires BOTH:
  1. The label `pmoa:production-approved` currently applied (not revoked) to the merged PR
     whose merge commit is exactly the SHA being published, applied by the authorized
     account after the PR's last commit and merge (a later commit invalidates the approval).
  2. Either a manual dispatch by the authorized account naming that SHA, or the automatic
     deployment triggered by that authorized production label. The SHA must still be the tip
     of `main` (a newer commit invalidates the approval).

`pmoa:approved` is a code-review label and never authorizes publication. Production paths
are refused by the auto-merge workflow through `paths --pr N`.

This is NOT a native GitHub protection: it is enforced by workflow logic in this repository,
and a branch with write access could alter that logic. It fails closed on any doubt.
"""
import argparse
import json
import os
import re
import sys
from datetime import datetime
from urllib.error import HTTPError
from urllib.request import Request, urlopen

PRODUCTION_LABEL = "pmoa:production-approved"
REJECTED_LABEL = "pmoa:rejected"
AUTHORIZED_ACTOR_ID = 145161488
AUTHORIZED_ACTOR_LOGIN = "CarlosVergaraChile"
SHA_RE = re.compile(r"^[0-9a-f]{40}$")

# Paths whose change means the merge would alter what is published.
PRODUCTION_PATHS = (
    "pmoa/jarvis_",
    "pmoa/capataz.py",
    "pmoa/continuity.py",
    "pmoa/deliverables/",
    "pmoa/scripts/hostinger_deploy.py",
    "pmoa/scripts/hostinger_transaction.sh",
    "pmoa/scripts/healtheye_visual_publish.sh",
    "pmoa/scripts/verify_jarvis_release.py",
    "pmoa/scripts/production_gate.py",
    "jarvis/",
    "Dockerfile.jarvis",
    "docs/commercial/cartera-20-pilotos.json",
    "docs/data-library/catalog.json",
    "docs/coipo-maintenance.json",
    "playbook/functional-capability-registry.json",
    ".github/workflows/jarvis-cloudrun-deploy.yml",
    ".github/workflows/pmoa-jarvis-deploy.yml",
    ".github/workflows/pmoa-hostinger-deploy.yml",
    ".github/workflows/pmoa-healtheye-visual-deploy.yml",
    ".github/workflows/pmoa-auto-merge.yml",
)


def touches_production(paths):
    """Return the sorted subset of changed paths that affect production publication."""
    return sorted(p for p in paths if any(p == pre or p.startswith(pre) for pre in PRODUCTION_PATHS))


def parse_ts(value):
    """Parse an ISO-8601 GitHub timestamp into an aware datetime. Returns None if unparseable."""
    if not isinstance(value, str) or not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo is not None else None


def label_applied(events, label):
    """Return the 'labeled' event if the label's LAST event is 'labeled', else None (revoked)."""
    last = None
    for ev in events:
        if ev.get("event") in ("labeled", "unlabeled") and (ev.get("label") or {}).get("name") == label:
            last = ev
    return last if last is not None and last["event"] == "labeled" else None


def authorize(*, approved_sha, dispatch_actor_id=None, approved_label_trigger=False,
              main_head_sha, pulls, events_by_pr,
              last_commit_at_by_pr, require_text=None, body_by_pr=None):
    """Pure decision. Returns {"ok": bool, "reason": str, ...}. Fails closed on any doubt.

    pulls: PR objects associated with approved_sha (from commits/{sha}/pulls).
    events_by_pr: {pr_number: [issue events]} for each merged PR that matches the SHA.
    last_commit_at_by_pr: {pr_number: ISO timestamp of the PR's last commit}.
    body_by_pr: {pr_number: PR body}, used only when require_text is given.
    """
    def deny(reason, **extra):
        return {"ok": False, "reason": reason, **extra}

    if not isinstance(approved_sha, str) or not SHA_RE.match(approved_sha):
        return deny("invalid_sha")
    if approved_label_trigger and dispatch_actor_id is not None:
        return deny("invalid_trigger_mode")
    if not approved_label_trigger and dispatch_actor_id != AUTHORIZED_ACTOR_ID:
        return deny("dispatch_actor_not_authorized")
    if main_head_sha != approved_sha:
        return deny("sha_not_main_head", main_head_sha=main_head_sha)

    merged = [
        p for p in pulls
        if p.get("merged_at") and p.get("merge_commit_sha") == approved_sha
        and (p.get("base") or {}).get("ref") == "main"
    ]
    if not merged:
        return deny("no_merged_pr_for_sha")
    if len(merged) > 1:
        return deny("ambiguous_merged_prs", prs=[p.get("number") for p in merged])
    pr = merged[0]
    number = pr.get("number")

    events = events_by_pr.get(number)
    if events is None:
        return deny("events_missing", pr=number)
    if label_applied(events, REJECTED_LABEL) is not None:
        return deny("rejected_label_present", pr=number)

    if isinstance(pr.get("labels"), list):
        current_names = {
            (lbl.get("name") if isinstance(lbl, dict) else str(lbl))
            for lbl in pr["labels"]
        }
        if REJECTED_LABEL in current_names:
            return deny("rejected_label_present", pr=number)
        if PRODUCTION_LABEL not in current_names:
            return deny("label_missing_or_revoked", pr=number)

    labeled = label_applied(events, PRODUCTION_LABEL)
    if labeled is None:
        return deny("label_missing_or_revoked", pr=number)
    actor = labeled.get("actor") or {}
    if actor.get("type") != "User" or actor.get("id") != AUTHORIZED_ACTOR_ID:
        return deny("labeler_not_authorized", pr=number)

    applied_at = parse_ts(labeled.get("created_at"))
    last_commit_at = parse_ts(last_commit_at_by_pr.get(number))
    merged_at = parse_ts(pr.get("merged_at"))
    if applied_at is None or last_commit_at is None or merged_at is None:
        return deny("timestamp_unparseable", pr=number)
    if applied_at <= last_commit_at:
        return deny("approval_stale_after_commit", pr=number)
    if applied_at <= merged_at:
        return deny("approval_not_after_merge", pr=number)

    if require_text is not None and require_text not in ((body_by_pr or {}).get(number) or ""):
        return deny("required_binding_text_missing", pr=number)

    return {
        "ok": True,
        "reason": "authorized",
        "pr": number,
        "merge_commit_sha": approved_sha,
        "label_applied_at": labeled.get("created_at"),
        "label_applied_by": actor.get("login"),
    }


# ---- read-only GitHub API access (used only by the CLI) ----

def _api(path, token):
    req = Request("https://api.github.com/" + path.lstrip("/"), headers={
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "pmoa-production-gate",
    })
    try:
        with urlopen(req, timeout=30) as resp:
            return json.load(resp)
    except HTTPError as err:
        raise RuntimeError(f"github_api_{err.code}") from err


def _paginate(path, token):
    items, page = [], 1
    sep = "&" if "?" in path else "?"
    while True:
        chunk = _api(f"{path}{sep}per_page=100&page={page}", token)
        if not isinstance(chunk, list):
            raise RuntimeError("unexpected_payload")
        items.extend(chunk)
        if len(chunk) < 100:
            return items
        page += 1


def _latest_commit_timestamp(commits):
    """Return the newest committer date string across all commits using parsed datetimes."""
    best_dt = None
    best_raw = None
    for item in commits or ():
        raw = ((item.get("commit") or {}).get("committer") or {}).get("date")
        dt = parse_ts(raw)
        if dt is None:
            return None
        if best_dt is None or dt > best_dt:
            best_dt = dt
            best_raw = raw
    return best_raw


def _fetch_decision_inputs(repo, sha, token):
    """Collect everything authorize() needs. Events and commits are fetched per matching PR."""
    main_head = (_api(f"repos/{repo}/branches/main", token) or {}).get("commit", {}).get("sha")
    pulls = _paginate(f"repos/{repo}/commits/{sha}/pulls", token)
    matching = [p for p in pulls if p.get("merged_at") and p.get("merge_commit_sha") == sha]
    events_by_pr, last_by_pr, body_by_pr = {}, {}, {}
    for p in matching:
        num = p.get("number")
        events_by_pr[num] = _paginate(f"repos/{repo}/issues/{num}/events", token)
        commits = _paginate(f"repos/{repo}/pulls/{num}/commits", token)
        last_by_pr[num] = _latest_commit_timestamp(commits)
        pr_detail = _api(f"repos/{repo}/pulls/{num}", token) or {}
        body_by_pr[num] = pr_detail.get("body") or ""
        if "labels" not in p and isinstance(pr_detail.get("labels"), list):
            p["labels"] = pr_detail["labels"]
    return main_head, pulls, events_by_pr, last_by_pr, body_by_pr


def main(argv=None):
    parser = argparse.ArgumentParser(prog="production_gate")
    sub = parser.add_subparsers(dest="cmd", required=True)

    auth = sub.add_parser("authorize", help="Decide whether SHA may be published to production.")
    auth.add_argument("--repo", required=True)
    auth.add_argument("--sha", required=True)
    trigger = auth.add_mutually_exclusive_group(required=True)
    trigger.add_argument("--dispatch-actor-id", type=int)
    trigger.add_argument("--approved-label-trigger", action="store_true")
    auth.add_argument("--require-text", default=None, help="Text that must appear in the approved PR body.")

    pth = sub.add_parser("paths", help="Exit 1 if the PR touches production paths.")
    pth.add_argument("--repo", required=True)
    pth.add_argument("--pr", type=int, required=True)

    args = parser.parse_args(argv)
    token = os.environ.get("GITHUB_TOKEN", "")
    if not token:
        print(json.dumps({"ok": False, "reason": "missing_github_token"}))
        return 2
    try:
        if args.cmd == "paths":
            files = _paginate(f"repos/{args.repo}/pulls/{args.pr}/files", token)
            hits = touches_production(f["filename"] for f in files)
            print(json.dumps({"ok": not hits, "production_paths": hits}))
            return 1 if hits else 0

        main_head, pulls, events, last, bodies = _fetch_decision_inputs(args.repo, args.sha, token)
        result = authorize(
            approved_sha=args.sha,
            dispatch_actor_id=args.dispatch_actor_id,
            approved_label_trigger=args.approved_label_trigger,
            main_head_sha=main_head,
            pulls=pulls,
            events_by_pr=events,
            last_commit_at_by_pr=last,
            require_text=args.require_text,
            body_by_pr=bodies,
        )
    except RuntimeError as err:
        print(json.dumps({"ok": False, "reason": str(err)}))
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
