# 개인 폴더와 GitHub 저장소를 계정에 연결하기

[English](account-repositories.md) · [Codex](codex/README.ko.md) · [Claude Code](claude/README.ko.md) · [agy](agy/README.ko.md)

개인 폴더와 GitHub 소유자를 계정에서 한 번 승인하세요. 예를 들어 Linux의 `/home/alice/github/example`과
macOS의 `/Users/alice/github/example`은 `~/github/example` 한 줄로
처리됩니다. 다른 위치도 쓰면 그 상대 경로를 같은 계정 목록에 추가하세요.

| 어디에서 | 필요한 작업 |
| --- | --- |
| 계정에서 한 번 | 개인 폴더와 GitHub 소유자 조합 승인 |
| 저장소별 선택 | 특정 기존 프로젝트를 쓰려면 직접 연결합니다. 연결이 없는 저장소는 첫 개발 요청에 빈 개인 프로젝트가 생깁니다 |
| 계정에서 선택 | [개인 메모리 자동 저장](personal-autosave.ko.md) 승인 및 제외 목록 관리 |
| 각 기기의 앱 | 플러그인 한 개 설치, 훅 검토, 같은 계정의 기존 `my-zeta4g` OAuth 로그인과 GitHub CLI 로그인 확인 |

자동 생성에는 `pantry_connect`를 지원하는 플러그인·인가 서버·MCP가 모두
필요합니다. 이전 설치본도 기존 직접 연결은 계속 사용할 수 있습니다. 기본 사용자
프로필에서 Git, Python 3.11 이상과 [GitHub CLI](https://cli.github.com/manual/gh_api)를 사용하세요.
새 기기에서는 폴더·소유자·기기 별칭을 입력하거나 설정 파일을 복사할 필요가
없습니다. 플러그인은 앱별 별칭을 자동으로 만들고 기존에 고정된 별칭을 유지합니다.

## 1. 계정에서 개인 폴더와 소유자 승인

인가 서버의 개인 설정 화면을 여세요. Codex 또는 Claude Code에서는 설치한
`setup` 스킬에 개인 폴더 설정 링크를 요청할 수도 있습니다. 직접 실행하려면
`PANTRY`를 해당 앱의 신뢰하는 사용자 설치본 절대 경로로 지정합니다.
저장소에 들어 있는 스크립트를 설정 도구로 실행하지 마세요.

```sh
python3 -I -B "$PANTRY/hooks/manage.py" autosave --account
```

이 명령은 기존 연결의 설정 링크만 표시합니다. 브라우저에서 서비스와
계정을 확인한 뒤 **Personal folders and GitHub owners**에 허용할 전체
목록을 한 줄씩 입력하세요.

```text
~/github/example example
~/src/notes notes-owner
!~/github/example/private
```

- 한 줄은 폴더와 소유자 한 쌍입니다. 첫 번째 줄은 `example` 소유의
  저장소만 허용합니다. `!`는 해당 하위 폴더와 그 아래 전체를 제외합니다.
- 모든 기기에서 본인이 관리하는 개인 전용 상위 폴더만 지정하세요.
  홈 전체, 회사·혼합·공유 경로, 저장소 자체는 제외하세요. 플러그인과
  `gh`는 이 폴더 밖에 두세요.
- 허용과 제외는 각각 최대 32개입니다. `~/` 뒤에 최대 12단계, 192자를
  쓸 수 있습니다. 각 폴더 이름은 ASCII 영문 또는 숫자로 시작하며
  영문·숫자·점·밑줄·하이픈을 합쳐 최대 64자입니다. 폴더 대소문자는
  구분합니다. GitHub 소유자 이름은 소문자로 비교합니다.

본인이 모든 기기에서의 사용에 체크하고 **Save personal workspaces**를
누르세요. 기존 저장소 등록, 자동 저장 동의와 OAuth 연결은 유지됩니다.
한 번에 한 양식만 제출할 수 있어 다른 설정은 화면을 새로 열어 변경하세요.

## 2. 특정 기존 프로젝트에 연결하려는 경우

자동으로 연결하려면 이 단계를 건너뛰세요. 기존 프로젝트를 지정하려면
Codex 또는 Claude Code에서 신뢰하는 복제본의 `origin`을 먼저 확인하세요. 아래 명령은 해당 소유자와 저장소 이름을
GitHub에 보내 숫자 ID와 공통 이력을 확인합니다. 프로젝트는 이미 있는
개인 쓰기 프로젝트의 정확한 ID를 사용하세요.

```sh
python3 -I -B "$PANTRY/hooks/manage.py" repository --project alpha --verify-current
```

기기에서 직접 지정한 개인 폴더가 있다면 `--verify-current`는 생략합니다.
명령은 등록할 한 줄과 링크만 표시합니다. 브라우저에서 본인이
**Personal repositories**의 **Registration line**에
`github.com/OWNER_ID/REPOSITORY_ID alpha` 형식의 결과를 붙여 넣고
확인 후 **Register repository**를 누르세요. 최대 128개까지 등록할 수
있습니다. 같은 내용으로 다시 등록해도 연결은 바뀌지 않습니다.

## 3. 자동 연결 확인

`doctor --json`은 로컬에서만 검사합니다. `workspace_policy=check-at-runtime`,
`registration=check-at-runtime`, `memory_scope=local`은 개발 요청에서
계정 확인을 기다리는 상태입니다. 일반 대화, 상태 확인, 로컬 전용 요청에는
자동 조회가 없습니다.

1. 개발 요청이 들어오면 먼저 기존 경로 제한을 확인합니다. 계정 규칙이
   필요할 때만 `pantry_workspaces`를 빈 인자로 한 번 조회합니다. Codex
   전역 검사기의 `scope=workspace`에서는 이 조회만 허용합니다.
2. 훅에서 현재 경로와 소유자, 제외 목록을 대조합니다. 일치하면 등록 여부를
   확인하기 전이라도 후보 소유자와 저장소 이름을 GitHub에 보냅니다.
   `github.com`의 HTTPS 또는 SSH `origin` 한 개와 기본 브랜치의 최근
   커밋 100개 중 하나가 포함된 로컬 HEAD 이력 4,096개를 확인합니다.
   연결된 작업 트리와 원본 경로 모두 조건을 충족해야 합니다(검증된 호스트 관리
   링크 워크트리 `<원본>/.claude/worktrees/<이름>` 및 `~/.codex/worktrees/<id>/<이름>`은
   제외 규칙을 유지하면서 원본 경로의 개인 폴더 규칙을 따릅니다).
3. `scope=discovery`에서 훅이 제시한 저장소와 폴더 규칙의 식별값으로
   `pantry_repository`를 한 번 조회합니다. 기존 연결이 우선입니다. 정상 응답에서
   프로젝트와 연결값이 모두 비어 있을 때만 훅이 같은 식별값 두 개로
   `pantry_connect`를 한 번 요청합니다. Codex 전역 검사기도 이때만
   `operation=pantry_connect`를 표시합니다. MCP로 경로·URL·이름을 보내지 않습니다.
4. 새 프로젝트 ID는 `repo-` 뒤에 검증된 저장소 지문의 앞 32자리 16진수를
   붙입니다. 서버가 전체 지문과 소유자를 확인합니다. 여러 앱에서 동시에 열어도
   같은 프로젝트를 사용합니다. 계정당 최대 128개까지 자동 생성합니다.
   이 과정에서 세션이나 메모리 기록은 생기지 않습니다.
   이후 매번 `repository_binding`을 포함하고 `memory_projects`로
   해당 개인 프로젝트 한 개의 쓰기 권한을 확인합니다. 확인에 실패하거나
   모호하면 로컬 작업만 유지합니다.
5. 전역 스킬과 설치본은 같은 요청을 한 번만 처리합니다. 기기와 앱의 세션은
   구분합니다. 자동 저장을 켠 경우 같은 개인 프로젝트의 정규화한 요약이
   일치하면 원본 한 건과 최초 세션 연결을 재확인합니다. Codex와 Claude Code에
   준 계정 자동 저장 동의는 agy의 자동 연결에 적용되지 않습니다.

첫 개발 요청에서 Claude Code와 agy는 계정 확인 전에 정해진 표현으로 작업
제목을 붙일 수 있습니다. 이때 프로젝트 이름을 추측하지 않습니다. Codex는
연결이 확인되면 신뢰할 수 있는 로컬 CLI로 같은 요청에서 스레드 제목을
갱신합니다. 명시한 제목 유지 요청이 우선입니다. 제목만으로 접근 권한이 생기지 않습니다.

## 기존 설정과 해제

- 직접 등록한 로컬·읽기 전용·공유 경로와 기기별 폴더 정책이 우선입니다.
  기기 정책은 `workspace_policy=device`로 표시합니다. 기존 연결은 기기 규칙으로
  확인합니다. 새 프로젝트는 계정의 개인 폴더 규칙에도 맞아야 생성됩니다.
- 플러그인만 쓰는 새 기기에는 전역 스킬이 필수가 아닙니다. 예전 Codex 전역
  검사기를 갱신하거나 연결을 복구하려면 `setup-global --account-workspaces`로
  미리 본 뒤 확인한 명령에 `--apply`를 붙이세요. 기존 정책과 사용자 정의
  코드를 덮어쓰지 않습니다. 예전 검사기의 첫 줄에 적힌 Python 경로가 다른 것은
  괜찮습니다. Codex의 `doctor --json`에
  `global_path_gate=review`가 표시되면 갱신이나 파일 확인이 필요합니다.
  `absent`는 플러그인 단독 사용, `device-only`는 예전 기기 정책용 검사기를 뜻합니다.
  `ready`는 설치한 파일이 설치 당시 기록과 일치한다는 뜻입니다. 이전 검사기도
  `ready`로 표시되면서 안전한 Git 설정이 있는 작업 트리를 거부할 수 있습니다.
  이때 검사기를 갱신하면 새 규칙이 적용됩니다. 이 명령은 자동 인식도 다시 켜므로
  중지 상태를 유지하려면 건너뛰세요. 별도 Claude 프로필은 직접 설정하세요.
- Codex와 Claude Code에서 기기 전용 폴더를 지정하려면 `setup-global`에 `--personal-root`,
  `--github-owner`, `--device`, `--gh`와 필요한 `--exclude-root`를 사용하세요.
  이 앱에서 자동 연결을 일시 중지하려면 `setup-global --disable-repositories`를,
  복구하려면 `setup-global --account-workspaces`를 미리 보고 `--apply`로 적용하세요.
- 계정 전체에서는 **Clear personal workspaces**로 폴더를 해제하거나
  **Remove**로 수동 연결을 제거하세요. 다음 서버 검사부터 예전 연결값을
  거부하며, 직접 다시 등록할 때까지 자동 연결도 차단합니다. 특정 경로에서
  자동 연결을 중지하려면 해당 폴더를 제외하세요. 별도로
  승인한 기기 설정, 기존 기록과 로그인은 유지됩니다. 자동 저장만 중지하려면
  계정의 제외 목록이나 해당 경로의 `autosave --disable`을 사용하세요.
