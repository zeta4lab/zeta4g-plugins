"""Validate a goal contract or an exact, already-authorized PR evidence chain.

Only reads a local JSON file. Never executes checks, fetches URLs, or writes memory.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

CAP = 262_144
SLUG = re.compile(r"[a-z][a-z0-9-]{0,49}")
PROJECT = re.compile(r"[a-z][a-z0-9_-]{0,48}")
SHA = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
MEM = re.compile(r"mem-[0-9a-f]{32}")
KINDS = {"source", "test", "ci", "emulator", "device", "operational", "review"}
STATES = {"pending", "passed", "failed", "blocked", "skipped"}
ROLES = ("review", "implementation", "verification")
REPOSITORY = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
BASES = {"proposed", "agent-inferred", "user-confirmed"}


class Invalid(ValueError):
    pass


def need(ok, context):
    if not ok:
        raise Invalid(context)


def record(value, fields, path):
    need(isinstance(value, dict) and set(value) == set(fields.split()), f"{path}: unexpected or missing fields")
    return value


def items(value, path, *, minimum=0, maximum=64):
    need(isinstance(value, list) and minimum <= len(value) <= maximum, f"{path}: invalid list length")
    return value


def wording(value, path):
    need(isinstance(value, str) and 0 < len(value.strip()) <= 2800, f"{path}: nonempty text required")
    return value


def identifier(value, path, pattern=SLUG):
    need(isinstance(value, str) and pattern.fullmatch(value) is not None, f"{path}: invalid identifier")
    return value


def enum(value, allowed, path):
    need(isinstance(value, str) and value in allowed, f"{path}: unsupported value")
    return value


def check_refs(value, path, *, minimum=0):
    values = items(value, path, minimum=minimum)
    for v in values:
        identifier(v, path)
    need(len(values) == len(set(values)), f"{path}: repeated reference")
    return values


def validate_contract(raw, current_revision=None):
    fields = "version project objective out_of_scope revision blockers acceptance tasks decisions next_step"
    root = record(raw, fields, "contract")
    need(type(root["version"]) is int and root["version"] == 1, "contract: unsupported version")
    project = identifier(root["project"], "project", PROJECT)
    wording(root["objective"], "objective")
    for line in items(root["out_of_scope"], "out_of_scope"):
        wording(line, "out_of_scope")
    revision = root["revision"]
    if revision is not None:
        identifier(revision, "revision", SHA)
    if current_revision is not None:
        identifier(current_revision, "current revision", SHA)
        need(revision == current_revision, "contract revision differs from the observed checkout")
    wording(root["next_step"], "next_step")

    criteria, unsettled = {}, []
    def add_criteria(raw_criteria):
        new = []
        for check in items(raw_criteria, "criteria", minimum=1):
            record(check, "id scenario check expected kind status evidence basis requires_confirmation", "criterion")
            key = identifier(check["id"], "criterion id")
            need(key not in criteria, "duplicate criterion id")
            for k in ("scenario", "check", "expected"):
                wording(check[k], k)
            kind = enum(check["kind"], KINDS, "required evidence kind")
            status = enum(check["status"], STATES, "criterion status")
            basis = enum(check["basis"], BASES, "criterion basis")
            explicit = check["requires_confirmation"]
            need(type(explicit) is bool, "criterion requires_confirmation must be boolean")
            if basis == "proposed" or explicit and basis != "user-confirmed":
                unsettled.append(key)
                need(status != "passed", "an unsettled criterion cannot be marked passed")
            evidence = items(check["evidence"], "evidence")
            verified_pass = False
            for observation in evidence:
                record(observation, "kind revision source observed verdict checkout", "observation")
                observed_kind = enum(observation["kind"], KINDS, "observation kind")
                observed_revision = identifier(observation["revision"], "evidence revision", SHA)
                source = wording(observation["source"], "evidence source")
                parts = urlsplit(source)
                need((parts.scheme == "https" and parts.hostname and parts.username is None
                      and parts.password is None and not parts.query and not parts.fragment)
                     or (parts.scheme == "artifact" and not parts.netloc
                         and re.fullmatch(r"[A-Za-z0-9._/-]+", parts.path)
                         and not parts.path.startswith("/")
                         and ".." not in parts.path.split("/")
                         and not parts.query and not parts.fragment),
                     "evidence source: use an HTTPS permalink without query/fragment or a relative artifact ID")
                wording(observation["observed"], "observed result")
                verdict = enum(observation["verdict"], {"pass", "fail"}, "verdict")
                checkout = enum(observation["checkout"], {"clean", "dirty", "unknown"}, "evidence checkout")
                if verdict == "pass" and checkout == "clean" and observed_kind == kind and observed_revision == revision:
                    verified_pass = True
            if status == "passed":
                need(verified_pass, "passed criterion requires passing evidence of its required kind from a clean checkout at target revision")
                need(not any(o["kind"] == kind and o["revision"] == revision and o["verdict"] == "fail"
                             for o in evidence), "passed criterion has contradictory evidence")
            criteria[key] = status
            new.append(key)
        return new

    macro = set(add_criteria(root["acceptance"]))
    covered, task_deps, task_criteria = set(), {}, {}
    for task in items(root["tasks"], "tasks", minimum=1):
        record(task, "id objective depends_on acceptance_ids criteria", "task")
        task_id = identifier(task["id"], "task ID")
        need(task_id not in task_deps, "duplicate task id")
        wording(task["objective"], "task objective")
        task_deps[task_id] = check_refs(task["depends_on"], "dependencies")
        parents = set(check_refs(task["acceptance_ids"], "macro references", minimum=1))
        need(parents <= macro, "task references unknown macro criterion")
        covered |= parents
        task_criteria[task_id] = add_criteria(task["criteria"])
    need(covered == macro, "a macro criterion has no task")
    done, visiting = set(), set()
    def visit(task):
        need(task in task_deps, "unknown task dependency")
        need(task not in visiting, "cyclic task dependencies")
        if task in done:
            return
        visiting.add(task)
        for dep in task_deps[task]:
            visit(dep)
        visiting.remove(task)
        done.add(task)
    for task in task_deps:
        visit(task)

    blockers = []
    for blocker in items(root["blockers"], "blockers"):
        record(blocker, "question reason resolution", "blocker")
        wording(blocker["question"], "question")
        wording(blocker["reason"], "blocker reason")
        if blocker["resolution"] is None:
            blockers.append(blocker["question"])
        else:
            wording(blocker["resolution"], "resolved by or evidence")
    decisions = items(root["decisions"], "decisions")
    for decision in decisions:
        record(decision, "choice why tradeoff criterion_ids", "decision")
        for k in ("choice", "why", "tradeoff"):
            wording(decision[k], k)
        need(set(check_refs(decision["criterion_ids"], "decision criteria", minimum=1)) <= criteria.keys(),
             "decision references unknown criterion")
    unfinished = sorted(k for k, state in criteria.items() if state != "passed")
    all_done = not blockers and not unsettled and not unfinished and bool(decisions)
    task_done = {key for key, checks in task_criteria.items()
                 if all(criteria[check] == "passed" for check in checks)}
    candidate = None if blockers or unsettled else next(
        (task for task in root["tasks"] if task["id"] not in task_done
         and set(task["depends_on"]) <= task_done), None
    )
    if blockers:
        action = "resolve_blocker"
    elif unsettled:
        action = "resolve_criterion_basis"
    elif candidate:
        action = "verify_or_continue_task"
    elif any(criteria[k] != "passed" for k in macro):
        action = "verify_outcome"
    elif not decisions:
        action = "record_decision_rationale"
    else:
        action = "review_handoff"
    return {"project": project, "ready_for_execution": not blockers and not unsettled,
            "completion_evidence_present": all_done,
            "open_blockers": blockers, "unsettled_criteria": unsettled, "unfinished_criteria": unfinished,
            "decision_count": len(decisions), "next_step": root["next_step"],
            "handoff": {"objective": root["objective"], "out_of_scope": root["out_of_scope"],
                        "target_revision": revision, "decisions": decisions,
                        "outcome_checks": root["acceptance"],
                        "candidate_task": candidate, "action": action,
                        "draft_only": True}}


def validate_chain(raw):
    chain = record(raw, "project repository pr_number pr_head pr_source lookup records", "chain")
    project = identifier(chain["project"], "project", PROJECT)
    number = chain["pr_number"]
    need(type(number) is int and 0 < number <= 9_007_199_254_740_991, "invalid PR number")
    repo = identifier(chain["repository"], "repository", REPOSITORY)
    head = identifier(chain["pr_head"], "observed PR head", SHA)
    observed = record(chain["pr_source"], "repository number head", "PR source")
    need(observed["repository"] == repo and type(observed["number"]) is int
         and observed["number"] == number and observed["head"] == head,
         "PR repository, number or observed head differs from the requested PR")
    target, source_commit = f"pr:{project}:{number}", f"commit:{project}:{head}"
    lookup = record(chain["lookup"], "paths has_more", "PR trace")
    need(lookup["has_more"] is False, "incomplete result window; narrow the scope")
    listed = {}
    for entry in items(lookup["paths"], "PR paths", minimum=3, maximum=50):
        path = record(entry, "nodes relations directions", "PR path")
        origin, m = items(path["nodes"], "PR path nodes", minimum=2, maximum=2)
        need(origin == {"artifact": target} and path["directions"] == ["in"]
             and path["relations"] == ["REFERENCES"], "wrong PR anchor or direction")
        need(isinstance(m, dict) and m.get("project") == project and m.get("status") == "active"
             and m.get("scope") in ("personal", "shared"), "wrong project, scope or inactive memory")
        mid = identifier(m.get("id"), "memory id", MEM)
        need(mid not in listed, "duplicate PR memory")
        listed[mid] = m["scope"]
    need(len(set(listed.values())) == 1, "mixed PR scopes")
    roles = record(chain["records"], " ".join(ROLES), "evidence roles")
    ids = {}
    for role in ROLES:
        result = record(roles[role], "items", "memory_get")
        row, = items(result["items"], "single readback", minimum=1, maximum=1)
        need(isinstance(row, dict) and isinstance(row.get("memory"), dict), "missing full memory readback")
        memory = row["memory"]
        need(memory.get("project") == project and memory.get("status") == "active"
             and memory.get("scope") in ("personal", "shared"),
             "readback is not an accessible active record in this project")
        mid = identifier(memory.get("id"), "readback id", MEM)
        need(listed.get(mid) == memory["scope"] and mid not in ids.values(),
             "readback missing from PR trace or reused as another role")
        wording(memory.get("title"), "record title")
        wording(memory.get("content"), "record content")
        ids[role] = mid
        links = items(row.get("links"), "record links", maximum=256)
        need(any(isinstance(m, dict) and m.get("relation") == "REFERENCES"
                 and m.get("direction") == "out" and m.get("target") == target for m in links),
             "record lacks exact PR relationship")
        need(any(isinstance(m, dict) and m.get("relation") == "REFERENCES"
                 and m.get("direction") == "out" and m.get("target") == source_commit for m in links),
             "record is not linked to the observed PR head")
    for left, right in zip(ROLES, ROLES[1:]):
        need(any(isinstance(m, dict) and m.get("relation") == "RELATED_TO" and m.get("direction") == "out"
                 and m.get("target") == ids[right] for m in roles[left]["items"][0]["links"]),
             f"missing {left} to {right} graph edge")
    return {"artifact_id": target, "repository": repo, "head_revision": head, "readback_count": len(ids), "record_ids": ids,
            "causality_inferred": False}


def unique_object(pairs):
    result = {}
    for k, v in pairs:
        need(k not in result, "duplicate JSON key")
        result[k] = v
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("plan", "chain"))
    parser.add_argument("file", type=Path)
    parser.add_argument("--require-complete", action="store_true")
    parser.add_argument("--current-revision", help="observed checkout SHA for plan-mode stale evidence checking")
    args = parser.parse_args(argv)
    try:
        need(args.mode == "plan" or not (args.require_complete or args.current_revision), "plan options are only for plan mode")
        need(args.file.is_file(), "input must be a regular file")
        with args.file.open("rb") as f:
            blob = f.read(CAP + 1)
        need(len(blob) <= CAP, "JSON document exceeds size limit")
        value = json.loads(blob.decode("utf-8"), object_pairs_hook=unique_object)
        result = validate_contract(value, args.current_revision) if args.mode == "plan" else validate_chain(value)
        if args.require_complete and result["completion_evidence_present"]:
            need(args.current_revision is not None, "completed handoff requires an independently observed current SHA")
    except (Invalid, OSError, ValueError, RecursionError) as exc:
        if isinstance(exc, Invalid):
            print(f"Invalid: {exc}", file=sys.stderr)
        else:
            print("Invalid: malformed or unreadable JSON input", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if args.require_complete and not result["completion_evidence_present"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
