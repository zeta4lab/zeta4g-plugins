# Zeta4G Pantry · Antigravity CLI

[English](README.md) · [플러그인](../../plugins/agy/zeta4g-pantry/) · [저장소 안내](../../README.ko.md)

**버전 `0.7.0`** · Antigravity CLI(`agy`) 1.6.5, Git, POSIX 셸, Python 3.11 이상

[기본 플러그인 형식](https://antigravity.google/docs/build-plugins)인 루트의
`plugin.json`과 `hooks.json`을 사용합니다. Codex나 Claude Code용 패키지는
여기서 동작하지 않습니다. `agy plugin import`로 Claude용 패키지를 변환하지 마세요.

[다른 앱에서 작업 이어가기와 이전 세션 확인](../registrations.ko.md#다른-앱에서-작업-이어가기) · [작업 기록과 저장 제외](../personal-autosave.ko.md)

**Pantry 0.7.0은 [기억 도구 v2](../memory.ko.md)와 작업 기록을 사용합니다.**
0.6.2는 요약을 저장했습니다. 원격 메모리를 쓴다면 Pantry를 갱신하기 전에
Base·MCP·`z4g`를 2.0.0으로 맞추세요.

## 공식 배포본 설치하기

[0.7.0 릴리스](https://github.com/zeta4lab/zeta4g-plugins/releases/tag/v0.7.0)가 공개되면
`zeta4g-pantry-agy-0.7.0.zip`과 `SHA256SUMS`를 새 폴더에 내려받으세요. 그 폴더에서
파일을 검증한 뒤 압축을 풀어 설치합니다. 기존 작업 경로 설정은 유지됩니다.

```sh
umask 022
shasum -a 256 -c SHA256SUMS &&
  unzip -q zeta4g-pantry-agy-0.7.0.zip &&
  agy plugin validate zeta4g-pantry --strict &&
  agy plugin install zeta4g-pantry &&
  agy plugin list
```

## 저장소에서 직접 설치하기

[검증한 `v0.7.0` 원본](../../README.ko.md#설치-원본)의 폴더를 직접 설치합니다.
CLI가 원본의 파일 권한을 그대로 옮기므로 저장소를 받고 설치하기
전에 `umask 022`를 지정하세요. 다른 사용자가 고칠 수 있는 파일이면 플러그인이
동작을 거부합니다.

```sh
umask 022
agy plugin validate plugins/agy/zeta4g-pantry --strict
agy plugin install plugins/agy/zeta4g-pantry
agy plugin list
```

파일은 `~/.gemini/config/plugins/zeta4g-pantry`에 복사됩니다. `/hooks`에서
이벤트 4종의 훅 명령 5개를 검토하고 새 대화를 여세요. MCP 서버는 설치하지 않습니다.

## 승인된 개인 폴더에서 연결하기

[개인 폴더와 GitHub 소유자를 승인](../account-repositories.ko.md)하고 사용자
OAuth 연결을 유지하세요. `pantry_connect`를 지원하면 첫 요청에서
미등록 저장소에 빈 개인 프로젝트를 만들어 연결합니다. 오프라인 검사 결과가
`registration=check-at-runtime`이면 아직 계정 확인을 기다리는 상태입니다.

## 작업 경로 등록하기

작업할 Git 저장소에서 `/zeta4g-setup`에 미리보기를 요청하세요. 터미널에서는
아래 명령으로 로컬 전용 등록을 미리 볼 수 있습니다.

```sh
PANTRY="$HOME/.gemini/config/plugins/zeta4g-pantry"
python3 -I -B "$PANTRY/hooks/manage.py" setup --project alpha --label Example --device agy-workstation --memory-scope local
python3 -I -B "$PANTRY/hooks/manage.py" doctor
```

확인한 뒤 `--apply`를 추가합니다. `--auto-title`을 붙이거나 기존 등록 경로에서
`manage.py titles --auto --apply`를 실행하세요. 로컬 제목 서비스가 없으면 새 대화의 첫 요청에서 등록된
프로젝트 ID로 임시 제목을 붙일 수 있습니다. 표시명이 `Example`이고 프로젝트가
`alpha`이면 `/resume`에서 `[Example] alpha`로 보입니다.

agy CLI 1.6.5는 첫 훅에 로컬 제목 서비스 정보를 전달하지 않을 수 있습니다. 이때는
새 대화의 ID와 작업 경로를 확인한 뒤 `~/.gemini/antigravity-cli/annotations/`에
짧은 제목만 저장합니다. agy가 먼저 제목을 붙일 수도 있습니다. CLI 파일에는 작성자가
표시되지 않아 기본 `replace` 모드에서는 대화 시작 후 2초 안에 첫 훅이 확인한 새
제목 전용 파일을 자동 생성으로 간주합니다. 이 짧은 시간에 직접 지정한 제목까지
보호하려면 `--preserve`를 사용하세요. 다른 정보가 든 파일과 재개한 대화는 건너뛰며
이 제목 처리에서는 대화 원문과 데이터베이스를 읽거나 수정하지 않습니다.

로컬 `ConversationService`를 사용할 수 있으면 `begin`은 첫 제목을 다듬고 `pivot`은
작업 목표가 바뀔 때 제목을 갱신합니다. 기본 `replace` 모드는 기존 제목과 이후
사용자나 앱이 바꾼 제목을 교체할 수 있습니다. 둘 다 보호하려면 `--preserve`를,
기본값으로 돌아가려면 `--replace`를 사용하세요. `stage="protect"`로 한 대화의
제목만 보호할 수도 있습니다. 갱신 직전에 제목을 다시
확인해 동시 변경이 감지되면 중단합니다. `stage="rename"`은 사용자가 명시적으로
제목 변경을 요청한 경우에만 사용합니다.

정책은 `~/.config/zeta4g-pantry/agy-policy.json`, 진행 기록은 같은 폴더의
`agy-sessions`에 저장합니다. 연결된 작업 트리는 주 저장소의 등록을 따릅니다. 설정을
다르게 할 때만 `--worktree-of`로 등록하세요.

원격 메모리는 `~/.gemini/config/mcp_config.json`의 기존 사용자 `my-zeta4g`와
로그인을 그대로 씁니다. `/mcp`에서 확인한 뒤 `--memory-scope personal` 또는
승인된 `shared`를 지정하세요. 기본 권한은 읽기입니다. HTTPS `/oauth/mcp` 주소나
정책에 `agent=agy`를 지정한 로컬 `zeta4g-mcp` 브리지만 허용합니다. 작업 폴더의
`.agents`·`.agent`·`_agents`·`_agent` 또는 플러그인 `mcp_config.json`에 있는
`my-zeta4g`는 거부합니다.

자동 제목을 켜고 Git 저장소 밖에서 등록한 개인 프로젝트 하나를 지목하면 해당
프로젝트의 제목 설정을 따릅니다. 이때 프로젝트를 선택하거나 메모리에 연결하지 않습니다.

## 사용하기

| 스킬 | 용도 |
| --- | --- |
| `/zeta4g-setup` | 등록 미리보기와 적용 |
| `/zeta4g-doctor` | 설치와 연결을 오프라인으로 진단 |
| `/zeta4g-sample` | 지정한 근거의 [질문·답변 표본](../memory.ko.md#pantry-질문답변-표본) 생성·거절 |
| `/zeta4g-status` | 진행 기록과 미확인 저장 보기 |
| `/zeta4g-handoff` | 요청을 한 번 정리하고 인수인계 검증 |

요청마다 `project` 없이 `memory_brief`를 호출한 뒤 승인한 프로젝트를 지정해
다시 호출합니다. 계정 연결 값은 계속 포함합니다. agy의 `unset`만으로는 전송할
수 없습니다. 별도 개인 CLI로 현재 정책을 확인합니다. 거절되면 [원인과 다음 단계](../denial-reasons.ko.md)를 알려 줍니다.
공유·직접 저장은 건별 승인합니다. 개인 기록은 먼저 읽은 뒤 수정하고 새 ID를
확인합니다. `manage.py updates --auto`는 같은 서버와 해당 경로 및 종속 작업
트리에 적용됩니다. CLI 자체 권한 설정도 유지됩니다.

등록된 개인 쓰기 경로에서는 모든 요청의 원문, 응답, 도구 입력과 결과, 보고가 기본
[기록 대상](../personal-autosave.ko.md)입니다. 요청별로 “저장하지 마” 또는
“로컬에서만”을 지정하세요. 이 경로에서 끄려면 `manage.py autosave --disable --apply`,
설정을 되돌리려면 `--inherit`를 사용하세요. 전송기는 작업 기록·비밀 권한이 있는 별도
`z4g` OAuth 로그인으로 원래 저장소 연결과 정책을 확인합니다. `doctor --json`으로
사유별 건수를 확인할 수 있습니다. 전송에 실패해도 작업을 계속하세요.

## 이 CLI의 한계

- 첫 모델 호출에서 대화, 단계 번호와 요청 해시로 차례를 구분합니다. 가능하면 파일
  정보로 되돌리기를 판별합니다. 기록이 바뀌지 않은 채 같은 단계에서 같은 요청이
  들어오면 재전달로 보일 수 있습니다.
- 호스트는 10초가 지나면 호출을 허용할 수 있습니다. MCP 검사를 8초에 중단해
  보호 대상 호출을 거절합니다. 훅을 아예 건너뛰면 보호할 수 없습니다. 별도
  `run_command`와 `read_file` 검사에 장애가 생겨도 일반 작업은 계속됩니다.
- 메모리 결과에 대한 안내는 다음 모델 호출에 전달됩니다.
- Stop은 유휴 상태를 뜻합니다. 대화 종료 이벤트가 없으므로 같은 대상에 대한 다음
  호출에서 이전 유휴 세션의 호스트가 종료된 경우만 닫습니다. 확인할 수 없으면
  열어 둡니다. 수동·공유 지식은 세션 없이 저장합니다. 전역 `pantry` 연결은 없습니다.

## 갱신과 제거

검증한 배포 폴더에서 다시 설치하고 훅을 검토하세요. 제거는
`agy plugin uninstall zeta4g-pantry`입니다. 정책과 진행 기록은 직접 지울 때까지
남습니다. 제거하기 전에 미확인 저장을 정리하세요.

[검증 명령](README.md#verify-in-disposable-profiles)은 임시 프로필만 사용합니다.
실제 CLI를 로컬 모의 모델과 stdio 모의 서버에 연결해 기록 한 건을 저장하고
원래 ID로 다시 읽어 인수인계를 마치는 과정까지 시험합니다. 계정 로그인은
시험하지 않습니다. 운영 OAuth 연결과 다른 클라이언트에서 다시 읽기는 아직
확인하지 않았습니다. 별도 네트워크에서 루프백만 허용하고
`python3 -B -m tests.agy.guard_session`을 실행하면 정상 호출과 기동 실패,
시간 초과 때 MCP 차단과 일반 셸·파일 도구 실행을 함께 확인합니다.
CI는 `agy`가 필요 없는 첫 번째 명령만 실행합니다.
