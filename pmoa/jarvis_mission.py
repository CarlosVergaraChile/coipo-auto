"""Unified JARVIS (COIPO) mission controller: Opportunities -> Products -> Idle Kaizen."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys

from pmoa.jarvis_kaizen import (
    DEFAULT_KAIZEN_HISTORY_FILE,
    _load_history as _load_kaizen_history,
    evaluate_idle_eligibility,
    run_kaizen_cycle,
)
from pmoa.jarvis_opportunities import (
    DEFAULT_OPPORTUNITIES_FILE,
    DEFAULT_REPO_ROOT,
    OpportunityStore,
    run_opportunity_scan,
)
from pmoa.jarvis_product_factory import (
    DEFAULT_DELIVERABLES_ROOT,
    build_product_package,
    verify_product_package,
)

MISSION_PRODUCT_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,63}$")
STATIC_MISSION_COMMANDS = frozenset({
    "mission_status",
    "scan_opportunities",
    "scan_opportunities_offline",
    "kaizen_tick",
    "kaizen_dry_run",
    "mission_tick",
    "mission_tick_offline",
})


def utc_now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def is_mission_command(command: str) -> bool:
    cmd = str(command or "").strip()
    if cmd in STATIC_MISSION_COMMANDS:
        return True
    if cmd.startswith("build_product:"):
        opp_id = cmd.split(":", 1)[1].strip()
        return bool(MISSION_PRODUCT_ID_RE.fullmatch(opp_id))
    return False


class MissionController:
    """Coordinates JARVIS mission loops under strict business > ops > idle_improvement priority."""

    def __init__(
        self,
        repo_root: Path = DEFAULT_REPO_ROOT,
        *,
        opportunities_file=None,
        deliverables_root=None,
        kaizen_history_file=None,
        opener=None,
    ):
        self.repo_root = Path(repo_root)
        self.opportunities_file = Path(opportunities_file) if opportunities_file else (
            self.repo_root / "pmoa/state/opportunities.json"
            if Path(repo_root) != DEFAULT_REPO_ROOT
            else DEFAULT_OPPORTUNITIES_FILE
        )
        self.deliverables_root = Path(deliverables_root) if deliverables_root else (
            self.repo_root / "pmoa/deliverables"
            if Path(repo_root) != DEFAULT_REPO_ROOT
            else DEFAULT_DELIVERABLES_ROOT
        )
        self.kaizen_history_file = Path(kaizen_history_file) if kaizen_history_file else (
            self.repo_root / "pmoa/state/kaizen_history.json"
            if Path(repo_root) != DEFAULT_REPO_ROOT
            else DEFAULT_KAIZEN_HISTORY_FILE
        )
        self.opener = opener
        self.store = OpportunityStore(self.opportunities_file)

    def _deliverables_summary(self) -> list:
        if not self.deliverables_root.is_dir():
            return []
        out = []
        for pkg in sorted(d for d in self.deliverables_root.iterdir() if d.is_dir()):
            check = verify_product_package(pkg)
            out.append({
                "opportunity_id": pkg.name,
                "path": str(pkg),
                "p3_verified": bool(check.get("ok")),
                "verified_files": check.get("verified_files", 0),
                "errors": check.get("errors", []),
            })
        return out

    def status(
        self,
        *,
        queue_snapshot=None,
        available_ram_mb=None,
        agy_usage=None,
        flow_metrics=None,
    ) -> dict:
        del flow_metrics
        opps = self.store.list_opportunities(include_excluded=False)
        delivs = self._deliverables_summary()
        kaizen_hist = _load_kaizen_history(self.kaizen_history_file)
        runs = kaizen_hist.get("runs") or []
        idle_eval = evaluate_idle_eligibility(
            queue_snapshot=queue_snapshot,
            available_ram_mb=available_ram_mb,
            agy_usage=agy_usage,
            requires_llm=False,
            history=kaizen_hist,
        )
        return {
            "ok": True,
            "identity": "JARVIS (COIPO)",
            "opportunities": {
                "total": len(opps),
                "priority_1": sum(1 for o in opps if o.get("priority_tier") == "priority_1"),
                "qualified": sum(1 for o in opps if o.get("status") == "qualified"),
                "product_drafted": sum(1 for o in opps if o.get("status") == "product_drafted"),
                "top": [
                    {
                        "opportunity_id": o["opportunity_id"],
                        "entity": o["entity"],
                        "priority_tier": o["priority_tier"],
                        "status": o["status"],
                        "score": (o.get("score") or {}).get("total", 0),
                    }
                    for o in opps[:5]
                ],
            },
            "deliverables": {
                "total": len(delivs),
                "verified": sum(1 for d in delivs if d["p3_verified"]),
                "items": delivs,
            },
            "kaizen": {
                "runs_total": len(runs),
                "last_run": runs[-1] if runs else None,
                "idle_eligibility": idle_eval,
            },
            "checked_at_utc": utc_now(),
        }

    def scan_opportunities(self, *, offline: bool = False) -> dict:
        return run_opportunity_scan(
            self.repo_root,
            state_file=self.opportunities_file,
            offline=offline,
            opener=self.opener,
        )

    def build_product(self, opportunity_id: str, *, enrich_fn=None, allow_offline_seed: bool = True) -> dict:
        opp = self.store.get(opportunity_id)
        if opp is None and allow_offline_seed:
            self.scan_opportunities(offline=True)
            opp = self.store.get(opportunity_id)
        if opp is None:
            raise KeyError(f"opportunity_not_found: {opportunity_id}")
        pkg = build_product_package(
            opp,
            self.deliverables_root,
            repo_root=self.repo_root,
            enrich_fn=enrich_fn,
        )
        updated = self.store.mark_status(
            opportunity_id,
            "product_drafted",
            metadata={
                "deliverable_path": pkg["package_dir"],
                "deliverable_sha256": pkg["sha256sums_sha256"],
                "human_approval_required": True,
            },
        )
        return {
            "ok": True,
            "opportunity": {
                "opportunity_id": updated["opportunity_id"],
                "status": updated["status"],
                "priority_tier": updated["priority_tier"],
                "score": (updated.get("score") or {}).get("total", 0),
            },
            "package": pkg,
        }

    def kaizen_tick(
        self,
        *,
        queue_snapshot=None,
        available_ram_mb=None,
        agy_usage=None,
        flow_metrics=None,
        now_ts=None,
        dry_run: bool = False,
        offline: bool = True,
        force: bool = False,
    ) -> dict:
        return run_kaizen_cycle(
            self.repo_root,
            history_file=self.kaizen_history_file,
            deliverables_root=self.deliverables_root,
            queue_snapshot=queue_snapshot,
            available_ram_mb=available_ram_mb,
            agy_usage=agy_usage,
            flow_metrics=flow_metrics,
            now_ts=now_ts,
            dry_run=dry_run,
            offline=offline,
            opener=self.opener,
            force=force,
        )

    def tick(
        self,
        *,
        offline: bool = False,
        dry_run: bool = False,
        force_kaizen: bool = False,
        queue_snapshot=None,
        available_ram_mb=None,
        agy_usage=None,
        flow_metrics=None,
        now_ts=None,
    ) -> dict:
        """Run unified prioritized loop: Opportunities -> Product Package -> Idle Kaizen."""
        scan_res = self.scan_opportunities(offline=offline)

        # Priority 1 business work: build first qualified P1 opportunity lacking a verified package
        qualified_p1 = [
            o for o in self.store.list_opportunities(priority_tier="priority_1", status="qualified")
            if o.get("policy_ok", True)
        ]
        built_product = None
        for cand in qualified_p1:
            pkg_dir = self.deliverables_root / cand["opportunity_id"]
            if pkg_dir.is_dir() and verify_product_package(pkg_dir).get("ok"):
                self.store.mark_status(cand["opportunity_id"], "product_drafted")
                continue
            if not dry_run:
                built_product = self.build_product(cand["opportunity_id"])
            else:
                built_product = {
                    "ok": True,
                    "dry_run": True,
                    "would_build": cand["opportunity_id"],
                }
            break

        if built_product is not None:
            return {
                "ok": True,
                "phase_executed": "product_factory",
                "scan": scan_res,
                "product_build": built_product,
                "kaizen": {
                    "ok": True,
                    "executed": False,
                    "skipped": True,
                    "reasons": ["preempted_by_business_product_work"],
                },
            }

        kaizen_res = self.kaizen_tick(
            queue_snapshot=queue_snapshot,
            available_ram_mb=available_ram_mb,
            agy_usage=agy_usage,
            flow_metrics=flow_metrics,
            now_ts=now_ts,
            dry_run=dry_run,
            offline=offline,
            force=force_kaizen,
        )
        return {
            "ok": True,
            "phase_executed": "kaizen" if kaizen_res.get("executed") else "opportunity_scan_only",
            "scan": scan_res,
            "product_build": None,
            "kaizen": kaizen_res,
        }


def execute_mission_command(command: str, controller: MissionController) -> dict:
    """Execute one strictly validated declarative mission_ops command."""
    cmd = str(command or "").strip()
    if not is_mission_command(cmd):
        raise ValueError(
            "unsupported_mission_ops_command "
            "(allowed: mission_status, scan_opportunities, scan_opportunities_offline, "
            "build_product:<opp_id>, kaizen_tick, kaizen_dry_run, mission_tick, mission_tick_offline)"
        )
    if cmd == "mission_status":
        return controller.status()
    if cmd == "scan_opportunities":
        return controller.scan_opportunities(offline=False)
    if cmd == "scan_opportunities_offline":
        return controller.scan_opportunities(offline=True)
    if cmd.startswith("build_product:"):
        opp_id = cmd.split(":", 1)[1].strip()
        return controller.build_product(opp_id)
    if cmd == "kaizen_tick":
        return controller.kaizen_tick(offline=True, dry_run=False)
    if cmd == "kaizen_dry_run":
        return controller.kaizen_tick(offline=True, dry_run=True)
    if cmd == "mission_tick":
        return controller.tick(offline=False)
    if cmd == "mission_tick_offline":
        return controller.tick(offline=True)
    raise ValueError(f"unsupported_mission_ops_command: {cmd}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="JARVIS (COIPO) Mission Controller CLI")
    parser.add_argument("--repo-root", default=str(DEFAULT_REPO_ROOT))
    parser.add_argument("--opportunities-file", default=None)
    parser.add_argument("--deliverables-root", default=None)
    parser.add_argument("--kaizen-history-file", default=None)
    parser.add_argument("--status", action="store_true", help="Show consolidated mission status")
    parser.add_argument("--scan-opportunities", action="store_true", help="Scan portfolio & public datasets")
    parser.add_argument("--build-product", default=None, help="Build P3 product package for opportunity ID")
    parser.add_argument("--kaizen-tick", action="store_true", help="Run at most 1 idle DMAIC Kaizen cycle")
    parser.add_argument("--tick", action="store_true", help="Run prioritized full mission cycle")
    parser.add_argument("--offline", action="store_true", help="Skip live CKAN HTTP queries")
    parser.add_argument("--dry-run", action="store_true", help="Simulate without writing packages/kaizen history")
    parser.add_argument("--force-kaizen", action="store_true", help="Bypass kaizen cooldown/daily cap for testing")
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    args = parser.parse_args(argv)

    ctrl = MissionController(
        Path(args.repo_root),
        opportunities_file=args.opportunities_file,
        deliverables_root=args.deliverables_root,
        kaizen_history_file=args.kaizen_history_file,
    )

    if args.scan_opportunities:
        out = ctrl.scan_opportunities(offline=args.offline)
    elif args.build_product:
        out = ctrl.build_product(args.build_product)
    elif args.kaizen_tick:
        out = ctrl.kaizen_tick(dry_run=args.dry_run, offline=args.offline, force=args.force_kaizen)
    elif args.tick:
        out = ctrl.tick(offline=args.offline, dry_run=args.dry_run, force_kaizen=args.force_kaizen)
    else:
        out = ctrl.status()

    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
