"""Tests for the pure read-only Pantry goal and PR evidence helper."""
import copy
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
HANDOFF = ROOT / "plugins/codex/zeta4g-pantry/skills/handoff"
HELPER = HANDOFF / "contract.py"
SPEC = importlib.util.spec_from_file_location("pantry_contract", HELPER)
CONTRACT = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CONTRACT)
TARGET = "a" * 40


def proposed():
    doc = (HANDOFF / "GOAL-CONTRACT.md").read_text()
    return json.loads(re.search(r"```json\n(.+?)\n```", doc, re.S).group(1))


def completed():
    raw = proposed()
    raw["revision"] = TARGET
    for c in raw["acceptance"] + raw["tasks"][0]["criteria"]:
        c["status"] = "passed"
        c["evidence"] = [{"kind": c["kind"], "revision": TARGET,
                          "source": f"artifact:proof/{c['id']}",
                          "observed": "Observed expected result", "verdict": "pass", "checkout": "clean"}]
    return raw


def example_chain():
    project, num = "example", 7
    anchor = f"pr:{project}:{num}"
    ids = ["mem-" + str(i) * 32 for i in range(1, 4)]
    memories = [{"project": project, "status": "active", "id": mid,
                 "scope": "personal", "title": role, "content": "Synthetic evidence"}
                for mid, role in zip(ids, CONTRACT.ROLES)]
    records = {}
    for i, (role, memory) in enumerate(zip(CONTRACT.ROLES, memories)):
        links = [{"direction": "out", "relation": "REFERENCES", "target": anchor},
                 {"direction": "out", "relation": "REFERENCES", "target": f"commit:{project}:{TARGET}"}]
        if i < 2:
            links.append({"direction": "out", "relation": "RELATED_TO", "target": ids[i + 1]})
        records[role] = {"items": [{"memory": copy.deepcopy(memory), "links": links}]}
    paths = [dict(nodes=[dict(artifact=anchor), m], relations=["REFERENCES"], directions=["in"]) for m in memories]
    return {"project": project, "repository": "example/demo", "pr_number": num, "pr_head": TARGET,
            "pr_source": {"repository": "example/demo", "number": num, "head": TARGET}, "records": records,
            "lookup": {"paths": paths, "has_more": False}}


class ContractTests(unittest.TestCase):
    def test_documented_proposal_can_start_but_is_not_complete(self):
        result = CONTRACT.validate_contract(proposed())
        self.assertTrue(result["ready_for_execution"])
        self.assertFalse(result["completion_evidence_present"])
        self.assertEqual(result["unfinished_criteria"], ["error-state", "outcome"])

    def test_next_handoff_preserves_reason_and_does_not_skip_dependencies(self):
        raw = proposed()
        task = raw["tasks"][0]
        follow = copy.deepcopy(task)
        follow.update(id="follow", depends_on=[task["id"]])
        follow["criteria"][0].update(id="follow-check")
        raw["tasks"].insert(0, follow)
        result = CONTRACT.validate_contract(raw)["handoff"]
        self.assertEqual(result["candidate_task"]["id"], "reconnect")
        self.assertEqual(result["decisions"][0]["why"], raw["decisions"][0]["why"])
        self.assertTrue(result["draft_only"])
        raw["blockers"].append({"question": "Publish?", "reason": "External action", "resolution": None})
        result = CONTRACT.validate_contract(raw)["handoff"]
        self.assertEqual(result["action"], "resolve_blocker")
        self.assertIsNone(result["candidate_task"])

    def test_micro_pass_does_not_close_unverified_macro(self):
        raw = completed()
        raw["acceptance"][0]["status"] = "pending"
        result = CONTRACT.validate_contract(raw)
        self.assertFalse(result["completion_evidence_present"])
        self.assertEqual(result["handoff"]["action"], "verify_outcome")
        self.assertIsNone(result["handoff"]["candidate_task"])

    def test_same_revision_evidence_and_reason_can_finish(self):
        self.assertTrue(CONTRACT.validate_contract(completed())["completion_evidence_present"])

    def test_pass_needs_evidence_type_and_exact_revision(self):
        for edit in ({"kind": "ci"}, {"revision": "b" * 40}, {"verdict": "fail"}, {"checkout": "dirty"}, {"checkout": "unknown"}):
            with self.subTest(edit=edit):
                raw = completed()
                raw["acceptance"][0]["evidence"][0].update(edit)
                with self.assertRaises(CONTRACT.Invalid):
                    CONTRACT.validate_contract(raw)

    def test_unconfirmed_criteria_do_not_authorize_a_next_task(self):
        raw = proposed()
        raw["acceptance"][0]["requires_confirmation"] = True
        result = CONTRACT.validate_contract(raw)
        self.assertEqual(result["unsettled_criteria"], ["outcome"])
        self.assertIsNone(result["handoff"]["candidate_task"])
        raw["acceptance"][0]["basis"] = "user-confirmed"
        self.assertIsNotNone(CONTRACT.validate_contract(raw)["handoff"]["candidate_task"])

    def test_current_revision_input_rejects_stale_handoff(self):
        with self.assertRaisesRegex(CONTRACT.Invalid, "differs from the observed checkout"):
            CONTRACT.validate_contract(completed(), "b" * 40)
        self.assertTrue(CONTRACT.validate_contract(completed(), TARGET)["completion_evidence_present"])

    def test_conflicting_same_revision_result_cannot_pass(self):
        raw = completed()
        evidence = raw["acceptance"][0]["evidence"]
        evidence.append(dict(evidence[0], verdict="fail"))
        with self.assertRaisesRegex(CONTRACT.Invalid, "contradictory"):
            CONTRACT.validate_contract(raw)

    def test_blocker_pending_skipped_and_missing_rationale_not_complete(self):
        cases = [
            lambda p: p["blockers"].append({"question": "May we publish?", "reason": "External effect", "resolution": None}),
            lambda p: p["acceptance"][0].update(status="skipped"),
            lambda p: p["decisions"].clear(),
        ]
        for change in cases:
            raw = completed()
            change(raw)
            self.assertFalse(CONTRACT.validate_contract(raw)["completion_evidence_present"])

    def test_bad_dependency_and_undefined_macro_are_rejected(self):
        for change in (
            {"depends_on": ["reconnect"]}, {"depends_on": ["missing"]}, {"acceptance_ids": ["missing"]},
        ):
            with self.subTest(change=change):
                raw = proposed()
                raw["tasks"][0].update(change)
                with self.assertRaises(CONTRACT.Invalid):
                    CONTRACT.validate_contract(raw)

    def test_duplicate_criterion_and_uncovered_macro_are_rejected(self):
        for macro in ("outcome", "different"):
            raw = proposed()
            raw["acceptance"].append(dict(raw["acceptance"][0], id=macro))
            with self.assertRaises(CONTRACT.Invalid):
                CONTRACT.validate_contract(raw)

    def test_link_rejects_userinfo_and_nonportable_paths(self):
        for uri in ("https://user:secret@example.org/a", "https://example.org/?token=secret",
                    "artifact:/var/tmp/scope.txt", "artifact:a/../../b", "file:/tmp/run"):
            raw = completed()
            raw["acceptance"][0]["evidence"][0]["source"] = uri
            with self.assertRaises(CONTRACT.Invalid):
                CONTRACT.validate_contract(raw)

    def test_chain_requires_all_roles_and_exact_pr_and_never_infers_causality(self):
        raw = example_chain()
        result = CONTRACT.validate_chain(raw)
        self.assertEqual(result["readback_count"], 3)
        self.assertFalse(result["causality_inferred"])
        for broken in ("wrong_pr", "direction", "scope", "missing_row", "multiple", "edge", "inactive", "foreign", "incomplete", "missing_pr_link", "reuse", "wrong_repo", "changed_head"):
            data = example_chain()
            if broken == "wrong_pr":
                data["lookup"]["paths"][0]["nodes"][0]["artifact"] = "pr:example:77"
            elif broken == "direction":
                data["lookup"]["paths"][0]["directions"] = ["out"]
            elif broken == "scope":
                data["lookup"]["paths"][0]["nodes"][1]["scope"] = "shared"
            elif broken == "missing_row":
                data["records"]["review"]["items"] = [None]
            elif broken == "multiple":
                data["records"]["review"]["items"] *= 2
            elif broken == "edge":
                data["records"]["review"]["items"][0]["links"].pop()
            elif broken == "wrong_repo":
                data["pr_source"]["repository"] = "other/demo"
            elif broken == "changed_head":
                data["pr_head"] = data["pr_source"]["head"] = "b" * 40
            elif broken == "inactive":
                data["records"]["review"]["items"][0]["memory"]["status"] = "archived"
            elif broken == "foreign":
                data["records"]["implementation"]["items"][0]["memory"]["project"] = "foreign"
            elif broken == "incomplete":
                data["lookup"]["has_more"] = True
            elif broken == "missing_pr_link":
                data["records"]["implementation"]["items"][0]["links"].pop(0)
            else:
                data["records"]["verification"] = data["records"]["implementation"]
            with self.subTest(broken=broken), self.assertRaises(CONTRACT.Invalid):
                CONTRACT.validate_chain(data)

    def test_cli_reports_unfinished_without_executing_untrusted_checks(self):
        with tempfile.TemporaryDirectory() as folder:
            d = Path(folder)
            marker = d / "side-effect"
            f = d / "plan.json"
            raw = proposed()
            raw["tasks"][0]["criteria"][0]["check"] = f"touch {marker}"
            f.write_text(json.dumps(raw))
            out = subprocess.run([sys.executable, "-I", "-B", str(HELPER), "plan", str(f), "--require-complete"],
                                 capture_output=True, text=True)
            self.assertEqual(out.returncode, 1, out.stderr)
            self.assertFalse(marker.exists())
            self.assertFalse(json.loads(out.stdout)["completion_evidence_present"])

    def test_complete_cli_demands_external_checkout_sha(self):
        with tempfile.TemporaryDirectory() as folder:
            f = Path(folder) / "ready.json"
            f.write_text(json.dumps(completed()))
            cmd = [sys.executable, "-I", "-B", str(HELPER), "plan", str(f), "--require-complete"]
            missing = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(missing.returncode, 2)
            self.assertIn("independently observed", missing.stderr)
            good = subprocess.run(cmd + ["--current-revision", TARGET], capture_output=True, text=True)
            self.assertEqual(good.returncode, 0, good.stderr)
            self.assertTrue(json.loads(good.stdout)["completion_evidence_present"])

    def test_cli_rejects_duplicate_json_keys_and_overflow(self):
        with tempfile.TemporaryDirectory() as folder:
            f = Path(folder) / "bad.json"
            cmd = [sys.executable, "-I", "-B", str(HELPER), "plan", str(f)]
            for blob in ('{"version":1,"version":1}', " " * (CONTRACT.CAP + 1)):
                f.write_text(blob)
                out = subprocess.run(cmd, capture_output=True, text=True)
                self.assertEqual(out.returncode, 2, out.stdout + out.stderr)
                self.assertEqual(out.stdout, "")

    def test_project_underscore_and_personal_pr_anchors(self):
        raw = completed()
        raw["project"] = "my_project"
        self.assertTrue(CONTRACT.validate_contract(raw)["completion_evidence_present"])
        chain = example_chain()
        anchor = "pr:my_project:7"
        commit = f"commit:my_project:{TARGET}"
        chain["project"] = "my_project"
        for path in chain["lookup"]["paths"]:
            path["nodes"][0]["artifact"] = anchor
            path["nodes"][1]["project"] = "my_project"
        for result in chain["records"].values():
            rec, = result["items"]
            rec["memory"]["project"] = "my_project"
            rec["links"][0]["target"] = anchor
            rec["links"][1]["target"] = commit
        self.assertEqual(CONTRACT.validate_chain(chain)["readback_count"], 3)
        # Mismatched commit anchor scope must fail.
        broken = copy.deepcopy(chain)
        broken["records"]["implementation"]["items"][0]["links"][1]["target"] = f"commit:other:{TARGET}"
        with self.assertRaises(CONTRACT.Invalid):
            CONTRACT.validate_chain(broken)
        # Invalid project names are still rejected.
        bad_plan = completed()
        bad_plan["project"] = "My_Project"
        with self.assertRaises(CONTRACT.Invalid):
            CONTRACT.validate_contract(bad_plan)
