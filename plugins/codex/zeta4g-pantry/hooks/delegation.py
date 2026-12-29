"""One optional, user-owned Pantry entry point. Hooks only inspect it."""
import os
from pathlib import Path
import re
import stat
import tomllib

from state import (CODEX, HOME, atomic_bytes, digest, eligible, lock, repository, trusted_file)
from transport import VERSION

ROOT = Path(__file__).resolve().parents[1]
DIRECTORY = HOME / ".agents/skills/pantry"
SKILL = DIRECTORY / "SKILL.md"
BACKUP = DIRECTORY / ".before-delegation"
TEMPLATE = ROOT / "skills/setup/global-pantry.md"
MARK = "<!-- zeta4g-pantry:delegate-v1 -->"
RECEIPT = re.compile(r"<!-- pantry-entry (new|[0-9a-f]{64}) ([0-9a-f]{64}) -->\n")


def enabled_plugins():
    """Only explicit user config. Cache directories are not activation signals."""
    config = trusted_file(CODEX / "config.toml", private=False)
    plugins = tomllib.loads(config.read_text(encoding="utf-8")).get("plugins", {})
    return {key for key, value in plugins.items()
            if key.partition("@")[0] in ("zeta4g-pantry", "zeta4g-workflow")
            and value.get("enabled") is True}


def duplicate_plugins():
    try:
        enabled = enabled_plugins()
    except (OSError, ValueError, AttributeError):
        # Keep existing offline/local checkpoint behavior on config errors.
        return False
    return len(enabled) > 1 or any(k.startswith("zeta4g-workflow@") for k in enabled)


def check_directory(create=False):
    for directory in (HOME / ".agents", DIRECTORY.parent, DIRECTORY):
        if not os.path.lexists(directory):
            if not create:
                return False
            directory.mkdir(mode=0o700, exist_ok=True)
        st = directory.lstat()
        if (not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid()
                or st.st_mode & 0o022 or directory.resolve() != directory):
            raise PermissionError
    return True


def read(path):
    if trusted_file(path, private=False).stat().st_size > 65536:
        raise ValueError
    return path.read_bytes().decode("utf-8")


def compatible_handoff():
    # The installed package owns this fixed front matter. Ignore matching
    # strings in the body, the repository and the rest of the plugin cache.
    header = read(ROOT / "skills/handoff/SKILL.md").split("---\n", 2)
    if len(header) != 3 or header[0]:
        return False
    lines = header[1].splitlines()
    if lines.count("metadata:") != 1 or "name: handoff" not in lines:
        return False
    fields = []
    for line in lines[lines.index("metadata:") + 1:]:
        if not line.startswith("  "):
            break
        if line.startswith(("  pantry-delegation:", "  prompt-optimizer-owner:")):
            fields.append(line.strip())
    return sorted(fields) == ["pantry-delegation: v1", "prompt-optimizer-owner: handoff"]


def legacy_gate(text):
    """Keep the device's whole policy preamble. Recognize the two old workflow layouts."""
    if (not text.startswith("---\nname: pantry\n") or "\n# Zeta4G Pantry\n" not in text
            or "\n## 현재 경로 확인\n" not in text):
        return None
    # Only the known procedure sections can be replaced. Custom instructions,
    # extra sections and other skills named pantry require manual review.
    procedures = "## 요청에 맞는 절차\n"
    optimizer = "## 개발 요청과 인수인계 자동 정리\n"
    before, sep, workflow = text.partition(procedures)
    gate, has_optimizer, optimization = before.partition(optimizer)
    if (not sep or "~/.agents/skills/pantry/scripts/pantry.py status" not in gate
            or "session_owner=plugin" not in gate or "prompt-optimizer" in gate):
        return None

    def matches(section, labels):
        lines = [line for line in section.splitlines() if line.strip()]
        return len(lines) == len(labels) and all(
            line.startswith("- **" + label + "**") for line, label in zip(lines, labels))

    if not matches(workflow, ("설정과 진단", "상태와 연결 시험", "개발과 재개", "인수인계")):
        return None
    if has_optimizer:
        intro, _, rules = optimization.lstrip().partition("\n")
        if (not intro.startswith("실질적인 개발·검토 요청")
                or not matches(rules, ("담당 선택", "전역 처리", "초안만 요청한 경우", "재사용"))):
            return None
    trusted_file(DIRECTORY / "scripts/pantry.py", private=False)
    return gate


def inspect():
    """Return a fixed status, the current text and the original fingerprint or gate."""
    if not check_directory():
        return "absent", None, None
    if not os.path.lexists(SKILL):
        return ("custom" if any(DIRECTORY.iterdir()) else "absent"), None, None
    text = read(SKILL)
    if MARK in text or "<!-- pantry-entry " in text:
        body, _, tail = text.rpartition("<!-- pantry-entry ")
        receipt = RECEIPT.fullmatch("<!-- pantry-entry " + tail)
        if not receipt or body.count(MARK) != 1 or digest(receipt[1] + body) != receipt[2]:
            return "changed", text, None
        if receipt[1] != "new":
            trusted_file(DIRECTORY / "scripts/pantry.py", private=False)
        return "linked", text, receipt[1]
    gate = legacy_gate(text)
    return ("legacy" if gate else "custom"), text, gate


def status():
    try:
        entry = inspect()[0]
        if entry == "linked" and not compatible_handoff():
            return "incompatible"
        return entry
    except (OSError, ValueError, RuntimeError):
        return "unsafe"


def render(original, gate):
    # The receipt checks for edits independently of the current package's
    # template. An older compatible entry stays valid until setup refreshes it.
    template = read(TEMPLATE)
    if template.count(MARK) != 1:
        raise ValueError
    body = gate + MARK + template.split(MARK)[1] if gate else template
    source = digest(original) if original else "new"
    result = body + f"<!-- pantry-entry {source} {digest(source + body)} -->\n"
    if len(result.encode()) > 65536:
        raise ValueError
    return result


def refresh(text, source):
    """Rebuild an unmodified entry from the current template. Keep it if its original is in doubt."""
    if source == "new":
        return render(None, None)
    try:
        original = read(BACKUP)
        gate = legacy_gate(original) if digest(original) == source else None
    except (OSError, ValueError):
        return text
    return render(original, gate) if gate else text


def check_installation(cwd=None):
    cache = CODEX / "plugins/cache"
    current = Path(cwd) if cwd is not None else Path.cwd()
    repo, gitdir = repository(current)
    roots = [repo] if repo else []
    if repo:
        from checkout import primary_of
        primary = primary_of(repo, gitdir)
        if primary and primary != repo and eligible(repo, gitdir, {"worktree_of": str(primary)}):
            roots.append(primary)
    if (CODEX != HOME / ".codex" or ROOT.parent.name != "zeta4g-pantry"
            or ROOT.name != VERSION or ROOT.parents[2] != cache
            or any(p.is_relative_to(r) for r in roots for p in (ROOT, DIRECTORY))):
        raise SystemExit("Use the installed setup skill in the default Codex home outside project control.")
    if enabled_plugins() != {"zeta4g-pantry@" + ROOT.parents[1].name}:
        raise SystemExit("Enable exactly one installed Pantry plugin and disable older copies first.")


def check_runtime(profile, base, automatic=False, cwd=None):
    from global_gate import runtime
    check_installation(cwd=cwd)
    runtime(profile, base, automatic)


def setup(args):
    """Preview by default. No hook, policy, account or global helper changes."""
    check_installation()
    current = inspect()
    state, old, info = current
    if args.restore:
        if state != "linked":
            raise SystemExit("Only an unchanged linked entry can be restored.")
        replacement = None if info == "new" else read(BACKUP)
        if replacement is not None and digest(replacement) != info:
            raise SystemExit("Recovery copy changed. Review it privately.")
        action = "Restore the previous global Pantry skill" if replacement else "Remove the new global entry"
    else:
        if not compatible_handoff():
            raise SystemExit("Check the installed handoff skill before linking global Pantry.")
        if state not in ("absent", "legacy", "linked"):
            raise SystemExit("Unrecognized or modified global Pantry skill. No changes. Review it privately.")
        replacement = refresh(old, info) if state == "linked" else render(old, info)
        if replacement == old:
            print("Global Pantry is already linked. No changes.")
            return
        action = ("Keep device checks and refresh the managed sections" if state == "linked"
                  else "Keep device checks, back up the original and replace its workflow sections" if old
                  else "Create the global Pantry entry")
    print(f"{action} | ~/.agents/skills/pantry/SKILL.md | no permission or hook changes")
    if not args.apply:
        print("Preview only. Repeat with --apply after reviewing the device-wide change.")
        return
    check_directory(create=True)
    with lock(DIRECTORY):
        check_installation()
        latest = inspect()
        if latest != current:
            if not args.restore and latest[0] == "linked" and latest[1] == replacement:
                print("Global Pantry is already linked. No changes.")
                return
            raise SystemExit("Global skill changed. Preview again.")
        if state == "legacy":
            if not os.path.lexists(BACKUP):
                atomic_bytes(BACKUP, old.encode(), replace=False)
            if read(BACKUP) != old:
                raise SystemExit("Different recovery copy present. No skill changes.")
        if replacement is None:
            SKILL.unlink()
        else:
            atomic_bytes(SKILL, replacement.encode(), replace=old is not None)
        observed = read(SKILL) if os.path.lexists(SKILL) else None
        if observed != replacement:
            raise SystemExit("Check the global skill privately. Verification failed.")
    print("Global skill restored." if args.restore else "Global Pantry linked. Reopen Codex to load it.")
