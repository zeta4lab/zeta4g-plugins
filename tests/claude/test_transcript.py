"""Reduced records from local --resume-session-at, --fork-session and /compact."""
from tests.recording import Trace


def node(kind, uid, parent, session="root", **fields):
    return dict(type=kind, uuid=uid, parentUuid=parent, sessionId=session, **fields)


def user(key, parent, text="again", **fields):
    return node("user", "u"+key, parent, turnPromptId=key, promptId=key,
                message=dict(role="user", content=text), **fields)


def reply(uid, parent, text, model=None, stop="end_turn", **fields):
    return node("assistant", uid, parent, message=dict(role="assistant", stop_reason=stop,
                model=model, content=[dict(type="text", text=text)]), **fields)


class Messages(Trace):
    agent = "claude"

    def test_native_parent_rewind_and_late_stop(self):
        a = self.start("A", "again")
        self.append(user("A", None), node("attachment", "f", "uA"), reply("a", "f", "kept"),
                    node("system", "g", "a", subtype="stop_hook_summary"))
        b = self.start("B", "again")
        self.append(user("B", "g"), reply("b", "uB", "OMIT"))
        self.end(b, "OMIT")
        c = self.start("C", "again")
        self.append(user("C", "a"), reply("c", "uC", "new"))
        self.end(c, "new")
        self.end(a, "kept")
        self.check(self.read(a, c), ["again", "kept"])
        with self.assertRaises(self.capture.Discard):
            self.read(b, c)
        self.check(self.read(c), ["again", "new"])

    def test_fork_relabels_the_old_prompt_id_and_uses_the_same_text(self):
        d = self.start("D", "again", "fork")
        self.append(dict(user("A", None, session="fork"), promptId="D"),
                    reply("a", "uA", "OMIT copied", session="fork"),
                    user("D", "a", session="fork"), reply("d", "uD", "new", session="fork"))
        self.check(self.read(self.end(d, "new")), ["again", "new"])

    def test_tool_result_and_attachment_share_the_same_parent(self):
        # Claude Code 2.1.358 can write an attachment beside the result, then
        # another one between the result and the next assistant message.
        a = self.start("A", "again")
        self.append(user("A", None), node("attachment", "f", "uA"),
                    node("assistant", "call", "f", message=dict(role="assistant", model="maker/a",
                         stop_reason="tool_use", content=[dict(type="tool_use", id="t", name="Read", input={})])),
                    node("attachment", "side", "call", message={"content": "OMIT"}),
                    node("user", "result", "call", promptId="A", message=dict(role="user", content=[
                         dict(type="tool_result", tool_use_id="t", content="result")])),
                    node("attachment", "inline", "result"), reply("done", "inline", "answer", "other/b"))
        data = self.read(self.end(a, "answer"))
        self.check(data, ["again", "{}", "result", "answer"])
        self.assertEqual([s.get("model") for s in data["steps"]], [None, "maker/a", None, "other/b"])

    def test_compact_boundary_resumes_through_logical_parent(self):
        a = self.start("A", "again")
        self.append(user("A", None), reply("a", "uA", "first"))
        self.end(a, "first")
        self.append(node("system", "k", None, subtype="compact_boundary", logicalParentUuid="a"),
                    node("user", "m", "k", isCompactSummary=True, message={"content": "OMIT"}))
        b = self.start("B", "again")
        self.append(user("B", "m"), reply("b", "uB", "last"))
        self.end(b, "last")
        self.check(self.read(a, b), ["again", "first"])
        self.check(self.read(b), ["again", "last"])

    def test_blocks_children_and_model_changes(self):
        a = self.start("A", "again")
        self.append(user("A", None), reply("agent", "uA", "OMIT child", isSidechain=True),
                    reply("child", "uA", "OMIT child", agentId="agent"),
                    node("assistant", "a", "uA", message=dict(role="assistant", model="actual-1",
                         stop_reason="tool_use", content=[dict(type="thinking", thinking="OMIT"),
                          dict(type="tool_use", name="Agent", input="OMIT", id="child"),
                          dict(type="tool_use", name="Read", input={"k":1}, id="read")])),
                    node("user", "b", "a", message=dict(role="user", content=[
                         dict(type="tool_result", tool_use_id="child", content="OMIT"),
                         dict(type="tool_result", tool_use_id="read", content="result")])),
                    reply("c", "b", "two", "other-provider/id", None),
                    reply("d", "c", "done"))
        data = self.read(self.end(a, "done"))
        self.check(data, ["again", '{"k":1}', "result", "two", "done"])
        self.assertEqual([s.get("model") for s in data["steps"] if s["role"] == "assistant"],
                         ["actual-1", "other-provider/id", None])

    def test_late_append_or_another_prompt(self):
        a = self.start("A", "again")
        self.append(user("A", None))
        self.end(a, "done")
        with self.assertRaises(self.capture.Pending):
            self.read(a)
        self.append(reply("a", "uA", "done"), user("B", "a"), reply("b", "uB", "OMIT"))
        self.check(self.read(a), ["again", "done"])
        a["end"]["answer_hash"] = "changed"
        self.assertEqual(self.read(a)["capture"], "summary")

    def test_unrecognized_shape_subagent_and_no_recording(self):
        a = self.start("A", "again")
        self.append(user("A", None), node("assistant", "a", "uA", message={"content": ["OMIT"]}))
        self.assertNotIn("steps", self.read(self.end(a)))
        b = self.start("B", "again")
        self.append(user("B", "a", isSidechain=True))
        with self.assertRaises(self.capture.Discard):
            self.read(self.end(b))
        self.assertEqual(self.read(dict(a, path="", prompt="again"))["prompt"], "again")

    def test_rewind_to_same_user_before_the_answer_drops_the_old_response(self):
        a = self.start("A", "again")
        self.append(user("A", None), reply("a","uA","OMIT discarded"))
        self.end(a, "OMIT discarded")
        b = self.start("B", "again")
        self.append(user("B","uA"), reply("b","uB","new"))
        self.end(b, "new")
        with self.assertRaises(self.capture.Discard):
            self.read(a, b)
        self.check(self.read(b), ["again", "new"])
