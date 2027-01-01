"""Reduced app-server fixtures. A revert starts a new rollout in the same thread."""
from tests.recording import Trace, digest


def row(kind, **fields):
    return dict(type=kind, payload=fields)


def meta(sid="root", **kw):
    return row("session_meta", id=sid, session_id=sid, **kw)


def event(kind, tid, **kw):
    return row("event_msg", type=kind, turn_id=tid, **kw)


def message(role, text, **kw):
    kind = "input_text" if role == "user" else "output_text"
    return row("response_item", type="message", role=role, content=[dict(type=kind, text=text)], **kw)


def ask(key, text):
    return (event("task_started", key), row("turn_context", turn_id=key, model="OMIT-default"),
            message("user", text), event("item_completed", key, item=dict(type="UserMessage", content="OMIT")))


def answer(key, text):
    return (message("assistant", text, phase="final_answer"), event("task_complete", key, last_agent_message=text))


class Rollouts(Trace):
    agent = "codex"

    def test_parent_only_models_calls_and_repeated_turns(self):
        self.append(meta(), message("user", "OMIT injected settings"))
        item = self.start("t", "repeat")
        self.append(*ask("t", "repeat"), row("response_item", type="reasoning", summary="OMIT"),
                    message("assistant", "one", model="provider-a.v2"),
                    row("response_item", type="function_call", call_id="a", name="spawn_agent", arguments="OMIT"),
                    row("response_item", type="function_call_output", call_id="a", output="OMIT"),
                    row("response_item", type="function_call", call_id="b", name="exec_command", arguments="{}"),
                    row("response_item", type="function_call_output", call_id="b", output="two"),
                    message("assistant", "three", model="provider-b/exact"),
                    *answer("t", "end"), *ask("u", "repeat"), *answer("u", "OMIT next"))
        result = self.read(self.end(item, "end"))
        self.check(result, ["repeat", "one", "{}", "two", "three", "end"])
        self.assertEqual([s.get("model") for s in result["steps"] if s["role"] == "assistant"
                          and s["kind"] == "message"], ["provider-a.v2", "provider-b/exact", None])

    def test_revert_keeps_only_the_verified_prefix(self):
        self.append(meta())
        a = self.start("A", "same")
        before = self.append(*ask("A", "same"), *answer("A", "kept"))
        self.end(a, "kept")
        b = self.start("B", "same")
        self.append(*ask("B", "same"), *answer("B", "OMIT"))
        self.end(b, "OMIT")
        self.path = self.path.with_name("after.jsonl")
        self.append(meta(history_base=dict(thread_id="root", end_byte_offset=before["size"],
                                           end_ordinal_exclusive=7)))
        c = self.start("C", "same", parent_path=b["path"])
        self.append(*ask("C", "same"), *answer("C", "new"))
        self.end(c, "new")
        self.check(self.read(a, c), ["same", "kept"])
        with self.assertRaises(self.capture.Discard):
            self.read(b, c)
        self.check(self.read(c), ["same", "new"])
        with self.assertRaises(self.capture.Discard):
            self.read(a, dict(c, parent_path=None))

    def test_resume_compact_fork_and_child(self):
        self.append(meta("fork", forked_from_id="root"), *ask("old", "x"), *answer("old", "OMIT"),
                    event("task_started", "compact"), row("compacted", replacement_history=["OMIT"]),
                    event("task_complete", "compact"))
        item = self.start("new", "x", session="fork")
        self.append(*ask("new", "x"), *answer("new", "ok"))
        self.check(self.read(self.end(item, "ok")), ["x", "ok"])
        self.path = self.path.with_name("child.jsonl")
        self.append(meta(source={"subagent": {"thread_spawn": "child"}}))
        child = self.start("new", "x")
        self.append(*ask("new", "x"), *answer("new", "OMIT"))
        with self.assertRaises(self.capture.Discard):
            self.read(self.end(child, "OMIT"))

    def test_late_flush_partial_line_and_boundary(self):
        self.append(meta())
        item = self.start("t", "one")
        self.append(*ask("t", "one"))
        self.end(item, "last")
        with self.assertRaises(self.capture.Pending):
            self.read(item)
        self.append(*answer("t", "last"), *ask("t2", "one"), *answer("t2", "OMIT"))
        self.check(self.read(item), ["one", "last"])
        t = self.start("c", "one")
        self.append(*ask("c", "one"), row("compacted", message="OMIT"), *answer("c", "OMIT"))
        partial = self.read(self.end(t, "OMIT"))
        self.assertEqual(partial["capture"], "summary")
        self.assertNotIn("OMIT", str(partial))

    def test_no_path_incomplete_and_changed_files(self):
        missing = dict(self.start("t", "x"), path="", prompt="x")
        self.assertEqual(self.read(self.end(missing))["prompt"], "x")
        missing["prompt_hash"] = digest("other")
        self.assertNotIn("prompt", self.read(missing))
        self.append(meta())
        a = self.start("a", "x")
        self.append(*ask("a", "x"))
        with self.path.open("ab") as f:
            f.write(b'{"type":')
        with self.assertRaises(self.capture.Pending):
            self.read(self.end(a))
        self.path.rename(self.path.with_name("old"))
        self.append(meta(), *ask("a", "x"), *answer("a", "OMIT"))
        with self.assertRaises(self.capture.Discard):
            self.read(a)

    def test_unknown_interrupted_or_late_other_turn(self):
        self.append(meta())
        item = self.start("a", "x")
        self.append(*ask("a", "x"), row("new_event", content="OMIT"))
        partial = self.read(self.end(item, kind="Interrupt"))
        self.assertEqual(partial["prompt"], "x")
        self.assertNotIn("steps", partial)
        self.assertTrue(partial["capture_reason"])
        self.append(*ask("b", "x"), *answer("b", "OMIT"))
        self.assertEqual(self.read(self.end(item))["capture"], "summary")

    def test_unmatched_tool_output_and_interrupted_turn_have_no_steps(self):
        self.append(meta())
        a = self.start("A", "test")
        self.append(*ask("A", "test"), row("response_item", type="function_call_output", call_id="unknown",
                                          output="OMIT"), *answer("A", "OMIT"))
        self.assertNotIn("steps", self.read(self.end(a)))
        b = self.start("B", "test")
        self.append(*ask("B", "test"))
        self.end(b, kind="Interrupt")
        self.append(*answer("B", "OMIT"))
        self.assertNotIn("steps", self.read(b))
