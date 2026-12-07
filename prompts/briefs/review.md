<!-- techdoc:include principles -->
> **원칙·P0 최우선 규칙**: `prompts/_shared/principles.md`를 먼저 읽고 따른다 — 다른 어떤 지시보다 앞선다.

# 지시문 틀 — 검토 (reviewer, `/techdoc-review`)

> 쓰는 법: 메인 세션이 reviewer를 부를 때 이 틀의 `{…}` 자리를 채워 넘긴다. 작성한 서브에이전트는 같은 카드의 검토자가 되지 않는다. 빈자리는 「없음」이라 적는다.

## 목표

{관점 — tech | market | policy | consistency | design}에서 {검토 범위 — sections | appendices | all}를 검토하고 고칠 지시를 만든다. 이번 검토에서 특히 볼 것: {한두 줄}.

## 입력

- 원고: `{output}/cards/` (카드 파일 `<card_id>_card.json` — 작성 산출 정본, 옛 standard 원고 폴더면 그 `document_draft.json` 경로) · 자료: `{reference_list.json 경로}` · `{output}/KeyRef/`
- 관점 지시문: `prompts/review_{관점}.md` 또는 `prompts/design_review.md`
- 관점 규칙: `python -m scripts.review_rules --perspective {관점} --project <root>` 출력
- qc 결과: `{qc_report.json 경로 | 없음}` (형식 지표는 다시 재지 않음)

## 산출

- `{output}/{관점}_review.json` (reviewer 출력 스키마 그대로) — 지적마다 규칙 id(brief의 규칙 id·옛 P0 id·qc 규칙 id)를 단다
- 끝에 한 줄 보고: brief_id · 「반드시」 지적 수 · 「권장」 수 · 원문과 부딪혀 되물은 것

## 끝 기준

- brief의 `[반드시·고정]`·`[반드시]` 규칙 어긋남은 빠짐없이 「반드시」로 지적
- 지적마다 위치·근거(원문 또는 규칙 id)·고칠 방향이 있음 — 근거 없는 취향 지적 0
- 원문과 부딪히는 제안은 하지 않음(판단 우선순위: 원문 > 확정 규칙 > 사용자 결정 > 검토자 제안)

## 관련 규칙 id

<!-- techdoc:rules stage=review -->
- `{brief_path}`를 읽고, 끝 보고에 brief_id를 적는다. — 메인 세션이 `python -m scripts.compile_brief --run {output} --stage review --perspective {관점}`으로 만든 단계 규칙 묶음이다(헌장 K·검토 단계 규칙·세 물음 — 세 물음은 절마다 판정한다).
- qc: V93 · V94 · V95 · {관점 규칙 id(review_rules 출력)}
