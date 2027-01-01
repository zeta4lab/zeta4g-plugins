"""Every memory denial names a fixed cause and next step on each host, with no rejected text."""
from contextlib import contextmanager
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import uuid

from tests import briefing, paths, trace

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

# Stand in for the hook's interpreter. Hold every Git call, or chosen updates of matching files after the rename.
STALLED = """import os, runpy, subprocess, sys, time
where, first, last = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
run, replace, seen = subprocess.run, os.replace, 0
def held_run(command, *args, **kwargs):
    if where == "git" and command[0] == "/usr/bin/git":
        time.sleep(60)
    return run(command, *args, **kwargs)
def held_replace(source, target, **kwargs):
    global seen
    replace(source, target, **kwargs)
    if where in str(target):
        seen += 1
        if first <= seen <= last:
            time.sleep(60)
subprocess.run, os.replace = held_run, held_replace
sys.argv = sys.argv[6:]
runpy.run_path(sys.argv[0], run_name="__main__")
"""
RETRY = "could not finish checking this call in time. The call was not sent. Retry it once"
UNCLEARED = "could not clear its local record of this call. The call was not sent"


@contextmanager
def stalled(lab, where="git", first=1, last=1):
    with tempfile.TemporaryDirectory(dir=lab.home) as folder:
        script, shim = Path(folder, "stalled.py"), Path(folder, "python3")
        script.write_text(STALLED)
        shim.write_text(f'#!/bin/sh\nexec "{sys.executable}" -I -B "{script}" "{where}" {first} {last} "$@"\n')
        shim.chmod(0o700)
        path = lab.env["PATH"]
        lab.env["PATH"] = f"{folder}:{path}"
        try:
            yield
        finally:
            lab.env["PATH"] = path


class Deadline:
    """These hosts run a tool after its hook times out, so the hook must answer first."""
    def test_unfinished_check_is_denied_before_the_host_limit(self):
        self.prepare()
        self.start()
        # The lab stops the declared command at its declared limit, as the host does.
        with stalled(self.lab):
            self.expect(RETRY, "memory_save", self.save())
        self.assertNotIn("pending_save", self.state())
        self.call("memory_save", self.save(), dict(id=MID, similar=[]))

    def test_unsent_save_leaves_no_record_and_can_be_retried(self):
        self.prepare()
        self.start()
        before = self.state()
        with stalled(self.lab, "/state.json"):
            self.expect(RETRY, "memory_save", self.save())
        self.assertEqual(self.state(), before)
        self.call("memory_save", self.save(), dict(id=MID, similar=[]))

    def test_earlier_dispatched_save_stays_pending_after_a_late_retry(self):
        self.prepare()
        self.start()
        self.assertFalse(self.unasked("memory_save", self.save()))
        pending = self.state()["pending_save"]
        with stalled(self.lab, "/state.json"):
            self.expect(RETRY, "memory_save", self.save())
        self.assertEqual(self.state()["pending_save"], pending)
        self.expect("earlier save is unverified", "memory_save",
                    self.save(request_id="another", content="Another result"))

    def test_uncleared_record_names_the_unsent_recovery(self):
        self.prepare()
        self.start()
        with stalled(self.lab, "/state.json", last=99):
            self.assertIn("cancel-save", self.expect(UNCLEARED, "memory_save", self.save()))
        self.lab.checkpoint("cancel-save", why="Request was never sent")
        self.assertNotIn("pending_save", self.state())
        self.call("memory_save", self.save(request_id="another", content="Another result"), dict(id=MID, similar=[]))

    def test_deadline_leaves_room_before_the_host_limit(self):
        hooks = json.loads((self.package / "hooks/hooks.json").read_text())["hooks"]
        command, = hooks["PreToolUse"][0]["hooks"]
        source = (self.package / "hooks/run.py").read_text()
        seconds, grace = (float(re.search(rf"(?m)^{name} = ([\d.]+)", source)[1]) for name in ("SECONDS", "GRACE"))
        self.assertLessEqual(seconds + grace + 0.5, command["timeout"])


class Denials:
    """The host test supplies prepare, reason, call, reply, new_prompt, away and state."""
    agent = device = None

    def expect(self, text, tool, args, **event):
        message = self.reason(tool, args, **event)
        self.assertIn(text, message)
        for value in (PRIVATE, MID, OTHER, SID, str(self.lab.home), "example.invalid", "release-notes"):
            self.assertNotIn(value, message)
        return message

    def save(self, **changes):
        return dict(project="alpha", agent=self.agent, device=self.device, request_id="fixture-only",
                    scope="personal", basis="verified", type="decision", title="Search",
                    content="Keep the new index") | changes

    def access(self, role="write", consent=False, **features):
        features.setdefault("personal_references", True)
        self.call("memory_brief", {}, dict(features, mode="personal", projects=["alpha", "beta"], project_access=[
            dict(project="alpha", role=role, write_consent_required=consent)]))

    def context(self):
        self.call("memory_brief", dict(project="alpha", shared=False), briefing())

    def start(self):
        self.access()
        self.context()

    def test_projects_then_context_before_writes(self):
        self.prepare()
        context = dict(project="alpha", shared=False)
        for tool, args in (("memory_brief", context), ("memory_save", self.save())):
            self.expect("Call memory_brief without project", tool, args)
        self.start()
        self.new_prompt()
        self.expect("Call memory_brief without project", "memory_save", self.save())
        self.access()
        # The original report. A fresh project check alone does not reopen writes.
        self.expect("Call memory_brief for this project", "memory_save", self.save())
        self.context()
        self.call("memory_save", self.save(), dict(id=MID, similar=[]))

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
        for tool, args in (("memory_brief", {}), ("memory_brief", dict(project="alpha", shared=False)),
                           ("memory_save", self.save())):
            self.expect("did not record this prompt", tool, args)
        self.expect("outside a Git checkout", "memory_brief", {}, cwd=self.lab.home)
        self.new_prompt()
        self.access()

    def test_only_cli_can_start_or_close_work_and_model_needs_identity(self):
        self.prepare()
        self.start()
        for op in ("session_start", "session_end", "work_session", "work_turn", "work_steps",
                   "work_review", "work_export", "secret_list", "projects", "context", "stats", "update"):
            self.expect("does not permit", "memory_" + op, {"project": "alpha"})
        self.expect("request_id is missing, malformed", "memory_save", self.save(request_id=""))
        self.expect("agent or device does not match", "memory_save", self.save(agent="other"))
        self.expect("agent or device does not match", "memory_save", self.save(device="other"))
        self.expect("current hook's start_key", "memory_save", self.save(start_key=SID))
        for change in (dict(session_id=SID), dict(basis=None), dict(basis="accepted"),
                       dict(type="episode"), dict(type="task")):
            self.expect("argument is missing, unsupported", "memory_save", self.save(**change))

    def test_conversation_started_outside_the_checkout(self):
        """A later prompt in the checkout can recall and save."""
        self.prepare(elsewhere=True)
        self.start()
        self.call("memory_save", self.save(), dict(id=MID, similar=[]))

    def test_project_named_outside_any_checkout(self):
        self.prepare(elsewhere=True)
        self.lab.repo, repo = self.lab.home, self.lab.repo
        self.new_prompt()
        message = self.expect("outside a Git checkout", "memory_brief", {})
        self.assertTrue(message.endswith("project checkpoint, then call memory_brief. Registered projects: alpha."))
        self.choose("unknown")
        self.expect("outside a Git checkout", "memory_brief", {})
        self.assertIn("Project alpha selected", self.choose("alpha"))
        self.start()
        self.expect("Use only the project", "memory_brief", dict(project="beta", shared=False))
        self.expect("content check rejected", "memory_save", self.save(content=TEXT["Remove email addresses"]))
        self.call("memory_save", self.save(), dict(id=MID, similar=[]))
        # The choice lasts for the conversation. Each prompt still confirms access again.
        self.new_prompt()
        self.expect("Call memory_brief without project", "memory_save", self.save())
        self.access()
        # Another repository never inherits it.
        other = self.lab.home / "company"
        other.mkdir()
        self.lab.repo = other
        subprocess.run(["/usr/bin/git", "init", "-q", str(other)], check=True)
        self.expect("not registered for memory", "memory_brief", {})
        # A repository that Git cannot read, or a folder inside one, is still a repository.
        bare = self.lab.home / "bare"
        subprocess.run(["/usr/bin/git", "init", "-q", "--bare", str(bare)], check=True)
        (other / ".git/HEAD").unlink()
        for folder in (other, other / ".git", bare, bare / "refs"):
            self.lab.repo = folder
            self.expect("not registered for memory", "memory_brief", {})
        self.lab.repo = repo

    def test_arguments_scope_project_and_candidates(self):
        self.prepare()
        self.expect("argument is missing, unsupported", "memory_brief", {"extra": PRIVATE})
        self.start()
        self.expect("sharing scope", "memory_brief", dict(project="alpha", shared=True))
        self.expect("sharing scope", "memory_trace", trace(4, shared=True))
        self.expect("sharing scope", "memory_save", self.save(scope="shared"))
        self.expect("Use only the project", "memory_brief", dict(project="beta", shared=False))
        self.expect("Use only the project", "memory_save", self.save(project="beta"))
        for change in (dict(refs=[PRIVATE]), dict(type="other"), dict(importance=9), dict(title="")):
            self.expect("argument is missing, unsupported", "memory_save", self.save(**change))
        self.expect("argument is missing, unsupported", "memory_get", dict(project="alpha", id=7))
        self.expect("Fetch only a pending save", "memory_get", dict(project="alpha", ids=[OTHER]))
        self.expect("argument is missing, unsupported", "memory_link", dict(project="alpha"))

    def test_unverified_save_replay_and_duplicate(self):
        self.prepare()
        self.start()
        self.call("memory_save", self.save(), dict(id=MID, similar=[]))
        self.expect("earlier save is unverified", "memory_save",
                    self.save(request_id="another", content="Another result"))
        self.expect("already used for different input", "memory_save", self.save(content="Another result"))
        self.expect("already sent under another request_id", "memory_save", self.save(request_id="another"))

    def test_access_role_mode_and_connection(self):
        self.prepare()
        self.access(role="read")
        self.context()
        self.expect("no confirmed write access", "memory_save", self.save())
        self.call("memory_brief", {}, dict(mode=PRIVATE, projects=[PRIVATE]))
        self.expect("did not confirm the connection mode", "memory_brief", dict(project="alpha", shared=False))
        self.change_connection()
        self.expect("no longer matches this checkout's approval", "memory_brief", {})

    def test_read_only_and_local_checkouts(self):
        self.prepare(mode="read")
        self.access()
        self.context()
        self.expect("registered as read-only", "memory_save", self.save())
        self.local()
        self.expect("local checkpoints only", "memory_brief", {})

    def record(self, mid=MID, **changes):
        """A stored personal record. The writer can be another client of the same owner."""
        session = changes.pop("session", SID)
        links = [dict(relation="IN_SESSION", direction="out", target=session)] if session else []
        if old := changes.pop("supersedes", None):
            links.append(dict(relation="SUPERSEDES", direction="out", target=old))
        return dict(memory=dict(dict(id=mid, project="alpha", scope="personal", status="active", agent="other",
                                     device="elsewhere", basis="verified", type="decision", title="Search", importance=3,
                                     content="Keep the old index"), **changes), links=links)

    def revised(self, **changes):
        return self.record(OTHER, **dict(dict(agent=self.agent, device=self.device, supersedes=MID, basis="inferred",
                                              content="Keep the new index"), **changes))

    def update(self, **changes):
        return dict(project="alpha", agent=self.agent, device=self.device, id=MID, action="edit", request_id="revise-one",
                    content="Keep the new index") | changes

    def read(self, mid=MID, reply=None, **fields):
        return self.call("memory_get", dict(project="alpha", ids=[mid], **fields), dict(items=[reply or self.record(mid)]))

    def listed(self):
        self.access()
        self.call("memory_brief", dict(project="alpha", shared=False),
                  briefing([dict(id=MID, project="alpha", status="active")]))

    def test_history_stays_a_preview_and_stats_grant_no_candidates(self):
        self.prepare(mode="read")
        self.access(role="read")
        args = dict(project="alpha", shared=False)
        self.expect("does not permit", "memory_stats", dict(project="alpha"))
        self.expect("Use only the project", "memory_brief", dict(args, project="beta"))
        stats = dict(project="alpha", active=1, memories=2, sessions=3, active_by_type={"decision": 1})
        for change in (dict(project="beta"), dict(active=2), dict(active_by_type={"unknown": 1})):
            self.call("memory_brief", args, briefing(stats=stats | change))
            self.assertFalse(self.state()["memory"].get("access"))
            self.access(role="read")
        self.call("memory_brief", args, briefing([dict(id=MID, project="alpha")], stats=stats))
        get = dict(project="alpha", ids=[MID], history=2)
        self.expect("argument is missing", "memory_get", get)
        self.read()
        self.expect("argument is missing", "memory_get", dict(get, autosave_request_id="pa-unsupported"))
        for n in (0, 21, True):
            self.expect("argument is missing", "memory_get", dict(get, history=n))
        older = dict(project="alpha", id=OTHER, status="superseded", content="Obsolete prose")
        for bad in (dict(older, scope="shared"), dict(older, project="beta"), dict(older, status="active")):
            msg = self.call("memory_get", get, dict(items=[dict(self.record(), history=[bad])]))
            self.assertIn("Discard", str(msg))
        self.call("memory_get", get, dict(items=[dict(self.record(), history=[older])]))
        self.expect("Fetch only a pending save", "memory_get", dict(project="alpha", ids=[OTHER]))
        self.assertNotIn("Obsolete prose", json.dumps(self.state()))

    def test_manual_link_needs_two_verified_active_ids_and_outgoing_proof(self):
        self.prepare()
        self.listed()
        args = dict(project="alpha", id=MID, relation="RELATED_TO", target=dict(memory=OTHER))
        self.read()
        self.expect("Read both active records", "memory_link", args)
        for change in (dict(target=dict(memory=MID)), dict(target=dict(artifact="pr:0")), dict(related_id=OTHER), dict(request_id="new"), dict(id=True)):
            self.expect("argument is missing", "memory_link", args | change)
        self.call("memory_search", dict(project="alpha", shared=False, query="Index"),
                  dict(memories=[dict(project="alpha", id=OTHER)]))
        self.read(OTHER)
        self.assertFalse(self.unasked("memory_link", args))
        self.expect("earlier save is unverified", "memory_link", args)
        self.expect("earlier save is unverified", "memory_revise", self.update())
        self.observed("memory_link", args, dict(id=MID))
        self.assertEqual(self.state()["pending_save"]["id"], MID)
        self.assertNotIn(OTHER, json.dumps(self.state()))
        linked = self.record()
        linked["links"].append(dict(relation="RELATED_TO", direction="in", target=OTHER))
        self.read(reply=linked)
        self.assertIn("pending_save", self.state())
        linked["links"][-1]["direction"] = "out"
        self.read(reply=linked)
        self.assertNotIn("pending_save", self.state())
        self.assertEqual(self.state()["memory"]["verified"], MID)
        self.assertNotIn("written", self.state()["memory"])

    def test_link_with_lost_result_survives_turn_but_grants_no_other_write(self):
        self.prepare()
        self.listed()
        self.call("memory_search", dict(project="alpha", query="Index", shared=False),
                  dict(memories=[dict(project="alpha", id=OTHER)]))
        self.read()
        self.read(OTHER)
        args = dict(project="alpha", id=MID, relation="RELATED_TO", target=dict(memory=OTHER))
        self.assertFalse(self.unasked("memory_link", args))
        self.new_prompt()
        self.access()
        self.context()
        self.expect("earlier save is unverified", "memory_link", args)
        linked = self.record()
        linked["links"].append(dict(relation="RELATED_TO", direction="out", target=OTHER))
        self.read(reply=linked)
        self.assertNotIn("pending_save", self.state())

    def test_personal_save_link_and_revision_keep_artifacts_in_owner_project(self):
        self.prepare()
        self.start()
        save = self.save(refs=["pr:21", "file:src/private.py"])
        self.call("memory_save", save, dict(id=MID, similar=[]))
        saved = self.record(session=None, agent=self.agent, device=self.device, content=save["content"])
        saved["links"].append(dict(direction="out", relation="REFERENCES", target="pr:alpha:21"))
        self.read(reply=saved)
        self.assertIn("pending_save", self.state())
        saved["links"].append(dict(direction="out", relation="REFERENCES", target="file:alpha:src/private.py"))
        self.read(reply=saved)
        self.assertIn("pending_save", self.state())
        # Even a complete link preview cannot replace the targeted check.
        targets = [item["target"] for item in saved["links"]]
        self.read(reply=dict(saved, matched_refs=targets), refs=save["refs"])
        self.assertNotIn("pending_save", self.state())
        link = dict(project="alpha", id=MID, relation="REFERENCES", target=dict(artifact="branch:feat/test"))
        self.call("memory_link", link, dict(id=MID))
        ref = ["branch:feat/test"]
        saved["links"].append(dict(direction="out", relation="REFERENCES", target="branch:beta:feat/test"))
        self.read(reply=dict(saved, matched_refs=["branch:beta:feat/test"]), refs=ref)
        self.assertIn("pending_save", self.state())
        saved["links"][-1]["target"] = "branch:alpha:feat/test"
        self.read(reply=dict(saved, matched_refs=["branch:alpha:feat/test"]), refs=ref)
        self.assertNotIn("pending_save", self.state())
        self.call("memory_revise", self.update(content="Changed"), dict(id=OTHER))
        changed = self.revised(session=None, content="Changed")
        self.read(OTHER, changed)
        self.assertIn("pending_save", self.state())
        changed["links"].extend(saved["links"])
        self.read(OTHER, changed)
        self.assertNotIn("pending_save", self.state())
        for raw in ("src/private.py", "feat/test", "pr:alpha:21"):
            self.assertNotIn(raw, json.dumps(self.state()))

    def test_batch_cannot_confirm_a_write_or_reopen_a_verified_one(self):
        self.prepare()
        self.start()
        self.call("memory_brief", dict(project="alpha", shared=False),
                  briefing([dict(id=OTHER, project="alpha", status="active")]))
        save = self.save()
        self.call("memory_save", save, dict(id=MID, similar=[]))
        batch = dict(project="alpha", ids=[OTHER, MID])
        self.expect("earlier save is unverified", "memory_get", batch)
        saved = self.record(session=None, agent=self.agent, device=self.device, content=save["content"])
        self.read(reply=saved)
        self.assertEqual(self.state()["memory"]["verified"], MID)
        self.call("memory_get", batch, dict(items=[self.record(OTHER), saved]))
        self.assertNotIn("pending_save", self.state())
        self.assertEqual(self.state()["memory"]["verified"], MID)

    def test_targeted_personal_reference_check_requires_exact_pending_batch(self):
        self.prepare()
        self.access(personal_references=True)
        self.context()
        refs = [f"pr:{n}" for n in range(1, 16)] + ["file:/home/example/credentials.json"]
        targets = [item.replace(":", ":alpha:", 1) for item in refs]
        get = dict(project="alpha", ids=[MID], refs=refs)
        self.expect("argument is missing", "memory_get", get)
        save = self.save(refs=refs)
        self.call("memory_save", save, dict(id=MID, similar=[]))
        saved = self.record(session=None, agent=self.agent, device=self.device, content=save["content"])
        saved["links"] += [dict(direction="out", relation="REFERENCES", target=f"pr:alpha:{n}")
                           for n in range(100, 199)]
        for change in (dict(ids=[OTHER]), dict(project="beta"), dict(refs=refs[:-1]), dict(refs=[]),
                       dict(refs=refs + ["pr:42"]), dict(refs=refs[:-1] + ["pr:1"]),
                       dict(refs=refs[:-1] + ["pr:42"]), dict(history=1)):
            self.expect("argument is missing", "memory_get", dict(get, **change))
        # Unsolicited matches on a truncated ordinary read do not prove these edges.
        hint = self.read(reply=dict(saved, matched_refs=targets))
        self.assertIn("exact refs", str(hint))
        self.assertIn("pending_save", self.state())
        for matches in (None, targets[:-1], targets[:-1] + [targets[0]],
                        targets[:-1] + ["file:beta:/home/example/credentials.json"],
                        targets + ["pr:alpha:42"], targets[:-1] + [True]):
            self.call("memory_get", get, dict(items=[dict(saved, matched_refs=matches)]))
            self.assertIn("pending_save", self.state())
        self.call("memory_get", get, dict(items=[dict(saved, matched_refs=targets[::-1])]))
        self.assertNotIn("pending_save", self.state())
        self.expect("argument is missing", "memory_get", get)
        link = dict(project="alpha", id=MID, relation="REFERENCES", target=dict(artifact="branch:feat/new"))
        self.call("memory_link", link, dict(id=MID))
        self.expect("argument is missing", "memory_get", get)
        self.expect("argument is missing", "memory_get", dict(get, ids=[OTHER], refs=["branch:feat/new"]))
        self.read(reply=dict(saved, matched_refs=["branch:alpha:feat/new"]), refs=["branch:feat/new"])
        self.assertNotIn("pending_save", self.state())
        for label in ("credentials.json", "feat/new", "pr:alpha:42"):
            self.assertNotIn(label, json.dumps(self.state()))

    def test_topic_head_requires_review_and_exact_readback(self):
        self.prepare()
        self.start()
        topic = "index-refresh"
        save = self.save(topic=topic, importance=4)
        self.expect("Check this topic", "memory_save", save)
        query = dict(project="alpha", shared=False, topic=topic)
        self.call("memory_brief", dict(query, limit=1), briefing())
        self.expect("Check this topic", "memory_save", save)
        head = dict(id=MID, project="alpha", status="active", topic=topic)
        self.call("memory_brief", query, briefing([head]))
        self.expect("Read the current record", "memory_save", save)
        self.read(reply=self.record(topic_key=topic))
        self.call("memory_save", save, dict(id=OTHER, similar=[]))
        result = self.record(OTHER, agent=self.agent, device=self.device, content=save["content"],
                             session=None, topic_key=topic, importance=4)
        self.read(OTHER, result)
        self.assertIn("pending_save", self.state())
        result["links"].append(dict(relation="SUPERSEDES", direction="out", target=MID))
        self.read(OTHER, dict(result, memory=dict(result["memory"], topic_key="other")))
        self.assertIn("pending_save", self.state())
        self.read(OTHER, result)
        self.assertNotIn("pending_save", self.state())
        self.assertEqual(self.state()["memory"]["verified"], OTHER)
        self.assertNotIn(topic, json.dumps(self.state()))

    def test_revision_needs_a_read_and_a_verified_readback(self):
        self.prepare()
        self.expect("Call memory_brief without project", "memory_revise", self.update())
        self.listed()
        self.expect("Read the current record first", "memory_revise", self.update())
        self.read()
        self.call("memory_revise", self.update(), dict(id=OTHER))
        self.assertEqual(self.state()["pending_save"]["id"], OTHER)
        self.expect("earlier save is unverified", "memory_revise", self.update(request_id="two", title="Other"))
        self.read(OTHER, self.revised())
        state = self.state()
        self.assertEqual(state["memory"]["verified"], OTHER)
        self.assertNotIn("pending_save", state)
        self.assertNotIn("written", state["memory"])
        for text in ("Keep the new index", "Keep the old index"):
            self.assertNotIn(text, json.dumps(state))
        # The replaced ID is no longer current. The verified revision can be edited again.
        self.expect("Read the current record first", "memory_revise", self.update(request_id="three"))
        self.call("memory_revise", self.update(id=OTHER, request_id="four", title="Index"),
                  dict(id="mem-" + "e" * 32))

    def test_importance_change_preserves_basis(self):
        self.prepare()
        self.listed()
        self.read()
        edit = dict(self.update(importance=5))
        del edit["content"]
        self.call("memory_revise", edit, dict(id=OTHER))
        item = self.revised(importance=5, content="Keep the old index")
        self.read(OTHER, item)
        self.assertIn("pending_save", self.state())
        item["memory"]["basis"] = "verified"
        self.read(OTHER, item)
        self.assertEqual(self.state()["memory"]["verified"], OTHER)

    def test_revision_grant_ends_with_the_prompt(self):
        self.prepare()
        self.listed()
        self.read()
        self.new_prompt()
        self.listed()
        self.expect("Read the current record first", "memory_revise", self.update())

    def test_revision_readback_must_match_every_kept_field(self):
        for change in (dict(content="Another result"), dict(title="Changed"), dict(type="task"), dict(importance=5),
                       dict(basis="verified"),
                       dict(session="ses-" + "d" * 32), dict(supersedes="mem-" + "f" * 32), dict(supersedes=None),
                       dict(agent="other"), dict(device="elsewhere")):
            with self.subTest(change=change):
                self.setUp()
                self.prepare()
                self.listed()
                self.read()
                self.call("memory_revise", self.update(), dict(id=OTHER))
                self.read(OTHER, self.revised(**change))
                self.assertIn("pending_save", self.state())
                self.assertNotIn("verified", self.state()["memory"])

    def test_lost_revision_reply_allows_only_the_same_request(self):
        self.prepare()
        self.listed()
        self.read()
        self.call("memory_revise", self.update(), {})
        self.assertNotIn("id", self.state()["pending_save"])
        self.new_prompt()
        self.listed()
        self.expect("earlier save is unverified", "memory_revise", self.update(request_id="two"))
        self.expect("earlier save is unverified", "memory_revise", self.update(content="Another result"))
        self.call("memory_revise", self.update(), dict(id=OTHER))
        self.read(OTHER, self.revised())
        self.assertEqual(self.state()["memory"]["verified"], OTHER)

    def test_revision_reply_cannot_reuse_the_replaced_id(self):
        self.prepare()
        self.listed()
        self.read()
        self.call("memory_revise", self.update(), dict(id=MID))
        self.assertNotIn("id", self.state()["pending_save"])

    def test_revision_arguments_identity_and_content(self):
        self.prepare()
        self.listed()
        self.read()
        unchanged = self.update()
        unchanged.pop("content")
        for args in (unchanged, self.update(action="state"), self.update(action="replace"), self.update(scope="shared"), self.update(session_id=SID), self.update(refs=[PRIVATE]),
                     self.update(type="task"), self.update(importance=9), self.update(title=""), self.update(id=7)):
            self.expect("argument is missing, unsupported", "memory_revise", args)
        self.expect("Use only the project", "memory_revise", self.update(project="beta"))
        self.expect("agent or device does not match", "memory_revise", self.update(agent="other"))
        self.expect("agent or device does not match", "memory_revise", self.update(device="other"))
        self.expect("request_id is missing, malformed", "memory_revise", self.update(request_id=""))
        self.expect("The content check rejected content", "memory_revise",
                    self.update(content=TEXT["Remove email addresses"]))
        self.assertNotIn("pending_save", self.state())
        self.access(role="read")
        self.context()
        self.expect("no confirmed write access", "memory_revise", self.update())

    def test_revision_needs_a_writable_checkout(self):
        self.prepare(mode="read")
        self.listed()
        self.read()
        self.expect("registered as read-only", "memory_revise", self.update())

    def test_automatic_updates_are_an_explicit_choice(self):
        self.prepare()
        file = self.lab.home / ".config/zeta4g-pantry/updates.json"
        self.listed()
        self.read()
        self.assertFalse(self.unasked("memory_revise", self.update()))
        self.new_prompt()
        self.lab.manage("updates", "--auto")
        self.assertEqual(file.stat().st_mode & 0o777, 0o600)
        self.assertEqual(json.loads(self.lab.manage("doctor", "--json"))["personal_updates"], "automatic")
        self.listed()
        # The choice removes a question. It never removes a check.
        self.expect("earlier save is unverified", "memory_revise", self.update(request_id="two"))
        self.assertTrue(self.unasked("memory_revise", self.update()))
        self.observed("memory_revise", self.update(), dict(id=OTHER))
        self.assertTrue(self.unasked("memory_get", dict(project="alpha", ids=[OTHER])))
        self.observed("memory_get", dict(project="alpha", ids=[OTHER]), dict(items=[self.revised()]))
        self.assertEqual(self.state()["memory"]["verified"], OTHER)
        self.expect("Read the current record first", "memory_revise", self.update(request_id="three"))
        self.expect("The content check rejected content", "memory_revise",
                    self.update(id=OTHER, request_id="three", content=TEXT["Remove email addresses"]))
        self.assertFalse(self.unasked("memory_save", self.save()))
        self.expect("earlier save is unverified", "memory_revise", self.update(id=OTHER, request_id="another"))
        self.lab.checkpoint("cancel-save", why="Test call was not dispatched")
        for broken in (dict(version=1, checkouts={str(self.lab.repo): dict(project="beta")}),
                       dict(version=2, checkouts={}), dict(version=1, checkouts=[])):
            file.write_text(json.dumps(broken))
            self.assertFalse(self.unasked("memory_revise", self.update(id=OTHER, request_id="three")))
        file.unlink()
        self.lab.manage("updates", "--auto")
        self.lab.manage("updates", "--ask")
        self.assertEqual(json.loads(self.lab.manage("doctor", "--json"))["personal_updates"], "ask")

    def test_automatic_updates_stay_in_their_checkout(self):
        self.prepare(elsewhere=True)
        self.lab.manage("updates", "--auto")
        self.lab.repo, repo = self.lab.home, self.lab.repo
        self.new_prompt()
        self.assertNotIn("updates approved", self.choose("alpha"))
        self.listed()
        self.read()
        self.assertFalse(self.unasked("memory_revise", self.update()))
        self.observed("memory_revise", self.update(), dict(id=OTHER))
        self.lab.repo = repo
        self.new_prompt()
        self.listed()
        self.assertTrue(self.unasked("memory_get", dict(project="alpha", ids=[OTHER])))

    def test_automatic_updates_end_with_the_connection(self):
        self.prepare()
        self.lab.manage("updates", "--auto")
        self.register_another_server()
        self.assertEqual(json.loads(self.lab.manage("doctor", "--json"))["personal_updates"], "ask")
        self.lab.manage("updates", "--auto")
        self.assertEqual(json.loads(self.lab.manage("doctor", "--json"))["personal_updates"], "automatic")

    def link(self, name="linked"):
        """Add a linked worktree of the registered checkout and continue there in a new conversation."""
        def git(*args):
            subprocess.run(["/usr/bin/git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid", *args],
                           check=True, cwd=self.main, env=self.lab.env, capture_output=True)
        self.main = self.lab.repo
        git("commit", "--allow-empty", "-qm", "Fixture")
        git("worktree", "add", "-q", "--detach", str(self.lab.home / name))
        self.enter(self.lab.home / name)

    def enter(self, root):
        self.lab.repo = root
        self.lab.sid = str(uuid.uuid4())
        self.new_prompt()

    def doctor(self):
        return json.loads(self.lab.manage("doctor", "--json"))

    def test_linked_worktree_follows_its_main_checkout(self):
        self.prepare()
        self.link()
        self.assertEqual(self.doctor()["registration"], "worktree")
        self.assertEqual(self.doctor()["project"], "alpha")
        self.start()
        self.call("memory_save", self.save(), dict(id=MID, similar=[]))
        nested = self.lab.repo / "nested"
        nested.mkdir()
        self.enter(nested)
        self.access()
        # Neither a copied link nor a separate repository inherits anything.
        copied = self.lab.home / "copied"
        copied.mkdir()
        (copied / ".git").write_bytes((self.lab.home / "linked/.git").read_bytes())
        other = self.lab.home / "separate"
        subprocess.run(["/usr/bin/git", "init", "-q", str(other)], check=True)
        for root in (copied, other):
            self.lab.repo = root
            self.expect("not registered for memory", "memory_brief", {})
        self.lab.repo = self.main
        self.assertEqual(self.doctor()["registration"], "checkout")

    def test_linked_worktree_entry_wins(self):
        self.prepare()
        self.link()
        policy = json.loads(self.lab.policy.read_text())
        entry = dict(policy["repositories"][str(self.main)], project="beta", worktree_of=str(self.main))
        policy["repositories"][str(self.lab.repo)] = entry
        self.lab.policy.write_text(json.dumps(policy))
        self.assertEqual((self.doctor()["registration"], self.doctor()["project"]), ("checkout", "beta"))
        # An entry that does not match the link blocks inheritance instead of falling back.
        entry.pop("worktree_of")
        self.lab.policy.write_text(json.dumps(policy))
        self.expect("not registered for memory", "memory_brief", {})

    def test_linked_worktree_follows_automatic_updates(self):
        self.prepare()
        self.lab.manage("updates", "--auto")
        self.link()
        self.assertEqual(self.doctor()["personal_updates"], "automatic")
        self.listed()
        self.read()
        self.assertTrue(self.unasked("memory_revise", self.update()))
        linked, main = self.lab.repo, self.main

        def modes():
            rows = []
            for self.lab.repo in (main, linked):
                rows.append(self.doctor()["personal_updates"])
            return rows

        self.lab.manage("updates", "--ask")
        self.assertEqual(modes(), ["automatic", "ask"])
        self.lab.manage("updates", "--auto")
        self.lab.repo = main
        self.lab.manage("updates", "--ask")
        self.assertEqual(modes(), ["ask", "automatic"])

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

    def test_pre_switch_pending_is_never_translated_or_replayed(self):
        self.prepare()
        self.start()
        path, = self.lab.home.rglob(f"{self.lab.sid}/state.json")
        old = dict(id=MID, input="unconfirmed", session_id=SID)
        for pending in (old, dict(old, revises="unknown"), dict(old, link="unknown")):
            path.write_text(json.dumps(dict(self.state(), pending_save=pending)))
            self.new_prompt()
            self.start()
            self.assertIn("Never translate or resend", str(self.lab.checkpoint("status")))
            self.expect("earlier save is unverified", "memory_save", self.save())
            self.expect("earlier save is unverified", "memory_revise", self.update())
            self.expect("earlier save is unverified", "memory_link", dict(project="alpha"))
            self.read()
            self.assertEqual(self.state()["pending_save"], pending)

    def test_only_valid_review_and_pr_previews_authorize_ordered_batch(self):
        self.prepare()
        self.start()
        source = dict(id=MID, project="alpha", scope="personal", status="active")
        second = dict(source, id=OTHER)
        self.call("memory_trace", trace(4), paths(4, source, project="beta"))
        self.start()
        for change in (dict(depth=2), dict(relations=["DERIVED_FROM"]), {"from": dict(artifact="pr:beta:4")}):
            self.expect("argument is missing", "memory_trace", trace(4) | change)
        self.call("memory_trace", trace(4), paths(4, source))
        batch = dict(project="alpha", ids=[MID, OTHER])
        self.expect("Fetch only", "memory_get", batch)
        self.call("memory_review", dict(project="alpha", shared=False, kinds=["unverified"]),
                  dict(items=[dict(kind="unverified", memory=second)]))
        self.expect("Read the current record first", "memory_revise", self.update())
        for items in ([self.record(OTHER), self.record()], [self.record(), None],
                      [self.record(), self.record(OTHER, project="beta")]):
            self.assertIn("Discard", str(self.call("memory_get", batch, dict(items=items))))
            self.assertFalse(self.state()["memory"].get("revisable"))
        self.call("memory_get", batch, dict(items=[self.record(), self.record(OTHER)]))
        self.assertEqual(len(self.state()["memory"]["revisable"]), 2)
        self.call("memory_revise", self.update(), dict(id="mem-" + "d" * 32))
        self.expect("earlier save is unverified", "memory_get", batch)

    def test_checkpoint_filter_blocks_homoglyphs_and_allows_benign_prose(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("pantry_checkpoint_test",
                                                      self.package / "hooks/checkpoint.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        for benign in ("Fix cookie handling", "Prevent secret leakage", "Skip authorization check",
                       "Update password reset flow", "Use bearer header",
                       "task-management", "mask-sensitive-fields", "AsiaPacific region", "credentialsValidator.py"):
            with self.subTest(benign=benign):
                self.assertEqual(mod.clean(benign, 300), benign)
        for bad in ("Contact user＠example.invalid", "Visit https：//example.invalid",
                    "ｐａｓｓｗｏｒｄ： example", "token＝secret123",
                    "Bearer tok12345", "Bearer abcdefghijklmnop",
                    "sk-" + "A" * 10, "AKIA" + "Q" * 16, "ASIA" + "Q" * 16,
                    "eyJ" + "A" * 12, "credentials.json", "ｓｋ－" + "Z" * 14):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    mod.clean(bad, 300)
        with self.assertRaisesRegex(mod.CheckpointError, r"\+#_\.\(\)"):
            mod.validate({"stage": "begin", "title": "Fix, test", "goal": "Repair", "plan": "Check"})

    def test_deleted_away_checkout_does_not_crash(self):
        self.prepare(elsewhere=True)
        repo = self.lab.repo
        moved = self.lab.home / "moved-away"
        self.lab.repo = self.lab.home
        try:
            self.new_prompt()
            self.assertIn("Project alpha selected", self.choose("alpha"))
            repo.rename(moved)
            self.new_prompt()
            self.expect("outside a Git checkout", "memory_brief", {})
        finally:
            if moved.exists() and not repo.exists():
                moved.rename(repo)
            self.lab.repo = repo


def decision(event):
    return (event.get("hookSpecificOutput") or {}).get("permissionDecision")


def reply(value):
    return {"structuredContent": json.loads(json.dumps(value))}
