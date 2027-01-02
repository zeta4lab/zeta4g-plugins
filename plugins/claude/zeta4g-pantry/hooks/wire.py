"""Build one work turn in memory. Only registered literal values are hidden."""
import json
import re
import os
from pathlib import Path
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import references
import report
from work import encode

# Leave space for the tools/call envelope, request ID and trailing newline.
LIMIT = 1024 * 1024 - 1024
MAX_STEPS = 256
MAX_CONTENT = 32768


class Retry(Exception):
    """An unavailable service or an unconfirmed write."""


class Reject(Exception):
    """An invalid request or an authorization refusal."""


def check(condition, reason="invalid"):
    if not condition:
        raise Reject(reason)


def masker(values):
    """The caller supplies the matched registration's values, never the process environment."""
    if values is None or isinstance(values, (str, bytes)):
        raise Retry
    named = values.items() if isinstance(values, dict) else ((None, value) for value in values)
    literals = {}
    for name, value in named:
        if not isinstance(value, str) or not value:
            raise Retry
        replacement = f"[{name}]" if name else "[redacted]"
        for spelling in (value, json.dumps(value, ensure_ascii=False)[1:-1], json.dumps(value)[1:-1]):
            literals.setdefault(spelling, replacement)
    if not literals:
        return lambda s: s
    pattern = re.compile("|".join(re.escape(v) for v in sorted(literals, key=len, reverse=True)))
    return lambda s: pattern.sub(lambda m: literals[m[0]], s)


def body(obj):
    data = encode(obj).encode()
    check(len(data) <= LIMIT)
    return data


def step(row, order, mask):
    check(type(row["order"]) is int and row["order"] == order <= 1_000_000)
    out = dict(order=order)
    for key, limit in (("role", 32), ("kind", 32), ("name", 128), ("model", 128), ("call", 256)):
        if key in ("role", "kind") or key in row:
            value = row.get(key)
            check(isinstance(value, str) and value.strip())
            if key not in ("role", "kind"):
                value = mask(value)
            check("\0" not in value and len(value) <= limit)
            out[key] = value
    value = row["content"]
    check(isinstance(value, str))
    value = mask(value)
    check("\0" not in value)
    if len(value) > MAX_CONTENT:
        out["truncated"] = len(value)
    out["content"] = value[:MAX_CONTENT]
    return out


def chunks(base, rows, mask):
    check(rows)
    empty = len(body(dict(base, steps=[], final=False)))
    size, batch = empty, []
    for index, row in enumerate(rows):
        current = step(row, index, mask)
        width = len(body(current))
        if batch and (len(batch) == MAX_STEPS or size + width + 1 > LIMIT):
            yield "steps", body(dict(base, steps=batch))
            size, batch = empty, []
        size += width + bool(batch)
        batch.append(current)
    yield "steps", body(dict(base, steps=batch, final=True))


def turns(base, message):
    """A prompt, report and checks can fit separately even when JSON escapes overflow one call."""
    batch = dict(base)
    for key, value in message.items():
        if key in base:
            continue
        if len(encode({**batch, key: value}).encode()) > LIMIT:
            check(batch != base)
            yield "turn", body(batch)
            batch = dict(base)
        batch[key] = value
    yield "turn", body(batch)


def packets(item, record, values, *, review=False, close=False):
    mask = masker(values)
    common = {k: item[k] for k in ("project", "device", "agent", "start_key")}
    if "repository_binding" in item:
        common["repository_binding"] = item["repository_binding"]
    base = dict(common, turn=item["turn"])
    fields = {k: mask(v) if k in report.STRINGS else v for k, v in item.get("model", {}).items()}
    if fields:
        try:
            report.validate(fields)
        except (TypeError, ValueError):
            raise Reject("invalid") from None
    explicit = fields.pop("handoff", False)
    handoff = None
    if close and item.get("session_end") and not item.get("closed"):
        closing = {k: fields[k] for k in report.SESSION if k in fields}
        if explicit:
            check(common.get("repository_binding"))
            closing["turn"] = item["turn"]
        closing.setdefault("outcome", "Session ended.")
        handoff = body(dict(common, **closing))
    if item.get("close_only"):
        check(handoff)
        yield "session", handoff
        return
    message = dict(base, **{k: v for k, v in fields.items() if k not in (*report.SESSION, "previous_quality")})
    refs = [mask(v) for v in item.get("refs", [])]
    if refs and references.valid(refs):
        message["refs"] = refs
    if item.get("report_only"):
        if message != base:
            yield from turns(base, message)
        if handoff:
            yield "session", handoff
        return
    check(record["capture"] in ("full", "summary"))
    reason = record.get("capture_reason")
    if record.get("prompt"):
        prompt = mask(record["prompt"])
        if len(prompt) <= 65536 and "\0" not in prompt:
            message["prompt"] = prompt
        else:
            reason = "prompt exceeds wire limits"
    source = item.get("pickup_from")
    if source:
        reason = f"pantry-pickup:{source}" + (f" {reason}" if reason else "")
    if reason:
        reason = mask(reason)
        check(0 < len(reason) <= 512 and "\0" not in reason)
        # Put provenance in the first packet. Keep all other retry batches byte-identical.
        if source:
            message = dict(capture_reason=reason, **message)
        else:
            message["capture_reason"] = reason
    if record["capture"] == "summary":
        message["capture"] = "summary"
    yield from turns(base, message)
    if record["capture"] == "full":
        yield from chunks(base, record["steps"], mask)
        # The sender waits for complete=true before filling this field.
        yield "turn", body(dict(base, capture="full"))
    if review and fields.get("previous_quality"):
        previous = dict(common, turn=item["previous"]["turn"], quality=fields["previous_quality"])
        if previous["quality"] == "corrected":
            previous["corrected_by"] = item["turn"]
        yield "review", body(previous)
    if handoff:
        yield "session", handoff


if __name__ == "__main__":
    # Run only as the isolated child of 'memory secret exec'. Its stdin comes from
    # the sender or the explicit sample skill. Neither receives the injected values.
    try:
        names = sys.argv[1:]
        data = json.load(sys.stdin)
        values = {name: os.environ[name] for name in names}
        if set(data) == {"sample"}:
            mask = masker(values.values())
            print(encode([mask(field) for field in data["sample"]]))
            sys.exit(0)
        for op, payload in packets(values=values, **data):
            sys.stdout.buffer.write(op.encode() + b" " + payload + b"\n")
    except Reject:
        sys.exit(2)
    except Exception:
        sys.exit(1)
