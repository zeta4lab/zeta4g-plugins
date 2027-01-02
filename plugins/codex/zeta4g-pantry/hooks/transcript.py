"""Rollouts have native turn IDs. A revert can move the thread to another file."""
from capture import Discard, Pending, Summary, matches, rows, source

CHILD = {"spawn_agent", "wait_agent", "resume_agent", "send_input", "close_agent", "wait"}


def metadata(events, sid):
    row = next(events, None)
    if not row:
        raise Pending
    if row.get("type") != "session_meta":
        raise Summary
    meta = row["payload"]
    origin = meta.get("source")
    if (meta.get("id") != sid or meta.get("session_id", sid) != sid or meta.get("agent_id") or origin == "subagent"
            or isinstance(origin, dict) and "subagent" in origin):
        raise Discard
    return meta


def prefix(item, head):
    if head["path"] == item["path"]:
        return None
    if head.get("parent_path") != item["path"]:
        raise Discard
    with source(head) as stream:
        meta = metadata(rows(stream), item["session"])
    base = meta.get("history_base") or {}
    limit = base.get("end_byte_offset")
    if (meta.get("forked_from_id") or base.get("thread_id") != item["session"]
            or type(limit) is not int or limit <= 0):
        raise Discard
    return limit


def response(turn, data):
    kind = data["type"]
    if data.get("agent_id") or kind == "reasoning":
        return
    if kind == "message":
        role = data["role"]
        if role in ("system", "developer"):
            return
        parts = data["content"]
        if role == "user":
            if not turn.prompt and len(parts) == 1 and parts[0].get("type") == "input_text":
                if matches(parts[0].get("text"), turn.item["prompt_hash"]):
                    turn.user(parts[0]["text"])
            elif turn.prompt:
                raise Summary
        elif role == "assistant" and turn.prompt and all(p["type"] == "output_text" for p in parts):
            turn.assistant("".join(p["text"] for p in parts), data.get("model"))
        else:
            raise Summary
    elif kind in ("function_call", "custom_tool_call") and turn.prompt:
        if data["name"] in CHILD:
            turn.children.add(data["call_id"])
        else:
            field = "arguments" if kind == "function_call" else "input"
            turn.call(data["call_id"], data["name"], data[field], data.get("model"))
    elif kind in ("function_call_output", "custom_tool_call_output"):
        turn.result(data["call_id"], data["output"])
    else:
        raise Summary


def read(turn, head):
    item = turn.item
    key = item["native"]
    limit = prefix(item, head)
    active = False
    with source(item) as stream:
        events = rows(stream, limit)
        metadata(events, item["session"])
        for row in events:
            kind, data = row["type"], row["payload"]
            if kind == "event_msg" and data["type"] == "task_started":
                if active:
                    raise Summary
                active = data["turn_id"] == key
                if active and data.get("root_turn_id", key) != key:
                    raise Discard
            elif not active:
                continue
            elif kind == "event_msg":
                if data["type"] == "task_complete" and data.get("turn_id") == key:
                    if data.get("last_agent_message") and turn.answer != data["last_agent_message"]:
                        raise Summary
                    return
                if data["type"] in ("turn_aborted", "task_complete"):
                    raise Summary
            elif kind == "response_item":
                response(turn, data)
            elif kind == "turn_context":
                if data["turn_id"] != key:
                    raise Summary
            elif kind != "world_state":
                raise Summary
    if limit is not None:
        raise Discard
    raise Pending
