---
description: Step 8 - reviewer subagent가 도메인별(tech/market/policy) 카드·별첨 검토 후 보완 재작성 오케스트레이션
allowed-tools: Bash, Read, Write, Agent
argument-hint: "--input PATH --refs FILE [--domain tech|market|policy|consistency|design] [-o OUTPUT]"
---
<!-- techdoc:include principles -->
> **원칙·P0 최우선 규칙**: `prompts/_shared/principles.md`를 먼저 읽고 따른다 — 다른 어떤 지시보다 앞선다.
<!-- techdoc:paths -->
> **경로 규약**: `python -m scripts.*`는 플러그인 폴더에서만 돈다 — bash 블록마다 먼저 `cd "${CLAUDE_PLUGIN_ROOT}"`. 사용자 파일 경로는 그 전에 프로젝트 폴더 기준 **절대 경로**로 채운다 — 출력 폴더 기본값은 `$CLAUDE_PROJECT_DIR/output`, 사용자가 준 상대 경로(`-o`·`--doc`·`--input`·`--cards-dir`·`--toc` 등)는 `$CLAUDE_PROJECT_DIR/<경로>`로 바꿔 넘긴다. 상대 경로를 그대로 넘기면 플러그인 폴더 안을 보게 되고, 그 폴더는 플러그인 갱신 때 통째로 바뀐다. `$CLAUDE_PROJECT_DIR`가 비어 있으면(Bash 도구에서 비는 일이 있다) 세션을 연 프로젝트 폴더의 절대 경로를 글자로 채운다 — 플러그인 폴더 안 경로는 `plan_gate`·`deck_storyboard`·`qc`(종료 4)·`render`(종료 2)가 거부한다.

# /techdoc-review — 도메인 전문가 검토 + 보완

reviewer subagent가 판단하고 writer subagent가 외과적으로 수정합니다.

## 0단계 — 기획 게이트 (결정 E24, 가장 먼저)

승인된 최신 기획서(`plan/기획서.md` + 사용자 승인 도장)가 있어야 이 명령을 진행한다. `$OUTPUT_DIR` = `-o` 출력 폴더(없으면 `--input` 파일이 있는 폴더).

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.plan_gate check --doc "$OUTPUT_DIR" --stage review
```

- **실패면 이 명령의 다른 단계를 실행하지 않고 이유와 next_command만 보고**한다 — 출력의 `plan_gate <단계>: <이유>` 줄과 `다음:` 줄을 그대로 사용자에게 전하고 멈춘다(종료 1 막음 · 2 기획서 없음 · 4 설정 오류). 막힌 채로 아래 단계를 「일단」 진행하지 않는다.
- 게이트를 끄는 플래그·환경 변수는 없다. 승인 도장은 사용자가 `/techdoc-plan-approve`를 직접 입력할 때만 찍힌다 — 이 명령과 서브에이전트는 승인을 실행하지 않고, 승인 토큰을 셈하거나 옮겨 적지 않는다(P0-14).
- 승인 뒤 목차(`draft_outline.json`)는 `python -m scripts.plan_gate outline --doc <출력 폴더>`가 기획서 6절에서 만든다. 손으로 고친 목차는 낡음(`stale`)으로 거부되니 목차를 바꾸려면 기획서를 개정한다.

## 입력 분석
- `--input PATH` (필수) — 출력 폴더(카드 꼴 `cards/*_card.json`, 작성 산출 정본 — 검증 V-62). 옛 standard 원고 폴더면 그 안의 `document_draft.json`·`document_final.json` 파일도 받는다(읽기·고치기만, 아래 「옛 standard 원고」 분기)
- `--refs FILE` (필수, reference_list.json)
- `--domain tech|market|policy|consistency|design` (기본: tech — design은 디자인 검토 캡처·qc 실측을 입력으로, `prompts/design_review.md`)
- `-o DIR` (기본: `$CLAUDE_PROJECT_DIR/output`)

## 서브에이전트 브리프 조립 (원칙 주입, F103·요구 R1-1)

<!-- techdoc:brief-assembly -->
reviewer(와 보완 재작성 writer)를 부르기 전에 메인 세션이 브리프를 조립한다. 빼먹으면 문서 종류·분야·시리즈·프로젝트 층의 P0과 분야 낱말이 서브에이전트에 닿지 않는다.

1. `python -m scripts.check_prompts --project <project_root> --print` — 층을 겹친 원칙(P0 + 분야 낱말)을 얻는다. `<project_root>`는 `techdoc.project.yaml`이 있는 폴더(없으면 출력 폴더 — 본체 원칙만 나온다). 종료 코드가 0이 아니면 멈추고 오류를 보고한다.
2. 지시문 틀 `prompts/briefs/review.md`의 `{…}` 자리를 채운다(보완 재작성 writer는 `prompts/briefs/write.md`). `{brief_path}`는 아래 compile 출력 첫 줄.
3. 브리프 = ① 1의 출력 전문(줄이거나 빼지 않음) ② 채운 틀 ③ 관점 규칙(`scripts.review_rules` 출력)과 아래 호출 인자.

### 단계 규칙 묶음과 영수증 (v1.13 k11)

reviewer를 부르기 전에 관점마다 한 번, 보완 재작성 writer를 부르기 전에 한 번 compile한다. `$DOMAIN` = `--domain` 값(기본 tech), `$CARD_ID`·`$BRIEF_ID` = 끝 보고에서 받은 카드 id·brief_id.

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.compile_brief --run "$OUTPUT_DIR" --stage review --perspective "$DOMAIN"   # 검토(관점마다)
python -m scripts.compile_brief --run "$OUTPUT_DIR" --stage write                            # 보완 재작성
```

- 각 표준 출력 첫 줄(brief 경로)을 그 틀의 `{brief_path}`에 채운다. 종료 코드가 0이 아니면 오류를 보고하고 멈춘다.
- 끝 보고의 `brief_id`로 영수증을 남긴다 — 검토는 대상 `review-$DOMAIN`, 보완 재작성은 고친 카드 id마다:

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.compile_brief --receipt --run "$OUTPUT_DIR" --target "review-$DOMAIN" --stage review --perspective "$DOMAIN" --brief-id "$BRIEF_ID"
python -m scripts.compile_brief --receipt --run "$OUTPUT_DIR" --target "$CARD_ID" --stage write --brief-id "$BRIEF_ID"
```

- 종료 1(모르는 brief_id)이면 사용자에게 알린다. 끝 보고에 brief_id가 없으면 영수증을 쓰지 않는다. 영수증이 없어도 검토는 막지 않는다(qc `PLG-brief` 경고).

## 실행 흐름

### 0. Phase A — 결정론적 품질 검사 (v1.1.3+)

domain reviewer 호출 전에 `scripts.check_quality`로 23지표 자동 측정. 카드 꼴(`cards/*_card.json`)이 있으면 `writer_state.json`이 함께 있어도 카드로 잰다(F5+F8 연계, 검증 V-62).

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.check_quality -i "$OUTPUT_DIR" -o "$OUTPUT_DIR/quality_report.json"
```

산출: `$OUTPUT_DIR/quality_report.json` (mode·overall·total_fail·issues 포함).
exit 2면 FAIL 우선 해소(Phase B 진입 전 `/techdoc-rewrite`로 카드 보강).

### 0-1. 관점별 사람 검토 규칙 (F104)

규칙 묶음에서 사람이 집행하는(`enforce: review`) 규칙을 이 도메인의 관점으로 골라 reviewer 지시문의 `<!-- techdoc:review-rules -->` 자리에 넣는다. 층 겹침은 qc와 같다(본체 → 문서 종류 → 분야 → 시리즈 → 프로젝트).

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.review_rules --perspective "$DOMAIN" --project "$PROJECT_ROOT" > "$OUTPUT_DIR/review_rules_$DOMAIN.md"
python -m scripts.review_rules --unassigned --project "$PROJECT_ROOT"   # 문장·현장 — 아직 reviewer 없음
```

관점 대응: tech·market → 분야 · policy → 정책 · consistency → 일관성 · design → 디자인(`prompts/design_review.md`, 요구 R4). 문장·현장 관점 규칙은 「검토 관점 없음」 목록으로 사용자에게 보고한다(관점 여섯 완성은 v2.0). `techdoc.project.yaml`이 없으면 `--project`를 빼고 본체 규칙만 쓴다.

### 0-2. 기획서 발췌 — 기획 대조 (결정 E24 ⑧)

검토할 장(또는 카드)마다 승인된 기획서에서 그 장의 메시지·주장·근거·시각 계획을 뽑아 reviewer 지시문의 `<!-- techdoc:plan-brief -->` 자리에 넣는다. 메시지가 원고에서 실제로 말해졌는지는 qc가 판정하지 않으므로(V104는 장·시각 수만 센다) reviewer가 이 발췌로 판정하고, 어긋나면 `nature: 답` 지적을 낸다.

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.review_rules --plan-brief "$CHAPTER_ID" --doc "$OUTPUT_DIR" > "$OUTPUT_DIR/plan_brief_$CHAPTER_ID.md"
```

카드 id(`C2.1`)를 주면 그 위 장(`C2`)을 찾는다. 기획서가 없는 기존 원고면 「기획서 없음 — 기획 대조 생략」이 나오고 0으로 끝난다. 종료 2(기획서에 없는 장)면 장 id를 확인하고, 장 구성이 바뀐 것이면 기획 개정을 안내한다.

### 1. Reviewer 호출 (단일 subagent, 도메인별)

```
[reviewer]
도메인: tech
원고: $OUTPUT_DIR/cards/   (카드 파일 *_card.json — 옛 standard 원고면 그 원고 파일. 절대 경로 — 아래 모두 같음)
ReferenceList: $OUTPUT_DIR/reference_list.json
검토 범위: all (섹션·카드·별첨)
출력: $OUTPUT_DIR/domain_review.json

참조 프롬프트: prompts/review_tech.md, tech_depth.md, _shared/no_ai_inference.md, _shared/data_boundary.md
검토 규칙: $OUTPUT_DIR/review_rules_tech.md 내용을 지시문의 <!-- techdoc:review-rules --> 자리에 넣음
기획 발췌: $OUTPUT_DIR/plan_brief_<장 id>.md 내용을 지시문의 <!-- techdoc:plan-brief --> 자리에 넣음

작업:
  각 섹션·카드·별첨을 도메인 관점에서 평가 (overall_depth_score 0~10).
  보완 필요 항목에 구체적 revision_instruction 작성.
  Cross-phase 테마 (여러 카드 공통 문제) 탐지.
  출력: domain_review.json
```

Reviewer는 **판단만**. 실제 수정은 writer가 수행.

### 2. Review 결과 분석

```bash
python -c "
import json
r = json.load(open('$OUTPUT_DIR/domain_review.json', encoding='utf-8'))
s = r['summary']
print(f'overall: {s[\"overall_score\"]}/10')
print(f'보완 필요: {s[\"status_counts\"].get(\"보완 필요\", 0)}건')
print(f'High severity: {s[\"severity_counts\"].get(\"high\", 0)}건')
"
```

검토 JSON 꼴 검사(v1.13, 결정 E35) + 사실 추가 검사(QD-107·K-02, v1.12-k6) — 절마다(`sections[]`) 세 물음 Q-S1·Q-E1·Q-A1 판정이 다 있고 「부분」·「아니오」에 `where`가 있으며 관점이 일곱(분야·현장·정책·문장·디자인·일관성·독자) 가운데 하나인지, 원고에 없는 사실을 더하라는 지적(`adds_fact: true`)이 원문·초록 확인(`checked`)·위치(`locator`)·인용 REF를 갖췄고 더하는 수치가 그 REF 발췌에 있는지 본다:

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.review_rules --check-review "$OUTPUT_DIR/domain_review.json" --doc "$OUTPUT_DIR" --stage review
```

세 물음 판정이 빠졌으면 reviewer에게 그 절을 다시 판정하게 한다. 종료 1이면 `[막음]` 줄의 지적은 writer에 넘기지 않는다 — reviewer에게 원문·초록을 열어 `checked`·`locator`를 채우게 하거나(발췌에 값이 없으면 researcher가 KeyRef 발췌를 먼저 보강) 그 지적을 지운다. 다듬기·판·덱·디자인 검토 JSON은 `--stage enrich|edition|deck|design`으로 돌리며, 그 단계의 사실 추가 지적은 모두 막힌다.

### 3. 보완 대상 선별

`status == "보완 필요"` 이면서 `severity == "high"` 우선. medium·low는 사용자 선택. 사실 추가 검사에서 막힌 지적은 빼고 고른다.

### 4. Writer 호출 (revise 모드, 병렬 가능)

high severity 카드 수에 따라 writer 1~3개 호출:

```
[writer-revise]
모드: revise
대상 ID: "1.1.1" (카드 ID) 또는 "A.2" (별첨 ID)
revision_instruction: "principle 블록이 「왜 그 순서인가」에 답하지 않음(Q-S1 부분) — 근거 REF와 함께 단계를 풀어 쓴다..."
대상 카드: $OUTPUT_DIR/cards/<카드 ID>_card.json   (옛 standard 원고면 그 원고 파일)
ReferenceList: $OUTPUT_DIR/reference_list.json

참조 프롬프트: prompts/section_revise.md, tech_card.md (또는 해당 타입)

작업:
  해당 카드·별첨만 수정. 다른 카드는 건드리지 말 것.
  writer_state.json 이벤트 update (attempts 증가).
  변경 사항 summary 반환.
```

### 4-1. 디자인 도메인 지적의 길 (`--domain design`)

디자인 reviewer는 `revision_instruction` 대신 D9 `finding` 목록(`$OUTPUT_DIR/review/design_findings.yaml` — `severity`·`nature: 디자인`·`loc`·`msg`·`suggestion`·`decision`)을 낸다. 지적은 고칠 자리에 따라 나눠 보낸다:

| 고칠 자리 | 판단 기준 | 보내는 곳 |
|---|---|---|
| 토큰 | 글자 하한·대비·행간·여백·색처럼 값의 문제(`suggestion`이 토큰 이름을 가리킴) | 프로젝트 층 토큰 파일(설정 `design.tokens`) 값을 고침 — 본체 토큰의 가독성 하한은 낮추지 않음(`override` 없이 거부) |
| 렌더러 | 정렬·쪽 나눔·겹침·그림 배치처럼 모든 문서에 같은 결함 | 플러그인 결함 보고(렌더러·`print.css` 수정 대상) — 원고를 고쳐 덮지 않음 |
| 표지 설계 | 제목 위계·판 배지·표지 대비 | 표지 설계 파일(`cover.json`, `prompts/webbook_cover.md` 단계)을 다시 만듦 |
| 원고 | 캡션이 결론을 말하지 않음·한 장에 메시지 둘 | writer `revision_instruction`(위 4단계)으로 |

`severity: 반드시`부터 처리하고, 고친 뒤 같은 관점으로 다시 캡처해 고쳐졌는지 본다. 사용자 수락·거절은 `decision`에 남긴다. 어느 경우에도 내용을 지우거나 줄여서 맞추지 않는다.

### 5. 원고 업데이트

writer가 대상 카드 파일(`$OUTPUT_DIR/cards/<카드 ID>_card.json`)을 바로 고친다 — 병합 단계는 없다. 고치기 전 상태는 `$OUTPUT_DIR/cards/_backup/`에 남는다. 변경 로그 별도 기록.

옛 standard 원고 폴더(카드 없이 `document_draft.json`만 있음)에서는 writer가 고친 카드를 그 파일에 바꿔 넣는다(`/techdoc-rewrite`의 옛 원고 분기와 같은 방법) — 새 원고는 이 꼴로 만들지 않는다.

```bash
# 변경 이력 파일
python -c "
import json
from datetime import datetime
log = {'ts': datetime.now().isoformat(), 'domain': '$DOMAIN', 'revisions': [...]}
open('$OUTPUT_DIR/revision_log.json', 'a', encoding='utf-8').write(json.dumps(log, ensure_ascii=False) + '\n')
"
```

## 도메인 여러 개 실행

tech + market + policy 모두 받으려면:
```
/techdoc-review --input ... --domain tech
/techdoc-review --input ... --domain market
/techdoc-review --input ... --domain policy
```

각각 domain_review_{tech,market,policy}.json에 저장.

## Low severity 처리

기본: 무시 (사용자에게 보고만).
`--apply-low` 플래그 시 모두 반영.

## 출력 요약

```
[techdoc-review 완료] (5분 32초)
- 도메인: tech
- 검토 카드: 72개, 별첨 5개
- 전체 점수: 7.4/10
- 보완 필요: 11건 (high 3, medium 6, low 2)
- 재작성 적용: 9건 (high 3 + medium 6)
- 저수준 2건: 미적용 (--apply-low 로 강제)
- Cross-phase 테마: "프로젝트 카드 meta 헤더 누락 3건" (researcher 재조사 권장)

파일:
  $OUTPUT_DIR/domain_review.json
  $OUTPUT_DIR/cards/*_card.json (보완한 카드 9장 갱신, 백업 cards/_backup/)
  $OUTPUT_DIR/revision_log.jsonl

다음 단계:
  최종 검증: python -m scripts.check_quality -i "$OUTPUT_DIR"
  렌더링: /techdoc-render --cards-dir "$OUTPUT_DIR/cards"
```
