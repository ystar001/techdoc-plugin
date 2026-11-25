<!-- techdoc:include principles -->
> **원칙·P0 최우선 규칙**: `prompts/_shared/principles.md`를 먼저 읽고 따른다 — 다른 어떤 지시보다 앞선다.

# 지시문 틀 — 목차 설계 (`/techdoc-outline`)

> 쓰는 법: 메인 세션이 목차 설계를 맡길 때 이 틀의 `{…}` 자리를 채워 넘긴다. 빈자리는 「없음」이라 적는다.

## 목표

「{제목}」 문서의 섹션·카드 골격을 짠다. 읽는 사람: {독자 — 기본 그 분야의 실무자}. 문서 종류: {tech_report | methodology | …}.

## 입력

- 사용자 목차: `{toc.txt 경로 | 없음}` · 도메인: {tech | market | policy}
- 지시문: `prompts/outline_draft.md` · `prompts/_shared/analysis_tags.md`
- 사용자가 정한 범위·제외: {한두 줄}

## 산출

- `{output}/draft_outline.json` (기존 스키마 그대로) — 사용자 검토를 기다린다(자동으로 다음 단계로 가지 않음)
- 끝에 한 줄 보고: 섹션 수 · 카드 수 · 사용자에게 물을 것

## 끝 기준

- 섹션마다 개요·카드·종합분석 자리가 있고 카드 id가 겹치지 않음
- 사용자가 준 목차를 바꿨다면 바꾼 자리와 까닭을 보고(묻지 않고 지우지 않음)
- 모르는 범위는 추정하지 않고 질문으로 남김

## 관련 규칙 id

- P0: P0-01 · P0-08 · P0-12 · P0-13
- qc: {목차 구조 게이트 id}
