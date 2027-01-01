"""Real packaged hook entry points, temporary registrations and a dummy work CLI."""
import subprocess
import sys
import unittest

from tests.repositories import BINDING, prepare
from tests.autosave import URL
from tests.work import rows

# Receive only stdin. Report operation names, never fields or raw credentials.
CLI = '''#!/usr/bin/python3 -I
import json, os, sys
from pathlib import Path
d = json.load(sys.stdin)
op = sys.argv[2]
assert sys.argv[1] == "memory"
assert set(d).isdisjoint({"root","connection","repository","session","subject_hash","path"})
assert d["repository_binding"] == "d"*64
project = os.environ["FIXTURE_PROJECT"]
agent = os.environ["FIXTURE_AGENT"]
if op == "projects":
    assert sys.argv[3:] == ["--stdin"]
    assert set(d) == {"repository_binding"}
    obj = dict(mode="personal", projects=[project], repository_binding="d"*64,
        project_access=[dict(project=project,role="write",write_consent_required=False,autosave=False)],
        personal_autosave=dict(agent="cli",version=1,state="unset",revision=None))
else:
    assert op == "work"
    op, = sys.argv[3:]
    assert op in ("turn","steps","review","session")
    assert d["agent"] == agent and d["project"] == project
    assert d["start_key"].startswith("zs-")
    if op != "session":
        assert d["turn"].startswith("zt-")
    obj = dict(turn=d.get("turn"),complete=d.get("final",False))
with open(Path(__file__).with_name("received"),"a") as f:
    print(op,file=f)
print(json.dumps(obj))
'''

WORKER = """
import sys, os
sys.path.insert(0,sys.argv[1])
import sender
client = sender.Cli(sys.argv[2], dict(os.environ))
print(sender.send_one(client, lambda ctx: []))
"""


def run_worker(case, lab, agent, project="alpha"):
    folder = lab.home / "synthetic-cli"
    folder.mkdir(exist_ok=True)
    log = folder / "received"
    log.write_text("")
    cli = folder / "z4g"
    cli.write_text(CLI)
    cli.chmod(0o700)
    env = dict(lab.env, FIXTURE_AGENT=agent, FIXTURE_PROJECT=project, Z4_MEMORY_URL=URL)
    done = subprocess.run([sys.executable, "-I", "-B", "-c", WORKER, str(lab.plugin / "hooks"), str(cli)],
                          env=env, cwd=lab.repo, text=True, capture_output=True, timeout=15)
    case.assertEqual(done.returncode, 0)
    case.assertFalse(done.stderr)
    return done.stdout.strip(), log.read_text().splitlines()


class Delivery(unittest.TestCase):
    def test_account_hooks_reconstructed_by_standalone_worker(self):
        clients = prepare(self)
        for client in clients:
            client.work()
            client.lab.event("Stop", stop_hook_active=False)
        for client in clients:
            lab = client.lab
            agent = client.identity["agent"]
            with self.subTest(agent=agent):
                item, = [r for r in rows(lab) if r["agent"] == agent]
                self.assertNotIn("subject_hash", item)
                self.assertEqual(item["repository_binding"], BINDING)
                self.assertEqual(run_worker(self, lab, agent), ("sent", ["projects","turn"]))
                self.assertEqual(run_worker(self, lab, agent), ("idle", []))

    def test_automatic_account_reconstructed_by_standalone_worker(self):
        from tests.agy.test_workspaces import PROJECT, Workspaces
        x = Workspaces()
        x.setUp()
        self.addCleanup(x.doCleanups)
        lab = x.lab
        self.assertIn("pantry_workspaces", lab.invoke())
        x.call("pantry_workspaces", {}, x.policy)
        x.call("pantry_repository", x.query, x.resolved)
        x.call("memory_projects", x.bound, x.grant)
        lab.stop()
        item, = rows(lab)
        self.assertEqual(item["prompt"], lab.text)
        self.assertEqual(run_worker(self, lab, "agy", PROJECT), ("sent", ["projects","turn"]))

    def test_session_end_revokes_native_grant_but_worker_rechecks_the_original_binding(self):
        client, _ = prepare(self)
        lab = client.lab
        client.work()
        lab.event("Stop", stop_hook_active=False)
        lab.event("SessionEnd")
        first, = rows(lab)
        self.assertTrue(first["session_end"])
        self.assertEqual(run_worker(self, lab, "codex"), ("sent", ["projects","turn","session"]))
        self.assertEqual(rows(lab), [])
