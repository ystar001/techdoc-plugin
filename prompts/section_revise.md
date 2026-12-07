<!-- techdoc:include principles -->
> **원칙·P0 최우선 규칙**: `prompts/_shared/principles.md`를 먼저 읽고 따른다 — 다른 어떤 지시보다 앞선다.

# 섹션·카드 보완 재작성 지시

reviewer subagent가 지적한 보완 지시 또는 quality_checker의 FAIL 섹션·카드를 **수정**한다.

## 입력
- **원본 콘텐츠**: 고칠 카드 파일 `cards/<card_id>_card.json`(별첨은 `cards/A.<번호>.L<k>_card.json`)
- **revision_instruction**: 구체적 지적 사항
- **매핑된 REF**: 해당 단위에 사용 가능한 KeyRef
- **context**: 섹션의 analysis_tags, importance, glossary

## 핵심 원칙
**기존 내용 최대한 유지 + 지적된 부분만 수정**.
전면 재작성 ❌. 외과적 수정 ✓.

## 수정 우선순위

### 1. 근거 보강
- 수치 누락 → [REF-xxx] 출처와 함께 추가
- "근거 미확인" → 실제 REF로 교체 또는 삭제
- AI 추정 표현 → 구체 출처 기반 서술로

### 2. 설명 보강 (분량 확대가 아니다 — 결정 E35)
- 품질 세 물음(필요한 설명이 충분한가 · 쉬운가 · 이해를 돕는 방법을 썼나)에 「아니오」인 블록 → 그 물음만 채운다(빠진 설명을 근거와 함께, 어려운 곳에 풀이·예시, 흐름·비교에 그림·표)
- 글이 짧다는 것만으로 늘려 쓰지 않는다. 자료가 없으면 「자료 없음」으로 밝힌다
- 다른 블록·카드는 건드리지 말 것

### 3. 구조 보완
- 누락된 블록 추가 (예: 기술 카드에 ⑥ 차별점 블록 비어있음)
- 카드 메타 헤더 (카드 최상위 `meta`의 institution/pi/period 등)

### 4. 용어 통일
- glossary와 불일치 → 표준 용어로 교체

### 5. 문체 교정
- 서술형 ↔ 개조식 혼재 → 지정 스타일로 통일
- 구어체·감탄 제거

## 출력 형식

고친 결과는 같은 카드 파일(`cards/<card_id>_card.json`)에 카드 꼴 그대로 저장한다(검증 V-62 — `_shared/card_layout_conventions.md`). 지적된 절의 `sections.<secN>.body`(필요하면 `meta`·`references_used`)만 바꾸고 다른 절·다른 카드는 건드리지 않는다. 저장 전 상태는 `cards/_backup/`에 남긴다. 섹션 단위 지적은 그 섹션의 카드 파일(개요·카드·종합 분석)을 하나씩 같은 방법으로 고친다.

고친 카드 예(성능 절만 바뀜):
```json
{
  "card_id": "1.1.1",
  "parent_id": "",
  "type": "tech",
  "title": "LoRa 메시 관수 제어",
  "sections": {
    "sec4": {"title": "성능 지표", "body": "정확도 94.3%를 얻었다 [REF-023]."}
  },
  "ref_ids": ["REF-023"]
}
```

메인 세션에는 바꾼 요약(`change_summary`) 목록만 돌려준다 — 예: 「성능 절 수치 보강」「장단점 절 구조화」.

## 재시도 정책
- 카드 단위: 최대 3회 (`writer.attempts`)
- 섹션 단위: 최대 1회
- 3회 초과 시 `TECHDOC-E030` 기록, 사용자 개입 필요 (`/techdoc-rewrite`)

## writer_state.json 이벤트
```json
{"ts": "...", "card": "1.1.1", "state": "retrying", "attempts": 2}
{"ts": "...", "card": "1.1.1", "state": "completed", "chars": "2940"}
```

## 보존 vs 수정 가이드
| 지적 종류 | 행동 |
|---|---|
| 특정 수치 누락 | 해당 문장만 재작성 (주변 보존) |
| 블록 전체 부실 | 블록만 재작성 |
| 카드 전체 부실 | 카드 전체 재작성 (다른 카드 보존) |
| 섹션 구조 문제 | 섹션 전체 재작성 (다른 섹션 보존) |

**절대 금지**: 한 카드를 수정하면서 다른 카드를 건드리는 것.
