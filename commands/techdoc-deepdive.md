---
description: 별첨 심층분석 - 카드 ID 지정해 별첨 작성 또는 재작성. researcher 6라운드 + writer appendix 모드 연계
allowed-tools: Bash, Read, Write, Agent
argument-hint: "<card-id> [--instruction \"지시\"] [--skip-research] [-o OUTPUT]"
---
<!-- techdoc:include principles -->
> **원칙·P0 최우선 규칙**: `prompts/_shared/principles.md`를 먼저 읽고 따른다 — 다른 어떤 지시보다 앞선다.
<!-- techdoc:paths -->
> **경로 규약**: `python -m scripts.*`는 플러그인 폴더에서만 돈다 — bash 블록마다 먼저 `cd "${CLAUDE_PLUGIN_ROOT}"`. 사용자 파일 경로는 그 전에 프로젝트 폴더 기준 **절대 경로**로 채운다 — 출력 폴더 기본값은 `$CLAUDE_PROJECT_DIR/output`, 사용자가 준 상대 경로(`-o`·`--doc`·`--input`·`--cards-dir`·`--toc` 등)는 `$CLAUDE_PROJECT_DIR/<경로>`로 바꿔 넘긴다. 상대 경로를 그대로 넘기면 플러그인 폴더 안을 보게 되고, 그 폴더는 플러그인 갱신 때 통째로 바뀐다. `$CLAUDE_PROJECT_DIR`가 비어 있으면(Bash 도구에서 비는 일이 있다) 세션을 연 프로젝트 폴더의 절대 경로를 글자로 채운다 — 플러그인 폴더 안 경로는 `plan_gate`·`deck_storyboard`·`qc`(종료 4)·`render`(종료 2)가 거부한다.

# /techdoc-deepdive — 별첨 심층분석 개별 작성

특정 카드에 대해 **별첨 심층분석**을 생성·재생성. 파이프라인 전체 실행과 무관하게 사후 추가 가능.

## 0단계 — 기획 게이트 (결정 E24, 가장 먼저)

승인된 최신 기획서(`plan/기획서.md` + 사용자 승인 도장)가 있어야 이 명령을 진행한다. `$OUTPUT_DIR` = `-o` 출력 폴더(절대 경로, 기본 `$CLAUDE_PROJECT_DIR/output`).

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.plan_gate check --doc "$OUTPUT_DIR" --stage deepdive
```

- **실패면 이 명령의 다른 단계를 실행하지 않고 이유와 next_command만 보고**한다 — 출력의 `plan_gate <단계>: <이유>` 줄과 `다음:` 줄을 그대로 사용자에게 전하고 멈춘다(종료 1 막음 · 2 기획서 없음 · 4 설정 오류). 막힌 채로 아래 단계를 「일단」 진행하지 않는다.
- 게이트를 끄는 플래그·환경 변수는 없다. 승인 도장은 사용자가 `/techdoc-plan-approve`를 직접 입력할 때만 찍힌다 — 이 명령과 서브에이전트는 승인을 실행하지 않고, 승인 토큰을 셈하거나 옮겨 적지 않는다(P0-14).
- 승인 뒤 목차(`draft_outline.json`)는 `python -m scripts.plan_gate outline --doc <출력 폴더>`가 기획서 6절에서 만든다. 손으로 고친 목차는 낡음(`stale`)으로 거부되니 목차를 바꾸려면 기획서를 개정한다.

## 입력 분석
`$ARGUMENTS` 첫 인자: 원본 카드 ID (예: `1.1.1`) 또는 별첨 ID (예: `A.3`)
- `--instruction "..."` (옵션)
- `--skip-research` (옵션, 기존 research_deepdive_*.json 재사용)
- `-o DIR` (기본: `$CLAUDE_PROJECT_DIR/output`)

## 서브에이전트 브리프 조립 (원칙 주입, F103·요구 R1-1)

<!-- techdoc:brief-assembly -->
researcher·writer를 부르기 전에 메인 세션이 브리프를 조립한다. 빼먹으면 문서 종류·분야·시리즈·프로젝트 층의 P0과 분야 낱말이 서브에이전트에 닿지 않는다.

1. `python -m scripts.check_prompts --project <project_root> --print` — 층을 겹친 원칙(P0 + 분야 낱말)을 얻는다. `<project_root>`는 `techdoc.project.yaml`이 있는 폴더(없으면 출력 폴더 — 본체 원칙만 나온다). 종료 코드가 0이 아니면 멈추고 오류를 보고한다.
2. 지시문 틀을 채운다 — 6라운드 조사는 `prompts/briefs/research.md`, 별첨 작성은 `prompts/briefs/write.md`(목표·입력·산출·끝 기준·관련 규칙 id). 각 틀의 `{brief_path}`는 아래 compile 출력 첫 줄.
3. 브리프 = ① 1의 출력 전문(줄이거나 빼지 않음) ② 채운 틀 ③ 아래 호출 인자.

### 단계 규칙 묶음과 영수증 (v1.13 k11)

조사(researcher)와 별첨 작성(writer)을 부르기 전에 단계마다 한 번 compile한다.

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.compile_brief --run "$OUTPUT_DIR" --stage research   # 6라운드 조사
python -m scripts.compile_brief --run "$OUTPUT_DIR" --stage write      # 별첨 작성
```

- 각 표준 출력 첫 줄(brief 경로)을 그 틀의 `{brief_path}`에 채운다. 종료 코드가 0이 아니면 오류를 보고하고 멈춘다.
- 끝 보고의 `brief_id`로 영수증을 남긴다 — 별첨 카드는 카드 id(`A.<번호>.L1` 등)마다, 조사는 대상 `deepdive-research`(`--stage research`). `$CARD_ID`·`$BRIEF_ID` = 끝 보고의 카드 id·brief_id:

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.compile_brief --receipt --run "$OUTPUT_DIR" --target "$CARD_ID" --stage write --brief-id "$BRIEF_ID"
```

- 종료 1(모르는 brief_id)이면 사용자에게 알린다. 끝 보고에 brief_id가 없으면 영수증을 쓰지 않는다. 영수증이 없어도 별첨 작성은 막지 않는다(qc `PLG-brief` 경고).

## 실행 흐름

별첨도 카드 꼴로 쓴다(검증 V-62) — 산출은 분할 카드 `$OUTPUT_DIR/cards/A.<번호>.L1_card.json`·`…L2_card.json`(꼴은 `prompts/_shared/card_layout_conventions.md` 「별첨 카드」). 렌더(`--cards-dir`)가 `A.<번호>` 한 장으로 합쳐 별첨 부에 싣는다. 병합 단계는 없다.

### 0. 원고 꼴 판별

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
MODE=$(python -c "from scripts.card_layout import detect_mode; from pathlib import Path; print(detect_mode(Path('$OUTPUT_DIR')))")
```

- `self_model`(카드 꼴, 기본): 아래 1~5단계.
- `standard`: 아래 「옛 standard 원고 분기」.
- `unknown`: 「원고(cards/*_card.json)가 없습니다 — /techdoc-write를 먼저 실행하세요」라고 알리고 멈춘다.

### 1. 카드 타입·메타 확인

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -c "
import json
from pathlib import Path
from scripts.card_layout import load_self_model_card
out, target = Path('$OUTPUT_DIR'), '$CARD_ID'
if target[:1].isalpha():  # 별첨 ID(A.3)로 들어오면 첫 조각의 source_card_id로 본문 카드를 찾는다
    target = load_self_model_card(out, target + '.L1').get('source_card_id', '')
card = load_self_model_card(out, target)
print(f'target_card: {target}, type: {card.get(\"type\")}, importance: {card.get(\"importance\")}')
"
```

카드 파일이 없으면 `FileNotFoundError`로 멈춘다 — 카드 ID를 확인한다. 제품 카드(product)는 별첨 대상 아님. tech 또는 project만.

옛 standard 원고 분기 — 카드 없이 `document_draft.json`만 있는 기존 폴더는 그 파일에서 카드를 찾는다(아래 블록). 이 분기의 별첨은 옛 흐름대로 `appendices/appendix_<ID>.json`을 써서 `document_draft.json`에 병합한다(4단계 아래 「옛 standard 원고」 블록).

```bash
python -c "
import json
doc = json.load(open('$OUTPUT_DIR/document_draft.json', encoding='utf-8'))
target = '$CARD_ID'
card = None
ctype = None
for key, t in [('tech_cards', 'tech'), ('project_cards', 'project')]:
    for c in doc.get(key, []):
        if c['id'] == target:
            card = c
            ctype = t
            break
if not card:
    # 별첨 ID로 들어온 경우 source_card_id 역추적
    for a in doc.get('tech_appendices', []) + doc.get('project_appendices', []):
        if a['id'] == target:
            target = a['source_card_id']
            # card 재검색
if card:
    print(f'target_card: {target}, type: {ctype}, importance: {card[\"importance\"]}')
else:
    print('ERROR: card not found')
"
```

제품 카드(product)는 별첨 대상 아님. tech 또는 project만.

### 2. Researcher 6라운드 (skip 옵션 없으면)

```
[researcher-deepdive]
모드: deepdive
별첨 카드 ID: $CARD_ID
문서 유형: (document metadata에서)
기존 본문 REF: $OUTPUT_DIR/reference_list.json 에서 해당 카드 ref_ids
출력: $OUTPUT_DIR/research_deepdive_$CARD_ID.json + KeyRef 추가

참조 프롬프트: prompts/research_deepdive.md

작업:
  6a 원문 심화 (5회, WebFetch 필수)
  6b cited-by 추적 (5회)
  6c 저자·기관 프로필 (3회)
  6d 표준·특허 (3회)
  6e 비판·대안 관점 (3회)
  6f 최신성 (선택 3회)
  별첨 전용 REF 20~30건 확보
```

소요 시간: **5~10분** (별첨 하나당).

#### 2-1. 참고문헌 다시 만들기 (KeyRef가 늘었으면)

6라운드가 KeyRef를 더했으면 writer를 부르기 전에 `reference_list.json`을 다시 만든다. 다시 만들지 않으면 별첨이 인용한 새 REF가 렌더에서 「[출처 미확인]」이 되고 서지 게이트(V8·V45)에 걸린다. 자율 모드의 deepdive 완료 판정도 `reference_list.json`이 KeyRef와 맞아야 완료로 본다.

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.build_reflist --keyref "$OUTPUT_DIR/KeyRef" --type "$DOC_TYPE" -o "$OUTPUT_DIR"
```

`$DOC_TYPE`은 `/techdoc-research` 때와 같은 문서 유형(모르면 `--type`을 빼서 기본값)이다. 종료 코드 2(정규화로도 살릴 수 없는 KeyRef)이면 `/techdoc-research`와 같게 처리한다. 그 KeyRef를 고쳐 다시 돌리거나, 빠진 채로 진행하기로 했으면 `--allow-skip`을 붙인다.

### 3. Writer 별첨 모드

```
[writer-appendix]
모드: appendix
별첨 대상: {"id": "A.X", "source_card_id": "$CARD_ID", "type": "tech|project", "name": "..."}
별첨 REF: $OUTPUT_DIR/research_deepdive_$CARD_ID.json + reference_list.json
Style: (document metadata에서)

참조 프롬프트: prompts/appendix_tech.md 또는 appendix_project.md
              + tech_depth.md + _shared/{citation_rules,no_ai_inference,style_*}.md

작업:
  기술 별첨: 10블록 / 프로젝트 별첨: 11블록 — 글자 수 목표 없음(결정 E35)
    블록마다 그 지시문의 「답할 물음」에 근거와 함께 끝까지 답하고, 품질 세 물음
    (필요한 설명이 충분한가 · 쉬운가 · 이해를 돕는 방법을 썼나)으로 점검
    길면 하위 절로 나눔 — 자르거나 줄이지 않음
  MathJax 수식, Mermaid 다이어그램, matplotlib 차트 포함
  writer_state.appendices 엔트리 업데이트
  출력: $OUTPUT_DIR/cards/${APP_ID}.L1_card.json · ${APP_ID}.L2_card.json
        (별첨 카드 — 블록 차례대로 L1 sec1~sec6, 남은 블록 L2 sec1부터, parent_id = 별첨 ID,
         type tech_appendix|project_appendix, source_card_id = 본문 카드 ID, 메타는 L1의 meta)
```

소요 시간: **8~15분** (별첨 하나당).

### 4. 원고 업데이트

카드 꼴: 할 일 없음 — writer가 쓴 별첨 카드를 렌더(`--cards-dir`)가 `A.<번호>` 한 장으로 합쳐 별첨 부에 싣는다. 다시 쓰기면 writer가 같은 파일을 덮기 전에 `$OUTPUT_DIR/cards/_backup/`에 직전 상태를 남긴다.

옛 standard 원고 분기 — writer가 `$OUTPUT_DIR/appendices/appendix_<ID>.json`을 쓰고 아래로 `document_draft.json`에 병합한다:

```bash
python -c "
import json
doc = json.load(open('$OUTPUT_DIR/document_draft.json', encoding='utf-8'))
new_app = json.load(open('$OUTPUT_DIR/appendices/appendix_${APP_ID}.json', encoding='utf-8'))

# tech_appendices 또는 project_appendices에 추가·교체
key = 'tech_appendices' if new_app['type'] == 'tech' else 'project_appendices'
existing = [a for a in doc.get(key, []) if a['id'] == new_app['id']]
if existing:
    idx = doc[key].index(existing[0])
    doc[key][idx] = new_app
else:
    doc.setdefault(key, []).append(new_app)

json.dump(doc, open('$OUTPUT_DIR/document_draft.json', 'w', encoding='utf-8'),
          ensure_ascii=False, indent=2)
"
```

### 5. 차트·다이어그램 후처리

별첨의 차트 명세(ChartGenerator)는 writer가 `$OUTPUT_DIR/figures/${APP_ID}_charts.json`에 둔다:
```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.generate_chart \
  --spec "$OUTPUT_DIR/figures/${APP_ID}_charts.json" \
  -o "$OUTPUT_DIR/figures/"
```

그린 그림은 별첨 카드의 `figures`(`{path, caption}`, 캡션은 「정본 캡션 꼴」 `"그림 A.1-1. 제목"`)로 싣는다. `path`는 **출력 폴더 기준**이다(`figures/<파일>` — 위 `-o "$OUTPUT_DIR/figures/"`로 그린 파일).

## 재작성 (별첨 ID 지정)

`/techdoc-deepdive A.1 --skip-research --instruction "벤치마크 블록에 IEEE 802.11ax 추가"`
- 기존 research_deepdive_*.json 재사용
- writer만 appendix 모드로 재호출
- 해당 별첨 카드(`cards/A.1.L*_card.json`)만 교체 — 직전 상태는 `cards/_backup/`

## 출력 요약

```
[techdoc-deepdive 완료] (12분 38초)
- 대상 카드: 1.1.1 (LoRa-Mesh Precision Irrigation, tech, high)
- 생성된 별첨: A.1
- 분량(기록): 24,512자
- 세 물음: 10블록 모두 「예」
- 10블록 충족률: 10/10
- 추가 REF: 24건 (전용 수집)
- 시각화: MathJax 수식 3, Mermaid 2, matplotlib 2

파일:
  $OUTPUT_DIR/research_deepdive_1.1.1.json
  $OUTPUT_DIR/cards/A.1.L1_card.json · A.1.L2_card.json (별첨 카드 — 렌더가 A.1 한 장으로)
```

끝 보고에 안내한다: 별첨 카드가 늘거나 바뀌었으니 편집 검토를 다시 돌린다 — `/techdoc-resume --from edit`(안 돌리면 qc `PLG-edit` 경고).
