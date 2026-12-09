---
description: 카드 단위 재실행 - 특정 카드 하나만 재작성. 다른 카드는 보존. writer_state.json 기반
allowed-tools: Bash, Read, Write, Agent
argument-hint: "<card-id> [--instruction \"지시문\"] [--refs REF_IDS] [-o OUTPUT]"
---
<!-- techdoc:include principles -->
> **원칙·P0 최우선 규칙**: `prompts/_shared/principles.md`를 먼저 읽고 따른다 — 다른 어떤 지시보다 앞선다.
<!-- techdoc:paths -->
> **경로 규약**: `python -m scripts.*`는 플러그인 폴더에서만 돈다 — bash 블록마다 먼저 `cd "${CLAUDE_PLUGIN_ROOT}"`. 사용자 파일 경로는 그 전에 프로젝트 폴더 기준 **절대 경로**로 채운다 — 출력 폴더 기본값은 `$CLAUDE_PROJECT_DIR/output`, 사용자가 준 상대 경로(`-o`·`--doc`·`--input`·`--cards-dir`·`--toc` 등)는 `$CLAUDE_PROJECT_DIR/<경로>`로 바꿔 넘긴다. 상대 경로를 그대로 넘기면 플러그인 폴더 안을 보게 되고, 그 폴더는 플러그인 갱신 때 통째로 바뀐다. `$CLAUDE_PROJECT_DIR`가 비어 있으면(Bash 도구에서 비는 일이 있다) 세션을 연 프로젝트 폴더의 절대 경로를 글자로 채운다 — 플러그인 폴더 안 경로는 `plan_gate`·`deck_storyboard`·`qc`(종료 4)·`render`(종료 2)가 거부한다.

# /techdoc-rewrite — 카드 단위 재실행

특정 카드 하나 또는 별첨 하나만 다시 작성. 다른 카드는 **그대로 유지**.

## 0단계 — 기획 게이트 (결정 E24, 가장 먼저)

승인된 최신 기획서(`plan/기획서.md` + 사용자 승인 도장)가 있어야 이 명령을 진행한다. `$OUTPUT_DIR` = `-o` 출력 폴더(절대 경로, 기본 `$CLAUDE_PROJECT_DIR/output`).

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.plan_gate check --doc "$OUTPUT_DIR" --stage rewrite
```

- **실패면 이 명령의 다른 단계를 실행하지 않고 이유와 next_command만 보고**한다 — 출력의 `plan_gate <단계>: <이유>` 줄과 `다음:` 줄을 그대로 사용자에게 전하고 멈춘다(종료 1 막음 · 2 기획서 없음 · 4 설정 오류). 막힌 채로 아래 단계를 「일단」 진행하지 않는다.
- 게이트를 끄는 플래그·환경 변수는 없다. 승인 도장은 사용자가 `/techdoc-plan-approve`를 직접 입력할 때만 찍힌다 — 이 명령과 서브에이전트는 승인을 실행하지 않고, 승인 토큰을 셈하거나 옮겨 적지 않는다(P0-14).
- 승인 뒤 목차(`draft_outline.json`)는 `python -m scripts.plan_gate outline --doc <출력 폴더>`가 기획서 6절에서 만든다. 손으로 고친 목차는 낡음(`stale`)으로 거부되니 목차를 바꾸려면 기획서를 개정한다.

## 입력 분석
`$ARGUMENTS` 첫 번째 인자: 카드 ID (예: `1.1.1`) 또는 별첨 ID (예: `A.1`)
- `--instruction "..."` (옵션, 추가 지시)
- `--refs REF-023,REF-041` (옵션, 참조 REF 교체·추가)
- `-o DIR` (기본: `$CLAUDE_PROJECT_DIR/output`)

## 서브에이전트 브리프 조립 (원칙 주입, F103·요구 R1-1)

<!-- techdoc:brief-assembly -->
writer를 부르기 전에 메인 세션이 브리프를 조립한다. 빼먹으면 문서 종류·분야·시리즈·프로젝트 층의 P0과 분야 낱말이 서브에이전트에 닿지 않는다.

1. `python -m scripts.check_prompts --project <project_root> --print` — 층을 겹친 원칙(P0 + 분야 낱말)을 얻는다. `<project_root>`는 `techdoc.project.yaml`이 있는 폴더(없으면 출력 폴더 — 본체 원칙만 나온다). 종료 코드가 0이 아니면 멈추고 오류를 보고한다.
2. 지시문 틀 `prompts/briefs/write.md`의 `{…}` 자리를 채운다(목표에 「카드 하나 다시 쓰기, 다른 카드 보존」). `{brief_path}`는 아래 compile 출력 첫 줄.
3. 브리프 = ① 1의 출력 전문(줄이거나 빼지 않음) ② 채운 틀 ③ 아래 호출 인자.

### 단계 규칙 묶음과 영수증 (v1.13 k11)

writer를 부르기 전에 compile한다. 규칙이 처음 쓸 때와 같으면 기록된 brief 파일이 그대로 나오고, 규칙이 바뀌었으면 새 해시의 brief가 나온다 — 그때는 「규칙 묶음이 달라짐(해시 옛 값 → 새 값)」을 보고에 적는다.

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.compile_brief --run "$OUTPUT_DIR" --stage write
```

- 표준 출력 첫 줄(brief 경로)을 틀의 `{brief_path}`에 채운다. 종료 코드가 0이 아니면 오류를 보고하고 멈춘다.
- writer 끝 보고의 `brief_id`로 그 카드의 영수증을 남긴다(카드·`writer_state.json` 스키마는 그대로). `$CARD_ID` = 다시 쓴 카드 id, `$BRIEF_ID` = 끝 보고의 값:

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.compile_brief --receipt --run "$OUTPUT_DIR" --target "$CARD_ID" --stage write --brief-id "$BRIEF_ID"
```

- 종료 1(모르는 brief_id)이면 그 카드를 사용자에게 알린다. 끝 보고에 brief_id가 없으면 영수증을 쓰지 않는다. 영수증이 없어도 다시 쓰기는 막지 않는다(qc `PLG-brief` 경고).

## 실행 흐름

### 0. 카드 레이아웃 모드 자동 판별 (F8, v1.1.2+)

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
MODE=$(python -c "from scripts.card_layout import detect_mode; from pathlib import Path; print(detect_mode(Path('$OUTPUT_DIR')))")
echo "Detected card layout mode: $MODE"
```

분기 (작성 산출 정본은 카드 꼴 — 검증 V-62):

- `MODE == "self_model"` (기본 — 카드 꼴): 아래 「카드 꼴 흐름」 S1~S4. `$OUTPUT_DIR/cards/${CARD_ID}_card.json`을 직접 로드·수정·저장. `cards/`가 있으면 `writer_state.json`이 함께 있어도 이 갈래다.
- `MODE == "standard"`: 아래 「옛 standard 원고 분기」 — 카드 없이 `document_draft.json`·`document_final.json`(또는 `writer_state.json`만) 있는 기존 출력 폴더.
- `MODE == "unknown"`: 사용자에게 안내 후 abort:

```
[/techdoc-rewrite 중단] 카드 레이아웃을 판별할 수 없습니다.

다음 중 하나가 존재해야 합니다:
  - $OUTPUT_DIR/cards/*_card.json (카드 꼴 — /techdoc-write 산출)
  - $OUTPUT_DIR/document_draft.json 또는 document_final.json (옛 standard 원고)

원래 작성 단계(/techdoc-write·/techdoc 등)를 먼저 실행했는지 확인하세요.
```

### 0-1. 카드 id 확인 (검증 V-21 — 두 갈래 공통)

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.card_layout check-id --doc "$OUTPUT_DIR" "$CARD_ID"
```

종료 1이면 아래 단계를 실행하지 않고 stderr 한 줄(「카드 … 없음 — 있는 id: …(앞 10개), 다음: …」)을 그대로 사용자에게 전하고 멈춘다.

### 카드 꼴 흐름 (mode == "self_model")

#### S1. 단일 카드 파일 로드

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -c "from scripts.card_layout import load_self_model_card; from pathlib import Path; import json; print(json.dumps(load_self_model_card(Path('$OUTPUT_DIR'), '$CARD_ID'), ensure_ascii=False))" > /tmp/card_current.json
```

#### S2. 백업

```bash
mkdir -p "$OUTPUT_DIR/cards/_backup"
TS=$(date +%Y%m%d_%H%M%S)
cp "$OUTPUT_DIR/cards/${CARD_ID}_card.json" "$OUTPUT_DIR/cards/_backup/${CARD_ID}_card_${TS}_pre_rewrite.json"
```

#### S3. Writer subagent 호출 (카드 revise 모드)

writer에게 현재 카드 JSON + `--instruction` 전달. writer는 sections dict의 body만 외과적 수정 후 같은 경로(`$OUTPUT_DIR/cards/${CARD_ID}_card.json`)에 저장. `writer_state.json`이 있으면 그 카드 행(`attempts +1`·`chars`·`status`)과 이벤트를 갱신한다 — 없으면 만들지 않는다.

#### S4. 품질 재검증 (선택)

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.check_quality -i "$OUTPUT_DIR" -o "$OUTPUT_DIR/quality_report_after_rewrite.json"
```

---

### 옛 standard 원고 분기 (mode == "standard")

옛 standard 원고 폴더(카드 없이 `document_draft.json`이 원고인 기존 출력)에서만 쓴다. 새 작성은 이 꼴을 만들지 않는다 — 아래 Step 1~5는 그 원고를 읽고 카드 하나를 바꿔 넣는 길이다.

### 1. ID 유효성 확인

`writer_state.json`에서 대상 카드 존재 여부 검증:
```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -c "
import json, sys
state = json.load(open('$OUTPUT_DIR/writer_state.json', encoding='utf-8'))
target = '$CARD_ID'
found = False
for sid, ss in state['section_states'].items():
    for c in ss.get('cards', []):
        if c['id'] == target:
            print(f'Found: section={sid}, type={c[\"type\"]}, current_status={c[\"status\"]}')
            found = True
            break
    if found: break
for a in state.get('appendices', []):
    if a['id'] == target:
        print(f'Found appendix: source={a[\"source_card_id\"]}')
        found = True
if not found:
    from pathlib import Path
    from scripts.card_layout import card_id_problem
    print(card_id_problem(Path('$OUTPUT_DIR'), target) or f'카드 {target} 없음', file=sys.stderr)
    sys.exit(1)
"
```

### 2. 현재 카드 백업

```bash
mkdir -p "$OUTPUT_DIR/backups"
TS=$(date +%Y%m%d%H%M)
python -c "
import json, shutil
# 현재 카드 JSON 추출 → backup
..." > "$OUTPUT_DIR/backups/card_${CARD_ID}_${TS}.json"
```

### 3. Writer subagent 호출 (revise 모드)

```
[writer-rewrite]
모드: revise
대상 ID: $CARD_ID
revision_instruction: "${INSTRUCTION:-사용자가 지정한 카드를 완전히 새로 작성}"
참조 REF: ${REFS:-기존 ref_ids 그대로}
기존 Document: $OUTPUT_DIR/document_draft.json   (절대 경로)
ReferenceList: $OUTPUT_DIR/reference_list.json

참조 프롬프트: prompts/section_revise.md + 카드 타입별 템플릿

작업:
  해당 카드만 재작성. 기존 블록 구조 유지.
  --refs 제공 시 ref_ids 교체·병합.
  writer_state.json 이벤트 append (attempts +1).
  변경 summary 반환.
```

### 4. Document 업데이트

writer가 반환한 새 카드 JSON으로 document_draft.json 해당 카드 교체:

```bash
python -c "
import json
doc = json.load(open('$OUTPUT_DIR/document_draft.json', encoding='utf-8'))
new_card = json.load(open('$OUTPUT_DIR/sections/card_${CARD_ID}_new.json', encoding='utf-8'))

# tech_cards/project_cards/product_cards 중 해당 ID 찾아 교체
for key in ('tech_cards', 'project_cards', 'product_cards'):
    for i, c in enumerate(doc.get(key, [])):
        if c['id'] == '$CARD_ID':
            doc[key][i] = new_card
            print(f'Replaced in {key}[{i}]')
            break

json.dump(doc, open('$OUTPUT_DIR/document_draft.json', 'w', encoding='utf-8'),
          ensure_ascii=False, indent=2)
"
```

### 5. 품질 재검증 (선택)

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.check_quality \
  --input "$OUTPUT_DIR/document_draft.json" \
  --refs "$OUTPUT_DIR/reference_list.json" \
  -o "$OUTPUT_DIR/quality_report_after_rewrite.json"
```

## 롤백

`/techdoc-rewrite 1.1.1 --rollback`:
- 카드 꼴: `$OUTPUT_DIR/cards/_backup/1.1.1_card_*_pre_rewrite.json` 중 최신 버전으로 복원
- 옛 standard 원고: `$OUTPUT_DIR/backups/card_1.1.1_*.json` 중 최신 버전으로 복원
- writer_state.json 이벤트 에러 로그

## 출력 요약

```
[techdoc-rewrite 완료]
- 대상: 카드 1.1.1 (tech, importance=high)
- 분량(기록): 이전 2,847자 → 신규 3,120자
- 변경: principle 블록에 단계 풀이·흐름도 보강(「쉬운가」 아니오 → 예), 신규 REF [REF-102] 추가
- 품질 재검증: overall 7.4 → 7.8 (↑0.4)
- 백업: cards/_backup/1.1.1_card_20260423_153000_pre_rewrite.json

다른 카드는 그대로 보존됨. cards/1.1.1_card.json 갱신 완료.
```

끝 보고에 안내한다: 카드가 바뀌었으니 편집 검토를 다시 돌린다 — `/techdoc-resume --from edit`(안 돌리면 qc `PLG-edit`이 「편집 검토 뒤 바뀜」 경고).
