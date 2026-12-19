#!/usr/bin/python3
"""Validate an explicit, already de-identified checkpoint. No filesystem or network writes."""

import hashlib
import json
import os
import re
import sys
import unicodedata

MARK = "Z4CHECK1 "
STAGES = ("begin", "pivot", "progress", "finish", "blocked", "protect", "chat",
          "status", "close", "cancel-save")
MEM_ID = re.compile(r"mem-[0-9a-f]{32}")
SESSION = re.compile(r"ses-[0-9a-f]{32}")
BAD = re.compile(
    r"(?i)(?:@|://|~[/\\]|/home/|/Users/|[A-Z]:\\|\.\.[/\\]|\b(?:bearer|cookie|authorization|password|passwd|access[_ -]?key|private[_ -]?key|secret|api[_ -]?key|refresh[_ -]?token|access[_ -]?token)\b\s*[:= ]|"
    r"(?:암호|비밀번호|비밀키|인증키|토큰|주민번호|연락처|이메일|전화번호|성명)\s*[:=]|(?:sk-|gh[pousr]_|github_pat_|AKIA|ASIA|xox[bpar]-|eyJ)[\w.-]{7,}|"
    r"[a-z0-9_+=-]{32,}|\b(?:\d{1,3}\.){3}\d{1,3}\b|(?:\d[ .()\-]?){9,}|-----BEGIN|\b(?:token|pwd|key|auth)\s*[:=]|"
    r"(?:^|/)(?:\.env(?:\.|$)|\.ssh/|\.aws/|id_(?:rsa|ed25519)|credentials|auth\.json)|\.(?:pem|key|p12|pfx|kdbx)(?:$|\s))"
)
KEYS = {
    "goal": 220,
    "plan": 250,
    "decisions": 320,
    "progress": 300,
    "tests": 300,
    "issues": 240,
    "next": 240,
    "handoff": 270,
    "why": 160,
    "reason": 160,
}


def clean(value, limit):
    if not isinstance(value, str) or value != value.strip() or not 1 <= len(value) <= limit:
        raise ValueError
    if BAD.search(value) or any(unicodedata.category(c)[0] == "C" for c in value):
        raise ValueError
    return value


def title(value):
    clean(value, 54)
    if (
        not re.fullmatch(r"[가-힣A-Za-z0-9 +#_.()·-]+", value)
        or re.search(
            r"\d{8}|[0-9a-fA-F]{12}|[A-Za-z0-9_-]{25}|\b(?:password|passwd|bearer|credentials?|token|secret|api[ _-]?key|ssh[ _-]?key)\b|(?:성명|전화번호|이메일|비밀번호|인증정보|주민번호)",
            value,
            re.I,
        )
        or not re.search("[가-힣A-Za-z]", value)
    ):
        raise ValueError
    return value


def file_name(value):
    clean(value, 130)
    if (
        value.startswith("/")
        or any(p in {"", ".", ".."} for p in value.split("/"))
        or not re.fullmatch(r"[0-9A-Za-z가-힣._+/ -]+", value)
    ):
        raise ValueError
    return value


def validate(d):
    if not isinstance(d, dict) or d.get("stage") not in STAGES:
        raise ValueError
    stage = d["stage"]
    if stage == "close":
        if set(d) != {"stage", "session_id"} or not SESSION.fullmatch(d["session_id"]):
            raise ValueError
        return d
    if stage == "cancel-save" and set(d) != {"stage", "why"}:
        raise ValueError
    if set(d) - (
        set(KEYS) | {"stage", "title", "files", "verification", "reviewed", "memory", "met"}
    ):
        raise ValueError
    for k in set(d) & KEYS.keys():
        clean(d[k], KEYS[k])
    if "files" in d:
        if not isinstance(d["files"], list) or len(d["files"]) > 20:
            raise ValueError
        for file in d["files"]:
            file_name(file)
    if stage in ("begin", "pivot"):
        if not all(k in d for k in ("goal", "title", "plan")):
            raise ValueError
        title(d["title"])
    elif "title" in d:
        raise ValueError
    if stage == "progress" and "progress" not in d:
        raise ValueError
    if stage in ("chat", "protect", "status") and len(d) != 1:
        raise ValueError
    if stage == "blocked" and not all(k in d for k in ("reason", "next", "handoff")):
        raise ValueError
    if "verification" in d and d["verification"] not in (
        "passed",
        "not-required",
        "failed",
        "pending",
        "blocked",
    ):
        raise ValueError
    if any(type(d[k]) is not bool for k in ("reviewed", "met") if k in d):
        raise ValueError
    if "memory" in d:
        value = d["memory"]
        if value not in ("unchanged", "offline", "local") and not MEM_ID.fullmatch(value):
            raise ValueError
        if value in ("unchanged", "offline") and not d.get("why"):
            raise ValueError
    if stage == "finish" and not all(
        k in d
        for k in (
            "progress",
            "tests",
            "verification",
            "reviewed",
            "met",
            "issues",
            "next",
            "handoff",
            "memory",
        )
    ):
        raise ValueError
    return d


def stamp(data, sid):
    canonical = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return MARK + hashlib.sha256((sid + "\n" + canonical).encode()).hexdigest()


def main():
    try:
        if len(sys.argv) != 2 or len(sys.argv[1]) > 6400:
            raise ValueError
        data = validate(json.loads(sys.argv[1]))
    except (TypeError, ValueError, RecursionError):
        sys.exit(
            "Invalid or sensitive checkpoint. See the handoff skill. No data sent."
        )
    sid = os.environ.get("CODEX_THREAD_ID", "")
    if not sid or os.environ.get("CODEX_SESSION_ID", sid) != sid:
        sys.exit("Root Codex thread required. No checkpoint emitted.")
    print(stamp(data, sid))


if __name__ == "__main__":
    main()
