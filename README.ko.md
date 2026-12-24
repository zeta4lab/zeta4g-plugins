# Zeta4G Pantry

[English](README.md) · **Claude Code `0.3.0-beta.8` · Codex `0.3.0-beta.7`**

저장소별로 작업 진행 상황을 기록하고, 중단한 작업을 재개하거나
승인한 인수인계를 직접 운영하는 Zeta4G에서 검증할 수 있습니다.

사용하는 CLI에 맞는 설치 안내를 선택하세요. 두 CLI에서 설치 이름은
`zeta4g-pantry@zeta4g`로 같고, 각자 저장소 루트의 전용 마켓플레이스를 읽습니다.

| CLI | 설치와 설정 | 패키지 | 마켓플레이스 | 테스트 |
| --- | --- | --- | --- | --- |
| Codex | [Codex 안내](docs/codex/README.ko.md) | [plugins/codex](plugins/codex/zeta4g-pantry/) | [.agents/plugins](.agents/plugins/marketplace.json) | [tests/codex](tests/codex/) |
| Claude Code | [Claude Code 안내](docs/claude/README.ko.md) | [plugins/claude](plugins/claude/zeta4g-pantry/) | [.claude-plugin](.claude-plugin/marketplace.json) | [tests/claude](tests/claude/) |

## 임시 프로필로 시험하기

Git, Python 3.11 이상과 시험할 CLI가 필요합니다. 신뢰하는 저장소의
최상위 폴더에서 해당 CLI의 명령을 실행하세요.

```sh
python3 -B -m tests.codex.install
python3 -B -m tests.claude.install
```

Claude Code beta.8은 기존 OAuth 클라이언트와 고정 콜백 포트를 그대로 사용합니다.
[저장소별로 한 번 등록](docs/claude/README.ko.md#기존-oauth-연결-사용하기)하면
개발 요청마다 Pantry가 자동으로 적용됩니다. 두 패키지의 버전은 별도로 관리합니다.

## 요청마다 한 번만 처리하기

두 패키지는 각각 훅 8개와 `setup`, `doctor`, `status`, `handoff` 스킬을
제공합니다. 개인용 `pantry`를 한 번 연결하면 각 CLI에서 활성화된
`handoff`가 개발 요청을 한 번만 정리합니다. 작업을 재개하면 앞서 정리한
내용을 재사용합니다. 프롬프트만 다듬어 달라고 하면 초안만 돌려줍니다.

두 CLI에서 작업 경로와 권한을 각각 등록하고, 별도 기기 별칭과 세션을
사용하세요. 호환 버전은 플러그인을 갱신해도 개인 스킬이 그대로 유지됩니다.
바뀐 훅은 해당 CLI에서 검토하세요.

## 배포와 이용 조건

[개인정보 처리](PRIVACY.md) · [보안 안내](SECURITY.md) · [라이선스](LICENSE)

개인 사용과 직접 관리하는 인프라에서의 조직 내부 사용을 허용합니다.
제3자에게 SaaS, 호스팅, 관리형 서비스나 클라우드 서비스로 제공하려면
무료인 경우에도 별도 서면 허가가 필요합니다. 기존
[Apache-2.0](LICENSE-APACHE) 허가는 유지됩니다. 서버에는 별도 이용 조건이 적용됩니다.
