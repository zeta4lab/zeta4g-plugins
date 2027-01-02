"""Check or update the standalone copies of Pantry's common modules."""
import argparse
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PACKAGES = {client: Path("plugins") / client / "zeta4g-pantry"
            for client in ("codex", "claude", "agy")}
COMMON = ("artifacts", "away", "checkout", "memory", "denial", "github", "guard", "exclusions", "work", "report", "recall", "references",
          "capture", "sample", "sender", "wire", "registrations", "revision", "title_policy", "workspaces")
ACCOUNT_CLIENTS = ("autosave", "discovery", "enrollment")


def copies():
    """The first package is the development source. No runtime imports across packages."""
    source = PACKAGES["codex"]
    for client, package in PACKAGES.items():
        for license_file in ("LICENSE", "LICENSE-APACHE"):
            yield Path(license_file), package / license_file
        if client == "codex":
            continue
        for name in COMMON + (ACCOUNT_CLIENTS if client == "claude" else ()):
            path = Path("hooks") / (name + ".py")
            yield source / path, package / path
        skill = "zeta4g-handoff" if client == "agy" else "handoff"
        for name in ("contract.py", "GOAL-CONTRACT.md"):
            yield source / "skills/handoff" / name, package / "skills" / skill / name
        sample = "zeta4g-sample" if client == "agy" else "sample"
        yield source / "skills/sample/SKILL.md", package / "skills" / sample / "SKILL.md"


def differences(root):
    for source, target in copies():
        for path in (root / source, root / target):
            if (not path.parent.is_dir() or path.is_symlink() or path.resolve() != path
                    or path.exists() and not path.is_file()):
                raise ValueError(f"Expected a regular packaged file: {path.relative_to(root)}")
        data = (root / source).read_bytes()
        if target.parts[-2:] == ("zeta4g-sample", "SKILL.md"):
            data = data.replace(b"\nname: sample\n", b"\nname: zeta4g-sample\n", 1)
        dest = root / target
        if not dest.exists() or dest.read_bytes() != data:
            yield source, target, data


def sync(root, write=False):
    # Preflight the entire allowlist before updating any copies.
    changes = list(differences(root))
    for source, target, data in changes:
        print(f"{source} -> {target}")
        if write:
            dest = root / target
            with tempfile.TemporaryDirectory(dir=dest.parent) as staging:
                temp = Path(staging) / dest.name
                temp.write_bytes(data)
                temp.chmod(0o644)
                temp.replace(dest)
    if changes and not write:
        print("Shared files differ. Review the changes and run scripts/sync_shared.py --write.",
              file=sys.stderr)
        return 1
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--check", action="store_true", help="Fail on drift (default).")
    action.add_argument("--write", action="store_true", help="Replace only the listed copies.")
    try:
        return sync(ROOT, parser.parse_args().write)
    except (ValueError, OSError) as exc:
        print(exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
