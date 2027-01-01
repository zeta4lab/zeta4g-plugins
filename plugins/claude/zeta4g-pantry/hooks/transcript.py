"""Follow the parent chain. A fork rewrites promptId even on copied messages."""
from capture import Discard, Pending, Summary, rows, source

CHILD = {"Agent", "Task", "TaskOutput", "TaskStop"}


def prompt(row):
    if row["type"] == "user" and not (row.get("isMeta") or row.get("isCompactSummary")):
        if row.get("turnPromptId") == row.get("promptId"):
            return row.get("promptId")


def messages(item, head):
    if item["path"] != head["path"]:
        raise Discard
    key, tip = item["native"], head["native"]
    chain = set()
    selected = []
    done = False
    with source(item) as stream:
        for row in rows(stream):
            if row.get("sessionId") != item["session"] or not row.get("uuid"):
                continue
            current = prompt(row)
            if row.get("isSidechain") or row.get("agentId") or row.get("agent_id"):
                if current == key:
                    raise Discard
                continue
            uid, parent = row["uuid"], row["parentUuid"]
            compact = row.get("subtype") == "compact_boundary"
            if compact:
                parent = row.get("logicalParentUuid")
            if not selected:
                if current != key:
                    continue
            elif parent not in chain:
                if current == tip:
                    raise Discard
                continue
            if done:
                chain.add(uid)
                if current == tip:
                    return selected
                continue
            # A sibling can share the prompt. Only the final response and its
            # descendants establish that the response survived the rewind.
            if selected and (current or compact or row.get("isCompactSummary")):
                raise Summary
            if row["type"] in ("user", "assistant"):
                if row["message"]["role"] != row["type"]:
                    raise Summary
                chain = {uid}
                selected.append(row)
                if row["type"] == "assistant" and row["message"].get("stop_reason") == "end_turn":
                    done = True
                    if key == tip:
                        return selected
            elif row["type"] in ("attachment", "system", "progress"):
                # Metadata can be either a parent or a sibling of the tool result.
                chain.add(uid)
            else:
                raise Summary
    raise Pending


def read(turn, head):
    first, *rest = messages(turn.item, head)
    turn.user(first["message"]["content"])
    for row in rest:
        msg = row["message"]
        if not isinstance(msg["content"], list):
            raise Summary
        for block in msg["content"]:
            kind = block["type"]
            if row["type"] == "user":
                if kind != "tool_result":
                    raise Summary
                turn.result(block["tool_use_id"], block["content"])
            elif kind == "text":
                turn.assistant(block["text"], msg.get("model"))
            elif kind == "tool_use":
                if block["name"] in CHILD:
                    turn.children.add(block["id"])
                else:
                    turn.call(block["id"], block["name"], block["input"], msg.get("model"))
            elif kind not in ("thinking", "redacted_thinking"):
                raise Summary
