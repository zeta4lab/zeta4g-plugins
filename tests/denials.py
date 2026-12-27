"""Every memory denial names a fixed cause and next step on each host, with no rejected text."""
import json

MID = "mem-" + "a" * 32
OTHER = "mem-" + "c" * 32
SID = "ses-" + "b" * 32
PRIVATE = "PRIVATE-EXAMPLE"
# Synthetic values. Each breaks one kind of content rule.
TEXT = {
    "Remove or reword unbroken runs": "See release-notes-graph-algorithms-step-five for details",
    "Remove email addresses": "Ask someone@example.invalid",
    "Remove local or parent paths": "Read /home/example/notes",
    "Remove labels for credentials": "password: " + PRIVATE,
    "Remove text shaped like a credential": "Use sk-" + PRIVATE,
    "Remove IP addresses": "Host 192.0.2.10",
    "Remove runs of nine or more digits": "Call 123456789",
    "Remove names of credential files": "Load server.pem",
    "Remove line breaks": "First\nSecond",
    "no leading or trailing spaces": " Padded",
    "It is empty or too long": "word " * 700 + "end",
}


class Denials:
    """The host test supplies prepare, reason, call, reply, new_prompt, away and state."""
    agent = device = None
    issues_later = False  # Whether a prompt can issue the start request ID, not only a session start.

    def expect(self, text, tool, args, **event):
        message = self.reason(tool, args, **event)
        self.assertIn(text, message)
        for value in (PRIVATE, MID, OTHER, SID, str(self.lab.home), "example.invalid", "release-notes"):
            self.assertNotIn(value, message)
        return message

    def save(self, **changes):
        return dict(project="alpha", agent=self.agent, device=self.device, request_id="fixture-only",
                    scope="personal", session_id=SID, type="decision", title="Search",
                    content="Keep the new index") | changes

    def access(self, role="write", consent=False):
        self.call("memory_projects", {}, dict(mode="personal", projects=["alpha", "beta"], project_access=[
            dict(project="alpha", role=role, write_consent_required=consent)]))

    def context(self):
        self.call("memory_context", dict(project="alpha", shared=False), dict(memories=[]))

    def start(self):
        self.access()
        self.context()
        self.call("memory_session_start", self.starting(), dict(session_id=SID))

    def starting(self, **changes):
        return dict(project="alpha", agent=self.agent, device=self.device,
                    request_id=self.state()["memory"].get("request")) | changes

    def test_projects_then_context_before_writes(self):
        self.prepare()
        context = dict(project="alpha", shared=False)
        for tool, args in (("memory_context", context), ("memory_save", self.save())):
            self.expect("Call memory_projects with no arguments", tool, args)
        self.start()
        self.new_prompt()
        self.expect("Call memory_projects with no arguments", "memory_save", self.save())
        self.access()
        # The original report. A fresh project check alone does not reopen writes.
        self.expect("Call memory_context for this project", "memory_save", self.save())
        self.context()
        self.call("memory_save", self.save(), dict(id=MID))

    def test_content_rule_names_the_field_and_never_the_text(self):
        self.prepare()
        self.start()
        for field in ("title", "content"):
            for hint, value in TEXT.items():
                with self.subTest(field=field, hint=hint):
                    message = self.expect(hint, "memory_save", self.save(**{field: value}))
                    self.assertIn("The content check rejected " + field, message)
                    self.assertIn("permissions are not the cause", message)
                    self.assertNotIn(value.strip(), message)
        self.expect("The content check rejected query", "memory_search",
                    dict(project="alpha", shared=False, query=TEXT["Remove email addresses"]))
        self.assertNotIn("pending_save", self.state())

    def test_prompt_received_elsewhere_or_not_recorded(self):
        self.prepare()
        self.start()
        self.away()
        for tool, args in (("memory_projects", {}), ("memory_context", dict(project="alpha", shared=False)),
                           ("memory_save", self.save())):
            self.expect("did not record this prompt", tool, args)
        self.expect("outside a Git checkout", "memory_projects", {}, cwd=self.lab.home)
        self.new_prompt()
        self.access()

    def test_request_session_and_identity(self):
        self.prepare()
        self.access()
        self.context()
        self.expect("Do not create one", "memory_session_start", self.starting(request_id="own-request"))
        self.expect("request_id is missing, malformed", "memory_session_start", self.starting(request_id=""))
        self.expect("agent or device does not match", "memory_session_start", self.starting(agent="other"))
        self.expect("agent or device does not match", "memory_session_start", self.starting(device="other"))
        self.expect("session does not match", "memory_save", self.save())
        self.call("memory_session_start", self.starting(), dict(session_id=SID))
        self.expect("already has a memory session", "memory_session_start", self.starting())
        self.expect("session does not match", "memory_save", self.save(session_id="ses-" + "d" * 32))
        end = dict(project="alpha", agent=self.agent, session_id=SID, summary=PRIVATE)
        self.expect("fixed summary", "memory_session_end", end)

    def test_conversation_started_outside_the_checkout(self):
        """A later prompt in the checkout can recall. Only some hosts then issue a start request ID."""
        self.prepare(elsewhere=True)
        self.access()
        self.context()
        if self.issues_later:
            self.call("memory_session_start", self.starting(), dict(session_id=SID))
            return
        self.assertNotIn("request", self.state()["memory"])
        message = self.expect("start a new conversation in the checkout", "memory_session_start",
                              self.starting(request_id="own-request"))
        self.assertNotIn("status checkpoint", message)
        self.expect("session does not match", "memory_save", self.save())

    def test_arguments_scope_project_and_candidates(self):
        self.prepare()
        self.expect("argument is missing, unsupported", "memory_projects", {"extra": PRIVATE})
        self.start()
        self.expect("sharing scope", "memory_context", dict(project="alpha", shared=True))
        self.expect("sharing scope", "memory_by_pr", dict(project="alpha", pr_number=4, shared_only=True))
        self.expect("sharing scope", "memory_save", self.save(scope="shared"))
        self.expect("Use only the project", "memory_context", dict(project="beta", shared=False))
        self.expect("Use only the project", "memory_save", self.save(project="beta"))
        for change in (dict(refs=[PRIVATE]), dict(type="other"), dict(importance=9), dict(title="")):
            self.expect("argument is missing, unsupported", "memory_save", self.save(**change))
        self.expect("argument is missing, unsupported", "memory_get", dict(project="alpha", id=7))
        self.expect("Fetch only a pending save", "memory_get", dict(project="alpha", id=OTHER))
        self.expect("does not permit this memory operation", "memory_link", dict(project="alpha"))

    def test_unverified_save_replay_and_duplicate(self):
        self.prepare()
        self.start()
        self.call("memory_save", self.save(), dict(id=MID))
        self.expect("earlier save is unverified", "memory_save",
                    self.save(request_id="another", content="Another result"))
        self.expect("already used for different input", "memory_save", self.save(content="Another result"))
        self.expect("already sent under another request_id", "memory_save", self.save(request_id="another"))

    def test_access_role_mode_and_connection(self):
        self.prepare()
        self.access(role="read")
        self.context()
        self.expect("no confirmed write access", "memory_session_start", self.starting())
        self.call("memory_projects", {}, dict(mode=PRIVATE, projects=[PRIVATE]))
        self.expect("did not confirm the connection mode", "memory_context", dict(project="alpha", shared=False))
        self.change_connection()
        self.expect("no longer matches this checkout's approval", "memory_projects", {})

    def test_read_only_and_local_checkouts(self):
        self.prepare(mode="read")
        self.access()
        self.context()
        self.expect("registered as read-only", "memory_save", self.save())
        self.local()
        self.expect("local checkpoints only", "memory_projects", {})

    def test_every_message_is_fixed_and_short(self):
        source = (self.package / "hooks/denial.py").read_text()
        scope = {}
        exec(compile(source, "denial.py", "exec"), scope)
        keys = list(scope["REASONS"]) + [f"{f}.{r}" for f in scope["FIELDS"] for r in scope["RULES"]]
        for key in keys:
            text = scope["message"](key)
            self.assertNotEqual(text, scope["UNKNOWN"], key)
            self.assertLess(len(text), 330, key)
            self.assertTrue(text.isascii() and text.endswith("."), key)
        for key in (None, "", PRIVATE, "content." + PRIVATE, PRIVATE + ".path"):
            self.assertEqual(scope["message"](key), scope["UNKNOWN"])
        self.assertEqual(scope["explain"](ValueError(PRIVATE)), scope["UNKNOWN"])
        self.assertIn("retry the same call once", scope["explain"](TimeoutError(PRIVATE)))


def decision(event):
    return (event.get("hookSpecificOutput") or {}).get("permissionDecision")


def reply(value):
    return {"structuredContent": json.loads(json.dumps(value))}
