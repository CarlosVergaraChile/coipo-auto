"""Generate the cockpit snapshot from a materialized PMOA task state."""

import argparse
import json
from pathlib import Path


def summarize(state):
    tasks = state["tasks"]
    by_id = {task["id"]: task for task in tasks}
    active = []
    approvals = []
    evidence = []
    for task in tasks:
        if task["evidence"]:
            evidence.append({"id": task["id"], "project": task["project"], "items": task["evidence"]})
        if task["status"] == "done":
            continue
        blockers = [
            {"id": dep, "status": by_id[dep]["status"] if dep in by_id else "missing"}
            for dep in task["depends_on"]
            if dep not in by_id or by_id[dep]["status"] != "done"
        ]
        item = {
            "id": task["id"],
            "project": task["project"],
            "title": task["title"],
            "assigned_agent": task["assigned_agent"],
            "status": task["status"],
            "blocked_by": blockers,
            "timestamps": task["timestamps"],
            "attempt_count": task["attempt_count"],
            "max_attempts": 3,
            "correction_cycles": max(0, task["attempt_count"] - 1),
            "approval_history": task.get("approvals", []),
        }
        active.append(item)
        if task["status"] == "needs_approval":
            approvals.append({
                "id": task["id"],
                "project": task["project"],
                "requested_at": task["timestamps"]["updated_at"],
                "evidence": task["evidence"],
            })
    return {
        "last_run_id": state["last_run_id"],
        "active_tasks": active,
        "pending_approvals": approvals,
        "evidence": evidence,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, default=Path("pmoa/state/tasks.json"))
    parser.add_argument("--output", type=Path, default=Path("pmoa/state/cockpit_summary.json"))
    args = parser.parse_args()
    summary = summarize(json.loads(args.state.read_text()))
    args.output.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
