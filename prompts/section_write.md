<!-- techdoc:include principles -->
> **원칙·P0 최우선 규칙**: `prompts/_shared/principles.md`를 먼저 읽고 따른다 — 다른 어떤 지시보다 앞선다.

# 섹션 작성 지시 (writer subagent, 카드 기반)

writer subagent가 받는 핵심 프롬프트. 섹션 하나를 **개요 + 카드 + 종합분석 블록** 순서로 작성.

## 입력
- **섹션 정보**: id, title, subtopics, analysis_tags, estimated_length
- **매핑된 REF**: 해당 섹션 related_sections에 포함된 KeyRef 목록
- **카드 대상**: KeyRef의 technologies/projects/products 중 importance ≥ medium
- **디자인 컴포넌트**: 13종 + 카드 3종 + 별첨 2종 = 18종
- **glossary**: 용어 사전
- **이전 섹션 요약**: 연결성 유지용

## 작성 순서 (카드 기반)

### Step A: 섹션 개요 문단 — 이 섹션은 무엇을 어떤 차례로 다루나?
섹션이 다룰 기술·프로젝트·제품의 **지도**를 먼저 제시(짧게 — 내용 설명은 카드 몫). 장 개요 카드 `cards/1.1_card.json`:
```json
{
  "card_id": "1.1",
  "parent_id": "",
  "type": "overview",
  "title": "관개 자동화 시스템",
  "sections": {
    "sec1": {"title": "개요", "body": "이 장은 관개 자동화 시스템을 다룬다. 분산 제어·물 수요 예측·전원 통합 세 기술과 대표 프로젝트 둘, 상용 제품 하나를 차례로 살펴본다."}
  }
}
```

### Step B: 기술 카드 3~5개 (병렬 작성 가능)
`prompts/tech_card.md` 템플릿 따라 카드 파일 `cards/<card_id>_card.json`을 쓴다(블록 → 절은 그 지시문 「출력 형식」).
글자 수 목표는 없다 — 품질 세 물음(필요한 설명이 충분한가 · 쉬운가 · 이해를 돕는 방법을 썼나)으로 쓰고 점검한다.
중요도는 설명의 깊이를 정한다. 길어지면 자르지 않고 별첨으로 옮긴다 (`prompts/card_length_rules.md`, 결정 E35).
흐름도(mermaid)는 단계가 많으면 가로(`graph LR`)로 길게 늘이지 말고 세로(`graph TD`)로 그린다 — 가로로 길면 좁은 화면·인쇄에서 글자가 작아지거나 옆으로 밀어야 한다(V-96).

### Step C: 프로젝트 카드 2~3개
`prompts/project_card.md` 템플릿.

### Step D: 제품 카드 1~2개
`prompts/product_card.md` 템플릿.

### Step E: 종합 분석 블록
`prompts/section_analysis.md` 템플릿.
- 비교 매트릭스
- 타임라인
- 차트 명세 JSON (ChartGenerator 전달)
- 이 장에서 기억할 것 (section-summary 컴포넌트 — 독자 제목은 내용에 맞게, 없으면 「이 장에서 기억할 것」)
- 다른 장·절은 번호 대신 제목으로 부른다(「C2장」「3.2절」 같은 번호 부르기는 독자가 모르는 제작 번호다 — V87)

### Step F: 카드 파일로 저장
순서: 개요 → 기술 카드 → 프로젝트 카드 → 제품 카드 → 종합 분석 — 각각 카드 파일 하나(아래 「출력」)

### Step G: 표기 일관성 검증
조립한 섹션에 표기 표준을 적용·점검한다. 상세 규칙은 신설 3종 프롬프트 참조:
- `prompts/terminology_rules.md` — 학술용어·약어·기관명·제품명·외래어·단위·표현부호 7항.
- `prompts/abbreviation_rules.md` — 약어 첫 등장 풀이·정착 약어 50선·`standard_form` 1표기.
- `prompts/reference_format.md` — 말미 참고문헌 APA 7th 양식.

점검 항목:
- `outline.glossary` 표준 용어가 본문에 **일관 사용**되는지(변형 표기 없음).
- 약어 첫 등장 풀이 누락 없는지, 같은 약어 1표기로 고정됐는지.
- 기관명·외래어 변형 혼용 없는지(금지 꼴은 `bundles/core/style.yaml` — 걸리면 그 규칙의 `replace_hint`대로).
- 단위·표현부호(`94.3%`·`~`·`·`) 일관.
- glossary가 비면 카드 내 풀이로 보완하고, `extract_glossary` 재실행을 권장. (승인된 기획서 프로젝트에서는 `extract_glossary`가 파생 목차(`draft_outline.json`)를 고치지 않고 곁 용어집 `outline_glossary.json`에 더한다 — glossary는 `outline.glossary`와 `outline_glossary.json`을 함께 본다. 목차 용어집 자체를 바꾸려면 기획서 8절을 개정한다(목차를 손으로 고치면 낡음))

## 공통 규칙 (모든 카드)
- 인용: `prompts/_shared/citation_rules.md`
- 문체: `prompts/_shared/style_narrative.md` 또는 `style_bullet.md`
- 분석 관점: 섹션의 `analysis_tags` 반영
- AI 추론 차단: `prompts/_shared/no_ai_inference.md`
- 용어 통일: glossary 사용

## KeyRef 직접 인용 (핵심)
KeyRef의 구조화 데이터를 **그대로 본문에 삽입**:
- `key_numbers` → 정량 수치로 인용
- `projects[].institution/pi/period/budget` → 프로젝트 카드 메타 헤더
- `products[].maker/deployed_at/price_range` → 제품 카드

## 출력
작성 산출 꼴은 카드 하나다(검증 V-62) — `{output}/cards/<card_id>_card.json` 파일 하나에 카드 하나. 섹션을 한 파일로 합치지 않는다.
- 개요 `<섹션 id>_card.json`(`type: "overview"`) · 카드 `<섹션 id>.<순번>_card.json`(`type: "tech"|"project"|"product"`) · 종합 분석은 섹션의 마지막 순번 카드(`type: "analysis"`)
- 카드 JSON 꼴: `prompts/_shared/card_layout_conventions.md` 「카드 종류별 블록 → 절」(블록은 `sections.sec1`부터 차례로, 블록 이름은 절 `title`, 「근거·인용」은 `references_used`, 메타는 `meta`)
- 캡션: 같은 문서 「정본 캡션 꼴」(`**표 1.1-1.** 제목`, 번호는 카드마다 1부터, 본문에서 번호로 부름)

## writer_state.json 업데이트
카드 시작/완료마다 이벤트 emit + 상태 기록. `chars`는 지금까지 쓴 글자 수만 적는다 — 목표 값은 없다(E35):
```json
{"ts": "...", "section": "1.1", "card": "1.1.1", "state": "writing", "chars": "1200"}
{"ts": "...", "section": "1.1", "card": "1.1.1", "state": "completed", "chars": "2847", "elapsed_s": 82.3}
```

## 자체 검증 (카드별)

검증 결과는 **카드 JSON의 `self_check` 필드 1곳에만 기록**한다. 본문(`body`·`narrative`·`content`·`blocks`) 텍스트 안에 "AI 추정 표현 0%", "자가진단", "[REF-xxx] N건 이상 확인" 같은 자체 검증 메모를 **인라인으로 부착하지 말 것**. 사이즈(S·L1·L2·L3) 무관하게 동일한 키를 사용한다.

### F11 — 운영 메타·시그너처 본문 인라인 금지

다음 시그너처는 **본문 어디에도 인라인 금지**. 자체 검증·운영 메타는 `self_check`(writer) 또는 `self_review`(reviewer 메타) 필드로만 기록한다. 본문은 독자를 향한 기술·연구·제품 서술만 담는다.

- **"학술" 과잉 수식어 반복**: `학술 프레임워크`·`학술 baseline`·`학술 심층 분석`·`학술 정의`·`학술 시리즈` 류. → `프레임워크`·`기준선`·`심층 분석`·`정의`로 쓰고 근거는 `[REF-xxx]`로 표시.
- **"1발 PASS·풀 단조·압축 0회" 류 운영 목표**: `1발 PASS`·`풀 단조 100%`·`압축 0회`·`자가검증 N건`·`AI 추정 0%` 같은 작성 공정 지표.
- **"PRD §REQ-xxx 정합" 류 메타**: `PRD §REQ-012 정합`·`요구사항 충족`·`(보강)`·`(re-write)`·`(분할 N/M)` 같은 작업 상태·요구사항 추적 표시.
- **"본 풀 N건 전수 인용" 류 정책 메모**: `본 풀 38건 전수 인용`·`전 REF 소진`·`인용 풀 100% 활용` 같은 인용 정책 자기 보고.

위 내용이 필요하면 `self_check.notes`(writer) 또는 reviewer의 `self_review` 메타로만 기록하고, 본문 텍스트에서는 제거한다.

검증 항목:
- `blocks_filled` (bool): 블록을 모두 채웠는가 — 절 tech 6 / project 6 / product 5(근거·인용 블록은 절이 아니라 `references_used`) + 프로젝트·제품 `meta`. `sec7` 이상은 만들지 않는다
- `refs_count` (int): [REF-xxx] 인용 건수 (최소 5건 권장)
- `min_length_ok` (bool): 기록만 — 글자 수가 측정 기준(`card_length_rules.md` 「짧을 때」) 이상인가. 거짓이어도 재작성 까닭이 아니다(E35, 키 이름은 카드 스키마라 그대로). 품질은 세 물음(필요한 설명이 충분한가 · 쉬운가 · 이해를 돕는 방법을 썼나)으로 본다
- `ai_inference_below_threshold` (bool): 근거 REF·가정 표지·유도 표기 없는 추정 표현 0 (K-01 — 비율 허용치는 없다, 키 이름은 카드 스키마라 그대로)
- `no_unverified_markers` (bool): 본문에 [근거 미확인] 잔존 없음
- `notes` (list[str]): 자유 메모 (선택). 본문과 반드시 분리. 세 물음 가운데 자료가 없어 「아니오」로 남긴 것은 여기에 적는다.

출력 예 (카드 JSON 끝에 부착):

```json
{
  "card_id": "1.1.1",
  "parent_id": "",
  "type": "tech",
  "title": "LoRa 메시 관수 제어",
  "sections": { "sec1": {"title": "기술 개요·배경", "body": "..."} },
  "ref_ids": ["REF-023"],
  "self_check": {
    "blocks_filled": true,
    "refs_count": 6,
    "min_length_ok": true,
    "ai_inference_below_threshold": true,
    "no_unverified_markers": true,
    "notes": []
  }
}
```

미달 시 해당 카드 재작성 (최대 3회) — 세 물음 가운데 「아니오」인 물음만 채운다. 글이 짧다는 것만으로 늘려 쓰지 않고, 자료가 없어 채울 수 없으면 `notes`에 밝히고 넘어간다. 자료 없음으로 밝힌 물음은 미달이 아니다 — 그 물음 때문에 `failed`로 두지 않는다. 그래도 미달이면 `writer_state.failed` 기록 + `TECHDOC-E030`. `self_check` 자체가 누락된 카드는 WARN 처리(역호환 — 기존 카드 호환 유지).
