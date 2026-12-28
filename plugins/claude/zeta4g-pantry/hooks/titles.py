"""Use only a fixed vocabulary for optional first-prompt Claude Code titles."""

import re

import away
from checkpoint import title
from state import digest


def observe(d, event):
    """Protect custom titles, including a rename made after SessionStart."""
    current = event.get("session_title")
    if current and d["title"].get("owned") != digest(current):
        d["title"] = {"status": "protected"}


def propose(ctx, d, candidate, output):
    """Only UserPromptSubmit can offer a first title. A checkpoint never renames a session."""
    if ctx.auto_title and not d["title"] and candidate:
        wanted = f"[{ctx.label}] {candidate}"
        output["hookSpecificOutput"]["sessionTitle"] = wanted
        d["title"] = {"status": "managed", "owned": digest(wanted)}


def look_up(ctx, d, text):
    """A request to read something gets a title only. It starts no development workflow."""
    output = {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit"}}
    propose(ctx, d, survey(text), output)
    return output if "sessionTitle" in output["hookSpecificOutput"] else {}


def outside(policy, event):
    """Title a prompt sent outside any checkout if it names one registered project.

    This selects no project, grants nothing and keeps no record.
    """
    text = event.get("prompt")
    candidate = intent(text) or survey(text)
    if not candidate or event.get("session_title"):
        return {}
    line = opening(text)
    named = [roots for project, roots in away.projects(policy).items()
             if re.search(rf"(?<![\w.-]){re.escape(project)}(?![A-Za-z0-9_-]|\.[A-Za-z0-9])", line, re.I)]
    if len(named) != 1 or len(named[0]) != 1:
        return {}
    entry = policy["repositories"][named[0][0]]
    if entry.get("auto_title") is not True:
        return {}
    return {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit",
                                   "sessionTitle": f"[{title(entry['label'])}] {candidate}"}}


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
TOPICS = (
    (r"업그레이드|\bupgrades?\b", "업그레이드"),
    (r"릴리스|\breleases?\b", "릴리스"),
    (r"배포|\bdeploy(?:ment)?s?\b", "배포"),
    (r"백업|\bbackups?\b", "백업"),
)
PLAN = r"계획|로드맵|\bplans?\b|\broadmap\b"
LOOK = (r"(?:확인|검토|점검|파악|조사|정리|요약|보고)\s*(?:해|하|부탁|바랍)|"
        r"^(?:please )?(?:check|review|summari[sz]e|report|investigate)\b")


def opening(text):
    """The opening request, or None for chat, questions and prompt writing."""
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
    return line


def issue_number(line):
    """An explicit issue or PR number may leave the prompt if there is exactly one."""
    ids = set(
        re.findall(
            r"(?i)(?:\bPR|이슈|\bissue|pull request|풀 리퀘스트)\s*#?\s*([1-9]\d{0,6})(?!\d)|(?<!\w)#([1-9]\d{0,6})(?!\d)",
            line,
        )
    )
    numbers = {a or b for a, b in ids}
    return ("#" + next(iter(numbers)) + " ") if len(numbers) == 1 else ""


def survey(text):
    """A fixed title for a request to check or report on a plan, a release or one PR."""
    line = opening(text)
    if not line or not re.search(LOOK, line, re.I):
        return None
    topic = next((v for pattern, v in TOPICS if re.search(pattern, line, re.I)), "")
    subject = " ".join(filter(None, (topic, "계획" if re.search(PLAN, line, re.I) else "")))
    issue = issue_number(line)
    return f"{issue}{subject} 확인".replace("  ", " ") if issue or subject else None


def intent(text):
    """Conservative intent for UserPromptSubmit before a client chooses its own title."""
    line = opening(text)
    if not line or not re.search(
        r"(?:해|해주세요|바랍니다|진행|하라|한다|하자|합니다|하세요|줘|부탁|만들|고쳐|^\s*(?:please )?(?:add|fix|review|refactor|implement|test|verify|migrate|update|patch|debug|improve|optimi[sz]e|set up)\b|(?:구축|검증|수정|리뷰|전환|구현|개선|리팩터링|분석|추가)\s*$)",
        line,
        re.I,
    ):
        return None
    action = next((v for pattern, v in VERBS if re.search(pattern, line, re.I)), None)
    if not action:
        return None
    issue = issue_number(line)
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
