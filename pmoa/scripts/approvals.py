"""Apply a GitHub label decision to the Issue's single waiting task."""

from datetime import datetime
import re

LABELS = {"pmoa:approved": "approved", "pmoa:rejected": "rejected"}
WRITE_PERMISSIONS = {"write", "maintain", "admin"}


def apply_label(state, label, actor, permission, run_id, timestamp, event_at=None):
    decision = LABELS.get(label)
    if decision is None or permission not in WRITE_PERMISSIONS:
        return False
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}", actor.get("login", "")):
        return False
    if actor.get("type") != "User" or type(actor.get("id")) is not int:
        return False
    tasks = state["tasks"]
    if any(entry["run_id"] == run_id for task in tasks for entry in task.get("approvals", [])):
        return False
    waiting = [task for task in tasks if task["status"] == "needs_approval"]
    if len(waiting) != 1:
        return False
    task = waiting[0]
    if event_at is not None:
        event_time = datetime.fromisoformat(event_at.replace("Z", "+00:00"))
        requested = datetime.fromisoformat(task["timestamps"]["updated_at"])
        if event_time < requested:
            return False
    if not task["evidence"] or task["attempt_count"] < 1:
        return False
    task.setdefault("approvals", []).append({
        "decision": decision,
        "actor": actor["login"],
        "actor_id": actor["id"],
        "attempt": task["attempt_count"],
        "run_id": run_id,
        "at": timestamp,
    })
    if decision == "approved":
        task["status"] = "done"
    else:
        task["evidence"] = []
        task["status"] = "escalated" if task["attempt_count"] >= 3 else "pending"
    task["timestamps"]["updated_at"] = timestamp
    state["last_run_id"] = run_id
    return True
