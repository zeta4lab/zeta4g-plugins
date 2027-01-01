"""Build one work turn in memory. Only registered literal values are hidden."""
import json
import re

import references
import report
from work import encode

# Leave space for the tools/call envelope, request ID and trailing newline.
LIMIT = 1024 * 1024 - 1024
MAX_STEPS = 256
MAX_CONTENT = 32768
SESSION = ("outcome", "next_steps", "open_questions")


class Retry(Exception):
    """An unavailable service or an unconfirmed write."""


class Reject(Exception):
    """An invalid request or an authorization refusal."""


def check(condition):
    if not condition:
        raise Reject


def masker(values):
    """The caller supplies the matched registration's values, never the process environment."""
    if values is None or isinstance(values, (str, bytes)):
        raise Retry
    if isinstance(values, dict):
        values = values.values()
    literals = set()
    for value in values:
        if not isinstance(value, str) or not value:
            raise Retry
        literals.add(value)
        # Tool inputs can already be JSON strings.
        literals.add(json.dumps(value, ensure_ascii=False)[1:-1])
        literals.add(json.dumps(value, ensure_ascii=True)[1:-1])
    if not literals:
        return lambda s: s
    pattern = re.compile("|".join(re.escape(v) for v in sorted(literals, key=len, reverse=True)))
    return lambda s: pattern.sub("[redacted]", s)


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
            raise Reject from None
    handoff = None
    if close and item.get("session_end") and fields.get("outcome"):
        handoff = body(dict(common, **{k: fields[k] for k in SESSION if k in fields}))
    if item.get("close_only"):
        check(handoff)
        yield "session", handoff
        return
    message = dict(base, **{k: v for k, v in fields.items() if k not in (*SESSION, "previous_quality")})
    refs = [v for v in item.get("refs", []) if v == mask(v)]
    if refs and references.valid(refs):
        message["refs"] = refs
    check(record["capture"] in ("full", "summary"))
    reason = record.get("capture_reason")
    if record.get("prompt"):
        prompt = mask(record["prompt"])
        if len(prompt) <= 65536 and "\0" not in prompt:
            message["prompt"] = prompt
        else:
            reason = "prompt exceeds wire limits"
    if reason:
        message["capture_reason"] = mask(reason)
        check(0 < len(message["capture_reason"]) <= 512 and "\0" not in message["capture_reason"])
    if record["capture"] == "summary":
        message["capture"] = "summary"
    yield "turn", body(message)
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
