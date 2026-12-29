"""References are labels. Expanding a checkout path must never read the named file."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

module = Path(__file__).resolve().parents[1] / "plugins/codex/zeta4g-pantry/hooks/references.py"
spec = importlib.util.spec_from_file_location("references", module)
references = importlib.util.module_from_spec(spec)
spec.loader.exec_module(references)


class ReferenceLabels(unittest.TestCase):
    def test_no_payload_change_after_a_refresh_or_failed_save(self):
        summary = dict(title="Parser", type="bugfix", content="Keep the current parser.")
        record = dict(summary, refs=["file:/etc/example/client.pem"])
        memory = {"personal_references": True}
        intent = dict(record=record)
        references.plan(intent, record, memory, dict)
        self.assertTrue(references.matches(intent, record, memory, dict))
        self.assertFalse(references.matches(intent, summary, memory, dict))
        for disabled in ({}, {"personal_references": False}, {"personal_references": 1}):
            self.assertFalse(references.matches(intent, record, disabled, dict))
            self.assertFalse(references.matches(intent, summary, disabled, dict))
            legacy = dict(record=record)
            references.plan(legacy, record, disabled, dict)
            self.assertTrue(references.matches(legacy, summary, disabled, dict))
            self.assertFalse(references.matches(legacy, record, memory, dict))
            self.assertFalse(references.matches(legacy, dict(summary, title="Different"), memory, dict))
        no_refs = dict(record=summary)
        references.plan(no_refs, summary, {}, dict)
        self.assertNotIn("summary_only", no_refs)
        self.assertFalse(references.confirmation({}, no_refs))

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

    def test_only_declared_labels_no_content_or_symlink_following(self):
        ctx = SimpleNamespace(root=Path("/work/test"))
        state = {"note": {"files": [".env", "/etc/local/key.pem", "src/x", "src/x"],
                          "next": "Not a reference"}}
        record = {"refs": ["pr:28", "file:.env", "branch:task-management"]}
        with patch.object(Path, "open", side_effect=AssertionError), \
                patch.object(Path, "resolve", side_effect=AssertionError), \
                patch.object(Path, "stat", side_effect=AssertionError):
            expanded = references.for_save(ctx, state, record)
        self.assertEqual(expanded["refs"], record["refs"] + [
            "file:/work/test/.env", "file:/etc/local/key.pem", "file:src/x", "file:/work/test/src/x"])
        self.assertEqual(references.for_save(ctx, state, expanded), expanded)
        self.assertEqual(references.for_save(ctx, {}, {}), {})
        state["note"]["files"] = [f"src/{i}" for i in range(20)]
        capped = references.for_save(ctx, state, record)
        self.assertEqual(len(capped["refs"]), 16)
        self.assertEqual(capped["refs"][:3], record["refs"])
        self.assertTrue(references.valid(capped["refs"]))
