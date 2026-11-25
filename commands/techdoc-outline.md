---
description: Step 1 - 문서 구조 설계. TOC 파싱 또는 AI 생성. draft_outline.json 저장 후 사용자 검토 대기
allowed-tools: Bash, Read, Write
argument-hint: "<문서 제목> [--toc FILE] [--mode exact|enhance] [--domain tech|market|policy] [--style 서술형|개조식] [-o OUTPUT]"
---
<!-- techdoc:include principles -->
> **원칙·P0 최우선 규칙**: `prompts/_shared/principles.md`를 먼저 읽고 따른다 — 다른 어떤 지시보다 앞선다.

# /techdoc-outline — 문서 구조 설계

`prompts/outline_draft.md` 지시를 따라 3가지 시나리오 중 하나로 문서 구조를 생성합니다.

## 입력 분석

사용자 인자 `$ARGUMENTS`에서 다음을 추출:
- **문서 제목** (필수)
- `--toc FILE` (사용자 TOC 파일, 옵션)
- `--mode exact|enhance` (기본: exact — TOC 그대로 / enhance — AI 보완)
- `--domain tech|market|policy` (옵션)
- `--style 서술형|개조식` (기본: 서술형)
- `-o DIR` (기본: `./output`)

## 브리프 조립 (원칙 주입, F103·요구 R1-1)

<!-- techdoc:brief-assembly -->
목차 설계를 시작하기 전에(서브에이전트에 맡기면 그 브리프로) 원칙을 조립한다.

1. `python -m scripts.check_prompts --project <project_root> --print` — 층을 겹친 원칙(P0 + 분야 낱말)을 얻는다. `<project_root>`는 `techdoc.project.yaml`이 있는 폴더(없으면 출력 폴더 — 본체 원칙만 나온다). 종료 코드가 0이 아니면 멈추고 오류를 보고한다.
2. 지시문 틀 `prompts/briefs/outline.md`의 `{…}` 자리를 채운다(목표·입력·산출·끝 기준·관련 규칙 id).
3. 브리프 = ① 1의 출력 전문(줄이거나 빼지 않음) ② 채운 틀.

## 시나리오 분기

### Case 1: `--toc` 없음 (AI가 구조 생성)
1. `prompts/outline_draft.md` + `prompts/_shared/analysis_tags.md` 로드
2. 문서 유형 자동 판별 (제목 키워드):
   ```bash
   python -m scripts.select_design --title "제목"
   ```
3. Claude가 10개 섹션 구조 직접 생성 (JSON)
4. 저장: `$OUTPUT_DIR/draft_outline.json`

### Case 2: `--toc` + `--mode enhance` (AI 보완)
1. `parse_toc.py`로 1차 파싱:
   ```bash
   python -m scripts.parse_toc --toc "$TOC_FILE" --title "제목" -o "$OUTPUT_DIR"
   ```
2. 결과 JSON 로드
3. Claude가 subtopics 보강·재배열 (섹션 제목 유지)
4. glossary 자동 추출 (반복 용어)
5. 저장: `$OUTPUT_DIR/draft_outline.json`

### Case 3: `--toc` + `--mode exact` (기본, TOC 그대로)
1. `parse_toc.py`로 파싱 후 그대로 사용:
   ```bash
   python -m scripts.parse_toc --toc "$TOC_FILE" --title "제목" -o "$OUTPUT_DIR"
   ```
2. AI 개입 없음

## 분석 태그 자동 부여
`parse_toc.py::assign_analysis_tag()`가 자동 수행하므로 별도 처리 불필요.

## 용어집 (glossary) 추출
Case 1/2에서 Claude가 직접 수행:
- 섹션 제목·subtopics에서 반복 등장 용어
- 영문 약어 + 한국어 풀이 쌍

### 용어 대장 확정 (카드가 생긴 뒤, 선택)
카드가 있는 출력 폴더에서 `python -m scripts.extract_glossary --output "$OUTPUT_DIR" --terms-draft`를 돌리면
`terms_draft.yaml`(`techdoc-terms/1`)이 나온다. 스크립트는 **후보와 증거만** 낸다(약어·굵게/표제 정의 자리·
같은 뜻 후보 쌍 `draft.synonym_candidates` — 괄호 병기·띄어쓰기 변이, 쓰인 횟수·카드). Claude는 이를 읽어
쌍마다 **정본 한 낱말을 고르고** 나머지를 `rejected`에 적어 `terms.yaml`로 옮긴 뒤 `draft` 절을 지운다. 뜻 미확정
항목은 채우거나 버린다. 이 확정은 사람 또는 Claude의 판단이며 스크립트가 자동으로 하지 않는다. 한계: 음역 변이(예: 영문 표기와 한글 표기)는 찾지 못한다 — 상하위 관계로 보이는 쌍에는 `note`가 붙으니 같은 뜻인지 확인한다.

## 사용자 검토 대기

완료 후 **다음 단계 자동 진행 금지**. 사용자가 `draft_outline.json` 검토 후 수동으로:
```
/techdoc-research --outline "$OUTPUT_DIR/draft_outline.json"
# 또는
/techdoc "제목" --outline "$OUTPUT_DIR/draft_outline.json"
```

## 출력 보고

```
[techdoc-outline 완료]
- 시나리오: Case 1 (AI 생성) | Case 2 (보완) | Case 3 (TOC 그대로)
- 섹션: 10개
- 총 subtopics: 42개
- 자동 분석 태그: 개념정의 2, 구조분석 3, 현황분석 1, 비교분석 1, 사례분석 2, 시나리오 1
- glossary: 12개 용어

파일:
  $OUTPUT_DIR/draft_outline.json

다음 단계: draft_outline.json을 검토·수정 후
  /techdoc-research --outline "$OUTPUT_DIR/draft_outline.json"
```
