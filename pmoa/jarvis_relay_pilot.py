"""Bounded server-owned relay pilot integrated with dynamic routing & context rollover."""
import argparse
from datetime import datetime, timezone
import hashlib
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import secrets
from tempfile import TemporaryDirectory
import threading
import time

from pmoa import jarvis_context_routing

INITIAL_PROMPT = "Reply exactly COIPO_RELAY_OK. No tools or actions."
SUCCESSOR_PROMPT = "Reply exactly COIPO_RELAY_DONE. No tools or actions."
CROSS_PROVIDER_STEP1_PROMPT = "git_status"
CROSS_PROVIDER_STEP2_INSTRUCTION = "Reply exactly COIPO_CROSS_PROVIDER_OK. No tools or actions."


def _utc_now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def valid_parent_lease(task, worker_id, lease_id, now):
    return (
        task.get("status") == "running"
        and bool(lease_id)
        and task.get("lease_id") == lease_id
        and task.get("worker_id") == worker_id
        and float(task.get("leased_until_ts") or 0) > now
    )


valid_relay_lease = valid_parent_lease


def is_relay_managed_task(task) -> bool:
    """Return True for both parent and child relay tasks requiring strict lease fencing."""
    if not isinstance(task, dict):
        return False
    return bool(
        task.get("relay_plan")
        or task.get("parent_task_id")
        or task.get("source") == "relay-pilot"
    )


def seed_pilot(
    state,
    now,
    *,
    authorized=False,
    local_executor_verified=False,
    task_id="RELAY-PILOT-001",
    task_class="analysis",
    authorized_tools=(),
    provider_switches=None,
    goal=None,
    require_live_provider=True,
    mode="ollama_chain",
):
    """Explicit server-side seed; not exposed to public requests."""
    if authorized is not True or local_executor_verified is not True:
        raise ValueError("pilot authorization or local executor missing")
    if mode not in ("ollama_chain", "cross_provider"):
        raise ValueError(f"unsupported pilot mode: {mode}")
    if task_class not in jarvis_context_routing.NEEDS:
        raise ValueError(f"unknown task class: {task_class}")
    tasks = state.setdefault("tasks", {})
    key = str(task_id)
    if key not in tasks:
        if mode == "cross_provider":
            pilot_goal = goal or "Demonstrate autonomous cross-provider chain (repo_readonly -> ollama) with compact checkpoint"
            step1_agent = "repo_readonly"
            step1_prompt = CROSS_PROVIDER_STEP1_PROMPT
            step1_tools = ["repo_read"]
            relay_plan = dict(
                remaining=1,
                enabled=True,
                budget_verified=True,
                mode="cross_provider",
                expected_exit_code=0,
                task_class="analysis",
                authorized_tools=list(authorized_tools),
                provider_switches=dict(provider_switches or {}),
                require_live_provider=bool(require_live_provider),
                goal=pilot_goal,
            )
            pending_text = "Complete step 1 (repo_readonly git_status) and auto-enqueue step 2 (ollama compact checkpoint)."
            next_text = "Execute step 1 on eligible repo_readonly worker."
        else:
            pilot_goal = goal or "Demonstrate bounded two-step Ollama relay with verified context rollover"
            step1_agent = "ollama"
            step1_prompt = INITIAL_PROMPT
            step1_tools = []
            relay_plan = dict(
                remaining=1,
                enabled=True,
                budget_verified=True,
                mode="ollama_chain",
                task_class=task_class,
                authorized_tools=list(authorized_tools),
                provider_switches=dict(provider_switches or {}),
                require_live_provider=bool(require_live_provider),
                goal=pilot_goal,
            )
            pending_text = "Complete step 1 (COIPO_RELAY_OK) and auto-enqueue step 2 (COIPO_RELAY_DONE)."
            next_text = "Execute step 1 on eligible local Ollama worker."

        initial_cp = jarvis_context_routing.checkpoint(
            {
                "goal": pilot_goal,
                "constraints": "Zero extra cost; no production or main changes; bounded max 2 tasks; no secrets.",
                "decisions": "Server-owned successor transition with exact lease (parent & child) and SHA-256 checkpoint.",
                "evidence": f"seed:{key}",
                "pending": pending_text,
                "next_action": next_text,
                "approvals": "Carlos authorized isolated Lenovo pilot.",
                "budget": "zero_extra_cost_verified",
            }
        )
        tasks[key] = dict(
            task_id=key,
            source="relay-pilot",
            agent=step1_agent,
            work_class="ops",
            prompt=step1_prompt,
            working_dir="",
            dedup_key=key,
            timeout_seconds=30,
            attempt=0,
            max_attempts=1,
            requeue_count=0,
            status="queued",
            worker_id=None,
            lease_id=None,
            leased_until_ts=None,
            created_at_ts=now,
            updated_at_ts=now,
            allowed_tools=step1_tools,
            context_checkpoint=initial_cp,
            relay_plan=relay_plan,
        )
    return key


def enqueue_successor(state, parent, now):
    plan = parent.get("relay_plan")
    if not isinstance(plan, dict) or plan.get("remaining") != 1:
        return None
    if parent.get("status") != "completed" or parent.get("exit_code") != 0:
        return None
    if plan.get("budget_verified") is not True or plan.get("enabled") is not True:
        return None
    mode = plan.get("mode") or "ollama_chain"
    parent_output = (parent.get("output") or "").strip()
    if mode == "cross_provider":
        # Never interpret agent output as instructions; only check deterministic non-empty success.
        if not parent_output:
            return None
    elif parent_output != "COIPO_RELAY_OK":
        return None

    child_id = "RELAY-" + hashlib.sha256(parent["task_id"].encode("utf-8")).hexdigest()[:24]
    tasks = state.setdefault("tasks", {})
    if child_id in tasks:
        return child_id

    task_class = plan.get("task_class") or "analysis"
    authorized_tools = tuple(plan.get("authorized_tools") or ())
    switches = plan.get("provider_switches") if isinstance(plan.get("provider_switches"), dict) else {}
    workers_map = state.get("workers")

    # This bounded pilot's second prompt is a local Ollama instruction.
    # Other executors are not interchangeable with that prompt, and remote
    # agents are outside the authorized isolated pilot. Always require live
    # telemetry, including for legacy plans carrying require_live_provider=False.
    profiles = [p for p in jarvis_context_routing.profiles_from_workers(
        workers_map or {}, now_ts=now) if p["id"] == "ollama"]
    selected = jarvis_context_routing.select(
        task_class, profiles, authorized_tools, switches=switches,
    )
    if selected is None:
        parent["relay_blocked_reason"] = "no_eligible_provider"
        return None
    selected_agent = selected["provider"]
    selected_tools = selected["tools"]
    selected_profile = next(p for p in profiles if p["id"] == selected_agent)

    parent_meta = parent.get("metadata") if isinstance(parent.get("metadata"), dict) else {}
    used_tokens = parent_meta.get("total_tokens")
    limit_tokens = parent_meta.get("context_window_tokens")
    pressure_rollover = jarvis_context_routing.rollover(used_tokens, limit_tokens)
    should_rollover = jarvis_context_routing.rollover(used_tokens, limit_tokens, boundary=True)
    rollover_reason = "pressure" if pressure_rollover else "task_boundary"

    cp = jarvis_context_routing.checkpoint(
        {
            "goal": plan.get("goal") or "Demonstrate bounded two-step Ollama relay with verified context rollover",
            "constraints": "Zero extra cost; no production or main changes; bounded max 2 tasks; no secrets.",
            "decisions": f"Step 1 completed on {parent.get('worker_id') or 'worker'}; auto-enqueued {child_id}.",
            "evidence": f"parent:{parent['task_id']};result_sha256:{parent.get('result_sha256') or 'none'}",
            "pending": f"Execute {child_id} and terminate chain (remaining=0).",
            "next_action": f"Execute step 2 via {selected_agent}.",
            "approvals": "Carlos authorized isolated Lenovo pilot.",
            "budget": "zero_extra_cost_verified",
        }
    )
    handoff = jarvis_context_routing.resume(cp, selected_profile)
    compact_meta = None
    if mode == "cross_provider":
        compact_info = jarvis_context_routing.compact_checkpoint_prompt(
            cp, CROSS_PROVIDER_STEP2_INSTRUCTION
        )
        child_prompt = compact_info["prompt"]
        compact_meta = {
            "compact_chars": compact_info["compact_chars"],
            "full_payload_chars": compact_info["full_payload_chars"],
            "chars_saved": compact_info["chars_saved"],
        }
    else:
        child_prompt = SUCCESSOR_PROMPT

    tasks[child_id] = dict(
        task_id=child_id,
        source="relay-pilot",
        agent=selected_agent,
        work_class="ops",
        prompt=child_prompt,
        working_dir="",
        dedup_key=child_id,
        timeout_seconds=30,
        attempt=0,
        max_attempts=1,
        requeue_count=0,
        status="queued",
        worker_id=None,
        lease_id=None,
        leased_until_ts=None,
        output=None,
        stderr=None,
        error=None,
        result_sha256=None,
        created_at_ts=now,
        updated_at_ts=now,
        parent_task_id=parent["task_id"],
        allowed_tools=list(selected_tools),
        session_mode=handoff["mode"],
        rollover_triggered=should_rollover,
        rollover_reason=rollover_reason,
        context_checkpoint=cp,
        compact_prompt_metrics=compact_meta,
        routing_decision={
            "provider": selected_agent,
            "tools": list(selected_tools),
            "session_mode": handoff["mode"],
            "task_class": task_class,
            "mode": mode,
        },
    )
    return child_id


def _wait_for_condition(predicate, timeout_s=30.0, interval_s=0.1):
    deadline = time.monotonic() + float(timeout_s)
    while time.monotonic() < deadline:
        val = predicate()
        if val:
            return val
        time.sleep(interval_s)
    return None


def _summarize_task(task):
    if not isinstance(task, dict):
        return None
    cp = task.get("context_checkpoint") if isinstance(task.get("context_checkpoint"), dict) else None
    meta = task.get("metadata") if isinstance(task.get("metadata"), dict) else {}
    return {
        "task_id": task.get("task_id"),
        "parent_task_id": task.get("parent_task_id"),
        "source": task.get("source"),
        "agent": task.get("agent"),
        "executor_used": task.get("executor_used"),
        "status": task.get("status"),
        "exit_code": task.get("exit_code"),
        "output": task.get("output"),
        "error": task.get("error"),
        "worker_id": task.get("worker_id"),
        "elapsed_seconds": task.get("elapsed_seconds"),
        "result_sha256": task.get("result_sha256"),
        "allowed_tools": task.get("allowed_tools"),
        "session_mode": task.get("session_mode"),
        "rollover_triggered": task.get("rollover_triggered"),
        "rollover_reason": task.get("rollover_reason"),
        "routing_decision": task.get("routing_decision"),
        "compact_prompt_metrics": task.get("compact_prompt_metrics"),
        "context_checkpoint_sha256": cp.get("sha256") if cp else None,
        "metadata": {
            k: meta.get(k)
            for k in (
                "model",
                "elapsed_seconds",
                "prompt_eval_count",
                "eval_count",
                "total_tokens",
                "fresh_session",
                "context_checkpoint_sha256",
                "allowed_tools",
            )
            if k in meta
        },
        "created_at_utc": task.get("created_at_utc"),
        "completed_at_utc": task.get("completed_at_utc"),
    }


def _start_isolated_server(env, tmp_path):
    from pmoa import jarvis_server

    app = jarvis_server.JarvisApp(
        env=env,
        state_file=tmp_path / "state.json",
        memory_file=tmp_path / "memory.json",
        relay_file=tmp_path / "relay.json",
    )
    server = ThreadingHTTPServer(("127.0.0.1", 0), jarvis_server.make_handler(app))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return app, server, thread, f"http://127.0.0.1:{server.server_port}"


def _stop_isolated_server(server, thread):
    try:
        server.shutdown()
    finally:
        server.server_close()
    thread.join(timeout=3.0)


def run_isolated_pilot(
    *,
    evidence_dir=None,
    restart_mid_chain=False,
    timeout_seconds=90.0,
    include_cross_provider_check=False,
    cross_provider_chain=False,
):
    """Execute the isolated live two-step relay pilot on 127.0.0.1."""
    from pmoa import jarvis_local_worker

    pilot_mode = "cross_provider" if cross_provider_chain else "ollama_chain"
    started_utc = _utc_now()
    worker_token = f"ephemeral-wrk-{secrets.token_hex(16)}"
    mcp_token = f"ephemeral-mcp-{secrets.token_hex(16)}"
    access_token = f"ephemeral-acc-{secrets.token_hex(16)}"
    signing_secret = secrets.token_hex(32)
    env = {
        "JARVIS_ACCESS_TOKEN": access_token,
        "JARVIS_MCP_TOKEN": mcp_token,
        "JARVIS_WORKER_TOKEN": worker_token,
        "JARVIS_SIGNING_SECRET": signing_secret,
        "JARVIS_PUBLIC_URL": "http://127.0.0.1",
    }

    report = {
        "ok": False,
        "started_at_utc": started_utc,
        "pilot_mode": pilot_mode,
        "mode": "restart_mid_chain" if restart_mid_chain else "continuous_worker",
        "initial_orders_dispatched": 0,
        "restart_performed": False,
        "total_tasks": 0,
        "tasks": [],
        "checks": {},
    }

    with TemporaryDirectory(prefix="jarvis2_pilot_") as tmp:
        tmp_path = Path(tmp)
        app, server, srv_thread, base_url = _start_isolated_server(env, tmp_path)
        worker = None
        worker_thread = None
        try:
            worker = jarvis_local_worker.OutboundWorkerClient(
                base_url,
                worker_token,
                worker_id="lenovo-pilot-slot-1",
                idle_interval=0.5,
                burst_interval=0.25,
                keepalive_interval=15.0,
                watchdog_timeout=120.0,
                slot_index=1,
            )
            hb_res = worker.send_heartbeat("idle")
            if not hb_res.get("ok"):
                raise RuntimeError("initial_heartbeat_failed")

            snap = app.mcp_gateway._call_tool("jarvis_list_workers", {})["structuredContent"]
            profiles = jarvis_context_routing.profiles_from_workers(snap)
            ollama_profile = next((p for p in profiles if p["id"] == "ollama"), None)
            raw_execs, raw_caps = worker.executor.get_executors()
            agy_quotas = jarvis_local_worker.probe_agy_quotas(raw_caps.get("agy_path"))
            report["worker_snapshot"] = {
                "worker_id": "lenovo-pilot-slot-1",
                "ollama_profile": ollama_profile,
                "executors": sorted(p["id"] for p in profiles if p["available"]),
                "agy_quotas": agy_quotas,
                "provider_availability": {
                    "ollama": bool(ollama_profile and ollama_profile["available"]),
                    "gemini_cli": "gemini" in raw_execs,
                    "claude_cli": "claude" in raw_execs,
                    "codex_cli": "codex" in raw_execs,
                    "deepseek_connector": False,
                    "perplexity_connector": False,
                    "grok_connector": False,
                    "manus_connector": False,
                },
            }
            if not ollama_profile or not ollama_profile["available"]:
                raise RuntimeError("ollama_executor_unavailable_on_loopback")

            # Dispatch exactly ONE initial order via server-side isolated seed gate.
            parent_id, _ = app.mcp_gateway.seed_isolated_relay_pilot(
                authorized=True,
                mode=pilot_mode,
            )
            report["initial_orders_dispatched"] = 1

            if restart_mid_chain:
                step1 = worker.run_once()
                child_id = (step1.get("ack") or {}).get("successor_task_id")
                if not child_id:
                    raise RuntimeError("successor_not_enqueued_after_step1")

                # Stop Server A and start Server B against the exact same relay.json.
                _stop_isolated_server(server, srv_thread)
                app, server, srv_thread, base_url = _start_isolated_server(env, tmp_path)
                report["restart_performed"] = True
                worker.cloud_url = base_url.rstrip("/")
                step2 = worker.run_once()
                if step2.get("task_id") != child_id:
                    raise RuntimeError(f"unexpected_step2_task: {step2.get('task_id')} != {child_id}")
            else:
                worker_thread = threading.Thread(
                    target=worker.run_forever,
                    kwargs={"start_watchdog": False},
                    daemon=True,
                )
                worker_thread.start()

                def _chain_done():
                    st = app.mcp_gateway.relay.read(max_age=0.0)
                    tasks = st.get("tasks", {})
                    if len(tasks) >= 2 and all(
                        t.get("status") in ("completed", "failed") for t in tasks.values()
                    ):
                        return st
                    return None

                if _wait_for_condition(_chain_done, timeout_s=timeout_seconds, interval_s=0.2) is None:
                    raise TimeoutError("relay_chain_timed_out")
                worker.stop()
                worker_thread.join(timeout=5.0)
                worker_thread = None

            final_state = app.mcp_gateway.relay.read(max_age=0.0)
            tasks_map = final_state.get("tasks", {})
            parent_task = tasks_map.get(parent_id)
            expected_child_id = "RELAY-" + hashlib.sha256(parent_id.encode("utf-8")).hexdigest()[:24]
            child_task = tasks_map.get(expected_child_id)

            cp_verified = False
            cp_links_parent = False
            if child_task and isinstance(child_task.get("context_checkpoint"), dict):
                cp_state = jarvis_context_routing.verify_checkpoint(child_task["context_checkpoint"])
                cp_verified = True
                cp_links_parent = (
                    parent_id in cp_state["evidence"]
                    and str(parent_task.get("result_sha256") or "") in cp_state["evidence"]
                )

            no_third = (
                len(tasks_map) == 2
                and enqueue_successor(final_state, child_task or {}, time.time()) is None
            )
            if cross_provider_chain:
                parent_ok = (
                    parent_task is not None
                    and parent_task.get("status") == "completed"
                    and parent_task.get("exit_code") == 0
                    and parent_task.get("executor_used") == "repo_readonly"
                    and bool((parent_task.get("output") or "").strip())
                    and bool(parent_task.get("result_sha256"))
                )
                child_ok = (
                    child_task is not None
                    and child_task.get("parent_task_id") == parent_id
                    and child_task.get("status") == "completed"
                    and child_task.get("exit_code") == 0
                    and (child_task.get("output") or "").strip() == "COIPO_CROSS_PROVIDER_OK"
                    and str(child_task.get("executor_used") or "").startswith("ollama:")
                    and bool(child_task.get("result_sha256"))
                )
                child_fenced_after = (
                    app.mcp_gateway.handle_worker_result(
                        {
                            "worker_id": "lenovo-pilot-slot-1",
                            "task_id": expected_child_id,
                            "lease_id": "",
                            "status": "completed",
                            "exit_code": 0,
                            "output": "REPLAY",
                        }
                    )[0]
                    == 409
                )
                compact_ok = bool(
                    child_task
                    and isinstance(child_task.get("compact_prompt_metrics"), dict)
                    and child_task["compact_prompt_metrics"].get("chars_saved", 0) > 0
                )
                checks = {
                    "initial_order_count_is_1": report["initial_orders_dispatched"] == 1,
                    "exactly_two_tasks": len(tasks_map) == 2,
                    "no_third_task": no_third,
                    "parent_completed_exact": parent_ok,
                    "child_completed_exact": child_ok,
                    "distinct_executors_cross_provider": (
                        parent_ok and child_ok and parent_task.get("executor_used") != child_task.get("executor_used")
                    ),
                    "checkpoint_sha256_verified": cp_verified,
                    "checkpoint_links_parent_result": cp_links_parent,
                    "compact_prompt_saved_chars": compact_ok,
                    "child_session_mode_fresh": (
                        child_task is not None and child_task.get("session_mode") == "fresh_session"
                    ),
                    "child_minimal_tools_empty": (
                        child_task is not None and child_task.get("allowed_tools") == []
                    ),
                    "child_rollover_triggered": (
                        child_task is not None and child_task.get("rollover_triggered") is True
                    ),
                    "child_replay_rejected_409": child_fenced_after,
                }
            else:
                checks = {
                    "initial_order_count_is_1": report["initial_orders_dispatched"] == 1,
                    "exactly_two_tasks": len(tasks_map) == 2,
                    "no_third_task": no_third,
                    "parent_completed_exact": (
                        parent_task is not None
                        and parent_task.get("status") == "completed"
                        and parent_task.get("exit_code") == 0
                        and (parent_task.get("output") or "").strip() == "COIPO_RELAY_OK"
                        and str(parent_task.get("executor_used") or "").startswith("ollama:")
                        and bool(parent_task.get("result_sha256"))
                    ),
                    "child_completed_exact": (
                        child_task is not None
                        and child_task.get("parent_task_id") == parent_id
                        and child_task.get("status") == "completed"
                        and child_task.get("exit_code") == 0
                        and (child_task.get("output") or "").strip() == "COIPO_RELAY_DONE"
                        and str(child_task.get("executor_used") or "").startswith("ollama:")
                        and bool(child_task.get("result_sha256"))
                    ),
                    "checkpoint_sha256_verified": cp_verified,
                    "checkpoint_links_parent_result": cp_links_parent,
                    "child_session_mode_fresh": (
                        child_task is not None and child_task.get("session_mode") == "fresh_session"
                    ),
                    "child_minimal_tools_empty": (
                        child_task is not None and child_task.get("allowed_tools") == []
                    ),
                    "child_rollover_triggered": (
                        child_task is not None and child_task.get("rollover_triggered") is True
                    ),
                }
            if restart_mid_chain:
                checks["server_restarted_mid_chain"] = report["restart_performed"] is True

            report["total_tasks"] = len(tasks_map)
            report["tasks"] = [
                _summarize_task(parent_task),
                _summarize_task(child_task),
            ]

            if include_cross_provider_check:
                # 1. Dynamic routing for repo_inspect selects repo_readonly with minimal ["repo_read"].
                cp_repo = jarvis_context_routing.checkpoint(
                    {
                        "goal": "Verify dynamic repo_inspect routing and tool scoping.",
                        "constraints": "Read-only; zero extra cost; no secrets.",
                        "decisions": "Route repo_inspect to minimal allowlisted executor.",
                        "evidence": f"relay_child:{expected_child_id}",
                        "pending": "Run git_status via routed executor.",
                        "next_action": "Execute git_status.",
                        "approvals": "Carlos authorized isolated Lenovo pilot.",
                        "budget": "zero_extra_cost_verified",
                    }
                )
                live_snap = app.mcp_gateway._call_tool("jarvis_list_workers", {})["structuredContent"]
                repo_plan = jarvis_context_routing.plan_routed_task(
                    live_snap,
                    "repo_inspect",
                    cp_repo,
                    authorized=("repo_read",),
                )
                if not repo_plan or repo_plan["agent"] != "repo_readonly" or repo_plan["tools"] != ["repo_read"]:
                    raise RuntimeError(f"unexpected_repo_inspect_plan: {repo_plan}")
                # Run git_status through the real worker executor & relay.
                disp = app.mcp_gateway._call_tool(
                    "jarvis_dispatch_task",
                    {
                        "agent": repo_plan["agent"],
                        "prompt": "git_status",
                        "wait_seconds": 0,
                        "timeout_seconds": 30,
                    },
                )["structuredContent"]
                routed_tid = disp["task"]["task_id"]
                routed_step = worker.run_once()
                routed_task = app.mcp_gateway.relay.read(max_age=0.0)["tasks"].get(routed_tid)

                # 2. Switch OFF disables ollama and falls back dynamically.
                fallback_profiles = jarvis_context_routing.profiles_from_workers(live_snap)
                fallback_sel = jarvis_context_routing.select(
                    "analysis",
                    fallback_profiles,
                    (),
                    switches={"ollama": "OFF"},
                )

                # 3. Cross-provider handoff to chatgpt (no programmatic fresh session) -> manual_handoff.
                chatgpt_handoff = jarvis_context_routing.build_handoff(
                    cp_repo,
                    {"id": "chatgpt", "fresh_session": False},
                    selected_tools=(),
                )
                # Ensure no ephemeral secrets leaked anywhere in handoff text.
                no_leaks = not any(
                    tok in chatgpt_handoff["handoff_text"]
                    for tok in (worker_token, mcp_token, access_token, signing_secret)
                )

                checks["dynamic_repo_inspect_selected_repo_readonly"] = (
                    repo_plan["agent"] == "repo_readonly"
                    and repo_plan["tools"] == ["repo_read"]
                    and routed_step.get("task_id") == routed_tid
                    and routed_task is not None
                    and routed_task.get("status") == "completed"
                    and routed_task.get("exit_code") == 0
                )
                checks["switch_off_ollama_fallback"] = (
                    fallback_sel is not None and fallback_sel["provider"] != "ollama"
                )
                checks["cross_provider_manual_handoff_verified"] = (
                    chatgpt_handoff["mode"] == "manual_handoff"
                    and chatgpt_handoff["checkpoint_sha256"] == cp_repo["sha256"]
                    and no_leaks
                )
                report["cross_provider_check"] = {
                    "repo_inspect_plan": {
                        "agent": repo_plan["agent"],
                        "tools": repo_plan["tools"],
                        "session_mode": repo_plan["session_mode"],
                        "checkpoint_sha256": repo_plan["checkpoint_sha256"],
                    },
                    "routed_task": _summarize_task(routed_task),
                    "switch_off_ollama_fallback": fallback_sel,
                    "chatgpt_handoff": {
                        "mode": chatgpt_handoff["mode"],
                        "provider": chatgpt_handoff["provider"],
                        "checkpoint_sha256": chatgpt_handoff["checkpoint_sha256"],
                        "secrets_absent": no_leaks,
                    },
                }

            report["checks"] = checks
            report["ok"] = all(checks.values())
        finally:
            if worker is not None:
                worker.stop()
            if worker_thread is not None:
                worker_thread.join(timeout=5.0)
            _stop_isolated_server(server, srv_thread)

    report["completed_at_utc"] = _utc_now()
    # Final guard against accidental secret persistence.
    serialized = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    if jarvis_context_routing.contains_secret(serialized):
        raise RuntimeError("secret_detected_in_pilot_report")

    if evidence_dir:
        out_dir = Path(evidence_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        report_path = out_dir / "pilot_run.json"
        report_path.write_text(serialized, encoding="utf-8")
        sums_path = out_dir / "SHA256SUMS.txt"
        sums_path.write_text(f"{_file_sha256(report_path)}  pilot_run.json\n", encoding="utf-8")
        report["evidence_files"] = {
            "pilot_run_json": str(report_path),
            "pilot_run_sha256": _file_sha256(report_path),
            "sha256sums": str(sums_path),
        }
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description="JARVIS 2.0 isolated relay pilot runner")
    parser.add_argument("--run-isolated-pilot", action="store_true")
    parser.add_argument("--evidence-dir", default="")
    parser.add_argument("--restart-mid-chain", action="store_true")
    parser.add_argument("--include-cross-provider-check", action="store_true")
    parser.add_argument("--cross-provider-chain", action="store_true")
    parser.add_argument("--timeout-seconds", type=float, default=90.0)
    args = parser.parse_args(argv)

    if not args.run_isolated_pilot:
        parser.error("Specify --run-isolated-pilot to execute the isolated pilot.")
    report = run_isolated_pilot(
        evidence_dir=args.evidence_dir or None,
        restart_mid_chain=args.restart_mid_chain,
        timeout_seconds=args.timeout_seconds,
        include_cross_provider_check=args.include_cross_provider_check,
        cross_provider_chain=args.cross_provider_chain,
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if report.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
