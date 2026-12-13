"""Outbound-only local worker on Lenovo connecting directly to JARVIS Cloud Run."""

import argparse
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
    return {
        "cloud_url": cloud_url,
        "worker_token": worker_token,
        "worker_id": worker_id,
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


def detect_executors(*, loopback_opener=None):
    executors = ["auto", "system_info", "repo_readonly"]
    caps = {
        "host": socket.gethostname(),
        "os": f"{platform.system()} {platform.release()}",
        "python": platform.python_version(),
        "outbound_only": True,
        "listening_ports": 0,
        "zero_extra_cost": True,
        "repo_root": str(REPO_ROOT),
        "repo_readonly_commands": sorted(REPO_READONLY_COMMANDS),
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
        executors.extend(["gemini", "claude"])
        caps["agy_path"] = agy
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


class LocalTaskExecutor:
    """Executes outbound tasks using local zero-extra-cost CLIs/loopback Ollama."""

    def __init__(self, *, repo_root=REPO_ROOT, loopback_opener=None, runner=subprocess.run):
        self.repo_root = Path(repo_root)
        self.loopback_opener = loopback_opener or build_opener(ProxyHandler({}))
        self.runner = runner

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

        executors, caps = detect_executors(loopback_opener=self.loopback_opener)
        selected = agent
        if agent == "auto":
            selected = self._choose_auto_executor(prompt, executors)

        if selected == "system_info":
            return self._run_system_info(task_id, executors, caps)
        if selected == "repo_readonly":
            return self._run_repo_readonly(task_id, prompt, cwd, timeout_s)
        if selected == "ollama":
            return self._run_ollama(task_id, prompt, caps.get("ollama_models") or [], timeout_s)
        if selected == "codex":
            return self._run_codex(task_id, prompt, caps.get("codex_path"), cwd, timeout_s)
        if selected in ("gemini", "claude"):
            return self._run_agy(task_id, selected, prompt, caps.get("agy_path"), cwd, timeout_s)

        return {
            "status": "failed",
            "executor_used": selected,
            "exit_code": 1,
            "output": "",
            "stderr": "",
            "error": f"unsupported_executor: {selected}",
            "result_sha256": _sha256_result(task_id, "failed", ""),
        }

    def _choose_auto_executor(self, prompt: str, executors: list) -> str:
        low = prompt.lower().strip()
        if low in REPO_READONLY_COMMANDS:
            return "repo_readonly"
        if any(k in low for k in ("diagn", "heartbeat", "status", "estado", "cli", "ping", "version")):
            return "system_info"
        for preferred in ("ollama", "claude", "codex", "gemini"):
            if preferred in executors:
                return preferred
        return "system_info"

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
        preferred = ("qwen2.5:1.5b", "qwen2.5:0.5b", "llama3.2:1b")
        model = next((m for m in preferred if m in models), None)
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
            proc = self.runner(
                [codex_path, "exec", "-s", "read-only", "--ephemeral", "-"],
                input=prompt,
                cwd=str(cwd),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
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
            proc = self.runner(
                cmd,
                cwd=str(cwd),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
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
        self._last_activity_ts = 0.0
        self._last_loop_ts = time.time()
        self._consecutive_failures = 0
        self._stop_requested = False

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

    def send_heartbeat(self, status="idle"):
        executors, caps = detect_executors(loopback_opener=self.executor.loopback_opener)
        return self._post_json(
            "/api/worker/heartbeat",
            {
                "worker_id": self.worker_id,
                "host": caps["host"],
                "status": status,
                "executors": executors,
                "capabilities": caps,
            },
        )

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

        ka_thread = threading.Thread(target=keepalive_loop, name=f"ka-{task_id}", daemon=True)
        ka_thread.start()
        try:
            return self.executor.execute(task)
        finally:
            done.set()
            ka_thread.join(timeout=1.0)

    def run_once(self) -> dict:
        self._last_loop_ts = time.time()
        executors, caps = detect_executors(loopback_opener=self.executor.loopback_opener)
        poll_res = self._post_json(
            "/api/worker/poll",
            {
                "worker_id": self.worker_id,
                "host": caps["host"],
                "executors": executors,
                "capabilities": caps,
            },
        )
        if self._consecutive_failures > 0:
            logging.info("Worker connection recovered after %d failed poll(s)", self._consecutive_failures)
        self._consecutive_failures = 0
        self._last_loop_ts = time.time()
        task = poll_res.get("task")
        if not task:
            return {"polled": True, "task_id": None}

        self._last_activity_ts = time.time()
        logging.info("Claimed task %s (agent=%s)", task.get("task_id"), task.get("agent"))
        outcome = self._run_with_keepalive(task)
        report = {
            "worker_id": self.worker_id,
            "task_id": task.get("task_id"),
            "lease_id": task.get("lease_id"),
            **outcome,
        }
        ack = self._post_json("/api/worker/result", report, timeout=20.0)
        self._last_activity_ts = time.time()
        self._last_loop_ts = time.time()
        logging.info(
            "Reported task %s status=%s sha256=%s",
            task.get("task_id"),
            outcome.get("status"),
            outcome.get("result_sha256"),
        )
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

    def run_forever(self):
        self._last_loop_ts = time.time()
        try:
            self.send_heartbeat("starting")
        except Exception as exc:
            logging.warning("Initial heartbeat failed (will retry): %s", exc)

        def watchdog_loop():
            while not self._stop_requested:
                time.sleep(min(30.0, max(5.0, self.watchdog_timeout / 6.0)))
                if self._stop_requested:
                    return
                if not self.check_watchdog():
                    logging.error(
                        "Watchdog stall detected (%.1fs without loop progress); triggering process restart",
                        time.time() - self._last_loop_ts,
                    )
                    self._stop_requested = True
                    os._exit(1)

        threading.Thread(target=watchdog_loop, name="worker-watchdog", daemon=True).start()

        while not self._stop_requested:
            self._last_loop_ts = time.time()
            try:
                res = self.run_once()
                if res.get("task_id"):
                    continue
            except (HTTPError, URLError, OSError, ValueError) as exc:
                self._consecutive_failures += 1
                logging.warning("Worker poll/exec error (#%d): %s", self._consecutive_failures, exc)
            except Exception as exc:
                self._consecutive_failures += 1
                logging.exception("Unexpected worker error (#%d): %s", self._consecutive_failures, exc)
            sleep_for = self.next_sleep_seconds()
            deadline = time.time() + sleep_for
            while not self._stop_requested and time.time() < deadline:
                self._last_loop_ts = time.time()
                time.sleep(min(0.5, max(0.0, deadline - time.time())))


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
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args(argv)

    _configure_logging(Path(args.log_file) if args.log_file else None, args.verbose)
    cfg = resolve_config(env_file=args.env_file)
    if not cfg["cloud_url"] or not cfg["worker_token"]:
        logging.error("Missing JARVIS_CLOUD_URL or JARVIS_WORKER_TOKEN")
        return 2

    client = OutboundWorkerClient(
        cfg["cloud_url"],
        cfg["worker_token"],
        worker_id=cfg["worker_id"],
        idle_interval=args.idle_interval,
        burst_interval=args.burst_interval,
    )
    signal.signal(signal.SIGINT, client.stop)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, client.stop)

    if args.heartbeat_only:
        res = client.send_heartbeat("idle")
        print(json.dumps(res, ensure_ascii=False))
        return 0
    if args.once:
        res = client.run_once()
        print(json.dumps(res, ensure_ascii=False))
        return 0

    logging.info("Starting outbound worker %s -> %s", cfg["worker_id"], cfg["cloud_url"])
    client.run_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
