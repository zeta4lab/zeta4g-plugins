"""Manual check with an explicit z4g binary and a synthetic HTTPS endpoint, no Base."""
from http.server import BaseHTTPRequestHandler
import json
from pathlib import Path
import ssl
import subprocess
import sys
import tempfile
from types import SimpleNamespace

from tests.claude.session import serve
from tests.test_sender import BINDING, grant, item, record, sender, work

SAMPLE = "synthetic-fixture-only"


class Endpoint(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        length = int(self.headers["Content-Length"])
        req = json.loads(self.rfile.read(length))
        method = req["method"]
        code, result = 200, {}
        if method == "initialize":
            result = dict(protocolVersion=req["params"]["protocolVersion"], capabilities=dict(tools={}),
                          serverInfo=dict(name="fixture", version="1.0"))
        elif method == "tools/call":
            params = req["params"]
            name, args = params["name"], params["arguments"]
            self.server.calls.append((name, length, args))
            code = self.server.code
            if name == "memory_brief":
                obj = self.server.access
            elif name == "memory_secret_list":
                assert args == dict(project="alpha")
                obj = dict(secrets=[dict(name="TEST_ITEM", kind=None, updated_at="2026-01-01")])
            elif name == "memory_secret_get":
                assert args == dict(project="alpha", name="TEST_ITEM")
                obj = dict(name="TEST_ITEM", value=SAMPLE)
            elif self.server.missing:
                obj = dict(ok=True)  # An HTTP success without the operation's receipt.
            elif name == "memory_work_turn":
                obj = dict(episode="mem-"+"1"*32, session_id="ses-"+"2"*32)
            elif name == "memory_work_steps":
                obj = dict(episode="mem-"+"1"*32, complete=args.get("final", False),
                           steps=args["steps"][-1]["order"]+1)
            elif name == "memory_work_review":
                obj = dict(step="stp-"+"3"*32, quality=args["quality"], linked=True)
            else:
                assert name == "memory_work_session"
                obj = dict(session_id="ses-"+"2"*32, ended="outcome" in args)
            result = dict(content=[dict(type="text", text=json.dumps(obj))])
            if name == "memory_brief":
                assert args == dict(repository_binding=BINDING)
                result["structuredContent"] = obj
            if self.server.invalid:
                result = dict(isError=True, content=[dict(type="text", text="invalid argument")])
        payload = json.dumps(dict(jsonrpc="2.0", id=req.get("id"), result=result)).encode() if "id" in req else b""
        self.send_response(code if payload else 202)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


def certificate(home):
    cert, key = home / "fixture.pem", home / "fixture.key"
    subprocess.run(["openssl","req","-config","/dev/null","-x509","-newkey","ec","-pkeyopt","ec_paramgen_curve:P-256",
                    "-nodes","-days","1","-subj","/CN=localhost","-addext","subjectAltName=IP:127.0.0.1",
                    "-addext","basicConstraints=critical,CA:FALSE","-keyout",str(key),"-out",str(cert)],
                   capture_output=True, check=True)
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(cert, key)
    return tls, cert


def setup(service, cert):
    service.calls, service.code, service.invalid, service.access = [], 200, False, grant()
    service.missing = False
    return dict(HOME=str(cert.parent), Z4_MEMORY_URL=f"https://127.0.0.1:{service.server_port}/mcp",
                Z4_MEMORY_CA_FILE=str(cert), Z4_MEMORY_TOKEN="temporary-fixture-value")


def verify(executable, service, cert):
    client = sender.Cli(executable, setup(service, cert))
    assert client("brief",work.encode(dict(repository_binding=BINDING)).encode()) == grant()
    turn = dict(item(), model=dict(previous_quality="corrected", outcome="done", next_steps="none"),
                session_end=True, previous={"turn":"zt-"+"2"*32})
    trace = record(257)
    trace["prompt"] = "Check " + SAMPLE
    trace["steps"][0]["content"] = "가"*32764 + SAMPLE
    for i in range(1,18):
        trace["steps"][i]["content"] = '🙂한\n"\\\x01'*6100
    ctx = SimpleNamespace(project=turn["project"])
    packets = client.protected(ctx, turn, trace, review=True, close=True)
    assert [n for n, _, _ in service.calls] == ["memory_brief", "memory_secret_list", "memory_secret_get"]
    assert json.loads(packets[0][1])["prompt"] == "Check [TEST_ITEM]"
    assert json.loads(packets[1][1])["steps"][0]["content"].endswith("[TES")
    for op, data in packets:
        client(op, data)
        name, size, args = service.calls[-1]
        assert name == "memory_work_"+op and args == json.loads(data) and size <= 1048576
    assert not any(SAMPLE in json.dumps(args) for _,_,args in service.calls)
    batches = [(len(a["steps"]),n) for name,n,a in service.calls if name == "memory_work_steps"]
    assert sum(n for n,size in batches) == 257 and all(1 <= n <= 256 for n,size in batches)
    print("work operations", len(packets), "batches (steps, wire bytes)", batches)
    service.missing = True
    for op, data in dict(packets).items():
        try:
            client(op, data)
        except sender.Retry:
            assert service.calls[-1][0] == "memory_work_"+op
        else:
            raise AssertionError("Missing receipt must retry")
    assert set(dict(packets)) == {"turn", "steps", "review", "session"}
    service.missing = False
    print("PASS all four CLI work receipts required before advancing")
    service.code = 403
    try:
        client.protected(ctx, turn, trace)
    except sender.Retry as exc:
        assert str(exc) == "masking" and service.calls[-1][0] == "memory_secret_list"
    else:
        raise AssertionError("Unverified masking must postpone delivery")
    first = packets[0][1]
    for code, invalid, data, expected in (
            (401,False,first,sender.Retry), (403,False,first,sender.Reject), (429,False,first,sender.Retry),
            (500,False,first,sender.Retry), (200,True,first,sender.Reject), (200,False,b"{",sender.Reject),
            (200,False,b"[]",sender.Reject), (200,False,b'{"prompt":"'+b'A'*1048576+b'"}',sender.Reject)):
        service.code, service.invalid = code, invalid
        prior = len(service.calls)
        try:
            client("turn",data)
        except expected:
            assert len(service.calls) == prior + (data == first)
        else:
            raise AssertionError("Wrong CLI failure classification")
    print("HTTP, tool rejection and local input classification passed")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        tls, cert = certificate(Path(folder))
        with serve(Endpoint,tls) as service:
            verify(Path(sys.argv[1]).resolve(strict=True), service, cert)
