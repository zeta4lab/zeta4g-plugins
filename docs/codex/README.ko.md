# Zeta4G Pantry · Codex

[English](README.md) · [설치 시연](demo.md) · [연결 설정](connections.md) · [복구 절차](lifecycle.md)

오늘 내린 결정을 넣어 두고, 다음 작업 때 꺼내 쓰세요. Codex에서 어디까지
작업했고 어떤 테스트가 남았는지 기록하고, 다음 세션에서 프로젝트별로
확인할 수 있습니다.

**버전 `0.6.2`** · Codex CLI · Git · Python 3.11 이상

Linux와 Apple Silicon macOS를 대상으로 개발 중입니다.
[검증 범위](testing.md)를 확인하세요. 장기 기억을 사용하려면 본인이
관리하는 Zeta4G가 필요합니다. 플러그인에는 데이터베이스, 서비스 계정,
기본 접속 주소나 라이선스 키가 들어 있지 않습니다.

개인 OAuth 쓰기용은 [계정에서 개인 폴더와 GitHub 소유자를 한 번 승인](../account-repositories.ko.md)하세요.
`pantry_connect`를 지원하면 첫 요청에서 기존 연결을 찾거나 빈 개인
프로젝트를 만들어 연결하고 스레드 제목도 갱신합니다.
기존 전역 검사기 갱신 방법도 안내합니다. 로컬·읽기·공유 경로는 아래에서 직접 등록하세요.

[다른 앱에서 작업 이어가기와 이전 세션 확인](../registrations.ko.md#다른-앱에서-작업-이어가기) · [작업 기록과 저장 제외](../personal-autosave.ko.md)

**이 개발본은 [기억 도구 v2](../memory.ko.md)와 작업 기록을 사용합니다.**
서버와 `z4g`, Pantry를 함께 전환하세요. 공개된 0.6.2는 요약을 저장합니다.

## 한 세션에서 다음 세션까지

```mermaid
flowchart LR
    Start["1 · 세션 시작<br/>프로젝트 확인과 작업 재개"] --> Title["2 · 채팅 제목<br/>선택한 제목 설정 적용"]
    Title --> Work["3 · 개발 관리<br/>구현과 테스트, 변경 검토"]
    Work <--> Context["4 · 컨텍스트 관리<br/>중단과 압축 후 복구"]
    Work --> End["6 · 세션 마무리<br/>검증 결과와 다음 작업 정리"]
    Memory[("5 · Zeta4G MCP<br/>검토한 작업 기록")] -->|조회| Start
    End -->|승인 후 저장하고 다시 확인| Memory
```

[훅 명령 10개](lifecycle.md)가 이벤트 9종을 처리합니다. 변경 후 기기마다
`/hooks`에서 Bash 검사를 포함한 10개 명령을 검토한 뒤 다시 신뢰하고
새 세션을 여세요. 자동 제목 `titles --auto`의 기본값은 `replace`입니다.
기존 제목과 이후 편집을 보호하려면 `--preserve`를 붙이세요.

질문과 검토를 포함해 모든 요청이 같은 절차를 따릅니다. 첫 요청 전에
[작업 기록 정책](../personal-autosave.ko.md)을 확인하세요. 전송되지 않아도 작업은 계속합니다.

요청을 받으면 [handoff](lifecycle.md#automatic-prompt-optimization)가
목표와 제약, 완료 기준을 내부에서 한 번 정리합니다. 전역 `pantry`를 함께
사용할 때도 같은 요청을 다시 정리할 필요가 없습니다. “이 프롬프트만
다듬어 줘”라고 하면 안에 적힌 작업은 실행하지 않고 초안만 돌려줍니다.

정책 버전 2에서는 직접 호출할 때의 [기억 범위](connections.md#manual-memory-scopes)를
경로별로 지정합니다. 같은 사용자가 여러 기기에서 한 프로젝트를 이어 쓸 때는
`--memory-scope personal`을 사용합니다. 기기별 별칭과 세션은 구분합니다.

| 경로 설정 | 서버 모드 | 맥락·검색 | 승인된 저장 |
| --- | --- | --- | --- |
| `personal` | `personal` | `shared=false` | `scope=personal` |
| `shared` | `shared` | `shared=true` | `scope=shared` |
| `local` | 확인 안 함 | 호출 안 함 | 로컬 체크포인트만 |

서버와 CLI, 플러그인을 기억 도구 v2로 함께 전환하세요. 매 턴 `project` 없이
`memory_brief`로 모드와 현재 권한을 확인한 뒤 프로젝트와 범위를 지정해 호출합니다.
모드가 다르거나 확인할 수 없으면 후속 호출을 막습니다. 검색 후보는
`memory_get`으로 원본 프로젝트·ID·활성 상태·범위를 확인한 뒤 사용합니다.
기존 기록의 공개 범위는 유지합니다.

## 처음 설치하기

1. **플러그인을 설치합니다.** `plugins/codex/zeta4g-pantry`가 있는 저장소의
   최상위 폴더에서 실행하세요. 먼저 시험하려면 `python3 -B -m tests.codex.install`로
   임시 프로필에 설치해 볼 수 있습니다.

   ```sh
   codex plugin marketplace add "$PWD"
   codex plugin add zeta4g-pantry@zeta4g
   ```

   GitHub 기본 브랜치에 이 버전이 반영된 뒤에는 첫 줄 대신
   `codex plugin marketplace add zeta4lab/zeta4g-plugins`를 사용할 수 있습니다.
   한 프로필에서는 GitHub 배포본 `zeta4g-pantry@zeta4g` 한 개만 켜세요.
   `zeta4g-local`은 별도의 개발 사본이며 메모리 저장 위치를 뜻하지 않습니다.
   기존 사본에서 끝내지 못한 인수인계가 있다면 확인하고, 사용 중인 정책과
   체크포인트를 백업한 뒤 전환하세요. 설치 전환이 로컬 기록을 옮기지는 않습니다.

2. **메모리를 준비합니다.** 내 컴퓨터에 새로 설치할 때는
   [Homebrew 설치와 Base 등록](homebrew.md)을 따릅니다. 처음 설치한
   Base에서 `z4g setup`으로 등록하고 `z4g setup --status`로 확인한 뒤
   데이터베이스와 메모리 서비스를 구성합니다. 직접 운영하는 원격 서버가
   있다면 [HTTPS 연결](connections.md#your-own-remote-server)을 선택할 수 있습니다.

3. **Codex에 연결합니다.** [연결 예시](connections.md)에 따라 사용자
   설정에 메모리 전용 `my-zeta4g`를 한 개 등록합니다. 작업할 Git 저장소에서
   Codex를 열고 아래처럼 요청하세요.

   > Pantry로 이 저장소를 alpha 프로젝트에 연결할 설정을 미리 보여줘.
   > 같은 사용자의 개인 기억에 읽기만 허용해. 표시명은 Example, 기기 별칭은 workstation으로 해.

   경로와 권한을 확인하고 적용을 요청하면 비공개 정책 파일에 등록됩니다.
   기본값은 읽기 전용입니다. 연결된 Git 작업 트리(worktree)는
   따로 등록하지 않아도 주 저장소의 등록과 자동 승인을 따릅니다.
   한 사용자가 여러 기기에서 작업할 때는 동일한 `/oauth/mcp` 주소와 프로젝트를
   선택하고 각 기기에서 같은 계정으로 로그인하세요. 기기 간 인증 토큰이나 세션
   ID를 복사하지 마세요. `doctor --json`은 로컬 설정만 확인합니다.

4. **훅을 검토합니다.** `/hooks`에서 명령 10개를 확인하고 허용할 항목만
   신뢰하세요. `PreToolUse`에는 MCP용과 Bash용 명령이 하나씩 있습니다.
   등록한 경로에서 Codex를 다시 열고 `/mcp`에서 연결을 확인한 뒤
   프로젝트 조회를 요청합니다.

## 전역 Pantry는 기기마다 한 번만 연결하기

기존에 등록한 저장소에서도 다음과 같이 요청할 수 있습니다.

> `zeta4g-pantry:setup`으로 이 기기의 전역 pantry 연결을 미리 보여 줘.

[전환 내용](demo.md#one-time-global-setup)을 검토하고 적용하면 전역
`$pantry`가 기기별 경로와 권한 검사를 유지하면서 활성 설치본의
`zeta4g-pantry:handoff` 한 곳에 작업을 맡깁니다. 기존에 지원하던 전역
스킬은 복구용으로 보관합니다. 별도 훅이나 세션을 만들지 않습니다.

이후 호환 버전에서는 보통 플러그인만 업데이트하면 됩니다. `0.6.2`에는 `z4g` 로그인
파일을 지정한 Bash 명령을 차단하는 `PreToolUse` 훅이 추가됐습니다. 업데이트 후
`/hooks`에서 명령을 검토하고 허용할 항목을 다시 신뢰하세요. 새 훅을 신뢰하기
전에는 차단이 작동하지 않습니다. Codex를 다시 여세요. 전역 파일을
복사하거나 저장소를 다시 등록할 필요가 없습니다. `zeta4g-pantry:doctor`로
전역 연결 상태와 중복 활성화 여부를 확인할 수 있습니다.

계정 자동 인식에 선택형 Codex 전역 경로 검사기를 이미 사용한다면
[기존 검사기도 갱신하세요](../account-repositories.ko.md#기존-설정과-해제). 그래야 새 작업 트리 규칙이 적용됩니다.
이전 검사기도 `ready`로 표시될 수 있습니다. 플러그인만 쓰는 기기에는 전역 설치가
필요 없습니다. 기존 OAuth 로그인은 그대로 사용하세요.

## 이렇게 써 보세요

| 스킬 | 요청 예시 |
| --- | --- |
| `zeta4g-pantry:setup` | “이 작업 트리만 별도로 등록할 설정을 보여줘.” |
| `zeta4g-pantry:doctor` | “서버에 접속하지 말고 설정이 맞는지 확인해 줘.” |
| `zeta4g-pantry:sample` | “이 절차 ID로 [질문·답변 표본](../memory.ko.md#pantry-질문답변-표본) 하나를 만들어 줘.” |
| `zeta4g-pantry:status` | “확인이 덜 된 저장이나 이전에 하던 작업이 있어?” |
| `zeta4g-pantry:handoff` | “지난번에 결정한 내용과 남은 테스트를 확인하고 이어서 작업해 줘.” |

등록된 개인 쓰기 경로에서는 요청 원문, 모델 응답, 도구 입력과 결과,
작업 보고를 기본으로 기록합니다. 요청별로 “저장하지 마” 또는 “로컬에서만”을
지정하세요. 저장소 단위로 끄려면 `autosave --disable --apply`를 사용합니다.
`autosave --account`는 계정 설정과 프로젝트 제외 링크를 보여 줍니다.
전송에는 확인된 저장소 연결과 작업 기록·비밀 권한이 있는 별도 `z4g` OAuth
로그인이 필요합니다. `doctor --json`으로 사유별 건수를 확인하세요.
직접 저장한 기억은 승인한 범위와 내용, 근거, 프로젝트, 작성자와 세션 연결 여부를
다시 읽어 확인합니다. 작업 키가 없는 수동·공유 지식은 세션 없이 저장합니다.

[목표부터 인수인계까지](../../plugins/codex/zeta4g-pantry/skills/handoff/GOAL-CONTRACT.md)에서
큰 목표를 세부 작업과 합격 기준으로 나누고, 같은 커밋의 검증 결과와 결정 이유를
넘기는 방법을 설명합니다. 현재 프로젝트의 PR에서 `memory_trace`로 들어오는
`REFERENCES`를 확인하고 해당 기록을 `memory_get`의 `ids`로 다시 읽습니다.

기존 Workflow 미리보기 사용자는 비공개 정책을 백업하고 진행 중인 메모리 저장을
정리한 뒤, `zeta4g-workflow@zeta4g`를 제거하고 Pantry를 설치하세요.
기존 `my-zeta4g` 연결은 유지하고 정확한 프로젝트·작업 트리와 새 훅을 다시 확인하세요.

## 배포와 이용 조건

이 베타는 GitHub에서 설치합니다.

[라이선스](../../LICENSE)는 개인 사용과 직접 관리하는 인프라에서의 조직 내부
사용을 허용합니다. 제3자에게 SaaS, 호스팅, 관리형 서비스나 클라우드 서비스로
제공하려면 무료인 경우에도 별도의 서면 허가가 필요합니다. 기존
[Apache-2.0](../../LICENSE-APACHE) 허가는 유지됩니다. 서버에는 별도 이용 조건이
적용됩니다. [개인정보 처리](../../PRIVACY.md)와 [보안 안내](../../SECURITY.md)도 확인하세요.
