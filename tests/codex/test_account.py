"""Two independent installations use owner consent without a local grant."""
import json
import unittest

from tests.autosave import (ACCESS, CONTEXT, MID, RECORD, SESSION, account_save, approval, approved,
                            readback, result, save_and_check, setup_pair)
from tests.denials import RETRY, UNCLEARED, stalled


class AccountAutosave(unittest.TestCase):
    def setUp(self):
        self.x, _ = setup_pair(self)
        _, self.c = setup_pair(self)

    def test_advice_without_edits_is_saved_once_and_keeps_the_edit_limit(self):
        for client in (self.x, self.c):
            with self.subTest(client=client.identity["agent"]):
                # A refusal and an ordinary question open nothing.
                client.lab.event("SessionStart", source="startup")
                for text in ("코드 수정 없이 캐시 구조를 검토해줘. 저장하지 마", "캐시 상태 어때?"):
                    self.assertNotIn("autosave", str(client.submit(text)))
                    self.assertFalse(client.lab.state()["active"])
                approved(client, prompt="코드 수정 없이 캐시 구조를 검토해줘")
                self.assertIn("Do not edit files", str(client.submit("캐시 설계에 대해 의견만 줘")))
                approved(client, prompt="코드 수정 없이 캐시 구조를 검토해줘")
                self.assertIn("memory_save once", client.finish())
                save_and_check(client, result(client.identity["agent"], client.identity["device"]))
                # The finished work does not turn small talk into a record.
                self.assertNotIn("autosave", str(client.submit("Opinion only: what lunch should I get?")))
                self.assertFalse(client.lab.state()["active"])
                self.assertIn("Check account autosave", str(client.submit("로그인 구조를 검토해줘")))

    def test_short_approval_continues_the_goal_and_can_be_saved(self):
        for client in (self.x, self.c):
            with self.subTest(client=client.identity["agent"]):
                client.lab.event("SessionStart", source="startup")
                self.assertNotIn("autosave", str(client.submit("진행해.")))
                approved(client)
                self.assertNotIn("autosave", str(client.submit("고마워")))
                approved(client, prompt="진행해.")
                self.assertIn("memory_save once", client.finish())
                save_and_check(client, result(client.identity["agent"], client.identity["device"]))

    def test_paused_finish_names_the_missing_step_and_can_be_repeated(self):
        for client in (self.x, self.c):
            with self.subTest(client=client.identity["agent"]):
                client.lab.event("SessionStart", source="startup")
                client.submit("Fix the memory bug")
                client.lab.checkpoint("begin", title="Repair memory", goal="Verify access", plan="Run tests")
                notice = client.finish()
                self.assertIn("Call memory_projects", notice)
                self.assertFalse(list(client.store.glob("*/*.json")))
                client.call("projects", {}, approval(client))
                notice = client.finish()
                self.assertIn("Call memory_context for project=alpha shared=false", notice)
                self.assertNotIn("Do not start another write", notice)
                self.assertFalse(list(client.store.glob("*/*.json")))
                client.call("context", CONTEXT, dict(memories=[]))
                self.assertIn("memory_save once", client.finish())
                save_and_check(client, result(client.identity["agent"], client.identity["device"]))
                # A prompt that opened no autosave cannot be repaired by another call.
                client.submit("Fix the memory bug. Do not save")
                client.lab.checkpoint("begin", title="Repair memory", goal="Verify access", plan="Run tests")
                notice = client.finish()
                self.assertIn("This request did not open autosave", notice)
                self.assertNotIn("Call memory_", notice)

    def test_refused_access_is_not_checked_again_and_a_new_request_is(self):
        for client in (self.x, self.c):
            other = dict(ACCESS, projects=["beta"], project_access=[dict(ACCESS["project_access"][0], project="beta")])
            for name, access, context in (("project", other, None), ("mode", dict(approval(client), mode="shared"), None),
                                          ("context", approval(client), dict(memories="invalid"))):
                with self.subTest(client=client.identity["agent"], refused=name):
                    client.lab.event("SessionStart", source="startup")
                    client.submit("Fix the memory bug")
                    client.lab.checkpoint("begin", title="Repair memory", goal="Verify access", plan="Run tests")
                    client.call("projects", {}, access)
                    if context:
                        client.call("context", CONTEXT, context)
                    for _ in range(2):
                        notice = client.finish()
                        self.assertIn("Keep the checkpoint local and review status", notice)
                        self.assertNotIn("Call memory_", notice)
                    self.assertFalse(list(client.store.glob("*/*.json")))
            # Earlier success does not cover a new request. Its first check is still missing.
            approved(client)
            client.submit("Fix the memory bug")
            client.lab.checkpoint("begin", title="Repair memory", goal="Verify access", plan="Run tests")
            self.assertIn("Call memory_projects, then memory_context", client.finish())

    def test_status_shows_that_the_account_decides(self):
        for client in (self.x, self.c):
            with self.subTest(client=client.identity["agent"]):
                approved(client)
                doc = json.loads(client.lab.manage("doctor", "--json"))
                self.assertEqual((doc["personal_autosave"], doc["account_autosave"]), ("uses-account", "check-at-runtime"))
                notice = str(client.lab.checkpoint("status"))
                self.assertIn("uses-account", notice)
                client.lab.manage("autosave", "--disable", "--apply")
                doc = json.loads(client.lab.manage("doctor", "--json"))
                self.assertEqual((doc["personal_autosave"], doc["account_autosave"]), ("off", "off"))

    def held(self, client, text, args, *where, **when):
        with stalled(client.lab, *where, **when):
            reply = client.lab.event("PreToolUse", **client.envelope("save", args))["hookSpecificOutput"]
        self.assertEqual(reply["permissionDecision"], "deny")
        self.assertIn(text, reply["permissionDecisionReason"])

    def test_unsent_autosave_releases_its_reservation_and_can_be_retried(self):
        for client in (self.x, self.c):
            approved(client)
            client.finish()
            args, before = account_save(client), client.lab.state()
            # After the first and the last reservation update, and after the state rename.
            for where, first in (("/autosave/", 1), ("/autosave/", 3), ("/state.json", 1)):
                with self.subTest(client=client.identity["agent"], where=where, first=first):
                    self.held(client, RETRY, args, where, first, first)
                    self.assertEqual(client.lab.state(), before)
                    rows = [json.loads(path.read_text()) for path in client.store.glob("*/*.json")]
                    self.assertEqual([row["state"] for row in rows], ["reserved"] * 3)
            save_and_check(client, result(client.identity["agent"], client.identity["device"]))

    def test_uncleared_autosave_can_be_cancelled_and_saved_again(self):
        for client in (self.x, self.c):
            for where in ("/autosave/", "/state.json"):
                with self.subTest(client=client.identity["agent"], where=where):
                    approved(client)
                    client.finish()
                    self.held(client, UNCLEARED, account_save(client), where, 1, 99)
                    reply = client.lab.checkpoint("cancel-save", why="Request was never sent")
                    self.assertIn("Cleared local attempt", str(reply))
                    self.assertFalse(list(client.store.glob("*/*.json")))
            approved(client)
            self.assertIn("memory_save once", client.finish())
            save_and_check(client, result(client.identity["agent"], client.identity["device"]))

    def test_late_retry_never_releases_a_dispatched_autosave(self):
        for client in (self.x, self.c):
            with self.subTest(client=client.identity["agent"]):
                approved(client)
                client.finish()
                args = account_save(client)
                client.pre(client.envelope("save", args))
                before = client.lab.state()
                with stalled(client.lab):
                    client.denied("save", args)
                client.denied("save", args)
                self.assertEqual(client.lab.state(), before)
                rows = [json.loads(path.read_text()) for path in client.store.glob("*/*.json")]
                self.assertEqual([row["state"] for row in rows], ["sent"] * 3)

    def test_autosave_duplicate_accepts_union_only_after_requested_refs_return(self):
        from tests.autosave import reference_links
        for client in (self.x, self.c):
            approved(client)
            refs = ["pr:28", "file:/etc/example/client.key", r"file:C:\Lab\Credentials\auth.json"]
            record = dict(RECORD, refs=refs)
            hint = client.finish(record)
            self.assertIn("refs=", hint)
            client.denied("save", account_save(client))
            proof = result(duplicate=not client.x)
            reply = client.call("save", account_save(client, record), proof)
            self.assertIn("memory_get", reply)
            obj = readback(proof)
            obj["links"] += reference_links(refs + ["pr:29"])
            reply = client.call("get", dict(project="alpha", id=MID), obj)
            self.assertIn("autosave verified" if client.x else "Existing record verified", reply)
            self.assertEqual(client.lab.state()["outcome"], "complete")
            self.assertNotIn("client.key", str(client.lab.state()))

    def test_exact_batch_proof_checks_the_original_session_for_an_account_duplicate(self):
        from tests.autosave import reference_links
        for client in (self.x, self.c):
            approved(client)
            refs = [f"pr:{i}" for i in range(1, 16)] + ["file:/etc/example/.env"]
            record = dict(RECORD, refs=refs)
            client.finish(record)
            proof = result(duplicate=not client.x)
            msg = client.call("save", account_save(client, record), proof)
            self.assertIn("matched_refs", msg)
            get = dict(project="alpha", id=MID, refs=refs)
            client.denied("get", dict(get, refs=refs[:-1]))
            client.denied("get", dict(get, id="mem-" + "c" * 32))
            item = readback(proof)
            item["links"] += reference_links([f"pr:{i}" for i in range(100, 199)])
            targets = [row["target"] for row in reference_links(refs)]
            hint = client.call("get", dict(project="alpha", id=MID), item)
            self.assertIn("exact refs", hint)
            client.call("get", get, dict(item, matched_refs=targets[:-1]))
            self.assertIn("pending_save", client.lab.state())
            # A malformed targeted response suspends automatic permission.
            # Only read back the original with explicit approval.
            wrong = dict(item, links=item["links"][1:], matched_refs=targets)
            self.assertNotIn("autosave verified", client.call("get", get, wrong, automatic=False))
            self.assertIn("pending_save", client.lab.state())
            msg = client.call("get", get, dict(item, matched_refs=targets), automatic=False)
            self.assertIn("autosave verified" if client.x else "Existing record verified", msg)
            self.assertEqual(client.lab.state()["outcome"], "complete")
            self.assertNotIn("pending_save", client.lab.state())
            self.assertNotIn("/etc/example/.env", str(client.lab.state()))

    def test_missing_reference_on_get_does_not_confirm(self):
        client = self.x
        approved(client)
        record = dict(RECORD, refs=["file:/etc/example/.env", "pr:28"])
        client.finish(record)
        proof = result()
        client.call("save", account_save(client, record), proof)
        reply = client.call("get", dict(project="alpha", id=MID), readback(proof))
        self.assertNotIn("autosave verified", reply)
        self.assertIn("pending_save", client.lab.state())
        self.assertNotEqual(client.lab.state()["outcome"], "complete")

    def test_account_summary_only_is_decided_before_save_and_bound_to_the_same_request(self):
        for client, flag in ((self.x, None), (self.c, "true")):
            approved(client, references=flag)
            full = dict(RECORD, refs=["pr:42", "file:/etc/example/auth.json"])
            hint = client.finish(full)
            self.assertIn("without refs", hint)
            self.assertIn("References omitted", hint)
            self.assertNotIn("auth.json", hint)
            original = account_save(client)
            self.assertNotIn("refs", original)
            self.assertNotIn("refs=", client.finish(full))
            self.assertEqual(original, account_save(client))
            client.denied("save", account_save(client, full))
            client.denied("save", dict(original, content="Unreviewed change"))
            proof = result(duplicate=not client.x)
            self.assertIn("memory_get", client.call("save", original, proof))
            client.denied("save", original)
            msg = client.call("get", dict(project="alpha", id=MID), readback(proof))
            self.assertIn("References omitted", msg)
            self.assertIn("References omitted", client.last_notice)
            self.assertEqual(client.lab.state()["outcome"], "complete")

    def test_show_account_link_is_read_only(self):
        for client in (self.x, self.c):
            url = client.configure("--account").splitlines()[-1]
            self.assertTrue(url.startswith("https://") and url.endswith("/oauth/personal-autosave"))
            client.configure("--account", "--apply", ok=False)
            self.assertFalse(client.store.exists())

    def test_two_homes_share_only_the_server_decision(self):
        x, c = self.x, self.c
        self.assertNotEqual(x.lab.home, c.lab.home)
        self.assertEqual((x.lab.plugin / "hooks/account.py").read_bytes(),
                         (c.lab.plugin / "hooks/account.py").read_bytes())
        for client in (x, c):
            self.assertFalse(client.store.exists())
            self.assertEqual(json.loads(client.lab.manage("doctor", "--json"))["account_autosave"], "check-at-runtime")
            approved(client, prompt="그럼 beta.10은 추천한 방식으로 진행해줘. 개인 메모리가 중복 없이 자동으로 저장되게")
            client.denied("save", dict(client.identity, **RECORD, scope="personal", request_id="pa-"+"a"*32))
        alternate = dict(RECORD, title="Equivalent result", content="REUSE the verified result across requests!")
        for client, record in ((x, RECORD), (c, alternate)):
            hint = client.finish(record)
            self.assertIn("memory_save once", hint)
            self.assertIn("start_request_id=zp-", hint)
            self.assertNotIn("memory_session_start once", hint)
            for k in ("request_id", "start_request_id", "autosave_revision"):
                self.assertIn(f"{k}={account_save(client, record)[k]}", hint)
            client.denied("session_start", client.start_args())
            for change in (dict(autosave_revision="b"*64), dict(session_id=SESSION), dict(agent="alien"),
                           dict(start_request_id="zp-"+"d"*32), dict(content="Unsafe change"), dict(scope="shared")):
                client.denied("save", account_save(client, record) | change)
        save_and_check(x, result())
        save_and_check(c, result(duplicate=True), alternate)
        self.assertEqual(x.lab.state()["memory"]["id"], SESSION)
        self.assertFalse(c.lab.state()["memory"].get("id"))
        self.assertEqual(c.lab.state()["checks"]["memory"], "unchanged")
        self.assertFalse(list(x.store.glob("consent-*.json")))
        self.assertFalse(list(c.store.glob("consent-*.json")))

    def test_account_priority_over_local_consent_and_missing_fields(self):
        for client in (self.x, self.c):
            client.configure("--enable", "--apply")
            for grant in (approval(client, state="disabled", eligible=False),
                          approval(client, eligible=False), approval(client, agent="alien"),
                          approval(client, revision=""), approval(client, state="unset", revision=None),
                          dict(ACCESS, personal_autosave=None),
                          dict(approval(client), project_access=ACCESS["project_access"]), ACCESS):
                client.lab.event("SessionStart", source="startup")
                self.assertNotIn("Personal autosave approved", str(client.submit()))
                client.lab.checkpoint("begin", title="Confirm account", goal="Verify", plan="Check response")
                self.assertIn("Do not autosave", client.call("projects", {}, grant))
                client.call("context", CONTEXT, dict(memories=[]), automatic=False)
                self.assertIn("paused", client.finish())
                self.assertNotIn("automatic_save", client.lab.state())

    def test_local_opt_out_and_restore_inheritance(self):
        for client in (self.x, self.c):
            client.configure("--disable", "--apply")
            self.assertNotIn("account autosave", str(client.begin(enabled=False)))
            client.access(automatic=False, grant=approval(client))
            self.assertIn("paused", client.finish())
            client.configure("--inherit", "--apply")
            approved(client)
            self.assertIn("memory_save once", client.finish())

    def test_old_checkout_waits_for_account_and_cannot_override_its_decision(self):
        for client in (self.x, self.c):
            client.configure("--enable", "--apply")
            approved(client)
            self.assertIn("autosave_revision=", client.finish())
            client.configure("--enable", "--apply", ok=False)
            client.configure("--disable", "--apply")
            self.assertIn("paused", client.finish())
            self.assertEqual(client.status(), "off")

    def test_revocation_or_approval_rotation_after_review(self):
        for client in (self.x, self.c):
            approved(client)
            client.finish()
            save = account_save(client)
            client.call("projects", {}, approval(client, revision="f"*64))
            client.call("context", CONTEXT, dict(memories=[]))
            client.denied("save", save)
            client.denied("save", dict(save, autosave_revision="f"*64))
            self.assertNotIn("pending_save", client.lab.state())

    def test_lost_reply_uses_the_same_request_for_read_only_recovery(self):
        for client in (self.x, self.c):
            approved(client)
            client.finish()
            original = account_save(client)
            client.pre(client.envelope("save", original))
            client.lab.event("Interrupt")
            client.lab.event("SessionStart", source="resume")
            client.submit()
            client.access(automatic=False, grant=approval(client, state="disabled", eligible=False))
            self.assertIn("autosave_request_id=" + original["request_id"], str(client.lab.checkpoint("status")))
            row = dict(project="alpha", id=MID)
            client.call("search", dict(CONTEXT, query="retries"), dict(memories=[row]), automatic=False)
            client.denied("get", dict(row, autosave_request_id="pa-" + "b"*32))
            query = dict(row, autosave_request_id=original["request_id"])
            proof = result(duplicate=not client.x)
            detail = readback(proof)
            for invalid in (detail, dict(detail, autosave_receipt=proof, links=[])):
                reply = client.call("get", query, invalid, automatic=False)
                self.assertIn("does not verify", reply)
                self.assertIn("pending_save", client.lab.state())
            reply = client.call("get", query, dict(detail, autosave_receipt=proof), automatic=False)
            self.assertIn("verified", reply)
            self.assertNotIn("pending_save", client.lab.state())
            self.assertEqual(client.lab.state()["memory"].get("id"), SESSION if client.x else None)
            client.denied("get", query)
            client.denied("save", original)

    def test_lost_reply_can_check_only_the_original_references_for_a_recalled_id(self):
        for client in (self.x, self.c):
            approved(client)
            refs = ["pr:42", "file:/workspace/.env"]
            record = dict(RECORD, refs=refs)
            client.finish(record)
            original = account_save(client, record)
            client.pre(client.envelope("save", original))
            client.lab.event("Interrupt")
            client.lab.event("SessionStart", source="resume")
            client.submit()
            grant = approval(client, state="disabled", eligible=False)
            client.access(automatic=False, grant=grant)
            row = dict(project="alpha", id=MID)
            query = dict(row, refs=refs, autosave_request_id=original["request_id"])
            client.denied("get", query)
            client.access(automatic=False, grant=dict(grant, personal_references=True))
            client.denied("get", query)
            client.call("search", dict(CONTEXT, query="retries"), dict(memories=[row]), automatic=False)
            client.denied("get", dict(query, refs=refs[:1]))
            client.denied("get", dict(query, autosave_request_id="pa-" + "e" * 32))
            proof = result(duplicate=not client.x)
            detail = dict(readback(proof), matched_refs=["pr:alpha:42", "file:alpha:/workspace/.env"])
            client.call("get", query, detail, automatic=False)
            self.assertIn("pending_save", client.lab.state())
            msg = client.call("get", query, dict(detail, autosave_receipt=proof), automatic=False)
            self.assertIn("verified", msg)
            self.assertNotIn("pending_save", client.lab.state())
            self.assertNotIn("/workspace/.env", str(client.lab.state()))
            client.denied("save", original)

    def test_mismatched_duplicate_and_link_cannot_complete(self):
        for client in (self.x, self.c):
            approved(client)
            client.finish()
            wrong = dict(RECORD, content="This is a different outcome.")
            proof = result(duplicate=True, record=wrong)
            client.call("save", account_save(client), proof)
            client.call("get", dict(project="alpha", id=MID), readback(proof, wrong))
            self.assertIn("pending_save", client.lab.state())
            self.assertNotIn("verified", client.lab.state()["memory"])
            client.denied("save", account_save(client))

    def test_open_session_is_reused_and_no_second_request_on_replay(self):
        c = self.c
        approved(c)
        c.finish()
        save_and_check(c, result("claude", "workstation"))
        c.submit("Fix the memory save handler")
        c.lab.checkpoint("begin", title="Repair storage", goal="Verify access", plan="Run tests")
        c.call("projects", {}, approval(c))
        c.call("context", CONTEXT, dict(memories=[]))
        record = dict(RECORD, content="Another verified result.", title="One more outcome")
        hint = c.finish(record)
        self.assertIn("session_id="+SESSION, hint)
        self.assertNotIn("start_request_id", hint)
        save_and_check(c, result("claude", "workstation", record, mid="mem-"+"f"*32), record, record)
