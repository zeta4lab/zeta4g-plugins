"""Small, private restart checkpoints. Long-lived knowledge belongs in Zeta4G."""

from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
import time
import uuid

from checkpoint import clean, file_name, title

HOME = Path.home().resolve()
CODEX = Path(os.environ.get("CODEX_HOME", HOME / ".codex")).resolve()
POLICY = HOME / ".config" / "zeta4g-workflow" / "policy.json"
ROOT = Path(os.environ["PLUGIN_DATA"]) / "sessions"
ID = re.compile("[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}")
NAME = re.compile("[a-z][a-z0-9_-]{0,48}")
SESSION = re.compile("ses-[0-9a-f]{32}")
AGENT = "codex"
ENV = {
    "HOME": str(HOME),
    "PATH": "/usr/bin:/bin",
    "LANG": "C.UTF-8",
    "CODEX_HOME": str(CODEX),
    "ZETA4G_WORKFLOW_CHILD": "1",
}


def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()


def trusted_file(path, private=True):
    st = path.lstat()
    if (
        not stat.S_ISREG(st.st_mode)
        or st.st_uid != os.getuid()
        or st.st_mode & (0o077 if private else 0o022)
        or path.resolve() != path
        or st.st_nlink != 1
    ):
        raise PermissionError
    return path


def read_json(path):
    if trusted_file(path).stat().st_size > 131072:
        raise ValueError
    with path.open(encoding="utf-8") as src:
        obj = json.load(src)
    if not isinstance(obj, dict):
        raise ValueError
    return obj


def private_dir(path):
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    st = path.lstat()
    if (
        not stat.S_ISDIR(st.st_mode)
        or path.resolve() != path
        or st.st_uid != os.getuid()
        or st.st_mode & 0o077
    ):
        raise PermissionError
    return path


@contextmanager
def lock(directory, timeout=0.35):
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        deadline = time.monotonic() + timeout
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise TimeoutError
                time.sleep(0.01)
        yield
    finally:
        os.close(fd)


def atomic(path, data):
    raw = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
    if len(raw) > 65536:
        raise ValueError
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".zw-")
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(raw)
            out.flush()
            os.fsync(out.fileno())
        os.replace(tmp, path)
        d = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(d)
        finally:
            os.close(d)
    finally:
        Path(tmp).unlink(missing_ok=True)


def git(cwd, *args, timeout=0.75):
    # No inherited GIT_DIR, optional locks, fsmonitor, lazy fetch or submodule helpers.
    env = {
        "PATH": "/usr/bin:/bin",
        "LANG": "C.UTF-8",
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_NO_LAZY_FETCH": "1",
    }
    return subprocess.run(
        [
            "/usr/bin/git",
            "--no-optional-locks",
            "-c",
            "core.fsmonitor=false",
            "-c",
            "core.untrackedCache=false",
            "-c",
            "core.hooksPath=/dev/null",
            "-c",
            "submodule.recurse=false",
            "-C",
            str(cwd),
            *args,
        ],
        timeout=timeout,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        check=True,
    ).stdout


def git_info(ctx, files=True):
    if not ctx.repo:
        return {"repository": False}
    info = {"repository": True}
    try:
        branch = git(ctx.cwd, "branch", "--show-current").decode().strip()
        info["branch"] = (
            clean(branch, 85)
            if branch and re.fullmatch(r"[A-Za-z가-힣0-9_./-]+", branch)
            else "detached-or-hidden"
        )
    except (OSError, ValueError, subprocess.SubprocessError):
        info["branch"] = "unavailable"
    if not files:
        return info
    try:
        if ctx.repo:
            # Any checkout may provide executable clean/process filters.
            try:
                git(ctx.cwd, "config", "--get-regexp", r"^filter\..*\.(clean|process)$")
            except subprocess.CalledProcessError as exc:
                if exc.returncode != 1:
                    raise
            else:
                return dict(info, changes="not inspected")
        rows = git(
            ctx.cwd,
            "status",
            "--porcelain=v1",
            "--no-renames",
            "--ignore-submodules=all",
            "--untracked-files=normal",
            "-z",
            timeout=1.2,
        ).split(b"\0")
        info["changes"] = max(0, len(rows) - 1)
        paths = []
        for row in rows[:40]:
            try:
                if row and len(paths) < 15:
                    paths.append(file_name(row[3:].decode().rstrip("/")))
            except ValueError:
                continue
        info["paths"] = paths
    except (OSError, ValueError, subprocess.SubprocessError):
        info["changes"] = "unavailable"
    return info


def repository(cwd):
    try:
        lines = git(cwd, "rev-parse", "--show-toplevel", "--absolute-git-dir").decode().splitlines()
        if len(lines) != 2:
            raise ValueError
        return Path(lines[0]).resolve(), Path(lines[1]).resolve()
    except (ValueError, OSError, subprocess.SubprocessError):
        return None, None


class Context:
    def __init__(self, event, *, create=True):
        self.sid = event["session_id"]
        if not ID.fullmatch(self.sid):
            raise ValueError
        self.cwd = Path(event["cwd"])
        if (
            not self.cwd.is_absolute()
            or self.cwd.resolve(strict=True) != self.cwd
            or self.cwd != Path.cwd()
        ):
            raise PermissionError
        self.repo, git_dir = repository(self.cwd)
        self.root = self.repo or self.cwd
        policy = read_json(POLICY)
        if policy["version"] != 1:
            raise ValueError
        entry = policy["repositories"].get(str(self.root))
        self.enabled = bool(entry and self.repo and self.repo / ".git" == git_dir
                            and not git_dir.is_symlink() and git_dir.is_dir())
        if not self.enabled:
            return
        self.label = title(entry["label"])
        self.codex = entry.get("title_cli")
        self.project = entry["project"]
        self.mode = entry["mode"]
        self.device = entry["device"]
        self.url = entry["url"]
        self.bridge = entry.get("bridge")
        self.policy = entry.get("memory_policy")
        self.auto = entry.get("automatic_sessions", False)
        if type(self.auto) is not bool or self.mode not in ("read", "write"):
            raise ValueError
        if not NAME.fullmatch(self.project) or not NAME.fullmatch(self.device):
            raise ValueError
        if not isinstance(self.url, str) or not self.url or bool(self.bridge) != bool(self.policy):
            raise ValueError
        if self.codex and (not isinstance(self.codex, str) or Path(self.codex).name != "codex"
                           or not Path(self.codex).is_absolute()
                           or Path(self.codex).resolve().is_relative_to(self.root)):
            raise PermissionError
        # Keep changes of endpoint, identity and permissions in distinct buckets.
        self.scope = digest(json.dumps([str(self.root), self.project, self.device,
                                        self.mode, self.url, self.auto, self.bridge, self.policy]))[:32]
        self.bucket = ROOT / self.scope
        self.directory = self.bucket / self.sid
        if create:
            base = ROOT.parent
            if not base.is_absolute() or base.resolve() != base:
                raise PermissionError
            base.mkdir(mode=0o700, parents=True, exist_ok=True)
            st = base.stat()
            if st.st_uid != os.getuid() or st.st_mode & 0o022:
                raise PermissionError
            private_dir(ROOT)
            private_dir(self.bucket)
            private_dir(self.directory)
        self.path = self.directory / "state.json"

    def load(self):
        if self.path.exists():
            d = read_json(self.path)
            if d["version"] != 1 or d["session"] != self.sid or d["scope"] != self.scope:
                raise ValueError
            return d
        return {
            "version": 1,
            "session": self.sid,
            "scope": self.scope,
            "status": "new",
            "memory": {},
            "title": {},
            "note": {},
            "checks": {},
            "events": {},
            "active": False,
        }

    def save(self, d):
        d["updated"] = int(time.time())
        atomic(self.path, d)

    def count(self, d, name):
        d["events"][name] = d["events"].get(name, 0) + 1

    def cleanup(self, directory=None):
        # Only the atomic writer's own temporary files, under the caller's lock.
        for item in (directory or self.directory).glob(".zw-*"):
            if re.fullmatch(r"\.zw-[a-zA-Z0-9_-]{8}", item.name):
                trusted_file(item).unlink(missing_ok=True)


def start_key():
    return "zw-" + uuid.uuid4().hex


def pending(ctx):
    """Small same-root fallback after an interruption, not a cross-project memory search."""
    records = []
    for directory in ctx.bucket.iterdir():
        if directory == ctx.directory or directory.is_symlink() or not ID.fullmatch(directory.name):
            continue
        try:
            other = read_json(directory / "state.json")
            if (
                other.get("scope") != ctx.scope
                or other.get("session") != directory.name
                or other.get("updated", 0) < time.time() - 7 * 86400
            ):
                continue
            outcome = other.get("outcome")
            active = other.get("status") != "ended"
            if outcome not in ("pending", "blocked", "interrupted") and not other.get("active"):
                continue
            row = {
                "updated": other["updated"],
                "possibly_active": active,
                "outcome": outcome
                if outcome in ("pending", "blocked", "interrupted")
                else "pending",
            }
            for k in ("goal", "next"):
                v = other.get("note", {}).get(k)
                if v:
                    row[k] = clean(v, 240)
            records.append(row)
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            continue
    return sorted(records, key=lambda x: x["updated"], reverse=True)[:2]
