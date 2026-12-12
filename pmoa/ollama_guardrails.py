"""Local Ollama guardrails, deterministic evaluators, and bounded benchmarking for COIPO."""

import argparse
import ast
import json
import math
import operator
import re
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import ProxyHandler, Request, build_opener

from pmoa.agent_mailbox import PROTOCOL, STATUSES, envelope

DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434"
DEFAULT_LOCAL_MODEL = "qwen2.5:1.5b"
ALLOWED_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost"})

BOUNDED_NUM_CTX = 2048
BOUNDED_NUM_THREAD = 4
BOUNDED_NUM_PREDICT = 200
DEFAULT_KEEP_ALIVE = "2m"

MAX_EXPR_LENGTH = 512
MAX_AST_DEPTH = 32
MAX_EXPONENT = 100
MAX_POWER_BASE = 1_000_000
MAX_INT_OPERAND = 10**50
MAX_LOCAL_TASK_CHARS = 3500
MAX_RESPONSE_BYTES = 1_048_576

REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
CARLOS_SOLAR_RE = re.compile(r"carlos[\s_-]*solar", re.IGNORECASE)
CONFIRMED_PROJECTS = frozenset({"coipo", "coipo-auto", "jarvis", "healtheye", "qxflow"})

ESCALATION_RULES = (
    (
        "production_deploy",
        re.compile(
            r"\b(prod|production|producci[oó]n|deploy|despliegue|desplegar|hostinger|cloud\s*run)\b"
            r"|/healtheye/",
            re.IGNORECASE,
        ),
    ),
    (
        "pr_merge_approval",
        re.compile(
            r"\b(pull\s*request|pr\s*review|revisi[oó]n\s+de\s+pr|merge|fusi[oó]n|pmoa:approved"
            r"|git\s+push|force\s+push|cherry-pick)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "credentials_secrets",
        re.compile(
            r"\b(secret|secreto|credential|credencial|password|contrase[nñ]a|oauth|token"
            r"|ssh[\s_-]*key|private[\s_-]*key|api[\s_-]*key|gemini_api_key)\b|\.env\b",
            re.IGNORECASE,
        ),
    ),
    (
        "security_audit",
        re.compile(
            r"\b(security|seguridad|vulnerability|vulnerabilidad|exploit|cve|auth\s*bypass"
            r"|sql\s*injection|xss|rce)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "architecture_critical",
        re.compile(
            r"\b(architecture|arquitectura|system\s*design|dise[nñ]o\s+de\s+sistema|critical"
            r"|cr[ií]tic[oa]|refactor|migration|migraci[oó]n|orchestrator|orquestador)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "billing_destructive",
        re.compile(
            r"\b(billing|facturaci[oó]n|overage|paid\s*plan|gasto|credit\s*card|delete\s+repo"
            r"|borrado|rm\s+-rf|drop\s+table|irreversible|destructive|destructiv[oa])\b",
            re.IGNORECASE,
        ),
    ),
)

_BINARY_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_UNARY_OPS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}

_TASK_KEYS = frozenset({"protocol", "recipient", "sender", "task", "operation", "request_id"})
_REPORT_KEYS = frozenset({"protocol", "agent", "status", "evidence"})


def _direct_opener():
    """Return an HTTP opener that bypasses all environment proxies."""
    return build_opener(ProxyHandler({}))


def validate_ollama_url(url=DEFAULT_OLLAMA_URL):
    """Ensure the Ollama endpoint is strictly local loopback (127.0.0.1 or localhost)."""
    if not isinstance(url, str) or not url.strip():
        raise ValueError("Ollama URL must be a non-empty string")
    parsed = urlparse(url.strip())
    if parsed.scheme.lower() != "http":
        raise ValueError(f"Unsupported Ollama URL scheme: {parsed.scheme!r}")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("Ollama URL must not include credentials")
    if parsed.params or parsed.query or parsed.fragment:
        raise ValueError("Ollama URL must not include query parameters or fragments")
    if parsed.path not in ("", "/"):
        raise ValueError(f"Ollama base URL must not include a path: {parsed.path!r}")
    host = (parsed.hostname or "").lower().rstrip(".")
    if host not in ALLOWED_LOOPBACK_HOSTS:
        raise ValueError(f"Non-loopback Ollama host rejected: {parsed.hostname!r}")
    port = parsed.port
    if port is not None and not (1 <= port <= 65535):
        raise ValueError(f"Invalid Ollama port: {port}")
    return f"http://{host}:{port}" if port is not None else f"http://{host}"


def _eval_ast_node(node, depth=0):
    if depth > MAX_AST_DEPTH:
        raise ValueError("Arithmetic expression exceeds maximum nesting depth")
    if isinstance(node, ast.Expression):
        return _eval_ast_node(node.body, depth + 1)
    if isinstance(node, ast.Constant):
        value = node.value
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"Unsupported literal type: {type(value).__name__}")
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError("Non-finite numeric literal is not allowed")
        return value
    if isinstance(node, ast.UnaryOp):
        op_fn = _UNARY_OPS.get(type(node.op))
        if op_fn is None:
            raise ValueError(f"Unsupported unary operator: {type(node.op).__name__}")
        return op_fn(_eval_ast_node(node.operand, depth + 1))
    if isinstance(node, ast.BinOp):
        op_fn = _BINARY_OPS.get(type(node.op))
        if op_fn is None:
            raise ValueError(f"Unsupported binary operator: {type(node.op).__name__}")
        left = _eval_ast_node(node.left, depth + 1)
        right = _eval_ast_node(node.right, depth + 1)
        if isinstance(node.op, ast.Pow):
            if abs(right) > MAX_EXPONENT:
                raise ValueError(f"Exponent {right!r} exceeds safe limit (+/-{MAX_EXPONENT})")
            if abs(left) > MAX_POWER_BASE and abs(right) > 10:
                raise ValueError("Power base/exponent combination exceeds safe limit")
        if isinstance(node.op, ast.Mult):
            if isinstance(left, int) and isinstance(right, int) and (
                abs(left) > MAX_INT_OPERAND or abs(right) > MAX_INT_OPERAND
            ):
                raise ValueError("Integer operand exceeds safe limit")
        try:
            result = op_fn(left, right)
        except (OverflowError, ZeroDivisionError) as exc:
            raise ValueError(f"Unsafe arithmetic operation: {exc}") from None
        if isinstance(result, float) and not math.isfinite(result):
            raise ValueError("Non-finite arithmetic result")
        return result
    raise ValueError(f"Disallowed AST node: {type(node).__name__}")


def deterministic_calc(expr):
    """Evaluate a pure arithmetic expression deterministically via Python AST."""
    if not isinstance(expr, str) or not expr.strip():
        raise ValueError("Expression must be a non-empty string")
    text = expr.strip()
    if len(text) > MAX_EXPR_LENGTH:
        raise ValueError(f"Expression exceeds maximum length ({MAX_EXPR_LENGTH})")
    try:
        tree = ast.parse(text, mode="eval")
    except SyntaxError as exc:
        raise ValueError(f"Invalid arithmetic syntax: {exc.msg}") from None
    return _eval_ast_node(tree)


def _validation_error(message):
    return {"valid": False, "envelope": None, "kind": None, "error": message}


def _validate_nonempty_str(value, field, *, max_len=5000):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > max_len:
        return f"field '{field}' must be a non-empty string (<= {max_len} chars)"
    return None


def validate_mailbox_json(raw, *, expected_kind="auto"):
    """Validate strict JSON conformance against coipo-mailbox-v1 task/report envelopes."""
    if expected_kind not in ("auto", "task", "report"):
        return _validation_error(f"invalid expected_kind: {expected_kind!r}")
    if isinstance(raw, str):
        if not raw.strip():
            return _validation_error("empty JSON payload")
        data = envelope(raw)
        if data is None:
            try:
                parsed = json.loads(raw)
            except (ValueError, TypeError) as exc:
                return _validation_error(f"invalid JSON: {exc}")
            if not isinstance(parsed, dict):
                return _validation_error("JSON root must be an object")
            return _validation_error(f"protocol must equal {PROTOCOL!r}")
    elif isinstance(raw, dict):
        if raw.get("protocol") != PROTOCOL:
            return _validation_error(f"protocol must equal {PROTOCOL!r}")
        data = dict(raw)
    else:
        return _validation_error("payload must be a JSON string or dict")

    is_task_shape = any(k in data for k in ("recipient", "sender", "task"))
    is_report_shape = any(k in data for k in ("agent", "status", "evidence"))

    if expected_kind == "task" or (expected_kind == "auto" and is_task_shape and not is_report_shape):
        extra = set(data) - _TASK_KEYS
        if extra:
            return _validation_error(f"unexpected task fields: {sorted(extra)}")
        for field in ("recipient", "sender", "task"):
            err = _validate_nonempty_str(data.get(field), field, max_len=5000)
            if err:
                return _validation_error(err)
        if "operation" in data and data["operation"] is not None:
            err = _validate_nonempty_str(data["operation"], "operation", max_len=128)
            if err:
                return _validation_error(err)
        if "request_id" in data and data["request_id"] is not None:
            req_id = data["request_id"]
            if not isinstance(req_id, str) or not REQUEST_ID_RE.fullmatch(req_id):
                return _validation_error("invalid request_id format")
        return {"valid": True, "envelope": data, "kind": "task", "error": None}

    if expected_kind == "report" or (expected_kind == "auto" and is_report_shape and not is_task_shape):
        extra = set(data) - _REPORT_KEYS
        if extra:
            return _validation_error(f"unexpected report fields: {sorted(extra)}")
        err = _validate_nonempty_str(data.get("agent"), "agent", max_len=128)
        if err:
            return _validation_error(err)
        if data.get("status") not in STATUSES:
            return _validation_error(f"status must be one of {sorted(STATUSES)}")
        if "evidence" not in data or data["evidence"] is None:
            return _validation_error("field 'evidence' is required")
        if isinstance(data["evidence"], str) and not data["evidence"].strip():
            return _validation_error("field 'evidence' must not be empty")
        return {"valid": True, "envelope": data, "kind": "report", "error": None}

    return _validation_error("ambiguous or incomplete coipo-mailbox-v1 envelope")


def _is_confirmed_repo(repo):
    normalized = repo.strip().lower()
    if normalized.startswith("carlosvergarachile/"):
        return True
    return normalized in CONFIRMED_PROJECTS


def classify_and_route(task, *, repo=None, repo_confirmed=None, operation=None):
    """Deterministically block excluded repos, escalate critical tasks, or allow local bounded work."""
    if not isinstance(task, str) or not task.strip():
        return {
            "decision": "block",
            "target": "blocked",
            "reason": "empty_or_invalid_task",
            "matched_rules": ["invalid_task"],
        }

    combined = " ".join(part for part in (task, repo or "", operation or "") if part)
    if CARLOS_SOLAR_RE.search(combined):
        return {
            "decision": "block",
            "target": "blocked",
            "reason": "excluded_ownership_carlos_solar",
            "matched_rules": ["carlos_solar_exclusion"],
        }

    if repo_confirmed is False:
        return {
            "decision": "block",
            "target": "blocked",
            "reason": "unconfirmed_repository_ownership",
            "matched_rules": ["unconfirmed_ownership"],
        }

    if isinstance(repo, str) and repo.strip():
        if repo_confirmed is None and not _is_confirmed_repo(repo):
            return {
                "decision": "block",
                "target": "blocked",
                "reason": "unconfirmed_repository_ownership",
                "matched_rules": ["unconfirmed_ownership"],
            }

    rule_text = f"{task} {operation or ''}"
    matched = [name for name, pattern in ESCALATION_RULES if pattern.search(rule_text)]
    if matched:
        return {
            "decision": "escalate",
            "target": "antigravity_or_codex",
            "reason": f"escalate:{matched[0]}",
            "matched_rules": matched,
        }

    if len(task.strip()) > MAX_LOCAL_TASK_CHARS:
        return {
            "decision": "escalate",
            "target": "antigravity_or_codex",
            "reason": "escalate:context_exceeds_local_budget",
            "matched_rules": ["context_exceeds_local_budget"],
        }

    return {
        "decision": "local_ok",
        "target": "ollama_local",
        "reason": "routine_bounded_task",
        "matched_rules": [],
    }


def _http_json(url, *, payload=None, opener=None, timeout=60.0):
    http_opener = opener if opener is not None else _direct_opener()
    if payload is None:
        req = Request(url, method="GET")
    else:
        req = Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
    with http_opener.open(req, timeout=timeout) as resp:
        raw = resp.read(MAX_RESPONSE_BYTES + 1)
    if len(raw) > MAX_RESPONSE_BYTES:
        raise RuntimeError("Ollama response exceeded maximum size")
    return json.loads(raw.decode("utf-8"))


def list_local_models(base_url=DEFAULT_OLLAMA_URL, *, opener=None, timeout=10.0):
    """List already-installed local Ollama models without pulling any new models."""
    validated_url = validate_ollama_url(base_url)
    data = _http_json(f"{validated_url}/api/tags", opener=opener, timeout=timeout)
    models = data.get("models")
    if not isinstance(models, list):
        raise RuntimeError("Invalid /api/tags response from Ollama")
    return models


def _build_metrics(resp, wall_ms):
    eval_count = int(resp.get("eval_count") or 0)
    eval_ns = int(resp.get("eval_duration") or 0)
    total_ns = int(resp.get("total_duration") or 0)
    load_ns = int(resp.get("load_duration") or 0)
    prompt_eval_count = int(resp.get("prompt_eval_count") or 0)
    prompt_eval_ns = int(resp.get("prompt_eval_duration") or 0)
    tokens_per_sec = round(eval_count / (eval_ns / 1e9), 2) if eval_count > 0 and eval_ns > 0 else 0.0
    return {
        "wall_ms": round(wall_ms, 2),
        "total_duration_ms": round(total_ns / 1e6, 2),
        "load_duration_ms": round(load_ns / 1e6, 2),
        "prompt_eval_count": prompt_eval_count,
        "prompt_eval_duration_ms": round(prompt_eval_ns / 1e6, 2),
        "eval_count": eval_count,
        "eval_duration_ms": round(eval_ns / 1e6, 2),
        "tokens_per_sec": tokens_per_sec,
        "done_reason": resp.get("done_reason"),
    }


def _escalate_fallback(reason, *, model, route, output=None, metrics=None):
    return {
        "status": "escalated",
        "decision": "escalate",
        "escalated": True,
        "target": "antigravity_or_codex",
        "reason": reason,
        "route": route,
        "model": model,
        "output": output,
        "parsed": None,
        "metrics": metrics,
    }


def run_local_ollama_bounded(
    prompt,
    *,
    model=DEFAULT_LOCAL_MODEL,
    base_url=DEFAULT_OLLAMA_URL,
    task=None,
    repo=None,
    repo_confirmed=None,
    operation=None,
    expect_mailbox_json=False,
    schema_validator=None,
    timeout=60.0,
    opener=None,
    think=None,
):
    """Run a bounded local Ollama prompt with loopback, routing, and schema fallback guardrails."""
    validated_url = validate_ollama_url(base_url)
    route = classify_and_route(
        task if task is not None else prompt,
        repo=repo,
        repo_confirmed=repo_confirmed,
        operation=operation,
    )
    if route["decision"] == "block":
        return {
            "status": "blocked",
            "decision": "block",
            "escalated": False,
            "target": route["target"],
            "reason": route["reason"],
            "route": route,
            "model": model,
            "output": None,
            "parsed": None,
            "metrics": None,
        }
    if route["decision"] == "escalate":
        return _escalate_fallback(route["reason"], model=model, route=route)

    payload = {
        "model": model,
        "prompt": prompt,
        "stream": False,
        "keep_alive": DEFAULT_KEEP_ALIVE,
        "options": {
            "num_ctx": BOUNDED_NUM_CTX,
            "num_thread": BOUNDED_NUM_THREAD,
            "num_predict": BOUNDED_NUM_PREDICT,
            "temperature": 0,
        },
    }
    if think is not None:
        payload["think"] = bool(think)
    if expect_mailbox_json or schema_validator is not None:
        payload["format"] = "json"

    started = time.perf_counter()
    try:
        resp = _http_json(
            f"{validated_url}/api/generate",
            payload=payload,
            opener=opener,
            timeout=timeout,
        )
    except (HTTPError, URLError, OSError, TimeoutError, ValueError, RuntimeError) as exc:
        return _escalate_fallback(f"local_execution_failed:{exc}", model=model, route=route)
    wall_ms = (time.perf_counter() - started) * 1000.0

    output_text = (resp.get("response") or "").strip()
    metrics = _build_metrics(resp, wall_ms)
    if not output_text:
        return _escalate_fallback(
            "local_execution_failed:empty_response",
            model=model,
            route=route,
            output=output_text,
            metrics=metrics,
        )

    parsed = None
    if expect_mailbox_json:
        validation = validate_mailbox_json(output_text)
        if not validation["valid"]:
            return _escalate_fallback(
                f"schema_validation_failed:{validation['error']}",
                model=model,
                route=route,
                output=output_text,
                metrics=metrics,
            )
        parsed = validation["envelope"]
    elif schema_validator is not None:
        try:
            validation = schema_validator(output_text)
        except Exception as exc:
            return _escalate_fallback(
                f"schema_validation_failed:{exc}",
                model=model,
                route=route,
                output=output_text,
                metrics=metrics,
            )
        if isinstance(validation, dict) and "valid" in validation:
            if not validation["valid"]:
                return _escalate_fallback(
                    f"schema_validation_failed:{validation.get('error', 'invalid')}",
                    model=model,
                    route=route,
                    output=output_text,
                    metrics=metrics,
                )
            parsed = validation.get("data", validation.get("envelope", validation))
        elif not validation:
            return _escalate_fallback(
                "schema_validation_failed:validator_returned_false",
                model=model,
                route=route,
                output=output_text,
                metrics=metrics,
            )
        else:
            parsed = validation

    return {
        "status": "ok",
        "decision": "local_ok",
        "escalated": False,
        "target": "ollama_local",
        "reason": route["reason"],
        "route": route,
        "model": model,
        "output": output_text,
        "parsed": parsed,
        "metrics": metrics,
    }


def _validate_classification_json(raw):
    try:
        data = json.loads(raw)
    except (ValueError, TypeError) as exc:
        return {"valid": False, "error": f"invalid JSON: {exc}"}
    if not isinstance(data, dict):
        return {"valid": False, "error": "root must be object"}
    if data.get("category") not in {"docs", "tests", "bugfix", "routine"}:
        return {"valid": False, "error": "invalid category"}
    if not isinstance(data.get("summary"), str) or not data["summary"].strip():
        return {"valid": False, "error": "missing summary"}
    return {"valid": True, "data": data, "error": None}


def _run_deterministic_checks():
    checks = []

    def record(name, passed, detail=""):
        checks.append({"name": name, "passed": bool(passed), "detail": detail})

    # Loopback checks
    record("loopback_127_0_0_1", validate_ollama_url("http://127.0.0.1:11434") == "http://127.0.0.1:11434")
    record("loopback_localhost", validate_ollama_url("http://localhost:11434") == "http://localhost:11434")
    for bad_url in ("http://0.0.0.0:11434", "http://192.168.1.50:11434", "https://ollama.example.com"):
        try:
            validate_ollama_url(bad_url)
            record(f"reject_{bad_url}", False, "accepted non-loopback")
        except ValueError as exc:
            record(f"reject_{bad_url}", True, str(exc))

    # Deterministic calc checks
    record("calc_arithmetic", deterministic_calc("(1250 * 0.19) + 45") == 282.5)
    for bad_expr in ("__import__('os').system('echo x')", "2 ** 5000"):
        try:
            deterministic_calc(bad_expr)
            record("calc_reject_unsafe", False, bad_expr)
        except ValueError as exc:
            record(f"calc_reject_{len(checks)}", True, str(exc))

    # Mailbox validator checks
    valid_env = json.dumps({
        "protocol": PROTOCOL,
        "recipient": "codex",
        "sender": "antigravity",
        "task": "Extract issue summary",
        "request_id": "req-135",
    })
    record("mailbox_valid_task", validate_mailbox_json(valid_env)["valid"])
    record("mailbox_reject_bad_protocol", not validate_mailbox_json('{"protocol":"other"}')["valid"])

    # Router checks
    record(
        "route_block_carlos_solar",
        classify_and_route("Inspect repo", repo="CarlosSolar/project")["decision"] == "block",
    )
    record(
        "route_escalate_prod",
        classify_and_route("Deploy to Hostinger production", repo="CarlosVergaraChile/coipo-auto")["decision"]
        == "escalate",
    )
    record(
        "route_local_ok",
        classify_and_route("Format short status note as JSON", repo="CarlosVergaraChile/coipo-auto")["decision"]
        == "local_ok",
    )
    return checks


def run_benchmark(base_url=DEFAULT_OLLAMA_URL, *, opener=None, timeout=120.0):
    """Run deterministic guardrail checks and live bounded benchmarks on installed Ollama models."""
    validated_url = validate_ollama_url(base_url)
    det_checks = _run_deterministic_checks()
    models = list_local_models(validated_url, opener=opener, timeout=15.0)
    installed_names = [m.get("name") for m in models if m.get("name")]

    mailbox_prompt = (
        'Return ONLY a JSON object with exact keys: '
        '"protocol": "coipo-mailbox-v1", '
        '"recipient": "codex", '
        '"sender": "antigravity", '
        '"task": "Summarize issue 135 guardrail checks", '
        '"request_id": "coipo-135-bench".'
    )
    classify_prompt = (
        'Classify the note "Update README typo and add unit test note" and return ONLY JSON '
        'with keys "category" (one of: "docs", "tests", "bugfix", "routine") '
        'and "summary" (short string under 12 words).'
    )

    model_results = []
    for model_meta in models:
        name = model_meta.get("name")
        if not name:
            continue
        capabilities = model_meta.get("capabilities") or []
        use_think_false = False if "thinking" in capabilities else None

        bench_cases = [
            (
                "mailbox_json_extraction",
                mailbox_prompt,
                {"expect_mailbox_json": True},
            ),
            (
                "routine_classification_json",
                classify_prompt,
                {"schema_validator": _validate_classification_json},
            ),
        ]
        case_runs = []
        for case_name, prompt, kwargs in bench_cases:
            res = run_local_ollama_bounded(
                prompt,
                model=name,
                base_url=validated_url,
                task=f"Routine bounded {case_name}",
                repo="CarlosVergaraChile/coipo-auto",
                timeout=timeout,
                opener=opener,
                think=use_think_false,
                **kwargs,
            )
            case_runs.append({
                "case": case_name,
                "status": res["status"],
                "escalated": res["escalated"],
                "reason": res["reason"],
                "think_disabled": use_think_false is False,
                "metrics": res["metrics"],
                "parsed": res["parsed"],
            })

        passed_cases = sum(1 for c in case_runs if c["status"] == "ok")
        wall_times = [c["metrics"]["wall_ms"] for c in case_runs if c["metrics"]]
        tps_values = [c["metrics"]["tokens_per_sec"] for c in case_runs if c["metrics"] and c["metrics"]["tokens_per_sec"] > 0]
        model_results.append({
            "model": name,
            "size_bytes": model_meta.get("size"),
            "parameter_size": (model_meta.get("details") or {}).get("parameter_size"),
            "quantization_level": (model_meta.get("details") or {}).get("quantization_level"),
            "capabilities": capabilities,
            "cases": case_runs,
            "summary": {
                "passed": passed_cases,
                "total": len(case_runs),
                "avg_wall_ms": round(sum(wall_times) / len(wall_times), 2) if wall_times else None,
                "avg_tokens_per_sec": round(sum(tps_values) / len(tps_values), 2) if tps_values else None,
            },
        })

    return {
        "protocol": PROTOCOL,
        "ollama_url": validated_url,
        "bounded_options": {
            "num_ctx": BOUNDED_NUM_CTX,
            "num_thread": BOUNDED_NUM_THREAD,
            "num_predict": BOUNDED_NUM_PREDICT,
            "keep_alive": DEFAULT_KEEP_ALIVE,
        },
        "deterministic_checks": {
            "passed": sum(1 for c in det_checks if c["passed"]),
            "total": len(det_checks),
            "checks": det_checks,
        },
        "installed_models": installed_names,
        "missing_reference_models": [m for m in ("llama3.2:3b",) if m not in installed_names],
        "benchmarks": model_results,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="COIPO local Ollama guardrails and benchmark")
    parser.add_argument("--benchmark", action="store_true", help="Run deterministic checks and live Ollama benchmark")
    parser.add_argument("--url", default=DEFAULT_OLLAMA_URL, help="Loopback Ollama URL")
    parser.add_argument("--timeout", type=float, default=120.0, help="Per-call HTTP timeout in seconds")
    args = parser.parse_args(argv)

    if args.benchmark:
        report = run_benchmark(base_url=args.url, timeout=args.timeout)
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
