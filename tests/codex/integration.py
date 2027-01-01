"""Disposable Codex App Server with a synthetic stdio peer or an opt-in loopback Base."""
import http.client
import json
from pathlib import Path
import shutil
import sys
from typing import NamedTuple
import unittest
import uuid

from .base_fixture import memory_server, tls_endpoint
from contextlib import ExitStack, contextmanager
from urllib.parse import urlsplit
from .lab import Lab, PLUGIN, TOOLS
from tests.work import rows as work_rows

sys.path.insert(0, str(PLUGIN / "hooks"))
from transport import Stdio  # noqa: E402


class PersonalClient(NamedTuple):
    root: Path
    thread: str
    turn: str
    device: str
    session: str
    mid: str
    content: str


class CodexMemory(unittest.TestCase):
    def setUp(self):
        self.lab = Lab()
        self.addCleanup(self.lab.close)

    def test_custom_ontology(self):
        model = {
            "name": "incident_history",
            "classes": [{"name": name} for name in ("Incident", "RootCause", "Fix", "RegressionTest")],
            "relations": [
                dict(name="CAUSED_BY", source_class="Incident", target_class="RootCause"),
                dict(name="ADDRESSES", source_class="Fix", target_class="RootCause"),
                dict(name="VERIFIES", source_class="RegressionTest", target_class="Fix"),
            ],
        }

        def check(port):
            def request(method, path, body=None):
                client = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                try:
                    client.request(method, path, body, {"Content-Type": "application/json"})
                    res = client.getresponse()
                    self.assertIn(res.status, (200, 201))
                    return res.read()
                finally:
                    client.close()

            request("POST", "/api/ontology", json.dumps(model))
            stored = request("GET", "/api/ontology/incident_history").decode()
            for entry in model["classes"] + model["relations"]:
                self.assertIn(entry["name"], stored)

        with memory_server(stdio=True, on_ready=check) as (bridge, _):
            self.lab.configure(bridge, auto=False)
            self.lab.event("SessionStart", source="startup")
            self.assertNotIn("id", self.lab.state()["memory"])

    def test_stdio(self):
        self.round_trip(True)

    def test_simulated_stdio(self):
        lab = self.lab
        (lab.home / "records-policy").touch()
        with self.manual_profile("personal") as (begin, call):
            begin()
            self.assertFalse((lab.home / "requests").exists())
            call("memory_projects", expect_report=True)
            call("memory_context", project="alpha", shared=False)
            first, = work_rows(lab)
            self.assertNotIn("model", first)
            lab.event("PreCompact", trigger="auto")
            lab.event("SessionStart", source="compact")
            self.assertEqual(lab.event("Stop", stop_hook_active=False), {})
            lab.event("SessionEnd")
            final, = work_rows(lab)
            self.assertEqual(final["turn"], first["turn"])
            self.assertEqual(final["end"]["kind"], "stop")
            self.assertTrue(final["session_end"])
            names = [json.loads(line)[0] for line in (lab.home / "requests").read_text().splitlines()]
            self.assertEqual(names, ["memory_projects", "memory_context"])

    @contextmanager
    def manual_profile(self, scope):
        """Run a real App Server with synthetic memory and replayed manual hooks."""
        lab = self.lab
        lab.configure(lab.synthetic_bridge(), mode="write", auto=False)
        policy = json.loads(lab.policy.read_text())
        policy["version"] = 2
        first = policy["repositories"][str(lab.repo)]
        first["memory_scope"] = scope
        if scope == "personal":
            (lab.home / "personal-account").touch()
            second = lab.home / "second"
            lab.git_init(second)
            policy["repositories"][str(second)] = dict(first, device="second")
        lab.policy.write_text(json.dumps(policy))
        with Stdio([shutil.which("codex"), "--disable", "plugins", "app-server", "--stdio"], 45,
                   cwd=lab.repo, env=lab.env) as rpc:
            rpc.initialize()

            def begin():
                lab.sid = rpc.call("thread/start", cwd=str(lab.repo), ephemeral=True)["thread"]["id"]
                lab.turn = str(uuid.uuid4())
                lab.event("SessionStart", source="startup")
                lab.begin()

            def call(tool, *, expect_personal=False, expect_report=False, **args):
                event = dict(tool_name=TOOLS + tool, tool_input=args, tool_use_id=str(uuid.uuid4()))
                self.assertEqual(lab.event("PreToolUse", **event), {})
                result = rpc.call("mcpServer/tool/call", threadId=lab.sid,
                                  server="my-zeta4g", tool=tool, arguments=args)
                self.assertFalse(result.get("isError"))
                post = lab.event("PostToolUse", **event, tool_response=result)
                if expect_report:
                    self.assertIn("Local work report", post["hookSpecificOutput"]["additionalContext"])
                elif expect_personal:
                    self.assertIn("mode=personal", post["hookSpecificOutput"]["additionalContext"])
                else:
                    self.assertEqual(post, {})
                return result.get("structuredContent") or json.loads(result["content"][0]["text"])

            yield begin, call

    def test_personal_manual_stdio(self):
        """A second device can read the same owner's records without taking over the session."""
        lab = self.lab
        clients = []
        with self.manual_profile("personal") as (begin, call):
            for root, device in ((lab.repo, "lab"), (lab.home / "second", "second")):
                lab.repo = root
                begin()
                self.assertEqual(call("memory_projects")["mode"], "personal")
                call("memory_context", project="alpha", shared=False)
                who = dict(project="alpha", agent="codex", device=device)
                session = call("memory_session_start", **who,
                               request_id=lab.state()["memory"]["request"])["session_id"]
                content = f"Check handoff from {device}"
                mid = call("memory_save", **who, session_id=session, scope="personal", type="procedure",
                           request_id=f"save-{device}", title="Read back", content=content)["id"]
                self.assertIn("pending_save", lab.state())
                call("memory_get", project="alpha", id=mid)
                self.assertEqual(lab.state()["memory"]["verified"], mid)
                clients.append(PersonalClient(root, lab.sid, lab.turn, device, session, mid, content))
            first, second = clients
            self.assertNotEqual(first.session, second.session)
            self.assertNotEqual(first.mid, second.mid)
            for current, other in ((first, second), (second, first)):
                lab.repo, lab.sid, lab.turn = current.root, current.thread, current.turn
                # Refresh to clear previews cached while opening the second device.
                call("memory_projects")
                denied = lab.event("PreToolUse", tool_name=TOOLS + "memory_get",
                                   tool_input=dict(project="alpha", id=other.mid))
                self.assertEqual(denied["hookSpecificOutput"]["permissionDecision"], "deny")
                rows = call("memory_search", project="alpha", shared=False, query=other.content)["memories"]
                self.assertEqual(rows, [dict(project="alpha", id=other.mid)])
                detail = call("memory_get", **rows[0])
                record = detail["memory"]
                self.assertEqual((record["scope"], record["status"], record["device"], record["content"]),
                                 ("personal", "active", other.device, other.content))
                self.assertIn(dict(relation="IN_SESSION", direction="out", target=other.session), detail["links"])
                self.assertEqual(lab.state()["memory"]["id"], current.session)
                self.assertEqual(lab.state()["memory"]["verified"], current.mid)
                call("memory_context", project="alpha", shared=False)
                lab.finish(memory=current.mid)
                self.assertEqual(lab.event("Stop", stop_hook_active=False), {})
            self.assertNotIn("memory_session_end", (lab.home / "requests").read_text())

    def test_shared_manual_stdio(self):
        lab = self.lab
        with self.manual_profile("shared") as (begin, call):
            begin()
            marker = lab.home / "personal-account"
            marker.touch()
            self.assertEqual(call("memory_projects", expect_personal=True)["mode"], "personal")
            blocked = lab.event("PreToolUse", tool_name=TOOLS + "memory_context",
                                tool_input=dict(project="alpha", shared=True))["hookSpecificOutput"]
            self.assertEqual(blocked["permissionDecision"], "deny")
            self.assertIn("mode=personal", blocked["permissionDecisionReason"])
            self.assertEqual((lab.home / "requests").read_text().splitlines(),
                             [json.dumps(["memory_projects", {}])])
            marker.unlink()
            self.assertEqual(call("memory_projects")["mode"], "shared")
            self.assertEqual(call("memory_context", project="alpha", shared=True)["memories"], [])
            self.assertEqual(call("memory_search", project="alpha", shared=True,
                                  query="handoff")["memories"], [])
            who = dict(project="alpha", agent="codex", device="lab")
            session = call("memory_session_start", **who,
                           request_id=lab.state()["memory"]["request"])["session_id"]
            mid = call("memory_save", **who, session_id=session, scope="shared",
                       type="procedure", request_id="shared-save", title="Read back",
                       content="Confirm the shared handoff")["id"]
            self.assertIn("pending_save", lab.state())
            row = call("memory_search", project="alpha", shared=True, query="handoff")["memories"][0]
            self.assertEqual(row, dict(project="alpha", id=mid))
            self.assertEqual(call("memory_get", **row)["memory"]["scope"], "shared")
            self.assertEqual(lab.state()["memory"]["verified"], mid)
            lab.finish(memory=mid)
            self.assertEqual(lab.event("Stop", stop_hook_active=False), {})
            self.assertEqual(lab.state()["outcome"], "complete")
            self.assertNotIn("memory_session_end", (lab.home / "requests").read_text())

    def test_loopback_http(self):
        self.round_trip(False)

    def test_https(self):
        self.round_trip(False, tls=True)

    def round_trip(self, stdio, tls=False):
        lab = self.lab
        with ExitStack() as stack:
            url, token = stack.enter_context(memory_server(stdio))
            if tls:
                url, ca = stack.enter_context(tls_endpoint(urlsplit(url).port, lab.home))
                lab.env.update(SSL_CERT_FILE=ca, CODEX_CA_CERTIFICATE=ca)
            lab.configure(url, token, auto=False)
            # This fixture exercises MCP plus the replayed hook inputs below.
            # Plugin install/discovery have their own actual Codex test. An
            # unrelated default marketplace clone can otherwise still write to
            # this disposable profile as its TemporaryDirectory is removed.
            command = [shutil.which("codex"), "--disable", "plugins", "app-server", "--stdio"]
            with Stdio(command, 55, cwd=lab.repo, env=lab.env) as rpc:
                rpc.initialize()
                thread = rpc.call("thread/start", cwd=str(lab.repo), ephemeral=True)
                lab.sid = thread["thread"]["id"]
                lab.event("SessionStart", source="startup")
                self.assertNotIn("id", lab.state()["memory"])
                lab.begin()

                def pre(tool, args):
                    return lab.event("PreToolUse", tool_name=TOOLS + tool, tool_input=args)

                def call(tool, **args):
                    self.assertEqual(pre(tool, args), {})
                    result = rpc.call("mcpServer/tool/call", threadId=lab.sid,
                                      server="my-zeta4g", tool=tool, arguments=args)
                    self.assertFalse(result.get("isError"))
                    lab.event("PostToolUse", tool_name=TOOLS + tool,
                              tool_input=args, tool_response=result)
                    return result.get("structuredContent") or json.loads(result["content"][0]["text"])

                self.assertEqual(call("memory_projects")["projects"], ["alpha"])
                call("memory_context", project="alpha", shared=False)
                session = call("memory_session_start", project="alpha", agent="codex", device="lab",
                               request_id=lab.state()["memory"]["request"])["session_id"]
                self.assertEqual(lab.state()["memory"]["id"], session)
                data = dict(project="alpha", type="decision", agent="codex",
                            device="lab", title="Index design", content="Keep exact search",
                            scope="personal", request_id="fixture-save", session_id=session)
                for override in (dict(project="beta"), dict(type="incident"), dict(scope="project"), dict(topic="replace"),
                                 dict(session_id="other"), dict(content="password=secret")):
                    self.assertEqual(pre("memory_save", dict(data, **override))
                                     ["hookSpecificOutput"]["permissionDecision"], "deny")
                mid = call("memory_save", **data)["id"]
                self.assertEqual(call("memory_save", **data)["id"], mid)
                self.assertIn("hookSpecificOutput", pre("memory_save", dict(data, request_id="new")))
                lab.event("Interrupt")
                lab.turn = str(uuid.uuid4())
                resumed = lab.event("SessionStart", source="resume")
                self.assertIn(mid, json.dumps(resumed))
                self.assertEqual(lab.state()["memory"]["id"], session)
                self.assertNotIn("verified", lab.state()["memory"])
                lab.begin()
                call("memory_projects")
                call("memory_context", project="alpha", shared=False)
                recalled = call("memory_search", project="alpha", query="exact", shared=False)
                self.assertEqual([m["id"] for m in recalled["memories"]], [mid])
                detail = call("memory_get", project="alpha", id=mid)
                self.assertEqual(detail["memory"]["content"], data["content"])
                self.assertEqual(lab.state()["memory"].get("verified"), mid)
                lab.finish(memory=mid)
                self.assertEqual(lab.event("Stop", stop_hook_active=False), {})
                self.assertEqual(lab.state()["outcome"], "complete")
                lab.event("SessionEnd")
                first = lab.sid
                self.assertNotIn("closed", lab.state()["memory"])
                self.assertNotIn(token, json.dumps(lab.state()))
                self.assertNotIn(data["content"], json.dumps(lab.state()))
                lab.sid = rpc.call("thread/start", cwd=str(lab.repo), ephemeral=True)["thread"]["id"]
                lab.turn = str(uuid.uuid4())
                second = lab.event("SessionStart", source="startup")
                # Startup cannot recall a completed write or inherit its verification.
                self.assertNotIn(mid, json.dumps(second))
                self.assertNotIn(data["content"], json.dumps(second))
                self.assertNotIn("closed", lab.state(first)["memory"])
                self.assertNotIn("id", lab.state()["memory"])
                self.assertNotIn("verified", lab.state()["memory"])
                lab.begin()
                self.assertEqual(call("memory_projects")["projects"], ["alpha"])
                call("memory_context", project="alpha", shared=False)
                hits = call("memory_search", project="alpha", query="exact", shared=False)
                self.assertEqual([m["id"] for m in hits["memories"]], [mid])
                again = call("memory_get", project="alpha", id=mid)
                self.assertEqual(again["memory"], detail["memory"])
                self.assertIn(dict(relation="IN_SESSION", direction="out", target=session), again["links"])
                self.assertNotIn("id", lab.state()["memory"])
                self.assertNotIn("verified", lab.state()["memory"])
                lab.configure(url, token, mode="read", auto=False)
                lab.sid = str(uuid.uuid4())
                lab.event("SessionStart", source="startup")
                self.assertNotIn("id", lab.state()["memory"])
                self.assertIn("hookSpecificOutput", pre("memory_save", data))
                lab.configure(url, "invalid", auto=False)
                if stdio:
                    lab.config.write_text(lab.config.read_text().replace("--memory-policy", "--wrong-policy"))
                lab.sid = str(uuid.uuid4())
                lab.event("SessionStart", source="startup")
                self.assertNotIn("access", lab.state()["memory"])
                self.assertNotIn("id", lab.state()["memory"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
