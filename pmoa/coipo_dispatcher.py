"""Deterministic COIPO portfolio dispatcher with verified-quota, heartbeat, and exclusion guards."""

import argparse
from datetime import datetime, timezone
import json
import sys
import time

try:
    from pmoa import portfolio_optimizer
    _HAS_ORTOOLS = True
except ImportError:
    portfolio_optimizer = None
    _HAS_ORTOOLS = False

PERPLEXITY_REEVALUATION_DATE = "2026-12-19"
REVENUE_DELIVERABLE_BONUS = 1000
UNBLOCKS_P0_BONUS = 250


def score_task(task):
    """Compute deterministic priority weight favoring revenue deliverables and P0 unblocks."""
    base = int(task.get("value", 0))
    if task.get("category") == "revenue_deliverable":
        base += REVENUE_DELIVERABLE_BONUS
    if task.get("unblocks_p0"):
        base += UNBLOCKS_P0_BONUS
    return base


def is_agent_eligible(agent, now_iso, heartbeat=None, now_ts=None, *, heartbeat_required=False):
    """Check zero-cost, verified quota, Perplexity freeze date, and heartbeat freshness."""
    reasons = []
    date_prefix = str(now_iso)[:10]
    if agent.get("id") == "perplexity" and date_prefix < PERPLEXITY_REEVALUATION_DATE:
        reasons.append(f"perplexity_frozen_until_{PERPLEXITY_REEVALUATION_DATE}")

    if (
        agent.get("verified_free") is not True
        or agent.get("max_marginal_cost") != 0
        or agent.get("quota_status") != "verified_available"
    ):
        reasons.append("unverified_quota_or_cost")

    if int(agent.get("capacity", 0)) <= 0:
        reasons.append("zero_capacity")

    if heartbeat is not None or heartbeat_required or agent.get("require_heartbeat"):
        current_ts = time.time() if now_ts is None else float(now_ts)
        if not isinstance(heartbeat, dict):
            reasons.append("heartbeat_missing_or_expired")
        else:
            state = heartbeat.get("state")
            expires_at = heartbeat.get("expires_at_ts")
            if state != "available":
                reasons.append(f"heartbeat_state_{state or 'unknown'}")
            if not isinstance(expires_at, (int, float)) or float(expires_at) <= current_ts:
                reasons.append("heartbeat_missing_or_expired")

    return (len(reasons) == 0), reasons


def _solve_exact_stdlib(tasks, eligible_agents):
    """Deterministic exact branch-and-bound solver supporting mutual exclusion."""
    ordered_tasks = sorted(tasks, key=lambda t: (-score_task(t), str(t["id"])))
    ordered_agents = sorted(eligible_agents, key=lambda a: str(a["id"]))
    capacities = {a["id"]: int(a["capacity"]) for a in ordered_agents}
    agent_caps = {a["id"]: set(a.get("capabilities", ())) for a in ordered_agents}

    # Upper bound suffix sums for pruning
    scores = [score_task(t) for t in ordered_tasks]
    suffix = [0] * (len(ordered_tasks) + 1)
    for i in range(len(ordered_tasks) - 1, -1, -1):
        suffix[i] = suffix[i + 1] + max(0, scores[i])

    best_score = -1
    best_pairs = []

    def backtrack(idx, current_score, used_groups, current_pairs):
        nonlocal best_score, best_pairs
        if current_score + suffix[idx] <= best_score:
            return
        if idx == len(ordered_tasks):
            if current_score > best_score:
                best_score = current_score
                best_pairs = list(current_pairs)
            return

        task = ordered_tasks[idx]
        t_groups = set(task.get("exclusive_groups") or ())
        if not (t_groups & used_groups):
            t_cap = task["capability"]
            for agent in ordered_agents:
                aid = agent["id"]
                if capacities[aid] > 0 and t_cap in agent_caps[aid]:
                    capacities[aid] -= 1
                    used_groups.update(t_groups)
                    current_pairs.append((task["id"], aid))
                    backtrack(idx + 1, current_score + scores[idx], used_groups, current_pairs)
                    current_pairs.pop()
                    used_groups.difference_update(t_groups)
                    capacities[aid] += 1

        backtrack(idx + 1, current_score, used_groups, current_pairs)

    backtrack(0, 0, set(), [])
    return sorted(best_pairs)


def plan_dispatch(
    tasks,
    agents,
    *,
    completed=(),
    blocked=(),
    heartbeats=None,
    now_iso=None,
    now_ts=None,
):
    """Plan deterministic, zero-cost, quota-verified task assignments."""
    eval_ts = time.time() if now_ts is None else float(now_ts)
    eval_iso = now_iso or datetime.fromtimestamp(eval_ts, tz=timezone.utc).isoformat()
    done = set(completed)
    blocked_ids = set(blocked)

    eligible_agents = []
    ineligible_agents = []
    for agent in sorted(agents, key=lambda a: str(a["id"])):
        aid = agent["id"]
        if aid in blocked_ids:
            ineligible_agents.append({"id": aid, "reasons": ["explicitly_blocked"]})
            continue
        hb = heartbeats.get(aid) if heartbeats is not None else None
        ok, reasons = is_agent_eligible(
            agent, eval_iso, heartbeat=hb, now_ts=eval_ts, heartbeat_required=(heartbeats is not None)
        )
        if ok:
            eligible_agents.append(agent)
        else:
            ineligible_agents.append({"id": aid, "reasons": reasons})

    candidate_tasks = []
    skipped_tasks = []
    has_exclusive = False
    for task in sorted(tasks, key=lambda t: str(t["id"])):
        tid = task["id"]
        if tid in done:
            skipped_tasks.append({"id": tid, "reason": "already_completed"})
            continue
        deps = set(task.get("depends") or ())
        if not deps <= done:
            skipped_tasks.append({"id": tid, "reason": "dependencies_unmet", "missing": sorted(deps - done)})
            continue
        if task.get("exclusive_groups"):
            has_exclusive = True
        scored = dict(task)
        scored["value"] = score_task(task)
        candidate_tasks.append(scored)

    if _HAS_ORTOOLS and not has_exclusive:
        solver_name = "ortools"
        pairs = portfolio_optimizer.optimize(candidate_tasks, eligible_agents, completed=completed, blocked=blocked)
    else:
        solver_name = "stdlib_exact_fallback"
        pairs = _solve_exact_stdlib(candidate_tasks, eligible_agents)

    task_map = {t["id"]: t for t in candidate_tasks}
    assigned_ids = {tid for tid, _ in pairs}
    assignments = [
        {
            "task_id": tid,
            "agent_id": aid,
            "score": task_map[tid]["value"],
            "capability": task_map[tid]["capability"],
            "category": task_map[tid].get("category", "operational"),
        }
        for tid, aid in pairs
    ]
    for task in candidate_tasks:
        if task["id"] not in assigned_ids:
            skipped_tasks.append({"id": task["id"], "reason": "no_eligible_agent_or_capacity_or_exclusion"})

    return {
        "solver": solver_name,
        "evaluated_at": eval_iso,
        "eligible_agents": [a["id"] for a in eligible_agents],
        "ineligible_agents": ineligible_agents,
        "assignments": assignments,
        "skipped_tasks": skipped_tasks,
    }


def build_live_demo():
    """Run deterministic dispatch over the live COIPO 2026-12-12 P0 backlog."""
    now_ts = 1797102600.0  # 2026-12-12T19:10:00Z
    now_iso = "2026-12-12T19:10:00Z"
    agents = [
        {
            "id": "antigravity",
            "capabilities": ["autonomy_ops", "channel_audit"],
            "capacity": 1,
            "verified_free": True,
            "max_marginal_cost": 0,
            "quota_status": "verified_available",
            "quota_source": "Google AI Pro local Antigravity App/CLI (useG1Credits=false)",
        },
        {
            "id": "gemini",
            "capabilities": ["dispatch_optimization", "pr_review"],
            "capacity": 1,
            "verified_free": True,
            "max_marginal_cost": 0,
            "quota_status": "verified_available",
            "quota_source": "Google AI Pro included quota (GEMINI_API_KEY unset)",
        },
        {
            "id": "codex",
            "capabilities": ["heartbeat_lease"],
            "capacity": 1,
            "verified_free": True,
            "max_marginal_cost": 0,
            "quota_status": "verified_available",
            "quota_source": "ChatGPT subscription CLI (Logged in using ChatGPT)",
        },
        {
            "id": "perplexity",
            "capabilities": ["web_research"],
            "capacity": 1,
            "verified_free": True,
            "max_marginal_cost": 0,
            "quota_status": "verified_available",
        },
        {
            "id": "claude",
            "capabilities": ["independent_audit"],
            "capacity": 1,
            "verified_free": False,
            "max_marginal_cost": None,
            "quota_status": "unknown",
        },
        {
            "id": "work",
            "capabilities": ["commercial_delivery"],
            "capacity": 1,
            "verified_free": False,
            "max_marginal_cost": None,
            "quota_status": "unknown",
        },
    ]
    heartbeats = {
        "antigravity": {"state": "available", "expires_at_ts": now_ts + 900},
        "gemini": {"state": "available", "expires_at_ts": now_ts + 900},
        "codex": {"state": "busy", "expires_at_ts": now_ts + 300},
        "perplexity": {"state": "available", "expires_at_ts": now_ts + 900},
    }
    tasks = [
        {
            "id": "issue-138",
            "capability": "autonomy_ops",
            "value": 90,
            "category": "p0_unblock",
            "unblocks_p0": True,
            "exclusive_groups": ["mailbox_transport_py"],
        },
        {
            "id": "issue-140",
            "capability": "dispatch_optimization",
            "value": 95,
            "category": "revenue_deliverable",
            "unblocks_p0": True,
            "exclusive_groups": ["coipo_dispatcher_py"],
        },
        {
            "id": "issue-139",
            "capability": "heartbeat_lease",
            "value": 90,
            "category": "p0_unblock",
            "exclusive_groups": ["paperclip_coordination_py"],
        },
        {
            "id": "issue-141",
            "capability": "commercial_delivery",
            "value": 100,
            "category": "revenue_deliverable",
        },
        {
            "id": "issue-132",
            "capability": "web_research",
            "value": 80,
            "category": "revenue_deliverable",
        },
    ]
    plan = plan_dispatch(tasks, agents, heartbeats=heartbeats, now_iso=now_iso, now_ts=now_ts)
    plan["accepted_receipts"] = {
        "issue-138": "https://github.com/CarlosVergaraChile/coipo-auto/issues/138#issuecomment-7658120805",
        "issue-140": "https://github.com/CarlosVergaraChile/coipo-auto/issues/140#issuecomment-7658121508",
    }
    return plan


def main(argv=None):
    parser = argparse.ArgumentParser(description="COIPO priority and verified-quota dispatcher")
    parser.add_argument("--demo-live", action="store_true", help="Run live P0 backlog dispatch demo")
    args = parser.parse_args(argv)
    if args.demo_live:
        print(json.dumps(build_live_demo(), ensure_ascii=False, indent=2))
        return 0
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
