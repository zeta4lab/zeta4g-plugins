"""Verify one clone against GitHub using the user's trusted CLI outside the checkout."""
import json
import os
from pathlib import Path
import shlex
import stat
import sys
import subprocess

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import checkout
from checkout import OID, require
from state import HOME, digest, git


QUERY = ("query($owner:String!,$name:String!){repository(owner:$owner,name:$name){"
         "databaseId nameWithOwner isFork isArchived isDisabled "
         "owner{... on User{databaseId} ... on Organization{databaseId}} "
         "defaultBranchRef{name target{... on Commit{history(first:100){nodes{oid}}}}}}}")


def executable(path, roots):
    exe = Path(path)
    real = exe.resolve(strict=True)
    require(exe.is_absolute() and exe.name == "gh" and os.access(exe, os.X_OK)
            and ".." not in exe.parts and str(exe) == path)
    for item in (exe, real):
        require(not any(item.is_relative_to(folder) or item.parent.resolve().is_relative_to(folder)
                        for folder in roots))
    meta = real.stat()
    require(meta.st_uid in (0, os.getuid()) and stat.S_ISREG(meta.st_mode) and not meta.st_mode & 0o022)
    return exe


def verify(root, gitdir, policy, *, registering=False, cwd=None):
    info = checkout.inspect(root, gitdir, policy, registering=registering, cwd=cwd)
    profile = checkout.profile(policy)
    exe = executable(profile["gh"], profile["roots"])
    # Never send a branch, local SHA or path. Do not inherit project tokens,
    # environment-selected hosts, proxies, Git helpers, aliases or config dirs.
    env = dict(HOME=str(HOME), PATH="/usr/bin:/bin", GH_PROMPT_DISABLED="1",
               GH_NO_UPDATE_NOTIFIER="1", GH_NO_EXTENSION_UPDATE_NOTIFIER="1", LANG="C.UTF-8")
    try:
        reply = subprocess.run(
            [str(exe), "api", "--hostname", "github.com", "graphql", "-f", "query=" + QUERY,
             "-f", "owner=" + info["owner"], "-f", "name=" + info["name"]],
            env=env, cwd=HOME, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, check=True, timeout=4).stdout
    except subprocess.SubprocessError:
        raise PermissionError from None
    require(len(reply) <= 16384)
    answer = json.loads(reply)
    item = answer["data"]["repository"]
    require(not answer.get("errors") and item["nameWithOwner"].lower() == info["owner"] + "/" + info["name"]
            and all(item[k] is False for k in ("isArchived", "isDisabled", "isFork")))
    owner, repo = item["owner"]["databaseId"], item["databaseId"]
    require(all(type(i) is int and 0 < i < 2**64 for i in (owner, repo)))
    # Find a common recent commit without networking via Git or trusting a local tracking ref.
    commits = [node["oid"] for node in item["defaultBranchRef"]["target"]["history"]["nodes"]]
    require(1 <= len(commits) <= 100 and all(OID.fullmatch(oid) for oid in commits))
    history = set(git(root, "--no-replace-objects", "rev-list", "--max-count=4096", "HEAD").decode().splitlines())
    anchor = next((oid for oid in commits if oid in history), None)
    require(anchor and checkout.inspect(root, gitdir, policy, registering=registering, cwd=cwd) == info)
    return dict(local=info["local"], repository=digest(f"github.com:{owner}:{repo}"), anchor=anchor), owner, repo


def prepare(row, root, gitdir, policy, *, cwd):
    """Only the explicit command may contact the provider. No grant until it succeeds."""
    info = checkout.inspect(root, gitdir, policy, cwd=cwd)
    row.update(phase="identify", local=info["local"])
    return ("Check this checkout once with python3 -I -B " + shlex.quote(str(Path(__file__).resolve())) +
            " from the current folder if GitHub access is authorized. Wait for a verified repository "
            "before calling pantry_repository. Otherwise keep working locally.")


def identify():
    import workspaces
    from state import AGENT, ROOT_ENV, SESSION_ENV, atomic, lock, read_json, repository
    sid = os.environ[SESSION_ENV]
    require(os.environ.get(ROOT_ENV, sid) == sid and os.environ.get("ZETA4G_PANTRY_CHILD") != "1")
    cwd = Path.cwd()
    root, gitdir = repository(cwd)
    require(root and gitdir)
    path = checkout.record_path(root, sid)
    row = read_json(path)
    require(row.get("phase") == "identify" and row["session"] == sid and row["agent"] == AGENT)
    policy = checkout.device_policy()
    effective = workspaces.effective(root, gitdir, policy, row, cwd=cwd)
    require(checkout.inspect(root, gitdir, effective, cwd=cwd)["local"] == row["local"])
    proof, _, _ = verify(root, gitdir, effective, cwd=cwd)
    with lock(path.parent):
        require(read_json(path) == row and proof["local"] == row["local"] and policy == checkout.device_policy())
        row.update(proof, phase="ready")
        atomic(path, row)
    fields = "repository=" + row["repository"]
    if row.get("automatic"):
        fields += " workspace=" + row["workspace"]
    print("Verified checkout. Check the global path gate if installed. Use native my-zeta4g "
          "pantry_repository once with " + fields + ". Wait for the paired hook before any memory "
          "call. Follow a paired folder or project creation request if supplied. On failure keep work local.")


if __name__ == "__main__":
    try:
        identify()
    except Exception:
        sys.exit("Could not verify this checkout. Keep work local.")
