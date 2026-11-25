<!-- techdoc:include principles -->
> **원칙·P0 최우선 규칙**: `prompts/_shared/principles.md`를 먼저 읽고 따른다 — 다른 어떤 지시보다 앞선다.

# 지시문 틀 — 렌더 (`/techdoc-render`, 웹북·PDF·DOCX·표지)

> 쓰는 법: 메인 세션이 렌더·표지 설계를 맡길 때 이 틀의 `{…}` 자리를 채워 넘긴다. 렌더 자체는 결정론적 스크립트가 하고, 판단(표지 설계 등)만 지시문으로 맡긴다. 빈자리는 「없음」이라 적는다.

## 목표

`{output}`을 {webbook | pdf | docx | md | tree}로 낸다. 테마: {light | green | premium | slate}. 이번에 특히 볼 것: {한두 줄}.

## 입력

- 카드: `{cards 폴더}` 또는 편집한 md: `{--from-md 경로 | 없음}`
- 설정: `{techdoc.project.yaml | 없음}` · routing config: `{경로 | 없음}`
- 표지 설계가 필요하면 `prompts/webbook_cover.md`

## 산출

- 렌더 출력 폴더 `{경로}` · 표지면 `cover.json`
- 끝에 한 줄 보고: 만든 파일 · 실패·경고(그림 하한 미달 등) — 숨기지 않고 그대로

## 끝 기준

- 원고 글이 잘리거나 줄지 않음(글자 축소·자르기로 넘침을 감추지 않음 — 안 되면 실패로 보고)
- 독자 표기에 `REF-` 번호 노출 0, 인용 링크가 참고문헌으로 감
- 같은 입력 두 번 → 같은 출력

## 관련 규칙 id

- P0: P0-02 · P0-07 · P0-10 · P0-12
- qc: V91(웹북 출력) · V92(렌더 인용) · {이번 출력 게이트 id}
