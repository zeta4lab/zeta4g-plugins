# Zeta4G Pantry

[English](README.md) · **Claude Code · Codex · Antigravity CLI `0.7.0`**

저장소별로 작업 진행 상황을 기록하고, 중단한 작업을 재개하거나
승인한 인수인계를 직접 운영하는 Zeta4G에서 검증할 수 있습니다.

## 설치 원본

원격 메모리를 쓴다면 Base·MCP·`z4g`를 먼저 2.0.0으로 맞추세요. Pantry `v0.7.0`이
공개되면 별도의 깨끗한 체크아웃을 이 태그에 고정하고 `git rev-parse HEAD`가
공개한 릴리스 커밋과 일치하는지 확인하세요. 이 폴더는 읽기 전용으로 유지하세요.
기본 브랜치에는 이전 버전 표기로 새 훅이 들어갈 수 있으니 `main`을 따라가는
마켓플레이스를 갱신하지 마세요.

Codex와 Claude Code는 이 폴더의 각 로컬 마켓플레이스에서
`zeta4g-pantry@zeta4g`를 설치합니다. Antigravity CLI는 검증한 폴더를 직접 설치합니다.

| CLI | 설치와 설정 | 패키지 | 마켓플레이스 | 테스트 |
| --- | --- | --- | --- | --- |
| Codex | [Codex 안내](docs/codex/README.ko.md) | [plugins/codex](plugins/codex/zeta4g-pantry/) | [.agents/plugins](.agents/plugins/marketplace.json) | [tests/codex](tests/codex/) |
| Claude Code | [Claude Code 안내](docs/claude/README.ko.md) | [plugins/claude](plugins/claude/zeta4g-pantry/) | [.claude-plugin](.claude-plugin/marketplace.json) | [tests/claude](tests/claude/) |
| Antigravity CLI | [Antigravity 안내](docs/agy/README.ko.md) | [plugins/agy](plugins/agy/zeta4g-pantry/) | 폴더 설치 | [tests/agy](tests/agy/) |

[등록 경로 관리와 훅 진단](docs/registrations.ko.md) · [메모리 수정·연결·이전 버전 확인](docs/memory.ko.md)
· [작업 기록과 저장 제외](docs/personal-autosave.ko.md)

## 임시 프로필로 시험하기

Git, Python 3.11 이상과 시험할 CLI가 필요합니다. 신뢰하는 저장소의
최상위 폴더에서 해당 CLI의 명령을 실행하세요.

```sh
python3 -B -m tests.codex.install
python3 -B -m tests.claude.install
python3 -B -m tests.agy.install
```

Codex와 Claude Code, OpenSSL, 시스템 `bubblewrap` 패키지가 설치된 Linux에서
`python3 -B -m tests.paired_session`을 실행하면 두 도구가 허용된 범위에서
조회하고 각자 로컬 보고를 남기는지 확인합니다. 임시 프로필과 로컬 HTTPS 모의
서버, 미리 작성한 모델 응답을 사용합니다.

## 개인 폴더와 GitHub 저장소는 계정에서 한 번만 승인하기

[개인 폴더와 GitHub 소유자](docs/account-repositories.ko.md)를 계정에서
한 번 승인하세요. `~/github/example example`처럼 입력하면 각 기기의 홈을
기준으로 적용됩니다. `pantry_connect`를 지원하는 환경에서 Codex, Claude Code,
agy는 첫 요청부터 세션 제목을 갱신하고 기존 연결을 사용합니다.
연결이 없는 저장소는 빈 개인 프로젝트를 만들어 연결합니다. 각 앱에서
플러그인 한 개와 검토한 훅, 기존 OAuth·GitHub 로그인을 유지하세요.
기기에서 직접 지정한 제한이 우선합니다.

## 0.7.0의 작업 기록

0.6.2는 요약을 저장했습니다. **Pantry 0.7.0**은 등록된 저장소의 질문이나
짧은 답도 모두 개발 작업으로 처리합니다. 검토나 프롬프트 초안만 요청하면 그 범위만
수행합니다. 코드 변경이나 실행 권한이 추가로 생기지 않습니다.

[기억 도구 v2](docs/memory.ko.md)로 전환하는 동안 전송을 멈추세요. 미확정 쓰기는
기존 계약에서 먼저 대조하고 작업 대기열과 원래 키를 보존하세요.
전송기는 `z4g memory brief --stdin`으로 현재 계정과 저장소 연결을 확인합니다.
구버전이 섞이면 로컬 작업을 계속하고 전송 상태를 확인하세요.

등록된 개인 쓰기 프로젝트에서는 요청 원문과 주 에이전트의 응답, 도구 입력·결과,
제출한 작업 보고를 기본으로 기록합니다. 이 자료는 본인 Zeta4G의 학습 자료로 쓰일 수
있습니다. 도구 결과에는 코드, 로그, 개인정보가 들어갈 수 있고 전송 전에 해당 프로젝트에
등록된 비밀 값만 가립니다.

**이번 요청을 제외하려면 “저장하지 마” 또는 “로컬에서만”이라고 하세요.**
이 클라이언트의 저장소별 설정은 신뢰한 플러그인의 `manage.py autosave --disable --apply`로
끕니다. 계정 자동 저장 꺼짐과 프로젝트 제외도 따릅니다. 공유·읽기 전용·로컬·미등록
경로는 수집하지 않습니다.

[장비별 조건, 보관 및 진단](docs/personal-autosave.ko.md)을 확인하세요.
전송하려면 계정의 저장소 연결을 검증할 수 있어야 하며, 해당 권한이 있는 `z4g` 로그인이
따로 필요합니다. 전송은 백그라운드에서 처리합니다. 전송이 안 돼도 작업을 계속하고
`doctor --json`으로 상태를 확인할 수 있습니다.

## 요청마다 한 번만 처리하기

패키지마다 설정, 진단, 상태 확인, 인수인계, 표본 스킬을 제공합니다.
[표본 스킬](docs/memory.ko.md#pantry-질문답변-표본)은 지정한 개인 근거로 질문·답변을
만들거나 표본을 거절해 달라고 직접 요청할 때만 사용합니다. 개인용 `pantry`는
각 CLI의 인수인계 스킬에 요청을 한 번만 맡깁니다. 재개할 때는 기존 목표와 검증
결과를 재사용합니다. 클라이언트마다 별도 기기 별칭과 세션을 사용하세요.

목표 변경 후 `pc-`로 시작하는 ID를 받았다면 같은 등록 경로에서 **새 대화**를 열어
`이어서` 또는 ID 전체를 보내세요. 개인 권한을 확인한 뒤 준비된 요청과 해당
인수인계를 한 번 붙입니다. [클라이언트별 절차와 한계](docs/personal-autosave.ko.md#새-대화에서-이어가기)를 확인하세요.

| 호스트 | 훅 명령 수 | 이벤트 수 | 로그인 파일을 보호하는 별도 검사 |
| --- | ---: | ---: | --- |
| Codex | 10 | 9 | Bash |
| Claude Code | 9 | 8 | Bash, Read, Grep |
| Antigravity CLI | 5 | 4 | 셸·파일 도구 |

자동 제목을 켜면 기본 `replace` 모드에서 기존 제목과 이후 편집한 제목을 갱신할 수
있습니다. `titles --auto --preserve`를 선택하거나 한 대화에서 “기존 제목 유지”라고
요청하세요. 기본값으로 돌아가려면 `titles --auto --replace`를 사용하세요.

## 메모리 호출이 거절될 때

프로젝트 미확인, 다른 폴더에서 받은 요청, 내용 검사에 걸린 필드처럼
[거절된 이유와 다음에 할 일](docs/denial-reasons.ko.md)을 알려 줍니다.
거절된 내용은 안내문에 옮겨 적지 않습니다.

## 모델이 z4g 로그인 파일을 읽지 못하게 하기

`z4g memory secret`은 API 키 같은 값을 Zeta4G에 저장하고, 모델에게 보여 주지 않은 채 명령에 넘깁니다.
`z4g memory login`이 장비에 저장한 로그인 파일로는 이 값을 읽을 수 있습니다. 그래서 각 패키지는
이 파일을 가리키는 셸 호출과 파일 읽기 호출을 거절하고, 대신
`z4g memory secret exec --name 이름 -- 명령`을 쓰라고 안내합니다.

이 검사는 실수를 막습니다. 일부러 우회하는 모델까지 막지는 않으며, 검사 자체가 실패하면 도구는 그대로
실행됩니다. `doctor`의 `secret_guard`는 훅이 패키지에 들어 있는지와 `z4g`를 `PATH`나 Homebrew 폴더에서
찾았는지를 알려 줍니다. 훅이 실제로 켜져 있는지는 각 클라이언트의 `/hooks` 화면에서 확인합니다.
**Codex는 업데이트 후 각 기기의 `/hooks`에서
별도 Bash 검사를 포함한 훅 명령 10개를 검토하고 다시 신뢰해야 합니다.**
새 세션에서 확인하세요. 승인 전에는 훅이 비활성 상태일 수 있습니다.

## 패키지 공통 파일 관리

각 패키지는 설치 후 독립적으로 동작합니다. [동기화 목록](scripts/sync_shared.py)에
있는 공통 모듈과 인수인계 도구는 Codex 사본을 수정하세요.
`python3 -B scripts/sync_shared.py --check`로 대상을 확인하고
`python3 -B scripts/sync_shared.py --write`로 동기화한 뒤 변경 내역을 검토하세요.
CI는 파일을 바이트 단위로 비교합니다. 각 호스트의 전용 코드는 동기화에서 제외합니다.

## 배포와 이용 조건

[개인정보 처리](PRIVACY.md) · [보안 안내](SECURITY.md) · [라이선스](LICENSE)

개인 사용과 직접 관리하는 인프라에서의 조직 내부 사용을 허용합니다.
제3자에게 SaaS, 호스팅, 관리형 서비스나 클라우드 서비스로 제공하려면
무료인 경우에도 별도 서면 허가가 필요합니다. 기존
[Apache-2.0](LICENSE-APACHE) 허가는 유지됩니다. 서버에는 별도 이용 조건이 적용됩니다.
