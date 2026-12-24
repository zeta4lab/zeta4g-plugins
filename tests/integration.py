"""Disposable Codex App Server with a synthetic stdio peer or an opt-in loopback Base."""
import http.client
import json
import shutil
import sys
import unittest
import uuid

from base_fixture import memory_server, tls_endpoint
from contextlib import ExitStack
from urllib.parse import urlsplit
from lab import Lab, PLUGIN, TOOLS

sys.path.insert(0, str(PLUGIN / "hooks"))
from transport import Stdio  # noqa: E402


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
            self.lab.configure(bridge)
            self.assertIn("ready", json.dumps(self.lab.event("SessionStart", source="startup")))

    def test_stdio(self):
        self.round_trip(True)

    def test_simulated_stdio(self):
        self.round_trip(True, simulated=True)

    def test_shared_manual_stdio(self):
        """Use the App Server transport together with the installed hook protocol."""
        lab = self.lab
        lab.configure(lab.synthetic_bridge(), mode="write", auto=False)
        policy = json.loads(lab.policy.read_text())
        policy["version"] = 2
        policy["repositories"][str(lab.repo)]["memory_scope"] = "shared"
        lab.policy.write_text(json.dumps(policy))
        with Stdio([shutil.which("codex"), "app-server", "--stdio"], 45,
                   cwd=lab.repo, env=lab.env) as rpc:
            rpc.initialize()
            lab.sid = rpc.call("thread/start", cwd=str(lab.repo), ephemeral=True)["thread"]["id"]
            lab.event("SessionStart", source="startup")
            lab.begin()

            def call(tool, **args):
                event = dict(tool_name=TOOLS + tool, tool_input=args)
                self.assertEqual(lab.event("PreToolUse", **event), {})
                result = rpc.call("mcpServer/tool/call", threadId=lab.sid,
                                  server="my-zeta4g", tool=tool, arguments=args)
                self.assertFalse(result.get("isError"))
                self.assertEqual(lab.event("PostToolUse", **event, tool_response=result), {})
                return result.get("structuredContent") or json.loads(result["content"][0]["text"])

            self.assertEqual(call("memory_projects")["projects"], ["alpha"])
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

    def round_trip(self, stdio, tls=False, simulated=False):
        lab = self.lab
        with ExitStack() as stack:
            if simulated:
                url, token = lab.synthetic_bridge(), "unused"
            else:
                url, token = stack.enter_context(memory_server(stdio))
            if tls:
                url, ca = stack.enter_context(tls_endpoint(urlsplit(url).port, lab.home))
                lab.env.update(SSL_CERT_FILE=ca, CODEX_CA_CERTIFICATE=ca)
            lab.configure(url, token)
            # This fixture exercises MCP plus the replayed hook inputs below.
            # Plugin install/discovery have their own actual Codex test. An
            # unrelated default marketplace clone can otherwise still write to
            # this disposable profile as its TemporaryDirectory is removed.
            command = [shutil.which("codex"), "--disable", "plugins", "app-server", "--stdio"]
            with Stdio(command, 55, cwd=lab.repo, env=lab.env) as rpc:
                rpc.initialize()
                thread = rpc.call("thread/start", cwd=str(lab.repo), ephemeral=True)
                lab.sid = thread["thread"]["id"]
                info = lab.event("SessionStart", source="startup")
                self.assertIn("ready", json.dumps(info))
                session = lab.state()["memory"]["id"]
                self.assertIn(session, json.dumps(lab.event("SessionStart", source="resume")))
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
                lab.sid = str(uuid.uuid4())
                second = lab.event("SessionStart", source="startup")
                self.assertIn(mid, json.dumps(second))
                self.assertNotIn(data["content"], json.dumps(second))
                self.assertTrue(lab.state(first)["memory"]["closed"])
                self.assertNotEqual(lab.state()["memory"]["id"], session)
                lab.configure(url, token, mode="read")
                lab.sid = str(uuid.uuid4())
                lab.event("SessionStart", source="startup")
                self.assertEqual(lab.state()["memory"]["health"], "read")
                self.assertNotIn("id", lab.state()["memory"])
                self.assertIn("hookSpecificOutput", pre("memory_save", data))
                lab.configure(url, "invalid")
                if stdio:
                    lab.config.write_text(lab.config.read_text().replace("--memory-policy", "--wrong-policy"))
                lab.sid = str(uuid.uuid4())
                self.assertIn("unavailable", lab.event("SessionStart", source="startup")["systemMessage"])
                self.assertEqual(lab.state()["memory"]["health"], "offline")


if __name__ == "__main__":
    unittest.main(verbosity=2)
