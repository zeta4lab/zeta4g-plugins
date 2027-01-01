"""Small, private restart checkpoints. Long-lived knowledge belongs in Zeta4G."""

from contextlib import contextmanager
import errno
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import time
import uuid

from checkpoint import clean, file_name, title

HOME = Path.home().resolve()
AGY = HOME / ".gemini/config"
POLICY = HOME / ".config/zeta4g-pantry/agy-policy.json"
STORE = POLICY.parent / "agy-sessions"
ID = re.compile("[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}")
NAME = re.compile("[a-z][a-z0-9_-]{0,48}")
MANUAL_SCOPES = ("personal", "shared", "local")
AGENT = "agy"
SESSION_ENV = "ANTIGRAVITY_CONVERSATION_ID"
ROOT_ENV = "ANTIGRAVITY_ROOT_CONVERSATION_ID"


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


def check_installation_files(root):
    for directory in (AGY.parent, AGY, root.parent, root, root / "hooks"):
        st = directory.lstat()
        if (not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid()
                or st.st_mode & 0o022 or directory.resolve() != directory):
            raise PermissionError
    for path in (root / "plugin.json", root / "hooks.json", *(root / "hooks").iterdir()):
        trusted_file(path, private=False)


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
    atomic_bytes(path, raw)


def atomic_bytes(path, raw, *, replace=True, expected=None):
    if len(raw) > 65536:
        raise ValueError
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".zp-")
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(raw)
            out.flush()
            os.fsync(out.fileno())
        if replace:
            if expected is not None:
                # Check as late as possible, after the temporary file is durable.
                current = path.lstat()
                if (not os.path.samestat(current, expected) or current.st_ctime_ns != expected.st_ctime_ns
                        or current.st_mtime_ns != expected.st_mtime_ns):
                    raise FileExistsError
            os.replace(tmp, path)
        else:
            # An existing skill or recovery copy must never be clobbered.
            os.link(tmp, path)
            os.unlink(tmp)
        d = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(d)
        except OSError as exc:
            # Some macOS filesystems do not implement fsync for a directory.
            if sys.platform != "darwin" or exc.errno != errno.EINVAL:
                raise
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


def check_filters(cwd):
    # A status check can execute a repository's clean/process filters.
    try:
        git(cwd, "config", "--get-regexp", r"^filter\..*\.(clean|process)$")
    except subprocess.CalledProcessError as exc:
        if exc.returncode == 1:
            return
        raise
    raise PermissionError


def worktree_stamp(ctx):
    """Compare HEAD, index and dirty paths without persisting filenames or reading file bodies."""
    try:
        check_filters(ctx.root)
        raw = git(ctx.root, "status", "--porcelain=v2", "--branch", "--no-renames",
                  "--ignore-submodules=all", "--untracked-files=all", "-z", timeout=1.2)
        stamp = hashlib.sha256(raw)
        # Porcelain v2 includes HEAD and staged object IDs. A second edit can
        # leave a dirty path's status unchanged, so include its stat metadata.
        deadline = time.monotonic() + 0.45
        for row in raw.split(b"\0"):
            if not row or row.startswith(b"# "):
                continue
            if time.monotonic() > deadline:
                return None
            fields = {b"1": 8, b"u": 10, b"?": 1}[row[:1]]
            name = row.split(b" ", fields)[fields]
            path = ctx.root / os.fsdecode(name)
            try:
                meta = path.lstat()
            except FileNotFoundError:
                stamp.update(b"missing")
                continue
            stamp.update(str((meta.st_ino, meta.st_mode, meta.st_size, meta.st_mtime_ns,
                              meta.st_ctime_ns)).encode())
        return stamp.hexdigest()
    except (OSError, ValueError, KeyError, IndexError, subprocess.SubprocessError):
        return None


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
        try:
            check_filters(ctx.cwd)
        except PermissionError:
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
        # The first system Git invocation on a cold macOS runner can include
        # launching the Xcode command-line tool shim. Keep this identity check
        # bounded, without relaxing exact-path verification or later Git checks.
        lines = git(cwd, "rev-parse", "--show-toplevel", "--absolute-git-dir",
                    timeout=2.0).decode().splitlines()
        if len(lines) != 2:
            raise ValueError
        return Path(lines[0]).resolve(), Path(lines[1])
    except (ValueError, OSError, subprocess.SubprocessError):
        return None, None


def eligible(repo, git_dir, entry):
    if not repo or not entry or not git_dir.is_dir() or git_dir.resolve() != git_dir:
        return False
    marker = repo / ".git"
    if "worktree_of" not in entry:
        return marker == git_dir and not marker.is_symlink()
    # A linked checkout must be explicitly paired in both directions. Do not
    # follow a copied .git file, an arbitrary gitdir or a parent policy.
    primary = Path(entry["worktree_of"])
    common = primary / ".git"
    if (not primary.is_absolute() or common.resolve() != common or not common.is_dir()
            or git_dir.parent != common / "worktrees" or marker.is_symlink()
            or not marker.is_file()):
        return False

    def points_to(path, target, prefix=""):
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 4096:
            return False
        line = path.read_text(encoding="utf-8").rstrip("\r\n")
        return (line.startswith(prefix)
                and (path.parent / line[len(prefix):]).resolve(strict=True) == target)

    return (points_to(marker, git_dir, "gitdir: ")
            and points_to(git_dir / "gitdir", marker)
            and points_to(git_dir / "commondir", common))


def primary_of(root, gitdir):
    """The main checkout that a linked worktree names. Only eligible() can confirm the link."""
    return gitdir.parent.parent.parent if root and gitdir.parent.name == "worktrees" else None


def registration(policy, root, primary):
    """Return a checkout's own entry, or its main checkout's entry for a linked worktree.

    An entry or an exclusion for the worktree itself always wins.
    """
    entries = policy["repositories"]
    entry = entries.get(str(root))
    if entry is not None or not primary:
        return entry
    parent = entries.get(str(primary))
    if not parent or "worktree_of" in parent:
        return None
    return dict(parent, worktree_of=str(primary))


class Binding:
    """Validate the same checkout and policy for read-only diagnostics and hooks."""
    def __init__(self, cwd, policy):
        # Hooks run in the plugin folder. The event names the agent's directory.
        self.cwd = Path(cwd)
        if not self.cwd.is_absolute() or self.cwd.resolve(strict=True) != self.cwd or not self.cwd.is_dir():
            raise PermissionError
        self.repo, git_dir = repository(self.cwd)
        self.root = self.repo or self.cwd
        if type(policy.get("version")) is not int or policy["version"] != 2 or "memory_scope" in policy:
            raise ValueError
        self.primary = primary_of(self.repo, git_dir)
        entry = registration(policy, self.root, self.primary)
        self.enabled = eligible(self.repo, git_dir, entry)
        # A linked worktree without its own entry follows its main checkout, including local approvals.
        self.inherited = self.enabled and str(self.root) not in policy["repositories"]
        if not self.enabled:
            return
        if (AGY.resolve() != AGY or AGY.is_relative_to(self.root) or POLICY.is_relative_to(self.root)):
            raise PermissionError
        self.label = title(entry["label"])
        self.project = entry["project"]
        self.mode = entry["mode"]
        self.device = entry["device"]
        self.connection = entry.get("connection")
        self.auto_title = entry.get("auto_title", False)
        self.title_mode = entry.get("title_mode", "replace")
        self.memory_scope = entry["memory_scope"]
        self.requires_mode = self.memory_scope != "local"
        if (set(entry) - {"project", "device", "label", "connection", "mode", "auto_title", "title_mode",
                          "memory_scope", "worktree_of"}
                or type(self.auto_title) is not bool or self.title_mode not in ("replace", "preserve")
                or not NAME.fullmatch(self.project) or not NAME.fullmatch(self.device)
                or self.mode not in ("read", "write") or self.memory_scope not in MANUAL_SCOPES
                or (not self.requires_mode and (self.mode != "read" or self.connection is not None))
                or (self.requires_mode and (not isinstance(self.connection, dict) or not self.connection))):
            raise ValueError
        binding = [AGENT, str(self.root), self.project, self.device, self.mode, self.connection,
                   self.memory_scope, entry.get("worktree_of")]
        self.scope = digest(json.dumps(binding, sort_keys=True))[:32]


def device_policy():
    if os.path.lexists(POLICY):
        return read_json(POLICY)
    return {"version": 2, "repositories": {}}


def forget_turn(sid, keep=None):
    """A prompt received elsewhere ends this conversation's grants in every other checkout."""
    if not STORE.is_dir():
        return
    for path in STORE.glob(f"*/{sid}/state.json"):
        if path.parent == keep:
            continue
        try:
            with lock(path.parent):
                d = read_json(path)
                if d.pop("turn", None):
                    d.pop("inflight", None)
                    mem = d["memory"]
                    if mem.get("written") and mem.get("last_save"):
                        d.setdefault("pending_save", dict(mem["last_save"]))
                    mem.pop("verified", None)
                    d.get("checks", {}).pop("memory", None)
                    for key in ("access", "project_write", "origins", "candidates", "revisable", "server_mode"):
                        mem.pop(key, None)
                    mem["health"] = "manual"
                    atomic(path, d)
        except (OSError, ValueError, TypeError, KeyError, TimeoutError):
            continue


class Context(Binding):
    def __init__(self, event, resolved=None):
        self.sid = event["conversationId"]
        if not ID.fullmatch(self.sid):
            raise ValueError
        policy = device_policy()
        self.account_entry = None
        self.repository_binding = None
        if resolved:
            root, entry, binding, expected = resolved
            if policy != expected or str(root) in policy["repositories"]:
                raise PermissionError
            self.repository_binding = binding
            self.account_entry = entry
            policy["repositories"][str(root)] = entry
        super().__init__(event["cwd"], policy)
        if resolved:
            if not self.enabled or self.root != root:
                raise PermissionError
            self.scope = digest(self.scope + binding)[:32]
        if not self.enabled:
            return
        self.bucket = private_dir(private_dir(STORE) / self.scope)
        self.directory = private_dir(self.bucket / self.sid)
        self.path = self.directory / "state.json"

    def load(self):
        if self.path.exists():
            d = read_json(self.path)
            if d["version"] != 1 or d["session"] != self.sid or d["scope"] != self.scope:
                raise ValueError
            if d.get("memory_scope") != self.memory_scope:
                raise PermissionError
            d.setdefault("title", {})
            return d
        return {
            "version": 1,
            "memory_scope": self.memory_scope,
            "session": self.sid,
            "scope": self.scope,
            "status": "new",
            "title": {},
            "memory": {},
            "note": {},
            "checks": {},
            "active": False,
        }

    def save(self, d):
        d["updated"] = int(time.time())
        atomic(self.path, d)

    def cleanup(self, directory=None):
        # Only the atomic writer's own temporary files, under the caller's lock.
        for item in (directory or self.directory).glob(".zp-*"):
            if re.fullmatch(r"\.zp-[a-zA-Z0-9_-]{8}", item.name):
                trusted_file(item).unlink(missing_ok=True)


def start_key():
    return "zp-" + uuid.uuid4().hex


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
