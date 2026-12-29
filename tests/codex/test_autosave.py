"""Cross-client consent, single dispatch, matching readback and persistent deduplication."""
from concurrent.futures import ThreadPoolExecutor
import json
import shutil
import stat
import unittest

from tests import copy_tree
from tests.autosave import ACCESS, CONTEXT, MID, RECORD, SESSION, setup_pair


class PersonalAutosave(unittest.TestCase):
    def setUp(self):
        self.x, self.c = setup_pair(self)

    def test_personal_checkpoint_expands_files_and_requires_exact_readback(self):
        from tests.autosave import FINISH, LINK, reference_links
        for client in (self.x, self.c):
            if client.x:
                client.begin()
            else:
                lab = client.lab
                lab.event("SessionStart", source="startup")
                client.submit("Fix the credential parser")
                lab.checkpoint("begin", title="Repair parser", goal="Check labels", plan="Run tests")
            client.access(grant=dict(ACCESS, personal_references=True))
            lab = client.lab
            relative = "config/credentials.json"
            outside = "/etc/example/client.pem"
            record = dict(RECORD, content="Save tested references for " + client.identity["agent"],
                          refs=["pr:31", "file:.env"])
            if not client.x:
                # A separate outcome at the same checkout should get its own ledger entry.
                record["title"] = "Check file label"
            msg = lab.checkpoint("finish", files=[relative, outside, ".env"], record=record, **FINISH)
            refs = record["refs"] + ["file:" + str(lab.repo / ".env"), "file:" + relative,
                                    "file:" + str(lab.repo / relative), "file:" + outside]
            self.assertIn("refs=" + json.dumps(refs, separators=(",", ":")), str(msg))
            self.assertNotIn(outside, str(lab.state()["automatic_save"]))
            client.start()
            client.denied("save", client.save_args(record))
            client.denied("save", client.save_args(dict(record, refs=refs + ["pr:100"])))
            client.save(dict(record, refs=refs))
            item = dict(client.identity, **record, id=MID, scope="personal", status="active")
            item.pop("refs")
            client.denied("get", dict(project="alpha", id=MID, refs=["pr:99"]))
            matched = [row["target"] for row in reference_links(refs)]
            reply = client.call("get", dict(project="alpha", id=MID, refs=refs),
                                dict(memory=item, links=[LINK], matched_refs=matched))
            self.assertIn("autosave verified", reply)
            self.assertNotIn("References omitted", client.last_notice)
            self.assertEqual(lab.state()["outcome"], "complete")

    def test_old_server_gets_one_summary_even_with_checkpoint_files(self):
        from tests.autosave import FINISH
        for client, flag in ((self.x, {}), (self.c, {"personal_references": False})):
            client.lab.event("SessionStart", source="startup")
            agent = client.identity["agent"]
            client.submit("Fix the " + agent + " fixture")
            client.lab.checkpoint("begin", title="Check labels", goal="Review a change", plan="Test it")
            client.access(grant=dict(ACCESS, personal_references=True))
            # A new project check must invalidate the earlier capability.
            client.access(grant=dict(ACCESS, **flag))
            record = dict(RECORD, title="Check " + agent, content="Verify the fixture for " + agent)
            files = [".env", "/etc/example/client.pem"]
            msg = str(client.lab.checkpoint("finish", files=files, record=record, **FINISH))
            self.assertIn("References omitted", msg)
            self.assertNotIn("refs=", msg)
            self.assertNotIn("client.pem", msg)
            client.start()
            client.denied("save", client.save_args(dict(record, refs=["file:.env"])))
            client.save(record)
            client.denied("save", client.save_args(record))
            self.assertIn("References omitted", client.verify(record))
            self.assertIn("References omitted", client.last_notice)
            self.assertNotIn("client.pem", client.last_notice)

    def test_single_approval_and_selective_revocation_without_profile_writes(self):
        x, c = self.x, self.c
        paths = (x.lab.policy, c.lab.policy, x.lab.config, c.lab.config / "settings.json",
                 c.lab.home / ".claude.json", c.lab.entry, x.lab.home / ".agents/skills/pantry/SKILL.md")
        before = {p: p.read_bytes() for p in paths}
        self.assertEqual((x.status(), c.status()), ("enabled", "enabled"))
        self.assertFalse(x.store.exists())
        self.assertIn("Preview only", x.configure("--both", "--enable"))
        self.assertFalse(x.store.exists())
        self.assertIn("saved", x.configure("--both", "--enable", "--apply"))
        self.assertEqual((x.status(), c.status()), ("enabled", "enabled"))
        receipt, = x.store.iterdir()
        self.assertEqual(stat.S_IMODE(x.store.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(receipt.stat().st_mode), 0o600)
        original = receipt.read_bytes()
        self.assertIn("No changes", c.configure("--enable", "--both", "--apply"))
        self.assertEqual(receipt.read_bytes(), original)
        self.assertIn("Preview only", c.configure("--disable"))
        c.configure("--disable", "--apply")
        self.assertEqual((x.status(), c.status()), ("enabled", "off"))
        x.configure("--both", "--disable", "--apply")
        self.assertEqual((x.status(), c.status()), ("off", "off"))
        self.assertEqual(before, {p: p.read_bytes() for p in paths})
        self.assertFalse(x.lab.data.exists() or c.lab.data.exists())
        for module in ("hooks/autosave.py", "hooks/account.py", "hooks/prompts.py"):
            self.assertEqual((x.lab.plugin / module).read_bytes(), (c.lab.plugin / module).read_bytes())

    def test_competing_clients_reserve_once_before_session_start(self):
        x, c = self.x, self.c
        c.configure("--both", "--enable", "--apply")
        for client in (x, c):
            client.begin()
            client.access()
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda client: client.finish(), (x, c)))
        self.assertEqual(sum("memory_session_start once" in msg for msg in results), 1, results)
        winner, loser = sorted((x, c), key=lambda a: "automatic_save" not in a.lab.state())
        self.assertIn("Another client reserved", results[(x, c).index(loser)])
        self.assertNotIn("id", loser.lab.state()["memory"])
        self.assertEqual(loser.lab.state()["outcome"], "complete")
        self.assertEqual(loser.lab.state()["checks"]["memory"], "unchanged")
        self.assertNotIn("verified", loser.lab.state()["memory"])
        winner.start()
        args = winner.save()
        winner.denied("save", args)
        winner.verify()
        self.assertIn("Already verified", loser.finish(dict(RECORD, title="New title")))
        self.assertEqual(loser.lab.event("Stop", stop_hook_active=False), {})
        self.assertEqual(loser.lab.state()["checks"]["memory"], "unchanged")
        for path in x.store.rglob("*.json"):
            text = path.read_text()
            for value in (SESSION, MID, args["request_id"], RECORD["content"], "memory.example"):
                self.assertNotIn(value, text)
        self.assertNotIn(RECORD["content"], str(winner.lab.state()))

    def test_scoped_permission_once_and_replay_after_resume(self):
        x = self.x
        x.configure("--enable", "--apply")
        x.begin()
        x.access()
        self.assertIn("memory_session_start once", x.finish())
        x.start()
        args = x.save_args()
        for change in (dict(scope="shared"), dict(content="Other"), dict(device="other"),
                       dict(importance=3), dict(request_id="different"), dict(agent="claude")):
            x.denied("save", args | change)
        ev = x.envelope("save", args)
        self.assertEqual(x.lab.event("PermissionRequest", **ev), {})
        self.assertFalse(x.lab.event("PreToolUse", **ev))
        fake = dict(ev, tool_input=dict(args, content="Different summary"))
        self.assertEqual(x.lab.event("PermissionRequest", **fake), {})
        decision = x.lab.event("PermissionRequest", **ev)
        self.assertEqual(decision["hookSpecificOutput"]["decision"]["behavior"], "allow")
        self.assertEqual(x.lab.event("PermissionRequest", **ev), {})
        self.assertIn("memory_get", x.post(ev, dict(id=MID)))
        x.verify()
        x.lab.event("PreCompact", trigger="auto")
        x.lab.event("SessionStart", source="resume")
        self.assertNotIn("Check account autosave", str(x.lab.event("UserPromptSubmit", prompt="Fix the tests")))
        x.begin()
        x.access()
        self.assertIn("Already verified", x.finish(dict(RECORD, content="Different wording.")))
        self.assertEqual(x.lab.state()["memory"]["id"], SESSION)

    def test_no_grant_on_off_shared_local_read_or_unapproved_path(self):
        x, c = self.x, self.c
        saved_c = c.lab.policy.read_bytes()
        for change in (dict(memory_scope="shared"), dict(mode="read"), dict(memory_scope="local", mode="read")):
            cfg = json.loads(saved_c)
            cfg["repositories"][str(c.lab.repo)].update(change)
            if change.get("memory_scope") == "local":
                cfg["repositories"][str(c.lab.repo)].pop("connection", None)
            c.lab.policy.write_text(json.dumps(cfg))
            self.assertEqual(c.status(), "off")
            x.configure("--both", "--enable", "--apply", ok=False)
            self.assertFalse(x.store.exists())
        c.lab.policy.write_bytes(saved_c)
        x.configure("--disable", "--apply")
        self.assertEqual(x.status(), "off")
        x.begin(enabled=False)
        self.assertFalse(x.call("projects", {}, ACCESS, automatic=False))
        self.assertFalse(x.call("context", CONTEXT, dict(memories=[]), automatic=False))
        self.assertIn("paused", x.finish())

    def test_default_on_autosave_works_without_prior_enable(self):
        x = self.x
        self.assertFalse(x.store.exists())
        self.assertEqual(x.status(), "enabled")
        x.begin()
        x.access()
        self.assertIn("memory_session_start once", x.finish())
        x.start()
        x.save()
        x.verify()
        self.assertFalse(list(x.store.glob("consent-*.json")))

    def test_no_late_or_unpaired_grants(self):
        x = self.x
        x.configure("--enable", "--apply")
        x.begin()
        ev = x.envelope("projects", {})
        self.assertIn("unpaired", x.post(ev, ACCESS))
        x.denied("context", CONTEXT)
        x.access()
        x.finish()
        x.start()
        (x.lab.repo / "late").write_text("late edit")
        x.denied("save", x.save_args())
        self.assertNotIn("pending_save", x.lab.state())

    def test_same_task_different_words_and_stale_reservation(self):
        x, c = self.x, self.c
        x.configure("--enable", "--both", "--apply")
        for client in (x, c):
            client.begin()
            client.access()
        self.assertIn("memory_session_start once", x.finish())
        for row in x.store.glob("*/*.json"):
            row.write_text(json.dumps(dict(json.loads(row.read_text()), time=1)))
        other = dict(type="bugfix", title="Repair recovery", content="An interrupted retry reuses the result.")
        self.assertIn("memory_session_start once", c.finish(other))
        x.denied("session_start", x.start_args())
        x.lab.event("Interrupt")
        c.start()
        c.save(other)
        c.verify(other)
        x.begin()
        x.access()
        self.assertIn("Already verified", x.finish())
        self.assertNotIn("id", x.lab.state()["memory"])

    def test_pair_must_match_and_revocation_survives_policy_removal(self):
        x, c = self.x, self.c
        original = json.loads(c.lab.policy.read_bytes())
        for key, value in (("project", "other"), ("device", "lab"),
                           ("connection", dict(transport="oauth", url="https://other.invalid/oauth/mcp"))):
            cfg = json.loads(json.dumps(original))
            cfg["repositories"][str(x.lab.repo)][key] = value
            c.lab.policy.write_text(json.dumps(cfg))
            x.configure("--enable", "--both", "--apply", ok=False)
            self.assertFalse(x.store.exists())
        c.lab.policy.write_text(json.dumps(original))
        c.configure("--enable", "--both", "--apply")
        x.lab.policy.rename(x.lab.policy.with_suffix(".backup"))
        x.configure("--disable", "--both", "--apply")
        self.assertEqual(c.status(), "off")

    def test_development_followups_do_not_depend_on_title_intent(self):
        self.x.configure("--both", "--enable", "--apply")
        for client in (self.x, self.c):
            client.lab.event("SessionStart", source="startup")
            self.assertNotIn("Check account autosave", str(client.submit("추천한 방식으로 진행해줘")))
            self.assertIn("Check account autosave", str(client.submit("그럼 beta.9은 추천한 방식으로 진행해줘.")))
            self.assertIn("Check account autosave", str(client.submit("그럼 0.3.1은 추천한 방식으로 진행해줘.")))
            client.lab.checkpoint("protect")
            client.lab.checkpoint("begin", title="Fix recovery", goal="Review", plan="Check the tests")
            self.assertIn("Check account autosave", str(client.submit("추천한 방식으로 진행해줘")))
            self.assertEqual(client.lab.state()["title"]["status"], "protected")
            self.assertIn("Check account autosave", str(client.submit("그럼 beta.10을 진행해줘. 메모리가 중복 저장 없이 적용되게")))
            for message in ("그럼 beta.10을 진행해줘. 메모리 저장 없이", "Fix the memory tests. Don't save.",
                            "그럼 beta.10을 진행해줘. 중복 없이 처리하고 저장은 하지 마"):
                self.assertNotIn("Check account autosave", str(client.submit(message)))
                self.assertNotIn("save_probe", client.lab.state())
            for prompt in ("메모리 연결 테스트만 해줘", "Verify the connection to the memory server",
                           "그럼 이번에는 진행해줘. 메모리 저장은 제외해줘"):
                self.assertNotIn("Check account autosave", str(client.submit(prompt)))
                self.assertNotIn("save_grant", client.lab.state())

    def test_parallel_scoped_permissions_and_idempotent_finish(self):
        x = self.x
        x.configure("--enable", "--apply")
        x.begin()
        x.access()
        calls = [x.envelope("search", dict(CONTEXT, query=query)) for query in ("fix", "decision")]
        for event in calls:
            self.assertFalse(x.lab.event("PreToolUse", **event))
        for event in reversed(calls):
            rule = x.lab.event("PermissionRequest", **event)
            self.assertEqual(rule["hookSpecificOutput"]["decision"], {"behavior": "allow"})
            self.assertEqual(x.lab.event("PermissionRequest", **event), {})
            self.assertFalse(x.post(event, dict(memories=[])))
        self.assertIn("memory_session_start", x.finish())
        x.start()
        x.save()
        self.assertIn("memory_get", x.finish())
        self.assertIn("paused", x.finish(dict(RECORD, title="Switch")))
        x.verify()
        self.assertIn("Already verified", x.finish())
        self.assertEqual(x.lab.state()["outcome"], "complete")
        self.assertEqual(x.lab.state()["checks"]["memory"], MID)

    def test_revoke_during_approval_requires_reconciliation(self):
        x, c = self.x, self.c
        x.configure("--both", "--enable", "--apply")
        x.begin()
        x.access()
        x.finish()
        x.start()
        event = x.envelope("save", x.save_args())
        self.assertFalse(x.lab.event("PreToolUse", **event))
        changed = dict(event, tool_use_id="another")
        self.assertFalse(x.lab.event("PermissionRequest", **changed))
        c.configure("--both", "--disable", "--apply")
        event.pop("tool_use_id")
        reply = x.lab.event("PermissionRequest", **event)
        self.assertEqual(reply["hookSpecificOutput"]["decision"]["behavior"], "deny")
        x.configure("--both", "--enable", "--apply")
        self.assertFalse(x.lab.event("PermissionRequest", **event))
        c.begin()
        c.access()
        self.assertIn("paused", c.finish())
        self.assertIn("Cleared local attempt", str(x.lab.checkpoint("cancel-save", why="Host denied dispatch")))
        self.assertIn("memory_session_start", c.finish())

    def test_compatible_updates_preserve_approval_and_deduplication(self):
        x, c = self.x, self.c
        c.configure("--enable", "--both", "--apply")
        receipt, = x.store.iterdir()
        original = receipt.read_bytes()
        x.begin()
        x.access()
        x.finish()
        x.start()
        x.save()
        x.verify()
        version = "99.0.0-fixture.2"
        c.lab.install(version)
        updated = x.lab.plugin.with_name(version)
        copy_tree(x.lab.plugin, updated)
        manifest = updated / "plugin.json"
        manifest.write_text(json.dumps(dict(json.loads(manifest.read_text()), version=version)))
        x.lab.plugin = updated
        x.lab.env["PLUGIN_ROOT"] = str(updated)
        self.assertEqual((x.status(), c.status()), ("enabled", "enabled"))
        for client in (c, x):
            client.begin()
            client.access()
            self.assertIn("Already verified", client.finish())
        self.assertEqual(receipt.read_bytes(), original)

    def test_verified_revision_allows_autosave_and_unicode_dedup_matches(self):
        import subprocess
        import sys
        code = (
            "import sys; sys.path.insert(0, sys.argv[1]); "
            "import account, autosave; "
            "samples = ('Straße', 'ΟΔΟΣ ς', 'Clean  Text!'); "
            "assert all(autosave.normalized(s) == account.normalized(s) for s in samples)"
        )
        for host in (self.x, self.c):
            subprocess.run([sys.executable, "-I", "-B", "-c", code, str(host.lab.plugin / "hooks")],
                           env=host.lab.env, check=True)
        # A verified memory_update in a turn must not block finish(memory="auto") or resurrect pending_save.
        x = self.x
        x.configure("--enable", "--apply")
        x.begin()
        old = "mem-" + "d" * 32
        revised = "mem-" + "e" * 32
        x.call("projects", {}, ACCESS)
        x.call("context", CONTEXT, dict(memories=[dict(id=old, project="alpha", status="active")]))
        stored = dict(id=old, project="alpha", scope="personal", status="active", agent="other",
                      device="elsewhere", type="decision", title="Search", importance=3,
                      content="Keep the old index")
        links = [dict(relation="IN_SESSION", direction="out", target=SESSION)]
        x.call("get", dict(project="alpha", id=old), dict(memory=stored, links=links))
        upd = dict(project="alpha", agent="codex", device=x.identity["device"], id=old,
                   request_id="revise-one", content="Keep the new index")
        x.call("update", upd, dict(id=revised), automatic=False)
        after = dict(stored, id=revised, agent="codex", device=x.identity["device"], content="Keep the new index")
        x.call("get", dict(project="alpha", id=revised),
               dict(memory=after, links=links + [dict(relation="SUPERSEDES", direction="out", target=old)]),
               automatic=False)
        self.assertEqual(x.lab.state()["memory"].get("verified"), revised)
        self.assertNotIn("written", x.lab.state()["memory"])
        # Late edit must NOT resurrect pending_save from the verified revision.
        x.lab.event("PostToolUse", tool_name="apply_patch", tool_input={}, tool_response={})
        self.assertNotIn("pending_save", x.lab.state())
        self.assertIn("memory_session_start once", x.finish())
