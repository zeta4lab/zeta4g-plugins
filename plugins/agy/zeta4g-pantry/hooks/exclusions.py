"""Only explicit instructions about saving, local use or title preservation."""
import re

LOCAL = re.compile(
    r"\blocal[- ]only\b|\b(?:no|without)\s+memory\b(?=\s*(?:$|[.!?,]|please\b|for\s+this\b))"
    r"|\b(?:never|do\s+not|don['’]?t)\s+(?:use|access)\s+memory\b"
    r"|로컬\s*전용|로컬(?:에)?서?만(?!\s*(?:재현|발생))"
    r"|메모리(?:를|는)?\s*(?:쓰지\s*(?:마|말)|(?:사용|조회)(?:은|는|를|을)?\s*"
    r"(?:금지|(?:하|해\s*주)지\s*(?:마|말)))",
    re.I,
)
NO_SAVE = re.compile(
    r"\b(?:never|do\s+not|don['’]?t)\s+(?:save|store|record|log|remember|write\s+to\s+memory|auto[- ]?save)\b"
    r"|\b(?:no|without)\s+(?:saving|auto[- ]?sav(?:e|ing)|recording)\b"
    r"|\bno\s+storage\b(?=\s*(?:$|[.!?,]|please\b))"
    r"|(?:저장|기억|기록|메모리)(?:은|는|도|을|를)?\s*"
    r"(?:금지|거부|말고|(?:하|해\s*주)지\s*(?:마|말|않아도|않기)|안\s*(?:함|해(?:\s*줘)?도)|제외|꺼\s*줘|끄고|없이)"
    r"|(?:메모리에\s*쓰|기록(?:을|은)?\s*남기)지\s*(?:마|말)"
    r"|\b(?:memory|autosave)\s*[:=]?\s*(?:read[- ]only|off)\b|메모리(?:는|를)?\s*읽기\s*전용"
    r"|\bin\s+read[- ]only\s+mode\b|읽기\s*전용(?:으로|\s*모드(?:로|를\s*유지|에서(?!\s*(?:발생|재현))))",
    re.I,
)

OPT_OUT_TITLE = re.compile(
    r"(?:기존|수동|직접|현재|채팅|대화)\s*제목.{0,12}(?:유지|그대로|바꾸지\s*마|변경하지\s*마|건드리지\s*마)"
    r"|제목(?:은|을|도)?\s*(?:바꾸지\s*마|변경하지\s*마|건드리지\s*마|유지해|그대로\s*둬)"
    r"|(?:직접|수동으로)\s*제목(?:을)?\s*(?:지정|정할|정해)"
    r"|제목(?:을|은)?\s*[\"'“‘\[][^\"'”’\]]{1,40}[\"'”’\]]\s*(?:으로|로)\s*(?:해|지정|바꿔)"
    r"|/rename\b"
    r"|\b(?:don['’]?t|do\s+not|never)\s+(?:rename|(?:change|replace)\s+(?:the\s+)?(?:session\s+|conversation\s+|thread\s+)?title)\b"
    r"|\bkeep\s+(?:the\s+)?(?:existing|current|custom)\s+title\b",
    re.I,
)


def local(text):
    return isinstance(text, str) and bool(LOCAL.search(text))


def declined(text):
    return not isinstance(text, str) or not text.strip() or local(text) or bool(NO_SAVE.search(text))


def protected(text):
    return isinstance(text, str) and bool(OPT_OUT_TITLE.search(text))
