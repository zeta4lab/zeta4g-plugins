# Try Zeta4G Pantry in a disposable Codex profile

[한국어 안내](README.ko.md) · [English guide](README.md)

## 내 설정을 그대로 두고 설치해 보기

Git, Python 3.11 이상과 Codex CLI가 있는 환경에서 이 저장소의 최상위 폴더로
이동해 아래 명령을 실행하세요. 별도 데이터베이스나 계정 없이 확인할 수 있습니다.

```sh
python3 -B -m tests.codex.install
```

The [demo](../../tests/codex/install.py) copies the package and marketplace into a
temporary directory, sets a fresh HOME and CODEX_HOME, and runs the installed
Codex CLI. It asks the local App Server for the skill and hook lists. It
does not trust hooks or make a model request.

아래는 표본 스킬이 추가되기 전 Linux ARM64와 Codex CLI 0.180.0에서 실행한
결과입니다. 이번 후보의 설치 시험은 기존 훅 수를 유지하고 `sample`을 포함한
스킬 다섯 개를 확인하도록 바뀌었습니다.

```text
Installed zeta4g-pantry@zeta4g 0.6.2
Discovered setup, doctor, status and handoff with 10 hooks awaiting review
Checked the installed helpers in an isolated checkout
One global entry follows the updated handoff with ten unique plugin hooks
Removed the plugin and marketplace from the test profile
```

마지막 두 줄은 임시 복사본에 시험용 버전을 적용하고 제거한 결과입니다.
실제 계정에 설치하거나 훅을 승인하지 않습니다. 설정 도구와 훅 명령은 별도의
임시 저장소에서 가상 설정으로 실행합니다. 메모리 서버에 접속하지 않습니다.

## Install in your own profile

Use one set of commands in the [installation guide](README.md#install-the-github-preview).
Then configure the [memory connection](connections.md). From the **target Git
checkout** ask Codex to run the Pantry setup skill. You can also run the
same helper yourself. Set `PANTRY_ROOT` to the absolute installed plugin
directory shown as `installedPath` by `codex plugin add zeta4g-pantry@zeta4g --json`.
Inspect the helper first. Keep the current directory in the target checkout.

```sh
python3 -I -B "${PANTRY_ROOT:?Set the installed plugin directory}/hooks/manage.py" setup --label Example --project alpha --device workstation --memory-scope personal
```

This example uses a new manual profile and a personal OAuth account. The preview reads
local files and prints a summary.

```text
Project alpha | read | memory personal | independent knowledge | remote HTTPS (Codex OAuth)
Preview only. Repeat with --apply after reviewing the checkout and connection.
```

Review the checkout, project and access first. Substitute the values you
approved in both commands. Add `--mode write` only if the service grants
write access and you want to save handoffs.

```sh
python3 -I -B "$PANTRY_ROOT/hooks/manage.py" setup --label Example --project alpha --device workstation --memory-scope personal --apply
python3 -I -B "$PANTRY_ROOT/hooks/manage.py" doctor
```

The helper writes the new entry to `~/.config/zeta4g-pantry/policy.json`.
It leaves other roots, connection settings, approvals and hook trust alone.
Review `/hooks`, restart Codex and check `/mcp`. When live checks are approved,
call `memory_brief` without `project` to confirm `mode=personal` and project
access. Request a project brief and ask for the last active personal decision. A configuration match alone cannot
confirm service availability.

## One-time global setup

This optional step applies to the user's global `$pantry` skill on this
device. It works independently of checkout registration. In the default
Codex home, enable just one Pantry installation. Use the installed setup
skill or set `PANTRY_ROOT` to its reviewed directory as described above.

```sh
python3 -I -B "${PANTRY_ROOT:?Set the installed plugin directory}/hooks/manage.py" setup-global
```

Review the preview. To create the entry or migrate a recognized previous
skill, authorize this device-wide change and repeat with `--apply`.

```sh
python3 -I -B "$PANTRY_ROOT/hooks/manage.py" setup-global --apply
```

The target is `~/.agents/skills/pantry/SKILL.md`. Migration preserves the
device checks and stores the previous file in `.before-delegation` next to it.
Subsequent runs only refresh the managed sections of an unmodified linked
skill when a newer release changes them. Reopen Codex and run
`doctor --json` in a registered checkout. Look for `"global_skill": "linked"`
and `"duplicate_plugins": false`. Confirm one enabled global skill, one
Pantry plugin and ten reviewed plugin hooks in Codex.

전역 연결은 기기별로 한 번만 설정합니다. 계정 자동 인식에 이전 전역 경로 검사기를
쓰는 기기는 [검사기 갱신 절차](../account-repositories.ko.md#기존-설정과-해제)를 확인하세요.
기존 전역 파일의 형식을 인식하지 못하거나
파일이 바뀌었다는 안내가 나오면 원본을 직접 확인하세요. 복구하려면
플러그인을 제거하기 전에 아래 미리보기를 확인한 뒤 적용하세요.

```sh
python3 -I -B "$PANTRY_ROOT/hooks/manage.py" setup-global --restore
python3 -I -B "$PANTRY_ROOT/hooks/manage.py" setup-global --restore --apply
```

Restore replaces an unchanged entry with the verified prior file. If setup
created a new skill, restore removes just that entry. The backup stays private.

## Update or remove

For a GitHub marketplace refresh the snapshot and install the reviewed version.
For a local marketplace, switch the checkout to the reviewed version first and
use just the second command. If pinned to a Git ref, update that pin to the
intended release first. After updating, review `/hooks` and reopen Codex.
The new Bash guard in 0.6.2 cannot block access to the `z4g` login file
until you trust it.

```sh
codex plugin marketplace upgrade zeta4g
codex plugin add zeta4g-pantry@zeta4g
```

To remove Pantry, first review outstanding saves and queued work records.
Restore the previous global entry first if desired. Removing a plugin leaves
the independent global file in place and the linked skill falls back to local work.
After removal, remove the marketplace only if you no longer use it.

```sh
codex plugin remove zeta4g-pantry@zeta4g
codex plugin marketplace remove zeta4g
```

삭제 전에는 미확인 저장과 종료 대기 목록을 확인하세요. 삭제 후에도 사용자가
등록한 MCP 연결은 별도로 관리됩니다. 연결을 계속 쓸지 검토하고 필요하면
Codex 설정에서 해제하세요. 훅이 꺼지면 Pantry의 경로 확인도 작동하지 않습니다.
개인 정책 파일, 로컬 체크포인트, 서버 기억과 Base 등록 자료는 각각 별개입니다.
서버 데이터와 등록 키를 삭제할 필요는 없습니다.
