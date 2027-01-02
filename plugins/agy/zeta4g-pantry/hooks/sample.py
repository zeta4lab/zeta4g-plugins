"""One explicitly selected source in the current registered turn. No hook, queue or generator."""
import json
import os
from pathlib import Path
import re
import stat
import sys

import checkout
import discovery
import memory
from state import AGENT, ROOT_ENV, SESSION_ENV, Context, digest, repository
from wire import LIMIT, Retry, body, check
import work


def authorize(turn, request):
    """Reuse the host's current registration and paired personal access brief."""
    sid = os.environ[SESSION_ENV]
    check(os.environ.get(ROOT_ENV, sid) == sid and os.environ.get("ZETA4G_PANTRY_CHILD") != "1")
    cwd = Path.cwd()
    root, gitdir = repository(cwd)
    policy = checkout.device_policy()
    check(root and str(root) not in policy["repositories"])
    row, info, effective = checkout.observed(root, gitdir, policy, sid, cwd=cwd)
    check(row["phase"] == "active" and row["binding"] == request["repository_binding"]
          and row["project"] == request["project"])
    profile = checkout.profile(effective)
    resolved = discovery.entry(root, policy, profile, info, row)
    if AGENT == "agy":
        ctx = Context(dict(cwd=cwd, conversationId=sid), resolved=resolved)
        check(discovery.configured(ctx) == row["connection"])
    else:
        base = Path(row["base"])
        automatic = row.get("automatic", False)
        discovery.check_runtime(profile, base, automatic, cwd=cwd)
        check(discovery.repository_connection(root, automatic) == profile["connection"])
        event = dict(cwd=cwd, session_id=sid)
        if discovery.PRIMARY:
            os.environ["PLUGIN_DATA"] = str(base)
            ctx = Context(event, resolved=resolved)
        else:
            ctx = Context(event, base, resolved=resolved)
    check(work.allowed(ctx) and not work.subject(ctx))
    d = ctx.load()
    access = d["memory"]
    check(d["active"] and not d.get("local") and not d.get("no_save") and not d.get("pending_save")
          and d["turn"] == row["turn"] and d["work"]["turn"] == turn
          and d["repository_binding"] == row["binding"] and d["repository"] == row["repository"]
          and access["server_mode"] == "personal" and access["access"] and access["project_write"]
          and access["work_policy"] and memory.connection_ready(ctx, d))
    from sender import Cli
    cli = Cli.current(ctx)
    check(work.policy(ctx, cli("brief", body(dict(repository_binding=ctx.repository_binding))), agent="cli"))
    return ctx, cli


def valid(value, limit):
    return isinstance(value, str) and value.strip() and "\0" not in value and len(value) <= limit


def selector(request, action):
    check(action in ("check", "save", "reject"))
    args = dict(project=request["project"], repository_binding=request["repository_binding"])
    if "memory_id" in request:
        check(valid(request["memory_id"], 128))
        args["memory_id"] = request["memory_id"]
    else:
        name = request["document_path"]
        check(valid(name, 512) and not re.search(r"[\\:\x00-\x1f\x7f-\x9f]", name)
              and all(part not in ("", ".", "..", ".git") for part in name.split("/"))
              and work.HEX.fullmatch(request["source_hash"]))
        args.update(document_path=name, source_hash=request["source_hash"])
    fields = set(args)
    if action != "check":
        fields.update(("id", "source_hash"))
    if action == "save":
        fields.update(("generator", "revision", "question", "answer"))
        model = request["generator"]
        check(valid(model, 128) and model.isprintable() and model.strip().lower() not in ("unknown", "n/a", AGENT))
        check(valid(request["question"], 2048) and valid(request["answer"], 16384))
    check(set(request) == fields)
    return dict(args, agent=AGENT)


def document(root, name):
    """Pin each path component, including the final regular file, without following links."""
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    fd = os.open(root, flags | os.O_DIRECTORY)
    try:
        device = os.fstat(fd).st_dev
        *parents, leaf = name.split("/")
        for part in parents:
            child = os.open(part, flags | os.O_DIRECTORY, dir_fd=fd)
            os.close(fd)
            fd = child
            check(os.fstat(fd).st_dev == device)
            try:
                os.stat(".git", dir_fd=fd, follow_symlinks=False)
            except FileNotFoundError:
                continue
            raise PermissionError  # A nested checkout belongs to a different registration.
        meta = os.stat(leaf, dir_fd=fd, follow_symlinks=False)
        check(stat.S_ISREG(meta.st_mode) and meta.st_dev == device and meta.st_nlink == 1
              and 0 < meta.st_size <= LIMIT)
        with os.fdopen(os.open(leaf, flags, dir_fd=fd), "rb") as stream:
            check(os.path.samestat(meta, os.fstat(stream.fileno())))
            raw = stream.read(LIMIT + 1)
            check(len(raw) == meta.st_size and os.path.samestat(meta, os.stat(leaf, dir_fd=fd, follow_symlinks=False)))
            return raw.decode("utf-8")
    finally:
        os.close(fd)


def call(cli, args, data):
    result = cli.run(args, body(data))
    check(result.returncode == 0)
    return json.loads(result.stdout)


def inspect(cli, args):
    ref = call(cli, ["sample", "check"], args)
    if ref == {"status": "rejected"}:
        return ref
    check(ref["status"] in ("missing", "active", "stale") and valid(ref["id"], 128)
          and work.HEX.fullmatch(ref["source_hash"])
          and ref["source_hash"] == args.get("source_hash", ref["source_hash"]))
    missing = ref["status"] == "missing"
    check(set(ref) == {"status", "id", "source_hash"} | ({"revision"} if missing else set())
          and (not missing or work.HEX.fullmatch(ref["revision"])))
    return ref


def mask(cli, command, fields):
    result = call(cli, command, dict(sample=fields)) if command else fields
    check(isinstance(result, list) and len(result) == len(fields))
    return result


def read(ctx, cli, args, ref, command):
    if "document_path" in args:
        content = document(ctx.root, args["document_path"])
    else:
        query = dict(project=ctx.project, repository_binding=ctx.repository_binding, ids=[args["memory_id"]])
        item, = call(cli, ["get", "--stdin"], query)["items"]
        row = item["memory"]
        check(row["project"] == ctx.project and row["id"] == args["memory_id"]
              and row["scope"] == "personal" and row["status"] == "active"
              and row["type"] in ("decision", "discovery", "procedure"))
        content = row["content"]
    check(valid(content, LIMIT) and digest(content) == ref["source_hash"])
    content, = mask(cli, command, [content])
    check(valid(content, LIMIT) and inspect(cli, args) == ref)
    return dict(ref, content=content)


def write(cli, action, args, payload, preview):
    """Only retry identical bytes in this invocation. A later check alone cannot prove our write."""
    packet = body(payload)
    for attempt in range(2):
        try:
            result = cli.run(["sample", action], packet)
        except Retry:
            continue
        if result.returncode == 75:
            continue
        if result.returncode:
            return dict(status="unconfirmed" if attempt else "skipped")
        try:
            expected = "active" if action == "save" else "rejected"
            receipt = json.loads(result.stdout)
            check(receipt == dict(id=payload["id"], status=expected))
            latest = inspect(cli, args)
            if action == "reject":
                check(latest == dict(status="rejected"))
            else:
                check(latest == dict(receipt, source_hash=payload["source_hash"]))
                receipt["preview"] = preview
            return receipt
        except Exception:
            break
    return dict(status="unconfirmed")


def run(action, turn, request):
    args = selector(request, action)
    ctx, cli = authorize(turn, request)
    ref = inspect(cli, args)
    if action == "reject":
        check(ref == dict(status="active", id=request["id"], source_hash=request["source_hash"]))
        return write(cli, action, args, dict(request, agent=AGENT), None)
    if action == "check":
        if ref["status"] != "missing":
            return ref
        return read(ctx, cli, args, ref, cli.mask_command(ctx))
    check(ref["status"] == "missing" and all(request[key] == ref[key] for key in ("source_hash", "id", "revision")))
    question, answer = mask(cli, cli.mask_command(ctx), [request["question"], request["answer"]])
    check(valid(question, 2048) and valid(answer, 16384))
    if "document_path" in args:
        check(digest(document(ctx.root, args["document_path"])) == ref["source_hash"])
    preview = dict(question=question, answer=answer)
    return write(cli, action, args, dict(request, agent=AGENT, device=ctx.device, **preview), preview)


def execute(args):
    try:
        raw = sys.stdin.buffer.read(LIMIT + 1)
        check(len(raw) <= LIMIT)
        result = run(args.action, args.turn, json.loads(raw))
    except Retry as exc:
        reason = str(exc)
        known = {"cli_missing", "unsupported", "signed_out", "identity", "permission", "offline", "masking"}
        result = dict(status="skipped", reason=reason if reason in known else "unavailable")
    except (Exception, SystemExit):
        result = dict(status="skipped")
    print(work.encode(result))


def arguments(commands):
    cmd = commands.add_parser("sample", allow_abbrev=False, help="Check one source, save or reject its Q&A.")
    cmd.add_argument("action", choices=("check", "save", "reject"))
    cmd.add_argument("turn")
    cmd.set_defaults(run=execute)
