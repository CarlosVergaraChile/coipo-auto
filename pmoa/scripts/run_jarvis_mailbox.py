"""GitHub Actions entry point for COIPO mailbox receipt and periodic review."""

import argparse
import json
import os
from pathlib import Path
import subprocess

from pmoa import jarvis_agent_routes
from pmoa import agent_mailbox, jarvis_coordination, jarvis_github, jarvis_mailbox_worker

CATALOG = (
    "langchain-ai/langgraph", "BerriAI/litellm", "All-Hands-AI/OpenHands", "microsoft/playwright",
)
OWNER = "CarlosVergaraChile"
REPO = f"{OWNER}/coipo-auto"


def verify_repository():
    commands = (
        ("python3", "-m", "unittest", "discover", "-s", "pmoa/tests"),
        ("node", "--check", "jarvis/app.js"),
        ("bash", "-n", "pmoa/scripts/hostinger_transaction.sh"),
    )
    for command in commands:
        result = subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=150)
        if result.returncode:
            raise RuntimeError(f"Repository check failed: {command[0]}")
    sha = subprocess.check_output(("git", "rev-parse", "HEAD"), text=True, timeout=10).strip()
    return {"sha": sha, "checks": ["unittest", "node --check", "bash -n"]}


def research_catalog(token, request=jarvis_github._request):
    findings = {}
    for repo in CATALOG:
        _, metadata = request("GET", f"/repos/{repo}", token, timeout=10)
        findings[repo] = {
            "license": (metadata.get("license") or {}).get("spdx_id"),
            "archived": metadata.get("archived"),
            "pushed_at": metadata.get("pushed_at"),
        }
    return findings


def periodic_review(store, research=research_catalog, verify=verify_repository):
    state, _ = store.read()
    if state["modes"].get("jarvis") == "OFF":
        return {}
    catalog = research(store.token)
    checks = verify()
    outcome = {
        "catalog": catalog, "checks": checks,
        "review_required": [
            repo for repo, metadata in catalog.items()
            if metadata["archived"] or metadata["license"] in (None, "NOASSERTION")
        ],
    }

    def update(latest):
        if latest["modes"].get("jarvis") == "OFF" or latest.get("research") == outcome:
            return False
        latest["research"] = outcome
        return True

    _, changed = store.mutate(update)
    return outcome if changed else {}


def browser_needed(state, tasks):
    if state["modes"].get("jarvis") == "OFF" or state["modes"].get("playwright") == "OFF":
        return False
    records = state.get("mailbox", {})
    for number, task in tasks:
        if task.get("operation") != "browser":
            continue
        record = records.get(jarvis_mailbox_worker.request_key(number, task))
        if not record or (not record.get("result") and record["digest"] == jarvis_mailbox_worker.fingerprint(task)):
            return True
    return False


def deterministic_review(token):
    playwright = research_catalog(token)["microsoft/playwright"]
    if playwright["archived"] or playwright["license"] != "Apache-2.0":
        raise ValueError("playwright_review_required")
    return {"executed_by": "github-actions", "channel": "github-rest",
            "choice": "microsoft/playwright", "license": playwright["license"]}


def mailbox_handlers(token):
    def research():
        return {"catalog": research_catalog(token)}

    return {"verify": verify_repository, "verify_repository": verify_repository,
            "research": research, "research_catalog": research}


def process_batch(worker, tasks):
    """Leave failed deliveries for the next sweep without starving later requests."""
    failed = []
    for number, body in tasks:
        try:
            worker.process(number, body)
        except (RuntimeError, OSError, ValueError):
            failed.append(number)
    if failed:
        raise RuntimeError(f"Mailbox delivery pending for issues {failed}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--issue", type=int)
    parser.add_argument("--review", action="store_true")
    parser.add_argument("--browser-needed", action="store_true")
    args = parser.parse_args()
    if os.environ.get("GITHUB_REPOSITORY") != REPO:
        raise RuntimeError("Mailbox only runs in its configured repository")
    store = jarvis_coordination.CoordinationStore(os.environ)
    if not store.configured:
        raise RuntimeError("Coordination is not configured")
    mailbox = agent_mailbox.Mailbox(store.repo, store.token)
    tasks = mailbox.receive("jarvis", OWNER, args.issue)
    if args.browser_needed:
        state, _ = store.read()
        print("yes" if browser_needed(state, tasks) else "no")
        return
    company = os.environ.get("JARVIS_PAPERCLIP_COMPANY")
    board = None
    if company:
        from uuid import UUID
        from pmoa.paperclip import Board
        board = Board(str(UUID(company)))
    worker = jarvis_mailbox_worker.Worker(
        store, mailbox, mailbox_handlers(store.token), board=board,
        routes=jarvis_agent_routes.review_routes(os.environ, lambda: deterministic_review(store.token)),
    )
    if board:
        board.dispatch(worker, tasks)
    else:
        process_batch(worker, tasks)
    if args.review:
        result = periodic_review(store)
        if result:
            summary = os.environ.get("GITHUB_STEP_SUMMARY")
            if summary:
                with Path(summary).open("a", encoding="utf-8") as output:
                    output.write("## JARVIS · Revisión periódica\n\n```json\n")
                    output.write(json.dumps(result, indent=2))
                    output.write("\n```\n")


if __name__ == "__main__":
    main()
