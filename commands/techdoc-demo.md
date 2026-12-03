---
description: TechDoc smoke test - <3분 이내 미니 보고서 생성 (2섹션×2카드, 승인된 기획서 fixture 동봉 — 전체 게이트로 렌더, WebSearch 없음)
allowed-tools: Bash, Read, Write
argument-hint: "[--output DIR]"
---
<!-- techdoc:include principles -->
> **원칙·P0 최우선 규칙**: `prompts/_shared/principles.md`를 먼저 읽고 따른다 — 다른 어떤 지시보다 앞선다.
<!-- techdoc:paths -->
> **경로 규약**: `python -m scripts.*`는 플러그인 폴더에서만 돈다 — bash 블록마다 먼저 `cd "${CLAUDE_PLUGIN_ROOT}"`. 사용자 파일 경로는 그 전에 프로젝트 폴더 기준 **절대 경로**로 채운다 — 출력 폴더 기본값은 `$CLAUDE_PROJECT_DIR/output`(이 데모는 `$CLAUDE_PROJECT_DIR/demo_output`), 사용자가 준 상대 경로(`-o`·`--doc`·`--input`·`--cards-dir`·`--toc` 등)는 `$CLAUDE_PROJECT_DIR/<경로>`로 바꿔 넘긴다. 상대 경로를 그대로 넘기면 플러그인 폴더 안을 보게 되고, 그 폴더는 플러그인 갱신 때 통째로 바뀐다. `$CLAUDE_PROJECT_DIR`가 비어 있으면(Bash 도구에서 비는 일이 있다) 세션을 연 프로젝트 폴더의 절대 경로를 글자로 채운다 — 플러그인 폴더 안 경로는 `plan_gate`·`deck_storyboard`·`qc`(종료 4)·`render`(종료 2)가 거부한다.

# /techdoc-demo — 3분 smoke test

TechDoc 플러그인이 정상 동작하는지 **3분 이내**로 확인하는 미니 파이프라인. WebSearch·Subagent 없이 동봉 fixture로 품질 검사·렌더링까지만 실행.

## 목적

- 신규 사용자가 "이 플러그인이 내 환경에서 실제로 동작하는가?"를 **3분 안에** 확인
- 복잡한 전체 파이프라인(40~60분) 전에 검증 단계
- 기획 게이트(결정 E24)가 실제로 도는지 확인 — 데모는 게이트를 끄지 않는다(끄는 길은 없다, 설계 노트 6.2). 대신 **승인된 기획서 fixture**(`tests/fixtures/demo/plan/`)를 동봉해, 외부·legacy 통로가 아니라 전체 게이트(`plan: approved`)로 렌더한다.

## 동봉 fixture (`${CLAUDE_PLUGIN_ROOT}/tests/fixtures/demo/`)

| 파일 | 내용 |
|---|---|
| `plan/기획서.md` | 합성 기획서 rev1(2장 · 메시지 2 · 형식 webbook) — 플러그인 자신의 흐름만 다룸 |
| `plan/reviews/*.json` · `plan/plan.json` · `plan/approval.json` | 12절과 같은 관점별 검토 · 파싱 결과 · 승인 도장(실제 승인 API로 찍음 — `tests/demo_fixture.py`) |
| `draft_outline.json` · `plan/derived.json` | 기획서 6절에서 파생한 목차와 그 해시 |
| `document_final.json` · `reference_list.json` | 2섹션 × 2카드 데모 원고 |

fixture 파일을 손으로 고치지 않는다 — 고치면 해시가 어긋나 낡음(`stale`)으로 거부된다. 이 명령은 승인을 실행하지 않는다(P0-14). 도장에는 검사하지 않는 출처 칸 `origin: tests/demo_fixture.py`가 있다 — 사람의 문서 승인이 아니라 시험 자료 생성기가 찍은 도장이라는 표시다.

**데모 출력 폴더는 승인된 폴더다** — fixture의 승인 도장이 함께 복사되므로 그 폴더에서는 조사·작성 같은 내용 단계도 게이트를 통과한다. 데모 폴더를 실제 보고서 작업에 쓰지 말고, 실제 문서는 새 폴더에서 `/techdoc-plan "제목"`으로 시작한다.

## 실행 단계

### 1. 출력 디렉토리 준비 + fixture 복사

```bash
D="${1:-demo_output}"
case "$D" in /*|[A-Za-z]:[\\/]*) ;; *) D="${CLAUDE_PROJECT_DIR:-$PWD}/$D" ;; esac   # 상대 경로는 프로젝트 폴더 기준
mkdir -p "$D" && OUTPUT_DIR="$(cd "$D" && pwd)"
if [ -e "$OUTPUT_DIR/plan" ]; then
  echo "중단: $OUTPUT_DIR/plan 이 이미 있음 — 빈 폴더를 지정하세요(기존 기획서를 덮어쓰지 않음)"; exit 1
fi
cp -R "${CLAUDE_PLUGIN_ROOT}/tests/fixtures/demo/." "$OUTPUT_DIR/"
cd "${CLAUDE_PLUGIN_ROOT}"
```

### 2. 기획 게이트 (전체 게이트 — 승인된 기획서)

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.plan_gate check --doc "$OUTPUT_DIR" --stage render --formats html,md
```

`plan_gate render: ok — 승인된 기획서 rev1`이 나와야 한다. 막히면(종료 1·2·4) 아래 단계를 실행하지 않고 출력 그대로 보고하고 멈춘다 — fixture가 손상된 것이니 아래 「Fixtures 미존재 시」대로 설치본을 다시 받거나 `/techdoc-doctor`를 권한다. 게이트를 비켜 가려고 fixture를 고치지 않는다.

### 3. 품질 검증 (결정론적)

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.check_quality \
  --input "$OUTPUT_DIR/document_final.json" \
  --refs "$OUTPUT_DIR/reference_list.json" \
  --output "$OUTPUT_DIR/quality_report.json"
```

이 단계 출력 바로 뒤에 다음 한 줄을 사용자에게 덧붙인다(검증 V-27) — 종료 코드는 그대로 둔다(데모에서 2가 나와도 오류가 아니므로 다음 단계로 간다):

> (풀이) 데모 원고는 짧아 지표가 낮은 것이 정상이다 — overall 점수·FAIL 수와 종료 코드 2는 동작 확인용 짧은 원고라 나오는 값이다.

결과 보고의 「품질」 줄에도 같은 풀이를 붙인다.

### 4. 렌더링 (HTML + MD, PDF/DOCX는 선택)

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.render \
  --input "$OUTPUT_DIR/document_final.json" \
  --refs "$OUTPUT_DIR/reference_list.json" \
  --output "$OUTPUT_DIR" \
  --formats html,md
```

보고 첫 줄이 `plan: approved rev1 (<출력 폴더>)`이어야 한다(렌더 진입점도 같은 게이트를 다시 본다). PDF·DOCX는 기획서 3절에 해당 매체가 있어야 하고 playwright·python-docx 설치 시에만 활성화 — 데모 기획서는 webbook만 가지므로 `--formats html,md`만 쓴다.

### 5. 결과 보고
출력 파일 경로·크기를 표로 제시. 예:

```
[techdoc-demo 완료] (0분 40초)
- 기획: plan/기획서.md rev1 — plan: approved (동봉 fixture)
- 섹션: 2개 · 카드: 기술 4
- HTML: demo_output/TechDoc_데모_보고서_202611261400.html
- MD:   demo_output/TechDoc_데모_보고서_202611261400.md
- 품질: quality_report.json (FAIL·WARN 수)

다음 단계:
  실제 보고서 기획: /techdoc-plan "제목"   (승인은 사용자가 /techdoc-plan-approve)
  전체 파이프라인:  /techdoc "제목" --toc ./toc.txt   (Phase 2 기획 승인에서 멈춤)
  환경 진단: /techdoc-doctor
```

## Fixtures 미존재 시

`${CLAUDE_PLUGIN_ROOT}/tests/fixtures/demo/plan/approval.json`이 없으면 경고를 출력하고 멈춘다. 배포 ZIP에는 v1.12.0부터 데모 자료(`tests/fixtures/demo/`만)가 실린다. 그 전 판 설치본에는 이 폴더가 없다.

- 설치된 판이 1.12.0보다 낮으면 `/techdoc-update`로 최신 판을 받는다(새 판 폴더에 설치된다).
- 1.12.0 이상인데도 없으면 설치본이 손상된 것이다. 릴리스 ZIP을 다시 받아 설치한다(INSTALL.md).
- 소스 저장소에서 직접 쓰는 경우는 `techdoc-plugin/tests/fixtures/demo/`가 있는지 확인한다.

## 실패 처리

- playwright 미설치 → HTML·MD만 생성 (정상 종료)
- 기획 게이트 막힘(render가 종료 5 — 렌더 진입점의 기획 게이트 거부, 또는 `plan_gate check`가 종료 1·2·4) → fixture 손상, 위 2단계 안내
- Python·의존성 오류 → `/techdoc-doctor` 실행 권장
