"""Convert a single queued turn. Only the delivery worker may open a transcript."""
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import stat


class Pending(Exception):
    """A hook can precede the final flush."""


class Discard(Exception):
    """The recorded source or its branch no longer matches."""


class Summary(Exception):
    """A trusted prompt may survive, but the steps are ambiguous."""


def digest(value):
    return sha256(value.encode()).hexdigest()


def matches(text, expected):
    return isinstance(text, str) and bool(text) and digest(text) == expected


@contextmanager
def source(item):
    path = Path(item["path"])
    end = item.get("end", {})
    if not path.is_absolute() or end.get("path", str(path)) != item["path"]:
        raise Discard
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            st = os.fstat(fd)
            if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid():
                raise Discard
            for mark in (item.get("begin"), end.get("mark")):
                if mark and ((st.st_dev, st.st_ino) != (mark["device"], mark["inode"])
                             or st.st_size < mark["size"] or st.st_size == mark["size"]
                             and st.st_mtime_ns != mark["mtime_ns"]):
                    raise Discard
            try:
                yield stream
            finally:
                now = path.lstat()
                if not os.path.samestat(st, now) or now.st_size < st.st_size:
                    raise Discard
                if now.st_size == st.st_size and now.st_mtime_ns != st.st_mtime_ns:
                    raise Pending
    except FileNotFoundError:
        raise Pending from None
    except OSError:
        raise Discard from None


def rows(stream, limit=None):
    """Do not consume a partial last line, an appended tail or a discarded suffix."""
    size = os.fstat(stream.fileno()).st_size
    if limit is not None and not 0 < limit <= size:
        raise Discard
    stop = limit or size
    while stream.tell() < stop:
        line = stream.readline(stop - stream.tell())
        if not line.endswith(b"\n"):
            if limit is not None:
                raise Discard
            raise Pending
        row = json.loads(line)
        if not isinstance(row, dict):
            raise Summary
        yield row


def text(value):
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


class Turn:
    def __init__(self, item):
        self.item = item
        self.prompt = None
        self.steps = []
        self.calls = set()
        self.children = set()
        self.answer = None

    def add(self, role, kind, content, **fields):
        if not isinstance(content, str):
            raise Summary
        step = dict(order=len(self.steps), role=role, kind=kind, content=content)
        for key, value in fields.items():
            if value is not None and value != "":
                if not isinstance(value, str):
                    raise Summary
                step[key] = value
        self.steps.append(step)

    def user(self, text):
        if self.prompt or not matches(text, self.item["prompt_hash"]):
            raise Summary
        self.prompt = text
        self.add("user", "message", text)

    def assistant(self, text, model):
        self.add("assistant", "message", text, model=model)
        self.answer = text

    def call(self, call, name, args, model):
        if not call or not name or call in self.calls:
            raise Summary
        self.add("assistant", "tool_call", text(args), name=name, call=call, model=model)
        self.calls.add(call)

    def result(self, call, output):
        if call in self.children:
            self.children.remove(call)
        elif call in self.calls:
            self.add("tool", "tool_result", text(output), call=call)
            self.calls.remove(call)
        else:
            raise Summary

    def finish(self):
        if self.item["end"]["kind"] in ("Interrupt", "USER_CANCELED", "ERROR"):
            return self.summary("interrupted turn")
        expected = self.item["end"].get("answer_hash")
        if not self.prompt or not self.answer or self.calls or expected and not matches(self.answer, expected):
            raise Summary
        return dict(prompt=self.prompt, steps=self.steps, capture="full")

    def summary(self, reason):
        result = dict(capture="summary", capture_reason=reason)
        if self.prompt:
            result["prompt"] = self.prompt
        return result


def convert(reader, item, head):
    if not item.get("end"):
        raise Pending
    if (item["start_key"], item["session"]) != (head["start_key"], head["session"]):
        raise Discard
    turn = Turn(item)
    if not item.get("path"):
        if matches(item.get("prompt"), item["prompt_hash"]):
            turn.prompt = item["prompt"]
        return turn.summary(item.get("capture_reason", "no transcript path"))
    try:
        reader.read(turn, head)
        return turn.finish()
    except (Summary, KeyError, ValueError, TypeError, AttributeError, RecursionError):
        return turn.summary("incomplete or unsupported transcript")
