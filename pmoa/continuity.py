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
        """Reassign tasks held by blocked, quota-exhausted, or disconnected agents when safe."""
        eval_ts = float(self.clock() if now_ts is None else now_ts)
        eval_iso = now_iso or _utc_now(eval_ts)
        source_roster = roster if roster is not None else list(self.state.get("agents", {}).values())
        statuses = {item["id"]: item["status"] for item in self.detect_disconnected_agents(source_roster, now_ts=eval_ts, now_iso=eval_iso)}
        hb_map = self.heartbeats._state.get("heartbeats", {})

        candidates = []
        skipped_locked = []
        for tid, task in sorted(self.state.get("tasks", {}).items()):
            owner = task.get("owner")
            t_status = task.get("status")
            needs_reassign = t_status == "interrupted_recoverable" or (
                t_status in {"pending", "in_progress", "blocked"} and (not owner or statuses.get(owner) in {"blocked", "quota_exhausted", "disconnected"})
            )
            if not needs_reassign:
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
            old_owner = task.get("owner")
            task["previous_owner"] = old_owner
            task["owner"] = new_owner
            task["status"] = "assigned"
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
            "status": status,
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
                "status": status,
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
