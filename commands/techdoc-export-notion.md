---
description: TechDoc 보고서를 Notion 워크스페이스로 publish. 페이지 계층 + KeyRef inline database. delta sync.
allowed-tools: Bash, Read
argument-hint: "--parent-page <id> [--doc <dir>] [--dry-run] [--force] [--archive-stale|--no-archive-stale]"
---
<!-- techdoc:include principles -->
> **원칙·P0 최우선 규칙**: `prompts/_shared/principles.md`를 먼저 읽고 따른다 — 다른 어떤 지시보다 앞선다.
<!-- techdoc:paths -->
> **경로 규약**: `python -m scripts.*`는 플러그인 폴더에서만 돈다 — bash 블록마다 먼저 `cd "${CLAUDE_PLUGIN_ROOT}"`. 사용자 파일 경로는 그 전에 프로젝트 폴더 기준 **절대 경로**로 채운다 — 출력 폴더 기본값은 `$CLAUDE_PROJECT_DIR/output`, 사용자가 준 상대 경로(`-o`·`--doc`·`--input`·`--cards-dir`·`--toc` 등)는 `$CLAUDE_PROJECT_DIR/<경로>`로 바꿔 넘긴다. 상대 경로를 그대로 넘기면 플러그인 폴더 안을 보게 되고, 그 폴더는 플러그인 갱신 때 통째로 바뀐다. `$CLAUDE_PROJECT_DIR`가 비어 있으면(Bash 도구에서 비는 일이 있다) 세션을 연 프로젝트 폴더의 절대 경로를 글자로 채운다 — 플러그인 폴더 안 경로는 `plan_gate`·`deck_storyboard`·`qc`(종료 4)·`render`(종료 2)가 거부한다.

# /techdoc-export-notion — Notion publish

TechDoc 보고서 산출물을 Notion 워크스페이스로 push. mode 자동 판별(standard·self_model). idempotent — 동일 명령 재실행 시 변경분만 sync.

## 0단계 — 기획 게이트 (결정 E24, 가장 먼저)

승인된 최신 기획서(`plan/기획서.md` + 사용자 승인 도장)가 있어야 이 명령을 진행한다. `$DOC_DIR` = `--doc` 출력 폴더(절대 경로, 기본 `$CLAUDE_PROJECT_DIR/output`).

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.plan_gate check --doc "$DOC_DIR" --stage export_notion
```

- **실패면 이 명령의 다른 단계를 실행하지 않고 이유와 next_command만 보고**한다 — 출력의 `plan_gate <단계>: <이유>` 줄과 `다음:` 줄을 그대로 사용자에게 전하고 멈춘다(종료 1 막음 · 2 기획서 없음 · 4 설정 오류). 막힌 채로 아래 단계를 「일단」 진행하지 않는다.
- 게이트를 끄는 플래그·환경 변수는 없다. 승인 도장은 사용자가 `/techdoc-plan-approve`를 직접 입력할 때만 찍힌다 — 이 명령과 서브에이전트는 승인을 실행하지 않고, 승인 토큰을 셈하거나 옮겨 적지 않는다(P0-14).
- 승인 뒤 목차(`draft_outline.json`)는 `python -m scripts.plan_gate outline --doc <출력 폴더>`가 기획서 6절에서 만든다. 손으로 고친 목차는 낡음(`stale`)으로 거부되니 목차를 바꾸려면 기획서를 개정한다.
- **기존 원고(legacy)**: 기획 흔적이 있는 `plan/`이 없고 원고(`writer_state.json`·`draft_outline.json`·`document_final.json`·`cards/*_card.json`)만 있는 폴더는 내용을 바꾸지 않는 이 변환이 통과한다 — 종료 0, `plan_gate …: legacy`, 보고 첫 줄 `plan: legacy — 기존 원고, 새 작업 전 migrate 권장 — <이전 안내>`. 기획 흔적(`plan/` 아래 기획서·검토·예비 조사 등)이 생기면 전체 게이트가 적용된다.
- `scripts/export_notion.py`도 바깥으로 보내기 전에 같은 판정을 스스로 하고, 막히면 종료 5.

## 사전 준비 (최초 1회)

1. **Notion integration 생성**: https://www.notion.so/my-integrations → "New integration" → token 발급.
2. **환경 변수 설정**: `export NOTION_TOKEN=secret_xxx` (또는 OS keychain·.env).
3. **parent page 권한**: 보고서를 둘 부모 페이지에서 `...` 메뉴 → "Add connections" → 위에서 만든 integration 추가.
4. **parent page ID**: Notion에서 페이지 URL 끝의 32자 hex (예: `2f1a9b8c4d5e6f7a8b9c0d1e2f3a4b5c`).

## 실행

```bash
export NOTION_TOKEN=secret_xxx
/techdoc-export-notion --parent-page 2f1a9b8c4d5e6f7a8b9c0d1e2f3a4b5c
```

내부적으로 `cd "${CLAUDE_PLUGIN_ROOT}" && python -m scripts.export_notion --doc "$DOC_DIR" --parent-page <id>` 호출(`$DOC_DIR`은 절대 경로).

> **데이터 외부 반출 금지(P0)** — Notion은 외부 서비스다. 사용자가 이 명령을 직접 실행하라고 명시한 경우에만 보낸다. Claude가 스스로 실행하지 않는다. 규칙: `prompts/_shared/data_boundary.md`.

## 인자

| 인자 | 기본값 | 효과 |
|---|---|---|
| `--parent-page <id>` | 필수 | Notion 부모 페이지 UUID. |
| `--doc <dir>` | `$CLAUDE_PROJECT_DIR/output` | 보고서 디렉토리 (mode 자동 판별, 상대 경로는 프로젝트 폴더 기준). |
| `--dry-run` | off | 실제 API 호출 없이 변경 예정 항목 수만 출력. |
| `--force` | off | hash 비교 skip, 모든 페이지 강제 update. |
| `--archive-stale` | on | 이전 state에 있던 stale 항목 archive. `--no-archive-stale`로 해제. |

## 종료 코드

- `0`: 성공.
- `1`: 인증·권한·네트워크 일반 오류.
- `2`: 부분 성공 (state 일부 저장됨, 재실행으로 재개).

## 재실행 흐름

매 호출:

1. `output/notion_state.json` 로드 (parent_page_id 검증).
2. 카드 레이아웃 mode 자동 판별 (`scripts.card_layout.detect_mode`).
3. parent page 권한 사전 점검 (`notion/preflight`).
4. 섹션·별첨·KeyRef의 content hash 비교 → 변경분만 API 호출.
5. stale 항목 archive (default).
6. state 저장 (last_pushed_at 갱신).

## 충돌 대응

- **Notion 측 수동 편집은 덮어쓰여짐** (v1.2.0 단방향). 협업은 코멘트·제안 모드로.
- **parent page 변경 시도** → state 불일치로 abort. `notion_state.json` 삭제 후 새로 push 또는 Notion에서 수동 이동.

상세는 spec `docs/superpowers/specs/2026-05-13-notion-push-integration-design.md` 참조.
