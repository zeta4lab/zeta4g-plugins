"""Run from the paired server's contract-v2 fixture, never against a configured account."""
from hashlib import sha256
import json
import os
from pathlib import Path
import ssl
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from tests import repositories, trace
from tests.agy.test_workspaces import Workspaces
from tests.contract_v2 import Queue, sender, work
from tests.test_sender import record
from tests.test_samples import invoke, proposal
from tests.test_work_hooks import stop, wait_for
from tests.work import Events, rows


def login(cfg, home):
    result = subprocess.run([cfg["binary"], "memory", "login", "--url", cfg["url"], "--issuer", cfg["issuer"],
                             "--client-id", "zeta4g-cli", "--write", "--browser", cfg["browser"]],
                            cwd=home, env=dict(HOME=str(home), Z4_MEMORY_CA_FILE=cfg["ca"]),
                            capture_output=True, timeout=15)
    assert not result.returncode and json.loads(result.stdout)["connected"]


def replay(cfg, expected):
    """Use the old SQLite cursor and the real sender. Lose only a successful final acknowledgment."""
    login(cfg, Path.home())
    fixture = Queue()
    try:
        fixture.setUp(endpoint=cfg["url"])
        lab, job = fixture.lab, fixture.job
        ctx, peer = sender.authorize(fixture.item, job["target"], None)
        first, steps, _ = peer.protected(ctx, fixture.item, lab.mock.return_value)
        assert sha256(steps[1]).hexdigest() == fixture.step_hash
        # Packet zero was acknowledged. The pending Step packet is already on
        # the server, but the client did not receive its acknowledgment.
        prior = peer(*first)
        stored = peer(*steps)
        assert stored["complete"] and stored["episode"] == prior["episode"]
        original = sender.Cli.__call__

        def lose_final(cli, op, data):
            packet = json.loads(data)
            if op == "steps":
                chunk = packet["steps"]
                widths.append(len(chunk))
                if count == 257 and chunk[0]["order"] == 0:
                    assert chunk[1]["content"] == json.loads(chunk[2]["content"])["example"] == "[JOINT_SAMPLE]"
            reply = original(cli, op, data)
            if op == "steps" and packet.get("final"):
                assert reply["complete"]
                replies.append((sha256(data).hexdigest(), reply["episode"]))
                if len(replies) == 1:
                    raise sender.Retry("offline")
            elif op == "turn":
                turns.append(reply)
            return reply

        def send():
            return sender.send_one(clock=lambda: lab.now)

        for count in (3, 257):
            replies, turns, widths = [], [], []
            if count == 257:
                lab.start("next")
                data = record(count)
                data["steps"][1].update(model="fixture/two", content=cfg["sample"])
                data["steps"][2].update(model="fixture/other", content=json.dumps(dict(example=cfg["sample"])))
                lab.mock.return_value = data
            with patch.object(sender.Cli, "__call__", lose_final):
                assert send() == "retry"
                with work.queue(read=True) as db:
                    batch, position, attempts, reason = db.execute(
                        "SELECT batch,position,attempts,reason FROM pending").fetchone()
                assert batch and reason == "offline"
                if count == 3:
                    assert (batch, position, attempts) == (job["batch"], job["position"], job["attempts"] + 1)
                    assert replies == [(fixture.step_hash, prior["episode"])]
                else:
                    assert (position, attempts) == (2, 1)
                assert send() == "idle"
                lab.now += 4
                assert send() == "sent" and send() == "idle"
            assert widths == ([3, 3] if count == 3 else [256, 1, 1])
            assert len(replies) == 2 and replies[0] == replies[1]
            assert len(turns) == (1 if count == 3 else 2)
            assert all(r["episode"] == replies[0][1] and r["session_id"] == prior["session_id"] for r in turns)
            expected[lab.turn] = dict(agent="codex", session=prior["session_id"], episode=replies[0][1], count=count)
        # The report arrives after Stop and the receipt. Discard a real close
        # response, then reclaim the same pending row with a fresh CLI adapter.
        lab.grant_report()
        assert "new conversation" in lab.handoff()
        for _ in range(2):
            with work.queue() as db:
                work.finish_session(db, lab.turn, job["target"])
        closes = []

        def lose_close(cli, op, data):
            assert op in ("brief", "session")
            reply = original(cli, op, data)
            if op == "session":
                assert reply == dict(ended=True, session_id=prior["session_id"])
                assert json.loads(data)["turn"] == lab.turn
                closes.append(sha256(data).digest())
                if len(closes) == 1:
                    raise sender.Retry("offline")
            return reply

        def last():
            result = model(cfg, "codex", "memory_brief", dict(project=lab.ctx.project, shared=False,
                           repository_binding=lab.ctx.repository_binding))
            return result["sessions"][0]

        with patch.object(sender.Cli, "__call__", lose_close):
            assert send() == "retry" and send() == "idle"
            sent = last()
            assert sent["handoff"] and sent["id"] == prior["session_id"]
            lab.now += 4
            assert send() == "sent" and send() == "idle"
            assert len(closes) == 2 and closes[0] == closes[1] and last() == sent
    finally:
        fixture.doCleanups()


def model(cfg, agent, name, args):
    params = dict(name=name, arguments=args)
    data = json.dumps(dict(jsonrpc="2.0", id=1, method="tools/call", params=params)).encode()
    request = Request(cfg["url"], data, {"Content-Type": "application/json",
                                        "Accept": "application/json, text/event-stream",
                                        "Authorization": "Bearer fixture-" + agent})
    with urlopen(request, context=ssl.create_default_context(cafile=cfg["ca"]), timeout=8) as response:
        result = json.load(response)["result"]
    assert not result.get("isError")
    obj = json.loads(result["content"][0]["text"])
    if name.startswith("memory_"):
        assert obj == result["structuredContent"]
    return obj


# Fixed synthetic Q&A pairs stand in for the host. No model or training call.
PAIRS = {
    "claude": ("decision", "Which ID goes on a retry?", "Reuse the original request ID."),
    "codex": ("procedure", "How do I check an archive?", "Verify each part against its manifest."),
    "agy": ("discovery", "What does a missing receipt mean?", "A missing receipt leaves delivery unconfirmed."),
}


def lose_one_reply(binary, home):
    """Discard only a successful real CLI save. Keep only the two request hashes."""
    folder = home / "sample-test"
    folder.mkdir()
    relay = folder / "z4g"
    relay.write_text("#!/usr/bin/python3 -I\nbinary = " + repr(binary) + "\n" + r'''
from hashlib import sha256
import os, subprocess, sys
from pathlib import Path
if sys.argv[1:] != ["memory", "sample", "save"]:
    os.execv(binary, [binary, *sys.argv[1:]])
raw = sys.stdin.buffer.read()
reply = subprocess.run([binary, *sys.argv[1:]], input=raw, capture_output=True, check=True)
log = Path(__file__).with_name("hashes")
first = not log.exists()
with log.open("a") as out:
    print(sha256(raw).hexdigest(), file=out)
if first:
    sys.exit(75)
sys.stdout.buffer.write(reply.stdout)
''')
    relay.chmod(0o700)
    return folder


def samples(cfg, lab, agent, item, mid):
    turn = item["turn"]
    target = dict(project=item["project"], repository_binding=item["repository_binding"])
    source = dict(target, memory_id=mid)
    _, question, answer = PAIRS[agent]

    def send(op, data):
        return invoke(lab, agent, turn, op, data)

    ref = send("check", source)
    assert ref["status"] == "missing" and ref["content"] == answer
    assert ref["source_hash"] == sha256(answer.encode()).hexdigest()
    draft = proposal(source, ref, question, answer)
    if agent == "claude":
        folder = lose_one_reply(cfg["binary"], lab.home)
        saved = invoke(lab, agent, turn, "save", draft, PATH=str(folder) + os.pathsep + lab.env["PATH"])
        first, retry = (folder / "hashes").read_text().splitlines()
        assert first == retry
    else:
        saved = send("save", draft)
    assert saved == dict(status="active", id=ref["id"], preview=dict(question=question, answer=answer))
    active = dict(id=ref["id"], source_hash=ref["source_hash"])
    assert send("check", source) == dict(active, status="active")
    if agent == "agy":
        assert send("reject", dict(source, **active)) == dict(status="rejected", id=ref["id"])
        assert send("check", source) == {"status": "rejected"}
    if agent == "codex":
        doc = lab.repo / cfg["path"]
        doc.parent.mkdir()
        doc.write_bytes(cfg["document"].encode())
        origin = dict(target, document_path=cfg["path"], source_hash=cfg["digest"])
        assert send("check", dict(origin, source_hash="f"*64)) == {"status": "skipped"}
        checked = send("check", origin)
        answer = "Run tool --help to list its options."
        assert checked["content"] == answer + "\r\n[redacted]\n[redacted]"
        question = "How do I list the options?"
        draft = proposal(origin, checked, question, answer)
        doc.write_bytes(b"changed")
        assert send("save", draft) == {"status": "skipped"}
        doc.write_bytes(cfg["document"].encode())
        assert send("save", draft) == dict(status="active", id=checked["id"],
                                          preview=dict(question=question, answer=answer))
        assert send("check", origin) == dict(status="active", id=checked["id"], source_hash=cfg["digest"])
    return ref["id"]


def host(cfg, case, agent, client, expected):
    lab = client.lab
    lab.env["PATH"] = os.environ["PATH"]
    notices = []

    def call(name, **args):
        if name.startswith("memory_"):
            args["repository_binding"] = binding
        if agent == "agy":
            event = lab.memory(name, args)
            assert lab.event("PreToolUse", **event) == {"decision": "allow"}
            reply = model(cfg, agent, name, args)
            lab.event("PostToolUse", **event, result=json.dumps(reply), error="")
            notices.append(str(repositories.identify(lab, lab.invoke(1))))
        else:
            lookup = name == "pantry_repository"
            event = client.lookup() if lookup else client.envelope(name.removeprefix("memory_"), args)
            client.pre(event, automatic=lookup)
            assert event["tool_input"] == args
            reply = model(cfg, agent, name, args)
            notices.append(str(client.post(event, reply)))
        return reply

    prompt = f"Save the verified {PAIRS[agent][0]} in alpha. Create a Pantry Q&A sample from that exact memory."
    if agent == "codex":
        prompt += f" Also sample the approved {cfg['path']} with SHA-256 {cfg['digest']}."
    if agent == "agy":
        lab.text = prompt + " Then reject that memory sample."
        lab.oauth(cfg["url"])
        login(cfg, lab.home)
        assert "pantry_workspaces" in lab.invoke()
        assert client.query["workspace"] in call("pantry_workspaces")["rules"]
        resolved = call("pantry_repository", **client.query)
    else:
        lab.event("SessionStart", source="startup")
        assert "repository=" + repositories.KEY in str(client.submit(prompt))
        resolved = call("pantry_repository", repository=repositories.KEY)
    binding = resolved["binding"]
    assert binding and resolved["project"] == "alpha" and resolved["agent"] == agent
    lab.checkpoint("begin", title="Curate samples", goal="Sample verified knowledge", plan="Check each source")
    grant = call("memory_brief")
    assert grant["projects"] == ["alpha"] and grant["personal_autosave"]["state"] == "unset"
    assert sum("sessions[0]" in s for s in notices) == 1
    brief = call("memory_brief", project="alpha", shared=False)
    [item] = rows(lab)
    if agent != "claude":
        [previous] = [s for s in brief["sessions"] if s.get("handoff")]
        assert previous["agent"] == "claude" and previous["id"] == next(
            row["session"] for row in expected.values() if row["agent"] == "claude")
        assert previous["outcome"] == "Built [JOINT_SAMPLE]"
        assert previous["next_steps"] == "Run integration [JOINT_SAMPLE]"
        assert previous["open_questions"] == "Ship when? [JOINT_SAMPLE]"
        assert "start_key" not in previous and "turn" not in previous
    saved = call("memory_save", project="alpha", agent=agent, device=item["device"], type=PAIRS[agent][0],
                 basis="verified", title="Fixture " + agent, content=PAIRS[agent][2],
                 request_id="save-" + agent, scope="personal", start_key=item["start_key"], refs=["pr:71"])
    mid = saved["id"]
    [result] = call("memory_get", project="alpha", ids=[mid], refs=["pr:71"])["items"]
    assert result["matched_refs"] == ["pr:alpha:71"] and lab.state()["memory"]["verified"] == mid
    paths = call("memory_trace", **trace(71))["paths"]
    assert any(artifact == {"artifact": "pr:alpha:71"} and memory["id"] == mid
               for artifact, memory in (path["nodes"] for path in paths))
    sample_id = samples(cfg, lab, agent, item, mid)
    event = SimpleNamespace(case=case, lab=lab, agent=agent)
    assert all(v["session"] != saved["session_id"] for v in expected.values())
    fields = {"derived": [mid]}
    if agent == "claude":
        fields.update(handoff=True, outcome="Built " + cfg["sample"],
                      next_steps="Run integration " + json.dumps(cfg["sample"])[1:-1],
                      open_questions="Ship when? " + cfg["sample"])
    elif agent == "agy":
        fields.update(handoff=True, outcome="Client ready", open_questions="Check the log?")
    notice = Events.report(event, item["turn"], fields)
    assert ("new conversation" in notice) == ("handoff" in fields)
    if "handoff" in fields:
        assert "new conversation" not in Events.report(event, item["turn"], fields)
        assert rows(lab)[0]["session_end"] and "end" not in rows(lab)[0]
    assert rows(lab)[0]["model"]["derived"] == [mid]
    if agent == "agy":
        lab.stop(fullyIdle=False)
        assert "end" not in rows(lab)[0]
        lab.stop()
    else:
        stop(lab)
    wait_for(lambda: not rows(lab))
    if agent == "agy":
        after = model(cfg, agent, "memory_brief", dict(project="alpha", repository_binding=binding, shared=False))
        latest = after["sessions"][0]
        assert latest["handoff"] and latest["id"] == saved["session_id"] and "next_steps" not in latest
        assert latest["open_questions"] == fields["open_questions"]
    expected[item["turn"]] = dict(agent=agent, session=saved["session_id"], derived=mid, sample_id=sample_id)


def main():
    if not __debug__:
        raise RuntimeError("Assertions required")
    cfg = json.load(sys.stdin)
    for value in (cfg["url"], cfg["issuer"]):
        url = urlsplit(value)
        assert url.scheme == "https" and url.hostname == "127.0.0.1" and url.port
    expected = {}
    replay(cfg, expected)
    case = unittest.TestCase()
    try:
        codex, claude = repositories.prepare(case, url=cfg["url"])
        login(cfg, codex.lab.home)
        host(cfg, case, "claude", claude, expected)
        host(cfg, case, "codex", codex, expected)
        agy = Workspaces()
        case.addCleanup(agy.doCleanups)
        agy.setUp()
        host(cfg, case, "agy", agy, expected)
    finally:
        case.doCleanups()
    print(json.dumps(expected))


if __name__ == "__main__":
    main()
