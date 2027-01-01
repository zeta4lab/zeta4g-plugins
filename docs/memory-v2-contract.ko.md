# 기억 도구 개편 전 Pantry 호출 계약 시험

2027-01-01. 서버의 5묶음 1단계와 함께 검증하는 로컬 시험 계획이다.
기준은 Pantry `3bdeb260e07c9839ab7a31617e52127449df8fb5`와 서버
`fd120b18c12cbcd7694013e9e09c6a40ac9ef00c`다. 패키지·훅·스킬·버전 변경은 후속 승인 대상이다.

- [x] 세 패키지의 도구 허용·거절, 저장·재조회·수정·PR 연결, 도움말과 지침을 대조했다.
- [x] 전송기와 모델의 정책 확인을 구분했다. 실제 명령 배열, 요청·응답 필드와 권한을 시험했다.
- [x] 합성 대기 항목을 고정했다. 전송 중단 뒤 바인딩·순서·해시·시작 키·차례 키 유지와
  철회·만료 시 전송 중지를 확인했다. 현행 통과와 다음 계약의 예상 실패를 구분한다.

## 호출자가 실제로 쓰는 값

기준 커밋에는 SQLite 경합과 전송 인계 복구가 들어 있다. `6f1247b`에서 만든 큐만으로
이 후보를 검증할 수 없다. 아래 이름은 일반 도구에서 `memory_`를 뺀 것이다.

| 현행 호출 | 전환 시험의 기대값 | 유지할 검사 |
|---|---|---|
| `projects` | 프로젝트 없는 `brief` | 정책 응답을 요청과 짝지어 확인한다. `mode,projects,project_access`와 개인의 `personal_references`, 자동 저장 정책, 해당 시 `repository_binding`을 확인한다. |
| `context,stats` | 프로젝트를 지정한 `brief` | 프로젝트가 반드시 일치해야 한다. 목록용 확인을 대신할 수 없다. `shared`를 명시한다. 기억 후보와 통계를 구분한다. |
| `search,get` | `search(types)`, `get(ids)` | 모든 ID의 원래 프로젝트와 읽을 자격을 먼저 검사한다. 응답의 `items`를 순서대로 검증한다. 대기 중 쓰기는 단일 ID만 허용한다. 이력·통계·관련 후보를 쓰기 증명으로 쓰지 않는다. |
| `by_pr` | `trace` | 현재 프로젝트의 정확한 PR에서 `REFERENCES` 한 단계만 역추적한다. `shared_only`와 양 끝의 범위를 확인한다. |
| 검토 후보 | `review` | 읽기만 허용한다. 후보를 사용자의 수용이나 수정 승인으로 처리하지 않는다. |
| `save` | `save(basis,…)` | 본인이 승인한 지속 지식만 허용한다. 선택된 범위·장비·작성자·내용·시작 키·요청 키와 서버의 `id,session_id,duplicate`를 대조한다. |
| `update` | `revise(action=edit)` | 개인의 활성 원본을 읽고 제목·본문·중요도만 고친다. 새 ID와 나가는 `SUPERSEDES`, 세션·참조 유지 여부를 다시 읽는다. 현행 Pantry에는 Manage용 `supersede`가 없다. `replace`로 권한을 넓히지 않는다. |
| `link(refs,related_id)` | `link(relation,target)` | 한 번에 한 끝점을 연결한다. 같은 프로젝트의 검증된 기억과 정확한 참조만 허용한다. 재조회 전에 같은 쓰기를 다시 보내지 않는다. |
| `session_start,session_end` | 모델 호출에서 제거 | 개인 작업 세션은 `work turn`이 열 수 있고 전송기가 `work session`으로 닫는다. 수동·공유 저장은 아래 별도 결정을 따른다. |

- 현행 훅은 읽기 6개와 쓰기 5개를 다룬다. 새 일반 도구는 읽기 5개와 쓰기 3개다.
  `memory_work_{turn,steps,review,session,export}`와 `memory_secret_{set,list,get,delete}`는
  모델용 일반 호출에 추가하지 않는다. `pantry_workspaces,pantry_repository,pantry_connect`는
  기존 탐색·연결 단계와 별도 권한 검사를 유지한다.
- 저장 뒤 `memory_get`의 `memory,links`와 필요할 때만 `matched_refs`를 확인한다.
  `IN_SESSION`이 이번 세션일 때만 보고 도우미의 `derived`에 ID를 넣는다. 다른 세션의
  중복 기억은 옮기지 않는다. 본문이 같아도 ID·프로젝트·범위·활성 상태와 작성자를 다시 확인한다.
- 수동·공유 경로에는 기존 세션 ID를 요구하는 분기가 남아 있다. 서버 전환 전에
  세션 없이 승인된 일반 저장을 검증할지 결정해야 한다. 승인·검증이 끝나기 전에는 이 경로를
  허용하지 않는다. 임의 시작 키를 만들거나 계정·프로젝트 제외, 로컬 전용을 해제하지 않는다.

## 전송기와 대기 항목

- `sender.Cli.current`는 로컬 OAuth 상태에서 `connected` 또는 갱신 가능 여부, `client_id`,
  `resource`와 쓰기를 확인한다. 전송 때마다 현행 `z4g memory projects --stdin`을
  `z4g memory brief --stdin`으로 동시에 변경한다. 입력에는 바인딩만 보낸다.
  `personal_autosave.agent`는 CLI에서 `cli`, 모델 쪽에서 `codex,claude,agy` 중 해당 값이다.
  이 필드로 권한을 부여하지 않는다. 작업을 전송할 에이전트는 원래 큐의 값을 쓴다.
- 등록된 개인 계정과 한 프로젝트, 일치하는 바인딩, `role=write`,
  `write_consent_required=false`를 검증한다. `unset`이면 `revision=null,autosave=false`,
  `enabled`이면 유효한 개정과 `autosave=true`가 필요하다. 연결·정책 거절이 있으면
  변환·비밀 조회·전송을 진행하지 않는다. 주체 해시가 없으면 새 바인딩 응답이 필요하다.
  고정 주체가 있는 브리지의 대기를 다른 CLI 계정에 넘기지 않는다.
- 그 다음에만 CLI의 `secret list`와 필요한 `secret exec`로 등록 값을 가린다.
  전송 순서는 최초 turn, steps 조각, 보완 turn, 해당 시 review와 session이다. 응답은
  turn·steps의 `episode`, review의 `step`, session의 `session_id`가 필요하다. 마지막 steps에서
  `complete`를 확인한다. 종료 75는 재시도, 1은 거절이다. 정책 확인의 종료 1은 별개로
  HTTP 403과 연결 장애를 구분한다. 7일, 1,024건, 최대 24회와 단일 전송기 조건을 유지한다.
- [대기 자료](../tests/fixtures/pantry-070-pending.json)는 `3bdeb26`의 합성
  `tests.test_sender.Delivery`에서 첫 turn 뒤 최종 steps 응답을 잃은 상태다.
  임시 경로와 그 해시만 자리표시자로 바꿨다. `policy,heads,pending` 행을 실제 SQLite에 넣고
  1번 위치에서 재개한다. `steps_sha256`과 `batch`는 이전 후보에서 만든 값이다.
  캡처와 등록 조회는 합성 대역이다. 실제 등록 재구성과 훅 경합은 기존 회귀가 별도로 다룬다.
  `receipts,totals`와 대기 중인 `.pending` 확인 파일도 남긴다. 같은 조각과 위치의 확인만
  한 번 전진시킨다. 중복·오래된 확인은 건너뛴다.
- 전환 전 미확정 `pending_save`는 구 계약으로 먼저 대조한다. 이름이나 `basis`를 바꿔서
  재시도하지 않는다. 이미 저장된 메모리 ID, 대기 중인 원래 차례 키와 시작 키를 재발급하지 않는다.

## 서버 교체와 함께 바꿀 최소 범위

- [ ] 각 패키지의 `hooks/memory.py,lifecycle.py`에서 허용 인자와 사전·사후 이벤트를
  함께 바꾼다. `brief`의 프로젝트 필드 유무로 정책과 맥락을 구분한다. 응답을 같은 호출과
  짝지은 뒤에만 권한이나 후보를 기록한다. 후보는 읽기 허용이며 저작·수정 승인이 아니다.
- [ ] Codex `hooks/hooks.json`의 좁은 `PermissionRequest` 목록은 현행
  `projects,context,search,session_start,save,update,get`과 발견 3개다. 두 조회를
  `brief`로 합치고 세션 시작을 빼며 `update`를 `revise`로 바꾼다. 넓은 사전·사후 검사를
  유지한다. 패턴 일치만으로 승인하지 않는다. 기존 수정용 자동 승인은 같은 차례·입력·
  사전 허용과 `revision.approved`를 모두 대조해 `edit`와 해당 단건 검증으로 한정한다.
  `manage.py` 안내도 맞춘다. agy의 `discovery.configured`는 발견·저장소 조회와
  `brief,search,get`을 요구하고 처음 생성할 때만 `pantry_connect`도 필요하다.
- [ ] 공통 코드는 Codex 원본에서 변경하고 `scripts/sync_shared.py`의 복제 목록을 따른다.
  `artifacts.py,revision.py,denial.py`에서 연결·수정·실패 안내를 맞춘다.
  `sender.py`의 정책 확인 명령과 오류 분류를 함께 바꾼다. `work.py`는 정책 소비와
  차례 연결, `wire.py`는 전송 바이트를 회귀 검사한다. 저장 형식·장비 정책·
  보고 도우미·일반 명령 가드를 변경할 필요는 없다.
- [ ] 세 패키지의 handoff·setup·status·doctor와 `GOAL-CONTRACT.md`를 대조한다.
  agy의 스킬에는 `zeta4g-` 접두사가 있다. 저장소의 메모리·자동 저장·등록·거절 안내와
  한영 문서도 같이 바꾼다. 양쪽 후보를 함께 검증한 뒤 전환한다.

## 격리 시험 결과

- `python3 -B scripts/sync_shared.py --check` 통과. 공통 모듈 19개와 패키지별
  복제 목록을 대조했다. 공통 CI 대상 9개 모듈에서 79건, 세 클라이언트의
  `test_denials`와 Codex `test_work`에서 151건이 통과했다. Codex·Claude 공통 시나리오와
  agy의 `test_workspaces` 32건에서 첫 연결, 호출 짝, 도구 필터, 경로·계정 제외를 확인했다.
- `python3 -B -m tests.contract_v2 --current` 9건 통과. 합성 호스트 이벤트로
  세 패키지의 실제 훅을 호출했다. 앞의 저장·재조회·PR 연결·수정과 보고 경로, 작업·
  비밀·내보내기 호출 거절, 큐 복구·교체·만료를 확인했다. 위 시험을 포함해 중복 없는
  unittest 식별자 271개가 통과했다.
- 같은 명령의 `--v2`는 예상대로 종료 1이다. 세 패키지의 첫 `brief` 거절,
  Codex 권한 요청의 옛 수정 이름, 두 큐 시험의 `projects --stdin` 차이로
  실패 보고가 6개였다. 첫 거절 뒤의 새 저장·재조회 동작은 아직 확인할 수 없다.
- `python3 -B -m tests.cli_delivery "$Z4G_BIN"`에서 기준 서버 소스로 빌드한 공개 CLI와
  합성 HTTPS 응답을 사용했다. 기존 시험 대역의 `ok`만으로는 실제 CLI가 75를 반환했다.
  대역을 작업별 영수증에 맞추고 4종 각각 누락 시 재시도를 확인했다. 257단계가
  10단계 1,033,315바이트와 247단계 847,530바이트로 나뉘었다. 가림과 거절도 통과했다.
- 별도 교차 시험은 실제 전송기·CLI·MCP·Base를 연결했다. 첫 최종 steps 성공 직후에만
  응답 유실을 주입했다. 같은 차례와 조각이 재전송됐고 보완·늦은 종료 뒤 추가된 기록은
  Episode 1개와 Step 3개였다. 기존 행은 같았다. 이때 등록과 캡처·OAuth 응답은 합성했고
  큐 시계를 주입했다. 실제 설치·로그인·훅 신뢰와 운영 기록은 확인하지 않았다.
