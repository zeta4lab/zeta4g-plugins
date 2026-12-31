# Zeta4G Pantry

[English](README.md) · **Claude Code · Codex · Antigravity CLI `0.6.1`**

저장소별로 작업 진행 상황을 기록하고, 중단한 작업을 재개하거나
승인한 인수인계를 직접 운영하는 Zeta4G에서 검증할 수 있습니다.

사용하는 CLI에 맞는 설치 안내를 선택하세요. Codex와 Claude Code에서 설치 이름은
`zeta4g-pantry@zeta4g`로 같고, 각자 저장소 루트의 전용 마켓플레이스를 읽습니다.
Antigravity CLI는 패키지 폴더를 직접 설치합니다.

| CLI | 설치와 설정 | 패키지 | 마켓플레이스 | 테스트 |
| --- | --- | --- | --- | --- |
| Codex | [Codex 안내](docs/codex/README.ko.md) | [plugins/codex](plugins/codex/zeta4g-pantry/) | [.agents/plugins](.agents/plugins/marketplace.json) | [tests/codex](tests/codex/) |
| Claude Code | [Claude Code 안내](docs/claude/README.ko.md) | [plugins/claude](plugins/claude/zeta4g-pantry/) | [.claude-plugin](.claude-plugin/marketplace.json) | [tests/claude](tests/claude/) |
| Antigravity CLI | [Antigravity 안내](docs/agy/README.ko.md) | [plugins/agy](plugins/agy/zeta4g-pantry/) | 폴더 설치 | [tests/agy](tests/agy/) |

[등록 경로 관리와 훅 진단](docs/registrations.ko.md) · [메모리 수정·연결·이전 버전 확인](docs/memory.ko.md)
· [개인 자동 저장과 파일 경로](docs/personal-autosave.ko.md)

## 임시 프로필로 시험하기

Git, Python 3.11 이상과 시험할 CLI가 필요합니다. 신뢰하는 저장소의
최상위 폴더에서 해당 CLI의 명령을 실행하세요.

```sh
python3 -B -m tests.codex.install
python3 -B -m tests.claude.install
python3 -B -m tests.agy.install
```

두 CLI와 OpenSSL, 시스템 `bubblewrap` 패키지가 설치된 Linux에서
`python3 -B -m tests.paired_session`을
실행하면 한 임시 저장소에서 두 도구가 동시에 저장하는 상황을 시험합니다.
로컬 모의 서버와 미리 작성한 모델 응답을 사용하므로 실제 로그인이 필요 없습니다.

## 개인 폴더와 GitHub 저장소는 계정에서 한 번만 승인하기

[개인 폴더와 GitHub 소유자](docs/account-repositories.ko.md)를 계정에서
한 번 승인하세요. `~/github/example example`처럼 입력하면 각 기기의 홈을
기준으로 적용됩니다. `pantry_connect`를 지원하는 환경에서 Codex, Claude Code,
agy는 첫 개발 요청부터 세션 제목을 갱신하고 기존 연결을 사용합니다.
연결이 없는 저장소는 빈 개인 프로젝트를 만들어 연결합니다. 각 앱에서
플러그인 한 개와 검토한 훅, 기존 OAuth·GitHub 로그인을 유지하세요.
기기에서 직접 지정한 제한이 우선합니다.

## 개인 메모리 자동 저장 (개인 쓰기 기본 활성화)

**Codex**, **Claude Code**, **Antigravity CLI** 모두 등록된 개인 쓰기(`personal` + `write`)
경로에서는 검증된 개인 메모리 자동 저장이 기본으로 활성화됩니다
(`manage.py autosave --disable --apply`로 경로별 해제 가능).
계정 승인을 지원하는 Zeta4G 서버에서는 Codex와 Claude Code가
[계정 단위 개인 자동 저장](docs/personal-autosave.ko.md) 및 프로젝트 제외 목록을
함께 따릅니다(`autosave --account`).

검증된 작업당 비식별 요약을 최대 한 건 저장하며, 같은 홈의 3개 클라이언트가 로컬
중복 예약을 공유합니다. 여러 기기가 같은 개인 프로젝트에 정규화한 본문이 같은 요약을
동시에 보내도 기록은 한 건만 남습니다. 공유·읽기 전용·로컬 경로는 자동 저장하지 않습니다.

## 요청마다 한 번만 처리하기

모든 패키지는 설정, 진단, 상태 확인, 인수인계 스킬을 제공합니다.
Codex는 훅 9개, Claude Code는 훅 8개, Antigravity CLI는 훅 4개를 사용하며
3개 클라이언트 모두 개인 자동 저장과 자동 제목을 지원합니다. 공통 한·영 프롬프트
분류기가 일반 대화, 제목만 지정하는 질문·분석 턴, 전체 개발 체크포인트를
구분합니다. 자동 제목을 켜면 기본 `replace` 모드에서 기존 제목과 이후 사용자나
앱이 바꾼 제목을 갱신할 수 있습니다. 둘 다 보호하려면 `titles --auto --preserve`를,
기본값으로 돌아가려면 `titles --auto --replace`를 사용하세요. 한 대화에서만
보호하려면 “기존 제목 유지”라고 요청하세요.
개인용 `pantry`를 한 번 연결하면 각 CLI에서 활성화된 `handoff`가 개발 요청을 한 번만
정리합니다. 작업을 재개하면 앞서 정리한 내용을 재사용합니다. 프롬프트만 다듬어 달라고
하면 초안만 돌려줍니다.

수동 설정은 각 CLI에서 작업 경로와 권한을 등록합니다. 별도 기기 별칭과 세션을
사용하세요. 호환 버전은 플러그인을 갱신해도 개인 스킬이 그대로 유지됩니다.
바뀐 훅은 해당 CLI에서 검토하세요.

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
Codex는 이번 업데이트 뒤에 플러그인 훅을 다시 신뢰할지 묻습니다. 승인하기 전에는 Codex에서 이 검사가
돌지 않습니다.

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
