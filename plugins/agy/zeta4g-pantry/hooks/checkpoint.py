#!/usr/bin/python3
"""Validate an explicit, already de-identified checkpoint and apply optional host title updates."""

import hashlib
import json
import os
from pathlib import Path
import re
import sys
import unicodedata

MARK = "Z4CHECK1 "
TITLE_MARK = "Z4TITLE1 "
STAGES = ("begin", "pivot", "progress", "finish", "blocked", "protect", "rename", "title", "chat",
          "status", "close", "cancel-save", "project")
START_HINT = "Both begin and pivot require title, goal and plan, even with a protected title."
MAX_ARGUMENT = 6400
MAX_TITLE = 54
MEM_ID = re.compile(r"mem-[0-9a-f]{32}")
SESSION = re.compile(r"ses-[0-9a-f]{32}")
# Named groups only tell the author which kind of rule matched.
BAD = re.compile(
    r"(?i)(?:(?P<address>@|://)|(?P<path>~[/\\]|/home/|/Users/|[A-Z]:\\|\.\.[/\\])|"
    r"(?P<label>\b(?:bearer|cookie|authorization|password|passwd|access[_ -]?key|private[_ -]?key|secret|api[_ -]?key|refresh[_ -]?token|access[_ -]?token)\b\s*[:=]|"
    r"\bbearer\s+(?:(?=[A-Za-z0-9._~+/=-]*\d)[A-Za-z0-9._~+/=-]{6,}|[A-Za-z0-9._~+/=-]{16,})|"
    r"(?:암호|비밀번호|비밀키|인증키|토큰|주민번호|연락처|이메일|전화번호|성명)\s*[:=]|\b(?:token|pwd|key|auth)\s*[:=])|"
    r"(?P<credential>(?:(?<![a-z])sk-|gh[pousr]_|github_pat_|(?-i:AKIA|ASIA|eyJ)|xox[bpar]-)[\w.-]{7,}|-----BEGIN)|"
    r"(?P<identifier>[a-z0-9_+=-]{32,})|(?P<network>\b(?:\d{1,3}\.){3}\d{1,3}\b)|(?P<number>(?:\d[ .()\-]?){9,})|"
    r"(?P<keyfile>(?:^|/)(?:\.env(?:\.|$)|\.ssh/|\.aws/|id_(?:rsa|ed25519)|credentials(?:$|[./\s])|auth\.json)|\.(?:pem|key|p12|pfx|kdbx)(?:$|\s)))"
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


class CheckpointError(ValueError):
    """Safe to display. Include only fixed guidance and known schema field names."""


class TextError(ValueError):
    """Name the kind of rule that failed. Never include the text."""

    def __init__(self, rule):
        super().__init__()
        self.rule = rule


def clean(value, limit):
    if not isinstance(value, str):
        raise TextError("format")
    if not 1 <= len(value) <= limit:
        raise TextError("length")
    if value != value.strip():
        raise TextError("format")
    if found := BAD.search(value) or BAD.search(unicodedata.normalize("NFKC", value)):
        raise TextError(found.lastgroup)
    if any(unicodedata.category(c)[0] == "C" for c in value):
        raise TextError("control")
    return value


def title(value):
    clean(value, MAX_TITLE)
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


def reference_labels():
    # The isolated helper runs as a script. Import only the packaged validator
    # when a checkpoint actually supplies file or artifact labels.
    if __name__ == "__main__":
        from pathlib import Path
        sys.path.insert(0, str(Path(__file__).resolve().parent))
    import references
    return references


def validate_record(record):
    """A dedicated, short summary, never an implicit export of checkpoint fields."""
    fields = {"type", "title", "content"}
    if (not isinstance(record, dict) or set(record) not in (fields, fields | {"refs"})
            or "refs" in record and not reference_labels().valid(record["refs"])
            or record["type"] not in ("decision", "bugfix", "discovery", "procedure", "episode")):
        raise CheckpointError("Use one typed personal summary with a title and content.")
    try:
        title(record["title"])
        clean(record["content"], 270)
        for raw in (record["title"], record["content"]):
            value = unicodedata.normalize("NFKC", raw)
            clean(value, 270)
            if (not re.search(r"[A-Za-z가-힣]", value)
                    or re.search(r"(?i)[/\\<>{}\x60|$=@]|\b(?:bearer|password|passwd|credential|secret|"
                                 r"token|cookie|authorization|private[ _-]?key|api[ _-]?key|email|phone|"
                                 r"transcript|prompt)\b|암호|비밀|인증키|비밀번호|토큰|개인정보|주민번호|"
                                 r"연락처|이메일|전화번호|성명|프롬프트|대화 원문|원문 로그|"
                                 r"(?:\d[\W_]*){8}|[a-z0-9_-]{24,}|\b[a-z0-9-]+\.(?:com|org|net|io|kr)\b", value)):
                raise ValueError
    except (ValueError, TypeError):
        raise CheckpointError("Review the personal summary privately. Omit identifiers, code and sensitive text.")


def validate(d):
    if not isinstance(d, dict) or d.get("stage") not in STAGES:
        raise CheckpointError("Use a supported checkpoint stage.")
    stage = d["stage"]
    if stage == "close":
        if (set(d) != {"stage", "session_id"} or not isinstance(d["session_id"], str)
                or not SESSION.fullmatch(d["session_id"])):
            raise CheckpointError("close requires only stage and a valid session_id.")
        return d
    if stage == "project":
        if (set(d) != {"stage", "project"} or not isinstance(d["project"], str)
                or not re.fullmatch("[a-z][a-z0-9_-]{0,48}", d["project"])):
            raise CheckpointError("project requires only stage and a registered project name.")
        return d
    if stage in ("rename", "title"):
        if set(d) != {"stage", "title"}:
            raise CheckpointError(f"{stage} requires only stage and title.")
        try:
            title(d["title"])
        except ValueError:
            raise CheckpointError(
                f"Use a safe title of 1 to {MAX_TITLE} characters with Korean or English letters (letters, digits, spaces, and +#_.()·- only)."
            ) from None
        return d
    if stage == "cancel-save" and set(d) != {"stage", "why"}:
        raise CheckpointError("cancel-save requires only stage and why.")
    if d.get("memory") == "auto":
        if (stage != "finish" or d.get("met") is not True or d.get("reviewed") is not True
                or d.get("verification") != "passed"):
            raise CheckpointError("Automatic storage requires a reviewed, verified finish.")
        validate_record(d.get("record"))
    elif "record" in d:
        raise CheckpointError("Use record only on an automatic finish.")
    if set(d) - (
        set(KEYS) | {"stage", "title", "files", "verification", "reviewed", "memory", "met", "record"}
    ):
        raise CheckpointError("Remove unsupported fields.")
    for k, limit in KEYS.items():
        if k in d:
            try:
                clean(d[k], limit)
            except ValueError:
                raise CheckpointError(
                    f"Check {k}. Use a trimmed, de-identified summary of 1 to {limit} characters."
                ) from None
    if "files" in d:
        if not isinstance(d["files"], list) or len(d["files"]) > 20:
            raise CheckpointError("Use a list of at most 20 files.")
        if not all(reference_labels().path_label(file) for file in d["files"]):
            raise CheckpointError("Check files. Use path labels without parent traversal or secret values.")
    if stage in ("begin", "pivot"):
        missing = [k for k in ("title", "goal", "plan") if k not in d]
        if missing:
            raise CheckpointError("Missing " + ", ".join(missing) + ". " + START_HINT)
        try:
            title(d["title"])
        except ValueError:
            raise CheckpointError(
                f"Use a safe title of 1 to {MAX_TITLE} characters with Korean or English letters (letters, digits, spaces, and +#_.()·- only)."
            ) from None
    elif "title" in d:
        raise CheckpointError("Only begin, pivot, rename and title accept title.")
    if stage == "progress" and "progress" not in d:
        raise CheckpointError("Missing progress summary.")
    if stage in ("chat", "protect", "status") and len(d) != 1:
        raise CheckpointError("Send only stage for chat, protect or status.")
    if stage == "blocked" and not all(k in d for k in ("reason", "next", "handoff")):
        raise CheckpointError("blocked requires reason, next and handoff.")
    if "verification" in d and d["verification"] not in (
        "passed",
        "not-required",
        "failed",
        "pending",
        "blocked",
    ):
        raise CheckpointError("Check the verification value.")
    if any(type(d[k]) is not bool for k in ("reviewed", "met") if k in d):
        raise CheckpointError("Use booleans for reviewed and met.")
    if "memory" in d:
        value = d["memory"]
        if not isinstance(value, str) or (
            value not in ("unchanged", "offline", "local", "auto") and not MEM_ID.fullmatch(value)
        ):
            raise CheckpointError("Check the memory value.")
        if value in ("unchanged", "offline") and not d.get("why"):
            raise CheckpointError("Provide why for unchanged or offline memory.")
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
        raise CheckpointError("Check the required finish fields in the handoff skill.")
    return d


def decode(raw):
    """Apply the same argument limit, parsing and validation in both processes."""
    if len(raw) > MAX_ARGUMENT:
        raise CheckpointError(f"Limit the JSON argument to {MAX_ARGUMENT} characters.")
    try:
        data = json.loads(raw)
    except (ValueError, RecursionError):
        raise CheckpointError("Provide one valid JSON object.") from None
    return validate(data)


def stamp(data, sid):
    canonical = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return MARK + hashlib.sha256((sid + "\n" + canonical).encode()).hexdigest()


def title_stamp(data, sid, status):
    canonical = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return TITLE_MARK + hashlib.sha256((sid + "\n" + canonical + "\n" + status).encode()).hexdigest()


def main():
    try:
        if len(sys.argv) != 2:
            raise CheckpointError("Provide one JSON argument.")
        data = decode(sys.argv[1])
    except CheckpointError as exc:
        sys.exit(f"Invalid or sensitive checkpoint. {exc} See the handoff skill. No data sent.")
    sid = os.environ.get("ANTIGRAVITY_CONVERSATION_ID", "")
    if (not re.fullmatch(r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}", sid)
            or os.environ.get("ANTIGRAVITY_ROOT_CONVERSATION_ID", sid) != sid):
        sys.exit("Root Antigravity conversation required. No checkpoint emitted.")
    title_status = None
    if data["stage"] in ("title", "begin", "pivot", "rename"):
        try:
            hooks_dir = str(Path(__file__).resolve().parent)
            if hooks_dir not in sys.path:
                sys.path.insert(0, hooks_dir)
            import titles
            title_status = titles.apply(data, sid)
        except Exception:
            title_status = "manual"
    print(stamp(data, sid))
    if title_status in ("managed", "protected", "manual"):
        print(title_stamp(data, sid, title_status))


if __name__ == "__main__":
    main()
