"""Guard isolated package copies without relying on file timestamps."""
import contextlib
import io
from pathlib import Path
import tempfile
import unittest

from scripts import sync_shared


class SharedCopies(unittest.TestCase):
    def test_packaged_copies_match(self):
        self.assertEqual(list(sync_shared.differences(sync_shared.ROOT)), [])

    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name).resolve()
        for source, target in sync_shared.copies():
            for name in (source, target):
                path = self.root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(str(source))
        self.enterContext(contextlib.redirect_stderr(io.StringIO()))
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))

    def test_check_is_read_only_and_write_is_idempotent(self):
        package = self.root / sync_shared.PACKAGES["agy"]
        missing = package / "skills/zeta4g-handoff/contract.py"
        missing.unlink()
        changed = package / "hooks/exclusions.py"
        changed.write_text("drift")
        adapter = package / "hooks/lifecycle.py"
        adapter.write_text("native")
        self.assertEqual(sync_shared.sync(self.root), 1)
        self.assertFalse(missing.exists())
        self.assertEqual(changed.read_text(), "drift")
        self.assertEqual(sync_shared.sync(self.root, write=True), 0)
        self.assertEqual(sync_shared.sync(self.root), 0)
        inode = changed.stat().st_ino
        self.assertEqual(sync_shared.sync(self.root, write=True), 0)
        self.assertEqual(changed.stat().st_ino, inode)
        self.assertEqual(adapter.read_text(), "native")

    def test_preflight_refuses_links_before_writing(self):
        first = self.root / sync_shared.PACKAGES["claude"] / "hooks/exclusions.py"
        first.write_text("changed")
        link = self.root / sync_shared.PACKAGES["agy"] / "hooks/exclusions.py"
        link.unlink()
        link.symlink_to(first)
        with self.assertRaises(ValueError):
            sync_shared.sync(self.root, write=True)
        self.assertEqual(first.read_text(), "changed")
