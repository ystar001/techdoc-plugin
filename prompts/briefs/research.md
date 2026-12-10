<!-- techdoc:include principles -->
> **원칙·P0 최우선 규칙**: `prompts/_shared/principles.md`를 먼저 읽고 따른다 — 다른 어떤 지시보다 앞선다.

# 지시문 틀 — 자료 조사 (researcher, `/techdoc-research`·별첨 6라운드)

> 쓰는 법: 메인 세션이 researcher를 부를 때 이 틀의 `{…}` 자리를 채워 넘긴다. 빈자리는 「없음」이라 적는다.

## 목표

{섹션 그룹 A|B|C}의 {섹션 id 목록}에 쓸 자료를 모은다. 이번 호출에서 꼭 찾을 것: {핵심 물음 한두 줄}.

## 입력

- 섹션 목록: `{draft_outline.json 경로}` 의 {섹션 id}
- 지시문: `prompts/research_sites.md` · `prompts/research_queries.md` · 별첨이면 `prompts/research_deepdive.md` · `prompts/keyref_schema.md`
- 사용자 참고 자료: `{file 경로 | 없음}` — 읽기만 하고 검색어·URL에 옮기지 않음

## 산출

- `{output}/KeyRef/<번호>_<출처 줄임>.md` (KeyRef 스키마 그대로 — 이름은 `keyref_schema.md` 「파일명 규칙」, REF id는 frontmatter `id`) · `{output}/research_round_{그룹}.json` (`merge_research`가 읽는 이름)
- 끝에 한 줄 보고: brief_id · 새 KeyRef 수 · 못 찾은 물음 · 출처 비율

## 끝 기준

- 검색어는 공개 주제어·기관명·기술 용어로만(원고 문장·미공개 수치 0)
- 모든 KeyRef에 출처 URL·연도(모르면 `null`)·신뢰도 등급, AI 지식으로 채운 항목 0
- key_numbers의 값마다 그 값이 든 원문 문장이 발췌에 있음(발췌 상한 없음, qc V108) · 확인 수준 `verified`는 실제로 읽은 것만(원문 > 초록 > 발췌만 > 미확인), 원문·초록이면 `locator`
- 못 찾은 것은 지어내지 않고 「못 찾음」으로 보고

## 관련 규칙 id

<!-- techdoc:rules stage=research -->
- `{brief_path}`를 읽고, 끝 보고에 brief_id를 적는다. — 메인 세션이 `python -m scripts.compile_brief --run {output} --stage research`로 만든 단계 규칙 묶음이다(헌장 K — 자료 반출 금지 K-05 포함 · 조사 단계 규칙).
- qc: V8(고아 REF) · V13(중복 REF) · V68(참고문헌 지은이) · V108(key_numbers ↔ 발췌) · {이번 범위 게이트 id}
