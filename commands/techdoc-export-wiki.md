---
description: TechDoc 보고서 산출물을 옵시디언 vault로 변환·누적 (LLM 호출 0회, D 하이브리드)
allowed-tools: Bash
argument-hint: "--vault <경로> [--doc <output>] [--create-vault] [--lint] [--no-enhance]"
---
<!-- techdoc:include principles -->
> **원칙·P0 최우선 규칙**: `prompts/_shared/principles.md`를 먼저 읽고 따른다 — 다른 어떤 지시보다 앞선다.
<!-- techdoc:paths -->
> **경로 규약**: `python -m scripts.*`는 플러그인 폴더에서만 돈다 — bash 블록마다 먼저 `cd "${CLAUDE_PLUGIN_ROOT}"`. 사용자 파일 경로는 그 전에 프로젝트 폴더 기준 **절대 경로**로 채운다 — 출력 폴더 기본값은 `$CLAUDE_PROJECT_DIR/output`, 사용자가 준 상대 경로(`-o`·`--doc`·`--input`·`--cards-dir`·`--toc` 등)는 `$CLAUDE_PROJECT_DIR/<경로>`로 바꿔 넘긴다. 상대 경로를 그대로 넘기면 플러그인 폴더 안을 보게 되고, 그 폴더는 플러그인 갱신 때 통째로 바뀐다. `$CLAUDE_PROJECT_DIR`가 비어 있으면(Bash 도구에서 비는 일이 있다) 세션을 연 프로젝트 폴더의 절대 경로를 글자로 채운다 — 플러그인 폴더 안 경로는 `plan_gate`·`deck_storyboard`·`qc`(종료 4)·`render`(종료 2)가 거부한다.

# /techdoc-export-wiki — Obsidian/MkDocs LLM Wiki 변환

## 0단계 — 기획 게이트 (결정 E24, 가장 먼저)

승인된 최신 기획서(`plan/기획서.md` + 사용자 승인 도장)가 있어야 이 명령을 진행한다. `$DOC_DIR` = `--doc` 출력 폴더(절대 경로, 기본 `$CLAUDE_PROJECT_DIR/output`).

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.plan_gate check --doc "$DOC_DIR" --stage export_wiki
```

- **실패면 이 명령의 다른 단계를 실행하지 않고 이유와 next_command만 보고**한다 — 출력의 `plan_gate <단계>: <이유>` 줄과 `다음:` 줄을 그대로 사용자에게 전하고 멈춘다(종료 1 막음 · 2 기획서 없음 · 4 설정 오류). 막힌 채로 아래 단계를 「일단」 진행하지 않는다.
- 게이트를 끄는 플래그·환경 변수는 없다. 승인 도장은 사용자가 `/techdoc-plan-approve`를 직접 입력할 때만 찍힌다 — 이 명령과 서브에이전트는 승인을 실행하지 않고, 승인 토큰을 셈하거나 옮겨 적지 않는다(P0-14).
- 승인 뒤 목차(`draft_outline.json`)는 `python -m scripts.plan_gate outline --doc <출력 폴더>`가 기획서 6절에서 만든다. 손으로 고친 목차는 낡음(`stale`)으로 거부되니 목차를 바꾸려면 기획서를 개정한다.
- **기존 원고(legacy)**: 기획 흔적이 있는 `plan/`이 없고 원고(`writer_state.json`·`draft_outline.json`·`document_final.json`·`cards/*_card.json`)만 있는 폴더는 내용을 바꾸지 않는 이 변환이 통과한다 — 종료 0, `plan_gate …: legacy`, 보고 첫 줄 `plan: legacy — 기존 원고, 새 작업 전 migrate 권장 — <이전 안내>`. 기획 흔적(`plan/` 아래 기획서·검토·예비 조사 등)이 생기면 전체 게이트가 적용된다.
- `scripts/export_wiki.py`도 같은 판정을 스스로 하고(vault를 만들기 전), 막히면 종료 5.

`document_final.json` + `KeyRef/` + `figures/` + outline glossary를 표준 마크다운 wiki로 변환·누적합니다. 같은 vault에 여러 보고서를 누적하면 엔티티별 페이지가 시간이 갈수록 풍부해집니다.

**D 하이브리드 호환**: 옵시디언·VS Code·Cursor·Logseq·Foam·Dendron·MkDocs Material·Docusaurus·Hugo·Jekyll·GitHub/GitLab 마크다운 뷰어 모두 동작.

## 옵션

- `--vault <경로>` (필수) — vault 디렉토리.
- `--doc <output>` (선택) — 보고서 출력 디렉토리. 기본값: `$CLAUDE_PROJECT_DIR/output`.
- `--create-vault` (선택) — vault가 없으면 신규 생성.
- `--lint` (선택) — vault 점검만 수행 (충돌 callout 잔존·끊어진 링크).
- `--enhance` / `--no-enhance` (선택, 기본 on) — 카드 .md 후처리: "학술" 과잉 수식어 정리·메타 표시(`(확장)`·`(보강)`) 제거·긴 문단 분리·영문 slug 부분 한국어화·문서 안내 섹션. `[REF-xxx]`·수치·고유명사는 보존. AI 마커 영역만 적용(사용자 메모 무손상). `--no-enhance`로 비활성 (F18).

## 실행

```bash
cd "${CLAUDE_PLUGIN_ROOT}" && python -m scripts.export_wiki --doc "$DOC_DIR" --vault "$VAULT" $OTHER_ARGS
```

`$DOC_DIR`·`$VAULT`는 사용자가 준 `--doc`·`--vault`를 `$CLAUDE_PROJECT_DIR` 기준 절대 경로로 바꾼 값, `$OTHER_ARGS`는 나머지 옵션(`--create-vault`·`--lint`·`--mkdocs`·`--no-enhance`) 그대로.

## 산출

vault 안에 다음 카테고리별 페이지가 생성·갱신됩니다.

- `Sources/REF-*.md` — 참고문헌 (KeyRef 원문 임베드)
- `Tech/<name>.md`, `Tech/<name>_appendix.md` (별첨 시)
- `Projects/<name>.md`, `Projects/<name>_appendix.md` (별첨 시)
- `Products/<name>.md`
- `Concepts/<term>.md`
- `Reports/<title>.md` (MOC)
- `Assets/figures/<report>/` — 차트 복사
- `index.md`, `log.md` (자동 갱신)

또한 `<output>/wiki_export_report.json`에 신규/갱신/충돌 통계 기록.

## 정책

- **LLM 호출 0회** (결정론적 변환).
- **사용자 메모 보존**: `<!-- techdoc:auto-* -->` 마커 외부는 절대 손대지 않음.
- **충돌 감지**: 같은 엔티티의 핵심 사실(연도·수치·기관) 충돌 시 callout 자동 추가.
- **멱등성**: 같은 입력으로 두 번 실행 시 vault 상태 동일.
- **링크 형식**: 본문 표준 마크다운 `[text](path.md)`, frontmatter wiki-style `[[X]]` 유지 (옵시디언 Dataview 호환).

## 트러블슈팅

- **`vault 디렉토리가 없습니다`**: `--create-vault` 추가하거나 사전 mkdir.
- **`document_final.json을 찾을 수 없습니다`**: `--doc` 인자 확인 또는 `/techdoc` 미완료.
- **충돌 callout 빈번**: 같은 엔티티가 보고서마다 다른 수치를 가진 정상 변동. 사용자가 수동 정리 후 다음 export 시 사라짐.
