"""Outbound-only local worker on Lenovo connecting directly to JARVIS Cloud Run."""

import argparse
import ctypes
from datetime import datetime, timezone
import hashlib
import json
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import platform
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ENV_FILE = Path(os.path.expandvars(r"%LOCALAPPDATA%\COIPO\jarvis_worker.env"))
DEFAULT_LOG_FILE = Path(os.path.expandvars(r"%LOCALAPPDATA%\COIPO\jarvis_worker.log"))
DEFAULT_IDLE_INTERVAL_S = 15.0
DEFAULT_BURST_INTERVAL_S = 2.0
DEFAULT_BURST_WINDOW_S = 90.0
DEFAULT_MAX_SLOTS = 2
MAX_ALLOWED_SLOTS = 2
DEFAULT_MIN_FREE_RAM_MB = 2048
OLLAMA_TAGS_URL = "http://127.0.0.1:11434/api/tags"
OLLAMA_GENERATE_URL = "http://127.0.0.1:11434/api/generate"

SENSITIVE_ENV_VARS = {
    "JARVIS_WORKER_TOKEN",
    "JARVIS_MCP_TOKEN",
    "JARVIS_ACCESS_TOKEN",
    "JARVIS_SIGNING_SECRET",
    "JARVIS_TELEGRAM_BOT_TOKEN",
    "JARVIS_TELEGRAM_WEBHOOK_SECRET",
    "JARVIS_GITHUB_TOKEN",
    "GITHUB_TOKEN",
    "GH_TOKEN",
    "GEMINI_API_KEY",
    "GEMINI_KEY",
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "DEEPSEEK_API_KEY",
    "PMOA_GEMINI_FREE_TIER_KEY",
}

REPO_READONLY_COMMANDS = {
    "git_status": lambda: ["git", "status", "-sb"],
    "git_log": lambda: ["git", "log", "-n", "10", "--oneline"],
    "branch_list": lambda: ["git", "branch", "-vv"],
    "capataz_status": lambda: [sys.executable, "-m", "pmoa.capataz", "--status"],
    "mailbox_scan": lambda: [
        sys.executable,
        "-m",
        "pmoa.agent_mailbox",
        "scan",
        "--recipients",
        "gemini,antigravity",
    ],
}


from pmoa import agent_catalog

def utc_now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_env_file(path: Path) -> dict:
    values = {}
    if not path or not path.is_file():
        return values
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        values[k.strip()] = v.strip().strip('"').strip("'")
    return values


def get_available_memory_mb():
    """Return currently available physical RAM in MiB, or None if unavailable."""
    if os.name == "nt":
        class _MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]
        stat = _MEMORYSTATUSEX()
        stat.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
        try:
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
                return int(stat.ullAvailPhys // (1024 * 1024))
        except Exception:
            return None
        return None
    meminfo = Path("/proc/meminfo")
    if meminfo.is_file():
        try:
            vals = {}
            for line in meminfo.read_text(encoding="utf-8").splitlines():
                if ":" in line:
                    k, rest = line.split(":", 1)
                    parts = rest.strip().split()
                    if parts and parts[0].isdigit():
                        vals[k] = int(parts[0])
            kb = vals.get("MemAvailable", vals.get("MemFree"))
            if kb is not None:
                return int(kb // 1024)
        except Exception:
            return None
    return None


def resolve_config(env=None, env_file=DEFAULT_ENV_FILE):
    src = os.environ if env is None else env
    file_vals = load_env_file(Path(env_file)) if env_file else {}
    cloud_url = (src.get("JARVIS_CLOUD_URL") or file_vals.get("JARVIS_CLOUD_URL") or "").strip().rstrip("/")
    worker_token = (src.get("JARVIS_WORKER_TOKEN") or file_vals.get("JARVIS_WORKER_TOKEN") or "").strip()
    worker_id = (
        src.get("JARVIS_WORKER_ID")
        or file_vals.get("JARVIS_WORKER_ID")
        or f"lenovo-{socket.gethostname().lower()}"
    ).strip()
    raw_slots = src.get("JARVIS_WORKER_SLOTS") or file_vals.get("JARVIS_WORKER_SLOTS") or str(DEFAULT_MAX_SLOTS)
    raw_ram = src.get("JARVIS_WORKER_MIN_FREE_RAM_MB") or file_vals.get("JARVIS_WORKER_MIN_FREE_RAM_MB") or str(DEFAULT_MIN_FREE_RAM_MB)
    try:
        slots = max(1, min(MAX_ALLOWED_SLOTS, int(raw_slots)))
    except ValueError:
        slots = DEFAULT_MAX_SLOTS
    try:
        min_free_ram_mb = max(0, int(raw_ram))
    except ValueError:
        min_free_ram_mb = DEFAULT_MIN_FREE_RAM_MB
    return {
        "cloud_url": cloud_url,
        "worker_token": worker_token,
        "worker_id": worker_id,
        "slots": slots,
        "min_free_ram_mb": min_free_ram_mb,
    }


def sanitized_subprocess_env(base_env=None):
    env = dict(os.environ if base_env is None else base_env)
    for key in SENSITIVE_ENV_VARS:
        env.pop(key, None)
    return env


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


def _ollama_models(opener=None, timeout=2.0):
    op = opener or build_opener(ProxyHandler({}))
    try:
        with op.open(Request(OLLAMA_TAGS_URL), timeout=timeout) as resp:
            if resp.status != 200:
                return []
            data = json.loads(resp.read().decode("utf-8"))
        return [m.get("name") for m in data.get("models", []) if m.get("name")]
    except Exception:
        return []


def probe_agy_quotas(agy_path, runner=subprocess.run, timeout=8):
    """Query `agy usage` without leaking secrets; return parsed quota dict or {}."""
    if not agy_path:
        return {}
    from pmoa import jarvis_context_routing

    try:
        proc = runner(
            [agy_path, "usage"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env=sanitized_subprocess_env(),
        )
        if proc.returncode == 0 and (proc.stdout or "").strip():
            return jarvis_context_routing.parse_agy_usage(proc.stdout)
    except Exception:
        return {}
    return {}


def detect_executors(*, loopback_opener=None):
    from pmoa import agent_catalog, jarvis_mission

    executors = list(agent_catalog.LOCAL_EXECUTORS_BASE)
    caps = {
        "host": socket.gethostname(),
        "os": f"{platform.system()} {platform.release()}",
        "python": platform.python_version(),
        "outbound_only": True,
        "listening_ports": 0,
        "zero_extra_cost": True,
        "repo_root": str(REPO_ROOT),
        "repo_readonly_commands": sorted(REPO_READONLY_COMMANDS),
        "mission_commands": sorted(jarvis_mission.STATIC_MISSION_COMMANDS) + ["build_product:<opportunity_id>"],
        "ollama_models": [],
        "agy_path": None,
        "codex_path": None,
    }
    models = _ollama_models(opener=loopback_opener)
    if models:
        executors.append("ollama")
        caps["ollama_models"] = models
    codex = _codex_executable()
    if codex:
        executors.append("codex")
        caps["codex_path"] = codex
    agy = _agy_executable()
    if agy:
        executors.extend(agent_catalog.AGY_AGENTS)
        caps["agy_path"] = agy
    caps["stateless_executors"] = [e for e in executors if e != "auto"]
    return executors, caps


def resolve_safe_cwd(working_dir: str, repo_root: Path = REPO_ROOT) -> Path:
    root = repo_root.resolve()
    if not working_dir:
        return root
    candidate = (root / working_dir).resolve()
    if not candidate.is_relative_to(root) or not candidate.is_dir():
        raise ValueError("invalid_working_dir")
    return candidate


def _sha256_result(task_id, status, output):
    return hashlib.sha256(
        json.dumps({"task_id": task_id, "status": status, "output": output}, sort_keys=True).encode("utf-8")
    ).hexdigest()


_TASK_TIMING = threading.local()


def _timing_begin():
    """Start per-task timing for the calling thread (A3 traceability, local logs only)."""
    _TASK_TIMING.data = {"exec_start": time.monotonic(), "first_sub_start": None, "subprocess_s": None, "kill_s": None}


def _round_or_none(value):
    return round(float(value), 3) if value is not None else None


def _timing_data():
    return getattr(_TASK_TIMING, "data", None)


def _timing_add(key, value):
    data = _timing_data()
    if data is not None:
        data[key] = (data.get(key) or 0.0) + float(value)


class LocalTaskExecutor:
    """Executes outbound tasks using local zero-extra-cost CLIs/loopback Ollama."""

    def __init__(self, *, repo_root=REPO_ROOT, loopback_opener=None, runner=subprocess.run, executor_cache_ttl=30.0):
        self.repo_root = Path(repo_root)
        self.loopback_opener = loopback_opener or build_opener(ProxyHandler({}))
        self.runner = runner
        self.executor_cache_ttl = max(0.0, float(executor_cache_ttl))
        self._exec_cache_lock = threading.Lock()
        self._exec_cache = None

    def get_executors(self, *, force_refresh=False):
        now = time.monotonic()
        with self._exec_cache_lock:
            if (
                not force_refresh
                and self.executor_cache_ttl > 0.0
                and self._exec_cache is not None
                and (now - self._exec_cache[2]) < self.executor_cache_ttl
            ):
                ex, caps, _ = self._exec_cache
                return list(ex), dict(caps)
            ex, caps = detect_executors(loopback_opener=self.loopback_opener)
            self._exec_cache = (list(ex), dict(caps), now)
            return list(ex), dict(caps)

    def invalidate_executor_cache(self):
        with self._exec_cache_lock:
            self._exec_cache = None

    def _run_subprocess_bounded(self, cmd, *, input_text=None, cwd=None, timeout=90, env=None):
        sub_t0 = time.monotonic()
        data = _timing_data()
        if data is not None and data.get("first_sub_start") is None:
            data["first_sub_start"] = sub_t0
        try:
            return self._run_subprocess_bounded_inner(cmd, input_text=input_text, cwd=cwd, timeout=timeout, env=env)
        finally:
            _timing_add("subprocess_s", time.monotonic() - sub_t0)

    def _run_subprocess_bounded_inner(self, cmd, *, input_text=None, cwd=None, timeout=90, env=None):
        if self.runner is not subprocess.run:
            kwargs = {
                "cwd": str(cwd) if cwd else None,
                "capture_output": True,
                "text": True,
                "encoding": "utf-8",
                "errors": "replace",
                "timeout": timeout,
                "env": env,
            }
            if input_text is not None:
                kwargs["input"] = input_text
            return self.runner(cmd, **kwargs)
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE if input_text is not None else subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=str(cwd) if cwd else None,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
        )
        try:
            stdout, stderr = proc.communicate(input=input_text, timeout=timeout)
            return subprocess.CompletedProcess(cmd, proc.returncode, stdout=stdout, stderr=stderr)
        except subprocess.TimeoutExpired:
            kill_t0 = time.monotonic()
            if os.name == "nt":
                try:
                    subprocess.run(
                        ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                        capture_output=True,
                        timeout=10,
                        check=False,
                    )
                except Exception:
                    pass
            try:
                proc.kill()
            except Exception:
                pass
            try:
                proc.communicate(timeout=3)
            except Exception:
                pass
            _timing_add("kill_s", time.monotonic() - kill_t0)
            raise subprocess.TimeoutExpired(cmd, timeout)

    def execute(self, task: dict) -> dict:
        task_id = str(task.get("task_id") or "")
        agent = str(task.get("agent") or "auto").strip()
        prompt = str(task.get("prompt") or "").strip()
        timeout_s = max(5, min(240, int(task.get("timeout_seconds") or 90)))
        working_dir = str(task.get("working_dir") or "").strip()

        try:
            cwd = resolve_safe_cwd(working_dir, self.repo_root)
        except ValueError as exc:
            return {
                "status": "failed",
                "executor_used": agent,
                "exit_code": 1,
                "output": "",
                "stderr": "",
                "error": str(exc),
                "result_sha256": _sha256_result(task_id, "failed", ""),
            }

        executors, caps = self.get_executors()
        selected = agent
        if agent == "auto":
            selected = self._choose_auto_executor(prompt, executors)

        raw_allowed = task.get("allowed_tools")
        if isinstance(raw_allowed, list):
            allowed_set = {str(t).strip() for t in raw_allowed if str(t).strip()}
            required_tool = {
                "repo_readonly": "repo_read",
                "codex": "repo_read",
                "mission_ops": "repo_read",
            }.get(selected)
            if required_tool and required_tool not in allowed_set:
                return {
                    "status": "failed",
                    "executor_used": selected,
                    "exit_code": 2,
                    "output": "",
                    "stderr": "",
                    "error": f"tool_not_authorized_for_task: {required_tool}",
                    "metadata": {"allowed_tools": sorted(allowed_set)},
                    "result_sha256": _sha256_result(task_id, "failed", ""),
                }

        if selected == "system_info":
            result = self._run_system_info(task_id, executors, caps)
        elif selected == "repo_readonly":
            result = self._run_repo_readonly(task_id, prompt, cwd, timeout_s)
        elif selected == "mission_ops":
            result = self._run_mission_ops(task_id, prompt, cwd)
        elif selected == "ollama":
            result = self._run_ollama(task_id, prompt, caps.get("ollama_models") or [], timeout_s)
        elif selected == "codex":
            result = self._run_codex(task_id, prompt, caps.get("codex_path"), cwd, timeout_s)
        elif selected in ("gemini", "claude"):
            result = self._run_agy(task_id, selected, prompt, caps.get("agy_path"), cwd, timeout_s)
        else:
            result = {
                "status": "failed",
                "executor_used": selected,
                "exit_code": 1,
                "output": "",
                "stderr": "",
                "error": f"unsupported_executor: {selected}",
                "result_sha256": _sha256_result(task_id, "failed", ""),
            }
        if result.get("status") == "failed":
            self.invalidate_executor_cache()
        cp = task.get("context_checkpoint")
        has_tools = "allowed_tools" in task and isinstance(task.get("allowed_tools"), list)
        if isinstance(cp, dict) or has_tools:
            meta = result.get("metadata")
            if not isinstance(meta, dict):
                meta = {}
                result["metadata"] = meta
            if isinstance(cp, dict) and cp.get("sha256"):
                meta["context_checkpoint_sha256"] = str(cp["sha256"])
            if has_tools:
                meta["allowed_tools"] = list(task["allowed_tools"])
        return result

    def _choose_auto_executor(self, prompt: str, executors: list) -> str:
        from pmoa import jarvis_mission

        low = prompt.lower().strip()
        if low in REPO_READONLY_COMMANDS:
            return "repo_readonly"
        if jarvis_mission.is_mission_command(prompt):
            return "mission_ops"
        if any(k in low for k in ("diagn", "heartbeat", "status", "estado", "cli", "ping", "version")):
            return "system_info"
        for preferred in agent_catalog.AUTO_EXECUTOR_PREFERENCE:
            if preferred in executors:
                return preferred
        return "system_info"

    def _run_mission_ops(self, task_id, prompt, cwd):
        from pmoa import jarvis_mission

        cmd = str(prompt or "").strip()
        if not jarvis_mission.is_mission_command(cmd):
            return {
                "status": "failed",
                "executor_used": "mission_ops",
                "exit_code": 2,
                "output": "",
                "stderr": "",
                "error": (
                    "unsupported_mission_ops_command "
                    "(allowed: mission_status, scan_opportunities, scan_opportunities_offline, "
                    "build_product:<opp_id>, kaizen_tick, kaizen_dry_run, mission_tick, mission_tick_offline)"
                ),
                "result_sha256": _sha256_result(task_id, "failed", ""),
            }
        try:
            ctrl = jarvis_mission.MissionController(cwd)
            res = jarvis_mission.execute_mission_command(cmd, ctrl)
            out = json.dumps(res, indent=2, ensure_ascii=False)
            return {
                "status": "completed",
                "executor_used": "mission_ops",
                "exit_code": 0,
                "output": out,
                "stderr": "",
                "error": None,
                "metadata": {"command": cmd, "zero_extra_cost": True},
                "result_sha256": _sha256_result(task_id, "completed", out),
            }
        except Exception as exc:
            return {
                "status": "failed",
                "executor_used": "mission_ops",
                "exit_code": 1,
                "output": "",
                "stderr": "",
                "error": f"mission_ops_error: {exc}",
                "result_sha256": _sha256_result(task_id, "failed", ""),
            }

    def _run_system_info(self, task_id, executors, caps):
        info = {
            "ok": True,
            "worker_host": caps["host"],
            "os": caps["os"],
            "python": caps["python"],
            "outbound_only": True,
            "listening_ports": 0,
            "zero_extra_cost": True,
            "executors": executors,
            "ollama_models": caps["ollama_models"],
            "repo_root": str(self.repo_root),
            "timestamp_utc": utc_now(),
        }
        agy = caps.get("agy_path")
        if agy:
            try:
                proc = self.runner(
                    [agy, "usage"],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=10,
                    env=sanitized_subprocess_env(),
                )
                if proc.returncode == 0 and proc.stdout.strip():
                    info["agy_usage_raw"] = proc.stdout.strip()
            except Exception:
                pass
        out = json.dumps(info, indent=2, ensure_ascii=False)
        return {
            "status": "completed",
            "executor_used": "system_info",
            "exit_code": 0,
            "output": out,
            "stderr": "",
            "error": None,
            "metadata": {"outbound_only": True},
            "result_sha256": _sha256_result(task_id, "completed", out),
        }

    def _run_repo_readonly(self, task_id, prompt, cwd, timeout_s):
        key = prompt.strip().lower()
        factory = REPO_READONLY_COMMANDS.get(key)
        if not factory:
            return {
                "status": "failed",
                "executor_used": "repo_readonly",
                "exit_code": 2,
                "output": "",
                "stderr": "",
                "error": f"unsupported_repo_readonly_command (allowed: {', '.join(sorted(REPO_READONLY_COMMANDS))})",
                "result_sha256": _sha256_result(task_id, "failed", ""),
            }
        try:
            proc = self.runner(
                factory(),
                cwd=str(cwd),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=min(timeout_s, 30),
                env=sanitized_subprocess_env(),
            )
            status = "completed" if proc.returncode == 0 else "failed"
            out = (proc.stdout or "").strip()
            return {
                "status": status,
                "executor_used": "repo_readonly",
                "exit_code": proc.returncode,
                "output": out,
                "stderr": (proc.stderr or "").strip(),
                "error": None if status == "completed" else f"exit_code={proc.returncode}",
                "result_sha256": _sha256_result(task_id, status, out),
            }
        except Exception as exc:
            return {
                "status": "failed",
                "executor_used": "repo_readonly",
                "exit_code": 1,
                "output": "",
                "stderr": "",
                "error": str(exc),
                "result_sha256": _sha256_result(task_id, "failed", ""),
            }

    def _run_ollama(self, task_id, prompt, models, timeout_s):
        # Explicit model selector in the first line; preserve legacy default.
        requested = None
        if prompt.startswith("MODEL: "):
            selector, _, prompt = prompt.partition("\n")
            requested = selector[len("MODEL: "):].strip()
            if requested not in models:
                return {
                    "status": "failed", "executor_used": "ollama",
                    "exit_code": 1, "output": "", "stderr": "",
                    "error": f"ollama_model_unavailable: {requested}",
                    "result_sha256": _sha256_result(task_id, "failed", ""),
                }
        preferred = ("qwen2.5:1.5b", "qwen2.5:0.5b", "llama3.2:1b")
        model = requested or next((m for m in preferred if m in models), None)
        if not model:
            model = models[0] if models else "qwen2.5:1.5b"
        body = json.dumps({"model": model, "prompt": prompt, "stream": False}).encode("utf-8")
        req = Request(
            OLLAMA_GENERATE_URL,
            data=body,
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        t0 = time.time()
        try:
            with self.loopback_opener.open(req, timeout=min(timeout_s, 120)) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            out = (data.get("response") or "").strip()
            return {
                "status": "completed",
                "executor_used": f"ollama:{model}",
                "exit_code": 0,
                "output": out,
                "stderr": "",
                "error": None,
                "metadata": {
                    "model": model,
                    "elapsed_seconds": round(time.time() - t0, 3),
                    "eval_count": data.get("eval_count"),
                    "prompt_eval_count": data.get("prompt_eval_count"),
                    "total_tokens": (
                        data.get("prompt_eval_count") + data.get("eval_count")
                        if isinstance(data.get("prompt_eval_count"), int)
                        and isinstance(data.get("eval_count"), int)
                        else None
                    ),
                    "fresh_session": True,
                },
                "result_sha256": _sha256_result(task_id, "completed", out),
            }
        except Exception as exc:
            return {
                "status": "failed",
                "executor_used": "ollama",
                "exit_code": 1,
                "output": "",
                "stderr": "",
                "error": f"ollama_error: {exc}",
                "result_sha256": _sha256_result(task_id, "failed", ""),
            }

    def _run_codex(self, task_id, prompt, codex_path, cwd, timeout_s):
        if not codex_path:
            return {
                "status": "failed",
                "executor_used": "codex",
                "exit_code": 1,
                "output": "",
                "stderr": "",
                "error": "codex_not_installed",
                "result_sha256": _sha256_result(task_id, "failed", ""),
            }
        try:
            proc = self._run_subprocess_bounded(
                [codex_path, "exec", "-s", "read-only", "--ephemeral", "-"],
                input_text=prompt,
                cwd=cwd,
                timeout=min(timeout_s, 180),
                env=sanitized_subprocess_env(),
            )
            out = (proc.stdout or "").strip()
            stderr = (proc.stderr or "").strip()
            empty_fail = proc.returncode == 0 and not out
            status = "completed" if proc.returncode == 0 and not empty_fail else "failed"
            return {
                "status": status,
                "executor_used": "codex",
                "exit_code": proc.returncode,
                "output": out,
                "stderr": stderr,
                "error": None if status == "completed" else ("codex_empty_output" if empty_fail else f"codex_exit={proc.returncode}"),
                "result_sha256": _sha256_result(task_id, status, out),
            }
        except Exception as exc:
            return {
                "status": "failed",
                "executor_used": "codex",
                "exit_code": 1,
                "output": "",
                "stderr": "",
                "error": f"codex_error: {exc}",
                "result_sha256": _sha256_result(task_id, "failed", ""),
            }

    def _run_agy(self, task_id, agent, prompt, agy_path, cwd, timeout_s):
        if not agy_path:
            return {
                "status": "failed",
                "executor_used": agent,
                "exit_code": 1,
                "output": "",
                "stderr": "",
                "error": "agy_not_installed",
                "result_sha256": _sha256_result(task_id, "failed", ""),
            }
        model_id = "gemini-4-hydrogen-low" if agent == "gemini" else "claude-sonnet-5-5-low"
        cmd = [
            agy_path,
            "--model",
            model_id,
            "--disable-slash-commands",
            "--print-timeout",
            f"{min(timeout_s, 120)}s",
            f"-p={prompt}",
        ]
        try:
            proc = self._run_subprocess_bounded(
                cmd,
                cwd=cwd,
                timeout=min(timeout_s, 150),
                env=sanitized_subprocess_env(),
            )
            out = (proc.stdout or "").strip()
            stderr = (proc.stderr or "").strip()
            low_err = stderr.lower()
            denied = (
                not out
                or "auto-denied" in low_err
                or "permission denied" in low_err
                or "command execution denied" in low_err
                or "blocked by policy" in low_err
            )
            status = "completed" if proc.returncode == 0 and not denied else "failed"
            return {
                "status": status,
                "executor_used": f"{agent}:{model_id}",
                "exit_code": proc.returncode,
                "output": out,
                "stderr": (proc.stderr or "").strip(),
                "error": None if status == "completed" else ("agy_no_output_or_permission_denied" if denied else f"agy_exit={proc.returncode}"),
                "result_sha256": _sha256_result(task_id, status, out),
            }
        except Exception as exc:
            return {
                "status": "failed",
                "executor_used": f"{agent}:{model_id}",
                "exit_code": 1,
                "output": "",
                "stderr": "",
                "error": f"agy_error: {exc}",
                "result_sha256": _sha256_result(task_id, "failed", ""),
            }


class OutboundWorkerClient:
    """Outbound HTTPS client polling JARVIS Cloud Run without opening local ports."""

    def __init__(
        self,
        cloud_url: str,
        worker_token: str,
        *,
        worker_id=None,
        executor=None,
        opener=None,
        idle_interval=DEFAULT_IDLE_INTERVAL_S,
        burst_interval=DEFAULT_BURST_INTERVAL_S,
        burst_window=DEFAULT_BURST_WINDOW_S,
        keepalive_interval=30.0,
        watchdog_timeout=300.0,
        slot_index=1,
        parent_worker_id=None,
        min_free_ram_mb=DEFAULT_MIN_FREE_RAM_MB,
        memory_probe=get_available_memory_mb,
        on_activity=None,
    ):
        self.cloud_url = cloud_url.rstrip("/")
        self.worker_token = worker_token
        self.worker_id = worker_id or f"lenovo-{socket.gethostname().lower()}"
        self.executor = executor or LocalTaskExecutor()
        if opener is not None:
            self.opener = opener
        elif self.cloud_url.startswith(("http://127.0.0.1", "http://localhost")):
            self.opener = build_opener(ProxyHandler({}))
        else:
            self.opener = build_opener()
        self.idle_interval = float(idle_interval)
        self.burst_interval = float(burst_interval)
        self.burst_window = float(burst_window)
        self.keepalive_interval = float(keepalive_interval)
        self.watchdog_timeout = float(watchdog_timeout)
        self.slot_index = int(slot_index)
        self.parent_worker_id = parent_worker_id
        self.min_free_ram_mb = int(min_free_ram_mb)
        self.memory_probe = memory_probe
        self._on_activity = on_activity
        self._wakeup_event = threading.Event()
        self._last_activity_ts = 0.0
        self._last_loop_ts = time.time()
        self._consecutive_failures = 0
        self._stop_requested = False
        self._next_relay_receipt = None

    def notify_activity(self, now_ts=None):
        self._last_activity_ts = float(now_ts) if now_ts is not None else time.time()
        self._wakeup_event.set()

    def _get_executors(self):
        if hasattr(self.executor, "get_executors"):
            return self.executor.get_executors()
        return detect_executors(loopback_opener=self.executor.loopback_opener)

    def _capabilities_payload(self, caps: dict, *, memory_guard_active=False, available_ram_mb=None) -> dict:
        enriched = dict(caps)
        enriched["slot_index"] = self.slot_index
        if self.parent_worker_id:
            enriched["parent_worker_id"] = self.parent_worker_id
        enriched["min_free_ram_mb"] = self.min_free_ram_mb
        enriched["available_ram_mb"] = available_ram_mb
        enriched["memory_guard_active"] = bool(memory_guard_active)
        return enriched

    def _post_json(self, path: str, body: dict, timeout: float = 20.0) -> dict:
        raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
        req = Request(
            f"{self.cloud_url}{path}",
            data=raw,
            method="POST",
            headers={
                "Content-Type": "application/json; charset=utf-8",
                "Authorization": f"Bearer {self.worker_token}",
            },
        )
        with self.opener.open(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def send_heartbeat(self, status="idle", *, memory_guard_active=False, available_ram_mb=None):
        executors, caps = self._get_executors()
        if available_ram_mb is None and callable(self.memory_probe):
            available_ram_mb = self.memory_probe()
        return self._post_json(
            "/api/worker/heartbeat",
            {
                "worker_id": self.worker_id,
                "host": caps["host"],
                "status": status,
                "executors": executors,
                "capabilities": self._capabilities_payload(
                    caps,
                    memory_guard_active=memory_guard_active,
                    available_ram_mb=available_ram_mb,
                ),
            },
        )

    def _post_result_with_retry(self, report: dict, *, max_attempts=3, base_delay=0.5) -> dict:
        last_exc = None
        attempts = max(1, int(max_attempts))
        for attempt in range(1, attempts + 1):
            try:
                return self._post_json("/api/worker/result", report, timeout=20.0)
            except HTTPError as exc:
                if exc.code == 409:
                    logging.warning(
                        "Result conflict (HTTP 409) for task %s slot=%s worker=%s; skipping retry",
                        report.get("task_id"),
                        self.slot_index,
                        self.worker_id,
                    )
                    return {"ok": False, "conflict": True, "status_code": 409}
                if exc.code in (400, 401, 403, 404):
                    raise
                last_exc = exc
            except (URLError, OSError) as exc:
                last_exc = exc
            if attempt < attempts:
                delay = float(base_delay) * (2 ** (attempt - 1))
                logging.warning(
                    "Result delivery attempt %d/%d failed for %s slot=%s worker=%s (%s); retrying in %.2fs",
                    attempt,
                    attempts,
                    report.get("task_id"),
                    self.slot_index,
                    self.worker_id,
                    last_exc,
                    delay,
                )
                time.sleep(delay)
        raise last_exc

    def _run_with_keepalive(self, task: dict) -> dict:
        done = threading.Event()
        task_id = task.get("task_id")

        def keepalive_loop():
            while not done.wait(self.keepalive_interval):
                if self._stop_requested:
                    return
                self._last_loop_ts = time.time()
                try:
                    self.send_heartbeat(status=f"running:{task_id}")
                except Exception as exc:
                    logging.warning("Keepalive heartbeat failed for %s: %s", task_id, exc)

        ka_thread = threading.Thread(target=keepalive_loop, name=f"ka-{self.worker_id}-{task_id}", daemon=True)
        ka_thread.start()
        try:
            return self.executor.execute(task)
        finally:
            done.set()
            ka_thread.join(timeout=1.0)

    def run_once(self) -> dict:
        self._last_loop_ts = time.time()
        avail_mb = self.memory_probe() if callable(self.memory_probe) else None
        if self.slot_index > 1 and (avail_mb is None or avail_mb < self.min_free_ram_mb):
            logging.warning(
                "Slot %d (%s) memory guard active: available_ram_mb=%s < min_free_ram_mb=%d; skipping poll",
                self.slot_index,
                self.worker_id,
                avail_mb,
                self.min_free_ram_mb,
            )
            self.send_heartbeat(
                status="memory_guarded",
                memory_guard_active=True,
                available_ram_mb=avail_mb,
            )
            self._consecutive_failures = 0
            self._last_loop_ts = time.time()
            return {
                "polled": False,
                "task_id": None,
                "memory_guarded": True,
                "available_ram_mb": avail_mb,
            }

        executors, caps = self._get_executors()
        poll_payload = {
                "worker_id": self.worker_id,
                "host": caps["host"],
                "executors": executors,
                "capabilities": self._capabilities_payload(caps, available_ram_mb=avail_mb),
        }
        if self._next_relay_receipt:
            poll_payload["relay_refresh_receipt"] = self._next_relay_receipt
        poll_res = self._post_json("/api/worker/poll", poll_payload)
        self._next_relay_receipt = None
        if self._consecutive_failures > 0:
            logging.info("Worker %s recovered after %d failed poll(s)", self.worker_id, self._consecutive_failures)
        self._consecutive_failures = 0
        self._last_loop_ts = time.time()
        for item in poll_res.get("requeued") or []:
            logging.warning(
                "Worker %s slot=%s observed lease-expired requeue during poll: task=%s previous_worker=%s previous_lease=%s attempt=%s",
                self.worker_id,
                self.slot_index,
                item.get("task_id"),
                item.get("previous_worker_id"),
                item.get("previous_lease_id"),
                item.get("attempt"),
            )
        task = poll_res.get("task")
        if not task:
            return {"polled": True, "task_id": None}

        now_act = time.time()
        self._last_activity_ts = now_act
        if callable(self._on_activity):
            self._on_activity(self.worker_id, now_act)
        logging.info(
            "Worker %s slot=%s claimed task %s (agent=%s attempt=%s lease_id=%s)",
            self.worker_id,
            self.slot_index,
            task.get("task_id"),
            task.get("agent"),
            task.get("attempt"),
            task.get("lease_id"),
        )
        _timing_begin()
        exec_t0 = time.monotonic()
        outcome = self._run_with_keepalive(task)
        exec_s = time.monotonic() - exec_t0
        timing = _timing_data() or {}
        first_sub = timing.get("first_sub_start")
        prep_s = round(first_sub - timing["exec_start"], 3) if first_sub is not None else None
        report = {
            "worker_id": self.worker_id,
            "task_id": task.get("task_id"),
            "lease_id": task.get("lease_id"),
            **outcome,
        }
        report_t0 = time.monotonic()
        ack = self._post_result_with_retry(report)
        if ack.get("ok") and ack.get("successor_task_id") and isinstance(ack.get("relay_refresh_receipt"), str):
            self._next_relay_receipt = ack["relay_refresh_receipt"]
        report_s = round(time.monotonic() - report_t0, 3)
        self._last_activity_ts = time.time()
        self._last_loop_ts = time.time()
        logging.info(
            "Worker %s slot=%s reported task %s status=%s sha256=%s lease_id=%s",
            self.worker_id,
            self.slot_index,
            task.get("task_id"),
            outcome.get("status"),
            outcome.get("result_sha256"),
            task.get("lease_id"),
        )
        logging.info(
            "Worker %s slot=%s task %s timing prep_s=%s subprocess_s=%s kill_s=%s report_s=%s execute_s=%s",
            self.worker_id,
            self.slot_index,
            task.get("task_id"),
            prep_s,
            _round_or_none(timing.get("subprocess_s")),
            _round_or_none(timing.get("kill_s")),
            report_s,
            round(exec_s, 3),
        )
        _TASK_TIMING.data = None
        return {"polled": True, "task_id": task.get("task_id"), "outcome": outcome, "ack": ack}

    def next_sleep_seconds(self) -> float:
        if self._consecutive_failures > 0:
            return min(45.0, max(self.burst_interval, 2.0 * (2 ** min(self._consecutive_failures - 1, 4))))
        if (time.time() - self._last_activity_ts) < self.burst_window:
            return self.burst_interval
        return self.idle_interval

    def check_watchdog(self, now_ts=None) -> bool:
        now = time.time() if now_ts is None else float(now_ts)
        return (now - self._last_loop_ts) <= self.watchdog_timeout

    def stop(self, *_args):
        self._stop_requested = True
        self._wakeup_event.set()

    def run_forever(self, *, start_watchdog=True):
        self._last_loop_ts = time.time()
        try:
            self.send_heartbeat("starting")
        except Exception as exc:
            logging.warning("Initial heartbeat failed for %s (will retry): %s", self.worker_id, exc)

        if start_watchdog:
            def watchdog_loop():
                while not self._stop_requested:
                    time.sleep(min(30.0, max(5.0, self.watchdog_timeout / 6.0)))
                    if self._stop_requested:
                        return
                    if not self.check_watchdog():
                        logging.error(
                            "Watchdog stall detected on %s (%.1fs without loop progress); triggering process restart",
                            self.worker_id,
                            time.time() - self._last_loop_ts,
                        )
                        self._stop_requested = True
                        os._exit(1)

            threading.Thread(target=watchdog_loop, name=f"watchdog-{self.worker_id}", daemon=True).start()

        while not self._stop_requested:
            self._last_loop_ts = time.time()
            try:
                res = self.run_once()
                if res.get("task_id"):
                    continue
            except (HTTPError, URLError, OSError, ValueError) as exc:
                self._consecutive_failures += 1
                logging.warning("Worker %s poll/exec error (#%d): %s", self.worker_id, self._consecutive_failures, exc)
            except Exception as exc:
                self._consecutive_failures += 1
                logging.exception("Unexpected worker %s error (#%d): %s", self.worker_id, self._consecutive_failures, exc)
            sleep_for = self.next_sleep_seconds()
            deadline = time.time() + sleep_for
            while not self._stop_requested and time.time() < deadline:
                self._last_loop_ts = time.time()
                wait_slice = min(0.5, max(0.0, deadline - time.time()))
                if self._wakeup_event.wait(timeout=wait_slice):
                    self._wakeup_event.clear()
                    break


class MultiSlotWorkerPool:
    """Bounded concurrent worker pool (up to 2 slots) with per-slot identities and 2GB RAM guard."""

    def __init__(
        self,
        cloud_url: str,
        worker_token: str,
        *,
        base_worker_id=None,
        max_slots=DEFAULT_MAX_SLOTS,
        executor_factory=LocalTaskExecutor,
        opener_factory=None,
        idle_interval=DEFAULT_IDLE_INTERVAL_S,
        burst_interval=DEFAULT_BURST_INTERVAL_S,
        burst_window=DEFAULT_BURST_WINDOW_S,
        keepalive_interval=30.0,
        watchdog_timeout=300.0,
        min_free_ram_mb=DEFAULT_MIN_FREE_RAM_MB,
        memory_probe=get_available_memory_mb,
    ):
        self.base_worker_id = (base_worker_id or f"lenovo-{socket.gethostname().lower()}").strip()
        self.max_slots = max(1, min(MAX_ALLOWED_SLOTS, int(max_slots)))
        self.watchdog_timeout = float(watchdog_timeout)
        self._stop_requested = False
        self._stop_event = threading.Event()
        self.clients = []
        for idx in range(1, self.max_slots + 1):
            slot_worker_id = self.base_worker_id if self.max_slots == 1 else f"{self.base_worker_id}-slot-{idx}"
            client = OutboundWorkerClient(
                cloud_url,
                worker_token,
                worker_id=slot_worker_id,
                executor=executor_factory(),
                opener=opener_factory() if callable(opener_factory) else None,
                idle_interval=idle_interval,
                burst_interval=burst_interval,
                burst_window=burst_window,
                keepalive_interval=keepalive_interval,
                watchdog_timeout=watchdog_timeout,
                slot_index=idx,
                parent_worker_id=self.base_worker_id if self.max_slots > 1 else None,
                min_free_ram_mb=min_free_ram_mb,
                memory_probe=memory_probe,
                on_activity=self._broadcast_activity,
            )
            self.clients.append(client)

    def _broadcast_activity(self, source_worker_id, now_ts):
        for client in self.clients:
            if client.worker_id != source_worker_id:
                client.notify_activity(now_ts)

    def send_heartbeats(self, status="idle"):
        return {c.worker_id: c.send_heartbeat(status=status) for c in self.clients}

    def run_once_all(self):
        return {c.worker_id: c.run_once() for c in self.clients}

    def check_watchdog(self, now_ts=None) -> bool:
        return all(c.check_watchdog(now_ts=now_ts) for c in self.clients)

    def stop(self, *_args):
        self._stop_requested = True
        self._stop_event.set()
        for client in self.clients:
            client.stop()

    def run_forever(self):
        threads = [
            threading.Thread(
                target=client.run_forever,
                kwargs={"start_watchdog": False},
                name=f"worker-slot-{client.slot_index}",
                daemon=True,
            )
            for client in self.clients
        ]
        for t in threads:
            t.start()

        while not self._stop_requested:
            if self._stop_event.wait(timeout=min(30.0, max(5.0, self.watchdog_timeout / 6.0))):
                break
            stalled = [c.worker_id for c in self.clients if not c.check_watchdog()]
            if stalled:
                logging.error("Pool watchdog stall on %s; triggering process restart", ", ".join(stalled))
                self.stop()
                os._exit(1)

        for t in threads:
            t.join(timeout=2.0)


def _configure_logging(log_file: Path, verbose: bool):
    handlers = []
    if log_file:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        handlers.append(RotatingFileHandler(log_file, maxBytes=5 * 1024 * 1024, backupCount=2, encoding="utf-8"))
    if verbose or not handlers:
        handlers.append(logging.StreamHandler(sys.stdout))
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)sZ %(levelname)s %(message)s",
        handlers=handlers,
    )
    logging.Formatter.converter = time.gmtime


def main(argv=None):
    parser = argparse.ArgumentParser(description="COIPO JARVIS outbound local worker")
    parser.add_argument("--env-file", default=str(DEFAULT_ENV_FILE))
    parser.add_argument("--log-file", default=str(DEFAULT_LOG_FILE))
    parser.add_argument("--once", action="store_true", help="Poll once and exit")
    parser.add_argument("--heartbeat-only", action="store_true", help="Send one heartbeat and exit")
    parser.add_argument("--idle-interval", type=float, default=DEFAULT_IDLE_INTERVAL_S)
    parser.add_argument("--burst-interval", type=float, default=DEFAULT_BURST_INTERVAL_S)
    parser.add_argument("--slots", type=int, default=None, help="Concurrent slots (1 or 2, default 2)")
    parser.add_argument("--min-free-ram-mb", type=int, default=None, help="Free RAM floor in MiB for slot > 1")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args(argv)

    _configure_logging(Path(args.log_file) if args.log_file else None, args.verbose)
    cfg = resolve_config(env_file=args.env_file)
    if not cfg["cloud_url"] or not cfg["worker_token"]:
        logging.error("Missing JARVIS_CLOUD_URL or JARVIS_WORKER_TOKEN")
        return 2

    slots = max(1, min(MAX_ALLOWED_SLOTS, args.slots if args.slots is not None else cfg["slots"]))
    min_ram = max(0, args.min_free_ram_mb if args.min_free_ram_mb is not None else cfg["min_free_ram_mb"])

    pool = MultiSlotWorkerPool(
        cfg["cloud_url"],
        cfg["worker_token"],
        base_worker_id=cfg["worker_id"],
        max_slots=slots,
        idle_interval=args.idle_interval,
        burst_interval=args.burst_interval,
        min_free_ram_mb=min_ram,
    )
    signal.signal(signal.SIGINT, pool.stop)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, pool.stop)

    if args.heartbeat_only:
        res = pool.send_heartbeats("idle")
        print(json.dumps(res, ensure_ascii=False))
        return 0
    if args.once:
        res = pool.run_once_all()
        print(json.dumps(res, ensure_ascii=False))
        return 0

    logging.info(
        "Starting outbound worker pool %s (slots=%d, min_free_ram_mb=%d) -> %s",
        cfg["worker_id"],
        slots,
        min_ram,
        cfg["cloud_url"],
    )
    pool.run_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
