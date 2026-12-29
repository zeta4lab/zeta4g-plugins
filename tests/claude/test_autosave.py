"""The native approval is pinned to a validated prompt and a specific reviewed save."""
from concurrent.futures import ThreadPoolExecutor
import json
import stat
import unittest
import uuid

from tests.autosave import ACCESS, CONTEXT, FINISH, LINK, MID, RECORD, SESSION, setup_pair
from .lab import CONSENT, OAUTH


class PersonalAutosave(unittest.TestCase):
    def setUp(self):
        self.x, self.c = setup_pair(self)
        self.c.configure("--enable", "--both", "--apply")

    def test_single_use_permission_then_reuse_session_and_deduplicate(self):
        c = self.c
        c.begin()
        c.access()
        self.assertIn(c.start_args()["request_id"], c.finish())
        c.start()
        args = c.save_args()
        self.assertNotIn(RECORD["content"], str(c.lab.state()))
        for change in (dict(scope="shared"), dict(content="Do something else"),
                       dict(title="Different title"), dict(type="task"), dict(request_id="other"),
                       dict(refs=[]), dict(agent="codex"), dict(device="other")):
            c.denied("save", args | change)
        event = c.envelope("save", args)
        with ThreadPoolExecutor(max_workers=4) as pool:
            replies = list(pool.map(lambda _: c.lab.event("PreToolUse", **event), range(4)))
        decisions = [r["hookSpecificOutput"]["permissionDecision"] for r in replies]
        self.assertEqual(decisions.count("allow"), 1)
        self.assertEqual(decisions.count("deny"), 3)
        self.assertIn("memory_get", c.post(event, dict(id=MID)))
        c.verify()
        c.lab.event("PreCompact", trigger="auto")
        for source in ("compact", "resume"):
            c.lab.event("SessionStart", source=source)
            self.assertFalse(c.lab.submit())
        c.begin()
        c.access()
        self.assertIn("Already verified", c.finish(dict(RECORD, content=RECORD["content"].swapcase())))
        self.assertNotIn("automatic_save", c.lab.state())
        c.denied("save", args)
        c.submit("Review the API tests")
        c.lab.begin()
        c.access()
        other = dict(RECORD, title="Another change", content="The API tests check the new behavior.")
        message = c.finish(other)
        self.assertIn("memory_save once", message)
        self.assertNotIn("session_start", message)
        self.assertEqual(c.save_args(other)["session_id"], SESSION)
        self.assertNotEqual(args["request_id"], c.save_args(other)["request_id"])

    def test_pr_review_starts_development_but_a_pr_look_up_only_gets_a_title(self):
        lab = self.c.lab
        for text, name, develops in (("Review PR #23", "#23 Code Review", True),
                                     ("PR #23 점검해 줘", "#23 검증", True),
                                     ("PR #23 확인해 줘", "#23 확인", False),
                                     ("Check PR #23", "#23 Check", False)):
            with self.subTest(text):
                lab.sid = str(uuid.uuid4())
                lab.event("SessionStart", source="startup")
                output = self.c.submit(text)["hookSpecificOutput"]
                state = lab.state()
                self.assertEqual(output["sessionTitle"], f"[Example] {name}")
                self.assertEqual(state["active"], develops)
                self.assertEqual("save_grant" in state, develops)
                self.assertEqual("Check account autosave" in output.get("additionalContext", ""), develops)
                # The next task keeps the title and may save in either case.
                lab.prompt = str(uuid.uuid4())
                output = lab.submit(session_title=output["sessionTitle"])["hookSpecificOutput"]
                self.assertNotIn("sessionTitle", output)
                self.assertIn("Check account autosave", output["additionalContext"])

    def test_failure_and_resume_reconcile_original_save_without_another_key(self):
        c, x = self.c, self.x
        c.begin()
        c.access()
        c.finish()
        c.start()
        args = c.save_args()
        ev = c.envelope("save", args)
        c.pre(ev)
        c.lab.event("Interrupt")
        c.lab.event("SessionStart", source="resume")
        c.submit()
        c.access(automatic=False)
        self.assertIn("pending_save", c.lab.state())
        c.denied("save", args | dict(request_id="other"))
        x.begin()
        x.access()
        self.assertIn("paused", x.finish())
        rows = [dict(project="alpha", id=MID)]
        c.call("search", dict(CONTEXT, query="retries"), dict(memories=rows), automatic=False)
        detail = dict(memory=dict(c.identity, **RECORD, scope="personal", id=MID, status="active"))
        answer = c.call("get", rows[0], dict(detail, links=[dict(LINK, target="ses-" + "e"*32)]),
                        automatic=False)
        self.assertIn("does not verify", answer)
        self.assertIn("pending_save", c.lab.state())
        self.assertIn("Original personal write verified",
                      c.call("get", rows[0], dict(detail, links=[LINK]), automatic=False))
        self.assertNotIn("pending_save", c.lab.state())
        self.assertIn("Already verified", x.finish())

    def test_connection_or_consent_drift_never_authorizes(self):
        c = self.c
        c.begin()
        c.access()
        c.finish()
        args = c.start_args()
        c.lab.oauth(oauth=dict(OAUTH, callbackPort=20002), headers=CONSENT)
        c.denied("session_start", args)
        c.configure("--disable", "--apply")
        c.lab.oauth(oauth=OAUTH, headers=CONSENT)
        c.denied("session_start", args)
        c.configure("--enable", "--apply")
        c.denied("session_start", args)
        self.assertNotIn("id", c.lab.state()["memory"])

    def test_receipt_privacy_and_changed_registration(self):
        c = self.c
        receipt, = c.store.iterdir()
        self.assertEqual(stat.S_IMODE(receipt.stat().st_mode), 0o600)
        receipt.chmod(0o644)
        self.assertEqual(c.status(), "review")
        c.configure("--enable", "--apply", ok=False)
        receipt.chmod(0o600)
        cfg = json.loads(c.lab.policy.read_bytes())
        cfg["repositories"][str(c.lab.repo)]["device"] = "other"
        c.lab.policy.write_text(json.dumps(cfg))
        self.assertEqual(c.status(), "review")
        c.begin(enabled=False)
        c.access(automatic=False)
        self.assertIn("paused", c.finish())

    def test_reviewed_record_is_required_and_unsafe_content_stays_local(self):
        c = self.c
        c.begin()
        c.access()
        for bad in ("password=private", "Contact me@invalid", "https://example.test", "011-1234-5678",
                    "Call /home/project", "Source\ncode", "Ａ＠Ｂ", "Bearer secret", "Prompt: raw",
                    "x" * 271):
            self.reject(dict(FINISH, record=dict(RECORD, content=bad)))
        for change in (dict(verification="failed"), dict(met=False), dict(reviewed=False),
                       dict(memory="unchanged", why="No record"), dict(record=dict(RECORD, refs=[])),
                       dict(record=dict(RECORD, type="preference"))):
            self.reject(dict(FINISH, record=RECORD) | change)
        self.assertIn("paused", c.finish(dict(RECORD, content="Fix the memory bug")))
        self.assertNotIn("automatic_save", c.lab.state())

    def reject(self, fields):
        lab = self.c.lab
        error = lab.run("python3", "-I", "-B", str(lab.plugin / "hooks/checkpoint.py"),
                        json.dumps(dict(stage="finish", **fields)), ok=False)
        self.assertIn("Invalid or sensitive checkpoint", error)

    def test_no_consent_for_other_types_of_prompt_or_missing_server_write(self):
        c = self.c
        c.lab.event("SessionStart", source="startup")
        for prompt in ("hello", "Explain how this works", "Optimize this prompt: Fix the API bug"):
            self.assertFalse(c.submit(prompt))
            c.access(automatic=False)
            c.lab.begin()
            self.assertIn("paused", c.finish())
        for denial in (dict(role="read"), dict(write_consent_required=True)):
            c.submit()
            c.lab.begin()
            c.access(grant=dict(ACCESS, project_access=[dict(ACCESS["project_access"][0], **denial)]))
            self.assertIn("paused", c.finish())
            c.denied("session_start", c.start_args())

    def test_honor_opt_out_and_scoped_recall_before_claim(self):
        c = self.c
        c.lab.event("SessionStart", source="startup")
        for prompt in ("Fix the memory bug with no autosave", "테스트 수정해줘. 메모리 저장은 제외해줘"):
            self.assertNotIn("Personal autosave approved", str(c.submit(prompt)))
            self.assertNotIn("save_grant", c.lab.state())
        c.begin()
        c.access()
        row = dict(project="alpha", id=MID)
        c.call("search", dict(CONTEXT, query="Fix the memory bug"), dict(memories=[]), automatic=False)
        c.call("search", dict(CONTEXT, query="retries"), dict(memories=[row]))
        detail = dict(c.identity, **RECORD, scope="personal", id=MID, status="active")
        c.call("get", row, dict(memory=detail))
        self.assertIn("Already verified", c.finish())
        self.assertNotIn("id", c.lab.state()["memory"])
        self.assertIn("paused", c.finish(dict(RECORD, title="Another title", content="Another body.")))

    def test_declined_attempt_can_be_released_only_before_receiving_an_id(self):
        x, c = self.x, self.c
        c.begin()
        c.access()
        c.finish()
        c.start()
        ev = c.envelope("save", c.save_args())
        c.pre(ev)
        self.assertIn("Cleared local attempt", c.lab.checkpoint("cancel-save", why="Declined before dispatch"))
        x.begin()
        x.access()
        self.assertIn("session_start once", x.finish())
        x.start()
        x.save()
        self.assertIn("No unconfirmed", str(x.lab.checkpoint("cancel-save", why="Attempt after receipt")))
        x.verify()
