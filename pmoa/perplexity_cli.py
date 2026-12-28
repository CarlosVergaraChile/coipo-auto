"""Explicit temporary Computer CLI adapter; never use the Search/Sonar API."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path

AGENT = "perplexity_cli"
# 2027-01-03 04:59 in Santiago (UTC-03); do not start at/after cutoff.
PROMO_END = datetime(2027, 1, 3, 7, 59, tzinfo=timezone.utc)
ENABLE_ENV = "JARVIS_PERPLEXITY_CLI_ENABLED"


def promotion_open(now=None):
    return (now or datetime.now(timezone.utc)) < PROMO_END


def executable(env=None, now=None):
    env = os.environ if env is None else env
    if env.get(ENABLE_ENV) != "1" or not promotion_open(now):
        return None
    root = env.get("LOCALAPPDATA")
    if not root:
        return None
    path = Path(root) / "perplexity" / "cli" / "current" / "perplexity.exe"
    return str(path) if path.is_file() else None


def cli_timeout(outer_seconds, now=None):
    remaining = int((PROMO_END - (now or datetime.now(timezone.utc))).total_seconds())
    # Give the CLI time to request cancellation before the worker kills it.
    return min(int(outer_seconds) - 15, remaining - 30)


def command(path, seconds):
    return [path, "computer", "exec", "--device", "cloud", "--no-project", "--incognito",
            "--no-gpu", "--no-save-assets", "--on-interaction", "fail",
            "--json", "--usage", "--timeout", f"{seconds}s", "-"]


def instruction(prompt):
    return ("Use only public information or synthetic data. Do not access connected "
            "devices, private connectors, credentials or client data. Do not publish, "
            "send messages, purchase resources or change billing. Return the requested "
            "work in the answer. Stop if approval is needed.\n\n" + prompt)


def parse_events(raw):
    """Keep just final answer, completion status, session reference and usage."""
    answers = {}
    completed = False
    meta = {}
    for line in (raw or "").splitlines():
        try:
            event = json.loads(line)
        except (ValueError, TypeError):
            continue
        if not isinstance(event, dict):
            continue
        kind = event.get("type")
        if kind == "session.started":
            thread = event.get("thread_id")
            if isinstance(thread, str) and len(thread) <= 128:
                meta["thread_id"] = thread
        elif kind == "item.completed":
            item = event.get("item")
            if isinstance(item, dict) and item.get("kind") == "answer_markdown":
                answer = item.get("markdown")
                if isinstance(answer, str):
                    answers[str(item.get("id") or len(answers))] = answer
        elif kind == "turn.completed":
            completed = event.get("status") == "completed"
        elif kind in ("turn.failed", "turn.cancelled", "error", "turn.awaiting_reply"):
            completed = False
        elif kind == "turn.usage":
            for k in ("credits", "turn_credits", "estimated", "stable"):
                v = event.get(k)
                if v is None or isinstance(v, (int, float, bool)):
                    meta[k] = v
    return "\n\n".join(answers.values()).strip(), completed, meta
