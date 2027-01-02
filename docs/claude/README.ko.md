# Zeta4G Pantry · Claude Code

[English](README.md) · [플러그인](../../plugins/claude/zeta4g-pantry/) · [저장소 안내](../../README.ko.md)

**버전 `0.7.0`** · Claude Code 2.1.357+, Git, Python 3.11 이상

[플러그인을 갱신](#갱신과-제거)할 때 기존 전역 연결과 OAuth를 유지하세요.
개인 쓰기용은 [계정에서 개인 폴더와 GitHub 소유자를 한 번 승인](../account-repositories.ko.md)하세요.
첫 체크포인트에서 제목을 붙일 수 있고 `pantry_connect`를 지원하면 미등록
저장소에 빈 개인 프로젝트를 만들어 연결합니다. 별도 프로필은 아래에서 직접 등록하세요.

[다른 앱에서 작업 이어가기와 이전 세션 확인](../registrations.ko.md#다른-앱에서-작업-이어가기) · [작업 기록과 저장 제외](../personal-autosave.ko.md)

**Pantry 0.7.0은 [기억 도구 v2](../memory.ko.md)와 작업 기록을 사용합니다.**
0.6.2는 요약을 저장했습니다. 원격 메모리를 쓴다면 Pantry를 갱신하기 전에
Base·MCP·`z4g`를 2.0.0으로 맞추세요.

## 설치하기

새 프로필에서는 [검증한 `v0.7.0` 원본](../../README.ko.md#설치-원본)의 루트로 이동하세요.
로컬 마켓플레이스는 저장소의 코드를 직접 읽을 수 있습니다.
기존 프로필에 같은 이름의 `zeta4g` 마켓플레이스를 중복 등록하지 마세요.

```sh
claude plugin validate .claude-plugin/marketplace.json --strict
claude plugin validate plugins/claude/zeta4g-pantry --strict
claude plugin marketplace add "$PWD"
claude plugin install zeta4g-pantry@zeta4g --scope user
claude plugin details zeta4g-pantry@zeta4g
```

활성 설치본 하나에 스킬 5개와 이벤트 8종의 훅 명령 9개가 있는지 확인하세요. `/hooks`에서
명령을 검토하고 Claude Code를 다시 여세요. MCP 서버는 별도로 관리합니다.

## 작업 경로와 전역 스킬 연결하기

작업할 Git 저장소에서 `/zeta4g-pantry:setup`을 실행해 먼저 아래와 같이 요청하세요.

> alpha 프로젝트에 이 작업 경로를 등록할 설정을 보여 줘.
> 표시명은 Example, 기기 별칭은 workstation으로 하고 로컬 체크포인트만 사용해.

기본값은 로컬 전용입니다. 제목 자동 지정은 등록할 때 `--auto-title`로 선택하거나
기존 등록 경로에서 `manage.py titles --auto [--preserve] --apply`로 바꿀 수 있습니다.
등록된 저장소의 질문, 검토, 짧은 답도 같은 작업 절차를 따릅니다. 요청한
검토 범위와 실행 권한은 유지됩니다. 기본 `replace`
모드는 기존 제목을 바꿀 수 있습니다. 이후 Claude Code가 제목 변경을 알려 오면
다음 요청에서 새 제목을 제안할 수 있습니다. 기존 제목과 이후 수정한 제목을
보호하려면 `--preserve`를, 기본값으로 돌아가려면 `--replace`를 사용하세요.
`stage="protect"`로 한 대화의 제목만 보호할 수도 있습니다. Git 저장소 밖에서 시작한
대화는 첫 줄에 등록한 개인 프로젝트 이름이 하나만 있을 때 그 표시명을 씁니다. 제목이
붙어도 프로젝트가 선택되거나 메모리 권한이 생기지는 않습니다.

연결된 Git 작업 트리(worktree)는 따로 등록하지 않아도 주 저장소의 등록과 자동 승인을
따릅니다. Claude Code가 만든 작업 트리도 같습니다. 설정을 다르게 하려는 작업 트리만
`--worktree-of`로 주 저장소를 지정해 등록하세요. 대화 도중 작업 트리로 옮기면 다음
요청부터 메모리를 쓸 수 있습니다. 그 작업 트리에서만 자동 승인을 끄려면 거기서
`updates --ask` 또는 `autosave --disable --apply`를 실행하세요.

전역 연결은 같은 스킬에 따로 요청하면 됩니다.

> 이 기기의 Claude Code 전역 pantry 연결을 미리 보여 줘.

각 미리보기를 확인하고 원하는 변경만 적용하세요. 사용자 설정은 기본 프로필에서
`~/.config/zeta4g-pantry/claude-policy.json`과 `~/.claude/skills/pantry/SKILL.md`에
분리됩니다. 별도 프로필은 `$CLAUDE_CONFIG_DIR/zeta4g-pantry/claude-policy.json`에
경로를 따로 등록합니다. 기존에 직접 작성한 스킬은 덮어쓰지 않습니다. `/pantry`는 활성화된
`zeta4g-pantry:handoff`에 한 번만 위임합니다. `/zeta4g-pantry:doctor`에서
`global_skill=linked`와 `duplicate_plugins=false`를 확인하세요.
`/zeta4g-pantry:status`로 미확인 작업을 볼 수 있습니다.
`/zeta4g-pantry:sample`로 [질문·답변 표본](../memory.ko.md#pantry-질문답변-표본)을 직접 요청할 수 있습니다.

## 기존 OAuth 연결 사용하기

Claude Code의 사용자 범위 `my-zeta4g`와 로그인 상태를 유지하세요. `/mcp`에서
연결을 확인한 다음 작업할 저장소에서 `/zeta4g-pantry:setup`에 요청합니다.

> 기존 OAuth를 그대로 쓰고 이 저장소에서 Pantry와 제목 자동 지정을 켤 설정을
> 미리 보여 줘. 프로젝트는 alpha, 표시명은 Example, 기기 별칭은 claude-workstation,
> 개인 메모리는 읽기 전용으로 해 줘.

터미널에서는 `claude plugin list --json`으로 활성 사용자 설치본의 `installPath`를
확인하고 그 절대 경로를 `PANTRY`로 지정합니다. 프로젝트와 표시명, 기기 별칭을
승인된 값으로 바꿔 미리보기를 실행하세요.

```sh
python3 -I -B "$PANTRY/hooks/manage.py" setup --project alpha --label Example --device claude-workstation --memory-scope personal --mode read --auto-title
```

확인 후 같은 명령에 `--apply`를 추가합니다. Claude Code를 다시 열고
`/zeta4g-pantry:doctor`에서 `transport=oauth`, `memory_scope=personal`,
`duplicate_plugins=false`를 확인하세요. 추가 옵션을 검증한 연결은
`oauth_options_pinned=true`입니다. 기본 OAuth만 쓰던 beta.7 연결은 기존
등록을 유지하며 이 항목이 `false`입니다. 진단은 로컬 설정만 확인합니다.

HTTPS `/oauth/mcp`에서 [Claude Code의 OAuth 옵션](https://code.claude.com/docs/en/mcp#use-pre-configured-oauth-credentials)
`oauth.clientId`와 `oauth.callbackPort`를 각각 또는 함께 사용할 수 있습니다.
클라이언트 ID는 영문자, 숫자, `._:~-`로 구성된 1~128자이며 포트는 1~65535 사이
정수입니다. 선택적으로 허용하는 헤더는 `X-Zeta4G-Memory-Consent: read-write`
하나입니다. 로그인 시 동의를 요청하는 용도이며 쓰기는 서버 권한과 별도 승인이
필요합니다. 인증 정보 직접 입력, 다른 헤더, 동적 명령과 메타데이터 주소 재정의는
허용하지 않습니다. 등록한 연결이 달라지면 메모리 호출을 중단하고 설정을 확인하세요.

등록한 저장소에서 “테스트 코드를 리뷰해 줘”처럼 바로 요청하세요. 세션 시작 훅은
기존 작업 정보를 전달하고 요청 훅이 `handoff`에 한 번만 위임합니다. `/pantry`를
따로 실행할 필요가 없습니다. 같은 요청이 재전달되거나 대화를 압축·재개해도
앞선 진행 기록을 재사용합니다. 새 요청마다 계정 모드와 프로젝트 권한을 다시
확인합니다. 미확인 경로와 로컬 전용 경로에서는 메모리 호출을 차단하고
[거절한 이유](../denial-reasons.ko.md)와 다음에 할 일을 알려 줍니다.
자동 연결에서 계정 규칙 확인이 필요하면 먼저 빈 인자로 한 번 조회합니다.
조건을 충족한 경우에만 GitHub와 저장소 등록을 한 번씩 확인합니다.

## 원격 메모리 사용하기

기존 사용자 범위 `my-zeta4g`가 없을 때만 아래 예시를 사용하세요.
직접 관리하는 HTTPS 주소로 바꿔 등록하고 `/mcp`에서 해당 계정으로 인증합니다.

```sh
claude mcp add --scope user --transport http my-zeta4g https://memory.example.invalid/oauth/mcp
```

작업 경로 등록 시 `--memory-scope personal` 또는 별도로 승인된
`--memory-scope shared`를 선택하세요. 기본 권한은 읽기이며 쓰기는
`--mode write`로 별도 설정합니다. 계정 모드와 프로젝트 권한이 맞을 때만
조회합니다. `project` 없이 `memory_brief`를 호출한 뒤 프로젝트를 지정해 확인합니다.
수동 저장은 프로젝트, 범위와 내용을 건별로 승인합니다. `ids=[id]`로 `memory_get`을
호출해 내용과 근거, 원래 세션 연결 여부를 확인합니다. 작업 키가 없는 수동·공유
지식은 세션 없이 저장합니다.

개인 쓰기 경로에서는 요청 원문, 응답, 도구 입력과 결과, 작업 보고가 기본
[기록 대상](../personal-autosave.ko.md)입니다. 전송기가 세션을 관리하며
계정의 저장소 연결과 작업 기록·비밀 권한이 있는 별도 `z4g` 로그인이 필요합니다.
요청별로 “저장하지 마” 또는 “로컬에서만”을 지정할 수 있습니다.
경로별로 끄려면 `autosave --disable --apply`를 쓰고 계정 설정과 프로젝트 제외는
`autosave --account`로 확인하세요. Claude Code가 로컬 보고 명령 실행 전에
질문할 수 있습니다. 보고가 없어도 해당 차례가 기록될 수 있습니다.
`doctor --json`으로 사유별 건수를 확인할 수 있고 전송 장애 중에도 작업을 계속합니다.

로컬 브리지의 [연결 조건](README.md#optional-zeta4g-memory)도 확인하세요.

## 개인 기록 수정

고칠 내용을 요청하면 Pantry가 기록을 읽고 `action=edit`로 `memory_revise`를 보낸 뒤 새 ID를
확인합니다. 바뀌기 전 기록은 서버에 남습니다. 매번 묻지 않게 하려면 저장소에서
`manage.py updates --auto`를 한 번 실행하세요. 연결된 작업 트리에도 적용됩니다.
그 밖의 곳에서 작업하거나 서버가 바뀌면 다시 묻습니다. 개인 기록만 수정할 수 있습니다.
계정으로 연결한 저장소에서는 매번 현재 연결값과 수정 승인을 확인합니다.
[메모리 작업 안내](../memory.ko.md)를 참고하세요.

## 갱신과 제거

마켓플레이스가 검증한 릴리스 커밋을 가리키는지 확인하세요.
`claude plugin update zeta4g-pantry@zeta4g --scope user`로 갱신하고
훅을 검토한 뒤 다시 여세요. 전역 연결을 다시 실행할 필요가 없습니다.
제거 전에는 미확인 작업을 정리하고 설정 스킬에서 전역 연결 복원을 요청하세요.
데이터를 남기려면 `claude plugin uninstall zeta4g-pantry@zeta4g --scope user --keep-data`를
사용합니다. 별도 경로 정책은 유지됩니다.

[검증 명령](README.md#verify-in-disposable-profiles)은 임시 프로필을 사용합니다.
실제 CLI와 OpenSSL로 만든 로컬 HTTPS 서버 및 stdio 모의 서버를 사용해
OAuth 옵션 유지, 훅 전달과 조회를 검증합니다. 브라우저 로그인, 토큰 교환과
운영 메모리 접속은 시험하지 않습니다.
