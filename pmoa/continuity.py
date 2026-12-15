"""COIPO permanent cross-agent continuity, recovery, backup, and board sync layer.

Reuses existing COIPO components without creating a new orchestrator:
- pmoa.jarvis_coordination.CoordinationStore (optional optimistic SHA store)
- pmoa.agent_heartbeat.HeartbeatRegistry (atomic fenced task leases)
- pmoa.coipo_dispatcher (zero-cost, verified-quota, Perplexity freeze routing)
- pmoa.ollama_guardrails (local-first Ollama bounded classification & escalation)
"""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import time

from pmoa import coipo_dispatcher, ollama_guardrails
from pmoa.agent_heartbeat import HeartbeatRegistry

DEFAULT_REGISTRY_PATH = Path("pmoa/state/continuity_registry.json")
SENSITIVE_PATH_RE = re.compile(
    r"(^|[\\/._-])(token|tokens|secret|secrets|credential|credentials|password|id_rsa|\.env|\.pem|\.key|\.pfx)([\\/._-]|$)",
    re.IGNORECASE,
)
SENSITIVE_CONTENT_RE = re.compile(
    r"(ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AIza[0-9A-Za-z_-]{25,}|sk-[A-Za-z0-9]{20,}|-----BEGIN [A-Z ]+PRIVATE KEY-----)"
)


class OwnershipConflictError(RuntimeError):
    """Raised when attempting to assign a task already held under an active lease."""


class ScopeIsolationError(ValueError):
    """Raised when an assignment violates strict agent scope isolation (e.g., Codex vs Claude)."""


class SensitiveDataError(ValueError):
    """Raised when a backup includes credential paths or token-like contents."""


def _utc_now(now_ts=None):
    ts = time.time() if now_ts is None else float(now_ts)
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat().replace("+00:00", "Z")


def _sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _atomic_write_json(path, payload):
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".continuity_", suffix=".tmp", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(payload, handle, indent=2, sort_keys=True, ensure_ascii=False)
            handle.write("\n")
        os.replace(tmp_name, target)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def _check_safe_file(source_file, rel_posix):
    if SENSITIVE_PATH_RE.search(rel_posix):
        raise SensitiveDataError(f"refusing sensitive path in backup: {rel_posix}")
    data = Path(source_file).read_bytes()
    if b"\x00" not in data[:4096]:
        text = data.decode("utf-8", errors="ignore")
        if SENSITIVE_CONTENT_RE.search(text):
            raise SensitiveDataError(f"refusing secret-like content in backup: {rel_posix}")
    return data


def create_incremental_backup(
    source_root,
    relative_paths,
    backup_root,
    version_label,
    *,
    parent_manifest_path=None,
    now_ts=None,
):
    """Create a self-contained incremental versioned backup with SHA-256 manifest.

    Tracks added, modified, and unchanged files relative to ``parent_manifest_path``
    while materializing every file in the cut directory so restoration verification
    can validate each cut independently in an isolated temporary directory.
    """
    src_root = Path(source_root).resolve()
    dest_dir = Path(backup_root).resolve() / version_label
    dest_dir.mkdir(parents=True, exist_ok=True)

    previous_files = {}
    parent_version = None
    if parent_manifest_path and Path(parent_manifest_path).exists():
        prev = json.loads(Path(parent_manifest_path).read_text(encoding="utf-8"))
        parent_version = prev.get("version")
        previous_files = {entry["path"]: entry for entry in prev.get("files", [])}

    files_meta = []
    added, modified, unchanged = [], [], []
    sha_lines = []

    for rel in sorted(dict.fromkeys(relative_paths)):
        rel_path = Path(rel)
        if rel_path.is_absolute() or ".." in rel_path.parts:
            raise ValueError(f"invalid relative backup path: {rel}")
        rel_posix = rel_path.as_posix()
        src_file = (src_root / rel_path).resolve()
        if src_root not in src_file.parents and src_file != src_root:
            raise ValueError(f"path escapes source_root: {rel}")
        if not src_file.is_file():
            raise FileNotFoundError(f"missing backup source file: {src_file}")

        raw = _check_safe_file(src_file, rel_posix)
        digest = _sha256_bytes(raw)
        size = len(raw)

        out_file = dest_dir / "files" / rel_path
        out_file.parent.mkdir(parents=True, exist_ok=True)
        out_file.write_bytes(raw)

        prev_entry = previous_files.get(rel_posix)
        if prev_entry is None:
            delta = "added"
            added.append(rel_posix)
        elif prev_entry.get("sha256") != digest:
            delta = "modified"
            modified.append(rel_posix)
        else:
            delta = "unchanged"
            unchanged.append(rel_posix)

        files_meta.append(
            {
                "path": rel_posix,
                "sha256": digest,
                "size_bytes": size,
                "delta": delta,
            }
        )
        sha_lines.append(f"{digest}  files/{rel_posix}")

    manifest = {
        "schema_version": "coipo-backup-v1",
        "version": version_label,
        "created_at_utc": _utc_now(now_ts),
        "parent_version": parent_version,
        "added": added,
        "modified": modified,
        "unchanged": unchanged,
        "file_count": len(files_meta),
        "files": files_meta,
    }
    _atomic_write_json(dest_dir / "manifest.json", manifest)
    (dest_dir / "SHA256SUMS.txt").write_text("\n".join(sha_lines) + ("\n" if sha_lines else ""), encoding="utf-8")
    return {
        "backup_dir": str(dest_dir),
        "manifest": manifest,
        "sha256sums_path": str(dest_dir / "SHA256SUMS.txt"),
    }


def verify_backup_restoration(backup_dir, *, now_ts=None):
    """Restore a versioned backup into an isolated temporary directory and verify integrity."""
    bdir = Path(backup_dir).resolve()
    manifest_path = bdir / "manifest.json"
    sums_path = bdir / "SHA256SUMS.txt"
    mismatches = []
    verified_files = 0

    if not manifest_path.is_file() or not sums_path.is_file():
        return {
            "ok": False,
            "backup_dir": str(bdir),
            "checked_at_utc": _utc_now(now_ts),
            "verified_files": 0,
            "mismatches": ["missing manifest.json or SHA256SUMS.txt"],
        }

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    expected_by_path = {}
    for line in sums_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        parts = line.split(None, 1)
        if len(parts) != 2:
            mismatches.append(f"malformed SHA256SUMS line: {line}")
            continue
        digest, rel = parts[0], parts[1].strip()
        expected_by_path[rel] = digest

    manifest_entries = {f"files/{entry['path']}": entry for entry in manifest.get("files", [])}
    if set(expected_by_path.keys()) != set(manifest_entries.keys()):
        mismatches.append("manifest.json file list differs from SHA256SUMS.txt")

    files_dir = bdir / "files"
    with tempfile.TemporaryDirectory(prefix="coipo_restore_check_") as tmpdir:
        restore_root = Path(tmpdir) / "restored"
        if files_dir.is_dir():
            shutil.copytree(files_dir, restore_root)
        else:
            restore_root.mkdir(parents=True, exist_ok=True)

        actual_files = {
            f"files/{p.relative_to(restore_root).as_posix()}": p
            for p in restore_root.rglob("*")
            if p.is_file()
        }

        for extra in sorted(set(actual_files) - set(manifest_entries)):
            mismatches.append(f"unexpected extra file in backup: {extra}")

        for rel_key, entry in sorted(manifest_entries.items()):
            restored_file = actual_files.get(rel_key)
            if restored_file is None:
                mismatches.append(f"missing file in backup payload: {rel_key}")
                continue
            actual_sha = _sha256_file(restored_file)
            if actual_sha != entry["sha256"]:
                mismatches.append(f"manifest sha256 mismatch for {rel_key}")
                continue
            sum_sha = expected_by_path.get(rel_key)
            if sum_sha != actual_sha:
                mismatches.append(f"SHA256SUMS mismatch for {rel_key}")
                continue
            if restored_file.suffix.lower() == ".json":
                try:
                    json.loads(restored_file.read_text(encoding="utf-8"))
                except json.JSONDecodeError as exc:
                    mismatches.append(f"invalid JSON in {rel_key}: {exc}")
                    continue
            verified_files += 1

    return {
        "ok": len(mismatches) == 0 and verified_files == manifest.get("file_count", 0),
        "version": manifest.get("version"),
        "backup_dir": str(bdir),
        "checked_at_utc": _utc_now(now_ts),
        "verified_files": verified_files,
        "expected_files": manifest.get("file_count", 0),
        "mismatches": mismatches,
    }


class ContinuityCoordinator:
    """Stateful continuity manager backed by atomic JSON + HeartbeatRegistry."""

    def __init__(self, registry_path=DEFAULT_REGISTRY_PATH, *, store=None, clock=time.time):
        self.registry_path = Path(registry_path)
        self.store = store
        self.clock = clock
        self.heartbeats = HeartbeatRegistry(store=store, clock=clock)
        self.state = self._load_or_init()
        self._sync_heartbeats_from_state()

    def _default_state(self):
        return {
            "schema_version": "coipo-continuity-v1",
            "updated_at_utc": _utc_now(self.clock()),
            "tasks": {},
            "agents": {},
            "results_log": [],
            "backups": [],
            "restoration_checks": [],
        }

    def _load_or_init(self):
        if self.registry_path.is_file():
            data = json.loads(self.registry_path.read_text(encoding="utf-8"))
            for key, default in self._default_state().items():
                data.setdefault(key, default)
            return data
        return self._default_state()

    def _sync_heartbeats_from_state(self):
        hb_state = self.state.get("heartbeat_snapshot")
        if isinstance(hb_state, dict):
            self.heartbeats._state = {
                "heartbeats": dict(hb_state.get("heartbeats", {})),
                "leases": dict(hb_state.get("leases", {})),
                "fences": dict(hb_state.get("fences", {})),
            }

    def save(self):
        self.state["updated_at_utc"] = _utc_now(self.clock())
        self.state["heartbeat_snapshot"] = {
            "heartbeats": self.heartbeats._state.get("heartbeats", {}),
            "leases": self.heartbeats._state.get("leases", {}),
            "fences": self.heartbeats._state.get("fences", {}),
        }
        _atomic_write_json(self.registry_path, self.state)

    def register_agent(self, agent_meta, *, heartbeat_state="available", ttl_seconds=300):
        aid = agent_meta["id"]
        self.state["agents"][aid] = dict(agent_meta)
        if heartbeat_state in {"available", "busy", "blocked", "quota"}:
            self.heartbeats.register_heartbeat(aid, state=heartbeat_state, ttl_seconds=ttl_seconds)
        self.save()
        return dict(self.state["agents"][aid])

    def upsert_task(self, task):
        tid = str(task["id"])
        existing = self.state["tasks"].get(tid, {})
        merged = {**existing, **task, "id": tid}
        merged.setdefault("status", "pending")
        merged.setdefault("progress_pct", 0)
        self.state["tasks"][tid] = merged
        self.save()
        return dict(merged)

    def commitment_inventory(self, *, now_ts=None, include_github=False, github_issues=None):
        """Return an auditable, prioritized view of tracked open commitments."""
        now = float(self.clock() if now_ts is None else now_ts)
        open_statuses = {"pending", "locked", "running", "in_progress", "assigned", "blocked",
                         "interrupted_recoverable", "awaiting_verification", "paused",
                         "deferred", "needs_approval", "escalated"}
        inventory = []
        for tid, task in self.state.get("tasks", {}).items():
            status = task.get("status", "pending")
            if status not in open_statuses:
                continue
            deadline = task.get("deadline_utc") or task.get("due_at_utc")
            urgency = 0
            if deadline:
                try:
                    due = datetime.fromisoformat(str(deadline).replace("Z", "+00:00"))
                    delta_hours = (due.timestamp() - now) / 3600
                    urgency = 100 if delta_hours < 0 else (80 if delta_hours <= 24 else (40 if delta_hours <= 168 else 0))
                except (TypeError, ValueError, OverflowError):
                    deadline = None
            score = coipo_dispatcher.score_task(task) + urgency
            inventory.append({
                "id": str(tid),
                "source": "continuity_registry",
                "url": task.get("url"),
                "title": task.get("title") or str(tid),
                "status": "paused" if task.get("paused") else status,
                "owner": task.get("owner"),
                "next_action": task.get("next_action"),
                "deadline_utc": deadline,
                "economic_impact": task.get("economic_impact"),
                "priority_score": score,
                "priority_inputs": {
                    "base_value": task.get("value", 0),
                    "category": task.get("category"),
                    "urgency_points": urgency,
                },
                "evidence": task.get("evidence"),
                "blocker": task.get("blocker") or task.get("blocker_reason"),
                "lease_id": task.get("lease_id"),
            })
        remote_status = "not_requested"
        if include_github:
            remote_status = "available"
            if github_issues is None:
                try:
                    from pmoa import jarvis_github
                    token = jarvis_github.github_token()
                    if not token:
                        remote_status, github_issues = "github_token_not_configured", []
                    else:
                        from pmoa.agent_mailbox import Mailbox
                        mailbox = Mailbox(jarvis_github.github_repo(), token)
                        github_issues = list(mailbox._pages("/issues?state=open&sort=created&direction=asc"))
                except (OSError, RuntimeError, ValueError, TimeoutError):
                    remote_status, github_issues = "github_read_failed", []
            local_issue_numbers = {
                str(task.get("source_issue_number") or task.get("github_issue_number") or tid)
                for tid, task in self.state.get("tasks", {}).items()
            }
            priorities = {0: 1000, 1: 500, 2: 250, 3: 100}
            for issue in github_issues or []:
                if not isinstance(issue, dict) or issue.get("state") != "open" or "pull_request" in issue:
                    continue
                number = issue.get("number")
                title = issue.get("title")
                if type(number) is not int or number < 1 or not isinstance(title, str) or not title.strip():
                    continue
                if str(number) in local_issue_numbers:
                    continue
                labels = [
                    label.get("name") for label in issue.get("labels", [])
                    if isinstance(label, dict) and isinstance(label.get("name"), str)
                ]
                match = re.search(r"\bP([0-3])\b", " ".join([title, *labels]), re.IGNORECASE)
                priority = int(match.group(1)) if match else None
                assignees = issue.get("assignees") or []
                due = (issue.get("milestone") or {}).get("due_on")
                inventory.append({
                    "id": f"issue-{number}",
                    "source": "github_issue",
                    "url": issue.get("html_url"),
                    "title": title[:256],
                    "status": "open",
                    "owner": [a.get("login") for a in assignees if isinstance(a, dict) and a.get("login")],
                    "labels": labels,
                    "next_action": None,
                    "deadline_utc": due,
                    "economic_impact": None,
                    "priority_score": priorities.get(priority, 0),
                    "priority_inputs": {"priority_label": f"P{priority}" if priority is not None else None,
                                        "economic_impact": "unknown", "urgency_points": 0},
                    "evidence": None,
                    "evidence_status": "not_fetched_from_issue",
                    "blocker": "blocked_label" if any(label.casefold() == "blocked" for label in labels) else None,
                    "lease_id": None,
                })
        inventory.sort(key=lambda item: (-item["priority_score"], item["deadline_utc"] or "9999", item["id"]))
        improvement_count = sum(1 for item in inventory if item.get("priority_inputs", {}).get("category") == "continuous_improvement")
        productive_count = sum(1 for item in inventory if item.get("priority_inputs", {}).get("category") == "revenue_deliverable")
        classified_count = improvement_count + productive_count
        return {
            "generated_at_utc": _utc_now(now),
            "source": "pmoa.continuity_registry.tasks_and_optional_github_issues",
            "sources": {"continuity_registry": "available", "github_issues": remote_status},
            "open_commitments": inventory,
            "count": len(inventory),
            "github_inventory_status": remote_status,
            "allocation_target_pct": {"productive_commitments": 80, "continuous_improvement": 20},
            "allocation_observed": {
                "productive_commitments": productive_count,
                "continuous_improvement": improvement_count,
                "unclassified": len(inventory) - classified_count,
                "classified_pct": {
                    "productive_commitments": round(productive_count * 100 / classified_count, 1) if classified_count else None,
                    "continuous_improvement": round(improvement_count * 100 / classified_count, 1) if classified_count else None,
                },
            },
        }

    def assign_task(self, task_id, agent_id, *, ttl_seconds=300, request_id=None):
        """Acquire exclusive fenced lease for ``task_id`` under ``agent_id``."""
        tid = str(task_id)
        task = self.state["tasks"].setdefault(tid, {"id": tid, "status": "pending", "progress_pct": 0})
        scope_lock = task.get("scope_lock")
        if scope_lock and scope_lock != agent_id:
            raise ScopeIsolationError(f"task {tid} is scope-locked to '{scope_lock}', cannot assign '{agent_id}'")

        # Refuse takeover if another live owner currently holds a non-expired lease
        now = float(self.clock())
        for lease in self.heartbeats._state.get("leases", {}).values():
            if lease["task_id"] == tid and lease["expires_at_ts"] > now and lease["agent_id"] != agent_id:
                raise OwnershipConflictError(f"task {tid} already owned by {lease['agent_id']}")

        lease = self.heartbeats.acquire_lease(agent_id, tid, ttl_seconds=ttl_seconds, request_id=request_id)
        if lease is None:
            raise OwnershipConflictError(f"cannot acquire exclusive lease for {tid} on {agent_id}")

        task["owner"] = agent_id
        task["status"] = "in_progress"
        task["lease_id"] = lease["lease_id"]
        task["fence"] = lease["fence"]
        task["assigned_at_utc"] = _utc_now(now)
        self.save()
        return dict(lease)

    def detect_disconnected_agents(self, roster=None, *, now_ts=None, now_iso=None):
        """Classify agents as active, on_demand, blocked, quota_exhausted, frozen_policy, or disconnected."""
        eval_ts = float(self.clock() if now_ts is None else now_ts)
        eval_iso = now_iso or _utc_now(eval_ts)
        source_roster = roster if roster is not None else list(self.state.get("agents", {}).values())
        report = []
        hb_map = self.heartbeats._state.get("heartbeats", {})

        for agent in sorted(source_roster, key=lambda a: str(a["id"])):
            aid = agent["id"]
            hb = hb_map.get(aid)
            if aid == "perplexity" and str(eval_iso)[:10] < coipo_dispatcher.PERPLEXITY_REEVALUATION_DATE:
                status = "frozen_policy"
                reasons = [f"perplexity_frozen_until_{coipo_dispatcher.PERPLEXITY_REEVALUATION_DATE}"]
            elif agent.get("quota_status") == "exhausted" or (hb and hb.get("state") == "quota"):
                status = "quota_exhausted"
                reasons = ["quota_exhausted"]
            elif hb and hb.get("state") == "blocked":
                status = "blocked"
                reasons = [hb.get("reason") or "explicit_blocked_heartbeat"]
            elif agent.get("channel_status") == "blocked":
                status = "blocked"
                reasons = [agent.get("blocker_reason") or "channel_blocked"]
            elif hb and hb.get("expires_at_ts", 0) > eval_ts:
                status = "active"
                reasons = []
            elif agent.get("activation_mode") == "on_demand" and agent.get("verified_free") is True:
                status = "on_demand"
                reasons = ["invocable_without_daemon"]
            else:
                status = "disconnected"
                reasons = ["heartbeat_missing_or_expired"]

            report.append(
                {
                    "id": aid,
                    "status": status,
                    "reasons": reasons,
                    "verified_free": bool(agent.get("verified_free")),
                    "quota_status": agent.get("quota_status", "unknown"),
                }
            )
        return report

    def detect_blockers_and_quotas(self, roster=None, *, now_iso=None, now_ts=None):
        eval_ts = float(self.clock() if now_ts is None else now_ts)
        eval_iso = now_iso or _utc_now(eval_ts)
        source_roster = roster if roster is not None else list(self.state.get("agents", {}).values())
        hb_map = self.heartbeats._state.get("heartbeats", {})
        blockers = []
        for agent in sorted(source_roster, key=lambda a: str(a["id"])):
            aid = agent["id"]
            ok, reasons = coipo_dispatcher.is_agent_eligible(
                agent, eval_iso, heartbeat=hb_map.get(aid), now_ts=eval_ts, heartbeat_required=bool(agent.get("require_heartbeat"))
            )
            if not ok:
                blockers.append({"agent_id": aid, "reasons": reasons})
        return blockers

    def recover_interrupted_tasks(self):
        """Release expired leases and mark orphaned tasks as interrupted_recoverable."""
        recovered_count = self.heartbeats.recover_expired_leases()
        active_task_leases = {l["task_id"] for l in self.heartbeats._state.get("leases", {}).values()}
        recovered_tasks = []
        for tid, task in sorted(self.state.get("tasks", {}).items()):
            if task.get("status") == "in_progress" and tid not in active_task_leases:
                task["status"] = "interrupted_recoverable"
                task["previous_owner"] = task.get("owner")
                task["owner"] = None
                task["lease_id"] = None
                task["recovered_at_utc"] = _utc_now(self.clock())
                recovered_tasks.append(tid)
        if recovered_count or recovered_tasks:
            self.save()
        return {"expired_leases_released": recovered_count, "recovered_task_ids": recovered_tasks}

    def release_task(self, task_id, *, lease_id, fence, reason):
        """Explicitly release a task lease and make the commitment recoverable."""
        task = self.state.get("tasks", {}).get(str(task_id))
        if not task or not isinstance(reason, str) or not reason.strip():
            return False
        if task.get("lease_id") != lease_id or task.get("fence") != fence:
            return False
        lease = self.heartbeats._state.get("leases", {}).get(lease_id)
        previous_heartbeat = self.heartbeats._state.get("heartbeats", {}).get(lease.get("agent_id")) if lease else None
        if not self.heartbeats.release_lease(lease_id, fence):
            return False
        if previous_heartbeat and previous_heartbeat.get("state") in {"blocked", "quota"}:
            self.heartbeats.register_heartbeat(
                lease["agent_id"], state=previous_heartbeat["state"],
                ttl_seconds=previous_heartbeat.get("ttl_seconds", 60),
                reason=previous_heartbeat.get("reason"),
            )
        task.update(
            status="interrupted_recoverable",
            previous_owner=task.get("owner"),
            owner=None,
            lease_id=None,
            fence=None,
            lease_release_reason=reason.strip()[:500],
            recovered_at_utc=_utc_now(self.clock()),
        )
        self.save()
        return True

    def verify_and_close_task(self, task_id, *, evidence_root, commit_sha, run_id):
        """Run the deterministic P3 auditor and close only on its passed receipt."""
        task = self.state.get("tasks", {}).get(str(task_id))
        if not task or task.get("paused") is True or task.get("status") in {"paused", "done", "completed"}:
            return {"closed": False, "reason": "task_not_closable"}
        if not isinstance(commit_sha, str) or not re.fullmatch(r"[0-9a-f]{40}", commit_sha):
            return {"closed": False, "reason": "invalid_commit"}
        if not isinstance(run_id, (str, int)) or not str(run_id).isdigit():
            return {"closed": False, "reason": "invalid_run_id"}
        criteria = task.get("acceptance_criteria") or task.get("evidence_criteria") or []
        from pmoa.scripts.auditor import audit_task
        evidence, receipt = audit_task(Path(evidence_root).resolve(), criteria, commit_sha, str(run_id))
        if receipt.get("verdict") != "passed":
            task["verification"] = receipt
            task["status"] = "awaiting_verification"
            self.save()
            return {"closed": False, "reason": "verification_failed"}
        final_status = "needs_approval" if task.get("requires_approval") else "completed"
        task.update(
            status=final_status,
            verified_by="pmoa.scripts.auditor.audit_task",
            verification=receipt,
            evidence=[dict(item) for item in evidence],
            completed_at_utc=_utc_now(self.clock()),
        )
        self.save()
        if final_status == "needs_approval":
            return {"closed": False, "reason": "human_approval_required"}
        return {"closed": True, "reason": "independent_verification_passed"}

    def select_provider(self, task, roster=None, *, now_iso=None, now_ts=None):
        """Route compatible non-critical tasks to local Ollama first; escalate critical work."""
        eval_ts = float(self.clock() if now_ts is None else now_ts)
        eval_iso = now_iso or _utc_now(eval_ts)
        source_roster = roster if roster is not None else list(self.state.get("agents", {}).values())
        hb_map = self.heartbeats._state.get("heartbeats", {})

        route = ollama_guardrails.classify_and_route(
            task.get("description") or task.get("title") or str(task["id"]),
            repo=task.get("repo"),
            repo_confirmed=task.get("repo_confirmed"),
            operation=task.get("operation"),
        )
        if route["decision"] == "block":
            return {"selected_agent": None, "route": route, "mode": "blocked"}

        if route["decision"] == "local_ok" and not task.get("requires_external_service"):
            local_candidates = [a for a in source_roster if a.get("id") in {"ollama", "ollama_local"}]
            for local_agent in local_candidates:
                aid = local_agent["id"]
                ok, _ = coipo_dispatcher.is_agent_eligible(
                    local_agent, eval_iso, heartbeat=hb_map.get(aid), now_ts=eval_ts, heartbeat_required=bool(local_agent.get("require_heartbeat"))
                )
                if ok and task.get("capability") in set(local_agent.get("capabilities", ())):
                    ollama_guardrails.validate_ollama_url(local_agent.get("endpoint", ollama_guardrails.DEFAULT_OLLAMA_URL))
                    return {"selected_agent": aid, "route": route, "mode": "ollama_priority"}

        plan = coipo_dispatcher.plan_dispatch(
            [task],
            source_roster,
            heartbeats=hb_map if hb_map else None,
            now_iso=eval_iso,
            now_ts=eval_ts,
        )
        selected = plan["assignments"][0]["agent_id"] if plan["assignments"] else None
        return {"selected_agent": selected, "route": route, "mode": "cloud_authorized" if selected else "unassigned", "dispatch": plan}

    def reassign_blocked_tasks(self, roster=None, *, now_iso=None, now_ts=None):
        """Reassign only queued or explicitly/lease-recovered commitments.

        An expired heartbeat is an unknown availability signal, never proof that
        an in-flight commitment was abandoned. A live task lease always wins.
        """
        eval_ts = float(self.clock() if now_ts is None else now_ts)
        eval_iso = now_iso or _utc_now(eval_ts)
        source_roster = roster if roster is not None else list(self.state.get("agents", {}).values())
        statuses = {
            item["id"]: item["status"]
            for item in self.detect_disconnected_agents(source_roster, now_ts=eval_ts, now_iso=eval_iso)
        }
        hb_map = self.heartbeats._state.get("heartbeats", {})
        active_task_leases = {
            lease["task_id"] for lease in self.heartbeats._state.get("leases", {}).values()
            if lease.get("expires_at_ts", 0) > eval_ts
        }

        candidates = []
        skipped_locked = []
        for tid, task in sorted(self.state.get("tasks", {}).items()):
            t_status = task.get("status")
            if t_status == "paused" or task.get("paused") is True:
                skipped_locked.append({"task_id": tid, "reason": "commitment_paused"})
                continue
            needs_reassign = t_status in {"pending", "interrupted_recoverable"} and not task.get("owner")
            if not needs_reassign:
                if t_status in {"in_progress", "blocked", "assigned"}:
                    skipped_locked.append({
                        "task_id": tid,
                        "reason": "active_lease" if tid in active_task_leases else "explicit_release_or_lease_recovery_required",
                    })
                continue
            if tid in active_task_leases:
                skipped_locked.append({"task_id": tid, "reason": "active_lease"})
                continue
            if task.get("scope_lock") and statuses.get(task["scope_lock"]) != "active":
                skipped_locked.append({"task_id": tid, "scope_lock": task["scope_lock"], "reason": "strict_scope_isolation"})
                continue
            candidates.append(task)

        plan = coipo_dispatcher.plan_dispatch(
            candidates,
            source_roster,
            blocked=[aid for aid, st in statuses.items() if st in {"blocked", "quota_exhausted", "disconnected"}],
            heartbeats=hb_map if hb_map else None,
            now_iso=eval_iso,
            now_ts=eval_ts,
        )
        reassigned = []
        for item in plan["assignments"]:
            tid, new_owner = item["task_id"], item["agent_id"]
            task = self.state["tasks"][tid]
            old_owner = task.get("owner") or task.get("previous_owner")
            try:
                self.assign_task(tid, new_owner, ttl_seconds=300, request_id=f"commitment:{tid}")
            except OwnershipConflictError:
                skipped_locked.append({"task_id": tid, "reason": "lease_conflict_deduplicated"})
                continue
            task["previous_owner"] = old_owner
            reassigned.append({"task_id": tid, "from": old_owner, "to": new_owner})

        if reassigned:
            self.save()
        return {"reassigned": reassigned, "skipped_locked": skipped_locked, "dispatch": plan}

    def record_result(
        self,
        task_id,
        *,
        product,
        owner,
        commit_sha,
        command,
        result,
        limitations,
        next_decision,
        status="completed",
        progress_pct=100,
        test_summary=None,
    ):
        """Record verifiable execution evidence aligned with LEEME_COIPO traceability."""
        tid = str(task_id)
        persisted_status = "awaiting_verification" if status == "completed" else status
        entry = {
            "recorded_at_utc": _utc_now(self.clock()),
            "task_id": tid,
            "product": product,
            "owner": owner,
            "commit_sha": commit_sha,
            "command": command,
            "result": result,
            "limitations": limitations,
            "next_decision": next_decision,
            "status": persisted_status,
        }
        if test_summary is not None:
            entry["test_summary"] = test_summary
        self.state["results_log"].append(entry)

        task = self.state["tasks"].setdefault(tid, {"id": tid})
        task.update(
            {
                "product": product,
                "owner": owner,
                "commit_sha": commit_sha,
                "last_result": result,
                "limitations": limitations,
                "next_decision": next_decision,
                "status": persisted_status,
                "progress_pct": progress_pct,
            }
        )
        self.save()
        return dict(entry)

    def create_backup(self, source_root, relative_paths, backup_root, version_label):
        parent = self.state["backups"][-1]["manifest_path"] if self.state.get("backups") else None
        out = create_incremental_backup(
            source_root,
            relative_paths,
            backup_root,
            version_label,
            parent_manifest_path=parent,
            now_ts=self.clock(),
        )
        self.state["backups"].append(
            {
                "version": version_label,
                "backup_dir": out["backup_dir"],
                "manifest_path": str(Path(out["backup_dir"]) / "manifest.json"),
                "created_at_utc": out["manifest"]["created_at_utc"],
                "file_count": out["manifest"]["file_count"],
            }
        )
        self.save()
        return out

    def verify_restore(self, backup_dir):
        report = verify_backup_restoration(backup_dir, now_ts=self.clock())
        self.state["restoration_checks"].append(
            {
                "checked_at_utc": report["checked_at_utc"],
                "version": report.get("version"),
                "ok": report["ok"],
                "verified_files": report["verified_files"],
            }
        )
        self.save()
        return report


def _run_self_test():
    with tempfile.TemporaryDirectory(prefix="coipo_continuity_selftest_") as tmp:
        root = Path(tmp)
        src = root / "workspace"
        src.mkdir()
        (src / "sample.json").write_text('{"ok": true}\n', encoding="utf-8")
        coord = ContinuityCoordinator(root / "registry.json")
        coord.register_agent(
            {
                "id": "ollama_local",
                "capabilities": ["json_qa"],
                "capacity": 1,
                "verified_free": True,
                "max_marginal_cost": 0,
                "quota_status": "verified_available",
                "endpoint": "http://127.0.0.1:11434",
            },
            heartbeat_state="available",
        )
        provider = coord.select_provider(
            {"id": "qa-1", "capability": "json_qa", "description": "Validar json esquema tablero", "repo": "CarlosVergaraChile/coipo-auto"}
        )
        assert provider["selected_agent"] == "ollama_local"
        backup = coord.create_backup(src, ["sample.json"], root / "backups", "v1")
        restore = coord.verify_restore(backup["backup_dir"])
        assert restore["ok"] is True and restore["verified_files"] == 1
    return {"self_test": "ok"}


def main(argv=None):
    parser = argparse.ArgumentParser(description="COIPO continuity coordinator CLI")
    parser.add_argument("--registry", default=str(DEFAULT_REGISTRY_PATH))
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--self-test", action="store_true")
    group.add_argument("--status", action="store_true")
    group.add_argument("--commitments", action="store_true")
    parser.add_argument("--github", action="store_true", help="Include all open GitHub Issues using existing read access")
    group.add_argument("--verify-restore", metavar="BACKUP_DIR")
    args = parser.parse_args(argv)

    if args.self_test:
        print(json.dumps(_run_self_test(), sort_keys=True))
        return 0
    if args.verify_restore:
        report = verify_backup_restoration(args.verify_restore)
        print(json.dumps(report, indent=2, sort_keys=True))
        return 0 if report["ok"] else 1
    coord = ContinuityCoordinator(args.registry)
    if args.commitments:
        print(json.dumps(coord.commitment_inventory(include_github=args.github), indent=2, sort_keys=True))
        return 0
    print(
        json.dumps(
            {
                "updated_at_utc": coord.state.get("updated_at_utc"),
                "task_count": len(coord.state.get("tasks", {})),
                "agents": coord.detect_disconnected_agents(),
                "backups": len(coord.state.get("backups", [])),
                "restoration_checks": len(coord.state.get("restoration_checks", [])),
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
