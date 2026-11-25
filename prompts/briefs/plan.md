<!-- techdoc:include principles -->
> **원칙·P0 최우선 규칙**: `prompts/_shared/principles.md`를 먼저 읽고 따른다 — 다른 어떤 지시보다 앞선다.

# 지시문 틀 — 기획 (`/techdoc-plan`, 결정 E24)

> 쓰는 법: 메인 세션이 예비 조사(researcher prelim 모드)나 기획 검토(reviewer 기획 모드)를 맡길 때 이 틀의 `{…}` 자리를 채워 넘긴다. 빈자리는 「없음」이라 적는다. 인터뷰·초안은 메인 세션이 직접 하며 같은 틀로 자기 할 일을 적어 둔다.

## 목표

「{제목}」 기획서 rev{판}의 {예비 조사 | 관점 「{독자 | 분야 전문가 | 편집자 | 디자이너 | 청중}」 검토}. 종류: {book | deck | book+deck}. 형식: {webbook, pdf, web_deck, pptx 중 고른 것}. 수준: {expert, general, summary 중 고른 것}.

## 입력

- 기획서: `{output}/plan/기획서.md` · 기계용 `{output}/plan/plan.json`
- 지시문: {`prompts/research_prelim.md` | `prompts/plan_review.md`} · 데이터 경계 `prompts/_shared/data_boundary.md`
- 예비 조사: 조사 질문 `{Q1, Q2 …}`와 공개 주제어 `{낱말 목록 — 원고 문장·미공개 수치·내부 이름 없음}` | 검토: 예비 조사 결과 `{output}/plan/prelim/`

## 산출

- 예비 조사: `{output}/plan/prelim/<질문 id>.json`만(KeyRef·reference_list는 쓰지 않음)
- 검토: `{output}/plan/reviews/<관점>.json`(D9 `finding` 꼴, `must_open` 숫자)
- 끝에 한 줄 보고: 예비 조사 = yes·partial·no 수 / 검토 = 판정·반드시·권장·선택 수

## 끝 기준

- 예비 조사: 질문마다 판정(`yes`·`partial`·`no`)과 까닭, 후보 2~3건, 쓴 검색어가 모두 공개 주제어
- 검토: 지적마다 자리·심각도·고칠 방향, 사용자 선택을 뒤집지 않고 물을 질문으로 냄
- 모르는 것은 추정하지 않고 질문으로 남김 · 승인은 하지 않음(승인은 사용자만)

## 관련 규칙 id

- P0: P0-01 · P0-04 · P0-08 · P0-10 · P0-14 · P0-15
- qc: V101 · V102 · V103
