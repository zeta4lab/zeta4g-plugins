"""Run the installed Zeta4G binaries with an isolated disposable database."""

from contextlib import contextmanager, ExitStack
import http.client
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import tempfile
import time


def ports(count):
    with ExitStack() as stack:
        sockets = [stack.enter_context(socket.socket()) for _ in range(count)]
        for sock in sockets:
            sock.bind(("127.0.0.1", 0))
        return [str(sock.getsockname()[1]) for sock in sockets]


def terminate(proc):
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(8)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(3)


def wait_for(proc, port, path, headers):
    for _ in range(150):
        if proc.poll() is not None:
            raise RuntimeError("Service stopped during startup. Check registration and binary versions.")
        client = http.client.HTTPConnection("127.0.0.1", int(port), timeout=1)
        try:
            if path == "/health":
                client.request("GET", path)
            else:
                body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
                client.request("POST", path, body, headers)
            if client.getresponse().status == 200:
                return
        except OSError:
            pass
        finally:
            client.close()
        time.sleep(0.1)
    raise TimeoutError("Local test service unavailable")


@contextmanager
def memory_server(stdio=False, *, on_ready=None):
    registration = os.environ.get("ZETA4G_REGISTRATION_FILE")
    if not registration or not Path(registration).is_absolute() or not Path(registration).is_file():
        raise RuntimeError("Set ZETA4G_REGISTRATION_FILE to an absolute offline test registration path.")
    license_file = Path(registration).resolve(strict=True)
    server = shutil.which("zeta4gd")
    bridge = shutil.which("zeta4g-mcp")
    if not server or not bridge:
        raise RuntimeError("Install Zeta4G Base and its MCP bridge")
    with tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
        root = Path(directory).resolve()
        http_port, bolt, grpc, mcp = ports(4)
        env = dict(HOME=directory, ZETA4G_HOME=str(root / "home"),
                   ZETA4G_REGISTRATION_FILE=str(license_file), RUST_LOG="warn",
                   ZETA4G_RUNTIME_PROFILE="local-test", PATH="/usr/bin:/bin")
        options = dict(cwd=root, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)

        def launch(args):
            proc = subprocess.Popen(args, env=env.copy(), **options)
            stack.callback(terminate, proc)
            return proc

        for sub in ("data", "logs"):
            (root / sub).mkdir(mode=0o700)
        common = ["--profile", "local-test", "--no-auth"]
        base = launch([server, *common, "--host", "127.0.0.1", "--http-port", http_port,
                       "--bolt-port", bolt, "--grpc-port", grpc, "--data-dir",
                       str(root / "data"), "--log-dir", str(root / "logs")])
        wait_for(base, http_port, "/health", {})
        args = [bridge, *common, "--server-url", f"http://127.0.0.1:{http_port}"]
        # Memory v2 requires administrator registration before --memory-init.
        # The only target here is a new no-auth Base on test loopback.
        schema = subprocess.check_output([*args, "--memory-schema"], env=env, cwd=root,
                                         stderr=subprocess.DEVNULL, timeout=10)
        if json.loads(schema).get("name") != "agent-memory":
            raise RuntimeError("Unexpected memory ontology")
        client = http.client.HTTPConnection("127.0.0.1", int(http_port), timeout=10)
        try:
            client.request("POST", "/api/ontology", schema, {"Content-Type": "application/json"})
            if client.getresponse().status not in (200, 201):
                raise RuntimeError("Could not register the test memory ontology")
        finally:
            client.close()
        subprocess.run([*args, "--memory-init"], env=env, timeout=20, check=True, **options)
        policy = root / "memory.json"
        policy.write_text(json.dumps(dict(subject="test-owner", agent="codex",
                                          role="write", projects=["alpha"])))
        policy.chmod(0o600)
        if on_ready:
            on_ready(int(http_port))
        if stdio:
            yield dict(bridge=bridge, memory_policy=str(policy), url=args[-1]), "unused"
            return
        token = secrets.token_hex(32)
        env.update(ZETA4G_MCP_AUTH_TOKEN=token, ZETA4G_MCP_MEMORY_POLICY=str(policy))
        service = launch([*args, "--host", "127.0.0.1", "--port", mcp])
        wait_for(service, mcp, "/mcp", {"Authorization": "Bearer " + token,
                 "Content-Type": "application/json", "Accept": "application/json"})
        yield f"http://127.0.0.1:{mcp}/mcp", token


@contextmanager
def tls_endpoint(port, directory):
    """Terminate test TLS on loopback and forward /mcp only to the test bridge."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    import ssl
    import threading

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            if self.path != "/mcp":
                return self.send_error(404)
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > 2 ** 20:
                return self.send_error(400)
            upstream = http.client.HTTPConnection("127.0.0.1", int(port), timeout=5)
            try:
                headers = {k: v for k, v in self.headers.items()
                           if k.lower() not in ("host", "connection", "content-length")}
                upstream.request("POST", "/mcp", self.rfile.read(length), headers)
                res = upstream.getresponse()
                body = res.read()
                self.send_response(res.status)
                self.send_header("Content-Type", res.getheader("Content-Type", "application/json"))
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            finally:
                upstream.close()

    ca, key = directory / "test-ca.pem", directory / "test-ca.key"
    cert, request, leaf = directory / "server.pem", directory / "request", directory / "server.key"
    options = dict(check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                   timeout=10, cwd=directory)
    create = ["openssl", "req", "-new", "-nodes", "-newkey", "ec",
              "-pkeyopt", "ec_paramgen_curve:P-256"]
    subprocess.run([*create, "-x509", "-days", "1", "-subj", "/CN=Test CA",
                    "-addext", "basicConstraints=critical,CA:TRUE", "-keyout", key, "-out", ca],
                   **options)
    subprocess.run([*create, "-subj", "/CN=localhost", "-keyout", leaf, "-out", request],
                   **options)
    extensions = directory / "extensions"
    extensions.write_text("subjectAltName=IP:127.0.0.1\nextendedKeyUsage=serverAuth\n")
    subprocess.run(["openssl", "x509", "-req", "-in", request, "-CA", ca, "-CAkey", key,
                    "-CAcreateserial", "-days", "1", "-extfile", extensions, "-out", cert],
                   **options)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(cert, leaf)
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as httpd:
        httpd.socket = ctx.wrap_socket(httpd.socket, server_side=True)
        worker = threading.Thread(target=httpd.serve_forever, daemon=True)
        worker.start()
        try:
            yield f"https://127.0.0.1:{httpd.server_port}/mcp", str(ca)
        finally:
            httpd.shutdown()
            worker.join(3)
