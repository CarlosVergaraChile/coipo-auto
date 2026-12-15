"""COIPO Capataz Operativo: zero-cost telemetry, channel probing, WIP gauges, and cockpit sync."""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import urllib.request

from pmoa.continuity import (
    ContinuityCoordinator,
    DEFAULT_REGISTRY_PATH,
    _atomic_write_json,
    _utc_now,
)
from pmoa.scripts.cockpit import summarize as summarize_tasks

DEFAULT_COCKPIT_PATH = Path("pmoa/state/cockpit_summary.json")
DEFAULT_TASKS_PATH = Path("pmoa/state/tasks.json")
DEFAULT_HEARTBEAT_TTL_S = 1200


def _agy_executable():
    found = shutil.which("agy")
    if found:
        return found
    candidate = Path(os.path.expandvars(r"%LOCALAPPDATA%\agy\bin\agy.exe"))
    return str(candidate) if candidate.is_file() else None


def _codex_executable():
    found = shutil.which("codex")
    if found:
        return found
    candidate = Path(os.path.expandvars(r"%APPDATA%\npm\codex.CMD"))
    return str(candidate) if candidate.is_file() else None


def parse_agy_usage(text, *, verified_at_utc=None):
    """Parse `agy usage` TSV lines into structured per-pool quota records."""
    stamp = verified_at_utc or _utc_now()
    pools = {}
    for raw_line in (text or "").splitlines():
        parts = [col.strip() for col in raw_line.split("\t")]
        if len(parts) < 3 or not parts[2].endswith("%"):
            continue
        pool_name, metric, pct_str = parts[0], parts[1], parts[2]
        reset_utc = parts[3] if len(parts) > 3 and parts[3] else None
        try:
            pct = int(pct_str.rstrip("%"))
        except ValueError:
            continue
        key = "gemini" if "gemini" in pool_name.lower() else (
            "claude" if "claude" in pool_name.lower() else pool_name.lower().replace(" ", "_")
        )
        entry = pools.setdefault(key, {
            "pool": pool_name,
            "weekly_remaining_pct": None,
            "weekly_reset_utc": None,
            "five_hour_remaining_pct": None,
            "five_hour_reset_utc": None,
            "source": "agy usage",
            "verified_at_utc": stamp,
        })
        if "weekly" in metric.lower():
            entry["weekly_remaining_pct"] = pct
            entry["weekly_reset_utc"] = reset_utc
        elif "five hour" in metric.lower() or "5" in metric.lower():
            entry["five_hour_remaining_pct"] = pct
            entry["five_hour_reset_utc"] = reset_utc
    return pools


def fetch_agy_usage(*, timeout=15):
    """Query `agy usage` safely without invoking paid APIs."""
    agy = _agy_executable()
    if not agy:
        return {}
    try:
        proc = subprocess.run([agy, "usage"], capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return {}
    if proc.returncode != 0:
        return {}
    return parse_agy_usage(proc.stdout)


def probe_local_channels(*, run_live_exec=False, timeout=45):
    """Probe local COIPO channels and distinguish verified vs manual vs blocked."""
    stamp = _utc_now()
    results = {}

    agy = _agy_executable()
    if agy:
        try:
            ver = subprocess.run([agy, "--version"], capture_output=True, text=True, timeout=10)
            agy_ok = ver.returncode == 0
            agy_ver = (ver.stdout or ver.stderr).strip()
        except (OSError, subprocess.SubprocessError) as exc:
            agy_ok, agy_ver = False, str(exc)
    else:
        agy_ok, agy_ver = False, "not_installed"

    for agent_id, model_id in (("gemini", "gemini-4-hydrogen-low"), ("claude", "claude-sonnet-5-5-low")):
        info = {
            "channel": f"agy CLI ({model_id})",
            "installed": bool(agy),
            "version": agy_ver,
            "classification": "autonomous_verified" if agy_ok else "blocked",
            "verified_at_utc": stamp,
            "live_exec": None,
        }
        if agy_ok and run_live_exec:
            t0 = time.time()
            try:
                proc = subprocess.run(
                    [
                        agy,
                        "--model", model_id,
                        "--disable-slash-commands",
                        "--print-timeout", f"{timeout}s",
                        f'-p=Reply ONLY with compact JSON: {{"agent":"{agent_id}","ok":true}}',
                    ],
                    capture_output=True, text=True, timeout=timeout + 10,
                )
                info["live_exec"] = {
                    "ok": proc.returncode == 0,
                    "rc": proc.returncode,
                    "latency_s": round(time.time() - t0, 2),
                    "stdout": proc.stdout.strip()[:200],
                }
                if proc.returncode != 0:
                    info["classification"] = "blocked"
            except (OSError, subprocess.SubprocessError) as exc:
                info["live_exec"] = {"ok": False, "error": str(exc), "latency_s": round(time.time() - t0, 2)}
                info["classification"] = "blocked"
        results[agent_id] = info

    codex = _codex_executable()
    codex_info = {
        "channel": "codex CLI (ChatGPT subscription)",
        "installed": bool(codex),
        "classification": "blocked",
        "verified_at_utc": stamp,
        "live_exec": None,
    }
    if codex:
        try:
            st = subprocess.run([codex, "login", "status"], capture_output=True, text=True, timeout=10)
            codex_info["login_status"] = (st.stdout or st.stderr).strip()
            if st.returncode == 0:
                codex_info["classification"] = "on_demand_verified"
            if st.returncode == 0 and run_live_exec:
                t0 = time.time()
                try:
                    proc = subprocess.run(
                        [codex, "exec", "-s", "read-only", "--ephemeral", "-"],
                        input='Reply ONLY with compact JSON: {"agent":"codex","ok":true}\n',
                        capture_output=True, text=True, timeout=timeout,
                    )
                    codex_info["live_exec"] = {
                        "ok": proc.returncode == 0,
                        "rc": proc.returncode,
                        "latency_s": round(time.time() - t0, 2),
                        "stdout": proc.stdout.strip()[:200],
                        "stderr_tail": proc.stderr.strip()[-200:],
                    }
                    if proc.returncode != 0:
                        codex_info["classification"] = "blocked"
                except (OSError, subprocess.SubprocessError) as exc:
                    codex_info["live_exec"] = {"ok": False, "error": str(exc), "latency_s": round(time.time() - t0, 2)}
                    codex_info["classification"] = "blocked"
        except (OSError, subprocess.SubprocessError) as exc:
            codex_info["login_status"] = str(exc)
    results["codex"] = codex_info

    ollama_info = {
        "channel": "http://127.0.0.1:11434 (loopback)",
        "installed": False,
        "classification": "blocked",
        "verified_at_utc": stamp,
        "models": [],
    }
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open("http://127.0.0.1:11434/api/tags", timeout=3) as resp:
            tags = json.loads(resp.read().decode("utf-8"))
        ollama_info["installed"] = True
        ollama_info["models"] = [m.get("name") for m in tags.get("models", [])]
        ollama_info["classification"] = "autonomous_verified" if ollama_info["models"] else "blocked"
        if ollama_info["models"] and run_live_exec:
            t0 = time.time()
            req = urllib.request.Request(
                "http://127.0.0.1:11434/api/generate",
                data=json.dumps({
                    "model": "qwen2.5:1.5b" if "qwen2.5:1.5b" in ollama_info["models"] else ollama_info["models"][0],
                    "prompt": 'Return JSON {"agent":"ollama_local","ok":true}',
                    "stream": False,
                    "format": "json",
                    "options": {"num_predict": 32, "num_ctx": 512},
                }).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
            with opener.open(req, timeout=25) as gen_resp:
                gen = json.loads(gen_resp.read().decode("utf-8"))
            ollama_info["live_exec"] = {
                "ok": True,
                "latency_s": round(time.time() - t0, 2),
                "stdout": gen.get("response", "").strip()[:160],
            }
    except Exception as exc:
        ollama_info["error"] = str(exc)
    results["ollama_local"] = ollama_info

    results["deepseek"] = {
        "channel": "none (manual web relay)",
        "installed": False,
        "classification": "manual_only",
        "blocker": "no_local_cli_and_DEEPSEEK_API_KEY_unset",
        "verified_at_utc": stamp,
    }
    results["meta_ai"] = {
        "channel": "none (external web UI)",
        "installed": False,
        "classification": "manual_only",
        "blocker": "external_web_only_no_authorized_cli_or_api",
        "verified_at_utc": stamp,
    }
    results["work"] = {
        "channel": "none (external host)",
        "installed": False,
        "classification": "manual_only",
        "blocker": "no_local_work_daemon_on_host",
        "verified_at_utc": stamp,
    }
    results["perplexity"] = {
        "channel": "web_subscription_frozen",
        "installed": False,
        "classification": "frozen_by_policy",
        "blocker": "frozen_until_2026-12-19",
        "verified_at_utc": stamp,
    }
    return results


def _summarize_mission_state(base_dir=None):
    """Read local JARVIS mission artifacts if present without side effects."""
    root = Path(base_dir) if base_dir else Path(".")
    opp_file = root / "pmoa/state/opportunities.json"
    deliv_root = root / "pmoa/deliverables"
    kaizen_file = root / "pmoa/state/kaizen_history.json"
    opps_count = 0
    if opp_file.is_file():
        try:
            opps_data = json.loads(opp_file.read_text(encoding="utf-8")).get("opportunities") or {}
            opps_count = sum(1 for o in opps_data.values() if isinstance(o, dict) and o.get("status") != "excluded_by_policy")
        except Exception:
            opps_count = 0
    deliv_count = sum(1 for d in deliv_root.iterdir() if d.is_dir()) if deliv_root.is_dir() else 0
    last_kaizen_utc = None
    kaizen_runs = 0
    if kaizen_file.is_file():
        try:
            runs = json.loads(kaizen_file.read_text(encoding="utf-8")).get("runs") or []
            kaizen_runs = len(runs)
            if runs and isinstance(runs[-1], dict):
                last_kaizen_utc = runs[-1].get("executed_at_utc")
        except Exception:
            pass
    return {
        "opportunities_count": opps_count,
        "deliverables_count": deliv_count,
        "kaizen_runs_count": kaizen_runs,
        "kaizen_last_run_utc": last_kaizen_utc,
    }


def build_agent_gauges(registry_state, *, now_ts=None, quotas=None, queues_by_agent=None):
    """Build per-agent telemetry gauges. Expired/missing heartbeat -> DESCONOCIDO (never 0%)."""
    ts = time.time() if now_ts is None else float(now_ts)
    quotas = quotas or {}
    queues_by_agent = queues_by_agent or {}

    agents_map = registry_state.get("agents", {})
    hb_snap = registry_state.get("heartbeat_snapshot", {})
    heartbeats = hb_snap.get("heartbeats", {})
    leases = hb_snap.get("leases", {})
    tasks = registry_state.get("tasks", {})

    all_ids = sorted(set(agents_map) | set(heartbeats))
    gauges = []
    for aid in all_ids:
        meta = agents_map.get(aid, {"id": aid})
        hb = heartbeats.get(aid)
        nominal_cap = int(meta.get("capacity", 0) or 0)

        active_leases = []
        for lease in leases.values():
            if lease.get("agent_id") == aid and float(lease.get("expires_at_ts", 0)) > ts:
                started = float(lease.get("started_at_ts") or lease.get("updated_at_ts") or ts)
                active_leases.append({
                    "task_id": lease.get("task_id"),
                    "request_id": lease.get("request_id"),
                    "lease_id": lease.get("lease_id"),
                    "fence": lease.get("fence"),
                    "elapsed_seconds": max(0, int(round(ts - started))),
                    "expires_in_seconds": max(0, int(round(float(lease["expires_at_ts"]) - ts))),
                })
        active_leases.sort(key=lambda item: str(item.get("task_id") or ""))
        wip_count = len(active_leases)

        assigned_tasks = [t for t in tasks.values() if t.get("owner") == aid]
        queued_count = sum(1 for t in assigned_tasks if t.get("status") in ("pending", "queued"))
        blocked_count = sum(1 for t in assigned_tasks if t.get("status") == "blocked")
        if aid in queues_by_agent:
            queued_count = max(queued_count, int(queues_by_agent[aid]))

        if not hb or float(hb.get("expires_at_ts", 0)) <= ts:
            effective_state = "DESCONOCIDO"
            effective_cap = 0
            load_pct = None
            hb_age_s = (
                max(0, int(round(ts - float(hb["updated_at_ts"]))))
                if hb and hb.get("updated_at_ts") is not None else None
            )
            last_hb_utc = _utc_now(hb["updated_at_ts"]) if hb and hb.get("updated_at_ts") is not None else None
        else:
            raw_state = hb.get("state", "unknown")
            effective_state = "DESCONOCIDO" if raw_state == "unknown" else raw_state
            hb_age_s = max(0, int(round(ts - float(hb["updated_at_ts"]))))
            last_hb_utc = _utc_now(hb["updated_at_ts"])
            if effective_state in ("blocked", "quota", "DESCONOCIDO"):
                effective_cap = 0
                load_pct = None
            else:
                effective_cap = nominal_cap
                load_pct = round(min(100.0, (wip_count / effective_cap) * 100.0), 1) if effective_cap > 0 else None

        pool_key = "claude" if aid == "claude" else ("gemini" if aid in ("gemini", "antigravity") else aid)
        quota_info = quotas.get(pool_key) or {
            "status": meta.get("quota_status", "unknown"),
            "source": meta.get("quota_source", "unknown"),
            "weekly_remaining_pct": None,
            "five_hour_remaining_pct": None,
        }

        last_ev = None
        for entry in reversed(registry_state.get("results_log", [])):
            if entry.get("owner") == aid:
                last_ev = entry.get("pr_url") or entry.get("result")
                break

        gauges.append({
            "agent_id": aid,
            "classification": meta.get("activation_mode", "unknown"),
            "nominal_capacity": nominal_cap,
            "effective_capacity": effective_cap,
            "wip_count": wip_count,
            "queued_count": queued_count,
            "blocked_count": blocked_count,
            "effective_state": effective_state,
            "load_pct": load_pct,
            "last_heartbeat_utc": last_hb_utc,
            "heartbeat_age_seconds": hb_age_s,
            "heartbeat_ttl_seconds": hb.get("ttl_seconds") if hb else None,
            "active_tasks": active_leases,
            "quota": quota_info,
            "blocker_reason": meta.get("blocker_reason"),
            "last_evidence": last_ev,
        })
    return gauges


def sync_telemetry(
    registry_path=DEFAULT_REGISTRY_PATH,
    cockpit_path=DEFAULT_COCKPIT_PATH,
    tasks_path=DEFAULT_TASKS_PATH,
    *,
    run_id,
    quotas=None,
    queues_by_agent=None,
    now_ts=None,
    cycle_number=None,
    include_github=False,
):
    """Persist updated continuity registry and cockpit summary atomically."""
    ts = time.time() if now_ts is None else float(now_ts)
    coord = ContinuityCoordinator(registry_path, clock=lambda: ts)
    coord.heartbeats.recover_expired_leases()
    coord.save()

    if Path(tasks_path).exists():
        tasks_data = json.loads(Path(tasks_path).read_text(encoding="utf-8"))
    else:
        tasks_data = {"tasks": [], "last_run_id": run_id}
    tasks_data["last_run_id"] = run_id

    summary = summarize_tasks(tasks_data)
    gauges = build_agent_gauges(
        coord.state, now_ts=ts, quotas=quotas, queues_by_agent=queues_by_agent
    )

    known_ids = {item["id"] for item in summary["active_tasks"]}
    for gauge in gauges:
        for active in gauge["active_tasks"]:
            tid = str(active["task_id"])
            if tid not in known_ids:
                summary["active_tasks"].append({
                    "id": tid,
                    "project": "CarlosVergaraChile/coipo-auto",
                    "title": tid,
                    "assigned_agent": gauge["agent_id"],
                    "status": "in_progress",
                    "blocked_by": [],
                    "timestamps": {
                        "updated_at": _utc_now(ts - active["elapsed_seconds"]),
                        "elapsed_seconds": active["elapsed_seconds"],
                    },
                    "attempt_count": 1,
                    "max_attempts": 3,
                    "correction_cycles": 0,
                    "approval_history": [],
                    "lease_id": active["lease_id"],
                })
                known_ids.add(tid)

    for tid, task in coord.state.get("tasks", {}).items():
        if task.get("status") in ("in_progress", "blocked") and str(tid) not in known_ids:
            summary["active_tasks"].append({
                "id": str(tid),
                "project": task.get("product", "COIPO"),
                "title": task.get("title", str(tid)),
                "assigned_agent": task.get("owner"),
                "status": task.get("status"),
                "blocked_by": [],
                "timestamps": {"updated_at": coord.state.get("updated_at_utc")},
                "attempt_count": 1,
                "max_attempts": 3,
                "correction_cycles": 0,
                "approval_history": [],
            })
            known_ids.add(str(tid))

    summary["telemetry_updated_at_utc"] = _utc_now(ts)
    summary["commitment_portfolio"] = coord.commitment_inventory(now_ts=ts, include_github=include_github)
    if cycle_number is not None:
        summary["capataz_cycle"] = int(cycle_number)
    summary["agent_gauges"] = gauges
    summary["board_summary"] = {
        "total_wip": sum(g["wip_count"] for g in gauges),
        "agents_ready": sum(1 for g in gauges if g["effective_state"] in ("available", "busy")),
        "agents_unknown": sum(1 for g in gauges if g["effective_state"] == "DESCONOCIDO"),
        "agents_blocked": sum(1 for g in gauges if g["effective_state"] in ("blocked", "quota")),
    }
    summary["mission_summary"] = _summarize_mission_state()

    coord.state["last_run_id"] = run_id
    if cycle_number is not None:
        coord.state["capataz_cycle"] = int(cycle_number)
    coord.state["agent_gauges"] = gauges
    coord.save()
    _atomic_write_json(cockpit_path, summary)
    return summary


def run_tick(
    registry_path=DEFAULT_REGISTRY_PATH,
    cockpit_path=DEFAULT_COCKPIT_PATH,
    tasks_path=DEFAULT_TASKS_PATH,
    *,
    now_ts=None,
    probe_live=False,
    run_id=None,
    cycle_number=None,
):
    """Run one zero-LLM-cost Capataz telemetry tick and sync registry + cockpit."""
    ts = time.time() if now_ts is None else float(now_ts)
    quotas = fetch_agy_usage()
    channels = probe_local_channels(run_live_exec=probe_live)
    coord = ContinuityCoordinator(registry_path, clock=lambda: ts)

    for aid, info in channels.items():
        if aid not in coord.state["agents"] and aid in ("antigravity", "gemini", "claude", "codex", "ollama_local", "deepseek", "meta_ai", "work", "perplexity"):
            coord.register_agent(
                {
                    "id": aid,
                    "capabilities": [],
                    "capacity": 1,
                    "verified_free": info["classification"] in ("autonomous_verified", "on_demand_verified"),
                    "max_marginal_cost": 0 if info["classification"] in ("autonomous_verified", "on_demand_verified") else None,
                    "quota_status": "verified_available" if info["classification"] in ("autonomous_verified", "on_demand_verified") else "unknown",
                    "activation_mode": info["classification"],
                    "blocker_reason": info.get("blocker"),
                },
                heartbeat_state=None,
            )
        elif aid in coord.state["agents"]:
            coord.state["agents"][aid]["activation_mode"] = info["classification"]
            if info.get("blocker"):
                coord.state["agents"][aid]["blocker_reason"] = info["blocker"]

        if info["classification"] in ("autonomous_verified", "on_demand_verified"):
            cur_hb = coord.heartbeats._state["heartbeats"].get(aid)
            active_lease = any(
                l.get("agent_id") == aid and float(l.get("expires_at_ts", 0)) > ts
                for l in coord.heartbeats._state["leases"].values()
            )
            if not active_lease:
                coord.heartbeats.register_heartbeat(aid, state="available", ttl_seconds=DEFAULT_HEARTBEAT_TTL_S)
            elif cur_hb:
                cur_hb["updated_at_ts"] = ts
                cur_hb["expires_at_ts"] = ts + DEFAULT_HEARTBEAT_TTL_S

    if channels.get("gemini", {}).get("classification") == "autonomous_verified" and "antigravity" in coord.state["agents"]:
        coord.state["agents"]["antigravity"]["activation_mode"] = "autonomous_verified"
        if not any(l.get("agent_id") == "antigravity" and float(l.get("expires_at_ts", 0)) > ts for l in coord.heartbeats._state["leases"].values()):
            coord.heartbeats.register_heartbeat("antigravity", state="available", ttl_seconds=DEFAULT_HEARTBEAT_TTL_S)

    coord.save()
    next_cycle = cycle_number if cycle_number is not None else int(coord.state.get("capataz_cycle", 0)) + 1
    rid = run_id or f"capataz-{datetime.fromtimestamp(ts, tz=timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"
    return sync_telemetry(
        registry_path,
        cockpit_path,
        tasks_path,
        run_id=rid,
        quotas=quotas,
        now_ts=ts,
        cycle_number=next_cycle,
        include_github=True,
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description="COIPO Capataz Operativo CLI")
    parser.add_argument("--registry", default=str(DEFAULT_REGISTRY_PATH))
    parser.add_argument("--cockpit", default=str(DEFAULT_COCKPIT_PATH))
    parser.add_argument("--tasks", default=str(DEFAULT_TASKS_PATH))
    parser.add_argument("--tick", action="store_true", help="Run zero-cost telemetry tick")
    parser.add_argument("--probe-live", action="store_true", help="Run live CLI probes during tick")
    parser.add_argument("--status", action="store_true", help="Print current cockpit summary")
    parser.add_argument("--quiet", action="store_true", help="Suppress JSON stdout on --tick")
    args = parser.parse_args(argv)

    if args.tick:
        summary = run_tick(args.registry, args.cockpit, args.tasks, probe_live=args.probe_live)
        if not args.quiet:
            print(json.dumps(summary, indent=2, ensure_ascii=False))
        return 0
    if args.status:
        data = json.loads(Path(args.cockpit).read_text(encoding="utf-8"))
        print(json.dumps({
            "last_run_id": data.get("last_run_id"),
            "capataz_cycle": data.get("capataz_cycle"),
            "telemetry_updated_at_utc": data.get("telemetry_updated_at_utc"),
            "board_summary": data.get("board_summary"),
            "agent_gauges": data.get("agent_gauges", []),
        }, indent=2, ensure_ascii=False))
        return 0
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
