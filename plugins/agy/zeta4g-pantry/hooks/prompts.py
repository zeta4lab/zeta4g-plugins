"""Shared bilingual (Korean/English) prompt classification and fixed-vocabulary titles.

Keep this module identical in every package. Only fixed vocabulary and an
explicit single issue/PR number may leave the prompt. Never echo user prose.
"""

import re
from types import SimpleNamespace

HANDOFF_KO = r"(?:인수\s*인계|핸드\s*오프)"

# A request can precede another clause. Don't split 진행해도 or stop at 해 in 해 주지 마.
REQUEST_SUFFIX_KO = r"(?:\s*(?:줘요?|주세요|라)|(?!\s+(?:주|줘|줄)))\b"
REQUEST_END_KO = rf"(?:해{REQUEST_SUFFIX_KO}|(?:하세요|하자)\b)"
PROJECT_WORK_KO = re.compile(
    rf"프로젝트(?:를|에)?\s*(?:자동으로\s*)?(?:(?:(?:생성\s*해|만들어)서\s*)?"
    rf"(연결)\s*{REQUEST_END_KO}|생성\s*{REQUEST_END_KO}|만들어{REQUEST_SUFFIX_KO})"
)

# Ordered from most specific to most general. Each row is (pattern, ko_label, en_label).
DOMAINS = (
    (r"자동\s*제목|제목(?:이|을)?\s*자동|\bauto(?:matic)?[- ]?titles?\b", "자동제목", "Auto Title"),
    (r"자동\s*저장|\bauto[- ]?save\b", "자동저장", "Autosave"),
    (r"메모리|\bmemory\b|\bmemories\b", "메모리", "Memory"),
    (r"인증|로그인|권한|\bauth(?:entication|orization)?\b|\boauth\b|\bpermissions?\b", "인증", "Auth"),
    (r"후킹|훅|\bhooks?\b|\blifecycle\b", "훅", "Hooks"),
    (r"제목|\btitles?\b|\brename\b", "제목", "Title"),
    (r"프롬프트|\bprompts?\b", "프롬프트", "Prompt"),
    (r"위키|\bwiki\b|문서|\bdocs?\b|\bdocumentation\b|\breadme\b", "문서", "Docs"),
    (r"테스트|\btests?\b|\btesting\b|\bci\b", "테스트", "Tests"),
    (r"의존성|종속성|\bdependenc(?:y|ies)\b|\blockfile\b", "의존성", "Dependencies"),
    (r"백업|\bbackups?\b|\brestore\b", "백업", "Backup"),
    (r"빌드|컴파일|\bcompiler\b|\bbuild (?:system|pipeline)\b", "빌드", "Build"),
    (r"버그|오류|에러|장애|\bbugs?\b|\berrors?\b|\bcrash(?:es|ing)?\b|\bfail(?:ure|ing|s)?\b", "버그", "Bug"),
    (rf"세션|스레드|대화|{HANDOFF_KO}|\bsessions?\b|\bthreads?\b|\bconversations?\b|\bhandoffs?\b", "세션", "Session"),
    (r"플러그인|스킬|패키지|마켓플레이스|\bplugins?\b|\bskills?\b|\bpackages?\b|\bmarketplaces?\b", "플러그인", "Plugin"),
    (r"설정|정책|\bconfig(?:uration)?\b|\bpolicy\b|\bpolicies\b|\bsettings?\b", "설정", "Config"),
    (r"보안|개인정보|\bsecurity\b|\bprivacy\b", "보안", "Security"),
    (r"성능|캐시|\bperformance\b|\blatency\b|\bcache\b", "성능", "Performance"),
    (r"워크트리|브랜치|커밋|병합|\bworktrees?\b|\bbranch(?:es)?\b|\bcommits?\b|\bmerge\b|\bgit\b", "Git", "Git"),
    (r"데이터베이스|스키마|\bdatabase\b|\bdb\b|\bschema\b|\bsql\b|\bstorage\b", "DB", "DB"),
    (r"화면|레이아웃|\bui\b|\bfrontend\b|\bcomponents?\b", "UI", "UI"),
    (r"\bMCP\b|브리지|\bbridge\b", "MCP", "MCP"),
    (r"\bAPI\b|서버|\bserver\b|\bendpoint\b|\brpc\b", "API", "API"),
    (r"\bCLI\b|터미널|\bterminal\b", "CLI", "CLI"),
    (r"코드|로직|구조|아키텍처|설계|파서|검색|\bcode\b|\blogic\b|\barchitecture\b|\bdesign\b|\bparser\b|\bsearch\b", "코드", "Code"),
)

# Development action verbs: (pattern, ko_label, en_label).
VERBS = (
    (r"코드\s*리뷰|리뷰|\breview\b|\baudit\b", "코드 리뷰", "Code Review"),
    (r"리팩[터토]링|\brefactor\b|\bclean\s*up\b", "리팩터링", "Refactor"),
    (r"(?:오류|버그|에러)(?:\s*(?:를|을))?\s*수정|고쳐|고치|해결|\bfix\b|\brepair\b|\bresolve\b|\bhotfix\b", "오류 수정", "Bug Fix"),
    (r"(?:배포|릴리스|출시)(?!\s*(?:계획|문서|노트|일정|상태|이력|내역|버전|절차|현황))|\b(?:deploy|release)(?!\s+(?:plan|notes?|docs?|documentation|status|schedule|history|process|guide|checklist)\b)\b|\bpublish\b|\bship\b", "배포", "Release"),
    (r"전환|마이그레이션|이관|\bmigrate\b|\btransition\b|\bswitch\b", "전환", "Migration"),
    (r"구축|구성해|세팅|\bset\s*up\b|\bconfigure\b|\bbootstrap\b", "구축", "Setup"),
    (r"구현|개발|\bimplement\b|\bbuild\b|\bdevelop\b|\bcreate\b", "구현", "Implementation"),
    (r"확장|추가|도입|지원|\bexpand\b|\bextend\b|\badd\b|\bintroduce\b", "확장", "Expansion"),
    (r"개선|최적화|고도화|\bimprove\b|\boptimi[sz]e\b|\benhance\b|\bupgrade(?!\s+(?:plan|notes?|docs?|status|schedule|guide|checklist)\b)\b", "개선", "Improvement"),
    (rf"수정|변경|바꿔|바꾸|바뀌(?:게|도록)\s*(?:해|만들어){REQUEST_SUFFIX_KO}|패치|갱신|업데이트|적용|제거|삭제|정비|재작성|통합|\bupdate\b|\bchange\b|\bmodify\b|\bpatch\b|\bapply\b|\breplace\b|\bremove\b|\bdelete\b", "변경", "Update"),
    (r"검증|점검|테스트(?!\s*(?:결과|상태|현황|목록|계획|설명))|\bverify\b|\bvalidate\b|\btest(?!\s+(?:plan|results?|status|report|docs?|suite)\b)\b", "검증", "Verification"),
    (r"분석|디버깅|추적|원인\s*찾|\bdebug\b|\banaly[sz]e\b|\bdiagnose\b|\binvestigate\b", "분석", "Analysis"),
)

# Look-up / planning topics: (pattern, ko_label, en_label).
TOPICS = (
    (r"업그레이드|\bupgrades?\b", "업그레이드", "Upgrade"),
    (r"릴리스|\breleases?\b", "릴리스", "Release"),
    (r"배포|\bdeploy(?:ment)?s?\b", "배포", "Deployment"),
    (r"백업|\bbackups?\b", "백업", "Backup"),
)

PLAN = r"계획|로드맵|\bplans?\b|\broadmap\b"

DEV_FRAMING = re.compile(
    r"(?:해|해주세요|해줘|바랍니다|진행|하라|한다|하자|합니다|하세요|줘|부탁|만들|고쳐|바꿔|바꾸|적용|배포|갱신|싶어|했으면|해주|넣어|올려|켜줘|꺼줘|돌려|실행)"
    r"|(?:^\s*(?:please\s+|let['’]?s\s+|can\s+you\s+|could\s+you\s+|would\s+you\s+|i\s+(?:want|would\s+like)\s+to\s+|we\s+(?:should|need\s+to)\s+)?|\b(?:and|then|also|please)\s+)"
    r"(?:add|fix|repair|resolve|review|audit|refactor|implement|build|develop|create|test|verify|validate|migrate|update|change|modify|patch|apply|replace|remove|delete|debug|improve|optimi[sz]e|enhance|expand|extend|deploy|release|publish|ship|set\s*up|configure)\b"
    r"|(?:구축|검증|점검|수정|변경|리뷰|전환|구현|개발|개선|리팩터링|분석|추가|확장|배포|적용|갱신)\s*$",
    re.I,
)

LOOK_CUE = re.compile(
    r"(?:확인|점검|파악|조사|정리|요약|보고)\s*(?:해|하|부탁|바랍|해줘|해주세요)"
    r"|(?:^|\s)(?:please\s+)?(?:check|summari[sz]e|report|inspect|look\s+up|find\s+out|show\s+me)\b",
    re.I,
)

ANALYSIS_CUE = re.compile(
    r"(?:의견|생각|어때|어떻게\s*생각|검토|장단점|비교|설계\s*논의|판단)\s*(?:줘|해|어때|부탁|바랍|\?|$)"
    r"|\b(?:what\s+do\s+you\s+think|thoughts\s+on|opinion|pros\s+and\s+cons|trade-?offs?|compare|evaluate|advise)\b",
    re.I,
)

EXPLAIN_CUE = re.compile(
    r"(?:설명해|설명\s*부탁|알려\s*줘|알려줘|알려\s*주세요|무슨\s*뜻|어떻게\s*(?:동작|작동|되어|돼|하)|왜\s*(?:그래|안|생겨|발생|그렇|이런)|고정되어\s*있|되어\s*있니|인가요|인지|뭐야|무엇)"
    r"|\b(?:explain|how\s+does|how\s+do|how\s+is|how\s+are|why\s+does|why\s+is|why\s+did|is\s+it|are\s+they|what\s+is|what\s+are|what\s+causes|does\s+it|can\s+it)\b",
    re.I,
)

NO_EDITS = re.compile(
    r"(?:코드|파일)\s*(?:변경|수정)\s*없이|(?:변경|수정)\s*없이\s*(?:의견|설명|답변|검토|분석|보고)|의견만|코드\s*(?:는|은)\s*(?:건드리지|수정하지|바꾸지)\s*마"
    r"|\b(?:without\s+(?:changing|modifying|editing)\s+(?:any\s+)?code|no\s+code\s+changes?|don['’]?t\s+(?:edit|modify|change)\s+(?:any\s+)?(?:code|files)|opinion\s+only|just\s+(?:give\s+me\s+)?(?:your\s+)?(?:thoughts|opinion|feedback))\b",
    re.I,
)

# The common Korean forms of "do not edit". The verb inside names no requested work.
EDIT_LIMIT_KO = re.compile(
    r"(?:(?:코드|파일)(?:은|는|을|를|도)?\s*)?(?:(?:수정|변경)(?:은|는|을|를|도)?\s*하|고치|건드리)지(?:는)?\s*"
    r"(?:마(?:세요|라|요)?|말고|말아\s*(?:줘요?|주세요))(?![가-힣])"
)
EDIT_REQUEST_KO = re.compile(
    r"고쳐|바꿔|(?:수정|변경|구현|개발|추가|개선|제거|삭제|적용|배포|업데이트|리팩[터토]링)(?:을|를|도)?\s*(?:진행\s*)?해"
)

OPINION = re.compile(r"의견|\b(?:opinion|thoughts|feedback)\b", re.I)
ADVICE_CHECK = " Check the conclusions against the code and report that check as the test evidence."
# Keyed by whether the user stated a limit on edits.
ADVICE_HINTS = {
    "limited": " The user wants advice without code or file changes. Do not edit files." + ADVICE_CHECK,
    "open": " The user asked for advice. Edit files only if the request asks for it." + ADVICE_CHECK,
}
ADVICE_VERBS = ("Code Review", "Verification", "Analysis")
# "빌드 상태 어때?" asks for a status, not for an opinion.
STATUS_ASK = re.compile(r"(?:상태|현황|상황|결과)(?:은|는|이|가)?\s*(?:좀\s*)?어때")
# After earlier work, only a request made entirely of these words points back at it.
# Any other word may name a new topic, so it does not count.
FOLLOW_UP = re.compile(
    r"(?:[\s.,!?？:;~\"'()-]"
    r"|(?:(?:이|그|저|위|앞|앞선|앞서|이런|그런|방금|지금|첫|두|세|번째|좀|그냥|다시|한번|간단히|짧게"
    r"|(?:이|그)?(?:거|것)|방식|방법|방안|방향|접근법?|제안|계획|내용|부분|변경\s*사항|작업"
    r"|의견|생각|검토|리뷰|분석|판단|비교|평가|장단점)"
    r"(?:해(?:\s*(?:줘요?|주세요))?|에\s*대(?:한|해서?)|은|는|이|가|을|를|의|에|도|만|으로|로)?"
    r"|해|해\s*줘|해\s*주세요|줘요?|주세요|세요|부탁(?:해요?|합니다|드립니다)?|말해|들려|어때요?|어떤지|어떨까요?"
    r"|나을까요?|좋을까요?|괜찮(?:아요?|을까요?)|맞아요?)(?=[\s.,!?？:;~\"'()-]|$)"
    r"|\b(?:opinion|thoughts?|feedback|review|compare|evaluate|advise|only|just|please|give|share|tell|me|your?|on|about|of|for"
    r"|the|this|that|these|those|it|above|first|second|third|approach|plan|proposal|option|idea|solution|changes?|work"
    r"|what|which|do|think|is|are|better|and|or|pros|cons|trade-?offs?)\b)*",
    re.I,
)

CASUAL = re.compile(
    r"^(?:/|\$|(?:안녕(?:하세요|하십니까)?|하이|고마워(?:요)?|감사(?:합니다|해요)?|수고(?:했어|하세요)?|오케이|알겠(?:어|습니다)|좋아(?:요)?|네|예|응|ㅇㅋ|hello|hi|hey|thanks|thank\s+you|ok|okay|got\s+it|sounds\s+good|nice|great|bye|goodbye)[!.,?~\s]*$)",
    re.I,
)

GREETING_PREFIX = re.compile(
    r"^(?:안녕(?:하세요|하십니까)?|고마워(?:요)?|감사(?:합니다|해요)?|thanks\b|thank\s+you\b|hello\b|hi\b)",
    re.I,
)

PROMPT_DRAFT = re.compile(
    r"^\$prompt-optimizer\b"
    r"|^(?:please\s+)?(?:rewrite|optimi[sz]e|improve|refine|draft|write)\s+"
    r"(?:(?:this|the|my|a|the\s+following)\s+)?prompt(?:\s*[:：\"'“‘]|\s+(?:for|to|only|so)\b|$)"
    r"|(?:^(?:(?:이|아래|다음)\s+)?프롬프트를?|프롬프트(?:만|로)|(?:하는|라는)\s+프롬프트를?)"
    r"\s*(?:(?:최적화|개선|작성|정리)해|다듬어|만들어)",
    re.I,
)

INSPECTION = re.compile(
    r"(?:연결|접속|상태|설치).{0,8}(?:점검|테스트|시험|확인)\s*(?:만)?\s*(?:해|$)"
    r"|\b(?:test|verify|check)\s+(?:the\s+)?(?:connection|status|setup|login)\b"
    r"|\bpantry\s+status\b"
    r"|\b(?:setup-global|doctor|autosave\s+--(?:enable|disable|account|inherit))\b",
    re.I,
)

# 하지 마, 해 주지 마, 하지 말아 줘 and 안 해도 돼 all decline. 해 주지 않는 describes a defect.
DECLINE_KO = r"(?:금지|말고|(?:하|해\s*주)지\s*(?:마|말아|않아도)|안\s*해(?:\s*줘)?도)"

OPT_OUT_MEMORY = re.compile(
    r"\b(?:local[- ]only|no\s+memory|without\s+memory|do\s+not\s+(?:use|access)\s+memory|don['’]?t\s+(?:use|access)\s+memory)\b"
    rf"|로컬(?:에)?서?만|메모리.{{0,8}}(?:사용|조회).{{0,5}}{DECLINE_KO}",
    re.I,
)

OPT_OUT_AUTOSAVE = re.compile(
    r"\b(?:read[- ]only|local[- ]only|no\s+(?:auto[- ]?save|memory|saving)|"
    r"(?:never|do\s+not|don['’]?t)\s+(?:save|store|auto[- ]?save)"
    r"|without\s+(?:saving|auto[- ]?sav(?:e|ing)))\b"
    r"|읽기\s*전용|로컬(?:에)?서?만"
    rf"|(?:저장|기억|기록|메모리).{{0,14}}(?:{DECLINE_KO}|제외|꺼\s*줘|끄고|없이)",
    re.I,
)

# These name what the work is about, such as a bug seen only locally. They refuse nothing.
# Match only clear cases. Anything else still counts as an opt-out.
DEFECT_KO = r"(?:버그|오류|에러|문제)"
READ_ONLY_KO = r"읽기\s*전용\s*(?:모드|계정|권한|파일|필드|화면|페이지|옵션)"
SUBJECT = re.compile(
    r"중복(?:된)?\s*(?:저장|실행|기록|호출)?\s*없이"
    r"|메모리\s*(?:누수|낭비|부족|초과|손상|오류|에러)(?:가|이|는|은|도)?\s*없이"
    r"|로컬(?:에)?서?만\s*(?:재현|발생|실패)(?:되|하)?(?:는|던|한|된)"
    rf"|로컬(?:에)?서?만\s*(?:나타나|생기|나|깨지)는\s+(?:\S+\s+){{0,2}}?{DEFECT_KO}"
    rf"|읽기\s*전용\s*{DEFECT_KO}|{READ_ONLY_KO}(?:의)?\s*{DEFECT_KO}"
    rf"|{READ_ONLY_KO}에서(?:만)?\s*(?:재현|발생|실패)(?:되|하)?(?:는|던|한|된)"
    rf"|{READ_ONLY_KO}(?:을|를)?\s*(?:구현|추가|개발|지원)"
    r"|\b(?:no|without)\s+(?:any\s+)?memory\s+(?:leaks?|errors?|overhead|corruption)\b"
    r"|\b(?:read|local)[- ]only\s+(?:(?:mode|account|file|field|view|page|option)\s+)?"
    r"(?:bugs?|issues?|errors?|failures?|crash(?:es)?)\b"
    r"|\b(?:implement|add|support)\s+(?:an?\s+|the\s+)?read[- ]only\s+(?:mode|accounts?|files?|fields?|views?|pages?)\b",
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

CONTINUATION = re.compile(
    r"(?:추천|제안|앞서|이어서|계속|그대로|그럼|위|모두|전부).{0,50}(?:진행|개발|구현|적용|수정|배포|처리)(?:해\s*(?:줘|주세요|라)?|해|하자|합니다)"
    r"|^(?:please\s+)?(?:continue|proceed|go\s+ahead|implement|apply|ship|deploy)\s+(?:with\s+)?(?:the\s+|your\s+|all\s+)?(?:[a-z0-9_-]+\s+){0,2}(?:plan|fix|recommendation|above|all|changes|work|tests?|it|them)\b",
    re.I,
)

# A bare approval names no work. It continues an earlier goal and never starts one.
APPROVAL = re.compile(
    r"(?:(?:응|네|예|좋아요?|그래요?|오케이|ok|okay|yes|sure)[\s,.!]+)?"
    rf"(?:(?:(?:이대로|그대로|계속|바로|그럼|(?:\S+\s+)?(?:의견|제안|계획|추천|말한|설명한)\s*대로)\s*)*진행\s*{REQUEST_END_KO}"
    rf"|(?:그렇게|이대로|그대로|계속|(?:\S+\s+)?(?:의견|제안|계획|추천|말한|설명한)\s*대로)\s*{REQUEST_END_KO}"
    r"|(?:please\s+)?(?:go\s+ahead|proceed|do\s+(?:it|that)|carry\s+on|continue)(?:\s+please)?)\s*(?:[.!,]|$)",
    re.I,
)
# Basic steps that also occur in small talk. They need a subject, an issue number or an earlier goal.
BASIC_WORK = re.compile(
    rf"(?:넣어|올려){REQUEST_SUFFIX_KO}|(?:커밋|푸시)(?:을|를)?\s*{REQUEST_END_KO}"
    r"|^(?:(?:ok|okay|yes|sure|please|now|then)[\s,.!]+)*"
    r"(?:(?:commit|push)(?:\s+(?:and|it|this|that|them|the|these|all|to)\b|\s*[.!]*$)|put\b.{1,60}\bback\b)",
    re.I,
)

# Capture only the requested edit, so a review subject such as "a fix" cannot set the action.
REVIEW_EDIT_KO = re.compile(
    r"리뷰.{0,58}?"
    rf"(고쳐{REQUEST_SUFFIX_KO}|(?:수정|변경)(?:을|도)?\s*(?:진행\s*)?{REQUEST_END_KO})"
)
REVIEW_EDIT_EN = re.compile(
    r"\breview\b.{0,58}?\b(?:and|then)\s+(?:please\s+)?(fix|repair|resolve|change|modify|update|patch)\b", re.I
)
HANDOFF_REQUEST = re.compile(
    rf"{HANDOFF_KO}(?:를)?\s*(?:(?:문서(?:를)?\s*)?(?:작성|저장|준비)\s*)?{REQUEST_END_KO}"
    r"|^(?:please\s+)?(?:prepare|write|create|save)\s+(?:(?:a|the)\s+)?hand[- ]?off\b",
    re.I,
)

# "Can you fix it?" asks for the work. The verb itself must be a development action.
POLITE_REQUEST = re.compile(
    r"(?:고쳐|바꿔|(?:수정|변경|구현|개발|추가|개선|제거|삭제|적용|배포|리뷰|점검|검증|리팩[터토]링|업데이트)"
    r"(?:을|를)?\s*(?:진행\s*)?해)\s*"
    r"(?:줄래요?|줄\s*수\s*있(?:어요?|나요?|니|을까요?|습니까)|주실\s*수\s*있(?:어요?|나요?|을까요?|습니까)"
    r"|주실래요?|주시겠(?:어요?|습니까)|주겠(?:어요?|니))\s*[?？]\s*$"
    r"|^(?:can|could|would|will)\s+you\s+(?:please\s+)?(?:fix|repair|resolve|review|refactor|implement|build|develop"
    r"|create|add|update|change|modify|patch|remove|delete|improve|optimi[sz]e|migrate|deploy|release)\b",
    re.I,
)
AUTOSAVE_REQUEST = re.compile(
    rf"자동\s*저장(?:을|도)?\s*{REQUEST_END_KO}|^(?:please\s+)?auto[- ]?save(?:\s+(?:this|it))?\s*[.!]*$", re.I
)

HANDOFF_WORK = re.compile(
    rf"(?:{HANDOFF_KO}|인계\s*받|넘겨\s*받)"
    r".{0,58}(?:진행|재개|시작|계속|이어\s*서?\s*작업|처리)"
    rf"(?:{REQUEST_END_KO}|부탁)"
    r"|(?:작업|개발)(?:을|은)?\s*(?:이어\s*가|계속해|재개해)"
    r"|^(?:please\s+)?(?:take\s+over\s+from|resume\s+(?:the\s+)?(?:work|implementation|development)\b"
    r"|(?:continue|proceed|resume|pick\s+up)\s+(?:from|with)\s+(?:the\s+)?(?:\w+\s+)?hand[- ]?off\b)"
    r"|\bhand[- ]?off\b.{0,54}\b(?:and|then)\s+(?:proceed|resume|continue|implement)\b",
    re.I,
)
SYMPTOM = re.compile(
    r"(?:여전히|아직|계속|다시)?.{0,10}(?:안\s*(?:돼|되네|된다|되는데|바뀌|나와|떠)|작동하지\s*않|실패하네|멈췄)"
    r"|\b(?:still (?:fails?|broken)|(?:doesn['’]?t|won['’]t|isn['’]t) (?:work|change|updat|run)\w*)\b",
    re.I,
)

VERSION_TARGET = re.compile(r"\b(?:beta\.|v|\d+\.\d+\.)\d+", re.I)

PROHIBITED_HEAD = re.compile(
    r"^(?:(?:수정|변경|구현|실행|작업)(?:\s*(?:은|는|을|를|도))?\s*하지\s*마|(?:don['’]?t|do\s+not)\s+(?:edit|modify|change|implement|run)\b)",
    re.I,
)


def detect_lang(text):
    return "ko" if isinstance(text, str) and re.search(r"[가-힣]", text) else "en"


def is_inspection(text):
    if not isinstance(text, str):
        return False
    head = " ".join(text.strip().splitlines()[0][:480].split()) if text.strip() else ""
    return bool(head and INSPECTION.search(head))


def is_prompt_draft(text):
    if not isinstance(text, str) or not text.strip():
        return False
    line = " ".join(text.strip().splitlines()[0][:180].split())
    return bool(PROMPT_DRAFT.search(line))


def _without_subject(text):
    # A line break keeps the words on either side from joining into an opt-out.
    return SUBJECT.sub("\n", " ".join(text.split()))


def opt_out_memory(text):
    return bool(isinstance(text, str) and OPT_OUT_MEMORY.search(_without_subject(text)))


def opt_out_autosave(text):
    return bool(isinstance(text, str) and OPT_OUT_AUTOSAVE.search(_without_subject(text)))


def opt_out_title(text):
    if not isinstance(text, str):
        return False
    head = " ".join(text[:480].split())
    tail = " ".join(text[-480:].split()) if len(text) > 480 else ""
    return bool(OPT_OUT_TITLE.search(head) or (tail and OPT_OUT_TITLE.search(tail)))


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


def _pick(table, text, lang):
    idx = 1 if lang == "ko" else 2
    for pattern, ko, en in table:
        if re.search(pattern, text, re.I):
            return ko if idx == 1 else en
    return None


def _compose(lang, issue, domain, action):
    if not domain:
        return (issue + action).strip()
    if action.lower().startswith(domain.lower() + " "):
        return (issue + action).strip()
    if issue and action in ("코드 리뷰", "Code Review"):
        return (issue + action).strip()
    return f"{issue}{domain} {action}".strip()


def _topic_lookup(line, lang, issue):
    topic = _pick(TOPICS, line, lang) or ""
    has_plan = bool(re.search(PLAN, line, re.I))
    plan_word = ("계획" if lang == "ko" else "Plan") if has_plan else ""
    subject = " ".join(filter(None, (topic, plan_word)))
    if not subject and not issue:
        return None
    suffix = "확인" if lang == "ko" else "Check"
    return " ".join(filter(None, (issue.strip(), subject, suffix)))


def _inquiry_title(line, lang, issue, domain, kind):
    if topic := _topic_lookup(line, lang, issue):
        return topic
    if kind == "analysis":
        verb = "검토" if lang == "ko" else "Review"
    elif EXPLAIN_CUE.search(line) and not LOOK_CUE.search(line) and not re.search(r"확인|고정되어\s*있|되어\s*있니|\bcheck\b", line, re.I):
        verb = "설명" if lang == "ko" else "Explanation"
    else:
        verb = "확인" if lang == "ko" else "Check"
    if domain or issue:
        return _compose(lang, issue, domain, verb)
    return None


def _chat(lang="en", no_mem=False, no_save=False, no_title=False):
    return SimpleNamespace(
        tier="chat", lang=lang, title=None, dev=False,
        opt_out_memory=no_mem, opt_out_autosave=no_save, opt_out_title=no_title,
        continuation=False,
    )


def _advice(limit, text, issue, lang, continuing):
    """The hint key when a request asks for advice on the project, else an empty string."""
    about = issue or _pick(DOMAINS, text, lang) or (continuing and FOLLOW_UP.fullmatch(text))
    if not about or STATUS_ASK.search(text) or (limit == "limited" and EDIT_REQUEST_KO.search(text)):
        return ""
    if ANALYSIS_CUE.search(text) or OPINION.search(text):
        return limit
    # The words for the limit are gone, so any verb left is requested work.
    verbs = {en for pattern, _, en in VERBS if re.search(pattern, text, re.I)}
    return limit if verbs and verbs <= set(ADVICE_VERBS) and not EXPLAIN_CUE.search(text) else ""


def classify(text, continuing=False, _tail=True):
    """Classify a prompt into chat, lookup, analysis or dev with a safe bilingual title."""
    if not isinstance(text, str) or not text.strip():
        return _chat()
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    prefix = text.lstrip()[:480].strip()
    head = " ".join(prefix.split())
    first_line = " ".join(prefix.splitlines()[0][:200].split())
    lang = detect_lang(first_line)
    no_mem = opt_out_memory(text)
    no_save = opt_out_autosave(text)
    no_title = opt_out_title(text)

    if not head or CASUAL.fullmatch(head) or first_line.startswith(("/", "$")):
        return _chat(lang, no_mem, no_save, no_title)
    if is_prompt_draft(text):
        # A title instruction inside a draft applies to its recipient.
        return _chat(lang, no_mem, no_save, False)
    if is_inspection(text):
        return _chat(lang, no_mem, no_save, no_title)
    if PROHIBITED_HEAD.search(first_line):
        # "수정하지 마. 로그인 설계만 검토해줘" still asks for advice after the limit.
        rest = " ".join(re.sub(r"^[^.!,\n]*[.!,\n]?", "", prefix).split())
        rest = OPT_OUT_AUTOSAVE.sub("", OPT_OUT_MEMORY.sub("", rest))
        issue = issue_number(rest)
        advice = _advice("limited", rest, issue, lang, continuing)
        if not advice:
            return _chat(lang, no_mem, no_save, no_title)
        name = None if no_title else (_inquiry_title(rest, lang, issue, _pick(DOMAINS, rest, lang), "analysis")
                                      or ("설계 검토" if lang == "ko" else "Design Review"))
        return SimpleNamespace(tier="analysis", lang=lang, title=name, dev=False,
                               opt_out_memory=no_mem, opt_out_autosave=no_save,
                               opt_out_title=no_title, continuation=False, advice=advice)
    # Bare single-line greeting with no follow-up work (e.g. "안녕하세요", "alpha 안녕?").
    if len(lines) <= 1 and GREETING_PREFIX.search(first_line) and not (DEV_FRAMING.search(first_line) or LOOK_CUE.search(first_line)):
        return _chat(lang, no_mem, no_save, no_title)
    if len(lines) <= 1 and re.search(r"(?:^|\s)(?:안녕|hello|hi|thanks)\s*[?!.]*$", first_line, re.I):
        return _chat(lang, no_mem, no_save, no_title)

    limited = ""
    if lang == "ko" and EDIT_LIMIT_KO.search(OPT_OUT_TITLE.sub("", head)):
        first_line = " ".join(EDIT_LIMIT_KO.sub(" ", first_line).split())
        limited = _advice("limited", OPT_OUT_AUTOSAVE.sub("", OPT_OUT_MEMORY.sub("", first_line)),
                          issue_number(first_line), lang, continuing)
    topic_line = OPT_OUT_AUTOSAVE.sub("", OPT_OUT_MEMORY.sub("", first_line))
    issue = issue_number(first_line)
    domain = _pick(DOMAINS, topic_line, lang)
    action = _pick(VERBS, topic_line, lang) or _pick(VERBS, first_line, lang)
    no_edits = bool(limited or NO_EDITS.search(head))
    is_polite = bool(POLITE_REQUEST.search(first_line))
    is_question = bool(re.search(r"[?？]\s*$", first_line)) and not is_polite
    is_analysis = bool(ANALYSIS_CUE.search(head))
    is_explain = bool(EXPLAIN_CUE.search(first_line))
    is_lookup = bool(LOOK_CUE.search(first_line))

    # Explicit non-editing opinion/review/discussion requests stay in analysis (Tier 2).
    # A limit on edits is not a refusal to save. Advice on the project can still be recorded.
    if no_edits:
        # "의견만" states the limit and also asks for the opinion.
        subject = NO_EDITS.sub(lambda m: " 의견 " if OPINION.search(m[0]) else " ", topic_line)
        name = None if no_title else (_inquiry_title(first_line, lang, issue, domain, "analysis")
                                      or ("설계 검토" if lang == "ko" else "Design Review"))
        return SimpleNamespace(tier="analysis", lang=lang, title=name, dev=False,
                               opt_out_memory=no_mem, opt_out_autosave=no_save,
                               opt_out_title=no_title, continuation=False,
                               advice=_advice("limited", subject, issue, lang, continuing))

    # A fresh handoff can start work without previous turn state or a version number.
    # Keep the title independent of the prior client, author and any quoted text.
    resume = bool(HANDOFF_WORK.search(first_line))
    if (not is_question and not is_analysis and (resume or HANDOFF_REQUEST.search(first_line))
            and not re.search(r"(?:진행|작업|재개|인계|핸드\s*오프)(?:은|는|을|를)?\s*(?:하지\s*마|(?:하지\s*)?말고|금지)"
                              r"|\b(?:do not|don['’]?t|never)\s+(?:proceed|continue|resume|take over)\b", head, re.I)):
        if resume:
            name = "인수인계 작업 재개" if lang == "ko" else "Resume Work"
        else:
            name = "핸드오프 작성" if lang == "ko" else "Prepare Handoff"
        return SimpleNamespace(tier="dev", lang=lang, title=None if no_title else name, dev=True,
                               opt_out_memory=no_mem, opt_out_autosave=no_save,
                               opt_out_title=no_title, continuation=resume)

    # A design review needs no stated limit on edits.
    advice = _advice("open", topic_line, issue, lang, continuing) if is_analysis else ""

    # Pure explanation or interrogative questions (not explicit dev commands) -> lookup/analysis.
    if (is_question or (is_explain and not is_polite and not re.search(r"\b(?:fix|implement|refactor|review|deploy|add|update|change)\b|수정|구현|리팩터링|배포|변경|추가", first_line, re.I))):
        if is_analysis:
            tier = "analysis"
            name = None if no_title else (_inquiry_title(first_line, lang, issue, domain, "analysis")
                                          or ("설계 검토" if lang == "ko" else "Design Review"))
        else:
            tier = "lookup"
            name = None if no_title else _inquiry_title(first_line, lang, issue, domain, "lookup")
        if name or domain or issue:
            return SimpleNamespace(tier=tier, lang=lang, title=name, dev=False,
                                   opt_out_memory=no_mem, opt_out_autosave=no_save,
                                   opt_out_title=no_title, continuation=False, advice=advice)
        return _chat(lang, no_mem, no_save, no_title)

    # Development requests (Tier 3) take priority over look-up when both match
    # (e.g. "Review PR #23", "PR #23 점검해 줘").
    if not action and not is_analysis and (project := PROJECT_WORK_KO.search(first_line)):
        domain, action = "프로젝트", "연결" if project[1] else "생성"
    if action and (is_polite or DEV_FRAMING.search(first_line)):
        if domain or issue:
            name = None if no_title else _compose(lang, issue, domain, action)
            return SimpleNamespace(tier="dev", lang=lang, title=name, dev=True,
                                   opt_out_memory=no_mem, opt_out_autosave=no_save,
                                   opt_out_title=no_title, continuation=False)
        if action in ("코드 리뷰", "Code Review"):
            edit = REVIEW_EDIT_KO.search(first_line) or REVIEW_EDIT_EN.search(first_line)
            if edit:
                action = _pick(VERBS, edit[1], lang)
        if action in ("오류 수정", "Bug Fix", "리팩터링", "Refactor", "구현", "Implementation", "배포", "Release", "변경", "Update"):
            name = None if no_title else action
            return SimpleNamespace(tier="dev", lang=lang, title=name, dev=True,
                                   opt_out_memory=no_mem, opt_out_autosave=no_save,
                                   opt_out_title=no_title, continuation=False)

    # A request to save verified work can stand alone. It keeps the current title.
    if AUTOSAVE_REQUEST.search(first_line) and not (is_question or no_save or no_mem):
        return SimpleNamespace(tier="dev", lang=lang, title=None, dev=True, opt_out_memory=False,
                               opt_out_autosave=False, opt_out_title=no_title, continuation=True)

    # Development continuation ("추천한 방식으로 진행해줘", "그럼 beta.10은...", "Continue the plan").
    basic = BASIC_WORK.search(first_line) and (domain or issue or continuing)
    approval = continuing and APPROVAL.match(first_line)
    if (basic or approval
            or (CONTINUATION.search(first_line) and (continuing or VERSION_TARGET.search(first_line)))):
        name = None
        if not (no_title or approval) and (domain or issue or action):
            name = _compose(lang, issue, domain, action or ("작업" if lang == "ko" else "Work"))
        return SimpleNamespace(tier="dev", lang=lang, title=name, dev=True,
                               opt_out_memory=no_mem, opt_out_autosave=no_save,
                               opt_out_title=no_title, continuation=True)

    # Analysis / design discussion without edits (Tier 2).
    if is_analysis and (domain or issue or action):
        name = None if no_title else (_inquiry_title(first_line, lang, issue, domain, "analysis")
                                      or ("설계 검토" if lang == "ko" else "Design Review"))
        return SimpleNamespace(tier="analysis", lang=lang, title=name, dev=False,
                               opt_out_memory=no_mem, opt_out_autosave=no_save,
                               opt_out_title=no_title, continuation=False, advice=advice)

    # Look-up requests ("업그레이드 계획 확인해서 보고해", "Check the release plan", "PR #23 확인해 줘").
    if is_lookup or (domain and SYMPTOM.search(first_line)):
        name = None if no_title else _inquiry_title(first_line, lang, issue, domain, "lookup")
        if name:
            return SimpleNamespace(tier="lookup", lang=lang, title=name, dev=False,
                                   opt_out_memory=no_mem, opt_out_autosave=no_save,
                                   opt_out_title=no_title, continuation=False)

    # Multi-line prompt with pasted context first and an explicit request on the final line.
    if _tail and len(lines) > 1:
        tail = classify(lines[-1], continuing=continuing, _tail=False)
        if tail.tier != "chat":
            return SimpleNamespace(
                tier=tail.tier, lang=tail.lang,
                title=None if no_title else tail.title,
                dev=tail.dev,
                opt_out_memory=no_mem or tail.opt_out_memory,
                opt_out_autosave=no_save or tail.opt_out_autosave,
                opt_out_title=no_title or tail.opt_out_title,
                continuation=tail.continuation, advice=getattr(tail, "advice", ""),
            )

    return _chat(lang, no_mem, no_save, no_title)


def _saves_advice(info):
    return "" if info.opt_out_memory or info.opt_out_autosave else getattr(info, "advice", "")


def saves(info):
    """Whether a prompt can lead to a record. Opt-outs of development requests are checked separately."""
    return bool(info.dev or _saves_advice(info))


def advice_hint(info):
    """Keep advice from turning into edits where the development workflow starts for it."""
    return ADVICE_HINTS.get(_saves_advice(info), "")


def dev_intent(text):
    """Return a safe bilingual title for recognized Tier 3 development prompts, else None."""
    info = classify(text)
    return info.title if info.dev else None


def lookup_title(text):
    """Return a safe bilingual title for Tier 1/2 lookup or analysis prompts, else None."""
    info = classify(text)
    return info.title if info.tier in ("lookup", "analysis") else None
