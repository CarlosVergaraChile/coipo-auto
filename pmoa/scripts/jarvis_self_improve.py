"""Autonomous Gemini self-improvement engine for JARVIS v0.2 (non-Codex)."""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from pmoa import jarvis_gemini

SAFE_FILES = (
    "jarvis/index.html",
    "jarvis/styles.css",
    "jarvis/app.js",
    "pmoa/jarvis_server.py",
    "pmoa/jarvis_gemini.py",
    "pmoa/jarvis_github.py",
    "pmoa/tests/test_jarvis_static.py",
    "pmoa/tests/test_jarvis_server.py",
)
MAX_CONTEXT_BYTES = 80_000
MAX_OUTPUT_BYTES = 160_000

CHANGE_SCHEMA = {
    "type": "OBJECT",
    "required": ["summary", "files"],
    "properties": {
        "summary": {"type": "STRING"},
        "files": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "required": ["path", "content"],
                "properties": {
                    "path": {"type": "STRING"},
                    "content": {"type": "STRING"},
                },
            },
        },
    },
}


def safe_target(workspace: Path, relative: str) -> Path:
    if relative not in SAFE_FILES:
        raise ValueError(f"out_of_scope_path: {relative}")
    base = workspace.resolve()
    target = (base / relative).resolve()
    if not target.is_relative_to(base):
        raise ValueError(f"unsafe_path_traversal: {relative}")
    if target.is_symlink() or (target.exists() and not target.is_file()):
        raise ValueError(f"invalid_target_type: {relative}")
    return target


def infer_target_files(request_text: str):
    mentioned = [f for f in SAFE_FILES if f in request_text]
    if mentioned:
        if "pmoa/tests/test_jarvis_server.py" not in mentioned and any(
            f.startswith("pmoa/jarvis_") for f in mentioned
        ):
            mentioned.append("pmoa/tests/test_jarvis_server.py")
        return mentioned
    return [
        "jarvis/app.js",
        "pmoa/jarvis_server.py",
        "pmoa/jarvis_github.py",
        "pmoa/tests/test_jarvis_server.py",
    ]


def collect_context(workspace: Path, target_files=None) -> dict:
    chosen = [f for f in (target_files or SAFE_FILES) if f in SAFE_FILES]
    if not chosen:
        chosen = list(SAFE_FILES)
    snapshot = {}
    total = 0
    for rel in chosen:
        path = safe_target(workspace, rel)
        if path.exists():
            text = path.read_text(encoding="utf-8")
            size = len(text.encode("utf-8"))
            if total + size <= MAX_CONTEXT_BYTES:
                snapshot[rel] = text
                total += size
    return snapshot


def apply_improvement(
    workspace: Path,
    request_text: str,
    *,
    env=None,
    target_files=None,
    ask_json_fn=None,
):
    if not isinstance(request_text, str) or not request_text.strip():
        raise ValueError("empty_improvement_request")
    ask_json_fn = ask_json_fn or jarvis_gemini.ask_json
    selected = target_files or infer_target_files(request_text)
    snapshot = collect_context(workspace, target_files=selected)
    prompt = json.dumps(
        {
            "request": request_text.strip(),
            "allowed_files": list(SAFE_FILES),
            "current_files": snapshot,
            "constraints": [
                "No tocar HealthEye ni archivos fuera de allowed_files.",
                "Preservar las 4 secciones de jarvis/index.html, CSP, autocomplete=off, type=button, y cero localStorage/sessionStorage.",
                "Preservar los 3 enlaces estáticos exactos de jarvis/index.html requeridos por test_jarvis_static.py.",
                "Incluye en files ÚNICAMENTE los archivos que realmente modificaste (no devuelvas archivos sin cambios).",
                "Devolver contenido UTF-8 completo para cada archivo modificado.",
            ],
        },
        ensure_ascii=False,
    )
    result = ask_json_fn(
        prompt,
        CHANGE_SCHEMA,
        env=env,
        system_instruction=(
            "Eres el ingeniero autónomo de JARVIS v0.2. Implementa mejoras acotadas, limpias y verificables "
            "devolviendo JSON válido con summary y únicamente los archivos modificados."
        ),
        max_output_tokens=32768,
    )
    entries = result.get("files")
    if not isinstance(entries, list) or not entries:
        raise ValueError("gemini_empty_file_list")

    changes = {}
    total_out = 0
    for item in entries:
        if not isinstance(item, dict):
            raise ValueError("gemini_invalid_file_entry")
        rel = item.get("path")
        content = item.get("content")
        if (
            not isinstance(rel, str)
            or not isinstance(content, str)
            or not content.strip()
            or "\0" in content
            or rel in changes
        ):
            raise ValueError(f"gemini_invalid_output: {rel}")
        safe_target(workspace, rel)
        total_out += len(content.encode("utf-8"))
        if total_out > MAX_OUTPUT_BYTES:
            raise ValueError("gemini_output_limit_exceeded")
        changes[rel] = content

    for rel, content in changes.items():
        path = safe_target(workspace, rel)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    return {
        "summary": str(result.get("summary") or "Mejora aplicada por Gemini").strip(),
        "changed_files": sorted(changes.keys()),
    }


def run_verification(workspace: Path) -> None:
    subprocess.run(["node", "--check", "jarvis/app.js"], cwd=workspace, check=True, capture_output=True, text=True)
    subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", "pmoa/tests", "-v"],
        cwd=workspace,
        check=True,
        capture_output=True,
        text=True,
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description="Apply a Gemini self-improvement to JARVIS v0.2.")
    parser.add_argument("--request", help="Improvement request text")
    parser.add_argument("--request-env", default="IMPROVE_REQUEST", help="Env var holding request text")
    parser.add_argument("--workspace", default=".", help="Repository root")
    parser.add_argument("--skip-verify", action="store_true", help="Skip unit/syntax checks")
    parser.add_argument("--output-file", help="Optional path to write JSON outcome")
    args = parser.parse_args(argv)

    request_text = args.request or os.environ.get(args.request_env, "")
    workspace = Path(args.workspace).resolve()
    outcome = apply_improvement(workspace, request_text)
    if not args.skip_verify:
        try:
            run_verification(workspace)
        except subprocess.CalledProcessError as exc:
            err_tail = ((exc.stdout or "") + "\n" + (exc.stderr or ""))[-3000:]
            retry_req = (
                request_text
                + "\n\nLa verificación anterior falló con este error; corrige los archivos modificados:\n"
                + err_tail
            )
            outcome = apply_improvement(
                workspace,
                retry_req,
                target_files=outcome["changed_files"] or None,
            )
            run_verification(workspace)
    payload = json.dumps(outcome, ensure_ascii=False)
    if args.output_file:
        Path(args.output_file).write_text(payload, encoding="utf-8")
    print(payload)


if __name__ == "__main__":
    main()
