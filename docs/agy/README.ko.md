# Zeta4G Pantry · Antigravity CLI

[English](README.md) · [플러그인](../../plugins/agy/zeta4g-pantry/) · [저장소 안내](../../README.ko.md)

**개발판 `0.5.0`** · Antigravity CLI(`agy`) 1.6.4, Git, POSIX 셸, Python 3.11 이상

[기본 플러그인 형식](https://antigravity.google/docs/build-plugins)인 루트의
`plugin.json`과 `hooks.json`을 사용합니다. Codex나 Claude Code용 패키지는
여기서 동작하지 않습니다. `agy plugin import`로 Claude용 패키지를 변환하지 마세요.

[다른 앱에서 작업 이어가기와 이전 세션 확인](../registrations.ko.md#다른-앱에서-작업-이어가기) · [자동 저장과 파일 경로](../personal-autosave.ko.md)

## 설치하기

이 CLI에는 문서로 공개된 사용자 마켓플레이스 등록 방법이 없어 폴더를 직접
설치합니다. CLI가 원본의 파일 권한을 그대로 옮기므로 저장소를 받고 설치하기
전에 `umask 022`를 지정하세요. 다른 사용자가 고칠 수 있는 파일이면 플러그인이
동작을 거부합니다.

```sh
umask 022
agy plugin validate plugins/agy/zeta4g-pantry --strict
agy plugin install plugins/agy/zeta4g-pantry
agy plugin list
```

파일은 `~/.gemini/config/plugins/zeta4g-pantry`에 복사됩니다. `/hooks`에서
이벤트 4개를 검토하고 새 대화를 여세요. MCP 서버는 설치하지 않습니다.

## 작업 경로 등록하기

작업할 Git 저장소에서 `/zeta4g-setup`에 미리보기를 요청하세요. 터미널에서는
아래 명령으로 로컬 전용 등록을 미리 볼 수 있습니다.

```sh
PANTRY="$HOME/.gemini/config/plugins/zeta4g-pantry"
python3 -I -B "$PANTRY/hooks/manage.py" setup --project alpha --label Example --device agy-workstation --memory-scope local
python3 -I -B "$PANTRY/hooks/manage.py" doctor
```

확인한 뒤 `--apply`를 추가합니다. `--auto-title`을 붙이거나 기존 등록 경로에서
`manage.py titles --auto --apply`를 실행하면 `begin`과 경량 `stage="title"`(질문·분석
전용)이 로컬 루프백 `ConversationService`를 통해 사용자 언어로 `[<라벨>] <작업 제목>`을
지정하고, `pivot`은 Pantry 소유 제목을 갱신합니다(`begin`은 경량 `title` 제목을
다듬을 수 있음). 기본 `replace` 모드는 호스트가 먼저 붙인 미소유 제목을 1회 교체하며,
명시적 `stage="protect"`나 Pantry 소유 이후 사용자가 직접 바꾼 제목은 보호됩니다
(`--preserve`로 기존 제목 전체 보호 선택 가능). `ConversationService`에 원자적 CAS가
없어 갱신 직전 재조회로 경쟁 구간(race)을 축소하고 동시 변경이 감지되면 `protected`로
중단합니다. 사용자가 명시적으로 Pantry 제목 변경을 요청한 경우에만 `stage="rename"`을
사용합니다. 정책은 `~/.config/zeta4g-pantry/agy-policy.json`, 진행 기록은 같은 폴더의
`agy-sessions`에 저장합니다. 연결된 작업 트리는 주 저장소의 등록을 따릅니다. 설정을
다르게 할 때만 `--worktree-of`로 등록하세요.

원격 메모리는 `~/.gemini/config/mcp_config.json`의 기존 사용자 `my-zeta4g`와
로그인을 그대로 씁니다. `/mcp`에서 확인한 뒤 `--memory-scope personal` 또는
승인된 `shared`를 지정하세요. 기본 권한은 읽기입니다. HTTPS `/oauth/mcp` 주소나
정책에 `agent=agy`를 지정한 로컬 `zeta4g-mcp` 브리지만 허용합니다. 작업 폴더의
`.agents`·`.agent`·`_agents`·`_agent` 또는 플러그인 `mcp_config.json`에 있는
`my-zeta4g`는 거부합니다.

자동 제목을 켜면 로컬 제목 서비스를 사용할 수 있을 때 첫 요청으로도 제목을
지정합니다. Git 저장소 밖에서 등록한 개인 프로젝트 하나를 지목하면 빈 제목만
채웁니다. 기존 제목을 유지하며 프로젝트를 선택하거나 메모리에 연결하지 않습니다.

## 사용하기

| 스킬 | 용도 |
| --- | --- |
| `/zeta4g-setup` | 등록 미리보기와 적용 |
| `/zeta4g-doctor` | 설치와 연결을 오프라인으로 진단 |
| `/zeta4g-status` | 진행 기록과 미확인 저장 보기 |
| `/zeta4g-handoff` | 요청을 한 번 정리하고 인수인계 검증 |

사용자 요청마다 `memory_projects`와 `memory_context`를 먼저 호출해야 합니다.
거절되면 [원인과 다음 단계](../denial-reasons.ko.md)를 알려 줍니다. 등록된 개인 쓰기
경로에서는 검증된 개인 메모리 자동 저장이 기본 활성화되며(같은 홈의
`~/.config/zeta4g-pantry/autosave/` 중복 예약 원장 공유), `manage.py autosave --disable --apply`로
끌 수 있습니다. 공유 기록은 계속 건별 승인합니다. 개인 기록은 먼저 읽은 뒤 고칠 수
있습니다. 수정하면 새 ID가 생기며 Pantry가 다시 읽어 확인합니다. 한 저장소에서 수정을
매번 묻지 않게 하려면 `manage.py updates --auto`를 한 번 실행하세요. 연결된 작업
트리에도 적용됩니다. 그 밖의 곳이나 서버가 바뀐 뒤에는 적용되지 않습니다. 이 CLI의 자체
권한 설정도 함께 적용됩니다.

지원하는 서버에서는 [개인 참조](../memory.ko.md)도 자동 저장합니다. 구버전에서는
요약만 저장하고 생략한 참조가 있으면 알려 줍니다. `record.refs`에 PR을,
`files`에 관련 파일을 넣으면 절대 경로도 추가합니다. 인증 파일 이름에
계정명이 드러날 수 있습니다. 파일 내용과 비밀값은 넣지 마세요.

## 이 CLI의 한계

- 요청 제출 이벤트가 없어 첫 모델 호출 때 요청을 등록합니다. 차례 ID도 없으므로
  요청 본문과 단계 번호로 같은 차례인지 확인합니다. 같은 문장을 연달아 보냈는데
  훅이 두 번째 요청을 놓치면 첫 요청에서 확인한 권한이 그대로 적용됩니다.
- 훅이 고장 나거나 10초를 넘기면 CLI가 도구 호출을 허용합니다. 그래서 훅 명령이
  7초 뒤 스스로 멈추고 실패를 거절로 바꿉니다. CLI가 훅을 아예 실행하지 않는
  경우는 막을 수 없습니다. 서버 권한을 좁게 유지하세요.
- 메모리 호출 결과에 대한 안내는 다음 모델 단계에 전달됩니다.
- 대화 종료 이벤트가 없습니다. 7일 이상 멈춰 있는 세션은 상태 화면에서 ID를
  확인하고 개별 요청으로 종료할 수 있습니다.
- 계정 폴더·저장소 자동 탐색, 브라우저 계정 자동 저장 설정, 전역 `pantry` 연결은
  제공하지 않습니다. 개인 자동 저장은 체크아웃 기본 활성화와 로컬 중복 예약 원장으로
  동작합니다.

## 갱신과 제거

새 버전의 저장소에서 설치 명령을 다시 실행하고 훅을 검토하세요. 제거는
`agy plugin uninstall zeta4g-pantry`입니다. 정책과 진행 기록은 직접 지울 때까지
남습니다. 제거하기 전에 미확인 저장을 정리하세요.

[검증 명령](README.md#verify-in-disposable-profiles)은 임시 프로필만 사용합니다.
실제 CLI를 로컬 모의 모델과 stdio 모의 서버에 연결해 기록 한 건을 저장하고
원래 ID로 다시 읽어 인수인계를 마치는 과정까지 시험합니다. 계정 로그인은
시험하지 않습니다. 운영 OAuth 연결과 다른 클라이언트에서 다시 읽기는 아직
확인하지 않았습니다. CI는 `agy`가 필요 없는 첫 번째 명령만 실행합니다.
