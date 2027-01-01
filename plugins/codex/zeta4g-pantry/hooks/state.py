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
CODEX = Path(os.environ.get("CODEX_HOME", HOME / ".codex")).resolve()
SETTINGS = HOME / ".config" if CODEX == HOME / ".codex" else CODEX
POLICY = SETTINGS / "zeta4g-pantry" / "policy.json"
ID = re.compile("[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}")
NAME = re.compile("[a-z][a-z0-9_-]{0,48}")
MANUAL_SCOPES = ("personal", "shared", "local")
AGENT = "codex"
SESSION_ENV = "CODEX_THREAD_ID"
ROOT_ENV = "CODEX_SESSION_ID"
ENV = {
    "HOME": str(HOME),
    "PATH": "/usr/bin:/bin",
    "LANG": "C.UTF-8",
    "CODEX_HOME": str(CODEX),
    "ZETA4G_PANTRY_CHILD": "1",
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


def trusted_executable(path, root, name):
    """Allow system installations and user-managed tools, including Homebrew symlinks."""
    path = Path(path)
    if (path.name != name or not path.is_absolute() or os.pathsep in str(path)
            or path.is_relative_to(root) or path.parent.resolve().is_relative_to(root)
            or path.resolve(strict=True).is_relative_to(root)):
        raise PermissionError
    st = path.stat()
    if (not stat.S_ISREG(st.st_mode) or st.st_uid not in (0, os.getuid())
            or st.st_mode & 0o022 or not os.access(path, os.X_OK)):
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
    atomic_bytes(path, raw)


def atomic_bytes(path, raw, *, replace=True):
    if len(raw) > 65536:
        raise ValueError
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".zp-")
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(raw)
            out.flush()
            os.fsync(out.fileno())
        if replace:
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


def subject_hash(policy):
    subject = policy["subject"]
    if not isinstance(subject, str) or not subject.strip():
        raise ValueError
    return digest(subject)


class Binding:
    """Validate the same checkout and policy for read-only diagnostics and hooks."""
    def __init__(self, cwd, policy):
        # The host event names the session directory; the hook process may run elsewhere.
        self.cwd = Path(cwd)
        if (
            not self.cwd.is_absolute()
            or self.cwd.resolve(strict=True) != self.cwd
            or not self.cwd.is_dir()
        ):
            raise PermissionError
        self.repo, git_dir = repository(self.cwd)
        self.root = self.repo or self.cwd
        # Version 1's implicit personal records can live on a shared server.
        # Version 2 explicitly binds a manual checkout to an account mode.
        version = policy["version"]
        if type(version) is not int or version not in (1, 2) or "memory_scope" in policy:
            raise ValueError
        self.policy_version = version
        from checkout import primary_of, registration
        self.primary = primary_of(self.repo, git_dir)
        entry = registration(policy, self.root, self.primary)
        self.enabled = eligible(self.repo, git_dir, entry)
        # A linked worktree without its own entry follows its main checkout, including local approvals.
        self.inherited = self.enabled and str(self.root) not in policy["repositories"]
        if not self.enabled:
            return
        self.label = title(entry["label"])
        self.codex = entry.get("title_cli")
        self.title_mode = entry.get("title_mode", "replace")
        self.project = entry["project"]
        self.mode = entry["mode"]
        self.device = entry["device"]
        self.url = entry["url"]
        self.bridge = entry.get("bridge")
        self.policy = entry.get("memory_policy")
        self.auto = entry.get("automatic_sessions", False)
        if type(self.auto) is not bool or self.mode not in ("read", "write") or self.title_mode not in ("replace", "preserve"):
            raise ValueError
        if version == 1:
            if "memory_scope" in entry:
                raise ValueError
            self.memory_scope = "personal"
        else:
            self.memory_scope = entry["memory_scope"]
            if self.memory_scope not in MANUAL_SCOPES or self.auto:
                raise ValueError
        self.requires_mode = version == 2 and self.memory_scope != "local"
        if not NAME.fullmatch(self.project) or not NAME.fullmatch(self.device):
            raise ValueError
        if not isinstance(self.url, str) or not self.url or bool(self.bridge) != bool(self.policy):
            raise ValueError
        if self.codex and (not isinstance(self.codex, str) or Path(self.codex).name != "codex"
                           or not Path(self.codex).is_absolute()
                           or Path(self.codex).resolve().is_relative_to(self.root)):
            raise PermissionError
        # A different bridge subject at the same policy path gets its own bucket.
        binding = [str(self.root), self.project, self.device, self.mode, self.url,
                   self.auto, self.bridge, self.policy]
        if self.bridge:
            if Path(self.policy).resolve().is_relative_to(self.root):
                raise PermissionError
            self.subject_hash = subject_hash(read_json(Path(self.policy)))
            binding.append(self.subject_hash)
        if "worktree_of" in entry:
            binding.append(entry["worktree_of"])
        # Keep the checkout and session stable across manual policy changes.
        # Invalidate old permissions and proof on load.
        self.scope = digest(json.dumps(binding))[:32]


class Context(Binding):
    def __init__(self, event, resolved=None):
        self.sid = event["session_id"]
        if not ID.fullmatch(self.sid):
            raise ValueError
        from checkout import device_policy
        policy = device_policy()
        self.account_entry = None
        self.repository_binding = None
        if resolved:
            root, entry, binding, expected = resolved
            if policy != expected or str(root) in policy["repositories"]:
                raise PermissionError
            self.account_entry = entry
            self.repository_binding = binding
            policy["repositories"][str(root)] = entry
        super().__init__(event["cwd"], policy)
        if resolved:
            if not self.enabled or self.root != root:
                raise PermissionError
            self.scope = digest(self.scope + binding)[:32]
        if not self.enabled:
            return
        base = Path(os.environ["PLUGIN_DATA"])
        if not base.is_absolute() or base.resolve() != base:
            raise PermissionError
        base.mkdir(mode=0o700, parents=True, exist_ok=True)
        st = base.stat()
        if st.st_uid != os.getuid() or st.st_mode & 0o022:
            raise PermissionError
        self.bucket = private_dir(base / "sessions") / self.scope
        self.directory = self.bucket / self.sid
        private_dir(self.bucket)
        private_dir(self.directory)
        self.path = self.directory / "state.json"

    def load(self):
        if self.path.exists():
            d = read_json(self.path)
            if d["version"] != 1 or d["session"] != self.sid or d["scope"] != self.scope:
                raise ValueError
            previous = d.get("memory_scope", "personal")
            # Pre-beta.5 checkpoints used "personal" only with a v1 policy.
            version = d.get("policy_version", 1 if previous == "personal" else 2)
            if type(version) is not int or version not in (1, 2):
                raise ValueError
            if previous != self.memory_scope or version != self.policy_version:
                if (previous not in ("personal", "shared", "local") or d.get("pending_save")
                        or d["memory"].get("written") or d["memory"].get("start_pending")):
                    raise PermissionError
                # Never turn an unconsumed receipt into a different kind of
                # proof. Preserve open session identity, title and local work.
                d["memory"] = {k: v for k, v in d["memory"].items()
                               if k in ("id", "request", "closed")}
                d["memory"]["health"] = "manual"
                d["checks"].pop("memory", None)
                d.pop("selected_close", None)
                d.pop("review_stamp", None)
                d["memory_scope"] = self.memory_scope
            d["policy_version"] = self.policy_version
            return d
        return {
            "version": 1,
            "policy_version": self.policy_version,
            "memory_scope": self.memory_scope,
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
