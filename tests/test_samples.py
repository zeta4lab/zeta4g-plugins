"""Explicit skill calls in synthetic paired checkouts. No real profiles or generator."""
from hashlib import sha256
import json
import subprocess
import sys
import unittest

from tests.repositories import BINDING, approval, prepare
from tests.test_work_hooks import DUMMY
from tests.work import ENV, rows

MID = "mem-" + "1" * 32
ID = "smp-" + "2" * 32
PROSE = "Use the same request ID after a lost reply.\r\n"
HASH = sha256(PROSE.encode()).hexdigest()
QUESTION = "Which request ID should I use after losing a reply?"
MODEL = "fixture/generator-7"
REF = dict(project="alpha", repository_binding=BINDING)
MEMORY = dict(REF, memory_id=MID)
DOC = dict(REF, document_path="guide/example.md", source_hash=HASH)


def invoke(lab, agent, turn, action, request, *, audit=False, **extra):
    """Use only the installed package's own files and conversation environment."""
    path = lab.plugin / "hooks/manage.py"
    args = [sys.executable, "-I", "-B"]
    if audit:
        args += ["-c", AUDIT]
    env = dict(lab.env, **{ENV[agent]: lab.sid}) | extra
    out = subprocess.run([*args, path, "sample", action, turn], input=json.dumps(request), cwd=lab.repo,
                         text=True, env=env, capture_output=True, timeout=25)
    assert out.returncode == 0 and not out.stderr
    return json.loads(out.stdout)


# Record actual open attempts independently of the helper's output.
AUDIT = r'''
import os, runpy, sys
def observe(event, args):
    if event == "open" and isinstance(args[0], str) and args[0].endswith("example.md"):
        with open(os.path.join(os.environ["HOME"], "opens"), "a") as out:
            print("open", file=out)
sys.addaudithook(observe)
sys.argv.pop(0)
runpy.run_path(sys.argv[0], run_name="__main__")
'''

# Reuse the sender's local status, bound brief and masking fixture.
CLI = DUMMY.split('elif args==["--project","alpha","secret","list"]')[0].replace(
    '    print(json.dumps(grant))',
    '''    if mode=="shared":
        grant["mode"]="shared"
    if mode=="wrong_binding":
        grant["repository_binding"]="b"*64
    print(json.dumps(grant))''') + r'''
elif args[:3]==["--project","alpha","secret"]:
    if args[3]=="list":
        log("mask")
        if mode=="no_mask":
            sys.exit(1)
        print(json.dumps(dict(secrets=[dict(name="SYNTHETIC")] if mode=="mask" else [])))
    else:
        assert mode=="mask" and args[3:7]==["exec","--name","SYNTHETIC","--"]
        log("isolate")
        os.environ["SYNTHETIC"]='demo-"canary"'
        os.execv(args[7],args[7:])
else:
    import hashlib
    data = json.load(sys.stdin)
    assert data["project"]=="alpha" and data["repository_binding"]=="d"*64
    state = root / "state"
    old = state.read_text() if state.exists() else "missing"
    text = "Use the same request ID after a lost reply.\r\n"
    source = hashlib.sha256(text.encode()).hexdigest()
    mid, sid = "mem-"+"1"*32, "smp-"+"2"*32
    if args == ["get","--stdin"]:
        log("get")
        assert data["ids"] == [mid]
        item = dict(project="alpha", id=mid, status="active", scope="personal",
                    type="procedure", content=text)
        for key in ("project","id","status","scope","content","type"):
            if mode=="bad_"+key:
                item[key]="other"
        print(json.dumps(dict(items=[dict(memory=item,links=[])])))
        sys.exit()
    op = args[1]
    assert args[0]=="sample" and data["agent"]=="codex"
    log(op)
    if mode=="revoked" or "document_path" in data and data["source_hash"]!=source:
        sys.exit(1)
    assert data.get("memory_id")==mid or data["document_path"]=="guide/example.md"
    if op=="check":
        result = dict(status=old)
        if old!="rejected":
            result.update(id=sid,source_hash=source)
        if old=="missing":
            result.update(revision=("4" if mode=="changed" else "3")*64)
        if mode=="bad_receipt":
            result["extra"]=text
    else:
        assert data["id"]==sid and data["source_hash"]==source
        if mode=="conflict":
            sys.exit(1)
        if op=="save":
            assert data["revision"]=="3"*64 and data["generator"]=="fixture/generator-7"
            assert data["device"] and data["question"] and data["answer"]
            if mode=="mask":
                assert data["question"]=="Q [redacted]" and data["answer"]=="A [redacted]"
            fingerprint = hashlib.sha256(json.dumps(data).encode()).hexdigest()
            saved=root/"fingerprint"
            if saved.exists():
                assert saved.read_text()==fingerprint
            saved.write_text(fingerprint)
        state.write_text("active" if op=="save" else "rejected")
        if mode=="lost" and old=="missing" or mode=="unknown":
            sys.exit(75)
        result = dict(status=state.read_text(),id="wrong" if mode=="wrong" else sid)
    print(json.dumps(result))
'''


def proposal(source, checked, question=QUESTION, answer=PROSE.strip(), generator=MODEL):
    return dict(source, **{k: checked[k] for k in ("id", "source_hash", "revision")},
                question=question, answer=answer, generator=generator)


class Samples(unittest.TestCase):
    def setUp(self):
        self.client, _ = prepare(self)
        lab = self.lab = self.client.lab
        self.root = lab.home / "fixture"
        self.root.mkdir()
        self.exe = self.root / "z4g"
        self.exe.write_text(CLI)
        self.exe.chmod(0o700)
        lab.env["PATH"] = f"{self.root}:/usr/bin:/bin"
        self.doc = lab.repo / DOC["document_path"]
        self.doc.parent.mkdir()
        self.doc.write_bytes(PROSE.encode())
        self.client.resolve("Make a Pantry Q&A sample for the selected procedure")
        lab.checkpoint("begin", title="Make samples", goal="Check the procedure", plan="Verify the source")
        self.client.call("brief", {}, dict(approval(self.client), repository_binding=BINDING))
        self.turn = lab.state()["work"]["turn"]
        self.assertFalse((self.root / "calls").exists())

    def run_skill(self, source=MEMORY, *, op="check", mode="normal", turn=None, **env):
        (self.root / "mode").write_text(mode)
        return invoke(self.lab, "codex", turn or self.turn, op, source, audit=True, **env)

    def calls(self):
        log = self.root / "calls"
        return log.read_text().splitlines() if log.exists() else []

    def no_source_or_write(self):
        self.assertFalse((self.lab.home / "opens").exists())
        self.assertFalse(set(self.calls()) & {"get", "save", "reject"})

    def test_registration_and_explicit_turn(self):
        for source in (dict(DOC, project="other"), dict(MEMORY, repository_binding="e"*64),
                       dict(DOC, memory_id=MID)):
            self.assertEqual(self.run_skill(source)["status"], "skipped")
        self.assertEqual(self.run_skill(DOC, turn="zt-"+"a"*32)["status"], "skipped")
        self.assertEqual(self.run_skill(MEMORY, ZETA4G_PANTRY_CHILD="1")["status"], "skipped")
        self.client.submit("Local only. Do not save.")
        self.assertEqual(self.run_skill(DOC)["status"], "skipped")
        self.assertEqual(self.calls(), [])
        self.no_source_or_write()

    def test_disabled_and_unregistered_checkouts_never_probe(self):
        self.client.configure("--disable", "--apply")
        self.assertEqual(self.run_skill(DOC)["status"], "skipped")
        self.assertEqual(self.run_skill(MEMORY)["status"], "skipped")
        self.assertEqual(self.run_skill(DOC, CODEX_THREAD_ID="00000000-0000-0000-0000-000000000001")["status"],
                         "skipped")
        self.assertEqual(self.calls(), [])
        self.no_source_or_write()

    def test_policy_and_authority_before_any_evidence(self):
        for mode in ("off", "excluded", "signed_out", "other", "read_only", "offline",
                     "shared", "wrong_binding", "unsupported", "denied", "revoked", "no_mask", "bad_receipt"):
            for ref in (MEMORY, DOC):
                with self.subTest(mode=mode, document=ref == DOC):
                    self.assertEqual(self.run_skill(ref, mode=mode)["status"], "skipped")
        self.no_source_or_write()

    def test_existing_and_rejected_never_reach_generator(self):
        for status in ("active", "stale", "rejected"):
            (self.root / "state").write_text(status)
            for ref in (DOC, MEMORY):
                receipt = self.run_skill(ref)
                self.assertEqual(receipt["status"], status)
                self.assertNotIn("content", receipt)
        self.no_source_or_write()

    def test_memory_get_requires_one_exact_active_private_source(self):
        for field in ("scope", "type", "status", "content", "project", "id"):
            self.assertEqual(self.run_skill(mode="bad_"+field)["status"], "skipped")
        self.assertNotIn("save", self.calls())

    def test_file_boundary_and_approval(self):
        for path in ("../example.md", "/example.md", "guide//example.md", "guide/./example.md",
                     "guide/../example.md", "guide\\example.md", "C:example.md"):
            self.assertEqual(self.run_skill(dict(DOC, document_path=path))["status"], "skipped")
        self.assertNotIn("check", self.calls())
        self.assertEqual(self.run_skill(dict(DOC, source_hash="1"*64))["status"], "skipped")
        self.no_source_or_write()
        outside = self.lab.home / "outside"
        self.doc.parent.rename(outside)
        self.doc.parent.symlink_to(outside)
        self.assertEqual(self.run_skill(DOC)["status"], "skipped")
        self.doc.parent.unlink()
        self.doc.parent.mkdir()
        self.doc.symlink_to(outside / self.doc.name)
        self.assertEqual(self.run_skill(DOC)["status"], "skipped")
        self.doc.unlink()
        self.doc.hardlink_to(outside / self.doc.name)
        self.assertEqual(self.run_skill(DOC)["status"], "skipped")
        self.doc.unlink()
        self.doc.write_bytes(PROSE.encode())
        (self.doc.parent / ".git").mkdir()
        self.assertEqual(self.run_skill(DOC)["status"], "skipped")
        (self.doc.parent / ".git").rmdir()
        self.doc.unlink()
        self.doc.mkdir()
        self.assertEqual(self.run_skill(DOC)["status"], "skipped")
        self.assertNotIn("save", self.calls())

    def test_revalidate_document_revision_and_lengths_before_save(self):
        checked = self.run_skill(DOC)
        self.assertEqual(checked["content"], PROSE)
        self.assertTrue((self.lab.home / "opens").exists())
        save = proposal(DOC, checked)
        self.assertEqual(self.run_skill(save, op="save", mode="changed")["status"], "skipped")
        for field, value in (("generator", "unknown"), ("generator", ""), ("answer", " "), ("question", "\0"),
                             ("generator", "a"*129), ("question", "가"*2049), ("answer", "a"*16385)):
            self.assertEqual(self.run_skill(dict(save, **{field:value}), op="save")["status"], "skipped")
        self.doc.write_bytes(PROSE.strip().encode())
        self.assertEqual(self.run_skill(save, op="save")["status"], "skipped")
        self.assertEqual(self.run_skill(DOC)["status"], "skipped")
        self.assertNotIn("save", self.calls())

    def test_previews_and_save_payload_are_masked(self):
        checked = self.run_skill(DOC, mode="mask")
        value = 'demo-"canary"'
        save = proposal(DOC, checked, "Q " + value, "A " + json.dumps(value)[1:-1])
        result = self.run_skill(save, op="save", mode="mask")
        self.assertEqual(result["preview"], {"question":"Q [redacted]", "answer":"A [redacted]"})
        self.assertEqual(self.calls().count("isolate"), 2)

    def test_same_bytes_retried_and_user_rejection_survives(self):
        before = rows(self.lab)
        ref = self.run_skill()
        self.assertEqual((ref["status"], ref["content"]), ("missing", PROSE))
        save = proposal(MEMORY, ref)
        receipt = self.run_skill(save, op="save", mode="lost")
        self.assertEqual(receipt, dict(id=ID, status="active", preview=dict(question=QUESTION, answer=PROSE.strip())))
        self.assertEqual(self.calls().count("save"), 2)
        reject = dict(MEMORY, source_hash=HASH, id=ID)
        self.assertEqual(self.run_skill(dict(reject, id="other"), op="reject")["status"], "skipped")
        self.assertEqual(self.run_skill(reject, op="reject")["status"], "rejected")
        self.assertEqual(self.run_skill(), {"status":"rejected"})
        self.assertNotIn("preview", self.run_skill(save, op="save"))
        self.assertEqual(self.calls().count("save"), 2)
        self.assertEqual(self.calls().count("reject"), 1)
        self.assertEqual(rows(self.lab), before)

    def test_conflict_or_missing_receipt_never_previews(self):
        save = proposal(MEMORY, self.run_skill())
        for mode, count in (("conflict", 1), ("unknown", 2), ("wrong", 1)):
            with self.subTest(mode=mode):
                (self.root / "state").unlink(missing_ok=True)
                before = self.calls().count("save")
                outcome = self.run_skill(save, op="save", mode=mode)
                self.assertNotIn("preview", outcome)
                self.assertIn(outcome["status"], ("skipped", "unconfirmed"))
                self.assertEqual(self.calls().count("save")-before, count)
