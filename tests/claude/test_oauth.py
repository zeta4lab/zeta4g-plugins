"""Pin a preconfigured user connection without touching Claude Code's login."""
from concurrent.futures import ThreadPoolExecutor
import json
import unittest
import uuid

from .lab import CONSENT, OAUTH, SERVER, URL, Lab, write_json


class OAuth(unittest.TestCase):
    def setUp(self):
        self.lab = Lab()
        self.addCleanup(self.lab.close)
        self.config = self.lab.home / ".claude.json"

    def test_beta7_bare_binding_and_supported_optional_fields(self):
        lab = self.lab
        for options in (dict(oauth={"clientId": "fixture"}), dict(oauth={"callbackPort": 8080}),
                        dict(oauth=OAUTH), dict(headers=CONSENT)):
            with self.subTest(options=options):
                lab.oauth(**options)
                self.assertIn("Preview only", lab.setup("personal", apply=False))
        lab.oauth()
        lab.setup("personal")
        entry = json.loads(lab.policy.read_text())["repositories"][str(lab.repo)]
        self.assertEqual(entry["connection"], {"transport": "oauth", "url": URL})
        self.assertFalse(json.loads(lab.manage("doctor", "--json"))["oauth_options_pinned"])
        # An existing checkout cannot silently adopt a new client.
        lab.oauth(oauth=OAUTH)
        lab.manage("doctor", ok=False)

    def test_one_route_and_one_checkpoint_across_resume_and_upgrade(self):
        lab = self.lab
        lab.oauth(oauth=OAUTH, headers=CONSENT)
        before = self.config.read_bytes(), self.config.stat().st_ino, self.config.stat().st_mtime_ns
        lab.manage("setup-global", "--apply")
        shortcut = lab.entry.read_bytes()
        preview = lab.setup("personal", "--auto-title", apply=False)
        self.assertIn("Reuse Claude Code OAuth", preview)
        self.assertFalse(lab.policy.exists())
        lab.setup("personal", "--auto-title")
        doctor = json.loads(lab.manage("doctor", "--json"))
        self.assertTrue(doctor["oauth_options_pinned"] and doctor["auto_title"])
        self.assertEqual(doctor["global_skill"], "linked")
        self.assertFalse(doctor["duplicate_plugins"] or doctor["automatic_sessions"])
        self.assertEqual(doctor["requested_access"], "read")
        self.assertEqual(doctor["live_mcp"], "not_checked")
        policy = lab.policy.read_text()
        pin = json.loads(policy)["repositories"][str(lab.repo)]["connection"]
        self.assertEqual(set(pin), {"server_hash", "url", "transport"})
        self.assertRegex(pin["server_hash"], "^[0-9a-f]{64}$")
        start = lab.event("SessionStart", source="startup")
        self.assertNotIn("send begin", str(start))
        self.assertIn("Global pantry delegates here", str(start))
        with ThreadPoolExecutor(4) as pool:
            results = list(pool.map(lambda _: lab.submit("코드 리뷰해 줘"), range(4)))
        self.assertEqual(sum(map(bool, results)), 1)
        for cue in ("sessionTitle", "Let handoff alone clarify", "zeta4g-pantry:handoff"):
            self.assertEqual(str(results).count(cue), 1)
        lab.begin()
        lab.checkpoint("progress", progress="Checked first file")
        lab.event("PreCompact", trigger="auto")
        lab.install("99.0.0-fixture.1")
        for source in ("compact", "resume"):
            lab.event("SessionStart", source=source)
            self.assertFalse(lab.submit())
            self.assertIn("already recorded", lab.begin())
            self.assertEqual(lab.state()["note"]["progress"], "Checked first file")
        lab.prompt = str(uuid.uuid4())
        self.assertIn("Let handoff alone clarify", str(lab.submit("/pantry")))
        self.assertFalse(lab.submit("/pantry"))
        lab.prompt = str(uuid.uuid4())
        self.assertIn("Let handoff alone clarify", str(lab.submit()))
        self.assertNotIn("already recorded", lab.begin())
        self.assertFalse(lab.submit())
        self.assertEqual(lab.entry.read_bytes(), shortcut)
        self.assertEqual(lab.policy.read_text(), policy)
        self.assertEqual((self.config.read_bytes(), self.config.stat().st_ino, self.config.stat().st_mtime_ns), before)
        for raw in ("clientId", "callbackPort", OAUTH["clientId"], *CONSENT.values()):
            self.assertNotIn(raw, str([preview, doctor, policy, start, results, lab.state()]))
        self.assertFalse((lab.home / ".codex").exists())
        self.assertFalse((lab.home / ".agents").exists())

    def test_config_drift_and_unrelated_profile_updates(self):
        lab = self.lab
        lab.oauth(oauth=OAUTH, headers=CONSENT)
        lab.setup("personal")
        previous = lab.policy.read_bytes()
        reordered = dict(callbackPort=OAUTH["callbackPort"], clientId=OAUTH["clientId"])
        lab.oauth(oauth=reordered, headers={"x-zeta4g-memory-consent": "read-write"})
        write_json(self.config, dict(json.loads(self.config.read_text()), unrelated=True))
        lab.manage("doctor", "--json")
        notices = []
        for options in (dict(oauth=dict(OAUTH, clientId="another"), headers=CONSENT),
                        dict(oauth=dict(OAUTH, callbackPort=8181), headers=CONSENT),
                        dict(oauth=OAUTH), dict(headers=CONSENT), {}):
            lab.oauth(**options)
            lab.manage("doctor", "--json", ok=False)
            notices.append("Keep checkpoints local" in str(lab.event("SessionStart", source="startup")))
            lab.prompt = str(uuid.uuid4())
            lab.submit()
            result = lab.event("PreToolUse", tool_use_id="toolu_" + uuid.uuid4().hex,
                               tool_name="mcp__my-zeta4g__memory_projects", tool_input={},
                               mcp_server=dict(name=SERVER, source="user"))
            self.assertEqual(result["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertEqual(notices, [True, False, False, False, False])
        self.assertEqual(lab.policy.read_bytes(), previous)

    def test_reject_secrets_overrides_ambiguous_and_invalid_options(self):
        lab = self.lab
        invalid = [dict(oauth=value) for value in (
            {}, [], None, {"clientSecret": "private-example"}, dict(OAUTH, authServerMetadataUrl=URL),
            {"clientId": ""}, {"clientId": True}, {"clientId": "${CLIENT_ID}"},
            {"clientId": "client\nname"}, {"clientId": "https://example.invalid/client.json"},
            *({"callbackPort": value} for value in (True, "8080", 1.5, 0, -1, 65536)),
        )]
        invalid += [dict(headers=value) for value in (
            {}, [], None, {"Authorization": "Bearer private-example"},
            {"X-Zeta4G-Memory-Consent": "unexpected"}, dict(CONSENT, Cookie="private-example"),
            {**CONSENT, "x-zeta4g-memory-consent": "read-write"},
        )]
        invalid += [dict(headersHelper="private-example"), dict(oauth=OAUTH, token="private-example")]
        for options in invalid:
            with self.subTest(options=options):
                lab.oauth(**options)
                error = lab.setup("personal", apply=False, ok=False)
                self.assertNotIn("private-example", error)
        lab.oauth(oauth=OAUTH)
        text = self.config.read_text().replace('"clientId":', '"clientId":"other","clientId":')
        self.config.write_text(text)
        lab.setup("personal", apply=False, ok=False)
        write_json(self.config, {"mcpServers": {
            SERVER: dict(type="http", url=URL, oauth=OAUTH), "my_zeta4g": dict(type="http", url=URL)}})
        lab.setup("personal", apply=False, ok=False)
        self.assertFalse(lab.policy.exists())
