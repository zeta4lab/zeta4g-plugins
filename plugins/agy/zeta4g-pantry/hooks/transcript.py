"""The first invocation counts the user step. A rewind appends reused indices."""
from capture import Discard, Pending, Summary, rows, source, text

CHILD = {"invoke_subagent", "define_subagent", "manage_subagents"}


def segment(item, head):
    if item["path"] != head["path"]:
        raise Discard
    step = item["step"]
    start = (item.get("begin") or {}).get("size")
    stop = (item["end"].get("mark") or {}).get("size")
    if type(step) is not int or step < 1 or not start:
        raise Summary
    selected = []
    closed = False
    with source(item) as stream:
        for row in rows(stream):
            index = row["step_index"]
            if type(index) is not int or index < 0:
                raise Summary
            if stream.tell() <= start and row["type"] == "USER_INPUT":
                selected = [row] if index == step - 1 else []
                continue
            if not selected:
                continue
            following = step - 1 + len(selected)
            if index < following:
                raise Discard
            if closed or row["type"] == "USER_INPUT":
                closed = True
                continue
            if index != following:
                raise Summary
            selected.append(row)
            if (not stop or stream.tell() >= stop) and row["type"] == "PLANNER_RESPONSE" and (
                    row.get("content") and not row.get("tool_calls")):
                closed = True
    if not selected:
        raise Summary
    return selected


def read(turn, head):
    first, *rest = segment(turn.item, head)
    content = first["content"]
    prefix, suffix = "<USER_REQUEST>\n", "\n</USER_REQUEST>"
    if (first["source"] != "USER_EXPLICIT" or first["status"] != "DONE"
            or not content.startswith(prefix) or suffix not in content):
        raise Summary
    turn.user(content[len(prefix):].split(suffix, 1)[0])
    waiting = None
    for row in rest:
        if row["status"] != "DONE":
            raise Summary
        kind = row["type"]
        if kind == "SYSTEM_MESSAGE":
            continue
        if row["source"] != "MODEL":
            raise Summary
        if kind == "GENERIC" and waiting:
            if waiting not in CHILD:
                turn.add("tool", "tool_result", row["content"])
            waiting = None
        elif kind == "PLANNER_RESPONSE" and not waiting:
            # Native calls have no ID. Only a single call and an adjacent result can be paired.
            calls = row.get("tool_calls", [])
            if calls:
                call, = calls
                waiting = call["name"]
                if not isinstance(waiting, str) or not waiting:
                    raise Summary
                if waiting not in CHILD:
                    turn.add("assistant", "tool_call", text(call["args"]), name=waiting, model=row.get("model"))
            elif row.get("content"):
                turn.assistant(row["content"], row.get("model"))
            else:
                raise Summary
        else:
            raise Summary
    if not rest or waiting or rest[-1]["type"] != "PLANNER_RESPONSE" or not turn.answer:
        raise Pending
