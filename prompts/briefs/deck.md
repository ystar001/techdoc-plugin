<!-- techdoc:include principles -->
> **원칙·P0 최우선 규칙**: `prompts/_shared/principles.md`를 먼저 읽고 따른다 — 다른 어떤 지시보다 앞선다.

# 지시문 틀 — 발표자료 (덱, `/techdoc-deck`)

> 쓰는 법: `/techdoc-deck`이 콘티(②)·설계 YAML(④)을 writer에게 맡길 때 이 틀의 `{…}` 자리를 채워 넘긴다. 콘티는 `prompts/deck_storyboard.md`, 설계는 `prompts/deck_spec.md`를 지시문으로 붙인다. 빈자리는 「없음」이라 적는다.

## 목표

{원본 문서 | 판 `--edition` 수준}에서 「{기획서 덱 절 핵심 한 문장}」 발표자료의 {콘티 `storyboard_<장>.md` | 설계 `spec_<장>.yaml`}을 쓴다. 맡은 흐름 항목: {메시지 id 목록}. 쓰임새: {usage}. 청중: {누구}. 시간: {분}. 한 장에 한 메시지.

## 입력

- 기획서 덱 절: `{plan/기획서.md}` 14절 — 흐름(`plan.deck.how.flow`)·근거·시각·색의 뜻·질문과 답변
- 덱 뼈대: `{render/deck/deck_outline.json}` · 원고: `{render/ir/md/ | editions/<수준>/md/}`
- 덱 지시문: `prompts/deck_storyboard.md`(②) · `prompts/deck_spec.md`(④) — 본보기 `bundles/core/deck/samples.yaml`
- 쓰임새·역할·원칙: `bundles/core/deck/usages.yaml` · `roles.yaml` · `principles.yaml`
- 승인된 콘티(④만): `{render/deck/storyboard_*.md}` — `deck_storyboard check` 통과
- 디자인 토큰: `{테마 light | green | premium | slate | 토큰 파일}`

## 산출

- ②: `render/deck/storyboard_<장>.md`(콘티 표·도표 배정표·장 끝 요약) · ④: `render/deck/spec_<장>.yaml`
- 원고에서 찾은 문제: `render/deck/원고_확인사항.md`에 적기만(고치지 않음)
- 끝에 한 줄 보고: brief_id · 장 수 · 흐름 대응 · 원고에 없어 비워 둔 장 · 생성기 경고·넘침 결과

## 끝 기준

- 장마다 메시지가 한 문장이고, 흐름에 없는 메시지 0 · 숫자·인용은 원고에 있는 것만
- 도표 설명은 단계 규칙 묶음(brief)대로(규칙 id: QF-007) — 헤드라인이 판단을 말한다
- 이 단계의 검토는 사실·수치 추가를 지시하지 않는다(K-02·QD-107)
- 글이 넘치면 줄이지 않고 다른 헤드라인의 장으로 나누거나 실패로 보고(「(이어서)」 0)
- 화면 글에 기획 낱말 0(기획 의도는 발표자 노트) · 본문 장마다 출처

## 관련 규칙 id

<!-- techdoc:rules stage=deck_storyboard,deck_spec -->
- `{brief_path}`를 읽고, 끝 보고에 brief_id를 적는다. — 콘티(②)는 `python -m scripts.compile_brief --run {output} --stage deck_storyboard`, 설계(④)는 `--stage deck_spec`로 만든 단계 규칙 묶음이다(헌장 K·덱 원칙 DP·작성 영향 디자인 규칙).
- qc: V93 · V94 · V95 · V96 · V97 · V98 · V104
