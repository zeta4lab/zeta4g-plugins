import json
import subprocess
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor

from .lab import Lab, TOOLS


class HookTests(unittest.TestCase):
    def setUp(self):
        self.lab = Lab()
        self.addCleanup(self.lab.close)

    def test_lifecycle(self):
        lab = self.lab
        lab.event("SessionStart", source="startup")
        self.assertEqual(lab.state()["git"]["branch"], "main")
        lab.begin()
        (lab.repo / "file.py").touch()
        (lab.repo / ".env").touch()
        lab.checkpoint("progress", decisions="Keep the API", progress="In review",
                       files=["file.py"], tests="Unit passed", issues="Pending", next="Review")
        lab.event("PreCompact", trigger="auto")
        snap = lab.state()["snapshot"]
        self.assertEqual(snap["git"]["paths"], ["file.py"])
        self.assertEqual(snap["note"]["goal"], "Repair recall")
        self.assertIn("Keep the API", json.dumps(lab.event("SessionStart", source="compact")))
        lab.event("PostToolUse", tool_name=TOOLS + "memory_projects", tool_input={},
                  tool_response={"structuredContent": {"projects": ["alpha"]}})
        lab.event("PostToolUse", tool_name=TOOLS + "memory_context",
                  tool_input={"project": "alpha", "shared": False},
                  tool_response={"structuredContent": {"memories": []}})
        lab.finish(memory="unchanged", why="Read access")
        self.assertFalse(lab.event("Stop", stop_hook_active=False))
        lab.event("SessionEnd")
        state = lab.state()
        self.assertEqual((state["status"], state["outcome"]), ("ended", "complete"))
        self.assertNotIn("Fix the memory bug", json.dumps(state))

    def test_explicit_title_choice_in_a_question_survives_the_next_task(self):
        lab = self.lab
        lab.event("SessionStart", source="startup")
        lab.event("UserPromptSubmit", prompt="배포 계획 확인해 줘. 기존 제목 유지.")
        self.assertFalse(lab.state()["active"])
        lab.turn = str(uuid.uuid4())
        self.assertIn("Title protected", str(lab.begin()))
        self.assertEqual(lab.state()["title"], {"status": "protected", "explicit": True})

    def test_refused_title_executable_names_the_fix(self):
        lab = self.lab
        codex = lab.home / "codex"
        codex.write_text("#!/bin/sh\nexit 9\n")
        for mode, refused in ((0o775, True), (0o755, False)):
            with self.subTest(mode=oct(mode)):
                codex.chmod(mode)
                lab.configure(title_cli=str(codex))
                lab.sid = str(uuid.uuid4())
                lab.event("SessionStart", source="startup")
                message = str(lab.begin())
                self.assertIn("Title manual", message)
                self.assertEqual("writable by group or others" in message, refused)
                self.assertNotIn(str(codex), message)
                doctor = lab.manage("doctor", success=not refused)
                self.assertEqual("writable by group or others" in doctor, refused)

    def test_no_casual_stop_or_repeat(self):
        lab = self.lab
        lab.event("SessionStart", source="startup")
        lab.event("UserPromptSubmit", prompt="What is memory?")
        self.assertFalse(lab.event("Stop", stop_hook_active=False))
        lab.begin()
        self.assertEqual(lab.event("Stop", stop_hook_active=False)["decision"], "block")
        self.assertNotIn("decision", lab.event("Stop", stop_hook_active=False))
        lab.checkpoint("blocked", reason="Need permission", handoff="Await approval",
                       next="Ask user")
        self.assertNotIn("decision", lab.event("Stop", stop_hook_active=True))

    def test_prompt_drafts_do_not_activate_quoted_work(self):
        lab = self.lab
        lab.event("SessionStart", source="startup")
        for request in (
            "Optimize this prompt: Fix the memory bug and run tests",
            "Optimize this prompt: Keep the existing title and fix the tests",
            'Optimize this prompt "fix the API bug"',
            "Improve this prompt to fix a bug in the tests",
            "Improve my prompt for a code review",
            "$prompt-optimizer Fix the memory bug",
            "다음 프롬프트만 다듬어 줘. 메모리 오류 수정하고 테스트해 줘",
            "프롬프트를 최적화해 줘: 플러그인 기능을 추가해 줘",
            "메모리 검색을 개선하는 프롬프트만 작성해 줘.",
            "API 오류를 수정하라는 프롬프트를 다듬어 줘",
            "다음 요청을 프롬프트로 정리해 줘: 메모리 오류를 수정해 줘",
            "What is memory?",
            "테스트 결과가 무슨 뜻이야?",
        ):
            with self.subTest(request=request):
                lab.turn = str(uuid.uuid4())
                self.assertEqual(lab.event("UserPromptSubmit", prompt=request), {})
                self.assertFalse(lab.state()["active"])
                self.assertFalse(lab.state()["title"])
                self.assertEqual(lab.event("Stop", stop_hook_active=False), {})

    def test_prompt_guidance_once_per_turn_without_prompt_storage(self):
        lab = self.lab
        lab.event("SessionStart", source="startup")
        lab.event("UserPromptSubmit", prompt="Hello")
        lab.checkpoint("protect")
        lab.turn = str(uuid.uuid4())

        def submit(request):
            reply = lab.event("UserPromptSubmit", prompt=request)
            return reply["hookSpecificOutput"]["additionalContext"] if reply else ""

        request = "메모리 검색을 개선해 줘. PRIVATE-example"
        first = submit(request)
        repeated = submit(request)
        self.assertIn("Let handoff alone", first)
        self.assertEqual(repeated, "")
        lab.checkpoint("begin", title="Search", goal="Improve recall", plan="Review tests")
        lab.event("PreCompact", trigger="auto")
        lab.event("SessionStart", source="compact")
        self.assertEqual(submit(request), repeated)
        lab.event("Interrupt")
        lab.turn = str(uuid.uuid4())
        resumed = submit(request)
        self.assertIn(" Interrupted checkpoint data ", resumed)
        self.assertNotIn("Let handoff alone", resumed)
        for task in (
            "Improve the prompt optimizer tests",
            "프롬프트 최적화 플러그인을 구현해 줘",
            "테스트를 수정한 뒤 인수인계 프롬프트를 작성해 줘",
        ):
            lab.turn = str(uuid.uuid4())
            self.assertEqual(submit(task), first)
        self.assertEqual(lab.state()["title"], {"status": "protected", "explicit": True})
        self.assertNotIn("PRIVATE-example", first + json.dumps(lab.state(), ensure_ascii=False))

    def test_concurrent_interrupt_and_resume(self):
        lab = self.lab
        second = str(uuid.uuid4())
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(lambda sid: lab.event("SessionStart", sid=sid, source="startup"),
                          [lab.sid, second]))
        lab.begin()
        lab.event("Interrupt")
        self.assertEqual(lab.state()["status"], "interrupted")
        self.assertFalse(lab.state(second)["note"])
        self.assertIn("Repair recall", json.dumps(lab.event("SessionStart", sid=second,
                                                          source="resume")))
        self.assertIn("Repair recall", json.dumps(lab.event("SessionStart", source="resume")))
        self.assertNotIn("Repair recall", json.dumps(lab.event("SessionStart", source="clear")))

    def test_titles_sensitive_input_and_stale_event(self):
        lab = self.lab
        lab.event("SessionStart", source="startup")
        lab.event("UserPromptSubmit", prompt="Hello")
        lab.checkpoint("protect")
        lab.begin()
        self.assertEqual(lab.state()["title"], {"status": "protected", "explicit": True})
        with self.assertRaises(subprocess.CalledProcessError):
            lab.checkpoint("progress", progress="token=forbidden")
        lab.event("PostToolUse", tool_name=TOOLS + "memory_projects", tool_input={},
                  tool_response={"structuredContent": {"projects": ["alpha"]}})
        lab.event("PostToolUse", tool_name=TOOLS + "memory_context",
                  tool_input={"project": "alpha", "shared": False},
                  tool_response={"structuredContent": {"memories": []}})
        lab.finish(memory="unchanged", why="Read access")
        lab.event("PostToolUse", tool_name="apply_patch")
        self.assertEqual(lab.event("Stop", stop_hook_active=False)["decision"], "block")

    def test_boundaries_and_bad_policy(self):
        lab = self.lab
        nested = lab.repo / "nested"
        lab.git_init(nested)
        self.assertFalse(lab.event("SessionStart", cwd=nested, source="startup"))
        self.assertFalse(lab.data.exists())
        for directory in (nested, lab.repo):
            response = lab.event("PreToolUse", cwd=directory,
                                 tool_name=TOOLS + "memory_search", tool_input={"project":"beta", "query":"data"})
            self.assertEqual(response["hookSpecificOutput"]["permissionDecision"], "deny")
        lab.policy.chmod(0o644)
        self.assertIn("systemMessage", lab.event("SessionStart", source="startup"))
        lab.policy.unlink()
        self.assertFalse(lab.event("SessionStart", source="startup"))

    def test_offline_and_invalid_endpoint(self):
        lab = self.lab
        lab.configure("https://example.invalid/not-memory", "synthetic")
        result = lab.event("SessionStart", source="startup")
        self.assertIn("unavailable", result["systemMessage"])
        self.assertEqual(lab.state()["memory"]["health"], "offline")
        self.assertNotIn("synthetic", json.dumps(lab.state()))
        lab.begin()
        lab.finish(memory="offline", why="Endpoint unavailable")
        self.assertNotIn("decision", lab.event("Stop", stop_hook_active=False))
        self.assertEqual(lab.state()["outcome"], "blocked")

    def test_server_alias_and_read_only(self):
        lab = self.lab
        lab.event("SessionStart", source="startup")
        for prefix in (TOOLS, "mcp__my_zeta4g__"):
            for event in ("PreToolUse", "PostToolUse"):
                self.assertRegex(prefix + "memory_projects", lab.hooks[event][0]["matcher"])
            self.assertEqual(lab.event("PreToolUse", tool_name=prefix + "memory_projects",
                                       tool_input={}), {})
            for name, args in (("memory_session_start", {"project": "alpha"}),
                               ("memory_context", {"project": "alpha", "shared": True}),
                               ("memory_search", {"project": "beta", "query": "api"})):
                denied = lab.event("PreToolUse", tool_name=prefix + name, tool_input=args)
                self.assertEqual(denied["hookSpecificOutput"]["permissionDecision"], "deny")
        with lab.config.open("a") as stream:
            stream.write("\n[mcp_servers.my_zeta4g]\n")
        self.assertIn("hookSpecificOutput", lab.event("PreToolUse",
                      tool_name=TOOLS + "memory_projects", tool_input={}))

    def test_native_oauth_write_uses_effective_access_and_scopes_pr_reads(self):
        lab = self.lab
        lab.configure("https://memory.example.invalid/oauth/mcp", "unused", auto=False)
        lab.config.write_text(lab.config.read_text().replace(
            'bearer_token_env_var = "Z4_MEMORY_TOKEN"\n', ''))
        lab.env.pop("Z4_MEMORY_TOKEN")
        lab.event("SessionStart", source="startup")
        lab.begin()
        self.assertEqual(lab.state()["memory"]["health"], "manual")

        def pre(op, **args):
            return lab.event("PreToolUse", tool_name=TOOLS + op, tool_input=args)

        def post(op, args, **result):
            lab.event("PostToolUse", tool_name=TOOLS + op, tool_input=args,
                      tool_response={"structuredContent": result})

        def denied(result):
            self.assertEqual(result["hookSpecificOutput"]["permissionDecision"], "deny")

        exact = {"project": "alpha", "pr_number": 64, "shared_only": False}
        self.assertEqual(pre("memory_by_pr", **exact), {})
        for invalid in ({"project": "beta"}, {"pr_number": 0}, {"pr_number": True},
                        {"shared_only": True}, {"limit": 51}, {"query": "not exact"}):
            denied(pre("memory_by_pr", **(exact | invalid)))
        denied(pre("memory_by_pr", project="alpha", pr_number=64))
        req = {"project": "alpha", "agent": "codex", "device": "lab",
               "request_id": lab.state()["memory"]["request"]}
        context = {"project": "alpha", "shared": False}
        for role, needs_consent in (("read", False), ("write", True), ("write", False)):
            post("memory_projects", {}, projects=["alpha"], project_access=[
                {"project": "alpha", "role": role, "write_consent_required": needs_consent}])
            post("memory_context", context, memories=[])
            if role == "write" and not needs_consent:
                self.assertEqual(pre("memory_session_start", **req), {})
            else:
                denied(pre("memory_session_start", **req))
        post("memory_projects", {}, projects=["alpha"])
        denied(pre("memory_session_start", **req))

    def test_bad_checkpoint_or_workspace_is_not_success(self):
        lab = self.lab
        lab.event("SessionStart", source="startup")
        lab.begin()
        lab.finish(memory="unchanged", why="Read only")
        self.assertEqual(lab.event("Stop", stop_hook_active=False)["decision"], "block")
        self.assertNotEqual(lab.state()["outcome"], "complete")
        self.assertIn("systemMessage", lab.event("SessionStart", sid="../bad", source="resume"))

    def test_duplicate_begin_preserves_notes(self):
        lab = self.lab
        lab.event("SessionStart", source="startup")
        lab.begin()
        lab.checkpoint("progress", progress="Parser reviewed")
        reply = lab.begin()
        self.assertIn("already recorded", json.dumps(reply))
        self.assertEqual(lab.state()["note"]["progress"], "Parser reviewed")

    def test_manual_config_drift_revokes_access_and_marks_unverified(self):
        lab = self.lab
        url = "https://memory.example.invalid/oauth/mcp"
        lab.configure(url, "unused", auto=False)
        lab.config.write_text(f'[mcp_servers.my-zeta4g]\nurl = "{url}"\n')
        lab.env.pop("Z4_MEMORY_TOKEN")
        policy = json.loads(lab.policy.read_text())
        policy["version"] = 2
        policy["repositories"][str(lab.repo)].update(memory_scope="personal", mode="read")
        lab.policy.write_text(json.dumps(policy))
        lab.event("SessionStart", source="startup")
        lab.begin()
        lab.event("PostToolUse", tool_name=TOOLS + "memory_projects", tool_input={},
                  tool_response={"structuredContent": {"mode": "personal", "projects": ["alpha"],
                                                       "project_access": [{"project": "alpha", "role": "read"}]}})
        lab.event("PostToolUse", tool_name=TOOLS + "memory_context",
                  tool_input={"project": "alpha", "shared": False},
                  tool_response={"structuredContent": {"memories": []}})
        self.assertTrue(lab.state()["memory"].get("access"))
        lab.config.write_text('[mcp_servers.my-zeta4g]\nurl = "https://changed.example.invalid/oauth/mcp"\n')
        denied = lab.event("PreToolUse", tool_name=TOOLS + "memory_context",
                           tool_input={"project": "alpha", "shared": False})
        self.assertEqual(denied["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn("no longer matches", denied["hookSpecificOutput"]["permissionDecisionReason"])
        self.assertEqual(lab.state()["memory"].get("health"), "unverified")
        self.assertFalse(lab.state()["memory"].get("access"))

    def test_custom_codex_home_isolates_policy(self):
        lab = self.lab
        alt = lab.home / "alt-codex"
        alt.mkdir(mode=0o700)
        env = dict(lab.env, CODEX_HOME=str(alt))
        out = subprocess.run(
            ["python3", "-I", "-B", "-c",
             "import sys; sys.path.insert(0, sys.argv[1]); import state; print(state.POLICY)",
             str(lab.plugin / "hooks")],
            cwd=lab.repo, env=env, capture_output=True, text=True, check=True,
        )
        self.assertEqual(out.stdout.strip(), str(alt / "zeta4g-pantry/policy.json"))
        # Default HOME policy must not grant access in the alternate CODEX_HOME.
        old_env = lab.env
        try:
            lab.env = env
            self.assertEqual(lab.event("SessionStart", source="startup"), {})
        finally:
            lab.env = old_env

    def test_titles_intent_and_transport_truncated_status(self):
        import socket
        import sys
        import threading
        code = (
            "import sys; sys.path.insert(0, sys.argv[1]); import titles; "
            "matched = ('메모리 버그를 수정해 줘. 커밋은 하지 마.', 'Fix the memory bug and do not push', "
            "'Fix how memory search parses filters', 'OAuth 로그인을 구현해 줘', '개발해 줘'); "
            "skipped = ('What is memory?', '이 코드를 설명해 줘'); "
            "assert all(titles.intent(p) is not None for p in matched); "
            "assert all(titles.intent(p) is None for p in skipped)"
        )
        subprocess.run([sys.executable, "-I", "-B", "-c", code, str(self.lab.plugin / "hooks")],
                       env=self.lab.env, check=True)
        ws_code = (
            "import sys; sys.path.insert(0, sys.argv[1]); import transport\n"
            "try:\n"
            "    transport.Unix(sys.argv[2], 2.0)\n"
            "except transport.RPCError:\n"
            "    raise SystemExit(0)\n"
            "raise SystemExit(1)"
        )
        if not hasattr(socket, "SO_PEERCRED"):
            return
        for reply_bytes in (b"", b"\r\n", b"HTTP/1.1\r\n"):
            with self.subTest(reply=reply_bytes):
                sock_path = self.lab.home / f"ws-{uuid.uuid4().hex[:8]}.sock"
                srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                srv.bind(str(sock_path))
                srv.listen(1)

                def serve(payload=reply_bytes, server=srv):
                    try:
                        conn, _ = server.accept()
                        try:
                            conn.recv(4096)
                            if payload:
                                conn.sendall(payload)
                        finally:
                            conn.close()
                    finally:
                        server.close()

                t = threading.Thread(target=serve, daemon=True)
                t.start()
                subprocess.run([sys.executable, "-I", "-B", "-c", ws_code,
                                str(self.lab.plugin / "hooks"), str(sock_path)],
                               env=self.lab.env, check=True)
                t.join(timeout=2)

    def test_revoked_updates_defers_permission_request(self):
        lab = self.lab
        url = "https://memory.example.invalid/oauth/mcp"
        lab.configure(url, "unused", auto=False)
        lab.config.write_text(f'[mcp_servers.my-zeta4g]\nurl = "{url}"\n')
        lab.env.pop("Z4_MEMORY_TOKEN")
        policy = json.loads(lab.policy.read_text())
        policy["version"] = 2
        policy["repositories"][str(lab.repo)].update(memory_scope="personal", mode="write")
        lab.policy.write_text(json.dumps(policy))
        lab.manage("updates", "--auto")
        lab.event("SessionStart", source="startup")
        lab.begin()
        mid = "mem-" + "a" * 32
        sid = "ses-" + "b" * 32
        def paired(op, args, result):
            call_id = str(uuid.uuid4())
            self.assertEqual(lab.event("PreToolUse", tool_use_id=call_id, tool_name=TOOLS + op, tool_input=args), {})
            lab.event("PostToolUse", tool_use_id=call_id, tool_name=TOOLS + op, tool_input=args,
                      tool_response={"structuredContent": result})

        paired("memory_projects", {}, {"mode": "personal", "projects": ["alpha"],
                                       "project_access": [{"project": "alpha", "role": "write",
                                                           "write_consent_required": False}]})
        paired("memory_context", {"project": "alpha", "shared": False},
               {"memories": [{"id": mid, "project": "alpha", "status": "active"}]})
        paired("memory_get", {"project": "alpha", "id": mid}, {
            "memory": {"id": mid, "project": "alpha", "scope": "personal", "status": "active",
                       "agent": "codex", "device": "lab", "type": "decision", "title": "Search",
                       "importance": 3, "content": "Keep the old index"},
            "links": [{"relation": "IN_SESSION", "direction": "out", "target": sid}]})
        upd = {"project": "alpha", "agent": "codex", "device": "lab", "id": mid,
               "request_id": "revise-one", "content": "Keep the new index"}
        tid = str(uuid.uuid4())
        self.assertEqual(lab.event("PreToolUse", tool_use_id=tid, tool_name=TOOLS + "memory_update", tool_input=upd), {})
        lab.manage("updates", "--ask")
        # After revoking updates --auto, PermissionRequest must defer ({}) instead of denying with autosave.HOLD.
        self.assertEqual(lab.event("PermissionRequest", tool_use_id=tid, tool_name=TOOLS + "memory_update",
                                   tool_input=upd), {})

    def test_bilingual_prompt_classifier_tiers_and_opt_outs(self):
        import sys
        code = """
import sys
sys.path.insert(0, sys.argv[1])
import prompts
cases = [
    ("안녕하세요", "chat", "ko", False, None),
    ("thanks!", "chat", "en", False, None),
    ("리뷰후, 수정진행해.", "dev", "ko", True, "변경"),
    ("구매 처리가 안되는 걸로 보여. 리뷰후, 수정진행해.", "dev", "ko", True, "변경"),
    ("리뷰 후 수정해 줘", "dev", "ko", True, "변경"),
    ("리뷰 후 고쳐줘", "dev", "ko", True, "오류 수정"),
    ("Review it and fix it", "dev", "en", True, "Bug Fix"),
    ("Review it, then change it", "dev", "en", True, "Update"),
    ("리뷰해줘", "chat", "ko", False, None),
    ("변경사항 리뷰해줘", "chat", "ko", False, None),
    ("리뷰해줘. 수정은 하지 마", "chat", "ko", False, None),
    ("리뷰해줘. 고치지 말고", "chat", "ko", False, None),
    ("리뷰 후 고쳐 주지 마", "chat", "ko", False, None),
    ("리뷰 후 수정 진행하지 마", "chat", "ko", False, None),
    ("Review a change", "chat", "en", False, None),
    ("Review the fix", "chat", "en", False, None),
    ("Review it but don't change anything", "chat", "en", False, None),
    ("Review it and do not fix it", "chat", "en", False, None),
    ("Review PR #23", "dev", "en", True, "#23 Code Review"),
    ("핸드오프해.", "dev", "ko", True, "핸드오프 작성"),
    ("핸드오프를 저장해줘", "dev", "ko", True, "핸드오프 작성"),
    ("인수인계 작성해 줘", "dev", "ko", True, "핸드오프 작성"),
    ("핸드오프 받고 진행해", "dev", "ko", True, "인수인계 작업 재개"),
    ("Prepare a handoff", "dev", "en", True, "Prepare Handoff"),
    ("Write a handoff", "dev", "en", True, "Prepare Handoff"),
    ("핸드오프하지 마", "chat", "ko", False, None),
    ("핸드오프 작성하지 마", "chat", "ko", False, None),
    ("핸드오프 저장해 주지 마", "chat", "ko", False, None),
    ("핸드오프해 주지 마", "chat", "ko", False, None),
    ("핸드오프하지 말고 진행해", "chat", "ko", False, None),
    ("핸드오프 받고 진행하지 마", "chat", "ko", False, None),
    ("Do not prepare a handoff", "chat", "en", False, None),
    ("핸드오프가 뭐야?", "lookup", "ko", False, "세션 설명"),
    ("핸드오프 받고 진행해도 될지 알려줘", "lookup", "ko", False, "세션 설명"),
    ("핸드오프 내용을 확인해 줘", "lookup", "ko", False, "세션 확인"),
    ("이전 담당자에게 인수인계 받아서 진행해. 결정할 부분은 물어봐.", "dev", "ko", True, "인수인계 작업 재개"),
    ("인수인계 받아서 진행해줘 그리고 결과를 알려줘", "dev", "ko", True, "인수인계 작업 재개"),
    ("핸드오프 받고 진행해 기존 제목 유지", "dev", "ko", True, None),
    ("인수인계 내용을 확인해 줘", "lookup", "ko", False, "세션 확인"),
    ("인수인계만 받고 진행하지 마", "chat", "ko", False, None),
    ("Take over from the previous developer", "dev", "en", True, "Resume Work"),
    ("Resume work from the handoff", "dev", "en", True, "Resume Work"),
    ("여전히 제목이 자동으로 안바뀌네.", "lookup", "ko", False, "자동제목 확인"),
    ("새 저장소에서 첫 요청부터 세션 제목 바뀌게 해.", "dev", "ko", True, "제목 변경"),
    ("새 프로젝트를 만들어 줘.", "dev", "ko", True, "프로젝트 생성"),
    ("프로젝트 생성해서 연결해.", "dev", "ko", True, "프로젝트 연결"),
    ("저장소를 새 프로젝트에 연결해 줘.", "dev", "ko", True, "프로젝트 연결"),
    ("프로젝트 생성하지 마.", "chat", "ko", False, None),
    ("프로젝트 연결해도 돼?", "chat", "ko", False, None),
    ("프로젝트 연결 확인만 해줘.", "chat", "ko", False, None),
    ("첫 요청에서 제목이 자동으로 바뀌도록 해 줘.", "dev", "ko", True, "자동제목 변경"),
    ("제목이 바뀌게 하지 마.", "chat", "ko", False, None),
    ("제목이 바뀌게 해 주지 마.", "chat", "ko", False, None),
    ("Automatic title still fails", "lookup", "en", False, "Auto Title Check"),
    ("의존성 업데이트해 줘", "dev", "ko", True, "의존성 변경"),
    ("Update dependencies", "dev", "en", True, "Dependencies Update"),
    (" " * 500 + "Fix the auth bug", "dev", "en", True, "Auth Bug Fix"),
    ("현재, 자동제목이 기존 제목이 있으면 못 바꾸는 걸로 고정되어 있니?", "lookup", "ko", False, "자동제목 확인"),
    ("Is auto-title currently hardcoded?", "lookup", "en", False, "Auto Title Check"),
    ("자동제목 로직 어때? 코드 변경없이 의견줘.", "analysis", "ko", False, "자동제목 검토"),
    ("What do you think about autosave? No code changes.", "analysis", "en", False, "Autosave Review"),
    ("릴리스 문서 정리해 줘", "lookup", "ko", False, "릴리스 확인"),
    ("릴리스 계획 확인해 줘", "lookup", "ko", False, "릴리스 계획 확인"),
    ("네가 추천하는 순서대로 위 3개 모두 구현후 배포해.", "dev", "ko", True, "배포"),
    ("Fix the auth bug. PRIVATE-TOKEN", "dev", "en", True, "Auth Bug Fix"),
    ("메모리 버그를 수정해 줘. PRIVATE-SECRET", "dev", "ko", True, "메모리 오류 수정"),
    ("pantry 저장소에서 고쳐", "dev", "ko", True, "오류 수정"),
    ("이거 고쳐줘", "dev", "ko", True, "오류 수정"),
    ("테스트 돌려봐", "dev", "ko", True, "테스트 검증"),
    ("훅 프로세스 관찰 결과입니다.\\n\\npantry 저장소에서 고쳐", "dev", "ko", True, "오류 수정"),
    ("안녕하세요\\n메모리 버그 고쳐줘", "dev", "ko", True, "메모리 오류 수정"),
    ("Optimize this prompt:\\nFix the memory bug", "chat", "en", False, None),
]
for text, tier, lang, dev, title in cases:
    info = prompts.classify(text)
    assert (info.tier, info.lang, info.dev, info.title) == (tier, lang, dev, title), (text, info)
    assert "PRIVATE" not in str(info.title)
handoff = prompts.classify("인수인계 받고 진행해. 기존 제목 유지. 메모리 사용 금지")
assert handoff.dev and handoff.title is None and handoff.opt_out_memory and handoff.opt_out_title, handoff
prepare = prompts.classify("핸드오프해. 기존 제목 유지. 메모리 사용 금지")
assert prepare.dev and not prepare.continuation and prepare.title is None and prepare.opt_out_memory, prepare
opt = prompts.classify("Keep the existing title and fix the auth bug without saving")
assert opt.dev and opt.opt_out_title and opt.opt_out_autosave and opt.title is None, opt
tail_opt = prompts.classify("관찰 로그입니다.\\n\\n이거 고쳐줘. 메모리 저장은 하지 마")
assert tail_opt.dev and tail_opt.opt_out_autosave and tail_opt.title == "오류 수정", tail_opt
"""
        subprocess.run([sys.executable, "-I", "-B", "-c", code, str(self.lab.plugin / "hooks")],
                       env=self.lab.env, check=True)

    def test_work_requests_and_opt_outs_are_not_confused_with_their_subject(self):
        import sys
        code = """
import sys
sys.path.insert(0, sys.argv[1])
import prompts
# (text, tier, title, memory opt-out, autosave opt-out)
cases = [
    # A polite question asks for the work.
    ("로그인 버그를 고쳐줄 수 있어?", "dev", "인증 오류 수정", False, False),
    ("로그인 버그 좀 고쳐 줄래?", "dev", "인증 오류 수정", False, False),
    ("캐시를 구현해 주실 수 있나요?", "dev", "성능 구현", False, False),
    ("테스트를 수정해 주시겠어요?", "dev", "테스트 변경", False, False),
    ("Can you fix the login bug?", "dev", "Bug Fix", False, False),
    ("Could you please update the docs?", "dev", "Docs Update", False, False),
    ("로그인 버그를 고쳐줄 수 있어? 메모리는 사용하지 마", "dev", "인증 오류 수정", True, True),
    # A real question does not.
    ("로그인 버그 수정 방법을 설명해 줄 수 있어?", "lookup", "인증 설명", False, False),
    ("로그인 버그는 왜 생겨?", "lookup", "인증 설명", False, False),
    ("로그인 버그를 수정했어?", "lookup", "인증 확인", False, False),
    ("로그인 버그를 고칠 수 있는 문제야?", "lookup", "인증 확인", False, False),
    ("배포해도 돼?", "lookup", "배포 확인", False, False),
    ("Can you explain the login bug fix?", "lookup", "Bug Explanation", False, False),
    ("Can you tell me how to fix the login bug?", "lookup", "Bug Check", False, False),
    # The subject of the work is not an opt-out.
    ("로컬에서만 재현되는 버그를 고쳐줘", "dev", "버그 오류 수정", False, False),
    ("로컬에서만 발생하는 로그인 오류를 수정해줘", "dev", "인증 오류 수정", False, False),
    ("메모리 누수 없이 캐시를 구현해줘", "dev", "성능 구현", False, False),
    ("읽기 전용 모드 버그를 고쳐줘", "dev", "버그 오류 수정", False, False),
    ("읽기 전용 모드에서 발생하는 버그를 고쳐줘", "dev", "버그 오류 수정", False, False),
    ("읽기 전용 모드를 구현해줘", "dev", "구현", False, False),
    ("Fix the read-only mode bug", "dev", "Bug Fix", False, False),
    ("Implement the cache without memory leaks", "dev", "Performance Implementation", False, False),
    # An actual refusal still applies, also next to such a subject.
    ("저장하지 마", "chat", None, False, True),
    ("메모리 쓰지 말고 버그 고쳐줘", "dev", "버그 오류 수정", False, True),
    ("메모리 저장 없이 버그 고쳐줘", "dev", "버그 오류 수정", False, True),
    ("로컬에서만 작업해", "chat", None, True, True),
    ("로컬에서만 버그를 고쳐줘", "dev", "버그 오류 수정", True, True),
    ("로컬에서만 재현되는 버그를 로컬에서만 고쳐줘", "dev", "버그 오류 수정", True, True),
    ("메모리 누수 없이 캐시를 구현해줘. 저장하지 마", "dev", "성능 구현", False, True),
    ("읽기 전용 모드 버그를 읽기 전용으로 분석해줘", "dev", "버그 분석", False, True),
    ("읽기 전용으로 버그를 분석해줘", "dev", "버그 분석", False, True),
    ("읽기 전용 모드로 버그를 분석해줘", "dev", "버그 분석", False, True),
    ("읽기 전용 모드에서 버그를 분석해줘", "dev", "버그 분석", False, True),
    ("읽기 전용 모드를 유지하고 버그를 분석해줘", "dev", "버그 분석", False, True),
    ("Fix the login bug without memory", "dev", "Bug Fix", True, False),
    ("Debug the login error in read-only mode", "dev", "Bug Analysis", False, True),
    ("Local-only. Fix the login bug", "chat", None, True, True),
    # A refusal also applies next to a request, in any of its forms. A defect in saving is not one.
    ("로그인 버그를 고쳐줘. 자동저장해 주지 마", "dev", "인증 오류 수정", False, True),
    ("로그인 버그를 고쳐줘. 저장해 주지 마세요", "dev", "인증 오류 수정", False, True),
    ("로그인 버그를 고쳐줘. 저장하지 말아줘", "dev", "인증 오류 수정", False, True),
    ("로그인 버그를 고쳐줘. 저장하지 않아도 돼", "dev", "인증 오류 수정", False, True),
    ("로그인 버그를 고쳐줘. 저장은 안 해도 돼", "dev", "인증 오류 수정", False, True),
    ("로그인 버그를 고쳐줘. 자동저장 끄고 진행해", "dev", "인증 오류 수정", False, True),
    ("로그인 버그를 고쳐줘. 메모리는 사용해 주지 마", "dev", "인증 오류 수정", True, True),
    ("Fix the login bug, but do not auto-save", "dev", "Bug Fix", False, True),
    ("Fix the login bug without autosave", "dev", "Bug Fix", False, True),
    ("저장해 주지 않는 버그를 고쳐줘", "dev", "버그 오류 수정", False, False),
    ("저장하지 못하는 버그를 고쳐줘", "dev", "버그 오류 수정", False, False),
    ("로그인 버그를 고쳐줘. 자동저장해 줘", "dev", "자동저장 오류 수정", False, False),
    # Asking for autosave opens it. Asking about it does not.
    ("자동저장해", "dev", None, False, False),
    ("자동 저장해 줘.", "dev", None, False, False),
    ("작업이 끝나면 자동저장해", "dev", None, False, False),
    ("Autosave this.", "dev", None, False, False),
    ("자동저장하지 마", "chat", None, False, True),
    ("자동저장해 주지 마", "chat", None, False, True),
    ("자동저장해. 메모리는 사용하지 마", "chat", None, True, True),
    ("자동저장해도 돼?", "lookup", "자동저장 확인", False, False),
    ("자동저장이 뭐야?", "lookup", "자동저장 설명", False, False),
]
wrong = []
for text, *expected in cases:
    info = prompts.classify(text)
    actual = [info.tier, info.title, info.opt_out_memory, info.opt_out_autosave]
    if actual != expected or info.dev != (expected[0] == "dev"):
        wrong.append((text, expected, actual))
assert not wrong, "\\n".join(map(str, wrong))
"""
        subprocess.run([sys.executable, "-I", "-B", "-c", code, str(self.lab.plugin / "hooks")],
                       env=self.lab.env, check=True)

    def test_advice_without_edits_can_be_saved_unless_refused(self):
        import sys
        code = """
import sys
sys.path.insert(0, sys.argv[1])
import prompts
# (text, saves, memory opt-out, autosave opt-out). None of these is a development request.
cases = [
    ("자동제목 로직 어때? 코드 변경없이 의견줘.", True, False, False),
    ("코드 수정 없이 캐시 구조를 검토해줘", True, False, False),
    ("로그인 버그 원인을 분석해줘. 코드는 수정하지 마", True, False, False),
    ("캐시 설계에 대해 의견만 줘", True, False, False),
    ("What do you think about autosave? No code changes.", True, False, False),
    ("Review the login design without changing any code", True, False, False),
    # A refusal to save is separate and still applies.
    ("코드 수정 없이 캐시 구조를 검토해줘. 저장하지 마", False, False, True),
    ("코드 수정 없이 캐시 구조를 검토해줘. 자동저장해 주지 마", False, False, True),
    ("코드 수정 없이 로컬에서만 캐시를 검토해줘", False, True, True),
    ("코드 수정 없이 캐시를 검토해줘. 메모리는 사용하지 마", False, True, True),
    ("Opinion only on the cache design, do not save", False, False, True),
    # Explanations, checks and talk about anything else stay as they were.
    ("코드 수정 없이 로그인 구조를 설명해줘", False, False, False),
    ("코드 수정 없이 연결 상태 확인해줘", False, False, False),
    ("의견만 줘", False, False, False),
    ("Opinion only: what lunch should I get?", False, False, False),
    # The limit can also come first.
    ("수정하지 마. 로그인 설계만 검토해줘", True, False, False),
    ("Don't modify files. Analyze the cache bug", True, False, False),
    ("수정하지 마. 저장하지 마. 로그인 설계만 검토해줘", False, False, True),
    ("수정하지 마\\n로그인 설계만 검토해줘", True, False, False),
    ("수정하지 마", False, False, False),
    ("수정하지 마. 로그인 구조를 설명해줘", False, False, False),
    ("수정하지 마. 연결 상태 확인해줘", False, False, False),
    ("Don't run the tests. Review and fix the login bug", False, False, False),
    # Common Korean limits next to the request, before or after it.
    ("수정하지 말고 로그인 설계만 검토해줘", True, False, False),
    ("코드는 고치지 말고 캐시 구조 의견 줘", True, False, False),
    ("로그인 버그는 수정하지 말고 원인만 분석해줘", True, False, False),
    ("로그인 설계만 검토해줘. 수정은 하지 마세요", True, False, False),
    ("코드 리뷰해줘. 파일은 건드리지 말아줘", True, False, False),
    ("수정하지 말고 로그인 설계만 검토해줘. 저장하지 마", False, False, True),
    ("수정하지 말고 로그인 구조를 설명해줘", False, False, False),
    # Edits requested elsewhere must not meet a hint against any edit.
    ("코드 수정 없이 문서만 수정해줘", False, False, False),
]
wrong = []
for text, *expected in cases:
    info = prompts.classify(text)
    actual = [prompts.saves(info), info.opt_out_memory, info.opt_out_autosave]
    if actual != expected or info.dev or bool(prompts.advice_hint(info)) != expected[0]:
        wrong.append((text, expected, actual, info.dev))
assert not wrong, "\\n".join(map(str, wrong))
# After development work, a request that only points back is about that work. A new topic is not.
for text in ("의견만 줘", "이 방식에 대한 의견만 줘", "두 번째 방안이 나을까? 의견만 줘", "코드 수정 없이 검토해줘",
             "이 방식 어때?", "Opinion only", "Just give me your thoughts on this approach"):
    assert prompts.saves(prompts.classify(text, continuing=True)), text
    assert not prompts.saves(prompts.classify(text)), text
for text in ("Opinion only: what lunch should I get?", "의견만 줘. 점심 뭐 먹을까?", "점심 메뉴 의견만 줘",
             "주말 여행지에 대해 의견만 줘", "Just your thoughts on this movie", "이 영화 어때?", "수정하지 마. 점심 뭐 먹지?"):
    assert not prompts.saves(prompts.classify(text, continuing=True)), text
# A design review needs no stated limit on edits. Then the hint leaves requested edits open.
for text in ("캐시 설계 어때?", "로그인 구조를 검토해줘", "API 설계 장단점 비교해줘",
             "What do you think about the cache design?", "Compare the two database schemas",
             "로그인 구조를 검토해줘\\n문제가 있으면 고쳐줘"):
    info = prompts.classify(text)
    assert prompts.saves(info) and not info.dev, text
    assert "Do not edit files" not in prompts.advice_hint(info), text
    assert "only if the request asks" in prompts.advice_hint(info), text
for text in ("로그인 구조를 검토해줘. 저장하지 마", "로컬에서만 캐시 설계를 검토해줘", "점심 메뉴 어때?",
             "빌드 상태 어때?", "테스트 결과는 어때?", "이 문서 요약해줘", "로그인 버그는 왜 생겨?", "배포해도 돼?"):
    info = prompts.classify(text)
    assert not prompts.saves(info) and not prompts.advice_hint(info), text
# A limit on one part does not turn requested work into advice.
for text, title in (("테스트는 수정하지 말고 로그인 버그를 고쳐줘", "인증 오류 수정"),
                    ("로그인 버그를 고쳐줘. 테스트는 수정하지 마", "인증 오류 수정"),
                    ("기존 API는 변경하지 말고 캐시 설계를 검토해서 구현해줘", "성능 구현"),
                    ("변경하지 말고 테스트만 추가해줘", "테스트 확장"),
                    ("수정하지 못하는 로그인 버그를 고쳐줘", "인증 오류 수정")):
    info = prompts.classify(text)
    assert info.dev and info.title == title and not prompts.advice_hint(info), (text, info.title)
info = prompts.classify("코드 리뷰해줘. 제목은 변경하지 마")
assert info.dev and info.opt_out_title and not prompts.advice_hint(info)
assert "Do not edit files" in prompts.advice_hint(prompts.classify("수정하지 말고 로그인 설계만 검토해줘"))
work = prompts.classify("로그인 버그를 고쳐줘")
assert prompts.saves(work) and not prompts.advice_hint(work)
"""
        subprocess.run([sys.executable, "-I", "-B", "-c", code, str(self.lab.plugin / "hooks")],
                       env=self.lab.env, check=True)

    def test_short_approvals_and_basic_work_need_a_goal_or_subject(self):
        import sys
        code = """
import sys
sys.path.insert(0, sys.argv[1])
import prompts
def dev(text, goal):
    return prompts.classify(text, continuing=goal).dev
# These name no work of their own. Only an earlier goal gives them one.
for text in ("진행해.", "진행해줘", "응, 진행해", "좋아, 그렇게 해", "계속 진행하자", "이대로 진행해 주세요", "라미 의견대로 해",
             "진행해. 문서는 나중에 볼게", "Go ahead", "Yes, please proceed.", "Do it",
             "안내 문구 다시 넣어", "화살표를 다시 넣어줘", "초안을 올려줘", "Put the notice back"):
    assert dev(text, True) and not dev(text, False), text
    assert prompts.classify(text, continuing=True).title is None, text
# A subject or a PR number is enough by itself.
for text, title in (("PR #57에 올려", "#57 작업"), ("응, 안내 문구 다시 넣고 PR #57에 올려", "#57 작업"),
                    ("커밋하고 푸시해", "Git 작업"), ("Push it to PR #57", "#57 Work"), ("Commit and push", "Git Work")):
    for goal in (True, False):
        info = prompts.classify(text, continuing=goal)
        assert info.dev and info.title == title, (text, info.title)
# Small talk, questions, checks and refusals stay out, also after earlier work.
for text in ("응", "네", "좋아", "고마워", "Ok", "Thanks", "진행해도 돼?", "진행해?", "진행하지 마", "그렇게 하지 마", "마음대로 해",
             "커밋했어?", "커밋하지 마", "커밋하고 푸시하지 마", "PR #57에 올리지 마", "올려 주지 마", "PR #57 상태 확인해줘",
             "연결 상태 확인해줘", "점심 뭐 먹지", "Should I go ahead?", "Don't push", "Push notifications look odd",
             "What does the last commit do?"):
    assert not dev(text, True) and not dev(text, False), text
for text in ("진행해. 저장하지 마", "커밋하고 푸시해. 자동저장하지 마", "Go ahead, but do not save"):
    assert prompts.classify(text, continuing=True).opt_out_autosave, text
"""
        subprocess.run([sys.executable, "-I", "-B", "-c", code, str(self.lab.plugin / "hooks")],
                       env=self.lab.env, check=True)

    def test_requested_autosave_opens_only_without_a_refusal(self):
        from tests.autosave import approved, setup_pair
        for client in setup_pair(self):
            client.lab.event("SessionStart", source="startup")
            for text, opens in (("자동저장해", True), ("로컬에서만 재현되는 버그를 고쳐줘", True),
                                ("로그인 버그를 고쳐줄 수 있어?", True), ("자동저장하지 마", False),
                                ("로그인 버그를 고쳐줘. 자동저장해 주지 마", False),
                                ("로컬에서만 작업해", False), ("로그인 버그는 왜 생겨?", False)):
                with self.subTest(client=client.identity["agent"], text=text):
                    self.assertEqual("Check account autosave" in str(client.submit(text)), opens)
            # An account approval from an earlier turn does not override a refusal either.
            approved(client)
            self.assertNotIn("autosave", str(client.submit("로그인 버그를 고쳐줘. 자동저장해 주지 마")))
            self.assertFalse({"save_probe", "save_grant"} & set(client.lab.state()))

    def test_codex_title_same_checkout_accepts_worktree_and_subdir(self):
        import sys
        lab = self.lab
        subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=t@example.invalid",
                        "commit", "--allow-empty", "-qm", "Init"], cwd=lab.repo, env=lab.env, check=True)
        wt = lab.home / "wt"
        subprocess.run(["git", "worktree", "add", "-q", "--detach", str(wt)], cwd=lab.repo, env=lab.env, check=True)
        sub = wt / "sub"
        sub.mkdir()
        other = lab.home / "other"
        lab.git_init(other)
        code = """
import sys
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0, sys.argv[1])
import titles
repo, wt, sub, other, home = map(Path, sys.argv[2:7])
ctx = SimpleNamespace(cwd=sub, repo=wt, primary=repo)
assert titles.same_checkout(sub, ctx)
assert titles.same_checkout(wt, ctx)
assert titles.same_checkout(repo, ctx)
assert not titles.same_checkout(other, ctx)
assert not titles.same_checkout(home, ctx)
away_ctx = SimpleNamespace(cwd=repo, repo=repo, primary=None, outside=home)
assert titles.same_checkout(home, away_ctx)
assert not titles.same_checkout(repo, away_ctx)
"""
        subprocess.run([sys.executable, "-I", "-B", "-c", code, str(lab.plugin / "hooks"),
                        str(lab.repo), str(wt), str(sub), str(other), str(lab.home)],
                       env=lab.env, check=True)
