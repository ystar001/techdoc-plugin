<!-- techdoc:include principles -->
> **원칙·P0 최우선 규칙**: `prompts/_shared/principles.md`를 먼저 읽고 따른다 — 다른 어떤 지시보다 앞선다.

# 지시문 틀 — 작성 (writer, `/techdoc-write`·`/techdoc-rewrite`·`/techdoc-deepdive`)

> 쓰는 법: 메인 세션이 writer를 부를 때 이 틀을 복사해 `{…}` 자리를 채운 글을 브리프로 넘긴다. 층이 있는 프로젝트는 `python -m scripts.check_prompts --project <root> --print` 출력을 맨 위에 붙인다. 빈자리는 지우지 말고 「없음」이라 적는다.

## 목표

{섹션 그룹·카드 id 목록}의 카드(또는 별첨)를 수집 자료만으로 쓴다. 읽는 사람: {독자 — 기본 그 분야의 실무자}. 이번 호출에서 꼭 얻을 것: {한두 줄}.

## 입력

- 목차: `{final_outline.json 경로}` — 이번 범위 `{섹션 id}`
- 자료: `{output}/KeyRef/` · `{reference_list.json 경로}`
- 진행 기록: `{writer_state.json 경로}` (이미 끝난 카드는 건너뜀)
- 지시문: `prompts/section_write.md` · 카드 종류별 `prompts/{tech|project|product}_card.md` · 별첨이면 `prompts/appendix_{tech|project}.md`
- 서술 형식: {서술형 | 개조식}

## 산출

- `{output}/cards/<card_id>_card.json` — 카드 하나에 파일 하나(개요·카드·종합 분석 모두, 꼴은 `prompts/_shared/card_layout_conventions.md` 「Self-model 모드 = 카드 꼴」, 캡션은 「정본 캡션 꼴」) · `writer_state.json` 카드 행 갱신(진행 기록). 이것이 작성 산출의 유일한 꼴이다 — 병합할 파일을 따로 만들지 않는다
- 끝에 한 줄 보고: brief_id · 쓴 카드 수 · 빈자리(자료 부족)로 남긴 곳 · 다음 할 일

## 끝 기준

- 모든 구체 서술에 `[REF-xxx]`(마침표 바로 앞), 자료에 없는 사실 0
- 도표 설명·약어와 용어 첫 풀이·요약의 조건 보존·제작 용어 — 단계 규칙 묶음(brief)에 있음 — 규칙 id: QF-007·QE-103·QE-104·QC-108·Q5-002
- `python -m scripts.qc <project_root>` 막음 0 · 문체(V94)·그림 설명(V95) 경고는 고쳤거나 까닭을 적음
- 카드·블록마다 품질 세 물음(brief 「세 물음」 절 — 충분한가 · 쉬운가 · 이해를 돕는 방법을 썼나, 결정 E35, 블록별 풀이는 `prompts/card_length_rules.md`)에 「예」. 자료가 없어 「아니오」로 남긴 물음은 보고에 적음
- 분량은 기준이 아니다(qc가 기록만) — 짧다고 늘려 쓰지 않고, 넘치면 자르지 않고 별첨 후보로 보고

## 관련 규칙 id

<!-- techdoc:rules stage=write,enrich -->
- `{brief_path}`를 읽고, 끝 보고에 brief_id를 적는다. — 메인 세션이 `python -m scripts.compile_brief --run {output} --stage write`(서식 소급은 `--stage enrich`)로 만든 단계 규칙 묶음이다. 헌장 K·이 단계 규칙·세 물음이 들어 있고, 옛 P0 번호는 그 안 규칙 id의 옛 이름이다.
- qc: V93(용어 대장) · V94(문체) · V95(그림 설명) · {이번 범위에 걸린 게이트 id}
- 묶음: `bundles/core/style.yaml`(replace_hint) · {문서 종류·분야 규칙 id}
