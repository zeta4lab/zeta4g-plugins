"""Bounded JSON-RPC transports. Only the local Codex server for opt-in title management."""

import base64
import contextlib
import hashlib
import hmac
import http.client
import json
import os
from pathlib import Path
import select
import signal
import socket
import struct
import subprocess
import time

LIMIT = 2**20
VERSION = json.loads((Path(__file__).resolve().parents[1] / "plugin.json").read_text())["version"]


class RPCError(Exception):
    """Sanitized failure. Never forward child stderr or response bodies to hooks."""


def encode(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


class Client:
    def __init__(self, timeout):
        self.deadline = time.monotonic() + timeout
        self.seq = 0

    def left(self):
        timeout = self.deadline - time.monotonic()
        if timeout <= 0:
            raise TimeoutError
        return timeout

    def call(self, method, **params):
        self.seq += 1
        self.send({"method": method, "id": self.seq, "params": params})
        while True:
            self.left()
            obj = self.receive()
            if "method" in obj or obj.get("id") != self.seq:
                continue
            result = obj.get("result")
            if "error" in obj or not isinstance(result, dict):
                raise RPCError
            return result

    def notify(self, method, **params):
        self.send({"method": method, "params": params})

    def initialize(self):
        result = self.call(
            "initialize",
            clientInfo={"name": "zeta4g_pantry", "title": "Zeta4G Pantry", "version": VERSION},
        )
        self.notify("initialized")
        return result

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


class Stdio(Client):
    mcp = False

    def __init__(self, command, timeout, *, cwd, env):
        super().__init__(timeout)
        self.buf = bytearray()
        self.process = subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            bufsize=0,
            start_new_session=True,
            cwd=cwd,
            env=env,
        )

    def send(self, obj):
        if self.mcp:
            obj["jsonrpc"] = "2.0"
        data = encode(obj) + b"\n"
        if len(data) > 32768:
            raise RPCError
        stream = self.process.stdin
        while data:
            if not select.select([], [stream], [], self.left())[1]:
                raise TimeoutError
            data = data[os.write(stream.fileno(), data[:4096]) :]

    def receive(self):
        stream = self.process.stdout
        while b"\n" not in self.buf:
            if not select.select([stream], [], [], self.left())[0]:
                raise TimeoutError
            piece = os.read(stream.fileno(), 65536)
            if not piece or len(self.buf) + len(piece) > LIMIT:
                raise RPCError
            self.buf.extend(piece)
        data, _, self.buf = self.buf.partition(b"\n")
        return json.loads(data)

    def close(self):
        p = self.process
        with contextlib.suppress(OSError):
            p.stdin.close()
        try:
            p.wait(0.25)
        except subprocess.TimeoutExpired:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(p.pid, signal.SIGTERM)
            try:
                p.wait(0.2)
            except subprocess.TimeoutExpired:
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(p.pid, signal.SIGKILL)
                p.wait(0.2)
        finally:
            p.stdout.close()


class Unix(Client):
    """Small RFC 6455 text client for an owner-only AF_UNIX socket, no TCP."""

    def __init__(self, path, timeout):
        super().__init__(timeout)
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            self.sock.settimeout(self.left())
            path = Path(path).resolve(strict=True)
            if not path.is_socket() or path.stat().st_uid != os.getuid():
                raise RPCError
            self.sock.connect(str(path))
            _, uid, _ = struct.unpack(
                "3i", self.sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
            )
            if uid != os.getuid():
                raise RPCError
            key = base64.b64encode(os.urandom(16)).decode()
            self.sock.sendall(
                (
                    "GET / HTTP/1.1\r\nHost: localhost\r\nConnection: Upgrade\r\n"
                    "Upgrade: websocket\r\nSec-WebSocket-Version: 13\r\n"
                    f"Sec-WebSocket-Key: {key}\r\n\r\n"
                ).encode()
            )
            self.fp = self.sock.makefile("rb")
            status = self.fp.readline(256).split()
            if len(status) < 2 or status[1] != b"101":
                raise RPCError
            headers = http.client.parse_headers(self.fp)
            expected = hashlib.sha1(
                (key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode(), usedforsecurity=False
            ).digest()
            if not hmac.compare_digest(
                headers.get("Sec-WebSocket-Accept", ""), base64.b64encode(expected).decode()
            ):
                raise RPCError
        except BaseException:
            self.close()
            raise

    def frame(self, data, opcode):
        self.sock.settimeout(self.left())
        if len(data) > 65535:
            raise RPCError
        n = bytes([128 + len(data)]) if len(data) < 126 else b"\xfe" + struct.pack("!H", len(data))
        mask = os.urandom(4)
        self.sock.sendall(
            bytes([128 + opcode]) + n + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data))
        )

    def send(self, obj):
        self.frame(encode(obj), 1)

    def read(self, n):
        self.sock.settimeout(self.left())
        data = self.fp.read(n)
        if len(data) != n:
            raise RPCError
        return data

    def receive(self):
        buf = bytearray()
        while True:
            first, n = self.read(2)
            op = first & 15
            if first & 112 or n > 127 or op == 8:
                raise RPCError
            if n in (126, 127):
                n = int.from_bytes(self.read(2 if n == 126 else 8), "big")
            if n > LIMIT - len(buf):
                raise RPCError
            chunk = self.read(n)
            if op == 9:
                self.frame(chunk, 10)
                continue
            if op == 10:
                continue
            if op != (0 if buf else 1):
                raise RPCError
            buf.extend(chunk)
            if first & 128:
                return json.loads(buf)

    def close(self):
        with contextlib.suppress(Exception):
            self.frame(b"", 8)
        if hasattr(self, "fp"):
            self.fp.close()
        self.sock.close()
