"""Idle-only DMAIC continuous self-improvement (Kaizen) engine for JARVIS (COIPO)."""

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import threading
import time
from urllib.request import ProxyHandler, Request, build_opener

from pmoa import capataz
from pmoa.jarvis_local_worker import get_available_memory_mb
from pmoa.jarvis_opportunities import DEFAULT_REPO_ROOT
from pmoa.jarvis_product_factory import DEFAULT_DELIVERABLES_ROOT, verify_product_package

DEFAULT_KAIZEN_HISTORY_FILE = DEFAULT_REPO_ROOT / "pmoa/state/kaizen_history.json"
DEFAULT_MIN_FREE_RAM_MB = 2048
DEFAULT_COOLDOWN_SECONDS = 3600
DEFAULT_MAX_DAILY_RUNS = 4
MIN_LLM_FIVE_HOUR_PCT = 35
MIN_LLM_WEEKLY_PCT = 25


def utc_now(ts=None):
    dt = datetime.now(timezone.utc) if ts is None else datetime.fromtimestamp(float(ts), tz=timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _load_history(history_file: Path) -> dict:
    if not history_file.is_file():
        return {"schema_version": "jarvis-kaizen-history-v1", "runs": []}
    try:
        data = json.loads(history_file.read_text(encoding="utf-8"))
    except Exception:
        data = {}
    if not isinstance(data, dict):
        data = {}
    data.setdefault("schema_version", "jarvis-kaizen-history-v1")
    if not isinstance(data.get("runs"), list):
        data["runs"] = []
    return data


def _save_history(history_file: Path, data: dict) -> None:
    history_file.parent.mkdir(parents=True, exist_ok=True)
    tmp = history_file.with_name(f"{history_file.name}.{secrets.token_hex(4)}.tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, history_file)


def evaluate_idle_eligibility(
    *,
    queue_snapshot=None,
    available_ram_mb=None,
    min_free_ram_mb=DEFAULT_MIN_FREE_RAM_MB,
    agy_usage=None,
    requires_llm=False,
    history=None,
    now_ts=None,
    cooldown_seconds=DEFAULT_COOLDOWN_SECONDS,
    max_daily_runs=DEFAULT_MAX_DAILY_RUNS,
    force=False,
) -> dict:
    """Evaluate strict idle, RAM, cooldown, daily-cap, and quota eligibility."""
    ts = time.time() if now_ts is None else float(now_ts)
    reasons = []

    q = queue_snapshot if isinstance(queue_snapshot, dict) else {}
    business_queued = int(q.get("business_queued", 0) or 0)
    ops_queued = int(q.get("ops_queued", 0) or 0)
    business_running = int(q.get("business_running", 0) or 0)
    ops_running = int(q.get("ops_running", 0) or 0)
    idle_running = int(q.get("idle_improvement_running", 0) or 0)

    if business_queued > 0 or business_running > 0:
        reasons.append("priority_business_work_active")
    if ops_queued > 0 or ops_running > 0:
        reasons.append("priority_ops_work_active")
    if idle_running > 0:
        reasons.append("idle_improvement_already_running")

    ram_mb = get_available_memory_mb() if available_ram_mb is None else available_ram_mb
    if ram_mb is None or float(ram_mb) < float(min_free_ram_mb):
        reasons.append(f"insufficient_free_ram_mb:{ram_mb}<{min_free_ram_mb}")

    hist = history if isinstance(history, dict) else {"runs": []}
    runs = [r for r in (hist.get("runs") or []) if isinstance(r, dict)]
    today_prefix = utc_now(ts)[:10]
    runs_today = sum(1 for r in runs if str(r.get("executed_at_utc") or "").startswith(today_prefix))
    last_run_ts = max((float(r.get("executed_at_ts") or 0.0) for r in runs), default=0.0)

    if not force:
        if last_run_ts > 0.0 and (ts - last_run_ts) < float(cooldown_seconds):
            reasons.append(f"cooldown_active:{int(cooldown_seconds - (ts - last_run_ts))}s")
        if runs_today >= int(max_daily_runs):
            reasons.append(f"daily_run_cap_reached:{runs_today}>={max_daily_runs}")

    usage_checked = False
    if requires_llm:
        usage = capataz.fetch_agy_usage() if agy_usage is None else agy_usage
        usage_checked = True
        if not isinstance(usage, dict) or not usage:
            reasons.append("agy_usage_unavailable_for_llm_kaizen")
        else:
            healthy_pool = False
            for pool_data in usage.values():
                if not isinstance(pool_data, dict):
                    continue
                five_h = pool_data.get("five_hour_remaining_pct")
                weekly = pool_data.get("weekly_remaining_pct")
                if (
                    isinstance(five_h, (int, float))
                    and isinstance(weekly, (int, float))
                    and float(five_h) >= MIN_LLM_FIVE_HOUR_PCT
                    and float(weekly) >= MIN_LLM_WEEKLY_PCT
                ):
                    healthy_pool = True
                    break
            if not healthy_pool:
                reasons.append("insufficient_llm_quota_for_idle_kaizen")

    return {
        "eligible": len(reasons) == 0,
        "reasons": reasons,
        "metrics": {
            "evaluated_at_utc": utc_now(ts),
            "available_ram_mb": ram_mb,
            "min_free_ram_mb": int(min_free_ram_mb),
            "runs_today": runs_today,
            "max_daily_runs": int(max_daily_runs),
            "cooldown_seconds": int(cooldown_seconds),
            "requires_llm": bool(requires_llm),
            "cloud_quota_checked": usage_checked,
            "queue_snapshot": {
                "business_queued": business_queued,
                "ops_queued": ops_queued,
                "business_running": business_running,
                "ops_running": ops_running,
                "idle_improvement_running": idle_running,
            },
            "measurement_source": "observed_real",
        },
    }


def _audit_test_coverage(repo_root: Path) -> dict:
    pmoa_dir = Path(repo_root) / "pmoa"
    tests_dir = pmoa_dir / "tests"
    modules = sorted(
        p.stem for p in pmoa_dir.glob("*.py")
        if p.stem != "__init__" and not p.stem.startswith("_")
    )
    existing_tests = {p.stem for p in tests_dir.glob("test_*.py")} if tests_dir.is_dir() else set()
    missing = [m for m in modules if f"test_{m}" not in existing_tests]
    return {
        "total_modules": len(modules),
        "modules_with_direct_test_file": len(modules) - len(missing),
        "missing_direct_tests": missing,
        "coverage_ratio": round((len(modules) - len(missing)) / len(modules), 3) if modules else 1.0,
    }


def _audit_deliverables_p3(deliverables_root: Path) -> dict:
    root = Path(deliverables_root)
    if not root.is_dir():
        return {"packages_total": 0, "packages_verified": 0, "failed_packages": []}
    pkgs = sorted(d for d in root.iterdir() if d.is_dir())
    failed = []
    verified = 0
    for pkg in pkgs:
        res = verify_product_package(pkg)
        if res.get("ok"):
            verified += 1
        else:
            failed.append({"package": pkg.name, "errors": res.get("errors", [])})
    return {
        "packages_total": len(pkgs),
        "packages_verified": verified,
        "failed_packages": failed,
    }


def _audit_capability_registry(repo_root: Path) -> dict:
    root = Path(repo_root)
    reg_path = root / "playbook/functional-capability-registry.json"
    maint_path = root / "docs/coipo-maintenance.json"
    issues = []
    domains_count = 0
    if not reg_path.is_file():
        issues.append("missing_capability_registry")
    else:
        try:
            reg = json.loads(reg_path.read_text(encoding="utf-8"))
            domains = reg.get("domains") or []
            domains_count = len(domains)
            for dom in domains:
                if not dom.get("id") or not dom.get("dmaic_verification_gate"):
                    issues.append(f"incomplete_domain:{dom.get('id')}")
        except Exception as exc:
            issues.append(f"invalid_registry_json:{exc}")
    if not maint_path.is_file():
        issues.append("missing_coipo_maintenance")
    return {
        "domains_count": domains_count,
        "issues_found": len(issues),
        "issues": issues,
        "consistent": len(issues) == 0,
    }


def _audit_catalog_freshness(repo_root: Path, *, offline=True, opener=None) -> dict:
    cat_path = Path(repo_root) / "docs/data-library/catalog.json"
    if not cat_path.is_file():
        return {"sources_total": 0, "ckan_probed": 0, "ckan_reachable": 0, "offline": offline}
    sources = json.loads(cat_path.read_text(encoding="utf-8")).get("sources") or []
    ckan_urls = []
    for src in sources:
        for art in src.get("artifacts") or []:
            u = str(art.get("url") or "")
            if "package_show" in u:
                ckan_urls.append(u)
    if offline:
        return {
            "sources_total": len(sources),
            "ckan_endpoints_declared": len(ckan_urls),
            "ckan_probed": 0,
            "ckan_reachable": 0,
            "offline": True,
        }
    op = opener or build_opener(ProxyHandler({}))
    reachable = 0
    for u in ckan_urls:
        try:
            with op.open(Request(u, headers={"Accept": "application/json", "User-Agent": "COIPO-Kaizen/1.0"}), timeout=8.0) as resp:
                if resp.status == 200:
                    reachable += 1
        except Exception:
            pass
    return {
        "sources_total": len(sources),
        "ckan_endpoints_declared": len(ckan_urls),
        "ckan_probed": len(ckan_urls),
        "ckan_reachable": reachable,
        "offline": False,
    }


def _metric_value(fm: dict, key: str, cast, *fallback_keys):
    """Return the metric as `cast(value)`, or None when it is absent, null or not numeric.

    A missing metric is never coerced to zero: that would silence threshold alerts.
    """
    for k in (key, *fallback_keys):
        if k in fm and fm.get(k) is not None:
            try:
                return cast(fm[k])
            except (TypeError, ValueError):
                return None
    return None


def _audit_worker_flow_health(flow_metrics=None) -> dict:
    fm = flow_metrics if isinstance(flow_metrics, dict) else {}
    writes = _metric_value(fm, "gcs_writes", int)
    skipped = _metric_value(fm, "gcs_writes_skipped", int)
    # Prefer the durable monotonic counter when the status endpoint provides it.
    requeued = _metric_value(fm, "requeued_total", int, "requeued_tasks")
    avg_wait = _metric_value(fm, "avg_queue_wait_seconds", float)

    missing = [
        name for name, value in (
            ("gcs_writes", writes),
            ("gcs_writes_skipped", skipped),
            ("requeued_tasks", requeued),
            ("avg_queue_wait_seconds", avg_wait),
        )
        if value is None
    ]
    total_ops = (writes + skipped) if (writes is not None and skipped is not None) else None
    skip_ratio = round(skipped / total_ops, 4) if total_ops else None

    alerts = []
    if missing:
        alerts.append("metric_missing")
    if requeued is not None and requeued > 3:
        alerts.append("elevated_requeued_tasks")
    if avg_wait is not None and avg_wait > 15.0:
        alerts.append("high_queue_wait_seconds")
    if skip_ratio is not None and skip_ratio < 0.5 and total_ops >= 20:
        alerts.append("low_gcs_write_skip_ratio")
    return {
        "observed_flow_metrics_present": bool(fm),
        "missing_metrics": missing,
        "gcs_writes": writes,
        "gcs_writes_skipped": skipped,
        "gcs_skip_ratio": skip_ratio,
        "requeued_tasks": requeued,
        "avg_queue_wait_seconds": avg_wait,
        "alerts": alerts,
    }


_OPERATIONAL_FLOW_ALERTS = frozenset({
    "elevated_requeued_tasks",
    "high_queue_wait_seconds",
    "low_gcs_write_skip_ratio",
})


def _operational_flow_alerts(alerts) -> list:
    return [a for a in (alerts or []) if a in _OPERATIONAL_FLOW_ALERTS]


def discover_kaizen_candidates(repo_root: Path, *, deliverables_root=None, flow_metrics=None) -> list:
    """Discover measurable DMAIC Kaizen backlog candidates ordered by priority."""
    root = Path(repo_root)
    deliv = Path(deliverables_root) if deliverables_root else (root / "pmoa/deliverables")
    cov = _audit_test_coverage(root)
    p3 = _audit_deliverables_p3(deliv)
    reg = _audit_capability_registry(root)
    flow = _audit_worker_flow_health(flow_metrics)

    return [
        {
            "candidate_id": "kaizen-deliverables-p3-verify",
            "title": "Verificar integridad criptográfica P3 y políticas en entregables",
            "hypothesis": "Verificar periódicamente SHA256SUMS.txt y guardas cero-PII previene deriva o corrupción silenciosa de paquetes.",
            "requires_llm": False,
            "priority": 100 if p3["failed_packages"] else 75,
            "baseline": p3,
        },
        {
            "candidate_id": "kaizen-test-coverage-audit",
            "title": "Auditar brecha de archivos de prueba unitaria por módulo pmoa/",
            "hypothesis": "Identificar módulos sin test_<modulo>.py directo orienta mejoras incrementales de confiabilidad.",
            "requires_llm": False,
            "priority": 90 if cov["missing_direct_tests"] else 60,
            "baseline": cov,
        },
        {
            "candidate_id": "kaizen-worker-flow-health",
            "title": "Auditar salud de flujo del worker y ahorro de escrituras GCS",
            "hypothesis": "Detectar aumento en requeued_tasks, latencia de cola o pérdida de skip-writes habilita remediación temprana.",
            "requires_llm": False,
            # Only real operational alerts raise priority. metric_missing stays visible in
            # flow["alerts"] / flow["missing_metrics"] but must not displace other candidates.
            "priority": 95 if _operational_flow_alerts(flow["alerts"]) else 70,
            "baseline": flow,
        },
        {
            "candidate_id": "kaizen-capability-registry-audit",
            "title": "Auditar consistencia del registro funcional de capacidades y mantenimiento",
            "hypothesis": "Mantener intactos los gates DMAIC de #162 evita activar candidatos sin evidencia.",
            "requires_llm": False,
            "priority": 85 if not reg["consistent"] else 65,
            "baseline": reg,
        },
        {
            "candidate_id": "kaizen-catalog-freshness-audit",
            "title": "Auditar frescura y disponibilidad del catálogo de fuentes públicas",
            "hypothesis": "Detectar endpoints CKAN caídos o nuevos recursos alimenta el radar de oportunidades.",
            "requires_llm": False,
            "priority": 68,
            "baseline": {"offline_preview": True},
        },
    ]


def _select_candidate(candidates: list, history: dict) -> dict:
    """Select next Kaizen candidate using fair LRU rotation while keeping priority>=95 preemption."""
    runs = [r for r in (history.get("runs") or []) if isinstance(r, dict)]
    last_seen = {}
    for idx, run in enumerate(runs):
        cid = run.get("candidate_id")
        if cid:
            last_seen[cid] = idx
    scored = sorted(
        candidates,
        key=lambda c: (
            0 if int(c.get("priority", 0)) >= 95 else 1,
            last_seen.get(c["candidate_id"], -1),
            -int(c.get("priority", 0)),
            str(c["candidate_id"]),
        ),
    )
    return scored[0]


def _execute_candidate(
    candidate_id: str,
    repo_root: Path,
    deliverables_root: Path,
    flow_metrics: dict,
    *,
    offline: bool = True,
    opener=None,
) -> dict:
    if candidate_id == "kaizen-deliverables-p3-verify":
        return _audit_deliverables_p3(deliverables_root)
    if candidate_id == "kaizen-test-coverage-audit":
        return _audit_test_coverage(repo_root)
    if candidate_id == "kaizen-worker-flow-health":
        return _audit_worker_flow_health(flow_metrics)
    if candidate_id == "kaizen-capability-registry-audit":
        return _audit_capability_registry(repo_root)
    if candidate_id == "kaizen-catalog-freshness-audit":
        return _audit_catalog_freshness(repo_root, offline=offline, opener=opener)
    raise ValueError(f"unknown_kaizen_candidate: {candidate_id}")


# Serializes Kaizen cycles inside this process. Both Lenovo slots are threads of one process,
# so this lock makes read-decide-write of the history file atomic with respect to each other.
_KAIZEN_CYCLE_LOCK = threading.Lock()


def run_kaizen_cycle(
    repo_root: Path = DEFAULT_REPO_ROOT,
    *,
    history_file=None,
    deliverables_root=None,
    queue_snapshot=None,
    available_ram_mb=None,
    agy_usage=None,
    flow_metrics=None,
    now_ts=None,
    cooldown_seconds=DEFAULT_COOLDOWN_SECONDS,
    max_daily_runs=DEFAULT_MAX_DAILY_RUNS,
    dry_run=False,
    offline=True,
    opener=None,
    force=False,
) -> dict:
    """Evaluate idle guards and run at most 1 verifiable DMAIC Kaizen cycle (serialized)."""
    with _KAIZEN_CYCLE_LOCK:
        return _run_kaizen_cycle_locked(
            repo_root,
            history_file=history_file,
            deliverables_root=deliverables_root,
            queue_snapshot=queue_snapshot,
            available_ram_mb=available_ram_mb,
            agy_usage=agy_usage,
            flow_metrics=flow_metrics,
            now_ts=now_ts,
            cooldown_seconds=cooldown_seconds,
            max_daily_runs=max_daily_runs,
            dry_run=dry_run,
            offline=offline,
            opener=opener,
            force=force,
        )


def _run_kaizen_cycle_locked(
    repo_root,
    *,
    history_file,
    deliverables_root,
    queue_snapshot,
    available_ram_mb,
    agy_usage,
    flow_metrics,
    now_ts,
    cooldown_seconds,
    max_daily_runs,
    dry_run,
    offline,
    opener,
    force,
) -> dict:
    root = Path(repo_root)
    hist_path = Path(history_file) if history_file else DEFAULT_KAIZEN_HISTORY_FILE
    deliv_root = Path(deliverables_root) if deliverables_root else (root / "pmoa/deliverables")
    ts = time.time() if now_ts is None else float(now_ts)
    history = _load_history(hist_path)

    candidates = discover_kaizen_candidates(root, deliverables_root=deliv_root, flow_metrics=flow_metrics)
    chosen = _select_candidate(candidates, history)

    eligibility = evaluate_idle_eligibility(
        queue_snapshot=queue_snapshot,
        available_ram_mb=available_ram_mb,
        agy_usage=agy_usage,
        requires_llm=bool(chosen.get("requires_llm")),
        history=history,
        now_ts=ts,
        cooldown_seconds=cooldown_seconds,
        max_daily_runs=max_daily_runs,
        force=force,
    )
    if not eligibility["eligible"]:
        return {
            "ok": True,
            "executed": False,
            "skipped": True,
            "reasons": eligibility["reasons"],
            "eligibility": eligibility,
            "selected_candidate": chosen["candidate_id"],
            "measurement_source": "observed_real",
        }

    metric_before = chosen.get("baseline")
    metric_after = _execute_candidate(
        chosen["candidate_id"],
        root,
        deliv_root,
        flow_metrics,
        offline=offline,
        opener=opener,
    )

    record = {
        "run_id": f"KAIZEN-{utc_now(ts).replace(':', '').replace('-', '')}-{secrets.token_hex(2)}",
        "candidate_id": chosen["candidate_id"],
        "title": chosen["title"],
        "hypothesis": chosen["hypothesis"],
        "requires_llm": bool(chosen["requires_llm"]),
        "executed_at_ts": ts,
        "executed_at_utc": utc_now(ts),
        "dry_run": bool(dry_run),
        "metric_before": metric_before,
        "metric_after": metric_after,
        # None = not persisted (dry run). Set to a read-back result below for real runs.
        "verification_passed": None,
        "measurement_source": "observed_real",
    }

    if not dry_run:
        history["runs"].append(record)
        history["runs"] = history["runs"][-100:]
        _save_history(hist_path, history)
        # Independent read-back: the run counts as verified only if it is durably present on disk.
        stored = _load_history(hist_path).get("runs") or []
        record["verification_passed"] = any(r.get("run_id") == record["run_id"] for r in stored)
        history["runs"][-1]["verification_passed"] = record["verification_passed"]
        _save_history(hist_path, history)

    return {
        "ok": True,
        "executed": True,
        "skipped": False,
        "dry_run": bool(dry_run),
        "eligibility": eligibility,
        "run": record,
        "candidates_evaluated": len(candidates),
    }


def _slug_branch_part(text: str) -> str:
    cleaned = re.sub(r"[^a-z0-9-]+", "-", (text or "kaizen").lower()).strip("-")
    return cleaned[:32] or "kaizen"


def run_isolated_kaizen_experiment(
    repo_root: Path,
    candidate_id: str,
    apply_fn,
    verify_fn,
    *,
    worktrees_dir=None,
) -> dict:
    """Run a code-changing Kaizen experiment in an isolated temporary worktree with auto-rollback on failure."""
    root = Path(repo_root).resolve()
    wt_base = Path(worktrees_dir).resolve() if worktrees_dir else (root / ".worktrees/kaizen-tmp")
    wt_base.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    suffix = secrets.token_hex(3)
    branch_name = f"gemini/kaizen-{_slug_branch_part(candidate_id)}-{stamp}-{suffix}"
    wt_path = wt_base / f"exp-{suffix}"

    proc = subprocess.run(
        ["git", "-C", str(root), "worktree", "add", "-b", branch_name, str(wt_path), "HEAD"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return {
            "ok": False,
            "verified": False,
            "branch": branch_name,
            "error": f"worktree_create_failed:{(proc.stderr or proc.stdout).strip()}",
        }

    def _cleanup_failed():
        subprocess.run(["git", "-C", str(root), "worktree", "remove", "--force", str(wt_path)], capture_output=True, check=False)
        subprocess.run(["git", "-C", str(root), "branch", "-D", branch_name], capture_output=True, check=False)

    try:
        apply_fn(wt_path)
        verified = bool(verify_fn(wt_path))
    except Exception as exc:
        _cleanup_failed()
        return {
            "ok": False,
            "verified": False,
            "rolled_back": True,
            "branch": branch_name,
            "error": f"experiment_exception:{type(exc).__name__}:{exc}",
        }

    if not verified:
        _cleanup_failed()
        return {
            "ok": False,
            "verified": False,
            "rolled_back": True,
            "branch": branch_name,
            "error": "verification_returned_false",
        }

    return {
        "ok": True,
        "verified": True,
        "rolled_back": False,
        "branch": branch_name,
        "worktree_path": str(wt_path),
    }
