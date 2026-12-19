"""Bounded server-owned relay pilot. No network or model calls here."""
import hashlib

def enqueue_successor(state, parent, now):
    plan = parent.get("relay_plan")
    if not isinstance(plan, dict) or plan.get("remaining") != 1:
        return None
    if parent.get("status") != "completed" or parent.get("exit_code") != 0:
        return None
    if plan.get("budget_verified") is not True or plan.get("enabled") is not True:
        return None
    if parent.get("output", "").strip() != "COIPO_RELAY_OK":
        return None
    child_id = "RELAY-" + hashlib.sha256(parent["task_id"].encode()).hexdigest()[:24]
    tasks = state.setdefault("tasks", {})
    if child_id in tasks:
        return child_id
    tasks[child_id] = dict(task_id=child_id, source="relay-pilot", agent="ollama",
        work_class="ops", prompt="Reply exactly COIPO_RELAY_DONE. No tools or actions.",
        working_dir="", dedup_key=child_id, timeout_seconds=30, attempt=0,
        max_attempts=1, requeue_count=0, status="queued", worker_id=None,
        lease_id=None, leased_until_ts=None, output=None, stderr=None, error=None,
        result_sha256=None, created_at_ts=now, updated_at_ts=now, parent_task_id=parent["task_id"])
    return child_id

def valid_parent_lease(task, worker_id, lease_id, now):
    return (task.get("status") == "running" and bool(lease_id)
        and task.get("lease_id") == lease_id and task.get("worker_id") == worker_id
        and float(task.get("leased_until_ts") or 0) > now)


def seed_pilot(state, now, *, authorized=False, local_executor_verified=False):
    """Explicit server-side seed; not exposed to public requests."""
    if authorized is not True or local_executor_verified is not True:
        raise ValueError("pilot authorization or local executor missing")
    tasks = state.setdefault("tasks", {})
    key = "RELAY-PILOT-001"
    if key not in tasks:
        tasks[key] = dict(task_id=key, source="relay-pilot", agent="ollama",
            work_class="ops", prompt="Reply exactly COIPO_RELAY_OK. No tools or actions.",
            working_dir="", dedup_key=key, timeout_seconds=30, attempt=0,
            max_attempts=1, requeue_count=0, status="queued", worker_id=None,
            lease_id=None, leased_until_ts=None, created_at_ts=now, updated_at_ts=now,
            relay_plan=dict(remaining=1, enabled=True, budget_verified=True))
    return key
