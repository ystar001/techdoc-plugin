---
description: 카드 서식 소급 개선 - 기존 카드의 내용은 보존하고 리스트·표·시각화·혼용 서식만 개선. writer_state.json 기반
allowed-tools: Bash, Read, Write, Agent
argument-hint: "<card-id> [--all] [-o OUTPUT]"
---
<!-- techdoc:include principles -->
> **원칙·P0 최우선 규칙**: `prompts/_shared/principles.md`를 먼저 읽고 따른다 — 다른 어떤 지시보다 앞선다.
<!-- techdoc:paths -->
> **경로 규약**: `python -m scripts.*`는 플러그인 폴더에서만 돈다 — bash 블록마다 먼저 `cd "${CLAUDE_PLUGIN_ROOT}"`. 사용자 파일 경로는 그 전에 프로젝트 폴더 기준 **절대 경로**로 채운다 — 출력 폴더 기본값은 `$CLAUDE_PROJECT_DIR/output`, 사용자가 준 상대 경로(`-o`·`--doc`·`--input`·`--cards-dir`·`--toc` 등)는 `$CLAUDE_PROJECT_DIR/<경로>`로 바꿔 넘긴다. 상대 경로를 그대로 넘기면 플러그인 폴더 안을 보게 되고, 그 폴더는 플러그인 갱신 때 통째로 바뀐다. `$CLAUDE_PROJECT_DIR`가 비어 있으면(Bash 도구에서 비는 일이 있다) 세션을 연 프로젝트 폴더의 절대 경로를 글자로 채운다 — 플러그인 폴더 안 경로는 `plan_gate`·`deck_storyboard`·`qc`(종료 4)·`render`(종료 2)가 거부한다.

# /techdoc-enrich — 기존 카드 서식 소급 개선 (F25)

## 0단계 — 기획 게이트 (결정 E24, 가장 먼저)

승인된 최신 기획서(`plan/기획서.md` + 사용자 승인 도장)가 있어야 이 명령을 진행한다. `$OUTPUT_DIR` = `-o` 출력 폴더(절대 경로, 기본 `$CLAUDE_PROJECT_DIR/output`).

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.plan_gate check --doc "$OUTPUT_DIR" --stage enrich
```

- **실패면 이 명령의 다른 단계를 실행하지 않고 이유와 next_command만 보고**한다 — 출력의 `plan_gate <단계>: <이유>` 줄과 `다음:` 줄을 그대로 사용자에게 전하고 멈춘다(종료 1 막음 · 2 기획서 없음 · 4 설정 오류). 막힌 채로 아래 단계를 「일단」 진행하지 않는다.
- 게이트를 끄는 플래그·환경 변수는 없다. 승인 도장은 사용자가 `/techdoc-plan-approve`를 직접 입력할 때만 찍힌다 — 이 명령과 서브에이전트는 승인을 실행하지 않고, 승인 토큰을 셈하거나 옮겨 적지 않는다(P0-14).
- 승인 뒤 목차(`draft_outline.json`)는 `python -m scripts.plan_gate outline --doc <출력 폴더>`가 기획서 6절에서 만든다. 손으로 고친 목차는 낡음(`stale`)으로 거부되니 목차를 바꾸려면 기획서를 개정한다.

이미 작성된 카드의 **내용(사실·수치·[REF-xxx]·논지)은 100% 보존**하고, 서식만 개선한다:

- 병렬·순차 열거(첫째·둘째…)를 **markdown 리스트**로 (F49)
- 서술형/개조식 **혼용** 허용 — 원리는 서술, 항목은 리스트 (F24)
- 텍스트 위주 카드에 **표·그림·mermaid** 추가 권장 (F50 — 본문에 있는 데이터를 표/다이어그램으로 재구성)

`/techdoc-rewrite`의 특수형(서식 전용)이다. 사실 변경·재조사 없음.

## 입력 분석
`$ARGUMENTS` 첫 번째 인자: 카드 ID (예: `1.1` / `A-14.1`). `--all` 지정 시 전체 카드 순회.
- `-o DIR` (기본: `$CLAUDE_PROJECT_DIR/output`)

## 서브에이전트 브리프 조립 (원칙 주입, F103·요구 R1-1)

<!-- techdoc:brief-assembly -->
writer(enrich 모드)를 부르기 전에 메인 세션이 브리프를 조립한다. 빼먹으면 문서 종류·분야·시리즈·프로젝트 층의 P0과 분야 낱말이 서브에이전트에 닿지 않는다.

1. `python -m scripts.check_prompts --project <project_root> --print` — 층을 겹친 원칙(P0 + 분야 낱말)을 얻는다. `<project_root>`는 `techdoc.project.yaml`이 있는 폴더(없으면 출력 폴더 — 본체 원칙만 나온다). 종료 코드가 0이 아니면 멈추고 오류를 보고한다.
2. 지시문 틀 `prompts/briefs/write.md`의 `{…}` 자리를 채운다(목표에 「내용 보존, 서식만 개선」). `{brief_path}`는 아래 compile 출력 첫 줄 — 서식 소급 단계(`enrich`) 묶음이다.
3. 브리프 = ① 1의 출력 전문(줄이거나 빼지 않음) ② 채운 틀 ③ 아래 호출 인자.

### 단계 규칙 묶음과 영수증 (v1.13 k11)

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.compile_brief --run "$OUTPUT_DIR" --stage enrich
```

- 표준 출력 첫 줄(brief 경로)을 틀의 `{brief_path}`에 채운다. 종료 코드가 0이 아니면 오류를 보고하고 멈춘다.
- writer 끝 보고의 `brief_id`로 고친 카드마다 영수증을 남긴다(카드·`writer_state.json` 스키마는 그대로). `$CARD_ID`·`$BRIEF_ID` = 끝 보고의 카드 id·brief_id:

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.compile_brief --receipt --run "$OUTPUT_DIR" --target "$CARD_ID" --stage enrich --brief-id "$BRIEF_ID"
```

- 종료 1(모르는 brief_id)이면 그 카드를 사용자에게 알린다. 끝 보고에 brief_id가 없으면 영수증을 쓰지 않는다. 영수증이 없어도 서식 소급은 막지 않는다(qc `PLG-brief` 경고).

## 실행 흐름

### 0. 카드 레이아웃 모드 자동 판별 (rewrite와 동일)

```bash
MODE=$(python -c "from scripts.card_layout import detect_mode; from pathlib import Path; print(detect_mode(Path('$OUTPUT_DIR')))")
echo "Detected card layout mode: $MODE"
```

- `self_model` (기본 — 카드 꼴, 작성 산출 정본): `output/cards/<card-id>_card.json` 직접 로드·수정·저장. `writer_state.json`이 함께 있어도 이 갈래다(검증 V-62).
- `standard` (옛 standard 원고 폴더): `writer_state.json`·`document_draft.json` 경로 (rewrite 옛 원고 분기 Step 1~4 재사용).
- `unknown`: rewrite와 동일 안내 후 abort.

### 1. 백업 (rewrite와 동일)

```bash
mkdir -p "$OUTPUT_DIR/cards/_backup"
TS=$(date +%Y%m%d_%H%M%S)
cp "$OUTPUT_DIR/cards/${CARD_ID}_card.json" "$OUTPUT_DIR/cards/_backup/${CARD_ID}_card_${TS}_pre_enrich.json"
```

### 2. Writer subagent 호출 (enrich 모드)

```
[writer-enrich]
모드: enrich (서식 전용)
대상 ID: $CARD_ID
참조 프롬프트: prompts/enrich_card.md + prompts/_shared/card_layout_conventions.md

작업 (엄격 준수):
  - 본문의 사실·수치·기관명·[REF-xxx]·문장 의미를 변경하지 않는다.
  - 병렬/순차 열거를 markdown 리스트(- 또는 1.)로 재구성 (F49).
  - 서술+개조 혼용 (F24) — 원리·해석은 서술 문단, 항목은 리스트.
  - 데이터 문단(수치 비교·분류·절차)은 표 또는 mermaid로 재구성하고 본문으로 해석 (F50).
  - sections dict의 body만 외과적 수정 후 같은 경로에 저장.
```

### 3. 서식 게이트 재검증

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.check_quality -i "$OUTPUT_DIR" -o "$OUTPUT_DIR/quality_report_after_enrich.json" 2>&1 | tail -20
# format_gate: inline_enumeration·visual_density WARNING이 줄었는지 확인
# (-i는 output 폴더 — cards/를 자동 판별한다. 게이트 전체로 보려면 /techdoc-qc <project_root>)
```

## 무손실 검증 (필수)

enrich 전후 본문에서 [REF-xxx] 멀티셋과 핵심 수치 토큰이 **동일**해야 한다. 마커·리스트 재구성·표 변환만 허용, 단어 삭제·추가 0.

```bash
# 백업 대비 REF 멀티셋 동일성 확인 (예시)
python -c "
import json, re, collections
def refs(p): return collections.Counter(re.findall(r'REF-\d{3,}', json.dumps(json.load(open(p, encoding='utf-8')), ensure_ascii=False)))
b = refs('$OUTPUT_DIR/cards/_backup/${CARD_ID}_card_${TS}_pre_enrich.json')
a = refs('$OUTPUT_DIR/cards/${CARD_ID}_card.json')
print('REF 멀티셋 동일:', b == a)
"
```

## 출력 요약

```
[techdoc-enrich 완료]
- 대상: 카드 1.1 (내용 보존, 서식만 개선)
- 변경: 병렬 열거 3곳 → 리스트, 데이터 문단 1곳 → 표
- format_gate: inline_enumeration 3→0, visual_density WARNING 해소
- REF 멀티셋 동일: True (무손실)
- 백업: cards/_backup/1.1_card_..._pre_enrich.json
```
