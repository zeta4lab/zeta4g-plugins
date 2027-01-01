"""Synthetic 1.6.7 steps. A rewind appends reused step numbers to the same log."""
from tests.recording import Trace


def row(n, kind, source="MODEL", **fields):
    return dict(step_index=n, type=kind, source=source, status="DONE", **fields)


def ask(n, prompt="again"):
    return row(n, "USER_INPUT", "USER_EXPLICIT",
               content=f"<USER_REQUEST>\n{prompt}\n</USER_REQUEST>\n<CONTEXT>OMIT</CONTEXT>")


def reply(n, text, **kw):
    return row(n, "PLANNER_RESPONSE", content=text, **kw)


class Steps(Trace):
    agent = "agy"

    def test_appended_rewind_same_request_and_step(self):
        self.append(ask(0))
        a = self.start("a", "again", step=1)
        self.append(reply(1, "one"))
        self.end(a)
        self.append(ask(2))
        b = self.start("same", "again", step=3)
        self.append(row(3, "SYSTEM_MESSAGE", "SYSTEM_SDK", content="OMIT"), reply(4, "OMIT"))
        self.end(b)
        self.append(ask(2))
        c = self.start("same", "again", step=3)
        self.append(row(3, "SYSTEM_MESSAGE", "SYSTEM_SDK"), reply(4, "two"))
        self.end(c)
        self.check(self.read(a, c), ["again", "one"])
        with self.assertRaises(self.capture.Discard):
            self.read(b, c)
        self.check(self.read(c), ["again", "two"])

    def test_delayed_policy_tool_pair_child_and_mixed_providers(self):
        self.append(ask(0), row(1, "SYSTEM_MESSAGE", "SYSTEM_SDK", content="OMIT"),
                    row(2, "PLANNER_RESPONSE", model="backend/agent-A", tool_calls=[dict(name="read_file", args={})]))
        a = self.start("a", "again", step=1)
        self.append(row(3, "GENERIC", content="output"),
                    row(4, "PLANNER_RESPONSE", model="OMIT", tool_calls=[dict(name="invoke_subagent", args="OMIT")]),
                    row(5, "GENERIC", content="OMIT"), reply(6, "review", model="other:B"),
                    reply(7, "done"))
        data = self.read(self.end(a))
        self.check(data, ["again", "{}", "output", "review", "done"])
        self.assertEqual([s.get("model") for s in data["steps"] if s["role"] == "assistant"],
                         ["backend/agent-A", "other:B", None])
        self.assertFalse(any("call" in s for s in data["steps"]))

    def test_late_stop_and_record_arrival(self):
        self.append(ask(0))
        a = self.start("a", "again", step=1)
        self.end(a)
        with self.assertRaises(self.capture.Pending):
            self.read(a)
        self.append(reply(1, "done"), ask(2), reply(3, "OMIT"))
        self.check(self.read(a), ["again", "done"])
        a.pop("end")
        self.check(self.read(self.end(a)), ["again", "done"])

    def test_resume_after_checkpoint_or_fork(self):
        self.append(ask(0), reply(1, "OMIT"), row(2, "CHECKPOINT", content="OMIT"), ask(3))
        a = self.start("new", "again", session="fork", step=4)
        self.append(reply(4, "ok"))
        self.check(self.read(self.end(a)), ["again", "ok"])
        with self.assertRaises(self.capture.Discard):
            self.read(a, dict(a, session="different"))
        with self.assertRaises(self.capture.Discard):
            self.read(a, dict(a, path="another"))

    def test_bad_shape_gap_checkpoint_and_no_recording(self):
        for bad in (reply(2, "OMIT"), row(1, "NEW", content="OMIT"), row(1, "CHECKPOINT", content="OMIT")):
            self.append(ask(0))
            a = self.start("a", "again", step=1)
            self.append(bad)
            data = self.read(self.end(a))
            self.assertEqual(data["capture"], "summary")
            self.assertNotIn("OMIT", str(data))
        self.assertEqual(self.read(dict(a, path="", prompt="again"))["prompt"], "again")

    def test_mismatched_or_missing_anchor(self):
        self.append(ask(0))
        a = self.start("a", "unrelated", step=1)
        self.append(reply(1, "OMIT"))
        self.assertNotIn("steps", self.read(self.end(a)))
        self.assertNotIn("steps", self.read(dict(a, begin={})))
