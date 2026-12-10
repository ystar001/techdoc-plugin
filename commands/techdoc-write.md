---
description: Step 5 - writer subagent × 3 병렬로 섹션 개요·카드(기술 7·프로젝트 7·제품 6 블록)·종합분석 작성. writer_state.json 카드 단위 resume
allowed-tools: Bash, Read, Write, Agent
argument-hint: "--outline FILE --refs FILE [--style 서술형|개조식] [-o OUTPUT] [--single-call <call_id>]"
---
<!-- techdoc:include principles -->
> **원칙·P0 최우선 규칙**: `prompts/_shared/principles.md`를 먼저 읽고 따른다 — 다른 어떤 지시보다 앞선다.
<!-- techdoc:paths -->
> **경로 규약**: `python -m scripts.*`는 플러그인 폴더에서만 돈다 — bash 블록마다 먼저 `cd "${CLAUDE_PLUGIN_ROOT}"`. 사용자 파일 경로는 그 전에 프로젝트 폴더 기준 **절대 경로**로 채운다 — 출력 폴더 기본값은 `$CLAUDE_PROJECT_DIR/output`, 사용자가 준 상대 경로(`-o`·`--doc`·`--input`·`--cards-dir`·`--toc` 등)는 `$CLAUDE_PROJECT_DIR/<경로>`로 바꿔 넘긴다. 상대 경로를 그대로 넘기면 플러그인 폴더 안을 보게 되고, 그 폴더는 플러그인 갱신 때 통째로 바뀐다. `$CLAUDE_PROJECT_DIR`가 비어 있으면(Bash 도구에서 비는 일이 있다) 세션을 연 프로젝트 폴더의 절대 경로를 글자로 채운다 — 플러그인 폴더 안 경로는 `plan_gate`·`deck_storyboard`·`qc`(종료 4)·`render`(종료 2)가 거부한다.

# /techdoc-write — 섹션 작성 (카드 기반)

3개 writer subagent를 **병렬**로 호출해 섹션을 카드 기반 구조로 작성합니다.

## 0단계 — 기획 게이트 (결정 E24, 가장 먼저)

승인된 최신 기획서(`plan/기획서.md` + 사용자 승인 도장)가 있어야 이 명령을 진행한다. `$OUTPUT_DIR` = `-o` 출력 폴더(없으면 `--outline` 파일이 있는 폴더).

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.plan_gate check --doc "$OUTPUT_DIR" --stage write --outline "$OUTLINE_FILE"
```

- **실패면 이 명령의 다른 단계를 실행하지 않고 이유와 next_command만 보고**한다 — 출력의 `plan_gate <단계>: <이유>` 줄과 `다음:` 줄을 그대로 사용자에게 전하고 멈춘다(종료 1 막음 · 2 기획서 없음 · 4 설정 오류). 막힌 채로 아래 단계를 「일단」 진행하지 않는다.
- 게이트를 끄는 플래그·환경 변수는 없다. 승인 도장은 사용자가 `/techdoc-plan-approve`를 직접 입력할 때만 찍힌다 — 이 명령과 서브에이전트는 승인을 실행하지 않고, 승인 토큰을 셈하거나 옮겨 적지 않는다(P0-14).
- 승인 뒤 목차(`draft_outline.json`)는 `python -m scripts.plan_gate outline --doc <출력 폴더>`가 기획서 6절에서 만든다. 손으로 고친 목차는 낡음(`stale`)으로 거부되니 목차를 바꾸려면 기획서를 개정한다.
- `$OUTLINE_FILE` = `--outline` 파일. 승인된 기획서 프로젝트에서는 기획서에서 파생한 `<출력 폴더>/draft_outline.json`만 읽는다 — 다른 목차(`final_outline.json`·손으로 만든 파일)를 주면 게이트가 `stage_requirement`로 막는다. `extract_glossary`는 파생 목차를 고치지 않고 곁 용어집 `outline_glossary.json`에 더한다(용어를 목차에 넣으려면 기획서 8절 개정).
- **기존 원고(legacy)**: 기획서 없는 기존 원고 폴더는 이 명령이 막힌다(내용 단계) — 다음 명령은 이전 경로 `/techdoc-plan --from-existing`(골격 `python -m scripts.plan_gate migrate --doc <출력 폴더>`).

## 입력 분석
`$ARGUMENTS`에서 추출:
- `--outline FILE` (필수, final_outline.json 경로)
- `--refs FILE` (필수, reference_list.json 경로)
- `--style 서술형|개조식` (기본: 서술형)
- `-o DIR` (기본: `$CLAUDE_PROJECT_DIR/output`)

## 사전 점검

### 1. Outline + RefList 로드 검증
```bash
python -c "
import json
o = json.load(open('$OUTLINE_FILE', encoding='utf-8'))
r = json.load(open('$REFS_FILE', encoding='utf-8'))
print(f'sections={len(o[\"sections\"])}, refs={r[\"total_refs\"]}, usable={r[\"usable_refs\"]}')
"
```

### 2. writer_state.json 초기화
```bash
python -c "
import json
from datetime import datetime
from pathlib import Path
state = {
  'schema_version': '0.1.0',
  'pipeline_started_at': datetime.now().isoformat(),
  'pipeline_updated_at': datetime.now().isoformat(),
  'section_states': {},
  'appendices': [],
  'events': []
}
Path('$OUTPUT_DIR/writer_state.json').write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding='utf-8')
print('writer_state.json initialized')
"
```

### 3. 디자인 CSS 준비
```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.select_design --title "$(python -c "import json; print(json.load(open('$OUTLINE_FILE', encoding='utf-8'))['title'])")" --css > "$OUTPUT_DIR/design.css"
```

### 4. 독자 용어 목록 (v1.14, 작성자 호출 전)

writer를 부르기 전에 **메인 세션이** 독자 용어 목록 `$OUTPUT_DIR/edit/reader_terms.json`을 만든다. 병렬 writer가 같은 풀이와 같은 표준 낱말로 쓰게 하려는 것이다 — 편집 검토(`/techdoc-review --domain prose`)도 이 목록을 본다.

- **재료**: 승인된 기획서 `$OUTPUT_DIR/plan/기획서.md`의 2절 독자 설명(독자·사전 지식·수준)과 8절 용어표(용어·뜻·버릴 동의어), KeyRef 발췌(`$OUTPUT_DIR/KeyRef/*.md` — REF 번호는 파일 머리 frontmatter의 `id`). 웹을 검색하지 않는다.
- **고르는 말**: 그 독자의 사전 지식으로는 뜻을 알 수 없는데 원고에 나올 용어·약어. 일상어와 독자가 이미 아는 말은 넣지 않는다.
- **항목 꼴**: `{"terms": [{"term": "…", "meaning": "…", "variants": ["…"], "source": "plan|keyref|general"}]}`
  - `meaning`은 낱말의 일반적인 뜻 한 구절 — 수치·성능·효과 주장을 넣지 않는다. 기획서 용어표에 뜻이 있으면 그것(`source: plan`), 없으면 KeyRef 발췌의 정의(`keyref`), 둘 다 없고 뜻이 확실한 일반 용어만 `general`. 뜻이 확실하지 않으면 항목을 만들지 않는다.
  - `variants`는 같은 뜻으로 섞여 쓰이기 쉬운 다른 말. 기획서 용어표의 버릴 동의어를 `term`으로 삼거나 용어표의 용어를 `variants`에 넣지 않는다 — 부딪히는 항목은 qc가 빼고 알린다.
- **기획서는 바꾸지 않는다.** 이 목록은 사용자가 승인한 목록이 아니라 기획서 용어표·`terms.yaml`보다 아래 층이다(다시 승인받을 일이 없다).
- 만든 뒤 꼴을 확인한다 — 파일이 없거나 알림이 나오면(종료 1) 만들거나 고쳐 다시 쓴다:

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -c "import sys; from pathlib import Path; from techdoc_core.edit import READER_TERMS_FILE; from techdoc_core.edit.reader_terms import load_reader_terms; out = Path(sys.argv[1]); (out / READER_TERMS_FILE).is_file() or sys.exit('독자 용어 목록 없음: ' + str(out / READER_TERMS_FILE)); rows, notes = load_reader_terms(out); [print(n) for n in notes]; print(f'독자 용어 {len(rows)}개'); sys.exit(1 if notes else 0)" "$OUTPUT_DIR"
```

- 병렬 writer **모두에게 같은 목록**을 넘긴다(아래 호출의 `독자 용어 목록`). 이미 목록이 있으면(재개·다시 쓰기) 새로 만들지 않고 그대로 넘긴다.

## 섹션 범위 분할 (researcher와 동일 규칙)

outline 섹션 수에 따라:
- ≤ 3: writer 1개
- 4~6: 2개 (A: 절반, B: 나머지)
- ≥ 7: 3개 (A: 1~4, B: 5~7, C: 8~)

## 서브에이전트 브리프 조립 (원칙 주입, F103·요구 R1-1)

<!-- techdoc:brief-assembly -->
writer를 부르기 전에 메인 세션이 브리프를 조립한다. 빼먹으면 문서 종류·분야·시리즈·프로젝트 층의 P0과 분야 낱말이 서브에이전트에 닿지 않는다.

1. `python -m scripts.check_prompts --project <project_root> --print` — 층을 겹친 원칙(P0 + 분야 낱말)을 얻는다. `<project_root>`는 `techdoc.project.yaml`이 있는 폴더(없으면 출력 폴더 — 본체 원칙만 나온다). 종료 코드가 0이 아니면 멈추고 오류를 보고한다.
2. 지시문 틀 `prompts/briefs/write.md`의 `{…}` 자리를 채운다(목표·입력·산출·끝 기준·관련 규칙 id). `{brief_path}`는 아래 「단계 규칙 묶음과 영수증」의 compile 출력 첫 줄.
3. 브리프 = ① 1의 출력 전문(줄이거나 빼지 않음) ② 채운 틀 ③ 아래 호출 인자. 병렬 호출이면 모든 호출에 같은 ①과 같은 `{brief_path}`를 넣는다.

### 단계 규칙 묶음과 영수증 (v1.13 k11)

writer를 부르기 **전에 한 번** compile한다 — 같은 규칙 묶음이면 같은 파일이 나와 병렬 writer 셋이 같은 brief를 읽는다.

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.compile_brief --run "$OUTPUT_DIR" --stage write
```

- 표준 출력 첫 줄(brief 경로)을 틀의 `{brief_path}`에 채운다. 종료 코드가 0이 아니면 오류를 보고하고 멈춘다.
- writer의 끝 보고에서 `brief_id`를 받으면 쓴 카드마다 영수증을 남긴다(곁 파일 `.techdoc/brief_receipts.jsonl` — 카드·`writer_state.json` 스키마는 그대로). `$CARD_ID`·`$BRIEF_ID` = 끝 보고의 카드 id·brief_id:

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.compile_brief --receipt --run "$OUTPUT_DIR" --target "$CARD_ID" --stage write --brief-id "$BRIEF_ID"
```

- 영수증 종료 1(모르는 brief_id)은 작성자가 brief를 읽지 않았다는 뜻이다 — 그 카드를 사용자에게 알린다. 끝 보고에 brief_id가 없으면 영수증을 쓰지 않는다(지어내지 않음). 영수증이 없어도 작성은 막지 않는다 — qc `PLG-brief`가 「규칙 미전달」 경고로 남긴다.

## Writer × 3 병렬 호출 (한 메시지 안에서)

각 subagent 프롬프트:
```
[writer-A]
모드: section
섹션 그룹: A
섹션 ID 목록: ["1.1", "1.2", "1.3", "1.4"]
Outline: $OUTPUT_DIR/final_outline.json (draft_outline.json 없으면 그것 — 경로는 모두 절대 경로)
ReferenceList: $OUTPUT_DIR/reference_list.json
Style: 서술형
Glossary: {outline.glossary}
독자 용어 목록: $OUTPUT_DIR/edit/reader_terms.json (모든 writer에 같은 파일 — 첫 등장 자리에서 meaning으로 풀고, variants 대신 term을 쓴다)
출력 디렉토리: $OUTPUT_DIR/

참조 프롬프트: prompts/section_write.md, tech_card.md, project_card.md, product_card.md,
              section_analysis.md, card_length_rules.md, tech_depth.md,
              _shared/{citation_rules,style_narrative,analysis_tags,no_ai_inference}.md

작업:
  각 섹션마다 개요 + 기술 카드 3~5 + 프로젝트 카드 2~3 + 제품 카드 1~2 + 종합분석 카드 작성.
  writer_state.json에 카드 단위 이벤트 실시간 기록.
  각 카드 자체 검증 후 미달 시 재작성 (최대 3회).
  출력: $OUTPUT_DIR/cards/<card_id>_card.json — 카드 하나에 파일 하나 (카드 꼴, 꼴은 _shared/card_layout_conventions.md)
```

## 산출 (검증 V-62 — 작성 산출 꼴은 카드 하나)

- `$OUTPUT_DIR/cards/<card_id>_card.json` — 개요·카드·종합 분석이 카드 하나에 파일 하나. 병합 단계가 없다 — 검토(`/techdoc-review`)·qc·렌더(`--cards-dir`)·덱이 이 폴더를 그대로 읽는다.
- `$OUTPUT_DIR/writer_state.json` — 카드 단위 진행 기록(재개·`/techdoc-rewrite` 기준). 카드가 있으면 `check_quality`·`/techdoc-rewrite`가 카드 꼴로 판별한다(`scripts.card_layout.detect_mode`).

옛 standard 원고(`document_draft.json`·`sections/section_*.json`)는 이 명령이 새로 만들지 않는다 — 그런 폴더는 qc·`/techdoc-render --input`이 읽기만 한다.

## 진행 모니터링 (선택)

별도 터미널·탭에서:
```
/techdoc-monitor $OUTPUT_DIR
```

메인 세션은 작성 동안 **subagent 완료 대기**. 각 subagent는 writer_state.json에 카드 단위 이벤트 emit.

## 실패 처리

- 카드 3회 재시도 실패 → `writer_state.failed` + `TECHDOC-E030` 기록 → 경고 출력, 계속 진행
- 섹션 전체 실패 → 그 섹션 카드 파일만 빠진 채로 두고(다른 카드는 저장됨) 사용자에게 `/techdoc-rewrite` 권장

## 출력 요약

```
[techdoc-write 완료] (12분 08초)
- Writer A (섹션 1~4): 30개 카드, 87,500자
- Writer B (섹션 5~7): 24개 카드, 69,000자
- Writer C (섹션 8~10): 18개 카드, 52,200자
- 총 72개 카드 (기술 38, 프로젝트 22, 제품 12) + 종합분석 10
- 재시도: 카드 1.2.2, 3.1.1 각 2회 → 성공
- 실패: 카드 4.3.2 (3회 재시도 후 블록 빈자리 남음) — /techdoc-rewrite 권장
- 세 물음 「아니오」(자료 없음): 카드 2.1.3 성능 지표 — notes에 밝힘

파일:
  $OUTPUT_DIR/cards/*_card.json (92개 — 개요 10 + 카드 72 + 종합분석 10)
  $OUTPUT_DIR/writer_state.json (이벤트 187건)

다음 단계:
  /techdoc-review --input "$OUTPUT_DIR" --domain tech
  (또는 품질만 빠르게) /techdoc-render --cards-dir "$OUTPUT_DIR/cards"
```

## `--single-call <call_id>` 모드 (F8, v1.1.2+)

카드 꼴 원고(호출 1건 = 단일 카드 JSON)에서 카드 하나를 만드는 호출만 다시 돌린다.

### 사용법

```
/techdoc-write --single-call 6.4 --instruction "§3 동향 블록 보강, §5 한계 추가"
```

### 흐름

1. `scripts.card_layout.detect_mode`로 카드 꼴 확인 (`cards/*_card.json` 존재 — `writer_state.json`이 함께 있어도 카드 꼴):
   ```bash
   cd "${CLAUDE_PLUGIN_ROOT}"
   MODE=$(python -c "from scripts.card_layout import detect_mode; from pathlib import Path; print(detect_mode(Path('$OUTPUT_DIR')))")
   ```
2. `self_model`(카드 꼴)이 아니면 abort — "이 인자는 카드 꼴 원고 전용입니다"
3. `$OUTPUT_DIR/cards/${CALL_ID}_card.json` 로드 (없으면 신규 작성):
   ```bash
   cd "${CLAUDE_PLUGIN_ROOT}"
   python -c "from scripts.card_layout import load_self_model_card; from pathlib import Path; import json; print(json.dumps(load_self_model_card(Path('$OUTPUT_DIR'), '$CALL_ID')))" 2>/dev/null
   ```
4. writer subagent 1회 호출 (병렬 dispatch 없음). 모드 = `revise` (기존 카드 수정) 또는 `create` (신규).
5. 결과를 같은 경로(`$OUTPUT_DIR/cards/${CALL_ID}_card.json`)에 저장.
6. `$OUTPUT_DIR/cards/_backup/${CALL_ID}_card_<timestamp>_pre_write.json`에 직전 상태 백업 (있는 경우).
7. `writer_state.json`이 있으면 그 카드 행(`status`·`chars`·`attempts`)과 이벤트를 갱신한다 — 없으면 만들지 않는다.

### 주의

카드 꼴이 작성 산출 정본이므로 병합 단계가 없다 — 저장한 카드는 검토·qc·렌더(`--cards-dir`)가 그대로 읽는다.

writer subagent는 `prompts/_shared/card_layout_conventions.md`를 참조해 `sections.<key>.body` 단일 키 컨벤션을 따라야 합니다(F1).
