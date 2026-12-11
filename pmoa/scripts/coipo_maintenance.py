"""Derive a bounded, reproducible catalog update for the COIPO portfolio."""

import argparse
import json
import os
import re
from pathlib import Path

from pmoa import jarvis_github
from pmoa.scripts.run_jarvis_mailbox import CATALOG, REPO

PROJECTS = (
    REPO, "CarlosVergaraChile/coipo-orchestrator", "CarlosVergaraChile/Coipo-Cloud-Lab",
    "CarlosVergaraChile/healtheye-lab",
)
TARGET = Path("docs/coipo-maintenance.json")
LICENSES = {"MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "ISC"}


def collect(token, request=jarvis_github._request):
    projects = {}
    for project in PROJECTS:
        try:
            _, result = request("GET", f"/repos/{project}", token, timeout=10)
        except jarvis_github.GitHubRequestError as exc:
            if exc.status not in (403, 404):
                raise
            projects[project] = "access_unverified"
        else:
            projects[project] = "archived" if result.get("archived") else "available"

    catalog = {}
    for repo in CATALOG:
        _, result = request("GET", f"/repos/{repo}", token, timeout=10)
        license_id = (result.get("license") or {}).get("spdx_id")
        if not isinstance(license_id, str) or not re.fullmatch(r"[A-Za-z0-9.+-]{1,48}", license_id):
            license_id = "NOASSERTION"
        archived = result.get("archived") is not False
        catalog[repo] = {
            "license": license_id,
            "archived": archived,
            "priority": "review_required" if archived or license_id not in LICENSES else "eligible_for_evaluation",
        }

    return {"projects": projects, "catalog": catalog}


def render(data):
    return json.dumps(data, indent=2, sort_keys=True) + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--compare", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    report = render(collect(os.environ["GITHUB_TOKEN"]))
    if args.compare is not None and args.compare.read_text() != report:
        raise SystemExit("Independent catalog verification differs from the candidate")
    if args.out is not None:
        args.out.write_text(report)


if __name__ == "__main__":
    main()
