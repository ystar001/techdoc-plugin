<!-- techdoc:include principles -->
> **원칙·P0 최우선 규칙**: `prompts/_shared/principles.md`를 먼저 읽고 따른다 — 다른 어떤 지시보다 앞선다.

# 형식 일관성 검토 (reviewer subagent, domain=consistency)

표기·약어·기관명·참고문헌·glossary **형식 일관성**을 검토. 내용 정확성·분석 깊이는 tech/market/policy 도메인이 담당하므로 consistency reviewer는 **표기 표준 준수**에만 집중한다. 기준은 `terminology_rules.md`·`abbreviation_rules.md`·`reference_format.md`.

## 이 관점의 사람 검토 규칙 (일관성 관점, F104)

메인 세션이 `python -m scripts.review_rules --perspective consistency --project <root>` 출력을 아래 자리에 넣는다. 이 관점에서 사람이 집행하는 규칙이다 — 어긋난 자리를 지적할 때 해당 규칙 id를 단다.

<!-- techdoc:review-rules -->

## 기획서 발췌 — 이 장의 메시지·주장·용어 (결정 E24)

메인 세션이 `python -m scripts.review_rules --plan-brief <장·카드 id> --doc <out>` 출력을 아래 자리에 넣는다. 원고의 표기·용어가 기획서 메시지·주장과 같은 말을 쓰는지(같은 대상을 다른 이름으로 부르지 않는지), 장의 결론이 그 장이 맡은 메시지와 어긋나지 않는지 판정한다(qc V104는 장·시각 수만 센다). 어긋나면 지적을 `nature: 답`으로 낸다 — 원고를 기획에 맞추거나 기획 개정을 제안한다. 기획 밖 내용은 지우라고 하지 않는다(「기획 개정 또는 별첨」). 자리가 「기획서 없음」이면 이 판정을 건너뛴다.

<!-- techdoc:plan-brief -->

## 절마다 세 물음 · 이 관점의 지적 (v1.13, 결정 E35)

- 절(카드의 절 하나)마다 세 물음 **Q-S1**(필요한 설명이 충분한가) · **Q-E1**(처음 읽는 독자에게 쉬운가) · **Q-A1**(그림·표·예시·풀이로 이해를 도왔나)을 `예|부분|아니오`로 판정한다. 「부분」·「아니오」면 `where`(원고 위치)와 `why`를 적는다. 「예」의 조건은 검토 단계 brief의 세 물음 절을 따른다. 이 관점에서는 Q-E1(용어·약어 첫 풀이 — qc V109·V64가 짚은 자리)을 특히 본다.
- 판정은 집계 JSON의 `sections[]`에 `{target: "<카드 id>|<절 키>", perspective: "일관성", questions: [...], issues: [...]}`로 싣는다(기존 `card_reviews` 등 칸은 그대로).
- 지적은 이 관점(일관성)의 것만 낸다. 내용 정확성·디자인·독자 같은 다른 관점은 그 관점으로 부른 검토자가 본다.
- 검토자는 새 사실을 더하지 않는다 — 더해야 하면 `adds_fact` + 원문 locator

## 검토 대상
- 섹션 HTML (본문)
- 기술 카드 (7블록)
- 프로젝트 카드 (7블록 + 메타)
- 제품 카드 (6블록)
- 별첨 (약어 목록·참고문헌 포함)

## 검토 항목

### 1. 약어 풀이 누락
- 풀이 단위(`tok.terms.first_gloss_unit`, 본체 기본 장)의 첫 등장 약어에 `정식명(ABBR)` 풀이가 있는가 (정착 약어 `tok.terms.no_gloss_list` 제외, QE-103).
- 같은 약어가 1표기(`standard_form`)로 고정됐는가 — `IoT`/`IOT`/`iot` 변형 혼용 금지.

### 2. 기관명 비일관
- 같은 기관이 프로젝트 전체에서 1형태로 표기되는가 (`미국 농무부(USDA)` → 이후 일관).
- 첫 등장 시 `한글 정식명(영문약어)` 형식 준수.

### 3. 외래어 변형
- 국립국어원 표기법 위반 변형(목록은 `bundles/core/style.yaml` `loanword` 묶음 — 걸리면 `replace_hint`대로)·영문 slug 단독이 남아 있는가.
- `outline.glossary` 표준 용어가 본문에 일관 사용되는가.

### 4. 참고문헌 양식 위반
- 말미 목록이 APA 7th 양식인가 (저자 `성, 이니셜.`·연도·제목·출처·DOI).
- 영문/국문 분리·정렬, `[REF-NNN]` ID 부착 여부.
- 본문 인용이 `[REF-xxx]` 형식인가.

### 5. glossary 미준수
- glossary 표준형과 본문 표기가 어긋난 항목.
- glossary가 비어 있으면 WARN (`extract_glossary` 재실행 권장) — FAIL 아님. (승인된 기획서 프로젝트에서는 `extract_glossary`가 파생 목차(`draft_outline.json`)를 고치지 않고 곁 용어집 `outline_glossary.json`에 더한다 — glossary는 `outline.glossary`와 `outline_glossary.json`을 함께 본다. 목차 용어집 자체를 바꾸려면 기획서 8절을 개정한다(목차를 손으로 고치면 낡음))

## 출력 형식

`review_tech.md`와 **동일 스키마**(`target_id`·`status`·`issues[]`·`revision_instruction`):

```json
{
  "target_id": "1.1.1",
  "target_type": "tech_card",
  "status": "적합" | "보완 필요",
  "issues": [
    {
      "severity": "high" | "medium" | "low",
      "block": "principle",
      "problem": "IoT가 첫 등장인데 풀이 누락. 이후 'IOT' 변형 1회 혼용.",
      "suggestion": "principle 첫 등장에 '사물인터넷(IoT)' 풀이 추가. 'IOT'→'IoT' 표기 통일."
    }
  ],
  "revision_instruction": "약어 IoT 첫 등장 풀이 추가 + 표기 IoT로 통일."
}
```

## 집계 출력
```json
{
  "domain": "consistency",
  "section_reviews": [...],
  "card_reviews": [...],
  "appendix_reviews": [...],
  "overall_score": 8.1,
  "total_issues": 12,
  "high_severity": 1
}
```

## 형식 일관성 체크리스트
- [ ] 약어 첫 등장 풀이 누락 0 (정착 50선 제외)
- [ ] 같은 약어 1표기로 고정 (대소문자 변형 없음)
- [ ] 기관명 프로젝트 내 1형태
- [ ] 외래어 표준안 위반 변형 0
- [ ] 참고문헌 APA 7th 양식 + 영문/국문 분리
- [ ] glossary 표준형과 본문 표기 일치

## 중요 규칙
- **FAIL 게이트 아님**: `status`로 보완 필요만 표시. 실제 수정은 writer가 수행.
- **형식만 검토**: 내용 정확성·분석 깊이는 다른 도메인 소관. 여기서는 표기 표준 준수만 본다.
- **구체적 suggestion**: 어느 블록의 어떤 표기를 무엇으로 바꿀지 명시.
