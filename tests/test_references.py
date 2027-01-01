"""Validate reference labels without reading the named files."""
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch

module = Path(__file__).resolve().parents[1] / "plugins/codex/zeta4g-pantry/hooks/references.py"
spec = importlib.util.spec_from_file_location("references", module)
references = importlib.util.module_from_spec(spec)
spec.loader.exec_module(references)


class ReferenceLabels(unittest.TestCase):
    def test_reference_kinds_and_limits(self):
        labels = ["pr:42", "branch:feat/task-management", "commit:ca0ffee", "file:.env",
                  "file:/home/example/work/.aws/credentials", "file:/private/config/credentials.json",
                  r"file:C:\Project\인증\client.key", "file:config/인증 파일.pem",
                  "file:src/a-regular-long-file-name-for-personal-memory-reference-tests.rs"]
        self.assertTrue(references.valid(labels))
        for value in ("pr:", "pr:0", "pr:01", "pr:-8", "pr:9007199254740992", "commit:123", "file:../secret",
                      "file:./.env", "file:/", "file:/test/ghp_FakeExample123", "file:token=value",
                      "file:abc?key=value", "file:ftp://example", "branch:feat/.lock", "branch:/test",
                      "file:/base/\nname", "file:" + "가" * 170, 52, None, {}, []):
            with self.subTest(label=value):
                self.assertFalse(references.valid([value]))
        for bad in (None, True, [], {}, [labels[0]] * 2, [f"pr:{i}" for i in range(1, 18)]):
            self.assertFalse(references.valid(bad))

    def test_labels_never_follow_a_link_or_open_a_file(self):
        with patch.object(Path, "open", side_effect=AssertionError), \
                patch.object(Path, "resolve", side_effect=AssertionError), \
                patch.object(Path, "stat", side_effect=AssertionError):
            self.assertTrue(references.valid(["file:src/main.py", "file:symlink"]))
