"""Rename only the root thread identified by a real hook. Never infer ownership of names."""

import json
import os
from pathlib import Path
import socket
import subprocess
import time
from state import HOME, CODEX, ENV, digest, trusted_executable
from checkpoint import title
from transport import Unix, Stdio, RPCError

ERRORS = (OSError, ValueError, KeyError, TypeError, IndexError, subprocess.SubprocessError, RPCError)


REFUSED = ("The title_cli executable is missing, owned by another user or writable by group or others. "
           "Reinstall Codex with umask 022 or choose a trusted executable.")


def connect(mode, left, executable):
    # npm's Codex entry point uses /usr/bin/env node. Homebrew and CI
    # install node beside the CLI rather than in /usr/bin.
    env = dict(ENV, PATH=ENV["PATH"] + os.pathsep + str(executable.parent))
    if mode == "daemon":
        r = subprocess.run(
            [executable, "app-server", "daemon", "version"],
            cwd=HOME,
            env=env,
            timeout=min(left(), 1.3),
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
            check=True,
        )
        socket_path = Path(json.loads(r.stdout)["socketPath"])
        if socket_path.parent != CODEX / "app-server-control":
            raise RPCError
        return Unix(socket_path, left())
    return Stdio([executable, "app-server", "--stdio"], left(), cwd=HOME, env=env)


def current(client, ctx):
    thread = client.call("thread/read", threadId=ctx.sid, includeTurns=False)["thread"]
    if (
        thread.get("id") != ctx.sid
        or thread.get("sessionId") != ctx.sid
        or thread.get("parentThreadId") is not None
        or thread.get("ephemeral") is not False
        or Path(thread["cwd"]).resolve() != getattr(ctx, "outside", ctx.cwd)
        or "name" not in thread
    ):
        raise RPCError
    name = thread["name"]
    if name is not None and not isinstance(name, str):
        raise RPCError
    return name


def manage(ctx, d, requested, pivot=False):
    t = d["title"]
    if t.get("status") == "protected":
        return "protected"
    wanted = f"[{ctx.label}] {title(requested)}"
    try:
        executable = trusted_executable(ctx.codex, ctx.root, "codex")
    except ERRORS:
        t.update(status="manual", refused=True)
        return "manual"
    t.pop("refused", None)
    deadline = time.monotonic() + 3.3

    def left():
        delta = deadline - time.monotonic()
        if delta < 0.1:
            raise TimeoutError
        return delta

    sent = False
    modes = ("daemon", "stdio") if hasattr(socket, "SO_PEERCRED") else ("stdio",)
    for mode in modes:
        try:
            with connect(mode, left, executable) as client:
                info = client.initialize()
                if info.get("codexHome") != str(CODEX):
                    raise RPCError
                old = current(client, ctx)
                if (t.get("owned") and digest(old or "") != t["owned"]) or (
                    not t.get("owned") and old
                ):
                    t.clear()
                    t["status"] = "protected"
                    return "protected"
                if t.get("owned") and not pivot and t["owned"] != digest(wanted):
                    # The skill must explicitly identify a change of primary purpose.
                    t["status"] = "managed"
                    return "managed"
                if old == wanted and t.get("owned") == digest(wanted):
                    t["status"] = "managed"
                    return "managed"
                # No compare-and-swap. Narrow the race and fail closed on change.
                if current(client, ctx) != old:
                    t.clear()
                    t["status"] = "protected"
                    return "protected"
                sent = True
                client.call("thread/name/set", threadId=ctx.sid, name=wanted)
                if current(client, ctx) != wanted:
                    raise RPCError
                t.clear()
                t.update(status="managed", owned=digest(wanted), via=mode)
                return "managed"
        except (AttributeError, *ERRORS):
            if sent:
                break
    t["status"] = "manual"
    return "manual"


# Only fixed vocabulary and an explicit issue/PR number may leave the prompt.
# Anything more specific is supplied as a reviewed, short title in the skill checkpoint.
DOMAINS = (
    (r"메모리|memory", "Memory"),
    (r"인증|로그인|authentication|oauth", "Auth"),
    (r"문서|documentation", "Docs"),
    (r"테스트|tests?", "Tests"),
    (r"버그|오류|bug|error", "Bug"),
    (r"코드|code", "Code"),
    (r"세션|session", "Session"),
    (r"플러그인|plugin", "Plugin"),
    (r"API", "API"),
    (r"MCP", "MCP"),
    (r"CLI", "CLI"),
)
VERBS = (
    (r"코드\s*리뷰|리뷰|\breview\b", "코드 리뷰"),
    (r"리팩터링|\brefactor\b", "리팩터링"),
    (r"오류\s*수정|버그\s*수정|고쳐|고치|\bfix\b", "오류 수정"),
    (r"전환|\bmigrate\b", "전환"),
    (r"구축|구성해|\bset up\b", "구축"),
    (r"구현|개발해|\bimplement\b", "구현"),
    (r"추가|\badd\b", "추가"),
    (r"개선|최적화|\bimprove\b|\boptimi[sz]e\b", "개선"),
    (r"수정|패치|\bpatch\b|\bupdate\b", "수정"),
    (r"검증|점검|\bverify\b|\btest\b", "검증"),
    (r"분석|디버깅|\bdebug\b", "분석"),
)


def intent(text):
    """Conservative intent for UserPromptSubmit before a client chooses its own title."""
    import re

    if not isinstance(text, str):
        return None
    prefix = text[:480].strip()
    head = " ".join(prefix.split())
    if not head or re.search(
        r"^(?:/|안녕|고마워|감사|thanks|hello)|(?:직접|수동|기존|채팅|대화)\s*제목.{0,10}(?:지정|유지|바꾸|정해)|"
        r"제목.{0,12}(?:로 해|라고 해|유지해)|/rename|(?:설명해|설명\s*부탁)|무엇|알려|뜻|어떻게|질문|"
        r"(?:제목|수정|변경|구현|실행|작업)(?:\s*(?:은|는|을|를|도))?\s*하지\s*마|도와줄 수|"
        r"^(?:please\s+)?(?:what|why|explain|how|can I|don['’]t|do not)\b|"
        r"\b(?:don['’]t|do not)\s+rename\b|\?\s*$",
        head,
        re.I,
    ):
        return None
    # Stop at the opening request. Later examples and unrelated constraints are not the task.
    line = prefix.splitlines()[0][:165]
    # Quoted work in a prompt-writing request is not a development command.
    if re.search(
        r"^\$prompt-optimizer\b|"
        r"^(?:please )?(?:rewrite|optimi[sz]e|improve|refine|draft|write) "
        r"(?:(?:this|the|my|a|the following) )?prompt(?:\s*[:：\"'“‘]| (?:for|to|only|so)\b|$)|"
        r"(?:^(?:(?:이|아래|다음) )?프롬프트를?|프롬프트(?:만|로)|(?:하는|라는) 프롬프트를?)"
        r" *(?:(?:최적화|개선|작성|정리)해|다듬어|만들어)",
        " ".join(line.split()),
        re.I,
    ):
        return None
    if not re.search(
        r"(?:해|해주세요|바랍니다|진행|하라|한다|하자|합니다|하세요|줘|부탁|만들|고쳐|^\s*(?:please )?(?:add|fix|review|refactor|implement|test|verify|migrate|update|patch|debug|improve|optimi[sz]e|set up)\b|(?:구축|검증|수정|리뷰|전환|구현|개선|리팩터링|분석|추가)\s*$)",
        line,
        re.I,
    ):
        return None
    action = next((v for pattern, v in VERBS if re.search(pattern, line, re.I)), None)
    if not action:
        return None
    ids = set(
        re.findall(
            r"(?i)(?:\bPR|이슈|\bissue|pull request|풀 리퀘스트)\s*#?\s*([1-9]\d{0,6})(?!\d)|(?<!\w)#([1-9]\d{0,6})(?!\d)",
            line,
        )
    )
    numbers = {a or b for a, b in ids}
    issue = ("#" + next(iter(numbers)) + " ") if len(numbers) == 1 else ""
    domain = next((v for pattern, v in DOMAINS if re.search(pattern, line, re.I)), None)
    if not domain and not issue:
        # A refactor or explicit implementation request need not name a
        # domain. Keep the title generic and never include the user's text.
        if action in ("리팩터링", "구현"):
            return action
        return None
    if not domain or action.startswith(domain + " ") or (issue and action == "코드 리뷰"):
        return issue + action
    return issue + domain + " " + action
