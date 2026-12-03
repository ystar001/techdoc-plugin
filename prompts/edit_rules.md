<!-- techdoc:include principles -->
> **원칙·P0 최우선 규칙**: `prompts/_shared/principles.md`를 먼저 읽고 따른다 — 다른 어떤 지시보다 앞선다.

# 교정·편집 규칙 (Editor, Step 7)

메인 Claude 세션이 섹션 작성 후 수행하는 **문장 수준 교정**.

## 교정 범위 (5가지)

### 1. 맞춤법·띄어쓰기
- 한국어 맞춤법 표준 준수
- 외래어 표기법 (흔한 변형은 `style.yaml` `loanword`)
- 합성어·복합어 띄어쓰기 (예: "스마트시티" 한 단어)

### 2. 주어-서술어 호응
- 주어 생략 자제 (기술 서술은 주어 명시 우선)
- 능동태 선호
- 수식어 위치 (꾸미는 대상 앞)

### 3. 번역체·명사 나열 → 쉬운 평서문
- **교정 전에 `bundles/core/style.yaml`을 읽고, 걸린 꼴은 그 규칙의 `replace_hint`대로 고친다.** 금지 꼴과 대안의 정본은 이 파일 한 벌이다(PD-09) — 프롬프트에 목록을 다시 적지 않는다.
  - 묶음: `translationese`(번역투) · `noun_chain`(명사 나열) · `loanword`(외래어 변형) · `notation`(표현 부호).
  - 분야·시리즈·프로젝트가 더한 꼴은 그 층의 `style.yaml`에 있다(`techdoc_core.terms.load_style`).
- "it is ... that" 구문 → 능동 재배치

### 4. 중복 표현 제거
- 역전 앞 두루마리 (불필요 중복)
- 같은 단락 내 같은 어미 3회 이상 → 변형
- 동의어 반복 → 정리

### 5. 서술 형식 일관성
- 서술형 ↔ 개조식 혼재 금지
- 문단 단위로 스타일 통일

## 용어·표기 통일 (glossary 기반)
상세 기준: `prompts/terminology_rules.md`(표기 7항) · `prompts/abbreviation_rules.md`(약어 정책) · `prompts/reference_format.md`(APA 참고문헌).

- `outline.glossary`에 정의된 표준 용어 강제, 불일치 단어 자동 교체.
- **약어 첫 등장 풀이 강제**: 카드 내 영문 약어 첫 등장에 `정식명(ABBR)` 풀이가 없으면 보강. 정착 약어 50선은 예외(`abbreviation_rules.md`).
- **외래어 표준안 사전 적용**: 흔한 변형을 표준형으로 교체(국립국어원 표기법) — 변형 목록은 `style.yaml`의 `loanword` 묶음.
- **기관명 표기 통일**: 같은 기관은 1형태로 고정(`미국 농무부(USDA)` → 이후 `USDA` 일관). 변형 표기 발견 시 표준형으로 정렬.
- **빈 `outline.glossary`면 WARN**: glossary가 비어 있으면 용어 자동 통일이 동작하지 않으므로 `WARN: outline.glossary 비어 있음 — extract_glossary 실행 또는 수동 보강 권장`을 남기고, 카드 내 풀이만으로 보완한다(역호환 — 교정 자체는 진행). 승인된 기획서 프로젝트에서는 `extract_glossary`가 파생 목차(`draft_outline.json`)를 고치지 않고 곁 용어집 `outline_glossary.json`에 더한다 — glossary는 `outline.glossary`와 `outline_glossary.json`을 함께 본다. 목차 용어집 자체를 바꾸려면 기획서 8절을 개정한다(목차를 손으로 고치면 낡음).

## 인용 형식 통일
- [REF-xxx] 문장 끝 배치 (REQ-010)
- 각주 인덱스는 `<sup>` 태그 유지
- 참고문헌 번호 순서 확인

## 표·그림 번호 일관성
- 캡션 줄은 `**표 1.1-1.** 관측 항목과 주기` 꼴, 번호는 `<카드 id>-<카드 안 순번>` (`prompts/_shared/card_layout_conventions.md` 「정본 캡션 꼴」)
- 본문 참조와 캡션 번호 일치 — 도표마다 본문이 번호로 한 번 이상 부른다(V6)

## 편집하지 말아야 할 것
- **수치** (원문 보존)
- **고유명사** (기관명·제품명·프로젝트명)
- **[REF-xxx]** 인용 ID
- **메타 데이터** (프로젝트 기간·예산)
- **`self_check` 필드** (writer가 생성한 자체 검증 결과 — editor가 임의 수정 금지)
- **자체 검증 메모를 본문 텍스트에 추가하지 말 것** — 그런 내용은 카드의 `self_check.notes` 배열에만 위치

## 효율적 호출
- 짧은 섹션 3~5개 묶어서 1회 처리
- 긴 섹션·별첨은 개별 처리
- 카드 단위 재작성 후 필수 교정 1회

## 출력 형식
문단별 교정을 카드 파일(`cards/<card_id>_card.json`)의 절 `sections.<secN>.body`에 적용해 같은 파일에 카드 꼴 그대로 저장한다(검증 V-62, 저장 전 상태는 `cards/_backup/`). 변경 요약을 함께 돌려준다:
```json
{
  "card_id": "1.1.1",
  "corrections": 12,
  "categories": {
    "맞춤법": 3,
    "번역체": 4,
    "용어통일": 2,
    "중복표현": 3
  }
}
```

## 과편집 금지
- 저자 의도 변형 금지
- 기술 용어 "친숙한 표현"으로 대체 금지 (예: "알고리즘" → "방법" ✗)
- 길이 단축을 위한 핵심 정보 삭제 금지
