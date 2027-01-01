"""Synthetic native rows only. Use an explicit disposable file for every capture."""
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest


def digest(value):
    return sha256(value.encode()).hexdigest()


def mark(path):
    info = path.stat()
    return dict(device=info.st_dev, inode=info.st_ino, size=info.st_size, mtime_ns=info.st_mtime_ns)


def load(agent, name):
    folder = Path(__file__).resolve().parents[1] / "plugins" / agent / "zeta4g-pantry" / "hooks"
    sys.path.insert(0, str(folder))
    try:
        spec = importlib.util.spec_from_file_location(agent + "_" + name, folder / (name + ".py"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path.pop(0)


class Trace(unittest.TestCase):
    def setUp(self):
        self.reader = load(self.agent, "transcript")
        import capture
        self.capture = capture
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name).resolve() / "synthetic.jsonl"
        self.path.touch()

    def append(self, *rows):
        with self.path.open("a", encoding="utf8") as handle:
            for row in rows:
                print(json.dumps(row, ensure_ascii=False), file=handle)
        return mark(self.path)

    def start(self, key, prompt, session="root", **kw):
        return dict(native=key, agent=self.agent, session=session, start_key="zs-" + "1"*32,
                    path=str(self.path), begin=mark(self.path), prompt_hash=digest(prompt), **kw)

    def end(self, item, text=None, kind="stop"):
        item["end"] = dict(mark=mark(self.path), kind=kind)
        if text:
            item["end"]["answer_hash"] = digest(text)
        return item

    def read(self, item, head=None):
        return self.capture.convert(self.reader, item, head or item)

    def check(self, result, expected):
        self.assertEqual(result["capture"], "full")
        self.assertEqual([s.get("content") for s in result["steps"]], expected)
        self.assertEqual([s["order"] for s in result["steps"]], list(range(len(expected))))
        self.assertNotIn("OMIT", str(result))
