"""A native memory_save is for durable knowledge. Only its verified origin can join a turn."""
from tests import briefing
import json
import unittest
import uuid

from tests.work import CLIENTS, Events, rows

SID = "ses-" + "2"*32
MID = "mem-" + "1"*32


class Knowledge(unittest.TestCase):
    def call(self, e, tool, args, result=None, *, deny=False):
        lab = e.lab
        name = "memory_" + tool
        if e.agent == "agy":
            ev = lab.memory(name, args)
            pre = lab.event("PreToolUse", **ev)
            self.assertEqual(pre["decision"], "deny" if deny else "allow", tool)
            if not deny:
                lab.event("PostToolUse", **ev, result=json.dumps(result), error="")
                lab.invoke(1)
        else:
            ev = dict(tool_use_id=str(uuid.uuid4()), tool_name="mcp__my-zeta4g__" + name,
                      tool_input=args, mcp_server=dict(name="my-zeta4g", source="user"))
            pre = lab.event("PreToolUse", **ev)
            if deny:
                self.assertEqual(pre["hookSpecificOutput"]["permissionDecision"], "deny", tool)
            else:
                self.assertEqual(pre, {}, tool)
                if e.agent == "codex":
                    self.assertEqual(lab.event("PermissionRequest", **ev), {})
                lab.event("PostToolUse", **ev, tool_response={"structuredContent": result})

    def test_reviewed_knowledge_requires_a_verified_link_to_this_turn(self):
        for agent in CLIENTS:
            with self.subTest(agent=agent):
                e = Events(self, agent)
                item = e.start()
                turn = item["turn"]
                save = dict(agent=agent, project=item["project"], device=item["device"], scope="personal",
                            type="decision", basis="verified", request_id="chosen", start_key=item["start_key"],
                            title="Fixture", content="Use a stable test identifier.")
                self.call(e, "save", save, deny=True)
                self.call(e, "brief", dict(project="alpha", shared=False), briefing())
                for fields in (dict(start_key="zs-"+"f"*32), dict(session_id=SID), dict(start_request_id="old"),
                               dict(autosave_revision="e"*64), dict(agent="wrong"), dict(device="wrong"),
                               dict(scope="shared"), dict(type="episode"), dict(type="task")):
                    self.call(e, "save", dict(save, **fields), deny=True)
                self.call(e, "session_start", dict(project="alpha",agent=agent, device=item["device"],
                                                   request_id="retired"), deny=True)
                self.call(e, "work_turn", item, deny=True)
                self.call(e, "save", save, dict(session_id=SID, id=MID, duplicate=False, similar=[]))
                e.report(turn, {"derived":[MID]}, ok=False)
                record = dict(save, id=MID, status="active")
                for k in ("request_id", "start_key"):
                    del record[k]
                link = dict(relation="IN_SESSION", direction="out", target=SID)
                read = dict(project="alpha", ids=[MID])
                for fields, rel in ((dict(device="other"), link), ({}, dict(link, target="ses-"+"3"*32)),
                                    (dict(content="Different"), link)):
                    self.call(e, "get", read, dict(items=[dict(memory=dict(record, **fields), links=[rel])]))
                    self.assertIn("pending_save", e.lab.state())
                    e.report(turn, {"derived":[MID]}, ok=False)
                self.call(e, "get", read, dict(items=[dict(memory=record, links=[link])]))
                self.assertNotIn("pending_save", e.lab.state())
                self.assertEqual(e.lab.state()["memory"]["verified"], MID)
                e.report(turn, {"derived":[MID]})
                self.assertEqual(rows(e.lab)[0]["model"], {"derived":[MID]})
                self.assertNotIn(save["content"], str(e.lab.state()))
                e.stop()
                e.prompt("Follow up")
                e.report(rows(e.lab)[1]["turn"], {"derived":[MID]}, ok=False)

    def test_no_save_does_not_grant_an_unrelated_manual_write(self):
        for agent in CLIENTS:
            with self.subTest(agent=agent):
                e = Events(self, agent)
                e.prompt("Inspect this. Do not save.")
                e.projects()
                self.call(e, "brief", dict(project="alpha", shared=False), briefing())
                self.call(e, "session_start", dict(project="alpha", agent=agent,
                          device="lab" if agent=="codex" else "workstation",
                          request_id="retired"), deny=True)
                self.assertEqual(rows(e.lab), [])

    def test_duplicate_from_an_older_session_clears_only_after_exact_readback(self):
        for agent in CLIENTS:
            with self.subTest(agent=agent):
                e = Events(self, agent)
                item = e.start()
                self.call(e, "brief", dict(project="alpha", shared=False), briefing())
                record = dict(agent=agent, project="alpha", device=item["device"], scope="personal",
                              type="decision", basis="verified", title="Reuse", content="Keep this prior decision.")
                save = dict(record, request_id="reuse", start_key=item["start_key"])
                self.call(e, "save", save, dict(id=MID, duplicate=True, session_id=SID, similar=[]))
                original = dict(relation="IN_SESSION", direction="out", target="ses-" + "3" * 32)
                current = dict(original, target=SID)
                get = dict(project="alpha", ids=[MID])
                data = dict(record, id=MID, status="active")
                for fields, links in (({}, []), ({}, [current, original]), ({"device":"other"}, [original]),
                                      ({"content":"other"}, [original]), ({}, [dict(original, target="bad")])):
                    self.call(e, "get", get, dict(items=[dict(memory=dict(data, **fields), links=links)]))
                    self.assertIn("pending_save", e.lab.state())
                self.call(e, "get", get, dict(items=[dict(memory=data, links=[original])]))
                state = e.lab.state()
                self.assertNotIn("pending_save", state)
                self.assertNotIn("verified", state["memory"])
                self.assertNotIn("written", state["memory"])
                e.report(item["turn"], {"derived": [MID]}, ok=False)
                self.call(e, "save", dict(save, request_id="new", content="A new decision."),
                          dict(id="mem-" + "7"*32, duplicate=False, session_id=SID, similar=[]))
                self.assertIn("pending_save", e.lab.state())
