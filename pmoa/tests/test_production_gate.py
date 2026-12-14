"""Production gate: pure decision tests with simulated GitHub data (no network)."""
import unittest

from pmoa.scripts import production_gate as gate

SHA = "a" * 40
OTHER_SHA = "b" * 40
AUTH_ID = gate.AUTHORIZED_ACTOR_ID


def _pr(number=10, sha=SHA, merged=True, base="main"):
    return {
        "number": number,
        "merged_at": "2026-12-14T10:00:00Z" if merged else None,
        "merge_commit_sha": sha,
        "base": {"ref": base},
    }


def _labeled(at="2026-12-14T11:00:00Z", actor_id=AUTH_ID, actor_type="User", login="CarlosVergaraChile"):
    return {
        "event": "labeled",
        "label": {"name": gate.PRODUCTION_LABEL},
        "created_at": at,
        "actor": {"id": actor_id, "type": actor_type, "login": login},
    }


def _unlabeled(at="2026-12-14T12:00:00Z"):
    return {"event": "unlabeled", "label": {"name": gate.PRODUCTION_LABEL}, "created_at": at,
            "actor": {"id": AUTH_ID, "type": "User", "login": "CarlosVergaraChile"}}


def _case(**overrides):
    """A fully valid decision input. Each test overrides one aspect."""
    base = dict(
        approved_sha=SHA,
        dispatch_actor_id=AUTH_ID,
        main_head_sha=SHA,
        pulls=[_pr()],
        events_by_pr={10: [_labeled()]},
        last_commit_at_by_pr={10: "2026-12-14T09:00:00Z"},
    )
    base.update(overrides)
    return base


class ProductionGateDecisionTest(unittest.TestCase):
    def test_valid_case_is_authorized(self):
        res = gate.authorize(**_case())
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["pr"], 10)
        self.assertEqual(res["label_applied_by"], "CarlosVergaraChile")

    def test_no_label_is_refused(self):
        res = gate.authorize(**_case(events_by_pr={10: []}))
        self.assertEqual(res["reason"], "label_missing_or_revoked")

    def test_label_applied_by_other_user_is_refused(self):
        res = gate.authorize(**_case(events_by_pr={10: [_labeled(actor_id=999, login="other")]}))
        self.assertEqual(res["reason"], "labeler_not_authorized")

    def test_label_applied_by_bot_type_is_refused_even_with_same_id(self):
        res = gate.authorize(**_case(events_by_pr={10: [_labeled(actor_type="Bot")]}))
        self.assertEqual(res["reason"], "labeler_not_authorized")

    def test_revoked_label_is_refused(self):
        res = gate.authorize(**_case(events_by_pr={10: [_labeled(), _unlabeled()]}))
        self.assertEqual(res["reason"], "label_missing_or_revoked")

    def test_label_reapplied_after_revocation_is_valid(self):
        events = [_labeled(at="2026-12-14T10:30:00Z"), _unlabeled(), _labeled(at="2026-12-14T12:30:00Z")]
        res = gate.authorize(**_case(events_by_pr={10: events}))
        self.assertTrue(res["ok"], res)

    def test_label_applied_before_last_commit_is_stale(self):
        res = gate.authorize(**_case(
            events_by_pr={10: [_labeled(at="2026-12-14T08:00:00Z")]},
            last_commit_at_by_pr={10: "2026-12-14T09:00:00Z"},
        ))
        self.assertEqual(res["reason"], "approval_stale_after_commit")

    def test_timestamps_compared_as_datetimes_not_strings(self):
        # Same-second/offset case: "09:00:01-01:00" == 10:00:01Z > merged_at (10:00:00Z) & commit (10:00:00Z).
        # Naive string comparison ("09:..." < "10:...") would wrongly fail it.
        res = gate.authorize(**_case(
            events_by_pr={10: [_labeled(at="2026-12-14T09:00:01-01:00")]},
            last_commit_at_by_pr={10: "2026-12-14T10:00:00Z"},
        ))
        self.assertTrue(res["ok"], res)

    def test_label_at_exact_same_second_as_commit_is_stale(self):
        res = gate.authorize(**_case(
            events_by_pr={10: [_labeled(at="2026-12-14T09:00:00Z")]},
            last_commit_at_by_pr={10: "2026-12-14T09:00:00Z"},
        ))
        self.assertEqual(res["reason"], "approval_stale_after_commit")

    def test_label_before_or_at_merge_is_refused(self):
        for at in ("2026-12-14T09:30:00Z", "2026-12-14T10:00:00Z"):
            with self.subTest(at=at):
                res = gate.authorize(**_case(
                    events_by_pr={10: [_labeled(at=at)]},
                    last_commit_at_by_pr={10: "2026-12-14T09:00:00Z"},
                ))
                self.assertEqual(res["reason"], "approval_not_after_merge")

    def test_current_pr_labels_cross_check_refuses_missing_label(self):
        pr_without_label = dict(_pr(), labels=[{"name": "pmoa:approved"}])
        res = gate.authorize(**_case(pulls=[pr_without_label]))
        self.assertEqual(res["reason"], "label_missing_or_revoked")

    def test_latest_commit_timestamp_takes_max_even_if_out_of_order(self):
        commits = [
            {"commit": {"committer": {"date": "2026-12-14T12:00:00Z"}}},
            {"commit": {"committer": {"date": "2026-12-14T08:00:00Z"}}},
        ]
        self.assertEqual(gate._latest_commit_timestamp(commits), "2026-12-14T12:00:00Z")

    def test_unparseable_timestamp_fails_closed(self):
        res = gate.authorize(**_case(last_commit_at_by_pr={10: "not-a-date"}))
        self.assertEqual(res["reason"], "timestamp_unparseable")

    def test_sha_not_main_head_is_refused(self):
        res = gate.authorize(**_case(main_head_sha=OTHER_SHA))
        self.assertEqual(res["reason"], "sha_not_main_head")

    def test_dispatch_by_other_actor_is_refused(self):
        res = gate.authorize(**_case(dispatch_actor_id=999))
        self.assertEqual(res["reason"], "dispatch_actor_not_authorized")

    def test_authorized_label_trigger_replaces_dispatch_but_checks_labeler(self):
        args = _case(dispatch_actor_id=None, approved_label_trigger=True)
        self.assertTrue(gate.authorize(**args)["ok"])
        args["events_by_pr"] = {10: [_labeled(actor_id=999, login="other")]}
        self.assertEqual(gate.authorize(**args)["reason"], "labeler_not_authorized")

    def test_authorized_label_trigger_cannot_be_combined_with_dispatch_actor(self):
        res = gate.authorize(**_case(approved_label_trigger=True))
        self.assertEqual(res["reason"], "invalid_trigger_mode")

    def test_invalid_sha_is_refused(self):
        res = gate.authorize(**_case(approved_sha="main"))
        self.assertEqual(res["reason"], "invalid_sha")

    def test_no_merged_pr_for_sha_is_refused(self):
        res = gate.authorize(**_case(pulls=[_pr(merged=False)]))
        self.assertEqual(res["reason"], "no_merged_pr_for_sha")

    def test_pr_merged_into_non_main_branch_is_refused(self):
        res = gate.authorize(**_case(pulls=[_pr(base="staging")]))
        self.assertEqual(res["reason"], "no_merged_pr_for_sha")

    def test_two_merged_prs_for_same_sha_are_ambiguous(self):
        res = gate.authorize(**_case(
            pulls=[_pr(number=10), _pr(number=11)],
            events_by_pr={10: [_labeled()], 11: [_labeled()]},
            last_commit_at_by_pr={10: "2026-12-14T09:00:00Z", 11: "2026-12-14T09:00:00Z"},
        ))
        self.assertEqual(res["reason"], "ambiguous_merged_prs")

    def test_events_must_be_present_for_matching_pr(self):
        res = gate.authorize(**_case(events_by_pr={}))
        self.assertEqual(res["reason"], "events_missing")

    def test_rejected_label_blocks_publication(self):
        rejected = {"event": "labeled", "label": {"name": gate.REJECTED_LABEL}, "created_at": "2026-12-14T11:30:00Z",
                    "actor": {"id": AUTH_ID, "type": "User", "login": "CarlosVergaraChile"}}
        res = gate.authorize(**_case(events_by_pr={10: [_labeled(), rejected]}))
        self.assertEqual(res["reason"], "rejected_label_present")

    def test_required_binding_text_must_be_in_pr_body(self):
        text = f"HOSTINGER_SOURCE_SHA={SHA}"
        missing = gate.authorize(**_case(require_text=text, body_by_pr={10: "sin vínculo"}))
        self.assertEqual(missing["reason"], "required_binding_text_missing")
        present = gate.authorize(**_case(require_text=text, body_by_pr={10: f"x {text} y"}))
        self.assertTrue(present["ok"], present)


class ProductionPathsTest(unittest.TestCase):
    def test_production_paths_are_detected(self):
        hits = gate.touches_production([
            "pmoa/jarvis_server.py", "README.md", "jarvis/index.html",
            ".github/workflows/pmoa-auto-merge.yml", "pmoa/scripts/approvals.py",
        ])
        self.assertEqual(hits, [".github/workflows/pmoa-auto-merge.yml", "jarvis/index.html", "pmoa/jarvis_server.py"])

    def test_non_production_paths_are_not_flagged(self):
        self.assertEqual(gate.touches_production(["pmoa/tests/test_x.py", "docs/a.md"]), [])

    def test_prefix_must_match_a_real_boundary(self):
        # "jarvis/" must not match a file that merely starts with "jarvisx".
        self.assertEqual(gate.touches_production(["jarvisx/notes.md"]), [])

    def test_touches_production_covers_dockerfile_metadata_deliverables_and_dependencies(self):
        paths = [
            "docs/commercial/cartera-20-pilotos.json",
            "docs/data-library/catalog.json",
            "docs/coipo-maintenance.json",
            "playbook/functional-capability-registry.json",
            "pmoa/deliverables/opp-hec-healtheye-qxflow/opportunity-brief.md",
            "pmoa/capataz.py",
            "pmoa/continuity.py",
            "pmoa/scripts/hostinger_transaction.sh",
        ]
        self.assertEqual(gate.touches_production(paths), sorted(paths))


if __name__ == "__main__":
    unittest.main()
