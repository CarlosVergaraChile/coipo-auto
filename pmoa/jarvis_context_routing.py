"""Selective capability routing and durable context rollover for JARVIS 2.0.

Pure policy and snapshot-adaptation helpers with fail-closed secret checks.
Does not modify account connectors, permissions, or invoke paid APIs.
"""
from hashlib import sha256
import json
import math
import re
import time

NEEDS = {
    "analysis": (),
    "code": ("repo_read", "sandbox_test"),
    "research": ("web_read",),
    "document": ("file_read", "document_write"),
    "audit": ("repo_read", "sandbox_test"),
    "repo_inspect": ("repo_read",),
    "ops": (),
}

FIELDS = (
    "goal",
    "constraints",
    "decisions",
    "evidence",
    "pending",
    "next_action",
    "approvals",
    "budget",
)

VALID_SWITCHES = ("OFF", "AUTO", "ON")

EXECUTOR_CAPABILITIES = (
    ("ollama", ()),
    ("repo_readonly", ("repo_read",)),
    ("codex", ("repo_read", "sandbox_test")),
    ("gemini", ("repo_read",)),
    ("claude", ("repo_read",)),
    ("mission_ops", ("repo_read",)),
    ("system_info", ()),
)

# Only these known local executors can operate without a provider quota.
# Unknown and remote executors require an explicit, valid remaining quota.
UNMETERED_LOCAL_EXECUTORS = frozenset(("ollama", "repo_readonly", "system_info"))

_SECRET_PATTERNS = (
    re.compile(r"gho_[A-Za-z0-9_]{8,}"),
    re.compile(r"ghp_[A-Za-z0-9_]{8,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{8,}"),
    re.compile(r"AIza[0-9A-Za-z_\-]{12,}"),
    re.compile(r"sk-[A-Za-z0-9_\-]{12,}"),
    re.compile(r"Bearer\s+[A-Za-z0-9._\-]{8,}"),
    re.compile(r"-----BEGIN [A-Z0-9 ]+-----"),
    re.compile(r"JARVIS_WORKER_TOKEN\s*=\s*\S+"),
    re.compile(r"JARVIS_ACCESS_TOKEN\s*=\s*\S+"),
    re.compile(r"JARVIS_MCP_TOKEN\s*=\s*\S+"),
    re.compile(r"(?i)\bpassword\s*=\s*\S+"),
)


def contains_secret(text) -> bool:
    """Return True if text matches a known secret/credential pattern."""
    raw = str(text or "")
    return any(pattern.search(raw) for pattern in _SECRET_PATTERNS)


def parse_agy_usage(raw_text) -> dict:
    """Parse real `agy usage` output into per-provider remaining quota percentages.

    Returns {} when output is empty or unparseable; never fabricates quotas.
    """
    quotas = {}
    for line in str(raw_text or "").splitlines():
        m = re.match(
            r"^\s*(Gemini Models|Claude and GPT models)\s+(Weekly Limit Remaining|Five Hour Limit Remaining)\s+(\d{1,3})%",
            line.strip(),
            re.IGNORECASE,
        )
        if not m:
            continue
        family, window, pct_str = m.group(1).lower(), m.group(2).lower(), m.group(3)
        agent = "gemini" if "gemini" in family else "claude"
        key = "weekly_pct" if "weekly" in window else "five_hour_pct"
        pct = int(pct_str)
        if pct > 100:
            continue
        quotas.setdefault(agent, {})[key] = pct
    return quotas


def _numeric_quota(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if 0 <= value <= 100 and math.isfinite(value) else None


def select(
    task,
    providers,
    authorized,
    *,
    switches=None,
    min_quota_pct=10,
    required_skills=(),
    required_connectors=(),
):
    """Select the first eligible zero-extra-cost provider with minimal tools.

    Fail-closed on unknown task class, missing tool authorization, unknown
    switch values, exhausted/low/unknown metered quota, missing required skills/connectors,
    unavailable providers, or unverified zero_extra_cost.
    """
    if task not in NEEDS:
        raise ValueError("unknown task class")
    required = set(NEEDS[task])
    if not required <= set(authorized or ()):
        return None
    req_skills = set(required_skills or ())
    req_connectors = set(required_connectors or ())
    switch_map = switches if isinstance(switches, dict) else {}
    on_tier = []
    auto_tier = []
    for provider in providers or ():
        pid = provider.get("id")
        if not pid:
            continue
        sw = str(switch_map.get(pid, "AUTO")).upper()
        if sw not in VALID_SWITCHES or sw == "OFF":
            continue
        if provider.get("quota_exhausted") is True:
            continue
        q_pct = _numeric_quota(provider.get("quota_remaining_pct"))
        if q_pct is None and (
            pid not in UNMETERED_LOCAL_EXECUTORS
            or provider.get("quota_remaining_pct") is not None
        ):
            continue
        if q_pct is not None and q_pct < float(min_quota_pct):
            continue
        if req_skills and not req_skills <= set(provider.get("skills", ())):
            continue
        if req_connectors and not req_connectors <= set(provider.get("connectors", ())):
            continue
        if (
            provider.get("available") is True
            and provider.get("zero_extra_cost") is True
            and required <= set(provider.get("capabilities", ()))
        ):
            entry = {
                "provider": pid,
                "tools": sorted(required),
                "fresh_session": provider.get("fresh_session") is True,
                "switch": sw,
            }
            if sw == "ON":
                on_tier.append(entry)
            else:
                auto_tier.append(entry)
    ordered = on_tier + auto_tier
    return ordered[0] if ordered else None


def rollover(used, limit, *, boundary=False, context_failure=False):
    """Decide whether to roll over to a fresh session without guessing tokens."""
    if boundary or context_failure:
        return True
    if used is None or limit is None or limit <= 0 or used < 0:
        return False
    return used * 10 >= limit * 7


def checkpoint(state):
    """Build a versioned, canonical SHA-256 checkpoint rejecting secret patterns."""
    if not isinstance(state, dict) or any(k not in state for k in FIELDS):
        raise ValueError("incomplete checkpoint")
    payload = json.dumps(
        {k: state[k] for k in FIELDS},
        sort_keys=True,
        ensure_ascii=False,
        allow_nan=False,
    )
    if contains_secret(payload):
        raise ValueError("secret_detected_in_checkpoint")
    return {
        "version": 1,
        "payload": payload,
        "sha256": sha256(payload.encode("utf-8")).hexdigest(),
    }


def verify_checkpoint(record):
    """Verify checkpoint version, SHA-256 integrity, required fields, and secret safety."""
    if not isinstance(record, dict) or record.get("version") != 1:
        raise ValueError("invalid checkpoint")
    payload = record.get("payload")
    digest = record.get("sha256")
    if not isinstance(payload, str) or not isinstance(digest, str):
        raise ValueError("invalid checkpoint")
    if sha256(payload.encode("utf-8")).hexdigest() != digest:
        raise ValueError("invalid checkpoint")
    if contains_secret(payload):
        raise ValueError("secret_detected_in_checkpoint")
    state = json.loads(payload)
    if not isinstance(state, dict) or set(state) != set(FIELDS):
        raise ValueError("invalid fields")
    return state


def resume(record, provider):
    """Prepare a verified resume envelope for a fresh session or manual handoff."""
    state = verify_checkpoint(record)
    return {
        "mode": "fresh_session" if provider.get("fresh_session") is True else "manual_handoff",
        "provider": provider["id"],
        "state": state,
        "checkpoint_sha256": record["sha256"],
        "allowed_tools": list(provider.get("selected_tools") or ()),
    }


def build_handoff(record, provider, *, selected_tools=()):
    """Build a portable cross-session/cross-provider handoff envelope."""
    prov = dict(provider)
    prov["selected_tools"] = list(selected_tools)
    resumed = resume(record, prov)
    state = resumed["state"]
    handoff_text = (
        f"[COIPO HANDOFF v1 | mode={resumed['mode']} | provider={resumed['provider']} | "
        f"sha256={resumed['checkpoint_sha256']}]\n"
        f"Goal: {state['goal']}\n"
        f"Constraints: {state['constraints']}\n"
        f"Decisions: {state['decisions']}\n"
        f"Evidence: {state['evidence']}\n"
        f"Pending: {state['pending']}\n"
        f"Next action: {state['next_action']}\n"
        f"Approvals: {state['approvals']}\n"
        f"Budget: {state['budget']}\n"
        f"Allowed tools: {', '.join(resumed['allowed_tools']) or 'none'}"
    )
    return {**resumed, "handoff_text": handoff_text}


def compact_checkpoint_prompt(record, instruction):
    """Build a minimal verified checkpoint prompt to cut redundant token spend."""
    state = verify_checkpoint(record)
    digest_short = record["sha256"][:12]
    prompt = (
        f"CHECKPOINT {digest_short}\n"
        f"Goal: {state['goal']}\n"
        f"Constraints: {state['constraints']}\n"
        f"Evidence: {state['evidence']}\n"
        f"Next: {state['next_action']}\n"
        f"Budget: {state['budget']}\n"
        f"Task: {str(instruction or '').strip()}"
    )
    full_chars = len(record["payload"])
    compact_chars = len(prompt)
    return {
        "prompt": prompt,
        "checkpoint_sha256": record["sha256"],
        "compact_chars": compact_chars,
        "full_payload_chars": full_chars,
        "chars_saved": max(0, full_chars - compact_chars),
    }


def _extract_workers(snapshot):
    if not isinstance(snapshot, dict):
        return []
    if "workers" in snapshot:
        raw = snapshot.get("workers")
        if isinstance(raw, list):
            return [w for w in raw if isinstance(w, dict)]
        if isinstance(raw, dict):
            return [w for w in raw.values() if isinstance(w, dict)]
        return []
    return [w for w in snapshot.values() if isinstance(w, dict)]


def _worker_is_eligible(worker, *, now_ts, online_ttl_s):
    caps = worker.get("capabilities") if isinstance(worker.get("capabilities"), dict) else {}
    if caps.get("zero_extra_cost") is not True:
        return False
    if caps.get("memory_guard_active") is True:
        return False
    if "online" in worker and worker.get("online") is not True:
        return False
    heartbeat = worker.get("last_heartbeat_ts")
    if isinstance(heartbeat, bool) or not isinstance(heartbeat, (int, float)):
        return False
    ref_now = time.time() if now_ts is None else float(now_ts)
    age = ref_now - heartbeat
    if not (0 <= age <= float(online_ttl_s)):
        return False
    eff_status = worker.get("effective_status")
    if eff_status is None:
        eff_status = worker.get("status") or "idle"
    return eff_status == "idle"


def profiles_from_workers(snapshot, *, now_ts=None, online_ttl_s=90.0):
    """Derive provider capability profiles from live worker telemetry.

    Fail-closed on fresh_session: only True when an eligible online worker
    explicitly declares agent in capabilities.stateless_executors or sets
    capabilities.fresh_session is True.
    """
    workers = _extract_workers(snapshot)
    result = []
    for agent, caps_needed in EXECUTOR_CAPABILITIES:
        eligible = []
        for w in workers:
            if agent not in (w.get("executors") or ()):
                continue
            if not _worker_is_eligible(w, now_ts=now_ts, online_ttl_s=online_ttl_s):
                continue
            wcaps = w.get("capabilities") if isinstance(w.get("capabilities"), dict) else {}
            if agent == "ollama" and "ollama_models" in wcaps and not wcaps.get("ollama_models"):
                continue
            eligible.append(w)
        available = bool(eligible)
        fresh = False
        quota_remaining_pct = None
        quota_exhausted = False
        if available:
            quota_vals = []
            quota_unknown = False
            for w in eligible:
                wcaps = w.get("capabilities") if isinstance(w.get("capabilities"), dict) else {}
                stateless = wcaps.get("stateless_executors") or ()
                if wcaps.get("fresh_session") is True or agent in stateless:
                    fresh = True
                pquotas = wcaps.get("provider_quotas")
                known = False
                if isinstance(pquotas, dict) and isinstance(pquotas.get(agent), dict):
                    aq = pquotas[agent]
                    if aq.get("exhausted") is True:
                        quota_exhausted = True
                    nums = [_numeric_quota(aq[k]) for k in
                            ("weekly_pct", "five_hour_pct", "remaining_pct") if k in aq]
                    if nums and all(n is not None for n in nums):
                        quota_vals.append(min(nums))
                        known = True
                if not known:
                    quota_unknown = True
            # The relay claim is provider-based, not worker-bound: one known
            # quota must not mask an unknown quota on another eligible worker.
            if quota_vals and not quota_unknown:
                quota_remaining_pct = min(quota_vals)
        profile = {
            "id": agent,
            "available": available,
            "zero_extra_cost": available,
            "capabilities": list(caps_needed),
            "fresh_session": fresh,
            "eligible_worker_ids": sorted(
                str(w.get("worker_id") or "") for w in eligible if w.get("worker_id")
            ),
        }
        if quota_remaining_pct is not None:
            profile["quota_remaining_pct"] = quota_remaining_pct
        if quota_exhausted:
            profile["quota_exhausted"] = True
        result.append(profile)
    return result


def plan_routed_task(
    snapshot,
    task_class,
    record,
    *,
    authorized=(),
    switches=None,
    now_ts=None,
    online_ttl_s=90.0,
    extra_providers=(),
):
    """Plan provider, minimal tools, and verified handoff for a task class."""
    verify_checkpoint(record)
    candidates = profiles_from_workers(snapshot, now_ts=now_ts, online_ttl_s=online_ttl_s)
    if extra_providers:
        candidates.extend(dict(p) for p in extra_providers if isinstance(p, dict))
    chosen = select(task_class, candidates, authorized, switches=switches)
    if chosen is None:
        return None
    profile = next(p for p in candidates if p["id"] == chosen["provider"])
    handoff = build_handoff(record, profile, selected_tools=chosen["tools"])
    return {
        "agent": chosen["provider"],
        "tools": chosen["tools"],
        "switch": chosen["switch"],
        "session_mode": handoff["mode"],
        "checkpoint_sha256": handoff["checkpoint_sha256"],
        "handoff": handoff,
        "provider_profile": profile,
    }
