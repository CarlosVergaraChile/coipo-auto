"""COIPO mailbox transport over GitHub Issues."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from pmoa import jarvis_github

PROTOCOL = "coipo-mailbox-v1"
PREFIX = "[COIPO mailbox] "
STATUSES = {"accepted", "blocked", "completed"}
_TITLE_DELIMITERS = (" ", ":", "-", "\u2014", "\u2013")


def _title_matches(title, recipient):
    if not isinstance(title, str) or not isinstance(recipient, str) or not recipient:
        return False
    expected = PREFIX + recipient
    if title == expected:
        return True
    return title.startswith(expected) and len(title) > len(expected) and title[len(expected)] in _TITLE_DELIMITERS


def envelope(raw):
    try:
        value = json.loads(raw)
    except (ValueError, TypeError):
        return None
    if isinstance(value, dict) and value.get("protocol") == PROTOCOL:
        return value
    return None


def parse_issue(issue, recipient, owner):
    if (issue.get("state") != "open" or "pull_request" in issue
            or not _title_matches(issue.get("title"), recipient)
            or (issue.get("user") or {}).get("login") != owner):
        return None
    body = envelope(issue.get("body"))
    if not body or body.get("recipient") != recipient:
        return None
    if not all(isinstance(body.get(k), str) and 0 < len(body[k].strip()) <= 5000
               for k in ("sender", "task")):
        return None
    key = body.get("request_id")
    if key is not None and (not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", key)):
        return None
    return body


class Mailbox:
    def __init__(self, repo, token, request=jarvis_github._request):
        self.path = f"/repos/{repo}"
        self.token = token
        self.transport = request

    def request(self, path, data=None):
        method = "GET" if data is None else "POST"
        _, result = self.transport(method, self.path + path, self.token, body=data)
        return result

    def _pages(self, path):
        for page in range(1, 51):
            separator = "&" if "?" in path else "?"
            items = self.request(f"{path}{separator}per_page=100&page={page}")
            if not isinstance(items, list):
                raise RuntimeError("Invalid GitHub mailbox response")
            yield from items
            if len(items) < 100:
                return
        raise RuntimeError("GitHub mailbox pagination limit exceeded")

    def send(self, recipient, task, sender, *, operation=None, request_id=None):
        if not all(isinstance(x, str) and x.strip() for x in (recipient, task, sender)):
            raise ValueError("recipient, task and sender required")
        body = {"protocol": PROTOCOL, "recipient": recipient, "sender": sender, "task": task}
        if operation is not None:
            body["operation"] = operation
        if request_id is not None:
            body["request_id"] = request_id
        return self.request("/issues", {"title": PREFIX + recipient, "body": json.dumps(body, ensure_ascii=False)})

    def receive(self, recipient, owner=None, issue_number=None):
        owner = owner or self.path.split("/")[2]
        items = ([self.request(f"/issues/{int(issue_number)}")] if issue_number
                 else self._pages("/issues?state=open&sort=created&direction=asc"))
        for issue in items:
            body = parse_issue(issue, recipient, owner)
            if body:
                yield issue["number"], body

    def report(self, number, agent, status, evidence):
        if status not in STATUSES:
            raise ValueError("invalid status")
        body = {"protocol": PROTOCOL, "agent": agent, "status": status, "evidence": evidence}
        return self.request(f"/issues/{int(number)}/comments",
                            {"body": json.dumps(body, ensure_ascii=False, sort_keys=True)})

    def results(self, number):
        for item in self._pages(f"/issues/{int(number)}/comments"):
            body = envelope(item.get("body"))
            if body:
                yield {"author": (item.get("user") or {}).get("login"), "report": body}

    def report_once(self, number, status, evidence):
        for result in self.results(number):
            report = result["report"]
            if (result["author"] == "github-actions[bot]" and report.get("agent") == "jarvis"
                    and report.get("status") == status and report.get("evidence") == evidence):
                return
        self.report(number, "jarvis", status, evidence)


def _token_from_env_or_git():
    """Resolve GitHub token from environment or Git Credential Manager without exposing it."""
    token = jarvis_github.github_token() or os.environ.get("GH_TOKEN", "").strip()
    if token:
        return token
    proc = subprocess.run(
        ["git", "credential", "fill"],
        input="protocol=https\nhost=github.com\n\n",
        text=True,
        capture_output=True,
        timeout=10,
    )
    if proc.returncode == 0:
        for line in proc.stdout.splitlines():
            if line.startswith("password="):
                value = line.split("=", 1)[1].strip()
                if value:
                    return value
    raise RuntimeError("github_token_not_configured")


def _scan_mailbox(mailbox, recipients, owner):
    issues = list(mailbox._pages("/issues?state=open&sort=created&direction=asc"))
    found = []
    for issue in issues:
        for recipient in recipients:
            body = parse_issue(issue, recipient, owner)
            if not body:
                continue
            num = issue["number"]
            reports = list(mailbox.results(num))
            req_id = body.get("request_id")
            completed = any(
                r["report"].get("agent") == recipient
                and r["report"].get("status") == "completed"
                and (req_id is None or (r["report"].get("evidence") or {}).get("request_id") in (None, req_id))
                for r in reports
            )
            found.append({
                "issue": num,
                "title": issue.get("title"),
                "url": issue.get("html_url"),
                "recipient": recipient,
                "sender": body.get("sender"),
                "request_id": req_id,
                "pending": not completed,
                "reports": [
                    {
                        "author": r["author"],
                        "agent": r["report"].get("agent"),
                        "status": r["report"].get("status"),
                        "request_id": (r["report"].get("evidence") or {}).get("request_id"),
                    }
                    for r in reports
                ],
            })
    return found


def _inspect_issues(mailbox, numbers):
    items = []
    for num in numbers:
        issue = mailbox.request(f"/issues/{int(num)}")
        comments = mailbox.request(f"/issues/{int(num)}/comments?per_page=50")
        reports = []
        plain_comments = 0
        for item in comments:
            parsed = envelope(item.get("body"))
            if parsed:
                reports.append({
                    "id": item.get("id"),
                    "author": (item.get("user") or {}).get("login"),
                    "created_at": item.get("created_at"),
                    "url": item.get("html_url"),
                    "report": parsed,
                })
            else:
                plain_comments += 1
        items.append({
            "issue": num,
            "state": issue.get("state"),
            "title": issue.get("title"),
            "author": (issue.get("user") or {}).get("login"),
            "url": issue.get("html_url"),
            "envelope": envelope(issue.get("body")),
            "reports": reports,
            "plain_comments": plain_comments,
        })
    return items


def _build_parser():
    parser = argparse.ArgumentParser(description="COIPO GitHub mailbox CLI")
    parser.add_argument("--repo", default=jarvis_github.DEFAULT_REPO)
    sub = parser.add_subparsers(dest="command", required=True)

    scan_cmd = sub.add_parser("scan", help="Scan open mailbox issues for recipients")
    scan_cmd.add_argument("--recipients", default="gemini,antigravity")
    scan_cmd.add_argument("--owner", default="CarlosVergaraChile")

    inspect_cmd = sub.add_parser("inspect", help="Inspect specific issues and mailbox reports")
    inspect_cmd.add_argument("--issues", required=True)

    report_cmd = sub.add_parser("report", help="Post an idempotent coipo-mailbox-v1 status report")
    report_cmd.add_argument("--issue", type=int, required=True)
    report_cmd.add_argument("--agent", required=True)
    report_cmd.add_argument("--status", choices=sorted(STATUSES), required=True)
    ev_group = report_cmd.add_mutually_exclusive_group(required=True)
    ev_group.add_argument("--evidence-json")
    ev_group.add_argument("--evidence-file")

    sha_cmd = sub.add_parser("sha256", help="Compute SHA-256 digests and optionally write a manifest")
    sha_cmd.add_argument("files", nargs="+")
    sha_cmd.add_argument("--output")
    return parser


def _sha256_manifest(files, output=None):
    digests = {}
    lines = []
    for raw_path in files:
        digest = hashlib.sha256(Path(raw_path).read_bytes()).hexdigest()
        digests[raw_path] = digest
        lines.append(f"{digest}  {raw_path}")
    manifest_text = "\n".join(lines) + "\n"
    if output:
        Path(output).parent.mkdir(parents=True, exist_ok=True)
        Path(output).write_text(manifest_text, encoding="utf-8")
    return {
        "files": digests,
        "output": output,
        "manifest_sha256": hashlib.sha256(manifest_text.encode("utf-8")).hexdigest(),
    }


def main(argv=None):
    args = _build_parser().parse_args(argv)
    if args.command == "sha256":
        payload = _sha256_manifest(args.files, output=args.output)
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0
    mailbox = Mailbox(args.repo, _token_from_env_or_git())
    if args.command == "scan":
        recipients = [r.strip() for r in args.recipients.split(",") if r.strip()]
        payload = _scan_mailbox(mailbox, recipients, args.owner)
    elif args.command == "inspect":
        numbers = [int(n.strip()) for n in args.issues.split(",") if n.strip()]
        payload = _inspect_issues(mailbox, numbers)
    else:
        raw_ev = Path(args.evidence_file).read_text(encoding="utf-8") if args.evidence_file else args.evidence_json
        evidence = json.loads(raw_ev)
        if not isinstance(evidence, dict):
            raise ValueError("evidence must decode to a JSON object")
        for existing in mailbox.results(args.issue):
            rep = existing["report"]
            if (rep.get("agent") == args.agent and rep.get("status") == args.status
                    and rep.get("evidence") == evidence):
                payload = {
                    "posted": False,
                    "duplicate": True,
                    "issue": args.issue,
                    "agent": args.agent,
                    "status": args.status,
                }
                print(json.dumps(payload, ensure_ascii=False, indent=2))
                return 0
        resp = mailbox.report(args.issue, args.agent, args.status, evidence)
        payload = {
            "posted": True,
            "issue": args.issue,
            "agent": args.agent,
            "status": args.status,
            "comment_id": resp.get("id"),
            "html_url": resp.get("html_url"),
        }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
