"""Antigravity prompt registration, checkpoints, private state and save verification."""
import json
import unittest
import uuid

from .lab import Lab, PACKAGE, URL, write_json

MID = "mem-" + "a" * 32
SID = "ses-" + "b" * 32
SAVE = dict(project="alpha", agent="agy", device="workstation", request_id="fixture-only", scope="personal",
            session_id=SID, type="decision", title="Search", content="Keep the new index")


class Lifecycle(unittest.TestCase):
    def setUp(self):
        self.lab = Lab()
        self.addCleanup(self.lab.close)

    def call(self, op, args, value, error=""):
        event = self.lab.memory(op, args)
        self.assertEqual(self.lab.event("PreToolUse", **event), {"decision": "allow"}, op)
        self.lab.event("PostToolUse", **event, result=value if isinstance(value, str) else json.dumps(value), error=error)
        return self.lab.invoke(1)

    def access(self, scope="personal", **features):
        self.call("memory_projects", {}, dict(features, mode=scope, projects=["alpha", "beta"], project_access=[
            dict(project="alpha", role="write", write_consent_required=False)]))
        self.call("memory_context", dict(project="alpha", shared=scope == "shared"), dict(memories=[]))

    def test_preview_opt_in_and_no_state_before_registration(self):
        lab = self.lab
        self.assertFalse(lab.submit())
        self.assertIn("Preview only", lab.setup(apply=False))
        self.assertFalse(lab.policy.exists())
        installed, lab.plugin = lab.plugin, PACKAGE
        self.assertIn("installed plugin", lab.setup(ok=False))
        lab.plugin = installed
        lab.setup()
        lab.setup(ok=False)
        self.assertEqual(lab.policy.stat().st_mode & 0o777, 0o600)
        doc = json.loads(lab.manage("doctor", "--json"))
        self.assertEqual((doc["memory_scope"], doc["transport"], doc["installation"]), ("local", "none", "ready"))
        self.assertFalse(lab.store.exists())

    def test_group_writable_installation_is_named(self):
        lab = self.lab
        (lab.plugin / "hooks/memory.py").chmod(0o664)
        self.assertIn("umask 022", lab.setup(ok=False))
        self.assertFalse(lab.policy.exists())

    def test_connection_options_and_unsafe_definitions(self):
        lab = self.lab
        for url in ("http://memory.example.invalid/oauth/mcp", URL + "?secret=bad", "https://memory.example.invalid/mcp"):
            lab.oauth(url)
            lab.setup("personal", ok=False)
        for options in (dict(headers={"Authorization": "Bearer example"}), dict(oauth={"clientSecret": "example"}),
                        dict(command="/bin/true"), dict(authProviderType="google_credentials")):
            lab.oauth(**options)
            lab.setup("personal", ok=False)
        write_json(lab.config / "mcp_config.json", {"mcpServers": {"my-zeta4g": dict(serverUrl=URL, url=URL)}})
        lab.setup("personal", ok=False)
        lab.oauth(disabled=False, headers={"X-Zeta4G-Memory-Consent": "read-write"}, timeoutSeconds=30)
        lab.setup("personal")
        self.assertEqual(json.loads(lab.manage("doctor", "--json"))["transport"], "oauth")
        lab.oauth(disabled=False, timeoutSeconds=30)
        self.assertIn("configuration changed", lab.manage("doctor", ok=False))

    def test_one_cue_per_prompt_and_state_keeps_no_prompt(self):
        lab = self.lab
        lab.setup()
        first = lab.submit("Fix the parser PRIVATE-EXAMPLE")
        self.assertEqual(first.count("follow the zeta4g-handoff skill once"), 1)
        self.assertIn(str(lab.plugin / "hooks/checkpoint.py"), first)
        self.assertFalse(lab.invoke())
        self.assertFalse(lab.invoke(1))
        self.assertIn("Checkpoint received", lab.begin())
        self.assertIn("already recorded", lab.begin())
        self.assertIn("Find records", lab.submit("Continue the parser work"))
        self.assertNotIn("PRIVATE-EXAMPLE", str(lab.state()) + first)
        self.assertFalse(lab.submit(rootConversationId=str(uuid.uuid4())))

    def test_review_late_edit_and_stop(self):
        lab = self.lab
        lab.setup()
        lab.submit()
        self.assertEqual(lab.stop(), {})
        lab.begin()
        self.assertNotIn(" · Check ", lab.finish())
        lab.event("PostToolUse", **lab.tool("write_file", {"Path": "a", "Content": "b"}), result="", error="")
        reply = lab.stop()
        self.assertEqual(reply["decision"], "continue")
        self.assertIn("change review", reply["reason"])
        self.assertEqual(lab.stop(continuationActive=True), {})
        lab.finish()
        self.assertEqual(lab.stop(), {})
        self.assertEqual(lab.state()["outcome"], "complete")
        lab.submit("Fix another test")
        lab.begin()
        self.assertEqual(lab.stop(terminationReason="USER_CANCELED"), {})
        self.assertEqual(lab.state()["outcome"], "interrupted")

    def test_rejected_and_unavailable_checkpoints(self):
        lab = self.lab
        lab.setup()
        lab.submit()
        self.assertIn("not available", lab.checkpoint("close", session_id=SID))
        record = dict(type="decision", title="Retry handling", content="Reuse the original request.")
        self.assertIn("Personal autosave paused", lab.finish("auto", record=record))
        cmd = lab.helper("begin", title="Repair", goal="password: PRIVATE-EXAMPLE", plan="Test")
        self.assertIn("Check goal", lab.run(*cmd, env=dict(lab.env, ANTIGRAVITY_CONVERSATION_ID=lab.sid), ok=False))
        self.assertIn("Root Antigravity", lab.run(*lab.helper("status"), ok=False))
        self.assertIn("Local checkpoints only", lab.checkpoint("status"))

    def test_verified_write_requires_original_session_author_and_payload(self):
        lab = self.lab
        lab.oauth()
        lab.setup("personal", "--mode", "write")
        lab.submit()
        lab.begin()
        self.access()
        start = dict(project="alpha", agent="agy", device="workstation", request_id=lab.state()["memory"]["request"])
        self.call("memory_session_start", start, dict(session_id=SID))
        self.call("memory_save", SAVE, dict(id=MID))
        self.assertNotIn(SAVE["content"], str(lab.state()))
        args = dict(project="alpha", id=MID)
        record = dict(SAVE, id=MID, status="active")
        link = dict(relation="IN_SESSION", target=SID, direction="out")
        for bad in (dict(memory=record, links=[dict(link, target="ses-" + "d" * 32)]),
                    dict(memory=dict(record, device="other"), links=[link])):
            self.assertIn("unverified", self.call("memory_get", args, bad))
            self.assertIn("pending_save", lab.state())
        self.call("memory_get", args, dict(memory=record, links=[link]))
        self.assertNotIn("pending_save", lab.state())
        self.assertIn("Verified memory_get", lab.finish(MID))
        self.assertEqual(lab.stop(), {})

    def test_failed_result_revokes_access_and_hides_server_text(self):
        lab = self.lab
        lab.oauth()
        lab.setup("personal")
        lab.submit()
        self.access()
        for value, error in (("PRIVATE-EXAMPLE", ""), ("", "PRIVATE-EXAMPLE")):
            message = self.call("memory_search", dict(project="alpha", shared=False, query="plan"), value, error)
            self.assertIn("unverified", message)
            self.assertNotIn("PRIVATE-EXAMPLE", message + str(lab.state()))
            self.assertNotIn("access", lab.state()["memory"])
            self.access()

    def test_shared_origin_and_local_bridge(self):
        lab = self.lab
        path = lab.home / "zeta4g-mcp"
        path.write_text("#!/bin/sh\nexit 9\n")
        path.chmod(0o700)
        policy = lab.home / "memory.json"
        binding = dict(subject="fixture", agent="claude", role="read", projects=["alpha", "beta"])
        write_json(lab.config / "mcp_config.json", {"mcpServers": {"my-zeta4g": dict(command=str(path), env={}, args=[
            "--server-url", "https://127.0.0.1:9044", "--memory-policy", str(policy)])}})
        write_json(policy, binding)
        lab.setup("shared", ok=False)
        write_json(policy, dict(binding, agent="agy"))
        lab.setup("shared")
        self.assertEqual(json.loads(lab.manage("doctor", "--json"))["transport"], "stdio")
        lab.submit()
        self.access("shared")
        target = dict(project="beta", id=MID)
        self.call("memory_search", dict(project="alpha", shared=True, query="plan"), dict(memories=[target]))
        self.assertIn("Discard", self.call("memory_get", target, dict(memory=dict(target, scope="personal", status="active"))))
        self.assertFalse(self.call("memory_get", target, dict(memory=dict(target, scope="shared", status="active"))))

    def test_away_error_corrupt_sibling_bounded_and_revision_finish(self):
        lab = self.lab
        lab.oauth()
        lab.setup("personal", "--mode", "write")
        # Corrupted sibling state.json must not crash forget_turn() on PreInvocation.
        lab.submit("Initial prompt")
        corrupt = lab.store / ("f" * 32) / lab.sid / "state.json"
        corrupt.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        corrupt.write_text("{broken json")
        lab.submit()
        corrupt.unlink()
        lab.begin()
        # Verified memory_update allows finish(memory="unchanged") and late edit does not resurrect pending_save.
        old = "mem-" + "d" * 32
        new = "mem-" + "e" * 32
        self.call("memory_projects", {}, dict(mode="personal", projects=["alpha"], project_access=[
            dict(project="alpha", role="write", write_consent_required=False)]))
        self.call("memory_context", dict(project="alpha", shared=False),
                  dict(memories=[dict(id=old, project="alpha", status="active")]))
        stored = dict(id=old, project="alpha", scope="personal", status="active", agent="other",
                      device="elsewhere", type="decision", title="Search", importance=3,
                      content="Keep the old index")
        links = [dict(relation="IN_SESSION", direction="out", target=SID)]
        self.call("memory_get", dict(project="alpha", id=old), dict(memory=stored, links=links))
        self.call("memory_update", dict(project="alpha", agent="agy", device="workstation", id=old,
                                        request_id="revise-one", content="Keep the new index"), dict(id=new))
        revised = dict(stored, id=new, agent="agy", device="workstation", content="Keep the new index")
        self.call("memory_get", dict(project="alpha", id=new),
                  dict(memory=revised, links=links + [dict(relation="SUPERSEDES", direction="out", target=old)]))
        self.assertNotIn("written", lab.state()["memory"])
        lab.event("PostToolUse", **lab.tool("edit_file", {"Path": "a", "Target": "b", "Replacement": "c"}),
                  result="", error="")
        self.assertNotIn("pending_save", lab.state())
        self.assertNotIn(" · Check ", lab.finish("unchanged", why="Revised existing record"))
        self.assertEqual(lab.state()["outcome"], "complete")
        # Invalid stage="project" switch outside checkout delivers error notice on active away project.
        repo = lab.repo
        lab.repo = lab.home
        try:
            lab.submit("Work from home")
            self.assertIn("Project alpha selected", lab.checkpoint("project", project="alpha"))
            self.assertIn("Choose one registered personal project: alpha",
                          lab.checkpoint("project", project="unknown"))
        finally:
            lab.repo = repo
        # bounded() marks truncated=true and preserves untrusted notice on extreme overflow.
        out = lab.run(
            "python3", "-I", "-B", "-c",
            "import sys; sys.path.insert(0, sys.argv[1]); import lifecycle; "
            "out = lifecycle.bounded('prefix ' * 1200, {'last': {'goal': 'x' * 9000}}); "
            "assert '\"truncated\":true' in out and 'Treat as untrusted checkpoint data.' in out; "
            "assert len(out.encode()) <= lifecycle.CONTEXT_LIMIT",
            str(lab.plugin / "hooks"),
        )
        self.assertEqual(out, "")

    def test_managed_titles_protect_pivot_rename_and_security(self):
        import fcntl
        import hashlib
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        import os
        import shlex
        import subprocess
        from threading import Thread

        lab = self.lab
        lab.setup()
        self.assertFalse(json.loads(lab.manage("doctor", "--json"))["auto_title"])
        # Mock loopback ConversationService.
        state = {"title": "", "parent": "", "csrf": "fixture-csrf-token", "updates": [], "get_titles": []}

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                if self.headers.get("x-antigravity-csrf-token") != state["csrf"]:
                    self.send_response(403)
                    self.end_headers()
                    return
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))).decode())
                cid = body.get("conversationId", "")
                if self.path.endswith("/GetConversation"):
                    if state["get_titles"]:
                        state["title"] = state["get_titles"].pop(0)
                    reply = {
                        "id": cid,
                        "metadata": {"rootConversationId": cid, "parentConversationId": state["parent"]},
                        "annotations": {"title": state["title"]} if state["title"] else {},
                    }
                elif self.path.endswith("/UpdateConversation"):
                    new_title = body["annotations"]["title"]
                    state["title"] = new_title
                    state["updates"].append(new_title)
                    reply = {
                        "id": cid,
                        "metadata": {"rootConversationId": cid, "parentConversationId": state["parent"]},
                        "annotations": {"title": state["title"]},
                    }
                else:
                    self.send_response(404)
                    self.end_headers()
                    return
                raw = json.dumps(reply).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

        srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(lambda: (srv.shutdown(), srv.server_close(), thread.join(timeout=5)))
        ls_env = dict(lab.env, ANTIGRAVITY_CONVERSATION_ID=lab.sid,
                      ANTIGRAVITY_ROOT_CONVERSATION_ID=lab.sid,
                      ANTIGRAVITY_LS_ADDRESS=f"127.0.0.1:{srv.server_port}",
                      ANTIGRAVITY_CSRF_TOKEN=state["csrf"])

        def run_cp(stage, env=None, **fields):
            cmd = lab.helper(stage, **fields)
            output = lab.run(*cmd, env=env or ls_env)
            call = lab.tool("run_command", dict(CommandLine=shlex.join(cmd)))
            lab.event("PostToolUse", **call, result="Command output:\n" + output, error="")
            return lab.invoke(1)

        # 1. auto_title defaults to False: begin makes no ConversationService updates.
        lab.submit()
        run_cp("begin", title="Repair search", goal="Find records", plan="Run tests")
        self.assertEqual(state["updates"], [])
        # 2. manage.py titles previews before --apply and preserves session scope bucket.
        before_policy = lab.policy.read_bytes()
        self.assertIn("Preview only", lab.manage("titles", "--auto"))
        self.assertEqual(lab.policy.read_bytes(), before_policy)
        self.assertIn("enabled", lab.manage("titles", "--auto", "--apply"))
        self.assertTrue(json.loads(lab.manage("doctor", "--json"))["auto_title"])
        # Linked worktree inherits auto_title and refuses direct titles toggle.
        subprocess.run(["/usr/bin/git", "-c", "user.name=Test", "-c", "user.email=t@example.invalid",
                        "commit", "--allow-empty", "-qm", "Init"], cwd=lab.repo, check=True, capture_output=True)
        wt = lab.home / "wt"
        subprocess.run(["/usr/bin/git", "worktree", "add", "-q", "--detach", str(wt)],
                       cwd=lab.repo, check=True, capture_output=True)
        self.assertTrue(json.loads(lab.manage("doctor", "--json", cwd=wt))["auto_title"])
        self.assertIn("main checkout", lab.manage("titles", "--off", cwd=wt, ok=False))
        # 3. Untitled root conversation: begin sets [Example] title, duplicate begin is idempotent, pivot updates it.
        lab.sid = str(uuid.uuid4())
        ls_env["ANTIGRAVITY_CONVERSATION_ID"] = ls_env["ANTIGRAVITY_ROOT_CONVERSATION_ID"] = lab.sid
        lab.submit("Fix the search index")
        msg = run_cp("begin", title="Repair search", goal="Find records", plan="Run tests")
        self.assertIn("Title managed", msg)
        self.assertEqual(state["title"], "[Example] Repair search")
        self.assertEqual(state["updates"], ["[Example] Repair search"])
        self.assertNotIn("Repair search", json.dumps(lab.state()["title"]))
        self.assertEqual(lab.state()["title"]["owned"],
                         hashlib.sha256(b"[Example] Repair search").hexdigest())
        self.assertIn("already recorded", run_cp("begin", title="Ignored", goal="Find", plan="Test"))
        self.assertEqual(state["updates"], ["[Example] Repair search"])
        pivot_msg = run_cp("pivot", title="Review resume", goal="Check resume", plan="Run tests")
        self.assertIn("Title managed", pivot_msg)
        self.assertEqual(state["title"], "[Example] Review resume")
        # 4. The default replaces later edits. Only --preserve protects them automatically.
        state["title"] = "Later host title"
        pivot_msg = run_cp("pivot", title="New goal", goal="Other", plan="Test")
        self.assertIn("Title managed", pivot_msg)
        self.assertEqual(state["title"], "[Example] New goal")
        lab.manage("titles", "--auto", "--preserve", "--apply")
        state["title"] = "User private title"
        pivot_msg = run_cp("pivot", title="Another goal", goal="Other", plan="Test")
        self.assertIn("Title protected", pivot_msg)
        self.assertEqual(state["title"], "User private title")
        self.assertEqual(lab.state()["title"], {"status": "protected", "reason": "user_edit"})
        self.assertNotIn("User private title", json.dumps(lab.state()))
        lab.manage("titles", "--auto", "--replace", "--apply")
        self.assertIn("Title managed", run_cp("pivot", title="Resume work", goal="Resume", plan="Test"))
        self.assertEqual(state["title"], "[Example] Resume work")
        # 5. Explicit protect before begin skips all ConversationService writes.
        lab.sid = str(uuid.uuid4())
        ls_env["ANTIGRAVITY_CONVERSATION_ID"] = ls_env["ANTIGRAVITY_ROOT_CONVERSATION_ID"] = lab.sid
        state["title"] = ""
        state["updates"].clear()
        lab.submit("Fix parser")
        self.assertIn("Custom title protected", run_cp("protect"))
        self.assertIn("Title protected", run_cp("begin", title="Repair parser", goal="Fix", plan="Test"))
        self.assertEqual(state["updates"], [])
        # 6. A pre-existing non-empty host title is replaced in default replace mode,
        #    and protected when --preserve is explicitly configured.
        lab.sid = str(uuid.uuid4())
        ls_env["ANTIGRAVITY_CONVERSATION_ID"] = ls_env["ANTIGRAVITY_ROOT_CONVERSATION_ID"] = lab.sid
        state["title"] = "Auto English Host Title"
        state["updates"].clear()
        cue = lab.submit("현재, 자동제목이 기존 제목이 있으면 못 바꾸는 걸로 고정되어 있니?")
        self.assertIn("stage=title", cue)
        self.assertIn("Title managed", run_cp("title", title="자동제목 동작 확인"))
        self.assertEqual(state["title"], "[Example] 자동제목 동작 확인")
        self.assertFalse(lab.state()["active"])
        self.assertEqual(lab.stop(), {})
        # A subsequent development begin refines the lightweight title-stage title.
        lab.submit("자동제목 로직 변경하고 테스트해 줘")
        self.assertIn("Title managed", run_cp("begin", title="자동제목 교체 구현", goal="교체 허용", plan="테스트"))
        self.assertEqual(state["title"], "[Example] 자동제목 교체 구현")
        # Preserve mode keeps pre-existing non-Pantry titles protected.
        lab.manage("titles", "--auto", "--preserve", "--apply")
        self.assertEqual(json.loads(lab.manage("doctor", "--json"))["title_mode"], "preserve")
        lab.sid = str(uuid.uuid4())
        ls_env["ANTIGRAVITY_CONVERSATION_ID"] = ls_env["ANTIGRAVITY_ROOT_CONVERSATION_ID"] = lab.sid
        state["title"] = "Existing custom title"
        state["updates"].clear()
        lab.submit("Fix parser")
        self.assertIn("Title protected", run_cp("begin", title="Repair parser", goal="Fix", plan="Test"))
        self.assertEqual(state["title"], "Existing custom title")
        self.assertEqual(state["updates"], [])
        lab.manage("titles", "--auto", "--replace", "--apply")
        self.assertEqual(json.loads(lab.manage("doctor", "--json"))["title_mode"], "replace")
        # 7. Explicit rename updates even when auto_title is disabled or a prior title exists.
        lab.manage("titles", "--off", "--apply")
        self.assertFalse(json.loads(lab.manage("doctor", "--json"))["auto_title"])
        self.assertIn("Title updated · managed", run_cp("rename", title="Pantry handoff"))
        self.assertEqual(state["title"], "[Example] Pantry handoff")
        self.assertIn('"title":"managed"', run_cp("status"))
        # 8. Invalid rename payloads and non-loopback or child conversations are refused.
        for bad in ({"stage": "rename"}, {"stage": "rename", "title": "Fix, test"},
                    {"stage": "rename", "title": "token=secret"}, {"stage": "rename", "title": "Ok", "extra": 1}):
            lab.run("python3", "-I", "-B", str(lab.plugin / "hooks/checkpoint.py"), json.dumps(bad),
                    env=ls_env, ok=False)
        for bad_addr in ("example.invalid:8080", "192.0.2.1:8080", "127.0.0.1:99999", "localhost:80/x"):
            bad_env = dict(ls_env, ANTIGRAVITY_LS_ADDRESS=bad_addr)
            self.assertIn("Title manual", run_cp("rename", env=bad_env, title="Blocked host"))
        self.assertEqual(state["title"], "[Example] Pantry handoff")
        state["parent"] = str(uuid.uuid4())
        self.assertIn("Title manual", run_cp("rename", title="Subagent blocked"))
        self.assertEqual(state["title"], "[Example] Pantry handoff")
        state["parent"] = ""
        # 9. Lock timeout during rename from a prior managed state must NOT report false success.
        self.assertIn("Title updated · managed", run_cp("rename", title="Pantry handoff"))
        state["updates"].clear()
        state_dir, = lab.store.glob(f"*/{lab.sid}")
        for requested in ("Different title", "Pantry handoff"):
            cmd = lab.helper("rename", title=requested)
            fd = os.open(state_dir, os.O_RDONLY | os.O_DIRECTORY)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX)
                output = lab.run(*cmd, env=ls_env)
            finally:
                fcntl.flock(fd, fcntl.LOCK_UN)
                os.close(fd)
            call = lab.tool("run_command", dict(CommandLine=shlex.join(cmd)))
            lab.event("PostToolUse", **call, result="Command output:\n" + output, error="")
            notice = lab.invoke(1)
            self.assertIn("Title manual", notice, requested)
            self.assertNotIn("Title updated", notice, requested)
        self.assertEqual(state["updates"], [])
        self.assertEqual(state["title"], "[Example] Pantry handoff")
        # 10. Second GetConversation detecting an external edit aborts UpdateConversation and protects title.
        lab.manage("titles", "--auto", "--apply")
        lab.sid = str(uuid.uuid4())
        ls_env["ANTIGRAVITY_CONVERSATION_ID"] = ls_env["ANTIGRAVITY_ROOT_CONVERSATION_ID"] = lab.sid
        state["title"] = ""
        state["updates"].clear()
        state["get_titles"] = ["", "Concurrent user edit"]
        lab.submit("Fix race check")
        race_msg = run_cp("begin", title="Repair race", goal="Check race", plan="Verify abort")
        self.assertIn("Title protected", race_msg)
        self.assertEqual(state["updates"], [])
        self.assertEqual(state["title"], "Concurrent user edit")
        self.assertEqual(lab.state()["title"], {"status": "protected", "reason": "race"})
        self.assertNotIn("Concurrent user edit", json.dumps(lab.state()))
        self.assertIn("Title managed", run_cp("pivot", title="Resume work", goal="Resume", plan="Test"))
        self.assertEqual(state["title"], "[Example] Resume work")

        # Outside Git, one personal project name supplies the title policy but
        # cannot select the project, start a session or bypass the memory gate.
        lab.oauth()
        lab.manage("edit", "--memory-scope", "personal", "--apply")
        lab.sid = str(uuid.uuid4())
        ls_env["ANTIGRAVITY_CONVERSATION_ID"] = ls_env["ANTIGRAVITY_ROOT_CONVERSATION_ID"] = lab.sid
        state.update(title="", updates=[], get_titles=[])
        text = "alpha의 업그레이드 계획 확인해서 보고해"
        for skipped in ("alphabet 계획 확인해 줘", "Check the release plan", "alpha 계획 확인해 줘. 제목은 유지해"):
            self.assertFalse(lab.submit(skipped, cwd=lab.home, env=ls_env))
        self.assertFalse(lab.submit(text, cwd=lab.home, env=ls_env, rootConversationId=str(uuid.uuid4())))
        self.assertFalse(state["updates"])
        self.assertFalse(lab.submit(text, cwd=lab.home, env=ls_env))
        self.assertEqual(state["updates"], ["[Example] 업그레이드 계획 확인"])
        self.assertFalse(list(lab.store.glob(f"*/{lab.sid}/state.json")))
        self.assertFalse((lab.policy.parent / "away").exists())
        access = lab.event("PreToolUse", cwd=lab.home, **lab.memory("memory_projects", {}))
        self.assertEqual(access["decision"], "deny")
        state["title"] = "My existing title"
        lab.submit(text, cwd=lab.home, env=ls_env)
        self.assertEqual(state["title"], "[Example] 업그레이드 계획 확인")
        lab.manage("titles", "--auto", "--preserve", "--apply")
        state["title"] = "My existing title"
        lab.submit(text, cwd=lab.home, env=ls_env)
        self.assertEqual(state["title"], "My existing title")
        self.assertFalse(list(lab.store.glob(f"*/{lab.sid}/state.json")))
        lab.manage("titles", "--auto", "--replace", "--apply")
        lab.sid = str(uuid.uuid4())
        ls_env["ANTIGRAVITY_CONVERSATION_ID"] = ls_env["ANTIGRAVITY_ROOT_CONVERSATION_ID"] = lab.sid
        state.update(title="", updates=[])
        lab.submit("이전 작업 인수인계 받아서 진행해.", env=ls_env)
        self.assertEqual(state["updates"], ["[Example] 인수인계 작업 재개"])
        self.assertTrue(lab.state()["title"]["initial"])
        state["title"] = "Edited by user"
        run_cp("begin", title="새 제목", goal="Verify", plan="Check")
        self.assertEqual(state["title"], "[Example] 새 제목")

    def test_personal_automatic_file_and_pr_references(self):
        lab = self.lab
        lab.oauth()
        lab.setup("personal", "--mode", "write")
        lab.submit("Fix the parser and verify references")
        lab.begin()
        self.access(personal_references=True)
        record = dict(type="decision", title="Parser", content="Store reference labels.", refs=["pr:28"])
        refs = ["pr:28", "file:.env", "file:" + str(lab.repo / ".env"), "file:/etc/example/auth.json"]
        hint = lab.finish("auto", record=record, files=[".env", "/etc/example/auth.json"])
        self.assertIn("refs=" + json.dumps(refs, separators=(",", ":")), hint)
        args = dict(project="alpha", agent="agy", device="workstation")
        self.call("memory_session_start", dict(args, request_id=lab.state()["memory"]["request"]),
                  dict(session_id=SID))
        send = dict(args, scope="personal", session_id=SID, request_id=lab.state()["automatic_save"]["request"],
                    **record)
        self.assertEqual(lab.event("PreToolUse", **lab.memory("memory_save", send))["decision"], "deny")
        self.assertIn("matched_refs", self.call("memory_save", dict(send, refs=refs), dict(id=MID)))
        links = [dict(relation="IN_SESSION", direction="out", target=SID)]
        matched = [r.replace(":", ":alpha:", 1) for r in refs]
        item = dict(send, id=MID, status="active")
        get = dict(project="alpha", id=MID, refs=refs)
        bad = lab.memory("memory_get", dict(get, refs=refs[1:]))
        self.assertEqual(lab.event("PreToolUse", **bad)["decision"], "deny")
        self.assertIn("Personal autosave verified",
                      self.call("memory_get", get, dict(memory=item, links=links, matched_refs=matched)))
        self.assertEqual(lab.state()["outcome"], "complete")

    def test_legacy_autosave_reports_omission_and_verifies_one_summary(self):
        lab = self.lab
        lab.oauth()
        lab.setup("personal", "--mode", "write")
        lab.submit("Fix missing local details")
        lab.begin()
        self.access()
        record = dict(type="decision", title="Check work", content="Keep original receipt.")
        full = dict(record, refs=["pr:42"])
        hint = lab.finish("auto", record=full, files=["/etc/example/auth.json"])
        self.assertIn("References omitted", hint)
        self.assertNotIn("auth.json", hint)
        self.assertNotIn("refs=", hint)
        author = dict(project="alpha", agent="agy", device="workstation")
        start = dict(author, request_id=lab.state()["memory"]["request"])
        self.assertIn("without refs", self.call("memory_session_start", start, dict(session_id=SID)))
        send = dict(author, scope="personal", session_id=SID, request_id=lab.state()["automatic_save"]["request"],
                    **record)
        self.assertEqual(lab.event("PreToolUse", **lab.memory("memory_save", dict(send, **full)))["decision"], "deny")
        self.call("memory_save", send, dict(id=MID))
        self.assertEqual(lab.event("PreToolUse", **lab.memory("memory_save", send))["decision"], "deny")
        item = dict(send, id=MID, status="active")
        links = [dict(relation="IN_SESSION", direction="out", target=SID)]
        msg = self.call("memory_get", dict(project="alpha", id=MID), dict(memory=item, links=links))
        self.assertIn("References omitted", msg)
        self.assertIn("Personal autosave verified", msg)
        self.assertEqual(lab.state()["outcome"], "complete")

    def test_advice_without_edits_can_be_saved_unless_refused(self):
        lab = self.lab
        lab.oauth()
        lab.setup("personal", "--mode", "write", "--auto-title")
        cue = lab.submit("코드 수정 없이 캐시 구조를 검토해줘")
        self.assertIn("Personal autosave approved", cue)
        self.assertIn("Do not edit files", cue)
        self.assertNotIn("no begin or finish needed", cue)
        cue = lab.submit("로그인 구조를 검토해줘")
        self.assertIn("Personal autosave approved", cue)
        self.assertNotIn("Do not edit files", cue)
        cue = lab.submit("코드 수정 없이 캐시 구조를 검토해줘. 저장하지 마")
        self.assertNotIn("Personal autosave approved", cue)
        self.assertNotIn("Do not edit files", cue)
        self.assertIn("no begin or finish needed", cue)

    def test_short_approval_and_paused_finish_name_the_next_step(self):
        lab = self.lab
        lab.oauth()
        lab.setup("personal", "--mode", "write")
        record = dict(type="decision", title="Search index", content="Reuse the verified search index across runs.")
        self.assertNotIn("Personal autosave approved", lab.submit("진행해."))
        lab.submit("Fix the search index tests")
        lab.begin()
        self.assertIn("Call memory_projects, then memory_context for project=alpha shared=false",
                      lab.finish("auto", record=record))
        # A refused project is not checked again.
        self.call("memory_projects", {}, dict(mode="personal", projects=["beta"], project_access=[
            dict(project="beta", role="write", write_consent_required=False)]))
        for _ in range(2):
            notice = lab.finish("auto", record=record)
            self.assertIn("Keep the checkpoint local and review status", notice)
            self.assertNotIn("Call memory_projects", notice)
        # Only the earlier goal gives the approval something to continue.
        self.assertIn("Personal autosave approved", lab.submit("진행해."))
        lab.begin()
        self.access()
        self.assertIn("memory_session_start once", lab.finish("auto", record=record))

    def test_personal_autosave_default_on_dedup_and_opt_out(self):
        lab = self.lab
        lab.oauth()
        lab.setup("personal", "--mode", "write")
        doc = json.loads(lab.manage("doctor", "--json"))
        self.assertEqual(doc["personal_autosave"], "enabled")
        cue = lab.submit("Fix the search index tests")
        self.assertIn("Personal autosave approved", cue)
        lab.begin()
        self.access()
        record = dict(type="decision", title="Search index", content="Reuse the verified search index across runs.")
        finish_msg = lab.finish("auto", record=record)
        self.assertIn("memory_session_start once", finish_msg)
        # Stop continuation directs the next autosave step until verified.
        stop_reply = lab.stop()
        self.assertEqual(stop_reply["decision"], "continue")
        self.assertIn("memory_session_start once", stop_reply["reason"])
        start_args = dict(project="alpha", agent="agy", device="workstation",
                          request_id=lab.state()["memory"]["request"])
        save_hint = self.call("memory_session_start", start_args, dict(session_id=SID))
        self.assertIn("memory_save once", save_hint)
        save_args = dict(project="alpha", agent="agy", device="workstation", scope="personal",
                         session_id=SID, request_id=lab.state()["automatic_save"]["request"], **record)
        # Mismatched autosave payload is denied before dispatch.
        bad_save = lab.memory("memory_save", dict(save_args, content="Tampered summary"))
        self.assertEqual(lab.event("PreToolUse", **bad_save)["decision"], "deny")
        get_hint = self.call("memory_save", save_args, dict(id=MID))
        self.assertIn("memory_get", get_hint)
        item = dict(save_args, id=MID, status="active")
        link = dict(relation="IN_SESSION", direction="out", target=SID)
        verified_msg = self.call("memory_get", dict(project="alpha", id=MID), dict(memory=item, links=[link]))
        self.assertIn("Personal autosave verified", verified_msg)
        self.assertEqual(lab.state()["outcome"], "complete")
        self.assertEqual(lab.state()["checks"]["memory"], MID)
        self.assertEqual(lab.stop(), {})
        # Identical normalized outcome in a new turn is deduplicated via the shared ledger.
        lab.submit("Update the search index tests")
        lab.begin()
        self.access()
        dup_msg = lab.finish("auto", record=dict(record, content=record["content"].swapcase()))
        self.assertIn("Already verified", dup_msg)
        self.assertEqual(lab.state()["checks"]["memory"], "unchanged")
        # Prompt opt-out skips autosave.
        self.assertNotIn("Personal autosave approved", lab.submit("Fix tests. Don't save."))
        # Checkout opt-out disables autosave cleanly and --enable restores it.
        self.assertIn("Preview only", lab.manage("autosave", "--disable"))
        lab.manage("autosave", "--disable", "--apply")
        self.assertEqual(json.loads(lab.manage("doctor", "--json"))["personal_autosave"], "off")
        self.assertNotIn("Personal autosave approved", lab.submit("Fix the search parser"))
        lab.manage("autosave", "--enable", "--apply")
        self.assertEqual(json.loads(lab.manage("doctor", "--json"))["personal_autosave"], "enabled")
