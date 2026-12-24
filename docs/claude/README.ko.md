# Zeta4G Pantry · Claude Code

[English](README.md) · [플러그인](../../plugins/claude/zeta4g-pantry/) · [저장소 안내](../../README.ko.md)

Claude Code 2.1.357, Git, Python 3.11 이상을 기준으로 검증했습니다.
기존 공개 태그에는 이 패키지가 없습니다. `.claude-plugin/marketplace.json`과
`plugins/claude/zeta4g-pantry`가 있는 현재 작업 사본을 사용하세요.

## 설치하기

신뢰하는 저장소 루트에서 실행하세요. 로컬 마켓플레이스는 저장소의 코드를
직접 읽을 수 있으므로, 변경 내용을 확인한 뒤 갱신하세요.

```sh
claude plugin validate .claude-plugin/marketplace.json --strict
claude plugin validate plugins/claude/zeta4g-pantry --strict
claude plugin marketplace add "$PWD"
claude plugin install zeta4g-pantry@zeta4g --scope user
claude plugin details zeta4g-pantry@zeta4g
```

활성 설치본 하나에 스킬 4개와 훅 8개가 있는지 확인하세요. `/hooks`에서
명령을 검토하고 Claude Code를 다시 여세요. MCP 서버는 별도로 관리합니다.

## 작업 경로와 전역 스킬 연결하기

작업할 Git 저장소에서 `/zeta4g-pantry:setup`을 실행해 먼저 아래와 같이 요청하세요.

> alpha 프로젝트에 이 작업 경로를 등록할 설정을 보여 줘.
> 표시명은 Example, 기기 별칭은 workstation으로 하고 로컬 체크포인트만 사용해.

기본값은 로컬 전용입니다. 제목 자동 지정은 등록할 때 `--auto-title`로 선택합니다.
첫 개발 요청에서 이미 정한 제목을 유지하고, 비어 있을 때만 제한된 단어 목록으로
제목을 만듭니다. 별도 작업 트리는 `--worktree-of`로 주 저장소를 지정해 각각 등록하세요.

전역 연결은 같은 스킬에 따로 요청하면 됩니다.

> 이 기기의 Claude Code 전역 pantry 연결을 미리 보여 줘.

각 미리보기를 확인하고 원하는 변경만 적용하세요. 사용자 설정은 기본 프로필에서
`~/.config/zeta4g-pantry/claude-policy.json`과 `~/.claude/skills/pantry/SKILL.md`에
분리됩니다. 별도 프로필은 `$CLAUDE_CONFIG_DIR/zeta4g-pantry/claude-policy.json`에
경로를 따로 등록합니다. 기존에 직접 작성한 스킬은 덮어쓰지 않습니다. `/pantry`는 활성화된
`zeta4g-pantry:handoff`에 한 번만 위임합니다. `/zeta4g-pantry:doctor`에서
`global_skill=linked`와 `duplicate_plugins=false`를 확인하세요.
`/zeta4g-pantry:status`로 미확인 작업을 볼 수 있습니다.

## 원격 메모리 사용하기

직접 관리하는 HTTPS 주소로 아래 예시를 바꾸세요. Claude Code 사용자 범위에
`my-zeta4g` 하나만 등록하고 `/mcp`에서 해당 계정으로 인증합니다.

```sh
claude mcp add --scope user --transport http my-zeta4g https://memory.example.invalid/oauth/mcp
```

작업 경로 등록 시 `--memory-scope personal` 또는 별도로 승인된
`--memory-scope shared`를 선택하세요. 기본 권한은 읽기이며 쓰기는
`--mode write`로 별도 설정합니다. 계정 모드와 프로젝트 권한이 맞을 때만
조회합니다. 세션을 수동으로 관리하며, 저장 전에는 대상 프로젝트와 공개 범위,
내용을 승인받고 저장 후에는 원래 세션 연결까지 확인합니다. 토큰 환경변수와
로컬 브리지의 [연결 조건](README.md#optional-zeta4g-memory)도 확인하세요.

## 갱신과 제거

호환 버전은 `claude plugin update zeta4g-pantry@zeta4g --scope user`로 갱신하고
훅을 검토한 뒤 다시 여세요. 전역 연결을 다시 실행할 필요가 없습니다.
제거 전에는 미확인 작업을 정리하고 설정 스킬에서 전역 연결 복원을 요청하세요.
데이터를 남기려면 `claude plugin uninstall zeta4g-pantry@zeta4g --scope user --keep-data`를
사용합니다. 별도 경로 정책은 유지됩니다.

[검증 명령](README.md#verify-in-disposable-profiles)은 임시 프로필을 사용합니다.
실제 CLI와 로컬 모의 서버로 훅 전달과 조회를 검증하며 운영 메모리에 접속하지 않습니다.
