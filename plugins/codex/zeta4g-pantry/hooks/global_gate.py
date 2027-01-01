"""Codex global path gate. Offline observation only. Never start a memory session."""
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import tomllib

import checkout
from checkout import HEX, PROFILE, require
from state import (AGENT, CODEX, HOME, ID, NAME, POLICY, digest, eligible,
                   read_json, repository, trusted_file)

SCRIPTS = HOME / ".agents/skills/pantry/scripts"
OLD = "f156e4fe3180d851fd3b627d6b16db4b96b0ce612ff83faf80155db776bcf19a"
# The helper that came with that check. It gave up on a slow first Git call on macOS.
OLD_STATE = "e464e4095ba301d59bb192059bd9700371c10daf3333f0eb0e2f052ff4ea62c1"
HASTY = '"--absolute-git-dir").decode()'
PATIENT = '"--absolute-git-dir", timeout=2.0).decode()'
PLUGIN = "zeta4g-pantry@zeta4g"
SERVER = "my-zeta4g"
HOOKS = ("session_start", "user_prompt_submit", "pre_tool_use", "permission_request",
         "post_tool_use", "pre_compact", "stop", "interrupt", "session_end")
LOCAL = dict(scope="local", project=None, mcp_checked_live=False, reason="unregistered")
LAUNCHER = '''#!/usr/bin/python3
"""Managed Pantry global path check."""
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import global_gate
if sys.argv[1:] not in (["status"], ["doctor"]):
    raise SystemExit("Use the installed hook for checkpoints.")
print(json.dumps(global_gate.status(), ensure_ascii=False))
'''
MARKER = '    report = inspect(cwd, root, gitdir, command == "doctor")\n'
EXTENSION = '''    if report.get("reason") == "unregistered" and command in ("status", "doctor"):
        scripts = Path(__file__).parent
        receipt = scripts / ".repository-gate.json"
        if os.path.lexists(receipt):
            files = read_json(receipt)
            for name in ("global_gate.py", "checkout.py", "pantry.py"):
                check(digest(trusted_file(scripts / name).read_text()) == files[name])
            import global_gate
            gate = global_gate.status(legacy=True)
            if gate["scope"] != "local" or gate.get("policy") == "unverified":
                return gate
'''


def config():
    require(CODEX == HOME / ".codex")
    cfg = tomllib.loads(trusted_file(CODEX / "config.toml", private=False).read_text())
    enabled = [key for key, value in cfg["plugins"].items() if value.get("enabled") is True
               and key.partition("@")[0] in ("zeta4g-pantry", "zeta4g-workflow")]
    require(enabled == [PLUGIN] and "my_zeta4g" not in cfg["mcp_servers"])
    server = cfg["mcp_servers"][SERVER]
    require(server.get("enabled", True) is True)
    for name in HOOKS:
        hook = cfg["hooks"]["state"][f"{PLUGIN}:hooks/hooks.json:{name}:0:0"]
        require(hook.get("enabled", True) is True and hook.get("trusted_hash")
                and hook.get("trusted_content_hash"))
    return dict(url=server["url"], pin=digest(json.dumps([SERVER, server], sort_keys=True)))


def legacy_profile(p):
    """Preserve the legacy device alias, connection, source and expected hook set."""
    settings_path = POLICY.with_name("skills.json")
    if not os.path.lexists(settings_path):
        return None
    settings = read_json(settings_path)
    native = settings["codex_pantry"]
    cfg = tomllib.loads(trusted_file(CODEX / "config.toml", private=False).read_text())
    expected = {f"{PLUGIN}:hooks/hooks.json:{name}:0:0" for name in HOOKS if name != "permission_request"}
    require(settings["version"] == 2 and settings["server"] == SERVER
            and native["pin"] == p["connection"]["pin"] and p["device"] == settings["device"]
            and HEX.fullmatch(native["plugin_data"]) and set(native["hook_keys"]) == expected
            and len(native["hook_keys"]) == len(expected)
            and cfg["marketplaces"]["zeta4g"]["source"] == "https://github.com/zeta4lab/zeta4g-plugins.git")
    return native


def runtime(p, base, automatic=False):
    """The native and global checker must agree before disclosing even a fingerprint."""
    require(config() == p["connection"] and base.parent == CODEX / "plugins/data/agent-plugins"
            and HEX.fullmatch(base.name))
    native = legacy_profile(p)
    require(native is None or native["plugin_data"] == base.name)
    check_files(native, automatic)


def check_files(native, automatic):
    receipt_path = SCRIPTS / ".repository-gate.json"
    if automatic and native is None and not os.path.lexists(receipt_path):
        # A fresh installation can run the plugin without the optional global skill.
        require(not os.path.lexists(SCRIPTS))
        return "absent"
    receipt = read_json(receipt_path)
    names = {"pantry.py", "global_gate.py", "checkout.py"}
    if automatic or "workspaces.py" in receipt:
        names.add("workspaces.py")
    if native is None:
        names.update(("state.py", "checkpoint.py"))
        require(receipt["pantry.py"] == digest(LAUNCHER))
    else:
        require(receipt["pantry.py"] != digest(LAUNCHER))
        if "state.py" in receipt:
            names.add("state.py")
    require(set(receipt) == names)
    for name in names:
        require(receipt[name] == digest(trusted_file(SCRIPTS / name).read_text()))
    return "ready" if "workspaces.py" in receipt else "device-only"


def check_creation():
    """An optional older global checker cannot report the new write operation."""
    if os.path.lexists(SCRIPTS):
        receipt = read_json(SCRIPTS / ".repository-gate.json")
        for name in ("checkout.py", "global_gate.py", "workspaces.py"):
            require(receipt.get(name) == digest(Path(__file__).with_name(name).read_text()))


def observe(report, base, bucket, sid, binding=None, turn=None):
    path = base / "sessions" / bucket / sid / "state.json"
    if not os.path.lexists(path):
        return dict(report, session_status="awaiting_hook")
    for folder in (path.parent, path.parent.parent, path.parent.parent.parent):
        meta = folder.lstat()
        require(stat.S_ISDIR(meta.st_mode) and meta.st_uid == os.getuid() and not meta.st_mode & 0o077)
    state = read_json(path)
    require(state["scope"] == bucket and state["session"] == sid and state["version"] == 1
            and state.get("policy_version") == 2 and state.get("memory_scope") == report["memory_scope"]
            and state.get("repository_binding") == binding)
    if binding:
        require(state.get("turn") == turn)
    mem = state["memory"]
    if state.get("status") in ("retired", "ended") or mem.get("closed"):
        return dict(report, session_status="closed")
    if mem.get("server_mode") not in (None, report["memory_scope"]):
        return dict(report, session_status="mode_mismatch")
    if state.get("pending_save") or mem.get("start_pending"):
        return dict(report, session_status="pending_verification")
    if key := state.get("work", {}).get("start_key"):
        require(re.fullmatch("zs-[0-9a-f]{32}", key))
        report["start_key"] = key
    elif mem.get("id"):
        require(re.fullmatch("ses-[0-9a-f]{32}", mem["id"]))
        report["session_id"] = mem["id"]
    elif report["mode"] == "write" and not binding and mem.get("request"):
        require(re.fullmatch("zp-[0-9a-f]{32}", mem["request"]))
        report["start_request_id"] = mem["request"]
    return report


def status(legacy=False):
    try:
        require(Path(__file__).resolve() == SCRIPTS / "global_gate.py")
        policy = checkout.device_policy()
        sid = os.environ.get("CODEX_THREAD_ID", "")
        root, gitdir = repository(Path.cwd())
        if not root or not sid:
            return LOCAL
        require(ID.fullmatch(sid) and os.environ.get("CODEX_SESSION_ID", sid) == sid)
        connection = config()
        folder = CODEX / "plugins/data/agent-plugins"
        require(legacy == os.path.lexists(POLICY.with_name("skills.json")))
        entry = checkout.registration(policy, root, checkout.primary_of(root, gitdir))
        inherited = str(root) not in policy["repositories"]
        base = binding = turn = None
        if entry is None:
            if not os.path.lexists(checkout.record_path(root, sid)):
                return LOCAL
            raw = read_json(checkout.record_path(root, sid))
            if raw["phase"] == "blocked":
                return LOCAL
            base = Path(raw["base"])
            require(base.resolve() == base)
            automatic = PROFILE not in policy
            # Verify the new helper before checkout.observed imports it.
            initial = raw if automatic else checkout.profile(policy)
            runtime(initial, base, automatic)
            row, info, effective = checkout.observed(root, gitdir, policy, sid)
            p = checkout.profile(effective)
            require(row == raw and p["connection"] == connection)
            if row["phase"] != "active":
                report = dict(scope="workspace", project=None, policy="ok", server=SERVER,
                              session_owner="plugin", mcp_checked_live=False, memory_scope="local",
                              reason="account_workspace_pending")
                if "repository" in row and not row.get("check_device"):
                    report.update(scope="discovery", reason="account_repository_pending",
                                  repository=row["repository"])
                    if row.get("connecting"):
                        report.update(operation="pantry_connect", reason="account_project_pending")
                    if "workspace" in row:
                        report["workspace"] = row["workspace"]
                return report
            binding, turn = row["binding"], row["turn"]
            entry = dict(project=row["project"], device=p["device"], mode="write",
                         memory_scope="personal", label=row["project"])
            if info["primary"] != root:
                entry["worktree_of"] = str(info["primary"])
        else:
            # A pre-existing global allowlist always owns its explicit paths.
            if legacy:
                if not inherited:
                    return LOCAL
                # A linked worktree needs its main checkout on that same allowlist.
                native = legacy_profile(dict(connection=connection, device=entry["device"]))
                main = str(Path(entry["worktree_of"]).relative_to(HOME))
                require(native["paths"][main] == entry["project"])
                base = folder / native["plugin_data"]
            elif entry.get("memory_scope") == "local":
                return LOCAL
            elif PROFILE in policy:
                require(connection == checkout.profile(policy)["connection"])
            require(eligible(root, gitdir, entry) and entry.get("url") == connection["url"]
                    and entry.get("memory_scope") in ("personal", "shared")
                    and entry.get("mode") in ("read", "write") and entry.get("automatic_sessions") is False
                    and "bridge" not in entry and "memory_policy" not in entry)
        project = entry["project"]
        require(NAME.fullmatch(project) and NAME.fullmatch(entry["device"]))
        key = [str(root), project, entry["device"], entry["mode"], connection["url"], False, None, None]
        if "worktree_of" in entry:
            key.append(entry["worktree_of"])
        bucket = digest(json.dumps(key))[:32]
        if binding:
            bucket = digest(bucket + binding)[:32]
        elif base is None:
            # Explicit sessions must belong to at most one enabled plugin data directory.
            found = ([item for item in folder.iterdir() if HEX.fullmatch(item.name)
                      and (item / "sessions" / bucket / sid / "state.json").is_file()]
                     if folder.is_dir() else [])
            require(len(found) <= 1)
            base = found[0] if found else None
        report = dict(scope="personal", memory_scope=entry["memory_scope"], project=project,
                      mode=entry["mode"], label=project, device=entry["device"], server=SERVER,
                      agent=AGENT, mcp_checked_live=False, mcp_config="matched", session_owner="plugin",
                      policy="ok", registration="account" if binding else "checkout")
        if binding:
            report["repository_binding"] = binding
            if "workspace" in row:
                report["workspace"] = row["workspace"]
        if base is None:
            return dict(report, session_status="awaiting_hook")
        return observe(report, base, bucket, sid, binding, turn)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, IndexError, RuntimeError,
            subprocess.SubprocessError):
        return dict(LOCAL, policy="unverified", reason="unverified_account_repository")


def released(text):
    """The known path check, whichever Python 3 its first line names."""
    first, _, rest = text.partition("\n")
    return bool(re.fullmatch(r"#!/[A-Za-z0-9._/-]+/python3(?:[.][0-9]+)?", first)
                and digest("#!/usr/bin/python3\n" + rest) == OLD)


def install(*, preview):
    """Install only known files. Preserve the entire previous gate and legacy local workflow."""
    from state import atomic_bytes, lock, private_dir
    import delegation
    source = Path(__file__).resolve().parent
    target = SCRIPTS / "pantry.py"
    backup = SCRIPTS / ".before-repositories"
    receipt = SCRIPTS / ".repository-gate.json"
    files = {name: delegation.read(source / name) for name in ("checkout.py", "global_gate.py", "workspaces.py")}
    if os.path.lexists(SCRIPTS):
        require(SCRIPTS.resolve() == SCRIPTS and SCRIPTS.lstat().st_uid == os.getuid()
                and stat.S_ISDIR(SCRIPTS.lstat().st_mode) and not SCRIPTS.lstat().st_mode & 0o077)
    old = delegation.read(target) if os.path.lexists(target) else None
    saved = delegation.read(backup) if os.path.lexists(backup) else None
    if saved is not None:
        require(released(saved))
    known = {}
    if old is None or old == LAUNCHER:
        require(saved is None and not os.path.lexists(POLICY.with_name("skills.json")))
        files.update({name: delegation.read(source / name) for name in ("state.py", "checkpoint.py")})
        files["pantry.py"] = LAUNCHER
    else:
        original = saved or old
        require(released(original) and original.count(MARKER) == 1)
        trusted_file(SCRIPTS / "checkpoint.py", private=False)
        helper = delegation.read(SCRIPTS / "state.py").replace(PATIENT, HASTY)
        if digest(helper) == OLD_STATE:
            # Keep a helper that differs in any other way.
            known["state.py"] = OLD_STATE
            files["state.py"] = helper.replace(HASTY, PATIENT)
        files["pantry.py"] = original.replace(MARKER, MARKER + EXTENSION)
        require(old in (original, files["pantry.py"]))
    previous = read_json(receipt) if os.path.lexists(receipt) else {}
    for name, text in files.items():
        dest = SCRIPTS / name
        if name != "pantry.py" and os.path.lexists(dest):
            current = delegation.read(dest)
            require(current == text or digest(current) in (previous.get(name), known.get(name)))
    print("Verify the offline global path checker and preserve existing device restrictions.")
    if preview:
        return
    with lock(private_dir(SCRIPTS)):
        require((delegation.read(target) if os.path.lexists(target) else None) == old)
        if old and released(old) and saved is None:
            atomic_bytes(backup, old.encode(), replace=False)
        for name, text in files.items():
            dest = SCRIPTS / name
            if os.path.lexists(dest):
                current = delegation.read(dest)
                if current == text:
                    continue
                require(current == old if dest == target
                        else digest(current) in (previous.get(name), known.get(name)))
            atomic_bytes(dest, text.encode(), replace=os.path.lexists(dest))
            require(delegation.read(dest) == text)
        atomic_bytes(receipt, json.dumps({k: digest(v) for k, v in files.items()}).encode())
