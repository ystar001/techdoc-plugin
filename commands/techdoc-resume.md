---
description: 단계 단위 재실행 - research/write/review/edit/render 중 지정 단계부터 다시 실행. 기존 산출물 자동 로드
allowed-tools: Bash, Read, Write, Agent
argument-hint: "--from research|write|review|edit|render [--outline FILE] [-o OUTPUT]"
---
<!-- techdoc:include principles -->
> **원칙·P0 최우선 규칙**: `prompts/_shared/principles.md`를 먼저 읽고 따른다 — 다른 어떤 지시보다 앞선다.
<!-- techdoc:paths -->
> **경로 규약**: `python -m scripts.*`는 플러그인 폴더에서만 돈다 — bash 블록마다 먼저 `cd "${CLAUDE_PLUGIN_ROOT}"`. 사용자 파일 경로는 그 전에 프로젝트 폴더 기준 **절대 경로**로 채운다 — 출력 폴더 기본값은 `$CLAUDE_PROJECT_DIR/output`, 사용자가 준 상대 경로(`-o`·`--doc`·`--input`·`--cards-dir`·`--toc` 등)는 `$CLAUDE_PROJECT_DIR/<경로>`로 바꿔 넘긴다. 상대 경로를 그대로 넘기면 플러그인 폴더 안을 보게 되고, 그 폴더는 플러그인 갱신 때 통째로 바뀐다. `$CLAUDE_PROJECT_DIR`가 비어 있으면(Bash 도구에서 비는 일이 있다) 세션을 연 프로젝트 폴더의 절대 경로를 글자로 채운다 — 플러그인 폴더 안 경로는 `plan_gate`·`deck_storyboard`·`qc`(종료 4)·`render`(종료 2)가 거부한다.

# /techdoc-resume — 단계 단위 재실행

기존 산출물을 자동 감지하고 지정 단계부터 재시작. 파이프라인 중단·크래시 복구용.

## 0단계 — 기획 게이트 (결정 E24, 가장 먼저)

승인된 최신 기획서(`plan/기획서.md` + 사용자 승인 도장)가 있어야 이 명령을 진행한다. `$OUTPUT_DIR` = `-o` 출력 폴더(절대 경로, 기본 `$CLAUDE_PROJECT_DIR/output`).

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.plan_gate check --doc "$OUTPUT_DIR" --stage resume
```

- **실패면 이 명령의 다른 단계를 실행하지 않고 이유와 next_command만 보고**한다 — 출력의 `plan_gate <단계>: <이유>` 줄과 `다음:` 줄을 그대로 사용자에게 전하고 멈춘다(종료 1 막음 · 2 기획서 없음 · 4 설정 오류). 막힌 채로 아래 단계를 「일단」 진행하지 않는다.
- 게이트를 끄는 플래그·환경 변수는 없다. 승인 도장은 사용자가 `/techdoc-plan-approve`를 직접 입력할 때만 찍힌다 — 이 명령과 서브에이전트는 승인을 실행하지 않고, 승인 토큰을 셈하거나 옮겨 적지 않는다(P0-14).
- 승인 뒤 목차(`draft_outline.json`)는 `python -m scripts.plan_gate outline --doc <출력 폴더>`가 기획서 6절에서 만든다. 손으로 고친 목차는 낡음(`stale`)으로 거부되니 목차를 바꾸려면 기획서를 개정한다.
- `--outline` 파일: 승인된 기획서 프로젝트에서는 기획서에서 파생한 `<출력 폴더>/draft_outline.json`만 읽는다 — 다른 목차(`final_outline.json`·손으로 만든 파일)를 주면 게이트가 `stage_requirement`로 막는다. `extract_glossary`는 파생 목차를 고치지 않고 곁 용어집 `outline_glossary.json`에 더한다(용어를 목차에 넣으려면 기획서 8절 개정).
- **기존 원고(legacy)**: 기획서 없는 기존 원고 폴더는 이 명령이 막힌다(내용 단계) — 다음 명령은 이전 경로 `/techdoc-plan --from-existing`(골격 `python -m scripts.plan_gate migrate --doc <출력 폴더>`).

## 입력 분석
- `--from STEP` (필수, research | write | review | edit | render)
- `--outline FILE` (옵션, 기본: `$OUTPUT/final_outline.json` 또는 `draft_outline.json`)
- `-o DIR` (기본: `$CLAUDE_PROJECT_DIR/output`)

## 단계별 재실행 로직

### `--from research`
```
if $OUTPUT_DIR/research_round_*.json 존재:
  삭제 또는 백업 후 재실행
실행: /techdoc-research --outline ...
```

### 단계 규칙 묶음과 영수증 (v1.13 k11)

재실행하는 단계가 서브에이전트를 부르면(조사·작성·검토) 그 명령의 「단계 규칙 묶음과 영수증」을 따른다 — 부르기 전에 compile하고 끝 보고의 `brief_id`로 영수증을 남긴다. 규칙이 처음 실행 때와 같으면 기록된 brief 파일이 그대로 나오고, 바뀌었으면 새 해시의 brief가 나온다(보고에 「규칙 묶음이 달라짐」을 적는다).

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.compile_brief --run "$OUTPUT_DIR" --stage research   # --from research
python -m scripts.compile_brief --run "$OUTPUT_DIR" --stage write      # --from write
python -m scripts.compile_brief --run "$OUTPUT_DIR" --stage review --perspective "$DOMAIN"   # --from review
# 끝 보고의 brief_id를 받으면($CARD_ID·$BRIEF_ID = 끝 보고의 카드 id·brief_id):
python -m scripts.compile_brief --receipt --run "$OUTPUT_DIR" --target "$CARD_ID" --stage write --brief-id "$BRIEF_ID"
```

작성 산출 정본은 카드 꼴(`$OUTPUT_DIR/cards/*_card.json` + 진행 기록 `writer_state.json`, 검증 V-62)이다. 아래 각 단계는 카드 꼴이 기본이고, 카드 없이 `document_draft.json`·`document_final.json`만 있는 기존 폴더는 「옛 standard 원고」 줄을 따른다.

### `--from write`
```
사전 조건: reference_list.json, KeyRef/ 존재 확인
if $OUTPUT_DIR/cards/ 존재:
  기존 카드 폴더 백업 (cards.resume-bak-<ts>)
  writer_state.json 이어받기(끝난 카드는 건너뜀) or 초기화
실행: /techdoc-write --outline ... --refs ...
```

### `--from review`
```
사전 조건: $OUTPUT_DIR/cards/*_card.json 존재
실행: /techdoc-review --input "$OUTPUT_DIR" --refs ...
```

옛 standard 원고 폴더(카드 없음)는 `--input "$OUTPUT_DIR/document_draft.json"`으로 검토한다.

### `--from edit`
```
사전 조건: $OUTPUT_DIR/cards/*_card.json 존재
실행: /techdoc-review --input "$OUTPUT_DIR" --refs ... --domain prose
```

편집 검토(독자 눈 점검)만 다시 돈다. 회차는 최대 2이고, 어디서부터 이어 도는지는 `--status`와 `edit/` 파일로 정한다(`/techdoc-review` 「재진입」과 같은 표):

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.edit_check --doc "$OUTPUT_DIR" --status
```

| `--status` | `edit/` 파일(`N` = 가장 큰 회차) | 이어 할 일 |
|---|---|---|
| `none` | 회차 파일 없음 | 1회차 ⓪부터 |
| `in_progress` | `candidates_r<N>.json`만 | N회차 ①(판정)부터 |
| `in_progress` | `edit_review_r<N>.json` 있음 · `handoff_r<N>.json` 없음 | N회차 ②(훑음·인용 확인)부터 |
| `in_progress` | `handoff_r<N>.json` 있음 · `edit_result_r<N>.json` 없음 | N회차 ③ 백업(이미 있으면 그대로)·④·⑤ |
| `in_progress` | `edit_result_r1.json`에 지적·dropped 있음 | ⑥ 2회차 ⓪부터 |
| `done` | 빈 결과, 또는 `edit_result_r2.json` | 끝 — ⑦ 보고만. 3회차는 없다. 다시 돌리려면 「처음부터 다시」 |

**처음부터 다시** — 카드가 편집 검토 뒤 바뀌었거나(qc `PLG-edit` 「편집 검토 뒤 바뀜·추가됨」) 끝난 편집 검토를 다시 돌릴 때는 앞 회차 파일을 지우지 않고 옮긴 뒤 1회차부터 돈다:

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.edit_check --doc "$OUTPUT_DIR" --restart
```

`edit/`의 회차 파일(`parts/` 포함 — 작성 단계가 만든 `reader_terms.json`은 그대로)과 회차 백업 `<카드 폴더>/_backup/*_card_pre_edit_r*.json`이 `edit/_prev_<시각>/`(백업은 그 아래 `backup/`)으로 옮겨지고 `--status`가 `none`이 된다. 같은 회차 ⑤(`--after`)를 다시 돌리는 것은 괜찮다 — 앞 결과는 `edit_result_r<N>.prev.json`으로 남고, 되돌림 기록(`restored`)과 되돌림 까닭의 `retry`·`remaining`은 이어받는다.

### `--from render`
```
사전 조건: $OUTPUT_DIR/cards/*_card.json 존재
실행: /techdoc-render --cards-dir "$OUTPUT_DIR/cards" --refs ...
```

옛 standard 원고 폴더(카드 없음)는 `--input "$OUTPUT_DIR/document_final.json"`(없으면 `document_draft.json`)으로 렌더한다.

## 카드 단위 부분 재개 (향후 확장)

writer_state.json을 스캔해 **미완료 카드만** 재작성:
```bash
python -c "
import json
state = json.load(open('$OUTPUT_DIR/writer_state.json', encoding='utf-8'))
failed_cards = []
for sid, ss in state['section_states'].items():
    for c in ss.get('cards', []):
        if c['status'] in ('failed', 'pending'):
            failed_cards.append(c['id'])
print('재작성 대상:', failed_cards)
"
```

발견 시 `/techdoc-rewrite <id>` 연쇄 호출 (또는 자동 반복).

## 자동 감지

재실행할 단계를 명시하지 않으면 `writer_state.json`에서 마지막 상태를 찾아 자동 판단:
- research_round_*.json 없음 → `research`부터
- `cards/*_card.json` 없음(옛 standard 원고 `document_draft.json`도 없음) → `write`부터
- domain_review_*.json(옛 이름 domain_review.json 포함) 없음 → `review`부터 (domain 지정 필요)
- `edit/edit_review_r*.json` 없음 → `edit`부터
- 렌더 출력 없음 → `render`부터

## 백업 정책

단계 재실행 전 기존 파일에 `.resume-bak-<ts>` 접미사 추가:
```bash
mv "$OUTPUT_DIR/research_round_A.json" "$OUTPUT_DIR/research_round_A.resume-bak-$(date +%Y%m%d%H%M).json"
```

## 출력 요약

```
[techdoc-resume 완료]
- 재실행 단계: write
- 복구된 산출물: draft_outline.json, reference_list.json, KeyRef/ (87개)
- 재작성: 72개 카드
- 백업: cards.resume-bak-*
```
