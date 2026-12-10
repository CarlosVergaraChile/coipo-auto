"""Prepare an owner-authorized PMOA code change using Codex or Gemini."""

import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import tempfile

from pmoa.orchestrator import CARLOS, GITHUB, REPOSITORY, api_json, clean_scope, issue_scope_digest, load_interview
from pmoa.scripts.gemini_executor import apply_gemini


class Blocked(Exception):
    """A prerequisite failed or delivery requires intervention."""


REVISION = re.compile(r"[0-9a-f]{40}")
WORKER_ENV = (
    "PATH", "HOME", "CODEX_HOME", "LANG", "LC_ALL", "HTTPS_PROXY", "HTTP_PROXY",
    "NO_PROXY", "SSL_CERT_FILE", "SSL_CERT_DIR",
)
IMPLEMENTATION_INTENTS = {"design", "build", "fix", "test"}
REMOTE = f"https://github.com/{REPOSITORY}.git"


def command(args, cwd, *, env=None, timeout=60, input_text=None):
    return subprocess.run(
        args, cwd=cwd, env=env, input=input_text, stdin=(subprocess.DEVNULL
        if input_text is None else None), capture_output=True, text=True,
        timeout=timeout, check=True,
    ).stdout.strip()


def git(workspace, *args, worktree=None):
    options = ["git", "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false"]
    if worktree is not None:
        options.extend([f"--git-dir={workspace / '.git'}", f"--work-tree={worktree}"])
    return command(options + list(args), workspace)


def authorize(issue, env):
    _, state = load_interview(issue, env)
    permission = (state or {}).get("execution_authorization", {})
    if (state or {}).get("phase") != "execution_authorized":
        raise Blocked("Falta un recibo de autorización activo.")
    valid_actor = (str(permission.get("actor", "")).casefold(), permission.get("actor_id")) == CARLOS
    if not valid_actor or permission.get("issue") != issue or not permission.get("scope"):
        raise Blocked("Falta autorización persistente del titular para este issue.")
    if not {"repository_worktree", "tests", "review_handoff"}.issubset(
        permission.get("permitted_operations", ())
    ):
        raise Blocked("El recibo no autoriza los pasos del ejecutor.")
    if not IMPLEMENTATION_INTENTS.intersection(permission.get("intents", ())):
        raise Blocked("El encargo requiere otro ejecutor.")
    current = api_json(f"{GITHUB}/issues/{issue}", token=env["GITHUB_TOKEN"])
    if current.get("state") != "open" or "pull_request" in current:
        raise Blocked("Se requiere un issue de trabajo abierto.")
    if permission.get("issue_sha256") != issue_scope_digest(current):
        raise Blocked("El encargo cambió después de la autorización.")
    return permission


def approved_paths(values):
    result = set()
    for value in values:
        path = PurePosixPath(value)
        if (path.is_absolute() or path.as_posix() != value or not path.parts
                or not all(re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*", part)
                           and part not in {"AGENTS.md", "CODEOWNERS"} for part in path.parts)):
            raise Blocked("Indica rutas relativas específicas de código o documentación.")
        if path.suffix.lower() in {".pem", ".key", ".p12", ".pfx"}:
            raise Blocked("La ruta solicitada corresponde a credenciales.")
        result.add(value)
    return result


def save_state(directory, record):
    with tempfile.NamedTemporaryFile(mode="w", dir=directory, delete=False) as output:
        json.dump(record, output, indent=2)
        output.write("\n")
        output.flush()
        os.fsync(output.fileno())
    os.replace(output.name, directory / "state.json")


@contextmanager
def locked(directory):
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (directory / "lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Blocked("Ya existe una ejecución activa para este issue.") from None
        yield


def execute_codex(workspace, scope, issue, paths, env):
    worker_env = {key: env[key] for key in WORKER_ENV if key in env}
    login = subprocess.run(["codex", "login", "status"], cwd=workspace, env=worker_env,
                           capture_output=True, text=True, check=True, timeout=30)
    if "logged in using chatgpt" not in (login.stdout + login.stderr).lower():
        raise Blocked("Se requiere una sesión ChatGPT válida en Codex CLI.")
    prompt = (
        f"Implementa el encargo PMOA #{issue}. Archivos autorizados: {', '.join(sorted(paths))}.\n"
        "Sólo modifica esos archivos y prueba en este clon. Entrega los cambios sin commit. "
        "No despliegues, uses red ni accedas a credenciales o datos privados. "
        "La publicación y la revisión de la entrega se tramitan por separado.\n\n"
        + scope
    )
    raw = command([
        "codex", "exec", "--ignore-user-config", "--sandbox", "workspace-write",
        "-c", "sandbox_workspace_write.network_access=false",
        "-c", 'approval_policy="never"', "--ephemeral", "--json", "--color", "never", "-",
    ], workspace, env=worker_env, input_text=prompt, timeout=900)
    events = [json.loads(line) for line in raw.splitlines()]
    if not events or events[-1].get("type") != "turn.completed":
        raise Blocked("Codex no confirmó que terminó su turno.")
    return next((event["thread_id"] for event in events
                 if event.get("type") == "thread.started"), None)


def verify_and_commit(workspace, revision, paths, issue, *, worktree=None):
    if git(workspace, "rev-parse", "HEAD") != revision:
        raise Blocked("La revisión base no coincide.")
    git(workspace, "add", "--all", worktree=worktree)
    changed = set(filter(None, git(workspace, "diff", "--cached", "--name-only",
                                  "--no-renames").splitlines()))
    removed = git(workspace, "diff", "--cached", "--diff-filter=D", "--name-only", "--no-renames")
    if not changed or not changed <= paths or removed:
        raise Blocked("La entrega está vacía o modifica rutas fuera del alcance.")
    for path in changed:
        mode = git(workspace, "ls-files", "--stage", "--", path).split()[0]
        if mode not in {"100644", "100755"}:
            raise Blocked("La entrega contiene un objeto distinto de un archivo regular.")
    git(workspace, "diff", "--cached", "--check")
    git(workspace, "-c", "user.name=PMOA Codex", "-c", "user.email=pmoa@users.noreply.github.com",
        "-c", "commit.gpgsign=false", "commit", "-m", f"PMOA #{issue}: entrega para revisión")
    return git(workspace, "rev-parse", "HEAD")


def execute(repo, directory, issue, revision, paths, permission, env, *, retry=False, provider="codex", public_jarvis_brief=False):
    snapshot = hashlib.sha256(json.dumps(permission, sort_keys=True).encode()).hexdigest()
    with locked(directory):
        state_path = directory / "state.json"
        old = json.loads(state_path.read_text()) if state_path.exists() else {}
        scope = {"issue": issue, "base": revision, "authorization": snapshot, "paths": sorted(paths)}
        if provider != "codex":
            scope.update(provider=provider, public_jarvis_brief=public_jarvis_brief)
        if old and old["scope"] != scope:
            raise Blocked("El estado persistente corresponde a otro alcance. Usa un directorio nuevo.")
        if old.get("status") in {"prepared", "review_pending"}:
            return old
        if old and not retry:
            raise Blocked("Hay un intento interrumpido o fallido. Revisa el estado y usa --retry.")
        attempt = old.get("attempt", 0) + 1
        if attempt > 3:
            raise Blocked("Se agotaron los tres intentos del encargo.")
        workspace = Path(tempfile.mkdtemp(prefix=f"attempt-{attempt}-", dir=directory))
        record = {"scope": scope, "attempt": attempt, "status": "running", "workspace": str(workspace)}
        save_state(directory, record)
        stage = "checkout"
        try:
            git(repo, "clone", "--no-hardlinks", "--no-checkout", "--", str(repo), str(workspace))
            git(workspace, "remote", "remove", "origin")
            git(workspace, "checkout", "--detach", revision)
            stage = provider
            if provider == "gemini":
                record["gemini_model"] = apply_gemini(
                    workspace, clean_scope(permission["scope"], env), issue, paths, env,
                    public_jarvis_brief=public_jarvis_brief,
                )
            else:
                record["codex_thread"] = execute_codex(workspace, permission["scope"], issue, paths, env)
            stage = "verification"
            # The agent's Git configuration and index are never used for delivery.
            delivery = Path(tempfile.mkdtemp(prefix=f"delivery-{attempt}-", dir=directory))
            git(repo, "clone", "--no-hardlinks", "--no-checkout", "--", str(repo), str(delivery))
            git(delivery, "remote", "remove", "origin")
            git(delivery, "checkout", "--detach", revision)
            record["commit"] = verify_and_commit(delivery, revision, paths, issue, worktree=workspace)
            git(delivery, "reset", "--hard", record["commit"])
            record["workspace"] = str(delivery)
            record["status"] = "prepared"
        except (Blocked, OSError, subprocess.SubprocessError, ValueError) as error:
            record.update(status="failed", failure_stage=stage, error_type=type(error).__name__)
            if isinstance(error, subprocess.CalledProcessError):
                record["exit_code"] = error.returncode
                if stage == "codex" and re.search(
                    r"401 Unauthorized|access token could not be refreshed", error.stderr or "", re.I
                ):
                    record["reason"] = "codex_authentication_required"
            save_state(directory, record)
            raise Blocked(f"Falló la etapa {stage}. Estado registrado sin salida del agente.") from None
        save_state(directory, record)
        return record


def deliver(repo, directory, issue, reviewed_commit, branch, pr):
    """Publish an explicitly reviewed commit to a fixed, open PR or a new draft."""
    if branch == "main" or not branch.startswith(("fix/", "feat/", "pmoa/")):
        raise Blocked("La entrega requiere una rama de revisión.")
    git(repo, "check-ref-format", f"refs/heads/{branch}")
    with locked(directory):
        record = json.loads((directory / "state.json").read_text())
        if record["scope"]["issue"] != issue or record.get("commit") != reviewed_commit:
            raise Blocked("El commit revisado no coincide con la entrega.")
        workspace = Path(record["workspace"])
        gh = ["gh", "pr"]
        if pr is not None:
            existing = json.loads(command(gh + [
                "view", str(pr), "--repo", REPOSITORY,
                "--json", "baseRefName,headRefName,headRefOid,isCrossRepository,state,url",
            ], repo))
            if (existing["isCrossRepository"] or existing["state"] != "OPEN"
                    or existing["baseRefName"] != "main" or existing["headRefName"] != branch
                    or existing["headRefOid"] not in {record["scope"]["base"], reviewed_commit}):
                raise Blocked("El PR indicado no coincide con la rama y revisión autorizadas.")
        else:
            matches = json.loads(command(gh + [
                "list", "--repo", REPOSITORY, "--head", branch, "--json", "number,url",
            ], repo))
            if matches and not (
                record.get("delivery_branch") == branch
                and git(workspace, "ls-remote", REMOTE, f"refs/heads/{branch}").split()[0] == reviewed_commit
            ):
                raise Blocked("Ya existe un PR en esta rama. Identifícalo con --pr.")
        if record.get("delivery_branch", branch) != branch:
            raise Blocked("La entrega ya tiene otra rama reservada.")
        if pr is None:
            remote_refs = git(workspace, "ls-remote", REMOTE, f"refs/heads/{branch}").split()
            if remote_refs and remote_refs[0] != reviewed_commit:
                raise Blocked("La rama de un PR nuevo debe estar libre.")
        record["delivery_branch"] = branch
        save_state(directory, record)
        git(workspace, "push", REMOTE, f"{reviewed_commit}:refs/heads/{branch}")
        if pr is not None:
            url = existing["url"]
        elif matches:
            url = matches[0]["url"]
        else:
            url = command(gh + [
                "create", "--repo", REPOSITORY, "--head", branch, "--base", "main",
                "--draft", "--title", f"PMOA #{issue}: entrega para revisión",
                "--body", f"Refs #{issue}. Commit revisado: {reviewed_commit}. Verificación CI y revisión pendientes.",
            ], repo)
        record.update(status="review_pending", pr_url=url)
        save_state(directory, record)
        return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("issue", type=int)
    parser.add_argument("--state-dir", required=True, type=Path)
    parser.add_argument("--base", required=True)
    parser.add_argument("--allow", required=True, action="append")
    parser.add_argument("--retry", action="store_true")
    parser.add_argument("--provider", choices=("codex", "gemini"), default="codex")
    parser.add_argument("--public-jarvis-brief", action="store_true")
    parser.add_argument("--reviewed-commit")
    parser.add_argument("--branch")
    parser.add_argument("--pr", type=int)
    args = parser.parse_args()
    repo = Path.cwd().resolve()
    directory = args.state_dir.resolve()
    if (args.issue < 1 or not REVISION.fullmatch(args.base) or directory.is_relative_to(repo)
            or bool(args.reviewed_commit) != bool(args.branch)
            or (args.pr is not None and (args.pr < 1 or not args.branch))
            or (args.reviewed_commit and not REVISION.fullmatch(args.reviewed_commit))
            or (args.public_jarvis_brief and args.provider != "gemini")):
        parser.error("Revisa issue, SHA completo, directorio externo y opciones de publicación.")
    try:
        env = dict(os.environ)
        env["GITHUB_TOKEN"] = env.get("GH_TOKEN") or env.get("GITHUB_TOKEN")
        if not env["GITHUB_TOKEN"]:
            raise Blocked("GitHub requiere autenticación para leer el recibo de autorización.")
        permission = authorize(args.issue, env)
        paths = approved_paths(args.allow)
        if args.provider == "gemini":
            if not env.get("PMOA_GEMINI_FREE_TIER_KEY") or env.get("PMOA_GEMINI_BILLING_DISABLED") != "true":
                raise Blocked("Gemini requiere una clave dedicada de proyecto sin facturación.")
            if not args.public_jarvis_brief:
                if api_json(GITHUB, token=env["GITHUB_TOKEN"]).get("visibility") != "public":
                    raise Blocked("El contexto privado requiere una ficha pública aislada.")
                api_json(f"{GITHUB}/commits/{args.base}", token=env["GITHUB_TOKEN"])
        record = execute(
            repo, directory, args.issue, args.base, paths, permission, env,
            retry=args.retry, provider=args.provider, public_jarvis_brief=args.public_jarvis_brief,
        )
        if args.reviewed_commit:
            record = deliver(repo, directory, args.issue, args.reviewed_commit, args.branch, args.pr)
        print(json.dumps({key: record[key] for key in ("status", "commit", "pr_url") if key in record}))
    except Blocked as error:
        parser.exit(1, f"PMOA: {error}\n")
    except (OSError, ValueError, subprocess.SubprocessError):
        parser.exit(1, "PMOA: falló una operación de GitHub, Git o almacenamiento. Revisa el estado.\n")


if __name__ == "__main__":
    main()
