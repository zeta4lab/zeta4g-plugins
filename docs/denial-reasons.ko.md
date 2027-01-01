# 메모리 호출이 거절된 이유 확인하기

[English](denial-reasons.md) · [저장소 안내](../README.ko.md)

`my-zeta4g` 호출을 거절할 때 원인과 다음에 할 일을 함께 알려 줍니다. 고정된
영어 문구에 거절된 값, ID, 경로와 서버 응답을 옮겨 적지 않습니다. 계정 연결을
쓰면 두 번의 `memory_brief` 모두 `repository_binding`을 유지하세요.

| 안내 내용 | 의미 | 다음에 할 일 |
| --- | --- | --- |
| Project access is unconfirmed | 사용자 요청마다 권한을 새로 확인해야 함 | `project` 없이 `memory_brief`, 이어서 프로젝트를 지정해 호출 |
| Project access is confirmed, but context is not | 프로젝트만 확인함 | 해당 프로젝트로 `memory_brief` 호출 후 재시도 |
| Pantry did not record this prompt | 다른 폴더에서 요청을 받았거나 훅이 요청을 놓침 | 저장소에 머문 상태에서 새 요청 보내기 |
| Outside a Git checkout | 이 대화에서 작업할 프로젝트를 고르지 않음 | 메시지에 나온 프로젝트 하나를 project 체크포인트로 지정 |
| Not registered | 이 저장소에 승인된 등록이 없거나 Git이 저장소를 읽지 못함 | doctor 실행 |
| The content check rejected … | 표시된 필드가 표시된 규칙에 걸림 | 그 필드만 고쳐 쓰기. 권한 문제가 아님 |
| `request_id` 또는 `start_key` | ID가 없거나 다른 입력에 재사용했거나 다른 대화의 것임 | 같은 입력에만 요청 키 재사용. 작업 시작 키는 훅이 준 값만 사용 |
| Scope, project, arguments, agent, device | 등록 정보나 호출 형식과 다름 | 표시된 부분 고치기 |
| An earlier save is unverified | 앞선 저장을 다시 읽어 확인하지 못함 | 먼저 `memory_get`으로 확인 |
| Read the current record first | 수정하려면 이번 요청에서 그 기록을 먼저 읽어 확인해야 하며, 이미 대체된 기록은 고칠 수 없음 | `ids=[id]`로 `memory_get` 호출 후 수정 재시도 |
| Pantry updates only personal records | 공유 메모리를 쓰는 저장소임 | 정정 내용을 로컬에 남기거나 새 기록 저장을 승인받기 |
| Check this topic | 같은 주제의 기존 기록이 교체될 수 있음 | 해당 주제를 조회하고 활성 기록을 읽은 뒤 교체 승인받기 |
| Read both active records | 기록 간 연결을 위해 양쪽의 확인이 필요함 | 현재 프로젝트와 범위에서 두 ID를 각각 읽기 |
| Read-only, no confirmed write access | 작업 경로나 계정에 쓰기 권한이 없음 | 요약을 로컬에 남기기 |
| Connection, policy, account mode, account lookup | 로컬 설정이나 계정 연결이 등록과 다름 | 로컬에서 작업하고 doctor 실행 |
| Already sent, another hook | 같은 호출이 반복되었거나 동시에 처리 중임 | 결과 기다리기 |
| Could not finish checking this call in time | Git이나 디스크가 느려 제한 시간 전에 검사를 멈춤. 호출은 전송되지 않았고 로컬 기록도 되돌림 | 한 번만 재시도하고, 반복되면 로컬에서 작업하며 doctor 실행 |
| Could not clear its local record | 호출은 전송되지 않았지만 디스크가 느려 로컬 기록을 되돌리지 못함 | 저장이었다면 같은 요청 안에서 `cancel-save` 체크포인트를 한 번 보낸 뒤 status 체크포인트 확인. 그 외에는 로컬에서 작업하고 doctor 실행 |

내용 검사는 형식, 길이, 줄바꿈, 주소, 경로, 인증 정보의 이름과 형태, IP 주소,
긴 숫자, 인증 파일 이름, 끊김 없이 이어진 32자 이상의 문자열을 확인합니다.
하이픈으로 이어진 긴 파일명도 마지막 규칙에 걸립니다. 파일명을 일반 문장으로
풀어 쓰세요. 개인 [참조](memory.ko.md)는 `refs` 또는 체크포인트의 `files`에
인증 파일 이름과 절대 경로도 넣을 수 있습니다. 비밀 값이나 파일 내용은 제외하세요.

저장소 밖 폴더에서도 등록된 개인 프로젝트를 다룰 수 있습니다. 에이전트가
프로젝트 이름을 한 번 지정하면 그 대화가 끝날 때까지 해당 저장소의 등록 정보를
적용합니다. 대화 도중 저장소로 옮겨도 다음 요청부터 저장할 수 있습니다.
등록하지 않은 다른 저장소에는 Git이 읽지 못하는 경우에도 이 선택이 적용되지
않습니다. `updates --auto`도 저장소 밖에서는 적용되지 않습니다. 연결된 작업 트리는
저장소 밖이 아니며 주 저장소의 등록과 자동 승인을 따릅니다. 계정으로만 연결한
저장소는 지금처럼 그 저장소 안에서 요청해야 합니다.

안내문에 없으면 같은 호출을 그대로 반복하거나 프로젝트를 바꾸거나 다시
로그인하지 마세요. 훅 자체가 실패하거나 시간을 넘기면 Claude Code는 호출을
차단합니다. Codex에서는 검사가 2초를 넘기면 Pantry가 거절합니다. 다만 Python이
없는 경우처럼 훅을 시작하지 못하거나, 디스크 쓰기가 막혀 Codex의 제한 시간인
3초 안에 답하지 못하면 Codex의 승인 설정을 따릅니다. Antigravity
패키지는 Python이나 훅이 고장 나면 거절로 응답합니다.
