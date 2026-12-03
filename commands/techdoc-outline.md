---
description: Step 1 - 문서 구조 설계. TOC 파싱 또는 AI 생성. draft_outline.json 저장 후 사용자 검토 대기
allowed-tools: Bash, Read, Write
argument-hint: "<문서 제목> [--toc FILE] [--mode exact|enhance] [--domain tech|market|policy] [--style 서술형|개조식] [-o OUTPUT]"
---
<!-- techdoc:include principles -->
> **원칙·P0 최우선 규칙**: `prompts/_shared/principles.md`를 먼저 읽고 따른다 — 다른 어떤 지시보다 앞선다.
<!-- techdoc:paths -->
> **경로 규약**: `python -m scripts.*`는 플러그인 폴더에서만 돈다 — bash 블록마다 먼저 `cd "${CLAUDE_PLUGIN_ROOT}"`. 사용자 파일 경로는 그 전에 프로젝트 폴더 기준 **절대 경로**로 채운다 — 출력 폴더 기본값은 `$CLAUDE_PROJECT_DIR/output`, 사용자가 준 상대 경로(`-o`·`--doc`·`--input`·`--cards-dir`·`--toc` 등)는 `$CLAUDE_PROJECT_DIR/<경로>`로 바꿔 넘긴다. 상대 경로를 그대로 넘기면 플러그인 폴더 안을 보게 되고, 그 폴더는 플러그인 갱신 때 통째로 바뀐다. `$CLAUDE_PROJECT_DIR`가 비어 있으면(Bash 도구에서 비는 일이 있다) 세션을 연 프로젝트 폴더의 절대 경로를 글자로 채운다 — 플러그인 폴더 안 경로는 `plan_gate`·`deck_storyboard`·`qc`(종료 4)·`render`(종료 2)가 거부한다.

# /techdoc-outline — 문서 구조 설계

`prompts/outline_draft.md` 지시를 따라 3가지 시나리오 중 하나로 문서 구조를 생성합니다.

## 이 명령의 자리 — S0 기획 안의 도구 (결정 E24)

- **기획 중(승인 전)**: TOC 파싱·AI 장 구성으로 만든 구조는 **기획서 6절 「장 구성」 초안**의 재료다. 장마다 맡는 메시지·주장·필요한 근거·시각 계획을 붙여 `plan/기획서.md` 6절로 옮기고 `/techdoc-plan`으로 기획을 마친다. 여기서 만든 `draft_outline.json`은 초안일 뿐 하위 단계를 열지 않는다 — 승인된 최신 기획서가 없으면 `/techdoc-research` 등 막는 명령이 모두 거부한다.
- **승인 뒤**: 목차는 이 명령이 아니라 `python -m scripts.plan_gate outline --doc "$OUTPUT_DIR"`가 승인된 기획서 6절에서 결정적으로 만든다(`draft_outline.json` + 해시 묶음 `plan/derived.json`, 장 id = 섹션 id). 기획서에서 만든 것이 아닌 옛 `draft_outline.json`은 덮어쓰기 전에 `plan/history/`에 보관된다.
- 승인 뒤 이 명령으로 `draft_outline.json`을 다시 쓰거나 손으로 고치면 해시가 달라 **낡음**(`stale`) → 하위 단계 거부. 목차를 바꾸려면 기획서를 개정(`/techdoc-plan --revise`)하고 사용자가 다시 승인한다. 그래서 출력 폴더에 승인된 기획서가 있으면(`python -m scripts.plan_gate status --doc "$OUTPUT_DIR"` 종료 0) 이 명령은 `draft_outline.json`을 쓰지 않고 `plan_gate outline`만 안내한다. 스크립트도 같다 — `parse_toc -o <그 폴더>`는 파생 목차를 덮어쓰지 않고 종료 1, `extract_glossary`는 목차 대신 곁 용어집 `outline_glossary.json`에 더한다.

## 입력 분석

사용자 인자 `$ARGUMENTS`에서 다음을 추출:
- **문서 제목** (필수)
- `--toc FILE` (사용자 TOC 파일, 옵션)
- `--mode exact|enhance` (기본: exact — TOC 그대로 / enhance — AI 보완)
- `--domain tech|market|policy` (옵션)
- `--style 서술형|개조식` (기본: 서술형)
- `-o DIR` (기본: `$CLAUDE_PROJECT_DIR/output`)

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
   cd "${CLAUDE_PLUGIN_ROOT}"
   python -m scripts.select_design --title "제목"
   ```
3. Claude가 10개 섹션 구조 직접 생성 (JSON)
4. 저장: `$OUTPUT_DIR/draft_outline.json`

### Case 2: `--toc` + `--mode enhance` (AI 보완)
1. `parse_toc.py`로 1차 파싱:
   ```bash
   cd "${CLAUDE_PLUGIN_ROOT}"
   python -m scripts.parse_toc --toc "$TOC_FILE" --title "제목" -o "$OUTPUT_DIR"
   ```
2. 결과 JSON 로드
3. Claude가 subtopics 보강·재배열 (섹션 제목 유지)
4. glossary 자동 추출 (반복 용어)
5. 저장: `$OUTPUT_DIR/draft_outline.json`

### Case 3: `--toc` + `--mode exact` (기본, TOC 그대로)
1. `parse_toc.py`로 파싱 후 그대로 사용:
   ```bash
   cd "${CLAUDE_PLUGIN_ROOT}"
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

완료 후 **다음 단계 자동 진행 금지**. 구조 초안은 기획서 6절로 옮겨 기획을 마치고, 사용자가 승인한 뒤에만 조사로 간다:
```
/techdoc-plan "제목"                      # 초안을 기획서 6절로 — 인터뷰·예비 조사·다관점 검토·완전성 검사
/techdoc-plan-approve --doc "$OUTPUT_DIR"  # 사용자가 직접 입력 — 요약·토큰과 그대로 칠 승인 한 줄이 나온다(에이전트는 실행하지 않음)
cd "${CLAUDE_PLUGIN_ROOT}" && python -m scripts.plan_gate outline --doc "$OUTPUT_DIR"   # 승인된 기획서 → draft_outline.json
/techdoc-research --outline "$OUTPUT_DIR/draft_outline.json"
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

다음 단계: 이 구조를 기획서 6절 「장 구성」 초안으로 옮겨 /techdoc-plan → 사용자 승인
  → python -m scripts.plan_gate outline --doc "$OUTPUT_DIR" → /techdoc-research
```
