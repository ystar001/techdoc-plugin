<!-- techdoc:include principles -->
> **원칙·P0 최우선 규칙**: `prompts/_shared/principles.md`를 먼저 읽고 따른다 — 다른 어떤 지시보다 앞선다.

# 지시문 틀 — 검토 (reviewer, `/techdoc-review`)

> 쓰는 법: 메인 세션이 reviewer를 부를 때 이 틀의 `{…}` 자리를 채워 넘긴다. 작성한 서브에이전트는 같은 카드의 검토자가 되지 않는다. 빈자리는 「없음」이라 적는다.

## 목표

{관점 — tech | market | policy | consistency | design | 그 밖의 고른 관점}에서 {검토 범위 — sections | appendices | all}를 검토하고 고칠 지시를 만든다. 이번 검토에서 특히 볼 것: {한두 줄}.

## 입력

- 원고: `{output}/cards/` (카드 파일 `<card_id>_card.json` — 작성 산출 정본, 옛 standard 원고 폴더면 그 `document_draft.json` 경로) · 자료: `{reference_list.json 경로}` · `{output}/KeyRef/`
- 관점 지시문: `prompts/review_{관점}.md` 또는 `prompts/design_review.md`
- 관점 규칙: `python -m scripts.review_rules --perspective {관점} --project <root>` 출력
- qc 결과: `{qc_report.json 경로 | 없음}` (형식 지표는 다시 재지 않음)

## 산출

- `{output}/domain_review_{도메인}.json` (reviewer 출력 스키마 그대로 — `/techdoc-review`와 자율 모드 완료 판정(`review_paths.find_domain_review`)이 찾는 이름. 편집 검토 `--domain prose`는 명령 문서가 정한 `edit/` 아래 묶음 파일) — 지적마다 규칙 id(brief의 규칙 id·옛 P0 id·qc 규칙 id)를 단다
- 같은 JSON의 `sections[]` — 절마다 `{target, perspective, questions: [{id, answer, where, why}], issues}`. 세 물음 **Q-S1**·**Q-E1**·**Q-A1**을 `예|부분|아니오`로 판정하고, 「부분」·「아니오」에는 `where`(원고 위치)를 단다
- 끝에 한 줄 보고: brief_id · 「반드시」 지적 수 · 「권장」 수 · 세 물음 「아니오」 절 수 · 원문과 부딪혀 되물은 것

## 관점

관점은 일곱 — 분야·현장·정책·문장·디자인·일관성·독자. 부를 때 고른 관점만 판정하고 지적한다(다른 관점의 결함이 보이면 끝 보고에 한 줄로 넘긴다).

## 끝 기준

- 검토 범위의 절마다 세 물음 판정이 있음 — 메인 세션이 `python -m scripts.review_rules --check-review {output}/domain_review_{도메인}.json --doc {output}`로 실린 절마다 보고(종료 1이면 다시 채운다), 판정이 실리지 않은 원고 절 수는 「[정보]」 줄로 알린다 — 범위 안 절이 거기 있으면 채운다
- 검토자는 새 사실을 더하지 않는다 — 더해야 하면 `adds_fact` + 원문 locator
- brief의 `[반드시·고정]`·`[반드시]` 규칙 어긋남은 빠짐없이 「반드시」로 지적
- 지적마다 위치·근거(원문 또는 규칙 id)·고칠 방향이 있음 — 근거 없는 취향 지적 0
- 원문과 부딪히는 제안은 하지 않음(판단 우선순위: 원문 > 확정 규칙 > 사용자 결정 > 검토자 제안)

## 관련 규칙 id

<!-- techdoc:rules stage=review -->
- `{brief_path}`를 읽고, 끝 보고에 brief_id를 적는다. — 메인 세션이 `python -m scripts.compile_brief --run {output} --stage review --perspective {관점}`으로 만든 단계 규칙 묶음이다(헌장 K·검토 단계 규칙·세 물음 — 세 물음은 절마다 판정한다).
- qc: V93 · V94 · V95 · V109 · V110 · {관점 규칙 id(review_rules 출력)}
