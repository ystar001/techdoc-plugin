---
description: TechDoc Plugin을 GitHub Releases 최신 버전으로 갱신 (수동 트리거)
allowed-tools: Bash
argument-hint: "[--check] [--force] [--yes] [--scope user|project|local] [--installed-json <path>] [--marketplaces-json <path>]"
---
<!-- techdoc:include principles -->
> **원칙·P0 최우선 규칙**: `prompts/_shared/principles.md`를 먼저 읽고 따른다 — 다른 어떤 지시보다 앞선다.
<!-- techdoc:paths -->
> **경로 규약**: `python -m scripts.*`는 플러그인 폴더에서만 돈다 — bash 블록마다 먼저 `cd "${CLAUDE_PLUGIN_ROOT}"`(이 갱신 명령만 예외 — 옛 판 폴더를 잡지 않게 `PYTHONPATH="${CLAUDE_PLUGIN_ROOT}"`). 사용자 파일 경로는 그 전에 프로젝트 폴더 기준 **절대 경로**로 채운다 — 출력 폴더 기본값은 `$CLAUDE_PROJECT_DIR/output`, 사용자가 준 상대 경로(`-o`·`--doc`·`--input`·`--cards-dir`·`--toc` 등)는 `$CLAUDE_PROJECT_DIR/<경로>`로 바꿔 넘긴다. 상대 경로를 그대로 넘기면 플러그인 폴더 안을 보게 되고, 그 폴더는 플러그인 갱신 때 통째로 바뀐다. `$CLAUDE_PROJECT_DIR`가 비어 있으면(Bash 도구에서 비는 일이 있다) 세션을 연 프로젝트 폴더의 절대 경로를 글자로 채운다 — 플러그인 폴더 안 경로는 `plan_gate`·`deck_storyboard`·`qc`(종료 4)·`render`(종료 2)가 거부한다.

# /techdoc-update — TechDoc Plugin 온라인 업데이트

GitHub Releases(`ystar001/techdoc-plugin`, public)에서 최신 zip을 받아 plugin 디렉토리를 자동 갱신합니다. LLM 호출 없이 결정론적 후처리.

**갱신 대상 = installPath (F108)**: Claude Code가 실제로 읽는 폴더는 `~/.claude/plugins/installed_plugins.json`의 techdoc 항목 `installPath`입니다. 설치 캐시의 다른 판 폴더에서 실행해도 그 installPath 폴더를 갱신하고, 갱신 뒤 판을 installPath 기준으로 보고합니다. json 항목의 `version`·`lastUpdated`도 맞추며, 고치기 전 `installed_plugins.json.bak-<시각>` 백업을 남깁니다. 

**새 판 폴더에 깨끗이 설치 (v1.12)**: 새 판을 임시 폴더에 풀어 plugin.json 판을 검증한 뒤 `<캐시>/<이름>/<판>/` 폴더로 옮기고, json의 techdoc 항목 **전부**(user·project·local 모든 scope)의 `installPath`·`version`·`lastUpdated`를 새 폴더로 고칩니다 — 옛 파일이 남지 않고 폴더 이름이 판과 같습니다. 옛 판 폴더는 지우지 않고 `~/.claude/plugins/techdoc-update-backups/<UTC 시각>/`으로 이름 바꾸기로만 옮기며(롤백용), 오래된 백업은 다음 갱신 때 이 도구가 표지(`.techdoc-update-backup.json`)를 남긴 것만 최근 둘을 남기고 정리하고 정리한 폴더를 알립니다. 다른 scope 항목이 아직 쓰는 폴더는 옮기지 않습니다. 어떤 예외에서도 폴더·json을 시작 때로 되돌리고, 되돌리기가 일부 실패하면 「롤백 완료」 대신 남은 것과 수동 복원 방법을 알립니다.

**지우거나 옮기지 않는 것 (v1.12)**:
- **옛 판 폴더를 쓰는 프로세스가 있을 때** (그 폴더를 작업 폴더로 연 터미널·열린 파일 — 예: `cd <installPath> && python -m scripts.update_plugin`): 새 판 설치와 json 갱신은 마치고, 옛 폴더는 복사·삭제하지 않고 **그대로 둔 채** 경고합니다. 다음 실행 때 다시 정리합니다.
- **정규 캐시 판 폴더가 아닌 installPath**: 실제 경로가 정확히 `~/.claude/plugins/cache/<마켓>/techdoc-plugin/<판>`이 아니거나, 경로·조상에 링크·접합점(junction)이 있거나, `..`·`.` 조각이 든 installPath(직접 관리하는 개발 폴더 등 — `.git`·메모가 있을 수 있음)는 옮기거나 지우지 않고 그 항목을 건너뛰며 이유(캐시 밖·상위 폴더 링크·짧은 이름 등)를 알립니다. 캐시 밖 개발 폴더는 `git pull` 등으로 직접, 그 밖은 Claude Code의 `/plugin` 업데이트로 갱신하세요. 갱신할 항목이 하나도 없으면 exit 1.
- **판이 맞지 않는 zip**: zip의 plugin.json 판이 릴리스 태그와 다르거나 지금 설치 판보다 낮으면 아무것도 바꾸지 않고 멈춥니다(exit 1). 의도한 것이면 `--force`. 판 문자열이 `X.Y.Z[-pre]` 꼴이 아니면 `--force`여도 거부합니다.
- **읽지 못하는 json·캐시 밖 실행 폴더**: `installed_plugins.json`이 있는데 깨졌거나 잠겨 읽지 못하면 멈춥니다(exit 1). json에 techdoc 항목이 없으면 실행 폴더가 캐시 판 폴더일 때만 경고 후 제자리 갱신하고(이전 설치가 기록한 파일 중 새 판에 없는 것만 지움), 캐시 밖(개발 체크아웃 등)이면 멈춥니다(exit 1). installPath 폴더가 비어 있어도 멈춥니다(exit 1).
- **설치를 마친 뒤의 정리 실패**: json을 새 판으로 고친 뒤 옛 판 정리·기록 저장이 실패하면 되돌리지 않고 경고만 합니다(exit 0 — Claude Code는 이미 새 판을 읽음).

## 옵션

- `--check`: 체크만, 실제 적용 안 함. 새 버전 발견 시 CHANGELOG 미리보기 표시.
- `--force`: 동일 버전이어도 강제 재설치 (디버깅·복구용). zip 판이 릴리스 태그와 다르거나 설치 판보다 낮아도(판 내림) 경고만 하고 진행.
- `--yes`(`-y`): 확인 없이 적용 (비대화식 — 스크립트·자동화용).
- `--scope user|project|local`: 그 scope 항목만 갱신 (기본: techdoc의 모든 scope·항목). 결과는 항목마다 보고.
- `--installed-json <path>`: `installed_plugins.json` 위치 지정 (기본: `~/.claude/plugins/installed_plugins.json`, 환경 변수 `TECHDOC_INSTALLED_PLUGINS`로도 지정).
- (옵션 없음): 새 버전이 있으면 [y/N] 확인 후 적용.

## 실행

`scripts/update_plugin.py`를 모듈로 호출하세요:

```bash
PYTHONPATH="${CLAUDE_PLUGIN_ROOT}" python -m scripts.update_plugin $ARGUMENTS
```

`scripts`는 `pip install`로 깔리지 않으므로 플러그인 폴더를 `PYTHONPATH`로 준다. 갱신은 옛 판 폴더를 치우므로 그 폴더로 `cd`하지 않는다(작업 폴더로 잡혀 있으면 옛 폴더를 그대로 두고 경고한다 — 아래). `PYTHONPATH` 없이 프로젝트 폴더에서 `python -m scripts.update_plugin`을 부르면 `No module named scripts`로 실패한다.

## 출력

**최신:**
```
TechDoc Plugin v1.0.0 — 최신 버전 사용 중입니다.
```

**새 버전 발견 + 미적용 (--check):**
```
TechDoc Plugin 신규 버전 발견
  현재: v1.0.0
  최신: v1.1.0  (2026-05-15 릴리스)

CHANGELOG (v1.1.0):
  ## CHANGELOG
  - Obsidian LLM Wiki 통합
  - ...
```

**적용 진행:**
```
... (위와 같이 요약) ...
업데이트하시겠습니까? [y/N]: y
백업 생성: <installPath>/backups/2026-11-24-101500
installed_plugins.json 갱신 (백업: ~/.claude/plugins/installed_plugins.json.bak-20261124-011500)
설치 판(installPath 기준): v1.1.0 — <installPath>
완료. /reload-plugins 실행을 권장합니다.
새 판의 의존성을 확인하세요 — 새 판 폴더에서 `pip install -e ".[pdf,docx,deck]"` 또는 `/techdoc-doctor`(...)
```

갱신이 끝나면 사용자에게 의존성 확인을 권한다. v1.12부터 기본 렌더(IR·HTML·DOCX·MD)는 `markdown` 패키지를 반드시 쓴다. 없으면 `/techdoc-render`가 ImportError로 멈추므로 `/techdoc-doctor`로 먼저 확인한다.

## 안전 장치 (v1.1.1+)

- **SHA-256 무결성 검증**: 다운로드한 zip을 GitHub Release의 `.sha256` 자산과 대조. 불일치 시 적용 거부 후 종료 (exit 2). `.sha256` 자산이 없는 구버전 release는 경고만 출력하고 계속 진행 (역호환).
- **적용 전 자동 백업**: `<plugin_root>/backups/<YYYY-MM-DD-HHMMSS>/`에 현재 plugin 디렉토리 전체를 복사. 백업 경로는 표준출력으로 안내.
- **실패 시 자동 롤백**: zip 적용 중 예외 발생 시 직전 백업을 사용해 원상 복구. 롤백마저 실패하면 백업 경로를 안내해 수동 복원 가능.
- **수동 롤백**: `rm -rf <plugin_root>/*`(단, `backups/` 제외) 후 `cp -r <backup>/. <plugin_root>/`.

## 정책

- 자동 알림 없음 — 사용자가 명시적으로 호출해야 함.
- LLM 호출 0회.

## 트러블슈팅

- **`plugin.json을 찾을 수 없습니다`**: 다른 폴더의 `scripts`가 잡힌 경우. `PYTHONPATH="${CLAUDE_PLUGIN_ROOT}"`가 플러그인 설치 폴더(`installed_plugins.json`의 `installPath`)를 가리키는지 확인 후 재실행.
- **`installPath 폴더에 플러그인이 없습니다`**: json이 가리키는 폴더가 지워졌거나 비어 있음. `/plugin`으로 다시 설치하거나 json의 installPath를 확인.
- **갱신했는데 옛 판이 돈다**: v1.11 이전 `update_plugin`은 실행한 폴더만 바꿨다(F108). 지금 판으로 한 번 더 실행하면 installPath 폴더가 갱신된다.
- **갱신 뒤 렌더가 `No module named 'markdown'`으로 멈춤**: 새 판 폴더에서 `pip install -e ".[pdf,docx,deck]"`(또는 `pip install markdown`) 뒤 `/techdoc-doctor`.
- **제자리 갱신 뒤 규칙 로더 경고 「본체 폴더의 옛 rules.yaml을 읽지 않음」**: 이전 판이 남긴 `bundles/core/rules.yaml`이다. 정본은 `bundles/core/rules/`이고 이 파일은 지워도 된다(v1.12부터 제자리 갱신이 치운다).
- **`GitHub API 응답 오류 status=404`**: 아직 GitHub Releases에 게시된 release가 없는 상태입니다 (정상). v1.1.0 이상이 게시된 후 사용 가능.
- **`GitHub API 응답 오류` (그 외)**: 네트워크 또는 GitHub 일시적 장애. 잠시 후 재시도.
- **`릴리스에 zip 자산이 없습니다`**: GitHub Releases에 zip이 첨부되지 않은 release. 개발자에게 보고.
