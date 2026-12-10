# TechDoc Plugin

> **AI 기술보고서 자동 생성 Claude Code 플러그인** — v1.14.0 (기획 우선 · 책·발표자료 · 글 품질 · 편집 검토)
> 레퍼런스 100% 기반 · 카드 중첩식 섹션 · 별첨 논문 수준 심층분석 · LLM Wiki 통합 · Claude Code 네이티브

[![Version](https://img.shields.io/badge/version-1.14.0-green)]()
[![Python](https://img.shields.io/badge/python-3.10%2B-blue)]()
[![License](https://img.shields.io/badge/license-MIT-green)]()
[![Plugin](https://img.shields.io/badge/claude--code-plugin-purple)]()

---

## 목차

- [PART Ⅰ. 개요](#part-ⅰ-개요)
  - [1. TechDoc이란](#1-techdoc이란)
  - [2. 대상 사용자](#2-대상-사용자)
  - [3. 해결하는 문제](#3-해결하는-문제)
  - [4. 설계 원칙](#4-설계-원칙)
  - [5. 빠른 체험 (Quick Start)](#5-빠른-체험-quick-start)
- [PART Ⅱ. 구조·아키텍처](#part-ⅱ-구조아키텍처)
  - [6. 전체 폴더 구조](#6-전체-폴더-구조)
  - [7. 데이터 흐름 (Data Flow)](#7-데이터-흐름-data-flow)
  - [8. 모듈 레이어](#8-모듈-레이어)
  - [9. 카드·별첨 문서 구조](#9-카드별첨-문서-구조)
- [PART Ⅲ. 주요 기능](#part-ⅲ-주요-기능)
  - [10. 9대 핵심 기능](#10-9대-핵심-기능)
  - [11. 카드 중첩식 섹션](#11-카드-중첩식-섹션)
  - [12. 별첨 심층분석](#12-별첨-심층분석)
  - [13. Evidence-First 근거 체계](#13-evidence-first-근거-체계)
  - [14. 기술연구 77% 가중](#14-기술연구-77-가중)
  - [15. 품질 검증 3단계](#15-품질-검증-3단계)
  - [16. LLM Wiki 통합 (D 하이브리드, v1.1.0 신규)](#16-llm-wiki-통합-d-하이브리드-v110-신규)
- [PART Ⅳ. 사용 예시](#part-ⅳ-사용-예시)
  - [17. 시나리오 A — 5분만에 목차 생성](#17-시나리오-a--5분만에-목차-생성)
  - [18. 시나리오 B — 본문 생성 (40~60분)](#18-시나리오-b--본문-생성-4060분)
  - [19. 시나리오 C — 별첨 포함 풀버전 (60~130분)](#19-시나리오-c--별첨-포함-풀버전-60130분)
  - [20. 시나리오 D — Wiki 누적 워크플로 (v1.1.0 신규)](#20-시나리오-d--wiki-누적-워크플로-v110-신규)
  - [21. 자주 하는 작업 패턴 6종](#21-자주-하는-작업-패턴-6종)
  - [22. 핵심 파일 예시](#22-핵심-파일-예시)
- [PART Ⅴ. 명령·옵션 레퍼런스](#part-ⅴ-명령옵션-레퍼런스)
  - [23. 슬래시 명령 전체 (25종)](#23-슬래시-명령-전체-25종)
  - [24. 주요 옵션 상세](#24-주요-옵션-상세)
- [PART Ⅵ. 운영·배포](#part-ⅵ-운영배포)
  - [25. 설치 경로 4종](#25-설치-경로-4종)
  - [26. 자체 업데이트 (v1.1.0 신규)](#26-자체-업데이트-v110-신규)
  - [27. 릴리스·상태](#27-릴리스상태)
  - [28. FAQ·트러블슈팅](#28-faq트러블슈팅)
  - [29. Notion 통합 (v1.2.0 신규)](#29-notion-통합-v120-신규)
  - [30. Autopilot 자율 모드 (v1.3.0 신규)](#30-autopilot-자율-모드-v130-신규)
- [관련 문서](#관련-문서)

---

# PART Ⅰ. 개요

## 1. TechDoc이란

TechDoc은 **AI 기술보고서 자동 생성 + LLM Wiki 누적을 지원하는 Claude Code 플러그인**입니다. 사용자가 Claude와 협업하면서:

- 모든 수치·기관·연구에 **[REF-xxx] 출처 자동 인용**
- 대학·기업 R&D·전문연구기관 레퍼런스 **77% 가중 확보**
- 기술·프로젝트·제품을 **독립 카드**로 구조화
- 핵심 대상은 **별첨 심층분석**(기술 10블록 / 프로젝트 11블록 — 블록마다 물음에 근거와 함께 끝까지 답한다. 분량은 기준이 아니고 기록만, E35)
- 3개 Subagent(researcher·writer·reviewer) **병렬 협업**
- HTML · PDF · DOCX · MD **4종 동시 생성**
- ⭐ **LLM Wiki 누적** (D 하이브리드: 옵시디언·MkDocs·표준 마크다운 호환)
- ⭐ **자체 업데이트** (`/techdoc-update`로 새 버전 자동 갱신)

하도록 설계된 **25종 슬래시 명령 + 3종 Subagent + 35종 프롬프트(+공통 8종·지시문 틀 8종) + 170+ Python 모듈**의 종합 도구입니다. v1.12부터는 **기획서를 먼저 쓰고 사용자가 승인한 뒤에만** 조사·작성·렌더가 진행되고(`/techdoc-plan` → `/techdoc-plan-approve`), 같은 원고로 발표자료(`/techdoc-deck`, 웹 덱·PPTX)를 만듭니다. 수준별 판(일반용·요약본)은 다음 판에서 제공 예정입니다.

## 2. 대상 사용자

| 대상 | 얻는 가치 |
|---|---|
| **기술기획 부서** | 기술동향·R&D 보고서 작성 시간 단축, 참고문헌 자동 정리, 주제별 영속 지식 베이스 |
| **R&D 연구소** | 기술 리뷰 논문·백서·특허 조사 자동화, 누적되는 기술 wiki |
| **컨설팅 수행사** | 클라이언트별 기술 분석 보고서 템플릿화, 도메인 지식 누적 |
| **투자·사업 기획** | 시장·경쟁사·기술 트렌드 통합 보고서, 의사결정 근거 추적 |
| **학술·연구 기관** | 선행 연구 문헌 조사·리뷰 논문 초안 생성, 주제 지식 그래프 |

## 3. 해결하는 문제

기술보고서 작성의 **실질 고질병**에 각각 대응합니다.

| 고질병 | 기존 방식 | TechDoc 해결 |
|---|---|---|
| "이 수치 어디서 나왔지?" **출처 불명 인용** | 에디터 메모 | `[REF-xxx]` 각주 + `KeyRef/` 원문 보관 + 품질 등급 |
| 기술·프로젝트가 **스쳐 지나감** (3~5줄씩 나열) | 한 섹션에 열거 | **카드 중첩식** (기술 7블록·프로젝트 7블록·제품 6블록 독립 카드) |
| 논문 수준 심층 설명이 **본문에 들어가면 가독성 파괴** | 선택·희생 | **별첨 심층분석** (기술 10블록 / 프로젝트 11블록 — 본문 카드보다 깊이 해부, 분량 목표 없음) |
| 해외·학술·기업 R&D **레퍼런스 부족** | 한국 뉴스·정부만 | **77% 가중**: 학술 35% + 기업 R&D 24% + 연구기관 18% |
| 긴 파이프라인 중단 시 **전부 다시 작성** | 처음부터 | 카드 단위 `/techdoc-rewrite` · 별첨 단위 `/techdoc-deepdive` |
| API 키 관리·비용 | `.env` ANTHROPIC_API_KEY 필수 | **Claude Code 세션 네이티브** (API 키 불필요) |
| 팀 공유 복잡 | 각자 pip install | `/plugin install` 한 줄 |
| 특정 카드만 마음에 안 듦 | 전체 재작성 | `/techdoc-rewrite <card-id>` (다른 카드 보존) |
| **보고서 결과가 일회성** | 한 번 만들고 끝 | ⭐ **LLM Wiki 누적** — 같은 주제 vault에 시간이 갈수록 풍부해지는 영속 지식 |
| **수동 plugin 업그레이드** | zip 다운로드·압축 해제 | ⭐ **`/techdoc-update`** 한 줄로 GitHub Releases 최신 자동 갱신 |

## 4. 설계 원칙

TechDoc은 다음 8개 원칙 위에 구현되었습니다.

1. **Evidence-First** — 출처 없는 수치·기관명은 금지. `[REF-xxx]` 인용 없는 구체 서술 불가.
2. **카드 중첩식 구조** — "1 섹션 = N 카드 + 종합분석". 기술·프로젝트·제품을 독립 단위로.
3. **본문 ↔ 별첨 분리** — 본문 카드는 개괄, 별첨은 논문 수준 리뷰. 가독성·깊이 양립.
4. **기술연구 가중** — 학술·기업 R&D·전문연구기관 합계 77% aspirational target.
5. **Subagent 병렬화** — researcher × 3 (섹션 A/B/C 분할), writer × 3 병렬 작성.
6. **카드 단위 체크포인트** — `writer_state.json`으로 카드 단위 resume 지원.
7. **Claude Code 네이티브** — API 키·별도 구독 불필요. Claude Code 세션 자격증명만 사용.
8. **D 하이브리드 출력** ⭐ — Wiki를 표준 마크다운으로 출력해 옵시디언·VS Code·MkDocs·Logseq·Foam·Hugo·Jekyll 등 모두 호환.

## 5. 빠른 체험 (Quick Start)

### A. 3분 안에 설치

```bash
# 1. ZIP 다운로드
# https://github.com/ystar001/techdoc-plugin/releases/tag/v1.14.0

# 2. 압축 해제
unzip techdoc-plugin-v1.14.0.zip -d ~/.claude/plugins/techdoc-plugin

# 3. Python 의존성
cd ~/.claude/plugins/techdoc-plugin && pip install -e ".[pdf,docx,deck]"
playwright install chromium

# 4. Claude Code 등록
/plugin marketplace add ~/.claude/plugins/techdoc-plugin
/plugin install techdoc-plugin@techdoc-marketplace
/reload-plugins
/techdoc-doctor                       # 22개 항목 — FAIL 0이면 설치 완료(WARN은 쓸 때만 필요한 기능)
```

### B. 기획서 쓰고 승인하기 (v1.12부터 첫 단계)

```
/techdoc-plan "5G 네트워크 기술 동향 보고서" -o ./output   # 인터뷰 → 기획서 초안 → 다관점 검토 → 승인 안내에서 멈춤
/techdoc-plan-approve --doc "<출력 폴더 절대 경로>"          # 사용자가 직접 — 멈춤 안내의 「다음:」 줄 그대로. 요약·승인 토큰과 그대로 칠 한 줄이 나온다
/techdoc-plan-approve 1a2b3c4d --doc "<출력 폴더 절대 경로>" # 위에서 나온 그 줄을 그대로 입력해 승인
```

→ 승인되면 `plan_gate outline`이 기획서 6절에서 `output/draft_outline.json`을 만든다. 승인 전에는 조사·작성·렌더가 시작되지 않는다. 환경만 먼저 보려면 `/techdoc-demo`(동봉 승인 fixture로 3분 안에 렌더).

### C. 60~130분 안에 풀버전 보고서 + Wiki 누적

```
/techdoc "AI 반도체 기술보고서" \
  --toc ./toc.txt \
  --domain tech \
  --style 서술형 \
  --deep-dive-auto 5 \
  --export-wiki ~/Obsidian/AI반도체
```

→ 기획 승인(Phase 2)에서 한 번 멈춘 뒤 본문 + 별첨 5개 + 기획서 3절에 적은 형식(HTML/PDF/DOCX/MD·웹북) + **vault에 wiki 누적** (Tech·Projects·Products·Sources·Concepts·Reports 카테고리별 페이지).

전체 설치 경로 4종은 [25절](#25-설치-경로-4종) 참조.

---

# PART Ⅱ. 구조·아키텍처

## 6. 전체 폴더 구조

```
techdoc-plugin/                                  # 플러그인 루트 (v1.1.0)
│
├── .claude-plugin/                              # 플러그인 매니페스트
│   ├── plugin.json                              # 이름·버전·설명
│   └── marketplace.json                         # 자체 마켓플레이스
│
├── commands/                                    # 25종 슬래시 명령
│   ├── techdoc.md            techdoc-outline.md
│   ├── techdoc-research.md   techdoc-write.md
│   ├── techdoc-review.md     techdoc-render.md
│   ├── techdoc-resume.md     techdoc-rewrite.md
│   ├── techdoc-deepdive.md   techdoc-doctor.md
│   ├── techdoc-plan.md       techdoc-plan-approve.md   # v1.12 S0 기획·승인(승인은 사용자 전용, 결정 E24)
│   ├── techdoc-deck.md       techdoc-deck-approve.md   # v1.12-h5 발표자료·콘티 승인(승인은 사용자 전용, 결정 E23·E25)
│   ├── techdoc-enrich.md                                 # ⭐ v1.9.x (서식 소급 개선, F25)
│   ├── techdoc-qc.md                                 # v1.11.0 품질 게이트 113종 (F85·F86·F75·F82·F71, v1.13 PLG-brief·근거 대조 V107·V108·용어 첫 풀이 V109·한계 항 V110, v1.14 편집 검토 PLG-edit)
│   ├── techdoc-demo.md       techdoc-update.md          # ⭐ v1.1.0
│   ├── techdoc-new.md                                   # v1.12.1 새 프로젝트 만들기(폴더·CLAUDE.md·설정·기획서 틀)
│   ├── techdoc-export-wiki.md                           # ⭐ v1.1.0
│   ├── techdoc-export-notion.md                         # ⭐ v1.2.0
│   ├── techdoc-autopilot.md                             # ⭐ v1.3.0
│   ├── techdoc-autopilot-status.md                      # ⭐ v1.3.0
│   ├── techdoc-autopilot-stop.md                        # ⭐ v1.3.0
│   └── techdoc-autopilot-resume.md                      # ⭐ v1.3.0
│
├── agents/                                      # 3종 Subagent
│   ├── techdoc-researcher.md                    # 5+6라운드 조사
│   ├── techdoc-writer.md                        # 카드·별첨 작성
│   └── techdoc-reviewer.md                      # 도메인 검토
│
├── prompts/                                     # 35종 프롬프트(+공통 8종·지시문 틀 8종)
│   ├── _shared/                                 # 공통 (8종, principles.md(원칙·P0)·data_boundary.md 포함)
│   ├── briefs/                                  # v1.12 단계별 지시문 틀 8종(plan·outline·research·write·review·render·deck·edition — edition은 다음 판의 수준별 판용, F103)
│   ├── tech_card.md  project_card.md  product_card.md
│   ├── plan_interview.md  plan_draft.md  plan_review.md  research_prelim.md   # v1.12 기획(인터뷰·초안·다관점 검토·예비 조사, 결정 E24)
│   ├── appendix_tech.md  appendix_project.md
│   ├── research_sites.md  research_queries.md
│   ├── webbook_cover.md                         # v1.12 웹북 책 표지 설계
│   ├── review_tech.md  review_market.md  review_policy.md  review_consistency.md
│   ├── review_prose.md                          # v1.14 편집 검토(독자 눈 다섯 결함 — 도표 옮김·용어·제작 낱말·여러 낱말·요약 조건)
│   ├── design_review.md                         # v1.12 디자인 전문가 검토(표지·쪽·슬라이드·판별·덱 다섯 물음, 요구 R4·결정 E25)
│   ├── deck_storyboard.md  deck_spec.md         # v1.12-h5 덱 콘티(기획서 덱 흐름·쓰임새 입력)·설계 YAML 지시문 (E23·E25)
│   └── ... (기타 프롬프트)
│
├── scripts/                                     # Python 유틸
│   ├── parse_toc.py       select_design.py
│   ├── build_reflist.py   merge_research.py
│   ├── dedupe_keyref.py   verify_cards.py            # v1.10.2 (F63·F72·F101)
│   ├── keyref_tidy.py                            # v1.12 긴 KeyRef 발췌를 본문 「## 발췌」 절로 — 자르지 않음 (F106)
│   ├── qc.py   bundle_split.py   check_public_boundary.py   # v1.11.0 (F85)
│   ├── review_rules.py                           # v1.12 관점별 사람 검토 규칙 → reviewer 지시문 자리 (F104 ③) · v1.13 --check-review 절마다 세 물음
│   ├── qc_fix.py                                 # v1.12 본체 교정기 실행 — 기본 dry-run·지적 꼴·멱등 (F105 부분·F104 ④)
│   ├── check_prompts.py                          # v1.12 원칙 include 표지 lint·헌장 블록 동기·층 겹친 원칙 출력 (F103·R1-1) · v1.13 규칙 자리·compile 호출 검사
│   ├── compile_brief.py                          # v1.13 단계 규칙 묶음(brief) compile·전달 영수증 (k11, 설계 G.2~G.6)
│   ├── edit_check.py                             # v1.14 편집 검토 — 후보 추출·판정 확인·회차 백업·고침·보존 대조(칸 단위 되돌림)·상태·남은 지적 보고
│   ├── plan_gate.py                              # v1.12 기획 승인 도장·낡음·개정 영향 보고·단계 게이트·목차 파생 outline·기존 프로젝트 이전 migrate (결정 E24)
│   ├── check_design_literals.py                  # v1.12 렌더러 디자인 값 리터럴 lint (F92)
│   ├── deck_outline.py                           # v1.12 책 IR → 결정적 덱 뼈대 deck_outline.json, 기획서 덱 흐름 실음 (결정 E23-1)
│   ├── deck_build.py                             # v1.12 설계 YAML → PPTX 덱(발표 생성기와 같은 인자, [deck] extra, --report-dir 넘침 예측) (E23-1) · h5 --doc·--formats web,pptx·--theme(기획 게이트·콘티 승인 관문 → 웹 덱·PPTX)
│   ├── deck_storyboard.py                        # v1.12-h5 콘티 승인 관문 — status·check·show(토큰 없음)·show-token·approve(토큰·승인은 사용자 전용 /techdoc-deck-approve 경로만) (결정 E25)
│   ├── deck_render_check.py                      # v1.12-h4 덱 렌더 실측 — PowerPoint COM 넘침(Windows·PowerPoint 있을 때만, 없으면 건너뜀)·웹 덱 넘침·--sheet 모음 이미지 → overflow_report.json (V97)
│   ├── qc_capture.py                             # v1.12-h7 디자인 검토 캡처(R4) — 표지·목차·부 첫 쪽·표/그림 최다·가장 긴 쪽·참고문헌(책 IR)·덱 유형별 첫 장을 결정적으로 골라 PNG·모아 보기·manifest(실측 글자 하한 요약), PDF 펼침면·흑백 확인 PNG
│   ├── deck_shell.py                             # v1.12-h6 발표 스킬 껍데기 진입점 — 래퍼 6종(build_deck·numcheck·render_check·contact_sheet·setup_check·svg2shapes)을 원래 인자 그대로 덱 도구로 (E23-1)
│   ├── install_deck_shell.py                     # v1.12-h6 사용자 발표 스킬 → 껍데기 설치(기본 dry-run·--apply·.bak_<날짜> 백업·--restore <날짜>, 사적 절은 SKILL.local.md로)
│   ├── migrate.py         generate_chart.py
│   ├── check_quality.py   format_gate.py             # v1.11.0부터 qc 측정 코드를 부르는 래퍼(계약 불변)
│   ├── render.py          monitor.py     doctor.py
│   ├── build_release.py
│   ├── new_project.py                                   # v1.12.1 /techdoc-new — 새 프로젝트 폴더(틀 bundles/core/project/)
│   ├── update_plugin.py                                 # ⭐ v1.1.0 (v1.12.1 마켓 위치도 새 판으로, V-89)
│   ├── export_wiki.py                                   # ⭐ v1.1.0
│   ├── autopilot/                                       # v1.3.0 (autopilot_step·preflight가 사용)
│   │   ├── state.py  triggers.py  chunks.py  notify.py  runner.py
│   │   ├── done.py  commands.py                       # v1.14 단계 여덟·산출물 완료 조건 / 단계 명령·반복 지시문
│   │   └── control.py                                   # v1.12.1 stop·status · v1.14 resume — `python -m scripts.autopilot.control`
│   └── wiki/                                            # ⭐ v1.1.0 신규
│       ├── markers.py      frontmatter.py
│       ├── filename.py     conflict.py
│       ├── assets.py       lint.py
│       ├── mkdocs_setup.py  postprocess.py    # postprocess: ⭐ v1.6.0 (F18)
│       └── builders/
│           ├── source.py   entity.py
│           ├── appendix.py concept.py
│           ├── report.py   index.py
│           └── log.py
│
├── bundles/                                     # v1.11.0 규칙·게이트 묶음 (배포 ZIP 포함)
│   ├── core/     gates.yaml · rules/ · dicts/ · quality_questions.yaml  # 품질 물음(E35, v1.13 — 세 물음 + 세부, kinds.regulation) · 본체 게이트 명세 113종 · 본체 규칙 정본 297건(rules/<영역>.yaml, 규칙 기록 꼴 — v1.12-k5부터 손 정본, 옛 생성물 rules.yaml 없앰) · 사전 · v1.12-k6 헌장 17조 rules/charter.yaml(K 8·PR 4·G 5)·참고 rules/guidance.yaml·본체 덱 규칙 rules/DP.yaml·설계 D.5 이름 규칙(영역 파일, v1.13 QC-108 요약의 조건 보존)
│   │             tokens.yaml · tokens_cover.yaml · tokens_legacy.yaml · themes/   # v1.12 디자인 토큰 정본(F92)
│   │             tokens_rules.yaml                        # v1.12-k6 규칙 설정값 토큰(첫 풀이 단위·정착 약어·덱 헤드라인 꼴 — CSS로 나가지 않음)
│   │             tokens_deck.yaml · themes/deck/          # v1.12 덱 토큰(16:9·본문 영역·글자 크기)·웹북과 같은 이름의 덱 테마 4종 (E23-1)
│   │             style.yaml · terms.schema.yaml           # v1.12 문체 금지 목록(번역투·명사 나열, R5)·용어 대장 형식 (D6)
│   │             principles.yaml                          # v1.12 P0 최우선 규칙(반드시 하지 말 것·반드시 할 것, R1-1·F103)
│   │             plan/ (plan_template.md · sections.yaml)  # v1.12 기획서 틀·절 정의 techdoc-plan/1 (결정 E24)
│   │             project/ (CLAUDE.md.tmpl · techdoc.project.yaml.tmpl)  # v1.12.1 /techdoc-new 새 프로젝트 틀
│   │             deck/ (usages.yaml)                      # v1.12 덱 쓰임새 4종 기본 틀 — 안내만, 상한 아님 (결정 E25)
│   │             deck/ (principles.yaml · roles.yaml)     # v1.12 덱 디자인 방법 — 출처 있는 원칙 19개(DP-NN)·장 역할 패턴 15종·의미색 이름·검토 다섯 물음 (결정 E25·요구 R4)
│   │             dicts/deck_plan_words.json               # v1.12 덱 화면 기획 낱말 사전(「기획은 무대 뒤에」, h4 V98이 읽음)
│   └── kinds/    tech_report/ · methodology/  (kind.yaml · pdf_profile.yaml)  # 문서 종류 묶음 — 기본 설정·분량 프로필·책 조판 PDF 쪽 구성
├── shell/message-deck/                          # v1.12-h6 발표 스킬 껍데기 원본(배포 ZIP 포함) — SKILL.md 틀(기획 → 승인 → 콘티 → 콘티 승인) + 얇은 래퍼 6종·_techdoc.py(플러그인 찾기: TECHDOC_PLUGIN_DIR > installPath, 못 찾으면 종료 2)
├── techdoc_core/                                # 데이터 모델·렌더러
│   ├── __init__.py  constants.py  models.py  schemas.py
│   ├── routing_config.py  formal_blocks.py  localize.py   # F21·F32·F29
│   ├── card_id.py  keyref_normalize.py                    # v1.10.2 (F101·F78)
│   ├── terms.py                                         # v1.12 용어 대장·문체 목록 층 로더 (D6, F94 — V93·V94가 읽음)
│   ├── edit/     reader_terms · review_file · inventory · preserve · candidates   # v1.14 편집 검토 — 독자 용어 목록(대장 아래 층)·판정 파일 꼴·도표 목록·보존 대조·판정 후보
│   ├── review_paths.py                                  # v1.14 분야 검토 파일 이름 domain_review_<도메인>.json·revision_log.jsonl(옛 이름도 읽음)
│   ├── principles.py                                    # v1.12 P0 최우선 규칙 층 로더·P0 블록 렌더 (D16, F103·R1-1)
│   ├── rules/    schema · loader · status · exceptions · legacy_view · charter · wording · review_facts · compile  # v1.13 k11 compile — 단계 규칙 묶음(brief)·영수증 · v1.12-k4 규칙 기록 꼴 techdoc-rule/2·층 로더(옛 rules.yaml·principles.yaml 읽기)·계산 집행 상태·예외·오탐 판정·정정 대장 읽기 · v1.12-k5 옛 꼴 보기(규칙 기록 ↔ 옛 규칙 명세 행) · v1.12-k6 헌장·참고 생성 블록·P0 → 새 자리·문구 lint L10~L12·검토 지적 사실 추가 검사 (결정 E28)
│   ├── plan/     model · parse · hashing · gate · migrate · trace   # v1.12 기획서 techdoc-plan/1 모델·결정적 파서·정규화 해시·승인 게이트·기존 프로젝트 이전 골격·사후 대조 V104 (결정 E24)
│   ├── ordering.py                                      # v1.12 장·부 자연 정렬·장 헤딩 (IR·웹북 공용, F83)
│   ├── textnum.py                                       # v1.12-h4 글 속 숫자 찾기·정규화(쉼표·전각·만/억/조) — 덱 수치 대조 V96과 판 사실 보존(i4)이 같은 함수
│   ├── text/     currency · fence · caption · tables      # v1.12 통화 `$` 판별 하나 (F74·F83) · 코드 펜스 길이 (F83) · 캡션 줄·표 끊김 판정(웹북·qc 공용, F71)
│   ├── qc/       config · model · adapters · adapters_plan · card_text · registry · engine · numbering · prose · dicts · math_hangul · recurring   # v1.11 게이트 엔진 (recurring: v1.12 반복 실수 후보 집계 --recurring · adapters_plan: v1.12 기획서 → V101~V104)
│   │   ├── gates/  citation · structure · sentences · captions · notation · leak · repeat · codes · visual_fields · legacy_quality · readability · render_scan · terms · plan · plan_trace · deck · brief · evidence · edit   # 게이트 113종 (edit: v1.14 PLG-edit, deck: v1.12-h4 V96~V98, brief: v1.13 PLG-brief, evidence: v1.13 V107·V108, terms: v1.13 V109, structure: v1.13 V110)
│   │   ├── legacy/ doc_metrics · format_metrics · card_checks · abbr   # check_quality·format_gate·verify_cards 측정 코드(qc와 공유)
│   │   └── fixers/ ledger · terms · abbr_origin · figure_call   # v1.12 본체 교정기 4종(규칙 id·멱등·dry-run 기본, D18)
│   ├── bundles/  schema · loader · review                 # v1.11.0 묶음 명세·층 겹침 로더(본체→문서 종류→프로젝트) · v1.12 검토 관점(D9)
│   ├── design/   tokens                                   # v1.12 디자인 토큰 층 로더 — 렌더러는 값을 여기서만 읽음(F92), 덱 매체 media="deck"
│   │             fonts                                    # v1.12.1 동봉 본문 글꼴(Pretendard 정적 woff2, OFL) 목록·@font-face(인쇄 url()만·웹 local() 뒤 url()) (V-90)
│   ├── deck/     spec · ir · outline                      # v1.12 덱 설계 파일(유형 14종·상한)·덱 IR techdoc-deck/1·책 IR → 덱 뼈대 (E23-1)
│   │             pptx_builder · measure · shapes          # v1.12-h2 PPTX 생성기(덱 IR·덱 토큰, 호환 지문·결정적 zip)·글자 폭 측정·편집 가능한 도판 ([deck])
│   │             legacy_api                               # v1.12-h6 사용자 장 유형 모듈(deck.yaml slide_types) 호환 — 원본 생성기 이름 B를 생성기 인스턴스에 묶음
│   │             html_deck                                # v1.12-h3 웹 프레젠테이션(같은 IR·같은 토큰, 오프라인·키보드 이동·인쇄 한 장 한 쪽·넘침 재기)
│   │             checks                                   # v1.12-h4 덱 검사 — 수치 대조·용량 상한·넘침 보고(overflow_report.json)·화면 글·강조 셈 (V96~V98)
│   │             storyboard                               # v1.12-h5 콘티 묶음 해시·승인 도장·낡음(storyboard_approval.json, 결정 E25)
│   ├── render/   ir                                       # v1.12 중간 표현 IR(book.json·장 md·그림 manifest) — 카드·md 두 경로, 결정론적(D5.1)
│   ├── render/   variant                                  # v1.12 판본 제외 규칙 `techdoc-exclude/1`(카드·절·별첨 글자·문장 패치·배지, F62)
│   ├── render/   pregate · measure                                  # v1.12 렌더 앞 서지 게이트 V68·V8·V13·V45·V92(`render --gate`, F89·F80①)
│   ├── render/   document_ir · raster                     # v1.12-d4 document_final.json → IR(단일파일 기본 경로) · 그림 → PNG(Playwright, DOCX용)
│   ├── render/   docmeta                                  # v1.12 책 PDF·DOCX 문서 정보(지은이·날짜 — 입력에서만, 가짜 날짜 금지, 검증 V-13)
│   ├── renderers/                               # 출력 렌더러
│   │   ├── html_renderer.py  card_renderer.py
│   │   ├── pdf_export.py     docx_export.py     md_export.py
│   │   ├── paragraph.py      section_heading.py  markdown_tree.py
│   │   └── webbook.py        webbook_md2html.py           # 웹북 (F52·F38·F48) — v1.12 IR에서 렌더·상자 5종
│   │       assets/  webbook-reader.css  webbook.js  search.js  mermaid-config.js  # v1.12 읽기 층 CSS(토큰 var만)·쪽 동작·전문 검색·mermaid 공용 설정(웹북·PDF, d3)
│   │       assets/  deck.css  deck.js                     # v1.12-h3 웹 덱 장 격자(토큰 var만, 인쇄 @page)·장 넘김·#/n·노트·전체 보기
│   │       assets/vendor/  mermaid/  mathjax/  MANIFEST.sha256  # v1.12 동봉 mermaid 11.4.1·MathJax 3.2.2(tex-svg-full) + LICENSE
│   │       webbook_cover.py                               # v1.12 책 표지(표지만·내용 맞춤 모티프 8종)
│   │       pdf_book.py   assets/print.css                 # v1.12 책 조판 PDF(웹북 인쇄·책갈피 3단·TwoPageRight·조립 뒤 실측)
│   │       pdf_release.py                              # v1.12-d2 원본·배포본 두 벌(AES-256 권한 암호, 환경 변수)
│   │       docx_ir.py    single_html.py                   # v1.12-d4 IR → 구조 DOCX(표·목록·그림·차례 필드, F84①)·한 파일 HTML(토큰, F92)
│   │       cite.py                                        # v1.12 저자-연도 인용·참고문헌 쪽(APA 7, 렌더 때만 — F89·F80)
│   │       charts.py                                      # v1.12 ```chart JSON → 인라인 SVG 9종(토큰 글꼴·색·하한 글자, 어절 줄바꿈 — F71·F91) + 덱 종류 column·hbar·stacked·stacked_hbar·doughnut(h3)
│   └── design_templates/                        # 5종 디자인
│       ├── _shared/                             # 공통 CSS (cards·appendix)
│       ├── tech_report/      business_plan/
│       ├── policy_report/    research_report/
│       └── education_material/
│
├── tests/                                       # ⭐ v1.1.0 pytest 인프라
│   ├── __init__.py    conftest.py
│   ├── test_update_plugin.py    (32 tests)
│   └── test_export_wiki.py      (53 tests)
│
├── README.md  USAGE.md  INSTALL.md  CHANGELOG.md
├── REQUIREMENTS_TRACEABILITY.md
├── pyproject.toml
└── LICENSE
```

> **테스트 컨벤션 (재사용성):** 프로젝트 특화 검증은 `@pytest.mark.project`로 분리 — 자식 프로젝트는 `pytest -m "not project"`로 코어만 실행(재사용성, F23). 컨벤션: `tests/README.md`.

## 7. 데이터 흐름 (Data Flow)

```
┌────────────────────────────────────────────────────────────┐
│                 사용자 (기술기획·R&D)                       │
│                         │                                   │
│                         ▼                                   │
│            Claude Code + TechDoc Plugin                    │
│                         │                                   │
│    ┌────────────────────┴────────────────────┐             │
│    ▼                                          ▼             │
│ 슬래시 명령 (/techdoc-*)            Python 유틸 (scripts/) │
│    │                                          │             │
│    └──────────────┬───────────────────────────┘             │
│                   ▼                                         │
│       ┌───────────────────────────┐                         │
│       │ 메인 Claude 세션 (오케스트레이터) │                  │
│       │  WebSearch · WebFetch · Read · Bash                 │
│       └──┬──────────┬──────────┬─┘                          │
│          ▼          ▼          ▼                            │
│    ┌──────────┬──────────┬──────────┐                      │
│    │researcher│  writer  │ reviewer │ (격리 컨텍스트 병렬) │
│    │    × 3   │    × 3   │          │                      │
│    └─────┬────┴─────┬────┴──────┬───┘                      │
└──────────┼──────────┼───────────┼──────────────────────────┘
           ▼          ▼           ▼
┌───────────────────────────────────────────────────────────┐
│                      데이터 계층                           │
│                                                            │
│  KeyRef/*.md   ◄──►   reference_list.json                 │
│   (REF 원문·YAML)      (카테고리 분류·비율)               │
│       │                      │                             │
│       ▼                      ▼                             │
│  cards/*_card.json (카드 하나에 파일 하나)                │
│       │                                                    │
│       ▼                                                    │
│  writer_state.json (카드 단위 상태·resume)                │
│       │                                                    │
│       ▼                                                    │
│  보고서_*.{html,pdf,docx,md} (최종 산출물)                │
│       │                                                    │
│       ▼ (--export-wiki 옵션 시)                            │
│  vault/{Sources,Tech,Projects,Products,Concepts,Reports}  │ ⭐ v1.1.0
│  ├── 각 페이지: frontmatter + 본문 + AI 영역 마커          │
│  └── log.md · index.md (자동 갱신)                         │
└───────────────────────────────────────────────────────────┘
```

**핵심 원칙**: KeyRef·reference_list가 **Single Source of Truth**. 문서·별첨·차트·wiki 페이지는 모두 여기서 파생. 작성 산출 꼴은 카드 하나(`cards/<card_id>_card.json`, 검증 V-62) — 병합 없이 검토·qc·렌더(`--cards-dir`)·덱이 그대로 읽는다. `writer_state.json`이 카드·별첨 단위 진행 상태를 실시간 기록(카드가 있으면 `writer_state.json`이 함께 있어도 카드 꼴로 판별). 옛 standard 원고(`document_draft.json`·`document_final.json`)는 새로 쓰지 않고 읽기만 한다 — wiki export는 아직 옛 원고만 받는다(카드 꼴은 웹북).

## 8. 모듈 레이어

Python 구현은 4개 계층으로 구성됩니다.

```
┌─────────────────────────────────────────────────────────┐
│ Layer 4  오케스트레이션                                  │
│   render.py (전체 렌더링 플로)                           │
│   deck_build.py (설계 YAML → PPTX 덱, v1.12-h2 E23)      │
│   build_release.py (배포 ZIP 빌드)                       │
│   update_plugin.py (자체 갱신, v1.1.0)                   │
│   export_wiki.py (wiki 통합, v1.1.0)                     │
│   plan_gate.py (기획 CLI — 승인·목차 파생·이전, v1.12)   │
│   deck_shell.py (발표 스킬 껍데기 진입점, v1.12-h6)      │
│   install_deck_shell.py (껍데기 설치·백업·되돌리기, h6)  │
│   new_project.py (/techdoc-new 새 프로젝트, v1.12.1)     │
├─────────────────────────────────────────────────────────┤
│ Layer 3  품질·진단·마이그레이션                          │
│   check_quality.py (Phase A 23지표)                      │
│   verify_cards.py (카드 분량·종결부, v1.10.2)            │
│   qc.py + techdoc_core.qc (게이트 엔진 113종, v1.11.0~)   │
│   edit_check.py + techdoc_core.edit (편집 검토, v1.14)    │
│   techdoc_core.qc.legacy (check_quality·format_gate·     │
│     verify_cards 측정 공유 — 세 CLI는 래퍼, v1.11.0)     │
│   techdoc_core.terms (용어 대장·문체 목록 로더, v1.12)   │
│   review_rules.py (관점별 사람 검토 규칙, v1.12)         │
│   qc_fix.py + techdoc_core.qc.fixers (본체 교정기, v1.12)│
│   check_prompts.py (원칙 include lint·P0 동기, v1.12)    │
│   techdoc_core.plan.gate (기획 승인·단계 게이트, v1.12)  │
│   deck_render_check.py (덱 렌더 실측, v1.12-h4)          │
│   qc_capture.py (디자인 검토 캡처, v1.12-h7 R4)          │
│   deck_storyboard.py + techdoc_core.deck.storyboard      │
│     (콘티 승인 관문, v1.12-h5 E25)                       │
│   doctor.py (환경 진단 22항목)                           │
│   migrate.py (schema_version 변환)                       │
│   monitor.py (writer_state 실시간 폴링)                  │
├─────────────────────────────────────────────────────────┤
│ Layer 2  데이터 가공                                     │
│   merge_research.py (3 researcher 출력 dedup·병합)       │
│   build_reflist.py (KeyRef → reference_list 분류)        │
│   dedupe_keyref.py (KeyRef 중복 후보·병합, v1.10.2)      │
│   keyref_tidy.py (긴 발췌 → 본문 절, v1.12 F106)         │
│   generate_chart.py (차트 5종)                           │
│   compile_brief.py + techdoc_core.rules.compile          │
│     (단계 규칙 묶음·전달 영수증, v1.13 k11)              │
│   autopilot/{done,commands,control} (단계 여덟·완료      │
│     조건·단계 명령·재개, v1.14)                          │
│   wiki/builders/* (vault 페이지 빌더 7종, v1.1.0)        │
│   techdoc_core.plan.{migrate,trace} (이전·사후 대조, v1.12)│
│   deck_outline.py + techdoc_core.deck.outline (덱 뼈대)  │
│   techdoc_core.deck.checks (덱 수치·용량·넘침, v1.12-h4) │
│   wiki/conflict.py (충돌 감지, v1.1.0)                   │
├─────────────────────────────────────────────────────────┤
│ Layer 1  기반                                            │
│   parse_toc.py · select_design.py                        │
│   techdoc_core (models · schemas · constants · renderers)│
│   techdoc_core.card_id · keyref_normalize (v1.10.2)      │
│   techdoc_core.text.currency (v1.12, 웹북·qc 공용)       │
│   techdoc_core.text.fence · ordering (v1.12, F83)        │
│   techdoc_core.textnum (숫자 정규화, v1.12-h4 V96·i4)    │
│   techdoc_core.principles (P0 층 로더, v1.12 F103)       │
│   techdoc_core.rules (규칙 기록 꼴·층 로더, v1.12-k4)    │
│   techdoc_core.review_paths (검토 파일 이름, v1.14)      │
│   techdoc_core.plan.{model,parse,hashing} (v1.12 E24)    │
│   techdoc_core.bundles + bundles/{core,kinds} (v1.11.0)  │
│   techdoc_core.design (토큰 층 로더, v1.12 F92)          │
│   techdoc_core.deck.{spec,ir} (덱 설계·덱 IR, v1.12 E23) │
│   techdoc_core.deck.{pptx_builder,measure,shapes} (PPTX, [deck]) │
│   techdoc_core.deck.legacy_api (slide_types 호환, h6)    │
│   techdoc_core.deck.html_deck (웹 덱, v1.12-h3 E23)      │
│   techdoc_core.render (중간 표현 IR, v1.12 D5.1)         │
│   wiki/markers.py · frontmatter.py · filename.py · assets.py · lint.py · mkdocs_setup.py (v1.1.0) │
└─────────────────────────────────────────────────────────┘
```

**의존 규칙**: 상위 계층만 하위 계층을 import. 동일 계층 간 의존 최소화.

## 9. 카드·별첨 문서 구조

TechDoc의 핵심 혁신 — 섹션은 **카드의 집합**이고, 핵심 카드는 **별첨**에서 심층 분석.

> **분량은 품질 기준이 아니다(결정 E35, v1.13)** — 아래 「분량」은 옛 안내값으로 **측정 기준일 뿐 작성 목표가 아니다**. writer는 글자 수 목표 없이 절·블록마다 **품질 세 물음**(필요한 설명이 충분한가 · 쉬운가 · 이해를 돕는 방법(그림·표·예시·풀이)을 썼나 — 정본 `bundles/core/quality_questions.yaml`)으로 쓰고 점검한다. 짧다고 늘려 쓰지 않고, 길면 자르지 않고 별첨으로 옮긴다. qc 분량 게이트는 기록만 한다(§15).

| 레벨 | 요소 | 분량(옛 안내 — 측정만) | 역할 |
|---|---|---|---|
| 섹션 | 개요 문단 | 100~200자 | 다룰 기술·프로젝트 지도 |
| 섹션 | **기술 카드** (7블록) | 1,500~3,500자 | 특정 기술 개괄 |
| 섹션 | **프로젝트 카드** (7블록+메타) | 1,800~4,000자 | 프로젝트 개괄 |
| 섹션 | **제품 카드** (6블록) | 1,000~2,000자 | 상용 제품 개괄 |
| 섹션 | 종합 분석 | 800~1,200자 | 비교·타임라인·차트 |
| **별첨** | **기술 심층분석** (10블록) | 15k~40k자 (15~35p) | 논문 수준 리뷰 |
| **별첨** | **프로젝트 심층분석** (11블록) | 20k~50k자 (20~40p) | 박사논문 수준 |

**섹션 10개 문서 규모** (`--deep-dive-auto 5` 기준) — 분량은 내용이 정한다(E35). 옛 안내 규모(본문 100~150쪽 · 별첨 5개 × 15~35쪽 · 합 185~325쪽)는 측정 비교용 기록으로만 남고 작성 목표가 아니다.

---

# PART Ⅲ. 주요 기능

## 10. 9대 핵심 기능

### 🎯 기능 1 — TOC 파싱 + AI 구조 생성 (`/techdoc-outline`)

사용자 TOC 파일 자동 파싱 (`parse_toc.py`) 또는 AI가 10개 섹션 구조 자동 설계. 3가지 모드:
- **exact**: TOC 그대로 사용
- **enhance**: AI가 subtopics 보강·재배열
- **(TOC 없음)**: 완전 자동 생성

`parse_toc`는 평문 TOC와 **마크다운 표 TOC**(`| ID | 제목 | … | Sizing | … |`)를 자동 판별한다. 표의 Sizing 칼럼(S/M/L/XL)은 `estimated_length`로 매핑되며("제목" 칼럼이 있는 표만 항목 표로 인식해 메타·매핑 표는 제외), 카드 ID는 숫자뿐 아니라 **영숫자 prefix(R·G1·AP·A-1)** 를 지원한다.

### 📚 기능 2 — 5라운드 심층 조사 (`/techdoc-research`)

3개 researcher subagent 병렬 (섹션 범위 A/B/C 분할):

| 라운드 | 목적 | 횟수 |
|---|---|---|
| 1. 광범위 | 주제 지형 파악 | 6회/섹션 |
| 2. 대학 타깃 | arxiv, IEEE, ACM, mit.edu 등 | 5회 |
| 3. 기업 R&D | Google Research, Meta AI, Samsung 등 | 4회 |
| 4. 전문연구기관 | ETRI, KIST, Fraunhofer 등 | 3회 |
| 5. 인용·최신 | cited-by, 2024~2026 | 3회 |
| **합계** | | **21회/섹션** |

### 🎴 기능 3 — 카드 기반 섹션 작성 (`/techdoc-write`)

3개 writer subagent 병렬. 각 섹션을 개요 + 카드 3종 + 종합분석으로 조립. 카드당 자체 검증 (블록·인용·길이).

### 📖 기능 4 — 별첨 심층분석 (`/techdoc-deepdive`)

본문 카드보다 깊이 해부하는 리뷰 논문 수준 작성 — 블록마다 물음에 근거와 함께 끝까지 답하고 품질 세 물음으로 점검한다(분량 목표 없음, E35). 전용 6라운드 추가 조사 (25~30회/별첨).

### 👥 기능 5 — 도메인 전문가 검토 (`/techdoc-review`)

tech · market · policy · **consistency**(표기 일관성 — 약어·기관명·외래어·참고문헌·glossary) · **design**(디자인 전문가 — 표지·쪽·슬라이드·판별, `prompts/design_review.md`, v1.12 요구 R4) 5개 도메인 중 선택. 호출 때 `scripts.review_rules`가 그 관점의 사람 검토 규칙 id·한 줄을 지시문 자리 `<!-- techdoc:review-rules -->`에 넣는다(F104 ③ — 문장·현장 관점은 아직 reviewer 없음, 「검토 관점 없음」으로 보고). reviewer subagent가 카드·별첨 단위로 `revision_instruction` 생성 → writer가 **외과적 수정** (다른 카드 보존). v1.13부터 reviewer는 **절마다 세 물음**(Q-S1 충분한가·Q-E1 쉬운가·Q-A1 이해를 돕는 방법을 썼나)을 예·부분·아니오로 판정해 검토 JSON `sections[]`(`target`·`perspective`·`questions`·`issues`, 기존 칸 유지)에 싣고, 관점 일곱(분야·현장·정책·문장·디자인·일관성·독자) 가운데 부를 때 고른 관점의 지적만 내며 새 사실을 더하지 않는다(더해야 하면 `adds_fact` + 원문 locator). `review_rules --check-review`가 세 물음 셋·「부분」「아니오」의 `where`·관점·사실 추가 규칙을 보고 어기면 종료 1. `/techdoc-outline` 단계에서 `extract_glossary`가 KeyRef·카드에서 약어·용어를 자동 추출해 `outline.glossary`를 채우며(비면 WARN), `check_quality`가 표기 일관성을 측정한다 (v1.4). `extract_glossary --terms-draft`는 카드에서 용어 대장 초안 `terms_draft.yaml`(약어·정의 자리·같은 뜻 후보 쌍 — 후보와 증거만, 확정은 사람·Claude)을 만든다 (v1.12-e2). 모든 agent·명령·지시문은 머리의 include 표지로 `prompts/_shared/principles.md`(v1.12-k6 **헌장**(정의 문단·효력 순서·산출물 헌장 K 8조)·진행 헌장 PR·참고(핵심 규칙 셋·세 물음)·**P0 최우선 규칙**(줄마다 새 자리 규칙 id) — 「반드시 하지 말 것」·「반드시 할 것」, 정본 `bundles/core/principles.yaml`)를 먼저 읽고, reviewer는 P0 어긋남을 「반드시」로 지적한다. 단계별 지시문 틀은 `prompts/briefs/`, 누락 검사는 `python -m scripts.check_prompts` (v1.12-f2-1 — F103·요구 R1-1). v1.13부터 `principles.md`의 P0 블록은 걷히고 그 규칙은 단계마다 `compile_brief`가 만드는 규칙 묶음(brief)으로 전달된다.

### 🔄 기능 6 — 카드 단위 재실행 (`/techdoc-rewrite`)

특정 카드 ID만 재작성. `writer_state.json` 기반. 다른 69개 카드는 그대로.

### 📑 기능 7 — 4종 문서 동시 생성 (`/techdoc-render`)

HTML (마스터) + PDF + DOCX + MD. 카드·별첨·MathJax 수식·Mermaid 다이어그램·matplotlib 차트 자동 포함. MD 출력은 단락 break(`renderers/paragraph`, 키워드+800자 ceiling, F10)·섹션 헤딩은 카드 절 제목 원문, 없을 때만 섹션 키 한글 헤딩(`renderers/section_heading`, F12·F83) 적용. Part 라우팅은 `routing_config`로 외부화(F21, 프로젝트별 config 교체). `--tree`로 config 기반 트리 디렉토리 출력(`renderers/markdown_tree`, F15) — Part/시리즈 + 계층 INDEX, split 카드 병합, 단일 시리즈 INDEX 생략(F17). `--webbook`으로 file:// 다중 페이지 HTML 웹북 출력(`renderers/webbook`+`webbook_md2html`, F52) — 책 표지(`index.html`, 본문·목차·사이드바 없음, `renderers/webbook_cover` v1.12) + 목차(`contents.html`) + Part별 페이지 + assets, 수식 `$…$` 보호(F38)·fenced mermaid `<br/>` 보존(F48). v1.12부터 인용은 렌더 때만 `(지은이, 연도)` 링크로 바꾸고 참고문헌 쪽 `references.html`(쓰인 문헌만, APA 7)을 싣는다(`renderers/cite`, F89·F80 — 원고 `[REF-xxx]`는 그대로).

### 🌐 기능 8 — LLM Wiki 누적 (`/techdoc-export-wiki`) ⭐ v1.1.0

보고서 산출물을 표준 마크다운 wiki로 변환·누적. 같은 주제 vault에 여러 보고서를 누적하면 엔티티 페이지가 시간이 갈수록 풍부해짐 (Karpathy LLM Wiki 비전).

- **D 하이브리드**: 옵시디언·VS Code·Cursor·Logseq·Foam·Dendron·MkDocs Material·Docusaurus·Hugo·Jekyll·GitHub/GitLab 마크다운 뷰어 모두 호환
- **충돌 감지**: 같은 엔티티의 다른 보고서가 다른 수치(연도·기관 등)를 가지면 페이지에 `> ⚠️ **정보 충돌 감지**` callout 자동 추가
- **사용자 메모 보존**: `<!-- techdoc:auto-* -->` 마커 외부의 사용자 메모는 재export에도 절대 손대지 않음
- **MkDocs 옵션** (`--mkdocs`): vault에 mkdocs.yml 자동 생성 → `mkdocs build`로 정적 사이트
- **후처리** ⭐ v1.6.0 (`--enhance`, 기본 on): "학술" 과잉 수식어 정리·메타 표시(`(확장)`) 제거·긴 문단 분리·영문 slug 부분 한국어화·문서 안내 섹션. `[REF]`·수치·고유명사 보존, AI 마커 영역만 적용. `--no-enhance`로 비활성 (F18)
- **LLM 호출 0회** (결정론적 변환)

### 🔧 기능 9 — Plugin 자체 업데이트 (`/techdoc-update`) ⭐ v1.1.0

GitHub Releases에서 최신 zip을 자동 다운로드·교체. 사용자가 매번 zip 다운로드 + 압축 해제 + 재등록할 필요 없음.

```bash
/techdoc-update --check    # 새 버전 체크만
/techdoc-update            # [y/N] 확인 후 자동 적용
```

LLM 호출 0회. 결정론적 흐름. 자세한 사용은 [26절](#26-자체-업데이트-v110-신규).

## 11. 카드 중첩식 섹션

### 기술 카드 7블록

| # | 블록 | 답할 물음 (v1.13 — 글자 목표 대신, E35) | 예시 |
|---|---|---|---|
| 1 | 기술 개요·배경 | 무엇이고, 어떤 문제를 풀려고 나왔나? | 등장 배경·해결 문제 |
| 2 | 작동 원리 | 어떻게 작동하나? 처음 읽는 사람이 단계를 따라갈 수 있나? | 알고리즘·프로토콜 단계별 |
| 3 | 구성 요소 (HW/SW) | 무엇으로 이루어지고 어떻게 맞물리나? | 역할·상호작용 |
| 4 | 성능 지표 | 얼마나 잘하나? 어떤 조건에서 잰 값인가? | 정량 수치 + 맥락 해석 |
| 5 | 기술적 장단점 | 어디서 강하고 약한가? 그 까닭은? | 근거 있는 비교 |
| 6 | 차별점·한계·발전방향 | 다른 기술과 무엇이 다르고 무엇이 아직 안 되나? | 분석적 서술 |
| 7 | 근거·인용 | 위 서술은 어느 자료에 기대나? | [REF-xxx] 3~5건 |

### 프로젝트 카드 7블록 + 메타

메타 헤더: 기관·PI·기간·예산·자금원 5개 필드.

### 제품 카드 6블록 + 메타

메타 헤더: 모델명·제조사·국가 3개 필드.

### 본문 카드 시각 필드 (v1.4)

본문 카드(tech/project/product)는 블록 외에 선택적 `figures`(`{path, caption}` — `generate_chart`로 렌더)·`diagrams`(`{mermaid, caption}`) 필드를 가질 수 있다. 렌더러가 HTML `<figure>`·Mermaid로 출력하며 MD/PDF에도 보존된다 (별첨 전용이던 시각 필드를 본문 카드로 확장). `--tree` md·웹북·IR은 캡션 번호가 처음 나오는 문단 뒤(없으면 카드 끝)에 싣고, `id`에만 있는 번호는 캡션 앞에 붙인다(v1.12, F83).

### 섹션당 카드 수 (기본)

| 유형 | 개수 |
|---|---|
| 기술 카드 | 3~5개 |
| 프로젝트 카드 | 2~3개 |
| 제품 카드 | 1~2개 |
| 종합 분석 | 1개 (매트릭스·타임라인·차트·요약) |

## 12. 별첨 심층분석

별첨도 글자 수 목표가 없다(결정 E35, v1.13) — 본문 카드보다 깊이 해부하되 블록마다 아래 물음에 근거와 함께 끝까지 답하고 품질 세 물음으로 점검한다. 길면 하위 절로 나눈다(자르지 않음). 옛 안내(기술 15k자·프로젝트 20k자 이상)는 측정 비교용으로만 남는다.

### 기술 심층분석 10블록

| # | 블록 | 답할 물음 |
|---|---|---|
| 1 | 기술 개요·연구사 | 어디서 나와 어떻게 자라 왔나? |
| 2 | **수학·물리 원리** (MathJax 수식) | 왜 작동하나? 어떤 가정 위에 서 있나? |
| 3 | **상세 알고리즘** (의사코드 3~5개, Mermaid) | 단계마다 정확히 무엇을 계산하고 주고받나? |
| 4 | 구현 아키텍처 (컴포넌트 다이어그램) | 실제 시스템은 어떤 층과 흐름으로 짜이나? |
| 5 | **성능 벤치마크** (10지표 × 10대상) | 무엇과 견주어 얼마나 다르고, 왜 그런 차이가 나나? |
| 6 | 주요 구현체·오픈소스 | 지금 쓸 수 있는 구현은 무엇이고 서로 어떻게 다른가? |
| 7 | 연구 동향 타임라인 | 결정적 전환점은 언제 무엇이었나? |
| 8 | 한계·미해결 과제 (이론/실용/윤리/경제) | 무엇이 아직 안 되고, 왜 안 되나? |
| 9 | 미래 연구 방향 | 다음에 무엇이 풀릴 수 있고, 무엇이 그것을 앞당기나? |
| 10 | 전문 참고문헌 (**20~30건**) | 더 깊이 읽으려면 무엇을 왜 읽나? |

### 프로젝트 심층분석 11블록

| # | 블록 | 답할 물음 |
|---|---|---|
| 1 | 프로젝트 연대기 | 어떻게 시작해 어떤 전환점을 거쳐 왔나? |
| 2 | 연구 체계 + 조직도 | 누가 어떤 역할과 자금으로 움직였나? |
| 3 | 단계별 기술 접근 (Phase 1/2/3) | 단계마다 무엇을 어떻게 바꿨고, 왜 바꿨나? |
| 4 | **실험 설계 상세** | 다른 사람이 다시 해 볼 수 있을 만큼 조건이 보이나? |
| 5 | 데이터셋·리소스 | 어떤 자료를 모았고, 누가 어떻게 쓸 수 있나? |
| 6 | **핵심 결과 심층** (통계적 유의 수준) | 결과 수치가 무엇을 뜻하고, 얼마나 믿을 만한가? |
| 7 | 파생·후속 연구 | 누가 이어받아 무엇으로 넓혔나? |
| 8 | 경쟁·보완 프로젝트 비교 | 비슷한 프로젝트와 견주어 어디에 서 있나? |
| 9 | 상업화·산업 응용 | 연구 밖에서 무엇이 되었나? |
| 10 | 핵심 연구자 프로필 | 누가 이끌었고, 그 영향력은 어느 정도인가? |
| 11 | 전문 참고문헌 (**25~40건**) | 더 깊이 읽으려면 무엇을 왜 읽나? |

### 자동 선정 로직 (`appendix_selection.md`)

`--deep-dive-auto N`: importance=high 카드 중 **4축 스코어링** 상위 N개:
- `ref_count` (확보된 REF 수)
- `cross_ref_count` (여러 섹션 걸친 중요도)
- `key_metrics_count` (구체 수치 다양성)
- `category_tier` (학술·기업 R&D 우선)

## 13. Evidence-First 근거 체계

### 신뢰도 4등급 자동 부여

| 등급 | 기준 | 인용 가능 여부 |
|---|---|---|
| **확인됨** | 2개 이상 독립 출처 교차 확인 | ✅ |
| **단일출처** | 공신력 있는 1개 출처 | ✅ |
| **미확인** | 출처 이름은 있으나 원본 접근 불가 | ❌ |
| **AI지식** | 검색으로 확인 못 함 | ❌ |

`check_quality.py`가 미확인·AI지식 인용을 자동 탐지해 FAIL.

### KeyRef YAML 구조

```yaml
---
schema_version: "0.2.0"
id: REF-023
category: 학술                # 정부공공|국제기구|학술|기업R&D|전문연구기관|산업시장|뉴스
source: MIT CSAIL
authors: [Park, J., Smith, K.]
year: 2024                    # 모르면 null — 「연도 미상」(v1.13)
venue: IEEE IoT Journal
title: "Low-power LoRa mesh for precision irrigation"
url: https://...
excerpt: "…정확도는 94.3%로 기존 방식(81%)보다 높았다…"   # 원문 문장 그대로 — 독자가 참고문헌에서 되짚는 글
reliability: 확인됨
verified: 원문                # 선택(v1.13) — 원문 > 초록 > 발췌만 > 미확인, 칸 없음 = 미확인
locator: "4절 표 2"           # 선택 — 원문·초록이면 확인 위치
as_of: "2024"                 # 선택 — 값의 기준 시점 YYYY·YYYY-MM
source_kind: 학술             # 선택 — 학술|정부공공|기관보고|산업|보도|협동지도|기타
related_sections: ["1.1", "2.3"]
key_numbers:                  # 값마다 그 값이 든 원문 문장이 excerpt에 있어야 한다(qc V108)
  - "정확도 94.3% (기존 81% 대비 13.3%p 향상)"
technologies:
  - name: "LoRa-Mesh Precision Irrigation"
    importance: high
projects:
  - name: "SMART-IRRI-2024"
    pi: "Dr. Park, Junho"
    period: "2023.01-2025.12"
    budget: "$3.2M"
    importance: high
---

원문 요약 또는 핵심 발췌...
```

**근거 대조 (v1.13)** — 새 칸은 모두 선택이라 칸이 없는 옛 KeyRef도 그대로 읽힌다(`schema_version` 0.2.0 그대로). 새 칸이 없고 연도가 정수인 옛 KeyRef는 `build_reflist`·참고문헌·인용 렌더 결과가 바뀌지 않는다. 연도 미상(「n.d.」·「미상」·`null`) KeyRef는 이제 빠지지 않고 「연도 미상」으로 실린다(전에는 검증 실패로 빠지고 `build_reflist` 종료 2 → 이제 0). 참고문헌은 적힌 칸을 「확인 수준: 원문 · 기준 시점: 2024」 한 줄로 웹북·HTML·DOCX·MD에 같은 문구로 보인다. qc **V107**(경고)은 인용이 붙은 원고 문장·표 줄의 수치가 그 REF 발췌에 없으면 「발췌에 없음(key_numbers에만)」·「근거에 없는 값」으로 짚고(셈한 값은 「(두 값에서 셈함) [REF-xxx].」 표지로 뺀다, 고유명사 후보는 기록만), **V108**(경고)은 key_numbers 값이 발췌에 없는 KeyRef를 짚는다. 검토 사실 추가의 `checked`가 KeyRef `verified`보다 높으면 `review_rules --check-facts`가 「확인 수준 어긋남」으로 막는다 — `verified` 칸이 없는 옛 KeyRef는 이 대조에서 빠진다(경과 기간, 막지 않음).

## 14. 기술연구 77% 가중

### 카테고리 할당 (기술보고서 기준)

| 카테고리 | 목표 비율 | 예시 |
|---|---|---|
| **학술 (대학)** | **35%** | arxiv·IEEE·ACM·Nature·MIT·Stanford·RISS·DBpia |
| **기업 R&D** | **24%** | Google Research·Meta AI·Samsung·LG·특허 |
| **전문연구기관** | **18%** | ETRI·KIST·Fraunhofer·CSIRO·RIKEN·NIST |
| 산업시장 | 7% | Gartner·IDC·MarketsandMarkets |
| 정부공공 | 6% | 정부 통계·공공 데이터 |
| 국제기구 | 5% | FAO·OECD·World Bank·IEA |
| 뉴스 | 5% | 산업 뉴스·일간지 |

**77% = 학술 + 기업 R&D + 전문연구기관 aspirational target**. niche 주제에서는 예외 허용 (FAIL 게이트 아님).

## 15. 품질 검증 3단계

### Phase A: 결정론적 측정 23개 지표 (`check_quality.py`)

| 카테고리 | 지표 수 | 예시 |
|---|---|---|
| 기본 | 12 | 섹션 길이·인용 수·AI추정 비율·h2 여부·용어 일치 |
| 기술연구 | 5 | 대학+수치 패턴·기업+제품 스펙·학술 비율≥35%·R&D≥24% |
| 카드 시스템 | 6 | 섹션당 카드 수·7블록 충족률·최소 길이(기록만)·종합분석 존재 |

**분량은 기록만(결정 E35, v1.13)** — 분량 지표(섹션 길이·카드 최소 길이·self-model 사이즈·`verify_cards` C)는 측정 기준과 견준 「기록」(severity INFO)으로만 싣고 FAIL·WARNING 수·종료 코드·autopilot `quality_fail`에 넣지 않는다. 분량 셈에는 표 칸 글도 든다. qc 분량 게이트 넷(`PLG-CQ-section_length`·`PLG-CQ-undersized_cards`·`PLG-CQ-self_model_length`·`VC-C`)도 기록만 — 결과 행 `records`(확인 목록)에만 실리고, 문서 종류·시리즈·프로젝트 설정이 수준을 올려도 무시하고 표준 오류에 「E35: 분량 게이트 <id>는 기록만 — 설정 값 <값> 무시」 한 줄을 낸다(옛 설정 파일은 그대로 읽힘). 글의 품질은 품질 물음(`bundles/core/quality_questions.yaml` — 본체 세 물음 + 세부 점검, 문서 종류 확장 `kinds.regulation`; 읽기 `techdoc_core.qc.config.load_quality_questions`)으로 본다.

self_model 모드는 추가로 **서식 게이트**(`scripts/format_gate.py`)를 적용한다 — 리스트 비율·인라인 계층번호 `(i)(ii)`·평문 라벨 `(a)(b)`·비-불릿/평탄화 들여쓰기·중복 요약·제어문자(BEL·BS·VT·FF·CR)·mermaid 라벨 미인용·인라인 병렬 열거(첫째/둘째)를 측정하고, 전부 WARNING 기본·`--strict`로 구조 결함(제어문자 포함) FAIL 차단·optional `--baseline`으로 재작성 회귀(REF·수치·분량)를 검사한다. 문서 단위로 캡션(`표·그림 N-M`) 유일성·순번·참조 정합도 점검한다 (findings F27·F28·F30·F37·F39·F40·F41·F42).

### Phase B: Subagent 도메인 검토

3개 도메인 중 선택: `tech` · `market` · `policy`. 카드·별첨 단위 `revision_instruction` 생성.

### 카드 단위 자체 검증 (writer subagent)

각 카드 작성 후:
- [ ] 모든 블록 채움 (tech 7 / project 7 / product 6)
- [ ] [REF-xxx] 인용 최소 5건
- [ ] 품질 세 물음 — 필요한 설명이 충분한가 · 쉬운가 · 이해를 돕는 방법을 썼나 (분량은 기록만, 늘려 쓰지 않음 — E35)
- [ ] AI 추정 표현 < 30%
- [ ] `[근거 미확인]` 잔존 없음

미달 시 해당 카드 재작성 (최대 3회). 3회 초과 시 `TECHDOC-E030` 기록.

## 16. LLM Wiki 통합 (D 하이브리드, v1.1.0 신규)

보고서 산출물을 표준 마크다운 wiki로 변환·누적해 **영속 지식 자산**으로 만듭니다.

### 카테고리별 페이지 구조

| 디렉토리 | 출처 | 단위 |
|---|---|---|
| `Sources/REF-*.md` | reference_list.json + KeyRef/*.md | 참고문헌 1건 |
| `Tech/<name>.md` | document_final.json["tech_cards"][] | 기술 카드 (7블록) |
| `Tech/<name>_appendix.md` | document_final.json["tech_appendices"][] | 기술 별첨 (10블록) |
| `Projects/<name>.md` | project_cards[] (+ meta 평탄화) | 연구·프로젝트 카드 |
| `Projects/<name>_appendix.md` | project_appendices[] | 프로젝트 별첨 (11블록) |
| `Products/<name>.md` | product_cards[] | 제품 카드 (6블록) |
| `Concepts/<term>.md` | outline.glossary | 용어 정의 |
| `Reports/<title>.md` | document_final.json | 보고서 MOC |
| `Assets/figures/<report>/` | figures/*.png | 차트·다이어그램 |
| `index.md`, `log.md` | 자동 생성 | vault 카탈로그·이력 |

### D 하이브리드 호환

본문은 표준 마크다운 `[text](path.md)`, frontmatter만 옵시디언 wiki-style `[[X]]` 유지.

| 도구 | 동작 |
|---|---|
| 옵시디언 | vault 그대로 사용. Dataview 쿼리·그래프뷰·백링크 모두 동작 |
| VS Code / Cursor | 마크다운 그대로. Foam extension 권장 |
| Logseq · Foam · Dendron | vault 그대로 |
| MkDocs Material | `--mkdocs` 옵션으로 mkdocs.yml 자동 생성 → `mkdocs build` |
| Docusaurus · Hugo · Jekyll | docs 디렉토리로 사용 |
| GitHub / GitLab | repo로 push → 자동 마크다운 렌더 |

### 충돌 감지 (자동)

같은 엔티티의 다른 보고서가 핵심 사실(연도·수치·기관)에서 다른 값을 가지면 페이지에 자동 callout 추가:

```markdown
> ⚠️ **정보 충돌 감지**
> **연도**:
> - 기존: 2024
> - 신규: 2025
```

LLM 호출 없이 정규식·휴리스틱 기반.

### 사용자 메모 보존

페이지에 사용자가 직접 추가한 메모는 절대 보존:

```markdown
---
type: tech
name: 점적관개
---

> 사용자가 직접 추가한 메모 (자유 편집 — 보존됨)

<!-- techdoc:auto-start -->
... AI가 관리하는 영역 (재export 시 갱신) ...
<!-- techdoc:auto-end -->

> 또 다른 사용자 메모 (보존됨)
```

---

# PART Ⅳ. 사용 예시

### 시나리오 0 — 기획부터: 기획서 → 사용자 승인 → 보고서 (v1.12, 결정 E24)

**상황**: v1.12부터 모든 문서는 **승인된 기획서**가 있어야 조사·작성·렌더가 열린다. 아래 시나리오 A~D도 이 순서를 먼저 거친다.

```text
/techdoc "사내 문서 검색 시스템 기술보고서" --toc ./toc.txt
   → Phase 2 기획: 인터뷰(모르는 것은 묻는다) · 예비 조사(공개 주제어만) · 기획서 초안
     · 다관점 검토(독자·분야 전문가·편집자·디자이너) · 완전성 검사 V101~V103
   → 승인 안내에서 멈춤 — --auto·a(모두 자동)도 이 멈춤을 건너뛰지 못한다
/techdoc-plan-approve --doc "C:\…\output"            # 사용자가 직접 — 기획서 요약·승인 토큰·그대로 칠 한 줄
/techdoc-plan-approve 1a2b3c4d --doc "C:\…\output" 이대로 진행해 주세요   # 나온 줄 그대로(+ 승인 문구)
/techdoc "사내 문서 검색 시스템 기술보고서" --toc ./toc.txt
   → 0단계 게이트 통과 → 목차 파생(plan_gate outline) → 조사 → 작성 → 검토 → 별첨 → 렌더
/techdoc-qc ./                              # 사후 대조 V104 — 기획 장·계획 시각 수·덱 흐름·판 수준
```

- 기획서 `output/plan/기획서.md`를 손으로 고치면 승인이 낡아(`stale`) 하위 단계가 다시 막힌다 → `/techdoc-plan --revise --why "…"` → 다시 승인.
- **autopilot**: 승인된 기획서가 없으면 시작하지 않는다(`halt_reason: plan_not_approved`). 실행 중 기획서가 바뀌면 7번째 트리거 `plan_stale`로 멈추고, 같은 단계가 3번 판정까지 산출물이 안 나오면 8번째 `stage_failures_exceeded`로 멈춘다.
- **기존 출력 폴더(기획서 없음)**: 내용 단계가 막히고 이전 안내가 나온다 — `python -m scripts.plan_gate migrate --doc ./output` (먼저 「이전하면 승인 전까지 렌더·내보내기도 막힌다 — 되돌리려면 plan/ 삭제」를 알리고 멈춤 → 사용자 확인 뒤 `--yes`. 제목·장·장 메모·조사 현황·기존 형식만 옮긴 골격, 판단 칸은 비움 · 카드·KeyRef 무변경) → `/techdoc-plan --from-existing` → 사용자가 승인.
- **검토·사후 대조**: `/techdoc-review`는 장마다 기획서 발췌(메시지·주장·시각 계획)를 reviewer에게 주고, 메시지가 실제로 말해졌는지는 reviewer가 판정한다(`nature: 답`). 렌더 뒤 qc **V104**(경고)가 기획 장이 결과물에 있는지·장별 계획 시각 수 대비 실제·덱 흐름 대응 장·판 수준을 구조로만 대조하고, 기획 밖 내용은 자르지 않고 「기획 개정 또는 별첨」으로 알린다.
- **3분 점검**: `/techdoc-demo`는 승인된 기획서 fixture를 동봉해 전체 게이트(`plan: approved rev1`)로 렌더한다.

### 시나리오 0-2 — 원고에서 발표자료: 콘티 승인 → 시안 → 덱 (v1.12-h5, 결정 E23·E25)

**상황**: 승인된 기획서에 14절 덱 절(청중·시간·흐름·색의 뜻)이 있고 원고가 렌더돼 있다(`/techdoc-render --ir`).

```text
/techdoc-deck --doc ./output --formats web,pptx
   → ⓪ 기획 게이트 → ① 덱 뼈대(deck_outline) → ② 콘티(storyboard_<장>.md)
   → ②′ 콘티 표 전체를 보이고 멈춤 — 흐름에 없는 메시지·빠진 칸은 막음
/techdoc-deck-approve --doc "C:\…\output"            # 사용자가 직접 — 콘티 표·승인 토큰·그대로 칠 한 줄
/techdoc-deck-approve 5c1e09ad --doc "C:\…\output" 이 콘티대로 진행해 주세요
/techdoc-deck --doc ./output
   → ③ 시안 5~10장(웹 덱·PPTX)을 보이고 멈춤 → 사용자가 테마·밀도 확인
/techdoc-deck --doc ./output --step spec      # ④ 설계 YAML → ⑤ 빌드 → ⑥ qc → ⑦ 디자인·내용 검토
```

- 덱은 원본(전문가용) 원고에서 만든다. 수준별 판(일반용·요약본)과 그 판의 덱은 다음 판에서 제공 예정이다. 콘티를 고치면 승인이 낡아 ④·⑤(`deck_build`)가 거부된다(종료 5) → 다시 `/techdoc-deck-approve`.
- 원고 오류는 덱에서 고치지 않고 `output/render/deck/원고_확인사항.md`에 모은다.
- **전역 발표 스킬을 쓰던 경우(v1.12-h6)** — v1.12를 설치(`/techdoc-update`)한 뒤 플러그인 폴더에서 `python -m scripts.install_deck_shell --skill-dir ~/.claude/skills/message-deck`(dry-run으로 바꿀 파일·백업 이름 확인) → `--apply`(`<파일>.bak_<날짜>` 백업 뒤 껍데기로 교체 — 테마·틀 폴더와 틀에 없는 SKILL.md 절은 `SKILL.local.md`로 남음). 스킬의 `build_deck.py` 등은 원래 인자 그대로 플러그인을 부른다. 되돌리기: `--restore <날짜> --apply`(원래 바이트 그대로).

## 17. 시나리오 A — 5분만에 목차 생성

**상황**: 주제만 있고 목차도 없는 상태. 빠르게 구조 설계.

```
/techdoc-outline "5G 네트워크 기술 동향 보고서"
```

**결과** (30초 내):
- `output/draft_outline.json` (10개 섹션 자동 설계)
- 각 섹션: 제목 + subtopics 3~6개 + analysis_tags

사용자 검토·수정 후 다음 단계 진행.

## 18. 시나리오 B — 본문 생성 (40~60분)

**상황**: TOC 확정. 본문만 빠르게 (별첨 없음).

```bash
/techdoc "스마트시티 기술 보고서" \
  --toc ./my_toc.txt \
  --domain tech \
  --style 서술형 \
  --no-deep-dive
```

**산출물**:
- 본문 섹션 10개 (분량은 내용이 정한다 — 기록만, E35)
- 각 섹션: 기술 카드 3~5 + 프로젝트 카드 2~3 + 제품 카드 1~2 + 종합분석
- REF 85~130건
- HTML + PDF + DOCX + MD

## 19. 시나리오 C — 별첨 포함 풀버전 (60~130분)

**상황**: 완전판. 본문 + 핵심 5개 별첨 심층분석.

```bash
/techdoc "AI 반도체 기술보고서" \
  --toc ./toc.txt \
  --domain tech \
  --deep-dive-auto 5 \
  --depth standard
```

**산출물**:
- 본문 카드 70개 + 별첨 5개 (분량은 내용이 정한다 — 기록만, E35)
- REF 225~280건 (본문 110~130 + 별첨 100~150)
- 시각화 28개 (차트 10 + 별첨 18)

## 20. 시나리오 D — Wiki 누적 워크플로 (v1.1.0 신규)

**상황**: 같은 주제로 여러 보고서를 작성하며 영속 지식 베이스 구축.

```bash
# 첫 보고서 + 같은 vault에 누적
/techdoc "스마트시티 교통 분석" --toc ./toc1.txt --domain tech \
  --export-wiki ~/Obsidian/스마트시티

# 다른 보고서 — 같은 vault에 추가 → 같은 엔티티 페이지에 정보 합쳐짐
/techdoc "스마트팜 로드맵 2030" --toc ./toc2.txt --domain tech \
  --export-wiki ~/Obsidian/스마트시티

# 기존 보고서를 사후 vault로 통합
/techdoc-export-wiki --doc ./output/v1_final \
                     --vault ~/Obsidian/스마트시티 \
                     --create-vault \
                     --mkdocs   # 정적 사이트 옵션
```

**누적 효과**:
- 첫 export: vault에 50개 페이지 생성
- 두 번째 export: 같은 엔티티(예: "점적관개")가 등장하면 그 페이지에 보고서별 섹션 추가 + 충돌 감지
- 시간이 갈수록 vault가 풍부해지는 영속 지식 자산

**MkDocs 정적 사이트 옵션**:
```bash
cd ~/Obsidian/스마트시티
pip install mkdocs-material
mkdocs build
# → ./site/ 정적 HTML 사이트 (GitHub Pages·Netlify·S3 배포 가능)
```

**lint** (vault 점검):
```bash
/techdoc-export-wiki --vault ~/Obsidian/스마트시티 --lint
# → vault/_lint_report.md (충돌 callout 잔존·끊어진 링크 등)
```

## 21. 자주 하는 작업 패턴 6종

### 패턴 1 — "특정 카드만 다시 쓰기"

```
/techdoc-rewrite 1.2.3 --instruction "성능 블록에 벤치마크 10개 추가. IEEE 802.11ax 비교 포함"
```

다른 69개 카드는 그대로. 2~3분 만에 해당 카드만 재작성.

### 패턴 2 — "별첨 추가"

```
# 처음엔 별첨 3개만 생성했는데, 카드 2.1.1 프로젝트도 심층분석 필요
/techdoc-deepdive 2.1.1
```

기존 별첨 3개 유지, A.4로 신규 별첨 추가 (10~15분).

### 패턴 3 — "중단 후 재개"

```
# 네트워크 문제로 /techdoc 중단
/techdoc-resume --from write
```

`writer_state.json` 기반으로 미완료 카드만 재작성.

### 패턴 4 — "기존 자료 활용"

```
/techdoc "차세대 배터리 기술" \
  --toc ./toc.txt \
  --ref file:./KITECH_2024.pdf \
  --ref site:https://www.kbatt.or.kr \
  --ref url:https://arxiv.org/abs/2401.12345
```

- `file:` PDF 텍스트 추출 후 KeyRef 저장
- `site:` 해당 도메인 `site:` 검색 추가
- `url:` 단일 URL 내용 확보

### 패턴 5 — "공공기관 제출용 개조식"

```
/techdoc "지자체 스마트시티 로드맵" \
  --toc ./toc.txt \
  --domain policy \
  --style 개조식 \
  --depth deep
```

- `--domain policy`: 법령·이해관계자·국제 비교
- `--style 개조식`: 명사형 종결·항목 중심 공문서 스타일
- `--depth deep`: 검색 30회/섹션, REF 25~30건

### 패턴 6 — "Plugin 자체 업그레이드" (v1.1.0 신규)

```
# 새 버전 체크
/techdoc-update --check

# 적용 (사용자 [y/N] 확인 후)
/techdoc-update
```

GitHub Releases에서 자동 다운로드·교체. LLM 호출 없이 결정론적.

## 22. 핵심 파일 예시

### `.claude-plugin/plugin.json` — 플러그인 매니페스트

```json
{
  "name": "techdoc-plugin",
  "version": "1.14.0",
  "description": "TechDoc — AI 기술보고서 생성 Cowork Plugin",
  "license": "MIT",
  "commands": "./commands/",
  "agents": "./agents/"
}
```

### `output/writer_state.json` — 카드 단위 상태 (resume의 핵심)

```json
{
  "schema_version": "0.2.0",
  "section_states": {
    "1.1": {
      "overview": { "status": "completed", "chars": 180 },
      "cards": [
        {
          "id": "1.1.1",
          "type": "tech",
          "name": "LoRa-Mesh",
          "importance": "high",
          "status": "completed",
          "chars": 2847,
          "attempts": 1
        }
      ]
    }
  },
  "appendices": [
    { "id": "A.1", "source_card_id": "1.1.1", "status": "completed", "chars": 24512 }
  ]
}
```

### `output/reference_list.json` — REF 집계

```json
{
  "schema_version": "0.2.0",
  "document_type": "기술보고서",
  "total_refs": 87,
  "usable_refs": 82,
  "en_ratio": 0.52,
  "category_coverage": [
    { "category": "학술", "count": 31, "target": 30, "ratio": 0.356 },
    { "category": "기업R&D", "count": 19, "target": 20, "ratio": 0.218 },
    { "category": "전문연구기관", "count": 14, "target": 15, "ratio": 0.161 }
  ]
}
```

### `vault/Tech/<name>.md` — Wiki 페이지 예시 (v1.1.0)

```markdown
---
type: tech
name: 점적관개
name_en: Drip Irrigation
importance: high
source_card_ids: ["1.1.1"]
ref_ids: ["REF-001", "REF-002"]
reports: ["[[Reports/스마트팩토리분석]]"]
appendix: "[[Tech/점적관개_appendix]]"
techdoc_auto: true
---

> 사용자 자유 메모 (보존)

<!-- techdoc:auto-start -->
> ℹ️ **심층분석 별첨**: [점적관개 — 심층분석](점적관개_appendix.md)

## 개요

토양·작물 수분에 따른 정밀 급수 ...

## 작동 원리·알고리즘

...

(7블록 + 별첨 콜아웃)
<!-- techdoc:auto-end -->
```

---

# PART Ⅴ. 명령·옵션 레퍼런스

## 23. 슬래시 명령 전체 (25종)

| 그룹 | 명령 | 핵심 역할 | 소요 |
|---|---|---|---|
| **유틸** | `/techdoc-doctor` | 환경 진단 (22개 항목 — v1.12-h5 덱: python-pptx·Pillow·덱 글꼴, PowerPoint 선택) | 5초 |
| | `/techdoc-demo` | 3분 smoke test — v1.12부터 승인된 기획서 fixture를 동봉해 전체 기획 게이트로 렌더(`plan: approved`) | 3분 |
| | `/techdoc-update` ⭐ | plugin 자체 자동 갱신 | 30초 |
| | `/techdoc-new` (v1.12.1) | 새 프로젝트 만들기 — `<상위 폴더>/<이름>`에 `CLAUDE.md`(상위 공통 규율 참조 줄)·`techdoc.project.yaml`(`--kind`)·`output/plan/기획서.md` 틀을 만들고(있는 폴더는 덮어쓰지 않음, 종료 1) 새 세션에서 칠 `/techdoc-plan` 줄을 알린다. `--dry-run`·`--title` | 즉시 |
| **기획** (v1.12) | `/techdoc-plan` | S0 기획 — 인터뷰(추정 금지)·예비 조사(공개 주제어)·기획서 초안·다관점 검토(독자·분야 전문가·편집자·디자이너·청중)·완전성 검사 V101~V103 → 승인 안내에서 멈춤 (결정 E24) | 10~30분(사용자 답 포함) |
| | `/techdoc-plan-approve` | 기획서 승인 도장 — 사용자가 승인 토큰을 직접 입력할 때만(모델 호출 금지), 성공 뒤 목차 파생 `plan_gate outline` | 즉시 |
| **파이프라인** | `/techdoc-outline` | Step 1 구조 설계 — v1.12부터 S0 기획 안의 도구(장 구성 초안). 승인 뒤 목차는 `python -m scripts.plan_gate outline`이 기획서에서 만든다 | 30초~2분 |
| | `/techdoc-research` | Step 2 조사 (researcher × 3). v1.12-p4부터 이 명령과 아래 막는 명령(write·review·deepdive·rewrite·enrich·resume·render·autopilot·autopilot-resume·export-wiki·export-notion·`/techdoc`)은 첫 단계 `plan_gate check --stage`가 승인된 최신 기획서를 확인하고, 실패면 이유와 다음 명령만 보고하고 멈춘다(끄는 옵션 없음, 결정 E24). 기획서 없는 기존 원고는 렌더·내보내기만 `plan: legacy`로 통과 | 5~8분 |
| | `/techdoc-write` | Step 5 작성 (writer × 3) | 10~15분 |
| | `/techdoc-review` | Step 8 도메인 검토 + 보완 — v1.12부터 장마다 기획서 발췌(`review_rules --plan-brief`)를 지시문 자리에 넣어 메시지 이행을 판정, v1.13부터 절마다 세 물음 판정·관점별 지적·새 사실 금지(`review_rules --check-review`), v1.14 `--domain prose` 편집 검토(회차 2 · `edit_check` 보존 대조) | 5~8분 |
| | `/techdoc-render` | Step 12 4종 출력 | 2~3분 |
| **재실행** | `/techdoc-resume` | 단계 단위 | 가변 |
| | `/techdoc-rewrite` | **카드 단위** ⭐ | 2~3분 |
| | `/techdoc-enrich` | **서식 소급 개선** (내용 보존, F25) ⭐ | 1~2분 |
| 품질 | `/techdoc-qc` | **품질 게이트** — 경로만 받아 게이트 실행(self-model 카드·렌더 트리·standard 산출물 — 프로젝트 루트든 출력 폴더 자신이든, 설정 `paths:`가 없으면 `<루트>/output` → 루트 → 바로 아래 원고 폴더 하나를 찾음, 검증 F3 V-19), 결과마다 규칙 번호·대상 수·판정·집행 수준, 게이트 113종(편집 검토 PLG-edit(v1.14)·근거 대조 V107·V108(v1.13)·용어 첫 풀이 V109·종합 분석 한계 항 V110(v1.13)·단계 규칙 전달 영수증 PLG-brief(v1.13)·가독성·그림 설명 V95·용어 대장 V93·문체 금지 V94·기획서 완전성 V101~V103·기획 이행 대조 V104·덱 V96~V98 포함, `check_quality`·`format_gate`·`verify_cards` 흡수 포함; v1.12.1 — V95는 도표 설명의 안내 틀 문장·값 옮김 문장을 문장마다, V64는 약어 규약 설정이 없는 문서에도 장·카드 첫 등장 괄호 풀이를 범용 규칙(경고)으로, V87은 「각 카드」 꼴 「카드」 낱말·내부 id 제목까지) (v1.11.0) | 수 초~1분 |
| | `/techdoc-deepdive` | **별첨 개별** ⭐ | 10~15분 |
| **Wiki** ⭐ | `/techdoc-export-wiki` | LLM Wiki 변환·누적 | 1~2분 |
| **Notion** ⭐ | `/techdoc-export-notion` (v1.2.0) | TechDoc 보고서 → Notion publish (페이지 계층 + KeyRef DB) | 30초~3분 |
| **Autopilot** ⭐ | `/techdoc-autopilot` (v1.3.0) | 자율 모드 보고서 생성 (walk-away). 단계 여덟(outline·research·write·review·deepdive·edit·quality·render)을 실제 명령으로 내보내고 산출물로 완료 판정(v1.13.0까지는 단계 이름만 돌고 보고서를 만들지 않았음)·같은 단계 3번 실패면 멈춤(`stage_failures_exceeded`)·`--deep-dive-auto N`·`--resume-from-disk` 중반 재개(기존 산출물 스캔). v1.12부터 승인된 기획서 없으면 시작 거부(`plan_not_approved`)·트리거 8종(7번째 `plan_stale`, 8번째 `stage_failures_exceeded`) | 1.5~2.5h |
| | `/techdoc-autopilot-status` | 진행 상태 조회 | 즉시 |
| | `/techdoc-autopilot-stop` | graceful halt 요청 | 즉시 |
| | `/techdoc-autopilot-resume` | halt 후 재개 (`--resume-from-disk` 지원) | 즉시 |
| **발표자료** (v1.12) | `/techdoc-deck` | 한 장 한 메시지 덱 — ⓪ 기획 게이트(기획서 덱 절) → ① 진단 `deck_outline`(원본 책 IR에서) → ② 콘티(LLM) → ②′ 콘티 승인 관문에서 멈춤 → ③ 시안 5~10장 확인에서 멈춤 → ④ 설계 YAML(LLM) → ⑤ `deck_build` 웹·PPTX → ⑥ qc V96~V98·V93~V95 → ⑦ 디자인 검토(다섯 물음)·내용 전문가 검토 (결정 E23·E25) | 가변(사용자 확인 포함) |
| | `/techdoc-deck-approve` | 콘티 승인 도장 — 사용자가 콘티 표를 읽고 승인 토큰을 직접 입력할 때만(모델 호출 금지). 콘티를 고치면 낡음 → 재승인 | 즉시 |
| **통합** | `/techdoc` | 전체 파이프라인 — v1.12부터 Phase 2 = 기획, 승인에서 항상 멈춤(`--auto`·`a` 예외 없음), v1.14부터 별첨 뒤 편집 검토(Phase 6.5, 끄는 플래그 없음) (`--export-wiki` / `--push-notion` 옵션) | 60~130분 |

## 24. 주요 옵션 상세

### 문서 생성 핵심 옵션

| 옵션 | 기본값 | 값 | 효과 |
|---|---|---|---|
| `--toc FILE` | (없음) | 파일 경로 | 사용자 목차 사용 |
| `--mode MODE` | `exact` | `exact` / `enhance` | `exact`: TOC 그대로 / `enhance`: AI 보강 |
| `--outline FILE` | (없음) | `draft_outline.json` | 기존 outline (Step 1 스킵) |
| `--domain DOMAIN` | (없음) | `tech` / `market` / `policy` | 도메인 전문가 검토 |
| `/techdoc-review --domain prose` (v1.14) | `/techdoc`은 늘 돎 | 회차 최대 2 | 편집 검토 — 도표 설명·용어 첫 풀이·제작 낱말·여러 낱말·핵심요약 조건만 고치고 사실·수치·REF는 그대로. 1회차는 모든 카드, 2회차는 1회차에 지적을 넘긴 카드만. 남은 지적은 끝 보고에 모으고 렌더는 막지 않음 |
| `--style STYLE` | `서술형` | `서술형` / `개조식` | 논문/공문서 문체 |
| `-o DIR` | `./output` | 디렉토리 | 출력 위치 |

### 조사 깊이 (소요 시간 ↔ 품질)

| `--depth` | 검색/섹션 | REF/섹션 | 시간 | 권장 |
|---|---|---|---|---|
| `quick` | 11회 | 10~12 | 3~5분 | 초안·빠른 확인 |
| `standard` (기본) | 21회 | 18~22 | 5~8분 | **대부분의 실제 보고서** |
| `deep` | 30회+ | 25~30 | 10~15분 | 연구·학술 문서 |

### 별첨 제어

| 옵션 | 효과 |
|---|---|
| `--deep-dive-auto N` | 자동 N개 선정 (importance=high 중) |
| `--deep-dive "이름1,이름2"` | 이름으로 지정 |
| `--deep-dive-ids "1.1.1,2.3.2"` | 카드 ID로 지정 |
| `--no-deep-dive` | 별첨 완전 생략 (시간 40% 단축) |

### 사용자 참고자료

| 옵션 | 예시 | 효과 |
|---|---|---|
| `--ref file:PATH` | `--ref file:./report.pdf` | PDF 텍스트 추출 (pymupdf) |
| `--ref url:URL` | `--ref url:https://arxiv.org/...` | 단일 URL WebFetch |
| `--ref site:URL` | `--ref site:https://kiast.or.kr` | `site:` 검색 추가 |

### 웹북 테마·품질 게이트 (v1.11.0)

| 명령·옵션 | 기본값 | 값 | 효과 |
|---|---|---|---|
| `/techdoc-render --webbook --theme` | `light` | `light` / `green` / `premium` / `slate` | 웹북 색 팔레트. 옛 이름 `classic`은 `green`의 별칭(v1.11.0부터 기본이 중립 `light`) |
| `/techdoc-render --project` | (없음 — 본체 토큰) | 프로젝트 루트 | `techdoc.project.yaml`의 디자인 토큰 층(문서 종류·분야·시리즈·프로젝트 `design.tokens`)과 `design.theme`을 웹북과 단일파일 HTML 인라인·PDF·DOCX에 겹친다. `--theme`이 없으면 설정 테마, 모르는 테마는 오류, `--tree`·md만이면 경고 (v1.12 — F92 부분 대응) |
| `/techdoc-render --ir` | (없음) | 플래그 + `--cards-dir` 또는 `--from-md` | 중간 표현 IR만 만든다 — `<출력>/render/ir/`에 `book.json`(`techdoc-ir/1`: Part·장·절 트리, 쓰인 REF, 그림 목록, 원천 해시)·`md/<NN>_<장>.md`(원고 표기 `[REF-xxx]` 그대로)·`figs/manifest.json`. 카드와 편집된 md 두 경로가 같은 IR을 내고, 순서는 routing config → 자연 정렬(2 < 10, 로마 숫자 값은 설정 `numbering: roman`일 때만 — 단 기본 라우팅은 로마 숫자 장 `I.1`~`IV.19`(점이 이어진 꼴)를 본문으로 보고 머리 값으로 정렬, 검증 V-07), 정형 블록(F32) 포함, md 장 id 중복은 오류. 같은 입력이면 같은 해시. `--refs`·`--routing-config`·`--project`(개요 제목·앞붙이·로마 번호, 두 경로 공통) 사용 (v1.12 — D5.1) |
| `/techdoc-render --webbook --cover` | (없음 — 낱말로 제안) | JSON·YAML 경로 | 책 표지 설계: 모티프 8종(`blueprint`·`contour`·`network`·`wave`·`orbit`·`lattice`·`circuit`·`strata`)·배치 4종(`classic`·`centered`·`split`·`band`)·팔레트·머리말·한 줄 문구·지은이·그림. `/techdoc-render`가 렌더 전에 `prompts/webbook_cover.md`로 내용에 맞춰 쓴다 (v1.12). **책 PDF 표제지에도 쓰임** — `--pdf`면 표제지에 제목·부제·기관·해·판(설계 `edition` + 「원본」 — `--release`의 배포본 사본에만 「배포본」 표제지를 따로 찍어 끼움, 원본은 인쇄 그대로)·판 번호(`version`)가 실리고, 명령줄 `--subtitle`·`--institutions`·`--edition`·`--doc-version`이 설계 값보다 앞선다. 해는 설계 `date` → 기획 승인 기록, 없는 칸은 비운다 (v1.12.1, 검증 V-09) |
| `/techdoc-render --webbook --exclude-config` | (없음 — `--variant general`은 `formal_section` 카드만 제외) | JSON 경로(`techdoc-exclude/1`) | 판본 제외 규칙: `cards`(카드 통째)·`sections`(`{카드: [절 키]}`)·`appendix_letters_excluded`(별첨 글자)·`text_patches`(`{find, replace, regex?, scope?}` 문장 패치)·`badge`(`{label, color_token}` 표지 판본 배지와 토큰 색). `--variant general`에서만 적용(full은 무시하고 경고), 뺀 카드·절·패치 건수를 표준출력에 보고하고 아무것도 안 빠지면 경고한다. routing config의 `chapters`(`{장 id: 라벨}`)는 트리 폴더·웹북 사이드바·목차·IR `front_matter.chapter_labels`에 장 층 라벨로 쓰인다 (v1.12 — F62) |
| `/techdoc-render --webbook --refs` | 설정 `paths.references` → 입력 폴더·그 위 두 단계의 `reference_list.json` | JSON 경로 | 참고문헌 목록. 있으면 본문 인용 `[REF-xxx]`를 저자-연도 `(지은이, 연도)` 링크로 바꾸고(2명 `&`·`·`, 3명 이상 `et al.`·`외`, 단체 지은이 `institution`, 연도 없음 `n.d.`·`연도 미상`, 같은 지은이·해 `a`·`b`, 범위 `REF-205~208`·목록 `REF-136·144` 펼침) 쓰인 문헌만 참고문헌 쪽 `references.html`(APA 7, 앵커 `#ref-<번호>`, 발췌는 접기)에 싣는다. 독자에게 REF 번호는 보이지 않는다. 원고·IR은 그대로. 설정 `render.citation: ref_number`면 옛 번호 꼴. `--from-md`도 같다 (v1.12 — F89·F80·F83) |
| `/techdoc-render --gate` | `on` | `on`·`off` | 렌더 앞 서지 게이트(V68·V8·V13·V45·V92, v1.12-c2) — 웹북·HTML·PDF·DOCX를 만들기 전에 돈다. 막음 수준 지적이 있으면 렌더하지 않고 종료 1 + 지적 표, 경고는 표만 내고 진행. 수준은 `/techdoc-qc`와 같은 설정을 따르고, 안 쓰인 문헌(V8 고아 REF)은 렌더에 영향이 없어 뺀다. 참고문헌 목록이 없으면 건너뛴다 |
| `/techdoc-render --measure` | 꺼짐 | 플래그 | `--webbook` 뒤 실제 브라우저(Playwright chromium)로 도표·차트 그림의 가장 작은 글자 크기를 화면 400·1280px에서 재어 `<출력>/figure_report.json`(게이트 `PLG-FIG-web_min_text`)에 쓴다. 하한(`web.size.diagram_min`, 11px) 미달은 실패(종료 1)로 보고하고 글자를 줄이거나 지우지 않는다. 브라우저가 없으면 종료 2. 웹북 HTML은 이 옵션과 무관하게 같다 (v1.12-c4, F91 부분 대응) |
| `/techdoc-render --pdf` | 꺼짐 | 플래그 | 웹북(`--cards-dir`·`--from-md`)을 만든 뒤 그 HTML을 IR 순서로 이어 책 조판 PDF를 `<출력>/pdf/<제목>.pdf`로 찍는다(Playwright 2회 인쇄). 판면·글자(본문 10.5pt·표·캡션 9.5pt·주 8.5pt·최소 7pt·A4 거울 여백·글 폭 178mm·양끝 맞춤·어절 줄바꿈)는 토큰, 쪽 구성은 문서 종류 프로필 `bundles/kinds/<kind>/pdf_profile.yaml`(`chapter_start: any|odd`·`recto_level: part|chapter|none`·`dividers`·`volume_max_pages`·`blank_pages`) — 기본 `tech_report`는 빈 쪽·간지 없음, `methodology`는 부·간지 홀수 시작·반표제지(장은 아무 쪽 — 장마다 빈 쪽을 넣지 않음, 장 층까지 홀수로 하려면 `recto_level: chapter`). 분권 쪽 수는 분야·시리즈 층 `pdf_profile.yaml`이 준다(부 경계, 작은 쪽이 30% 미만이면 장 경계 — 글은 자르지 않음). 장 첫 쪽에는 머리글을 찍지 않는다. 후처리(pypdf): 책갈피 3단(부·장·절)·앞붙이 로마 숫자 PageLabels·`TwoPageRight`·제목 메타·문서 정보 지은이·날짜(입력에서만 — `SOURCE_DATE_EPOCH` → 표지 `date` → 기획 승인일(집필 전 승인 시각 — 보고 줄에 밝힘), 없으면 날짜 칸 없음, 표지 날짜는 적힌 정밀도대로 `D:2026`·`D:202611`, 검증 V-13) · 로컬 파일 링크(`<a href>` → 첨부 파일)는 떼고 글만 남기며 알림, 완성 PDF에 `file:`·Launch 링크가 남으면 점검 실패(검증 V-05). 조립 뒤 다시 재어 `pdf_report.json`(본문 pt 최빈값·Type3·제목 메타·책갈피·링크·장 시작 면 위반·빈 쪽 비율·못 그린 도표·그림 실측 배치와 하한 미달·잘린 글자 P01·합성 기울임 P21·Type3 글자의 쪽·글자, 분권이면 권마다)에 쓴다. 종료 코드: 배포 막음(잘린 글·판면보다 넓은 요소·잘린 그림 글·못 그린 도표·두 쪽에 걸친 그림·로컬 파일 링크)이나 실패(그림 하한 미달, Q8-064)면 1, 경고(합성 기울임·Type3·장 시작 면·제목 메타 등)만이면 0, 인쇄 불가 2(검증 V-03). 판면보다 넓은 표는 책 전체를 줄이지 않고 그 표만 90° 돌린 한 쪽에, 돌려도 안 들어가면 그 표만 칸 안 끊기(경고) — 인용은 줄을 바꿀 수 있다(검증 V-01). 기호·단위 글자(㎡·≡·▸ 등)는 토큰 `print.font.symbol` 글꼴로 찍어 Type3를 막는다(검증 V-60). 색은 웹북 테마와 무관하게 중립 `light` (v1.12-d1·d2, F90 — 원본·배포본은 `--release`) |
| `/techdoc-render --pdf-channel` | `chromium` | 브라우저 이름 | `--pdf` 인쇄 브라우저(예: `msedge`). `@page` 여백 상자를 지원하지 않는 판(Chromium 131 미만)이면 다른 길로 가지 않고 실패 (v1.12-d1) |
| `/techdoc-render --allow-small-figures` | 꺼짐 | 플래그 | `--pdf` 그림 실측 배치(F91): 1회차 인쇄에서 그림(mermaid·차트)마다 인쇄된 가장 작은 글자 pt를 재서 흐름(판면 안)에서 하한 `print.size.min`(7pt)을 지키면 흐름, 아니면 한 쪽(세로 판면 전체)·90° 돌림(눕힌 한 쪽) 가운데 지키는 자리(둘 다 되면 바로 선 한 쪽)에 둔다(쪼개지 않음). `print.size.small` 미만 그림은 `figures_below_small` 목록(측정). 어디서도 못 지키면 줄여 맞추지 않고 그대로 찍은 채 `pdf_report.json` `figures_below_min`에 **실패**로 남기고 종료 1 — 이 플래그는 그것만 경고로 낮춘다. 실패 문구는 원고에서 고치는 길(방향 바꾸기·두 그림으로 나누기·글 줄이기)을 알린다. mermaid 설정은 웹북·PDF 공용(`assets/mermaid-config.js` — 간트·시퀀스·파이 등 도표 종류별 키까지), 그림 글자 글꼴은 본문 글꼴 토큰(`font.body`) 그대로이고 다르면 `figure_fonts_off` 지적, 두 쪽에 걸친 그림은 `figures_split` 지적 (v1.12-d3) |
| `/techdoc-render --release` | 꺼짐 | 플래그 | `--pdf` 결과를 `<출력>/원본/`(d1 PDF 그대로)·`<출력>/배포본/`(pypdf AES-256 권한 암호 — 인쇄·고품질 인쇄·접근성 추출만 허용, 편집·글 복사·주석·양식·쪽 조립 막음, 열기 암호 없음) 두 벌로 낸다(분권이면 권마다, 전부 성공해야만 내놓고 이번 빌드 산출물만 쓴다 — 낡은 파일은 쓰지 않고, 이 도구가 이전에 낸 옛 권만 매니페스트 `.techdoc_release.json` 출처 확인으로 치우며 목록은 `release_report.json`의 `removed`에 남긴다. 매니페스트 항목은 폴더 안 순수 `.pdf` 이름일 때만 따르고 아니면 건너뛰고 `skipped_manifest_entries`로 알린다. 이번 산출물과 이름이 정확히 같은 기존 파일은 덮어쓴다(실행 중 백업, 복원 실패 시 백업 위치를 stderr로 알림). 이번 실행이 만든 파일은 대소문자·8.3 짧은 이름 별칭으로 가리켜도 지우지 않는다. `원본/`·`배포본/` 자체가 junction/심볼릭 링크이면 정리는 그 대상 폴더 안에서 일어난다). 폴더 이름은 설정 `render.release_dirs`(`original`·`distribution`). 권한 암호는 **환경 변수 `TECHDOC_PDF_OWNER_PW`(12자 이상)로만** 받고 없으면 빌드 전에 종료 1(값은 어디에도 찍지 않음). 점검 `release_report.json`(쪽·책갈피·링크 같음·권한 표). **원본은 늘 만든다** — PDF 점검의 배포 막음 지적이나 배포본 점검 어긋남이 있으면 배포본만 만들지 않고 종료 1(지적마다 무엇·어디·고칠 길), 경고만이면 두 벌을 만들고 `release_report.json`의 `warnings`(Q8-064 그림 하한 실패는 두 벌을 만들되 종료 1, `failures` 칸에 따로)·`pdf_report`·`qc_report`(없으면 「qc 보고 없음」 경고)에 싣고 종료 0. 막힌 빌드에서 남은 이전 배포본은 지우지 않고 `stale_distribution`으로 알린다(검증 V-03). AES 난수 때문에 배포본 바이트는 실행마다 다르다 (v1.12-d2) |
| `/techdoc-render` 단일파일 기본 경로 (v1.12-d4) | IR 경로 | `-i document_final.json` · `--cards-dir` · `--from-md` 중 하나 + `--formats` (생략하면 승인된 기획서 3절 매체에 맞는 형식 — webbook → 다쪽 웹북 `<출력>/render/webbook/`·html·docx·md(검증 F3 V-18), pdf → pdf·docx·md. 기획서 없는 원고는 `html,pdf,docx,md`. 3절에 없는 형식을 직접 주면 기획 게이트가 막음, v1.12 최종 리뷰. 이 렌더가 만들지 않는 형식(pptx·web_deck)은 까닭을 알리고 건너뜀. 입력 파일·폴더가 없으면 한 줄 안내 + 종료 2, V-17) | 입력을 먼저 IR(`<출력>/render/ir/`)로 만들고 네 형식이 모두 IR을 읽는다(설계 Q6·F93). **HTML** = 혼자 서는 한 파일(웹북 CSS·토큰, 인용 저자-연도 + 같은 파일 끝 참고문헌, 도표·수식은 빌드 때 인라인 SVG, 그림은 data URI — 스크립트·외부 경로 0, 브라우저가 없을 때만 `assets/vendor/` 폴백), **PDF** = IR 웹북(`<출력>/render/webbook/`, webbook 형식도 함께면 테마 웹북을 덮지 않게 `<출력>/render/webbook_print/`)을 인쇄한 책 조판 PDF(책갈피 3단·쪽 표지, `--pdf`와 같은 점검·종료 1, 못 만들면 종료 2 — 「Chromium 131+ 또는 `--legacy`」, 색은 `light` 고정), **DOCX** = IR md 구조 그대로(제목 단계·표 머리 행 반복·병합 칸·중첩 목록·번호 목록 1부터·인용·코드·상자·캡션·그림·수식 그림(대체 글 = LaTeX), Word 차례 필드, 바닥글 쪽 번호(앞붙이 로마·본문 1부터), 저자-연도 인용 → 참고문헌 책갈피 링크 + 참고문헌 절, F84①). IR은 장 md 기준으로 찾은 그림을 `render/ir/figs/`에 품는다. 그림은 차트 SVG·mermaid를 Playwright로 PNG — 못 그리면 버리지 않고 오류 표지 + 원문 코드 + 캡션을 남기고 stderr로 알림. **MD** = IR 장 md 그대로(인용만 독자 표기 평문 + 참고문헌 절). 글꼴·크기·색은 토큰(`--project` 설정 층, 테마는 `--theme` → 설정 `design.theme` → `light`, F92), `design_templates/`는 쓰지 않는다. DOCX·MD는 같은 IR이면 같은 바이트(zip 시각·core properties = 입력에서 온 문서 날짜 — 없으면 시각 칸 없음·zip 1980-01-01, 검증 V-13). `--type`은 `--legacy`에서만 |
| `/techdoc-render --legacy` | 꺼짐 | 플래그 (`-i document_final.json`만) | 옛 단일파일 경로 — `document_final.json` → `design_templates` HTML → PDF(`pdf_export`)·DOCX(HTML 평문)·MD. v1.12에서 남기고 **v2.0에서 없앤다**(설계 Q6). 옮김: 플래그만 빼면 같은 명령이 IR 경로로 돈다(파일 이름 규칙 같음, `<출력>/render/ir/`·`render/webbook/`이 더 생김) |
| `/techdoc-render --stamp-org NAME` | — | 기관 이름 | `--release` 배포본에만 기관 워터마크(바닥글+옅은 대각선). PyMuPDF 필요(core 의존) — 없으면 `pip install pymupdf` 안내와 함께 종료 1 (v1.12-d2) |
| `/techdoc-render --webbook` 본문 쪽 (v1.12) | 켜짐 | (옵션 없음) | IR(`render/ir`)에서 렌더. **전문 검색**: 쪽마다 `{u, t, h: [소제목], x: 쪽 전문}`(글자 상한 없음), `assets/search/manifest.js` + 쪽 경계 조각 `NN.js`를 검색창을 처음 쓸 때 불러옴, 결과는 제목·소제목·문맥 한 줄, 누르면 그 쪽의 첫 자리 표시(`/`·Ctrl+K) · **경로** 부 › 장 › 절(장은 routing `chapters` 라벨이 있을 때) · 오른쪽 **「이 페이지」** 레일(h2·h3, 현재 절 표시·인쇄 단추) · **상자 5종** `!!! 정의|주의|수식|핵심|예시 "제목"` → class `definition`·`caution`·`formula`·`key`·`example`(영문 이름도 받음, 모르는 종류는 기본 상자) · **글자 단계** 본문(`web.size.body`) > 표 = 캡션 = 그림(`web.size.small`), 그림·표 옆 `*캡션*` 줄은 `p.caption` · mermaid·MathJax는 **동봉본**을 그 쪽에 필요할 때만 실음(CDN 없음, 오프라인·인쇄). 같은 입력 → 같은 바이트 (F93 부분 대응) |
| `/techdoc-qc <root> --config` | `<root>/techdoc.project.yaml` | 파일 경로 | 층·번호 꼴·문서 종류(`kind`)·끄기·면제·수준·`extra` 설정 |
| `/techdoc-qc` 분량 게이트 (v1.13) | 기록만 | (덮기 무시) | 결정 E35 — `PLG-CQ-section_length`·`PLG-CQ-undersized_cards`·`PLG-CQ-self_model_length`·`VC-C`는 어느 층 `gates.level`·게이트 명세로도 올라가지 않는다(무시 + 「E35: …」 알림 한 줄, 설정 오류 아님). 측정 기준 값(`extra.check_quality.size_thresholds` 등)은 그대로 읽는다 |
| `/techdoc-qc --gates` | (전부) | `V8,V68,…` | 지정한 게이트만 실행 |
| `/techdoc-qc --json` | 카드 폴더의 부모/`qc_report.json` | 파일 경로 | 결과 JSON 위치. 원고 없는 기획 단계 보고는 기본 `qc_report.plan.json`(본 qc가 덮지 않음, v1.12.1 V-86) |
| `/techdoc-qc --deck-draft` (v1.12.1) | (정식 덱) | 시안 `render/deck/draft/deck.json` 또는 그 폴더 | 덱 게이트(V96~V98)가 정식 덱 대신 **시안**을 본다 — 시안 숫자도 원고와 대조(V-78). 없으면 종료 4 |
| `/techdoc-qc --selftest` · `--all` | — | — | 게이트 자기검사만 · 지적을 게이트마다 전부 출력 |
| `/techdoc-qc` 교정기 제안 | — | — | fail 게이트마다 맞는 본체 교정기를 `[교정기 제안]` 줄·`qc_report.json` `fix_suggestions`로 — 실행하지 않음 (v1.12-f2-2) |
| `/techdoc-qc <root> --recurring [qc_report.json …]` | (끔) | 보고 경로들(없으면 root 아래 `qc_report*.json`) | **반복 실수 후보**(요구 R1-3) — 게이트를 돌리지 않고 보고 여럿에서 같은 규칙이 서로 다른 문서 `extra.recurring.min_docs`(기본 3) 이상 또는 한 문서의 판·회차 `min_editions`(기본 2) 이상 지적되면 후보로 `recurring_report.json`·`.md`에. 분량 게이트(명세 `measure: size`)는 「분량 게이트 — P0 승격 대상 아님」, 이미 P0인 규칙은 「이미 P0 — 그래도 되풀이됨」으로 따로. 판 이름(`--edition`) 없는 보고는 문서마다 한 판. P0 초안·보기 자리·교정기를 싣고 **보고만**(principles.yaml은 사람이 고친 뒤 `check_prompts --sync-p0`). `--doc`·`--edition`은 보통 실행 때 보고에 문서·판 이름을 적는다 (v1.12-f2-3) |
| `python -m scripts.qc_fix <root>` | dry-run | `--apply` | 본체 교정기 실행 — 기본은 파일을 쓰지 않고 지적만. `--fixers FX-…`(쉼표) · `--ledger <json·yaml>`(FX-ledger 대장, 줄이는 행은 `delete: true`) · `--abbr-dict <json>`(층 사전 위에 덮음) · `--accept FIX-…`(근거 없는 제안 가운데 승인한 지적 id만 적용 — 문서 자체·확정 대장이 근거인 것만 `--apply`가 쓴다. id는 내용 주소, 지금 제안에 없는 id는 거부) · `--json <out>` · `--list`. 적용은 원자 쓰기·처음 원본 `<이름>.bak`·실패 시 되돌림 (v1.12-f2-2) |
| `python -m scripts.edit_check --doc <out> --restart` (v1.14) | — | 플래그 | 편집 검토를 처음부터 다시 — `edit/`의 회차 파일(`reader_terms.json`은 그대로)과 회차 백업을 `edit/_prev_<시각>/`로 옮기고(지우지 않음) 상태를 `none`으로. 같은 회차 `--after` 재실행은 앞 결과를 `edit_result_r<N>.prev.json`으로 남기고 되돌림 기록을 이어받는다 |

### Wiki 옵션 (v1.1.0 신규)

| 옵션 | 효과 |
|---|---|
| `--export-wiki <vault>` | `/techdoc` 마지막 단계로 wiki export 자동 호출 |
| `--vault <경로>` | (단독 명령) vault 디렉토리 |
| `--doc <output>` | (단독 명령) 보고서 출력 디렉토리 |
| `--create-vault` | vault 미존재 시 신규 생성 |
| `--lint` | vault 점검만 수행 (충돌 callout 잔존·끊어진 링크) |
| `--mkdocs` | vault에 mkdocs.yml 자동 작성 |

### `/techdoc-update` 옵션 (v1.1.0 신규)

| 옵션 | 효과 |
|---|---|
| (없음) | 새 버전 체크 + [y/N] 후 적용 |
| `--check` | 체크만, 적용 안 함 |
| `--force` | 동일 버전이어도 강제 재설치 · zip 판이 릴리스 태그와 다르거나 설치 판보다 낮아도 진행(없으면 거부, v1.12) |

### `/techdoc-autopilot` 시작 인자 (v1.14)

| 인자 | 기본값 | 효과 |
|---|---|---|
| `--toc FILE` | (없음) | 기획 단계 재료일 뿐 — 장 구성은 승인된 기획서 6절 |
| `--domain tech\|market\|policy` | (없음 — review 단계 건너뜀) | review 단계 `/techdoc-review --domain <도메인>` |
| `--style` · `--depth` · `--ref` | 명령 기본값 | 상태 config에 저장해 write·research 단계 명령에 그대로 실음 |
| `--deep-dive-auto N` · `--deep-dive <ids>` · `--no-deep-dive` | 별첨 없음 | deepdive 단계 대상(자동 선정은 중요도 high 본문 카드) |
| `--max-wall-clock` · `--max-warnings` | 4h · 10 | 안전 트리거 문턱 |
| `--push-notion <id>` · `--export-wiki <vault>` | (끔) | render 단계 뒤 내보내기 |
| `--resume-from-disk` | (끔) | 기존 산출물로 단계 완료를 다시 판정해 이어 감. 상태 파일·KeyRef·카드가 이미 있는 출력 폴더는 이 옵션 없이 시작하지 않는다(종료 1) |

같은 단계를 3번 판정까지 산출물이 안 나오면 `stage_failures_exceeded`로 멈춘다. edit 단계는 `/techdoc-review --domain prose`, quality 단계는 `/techdoc-qc`(막음 0), render 단계는 `/techdoc-render --title <기획서 제목>`이다.

### `/techdoc-resume` 재개 지점

| `--from` | 재개 위치 |
|---|---|
| `research` | Step 2 자료 조사부터 |
| `write` | Step 5 섹션 작성부터 (가장 흔함) |
| `review` | Step 8 도메인 검토부터 |
| `edit` | 편집 검토부터 — `edit_check --status`와 `edit/` 파일로 이어 도는 회차·단계를 정함(최대 2회차, 표는 `/techdoc-review` 「재진입」), 처음부터는 `edit_check --restart` (v1.14) |
| `render` | Step 12 렌더링부터 |

---

# PART Ⅵ. 운영·배포

## 25. 설치 경로 4종

### ① ZIP 배포본 ⭐ (가장 간단)

```bash
# 1. Release 다운로드
# https://github.com/ystar001/techdoc-plugin/releases/tag/v1.14.0
unzip techdoc-plugin-v1.14.0.zip -d ~/.claude/plugins/techdoc-plugin

# 2. Python 의존성
cd ~/.claude/plugins/techdoc-plugin && pip install -e ".[pdf,docx,deck]"
playwright install chromium

# 3. Claude Code 등록
/plugin marketplace add ~/.claude/plugins/techdoc-plugin
/plugin install techdoc-plugin@techdoc-marketplace
/reload-plugins
/techdoc-doctor
```

### ② 자체 마켓플레이스 (GitHub 저장소)

```
/plugin marketplace add github.com/ystar001/techdoc-plugin
/plugin install techdoc-plugin@techdoc-marketplace
```

### ③ 로컬 개발 모드

```bash
git clone https://github.com/ystar001/techdoc-plugin.git
cd techdoc-plugin
pip install -e ".[pdf,docx,deck]"
claude --plugin-dir .
```

### ④ 수동 배포 (래퍼 폴더 ZIP)

Release에는 flat ZIP 하나만 싣는다. 래퍼 폴더(`techdoc-plugin/`)가 든 ZIP이 필요하면 저장소에서 `python -m scripts.build_release --wrapped`로 직접 만든다. 설치 단계는 [INSTALL.md](INSTALL.md).

### 검증

```bash
/techdoc-doctor
# → 22개 항목, FAIL 0이면 설치 완료 (WARN — 본문 글꼴·배포본 암호·덱은 그 기능을 쓸 때만)
```

산출물은 프로젝트 폴더의 `output/`(`$CLAUDE_PROJECT_DIR/output`)에 생긴다. 명령은 플러그인 폴더에서 스크립트를 돌리되 사용자 경로는 프로젝트 기준 절대 경로로 넘긴다(검증 F3 V-06) — 플러그인 폴더에는 쓰지 않는다.

## 26. 자체 업데이트 (v1.1.0 신규)

`/techdoc-update`로 GitHub Releases에서 최신 zip을 자동 다운로드·교체. 사용자가 매번 zip 다운로드 + 압축 해제 + 재등록할 필요 없음.

### 사용

```bash
# 새 버전 체크만
/techdoc-update --check
# → "TechDoc Plugin v1.1.0 — 최신 버전 사용 중입니다." 또는
# → "신규 버전 발견: v1.2.0 (CHANGELOG 미리보기)"

# 적용 (사용자 [y/N] 확인 후 자동)
/techdoc-update
# → 다운로드 → SHA-256 검증 → 디렉토리 교체 → /reload-plugins 안내

# 동일 버전 강제 재설치 (디버깅·복구)
/techdoc-update --force
```

### 동작

1. GitHub API 호출 (`api.github.com/repos/ystar001/techdoc-plugin/releases/latest`)
2. semver 비교 (`is_newer`)
3. 새 버전 있으면 CHANGELOG 미리보기 표시 + [y/N]
4. zip + sha256 다운로드 (HTTPS)
5. 무결성 검증 (SHA-256 일치)
6. `~/.claude/plugins/techdoc-plugin/` 디렉토리 덮어쓰기
7. `/reload-plugins` 안내

**LLM 호출 0회**. 결정론적·안전.

## 27. 릴리스·상태

| 버전 | 주요 변경 | 파일 수 | 코드 |
|---|---|---|---|
| **v1.14.0** (2026-12-10, 발행 대기) | **편집 검토·자율 모드**: **편집 검토가 기본 단계**(`/techdoc-review --domain prose` — 도표 설명이 짜임·값을 옮김·풀지 않은 용어·제작 낱말·여러 낱말·핵심요약 조건 빠짐만 고치고 사실·수치·REF는 그대로, 회차 2, `/techdoc` Phase 6.5·`/techdoc-resume --from edit`) · 단계 ⓪~⑦과 `scripts/edit_check.py`(후보 추출·전수 판정·회차 백업·보존 대조·칸 단위 되돌림·남은 지적 보고) · 독자 용어 목록을 용어 대장 아래 층으로(V109·V93) · 근거 새로 붙음 알림·도표 부름 보존 · qc `PLG-edit` · **v1.13.0까지 자율 모드는 단계 이름만 돌고 보고서를 만들지 않았다 — 이제 단계 여덟마다 실제 명령을 내보내고 산출물로 완료 판정**(quality = qc 막음 0, 같은 단계 3번 실패면 `stage_failures_exceeded`, `autopilot_state` 0.2.0) · 원인 고침(「이 장에서 기억할 것」·V87 제작 낱말·V95 넓힘·가로로 긴 흐름도·검토 파일 이름) · 검토 사실 검사 KeyRef 정본 이름(F128) · 최종 리뷰 고침(깨진 카드 보존·`--after` 재실행 멱등·`edit_check --restart`·자율 모드 시작 보호·상태 파일 사본) · 게이트 112 → 113종 · 명령 25종 그대로 · 프롬프트 35종. 측정 `docs/superpowers/verification/REPORT-v1.14.md`. SCHEMA 0.2.0 유지. | +`edit_check`·`techdoc_core/edit`·`review_paths`·`autopilot/{done,commands}`·qc 게이트 `edit` | 3,351 tests |
| **v1.13.0** (2026-12-08) | **글 품질**: 분량 게이트는 기록만·작성 지시문은 품질 세 물음(충분한가·쉬운가·이해를 돕는 방법을 썼나, 정본 `bundles/core/quality_questions.yaml`) · **단계 규칙 주입·전달 영수증**(`compile_brief` — 작성·서식 소급·덱·검토·조사 단계마다 규칙 묶음 brief, 끝 보고 brief_id 영수증, qc `PLG-brief`, `principles.md` P0 블록을 주입으로 대체) · **근거 대조**(KeyRef 확인 수준 `verified`·`locator`·`source_kind`·`as_of`, 연도 미상, qc V107 원고 수치↔발췌·V108 key_numbers↔발췌) · **검토 세 물음**(절마다 판정·관점 일곱·새 사실 금지 `review_rules --check-review`, qc V109 용어 첫 풀이·V110 한계 항·V95 넓힘·V94 번역투 시범) · 발행 전 검증 고침(인용 참고문헌 줄·짧은 연도, V87·V107·V95 오탐) · 게이트 107 → 112종 · 명령 25종 그대로. SCHEMA 0.2.0 유지(KeyRef 새 칸은 선택). | +`compile_brief`·`rules/compile`·qc 게이트 `brief`·`evidence` | 2,949 tests |
| **v1.12.1** (2026-12-03) | **패치 — 전문가 검증 결함 정리**: 설치 갱신 뒤 `/plugin` 마켓 위치가 사라진 옛 판 폴더를 가리키지 않게 `update_plugin`이 `known_marketplaces.json`도 새 판으로 고침(doctor 22번째 항목 `marketplace location`, 1.12.0에서 올릴 때는 옛 갱신기가 돌아 갱신 뒤 doctor 경고 시 `/techdoc-update --force` 한 번 더) · 공식 Pretendard 1.3.9 WOFF2 동봉(본문 글꼴이 없는 PC에서도 책 PDF 내장 글꼴) · PDF 표제지 부제·기관·해·판, 400px 화면 넘침 · 작성 산출 꼴을 카드 하나로(별첨은 분할 카드 `A.n.L1/L2`)·캡션 예시 · qc 검출 빈틈(도표 설명·약어·독자 글의 「카드」, 모두 경고)·덱 시안 qc `--deck-draft` · 본문 도표 참조 링크 · 안내·도구 다듬기(없는 카드 id·V8 막음·덱 토큰·`qc_report.plan.json`·KeyRef URL 중복) · **`/techdoc-new`** 새 프로젝트 폴더(명령 24 → 25종). SCHEMA 유지. | +1 명령(`new_project`)·+`autopilot/control` | — |
| **v1.12.0** (2026-12-02) | **기획 우선 게이트**: `/techdoc-plan`(인터뷰·예비 조사·기획서·다관점 검토·완전성 V101~V103) → 사용자 전용 `/techdoc-plan-approve` 뒤에만 조사·작성·렌더·내보내기·autopilot(7번째 트리거 `plan_stale`), 사후 대조 V104 · **발표자료** `/techdoc-deck`(기획서 덱 절 → 콘티 → 사용자 전용 `/techdoc-deck-approve` → 시안 → 설계 YAML → 웹 덱·PPTX, qc V96~V98, 발표 스킬 껍데기 `shell/message-deck`) · **IR 렌더**: 웹북·단일파일 HTML·책 조판 PDF(`--pdf`·원본/배포본 `--release`)·DOCX·MD가 같은 IR에서, 저자-연도 인용·참고문헌 쪽, 렌더 앞 서지 게이트 `--gate`, 차트 블록 → SVG, 동봉 mermaid·MathJax · **디자인 토큰**(값은 토큰 파일에만, `check_design_literals`) · **원칙 주입·P0**(`check_prompts`)·규칙 기록 꼴·헌장 · 용어 대장·문체 금지(V93·V94)·가독성·그림 설명(V95) · 본체 교정기 `qc_fix`·반복 실수 `qc --recurring` · 게이트 90 → 107종 · 명령 20 → 24종. 렌더 기본 형식은 기획서 3절에서. 수준별 판(일반용·요약본)은 다음 판 예정. SCHEMA 유지(절차 BREAKING — 승인된 기획서 필요). | +4 명령·+3 패키지(plan·deck·rules) | 2,400+ tests |
| **v1.11.0** (2026-11-24) | **품질 게이트 엔진** `/techdoc-qc`: 판정 4값(pass·fail·대상 없음·skip)과 집행 수준 5종을 가르고 대상 0을 통과로 보지 않음(F86) · 시리즈 게이트 본체·문서 종류 층 57종 이식(F85) + 집필 흔적 V87(F87)·같은 틀 되풀이 V88(F88)·코드 네임스페이스 V90(F75)·시각 필드 번호 V89(F82) · `check_quality`·`format_gate`·`verify_cards`를 게이트로 흡수(PLG·VC 29종, CLI는 계약 그대로인 래퍼) — 게이트 90종 · standard 모드 산출물 읽기 · 묶음 `bundles/`(본체 게이트·공개 본체 규칙 298건·문서 종류 `kinds/`) · 범용 기본값(분량 상한 보존형·웹북 기본 테마 `light`, `classic`→`green` 별칭·V68 경고·공개 경계 0) · `build_release` 발행 앞단 점검 · `update_plugin` installPath 갱신(F108) · KeyRef 검증 상한 제거(F106 부분 대응) · 실제 문서 측정 게이트 결함 수정(F109·F110·F112·F116, F111·F113 부분 대응). 신규 모듈 `qc`·`bundle_split`·`check_public_boundary`·`techdoc_core/qc`·`techdoc_core/bundles`. SCHEMA 유지. | +3 스크립트·+2 패키지 | 969 tests |
| **v1.10.2** (2026-11-24) | 묶음 0 버그 수정·도구 승격: `verify_cards` 플러그인 승격 + 카드 ID 파서 일원화(`techdoc_core/card_id`, `2.A.7`·`G-`·`D-N`·`C3` 인식, F101·F58·F64·F69·F70·F73·F79·F81) · KeyRef 정규화(`techdoc_core/keyref_normalize` — key_numbers dict·reliability·category 별칭, 모르는 값은 강등해 보존, F55·F61·F78) · `merge_research` 라운드 꼴 정규화·KeyRef 대조·경고 종료 코드 3(F54·F57·F60·F77) · `build_reflist` skip 시 종료 코드 2(`--allow-skip`) · 신규 `dedupe_keyref`(중복 후보·필드 단위 병합·이월 보고, F63·F72) · TOC HTML 주석 무시(F56·F59) · 차트 SVG 바이트 결정성(F67) | +4 모듈 | 493 tests |
| **v1.10.1** (2026-07-13) | 웹북 디자인 대개편: **테마 4종**(`--theme` classic 기본=그린 리포트·premium·light·slate — v1.11.0에서 classic은 green으로, 기본은 light로) + 좌측 트리 사이드바·정식 표지(로고·통계 타일·CTA)·전문 검색·pager + **표지 브랜딩**(`--logo`·`--subtitle`·`--institutions` 전 테마 공통). export 로직 무변경 (F52). SCHEMA 유지. | (변동 없음) | 약 23.5k줄 |
| **v1.10.0** (2026-07-13) | 정형 카드·한글화·소급 서식: `/techdoc-enrich`(서식 소급 개선, 내용 보존, F25), `formal_blocks`(함수명세·상태벡터·파라미터표 구조화+CSV/JSON 추출, F32), `localize`(용어 한글화 토큰맵 `--term-map`, F29). 명령 19종·프롬프트 26종 (findings F25·F32·F29). SCHEMA 유지. | (변동 없음) | 약 23k줄 |
| **v1.9.1** (2026-07-13) | 웹북 폴리시: 판본(`--variant general`, formal_section 제외)+버전·판본 배지(F43·F36), **md 왕복 편집**(`--webbook --from-md`, `--tree` md 편집→웹북 재렌더, F51) (findings F43·F36·F51). SCHEMA 유지. | (변동 없음) | 약 22.6k줄 |
| **v1.9.0** (2026-07-13) | **웹북 렌더러 plugin 승격(키스톤)**: 자식 `build_webbook.py`를 `techdoc_core/renderers/webbook.py`(`WebbookExporter`)+`webbook_md2html.py`로 승격. `/techdoc-render --webbook`로 카드→file:// 다중 페이지 HTML 웹북(index+Part 페이지+assets). 수식 `$…$` 보호(F38)·fenced mermaid `<br/>` 보존(F48)·2단 중첩 리스트(F26) (findings F52·F38·F48·F26). SCHEMA 유지. | (변동 없음) | 약 22.5k줄 |
| **v1.8.2** (2026-07-13) | 품질 게이트·서식(v1.9.0 워크스트림 D·E 선출시): format_gate 시각화 밀도 지표(F50)·인라인 열거 strict FAIL 승격(F49), style '혼합형' 혼용(F24), update_plugin UTF-8 가드(F53). SCHEMA 유지. | (변동 없음) | 약 22k줄 |
| **v1.8.1** (2026-07-13) | 조사·검증 견고성 patch(v1.9.0 워크스트림 G 선출시): KeyRef 4자리 REF(F35)·1990 이전 연도(F33)·category 기타(F46) 완화, merge_research str refs 크래시 방어(F34·F44), check_quality front-matter P0 임계·별첨 letter 인식(F45·F47), parse_toc 태그 폴백 편향 제거(F31). SCHEMA 유지. | (변동 없음) | 약 22k줄 |
| **v1.8.0** (2026-07-06) | 서식 게이트 확장: `format_gate`에 제어문자(F40)·mermaid 라벨 sanity(F39)·인라인 열거(F41) 지표 + `render_nesting` fenced_code(F37), `check_quality`에 캡션 정합 게이트(F42). writer 프롬프트 서식·mermaid 저작 규칙(`card_layout_conventions.md`). F38·F43은 F15 렌더러 흡수 종속으로 유보. SCHEMA 유지. | (변동 없음) | 약 22k줄 |
| **v1.3.0**–**v1.7.0** | 상세 이력은 `CHANGELOG.md` 참조 (Notion·Autopilot·self-model 표준화·render 일반화/트리·서식 게이트 도입 F27·F28·F30). | (변동 없음) | — |
| **v1.3.0** (2026-05-13) | Autopilot 자율 모드: `/techdoc-autopilot` + status/stop/resume. superpowers `/loop` 기반 self-paced. 6 safety 트리거 + 이상 시 chat. SCHEMA 유지. | (변동 없음) | 약 21k줄 |
| **v1.2.0** (2026-05-13) | Notion 통합: `/techdoc-export-notion` + `/techdoc --push-notion` 옵션. 페이지 계층 + KeyRef inline database. delta sync. v2 호환 4원칙 준수. | (변동 없음) | 약 20k줄 |
| **v1.1.3** (2026-05-13) | F5 자체 모델 품질 검사: `scripts/check_quality`에 self-model 카드 레이아웃 지원 + mode 자동 라우팅 + F1 변형 본문 키 재귀 합산. `/techdoc-review` Phase A 자동화. SCHEMA 유지. | (변동 없음) | 약 19k줄 |
| **v1.1.2** (2026-05-13) | F8 자체 모델 호환: `/techdoc-rewrite`·`/techdoc-write` skill에 self-model 카드 레이아웃(`output/cards/<id>_card.json`) fallback + `--single-call` 인자. F1·F3 컨벤션 명문화. SCHEMA 유지. | (변동 없음) | 약 18.5k줄 |
| **v1.1.1** (2026-05-13) | F2·F4·F6·F7 정합: writer `self_check` 필드 통일 + 본문 인라인 자체 검증 금지 + researcher Write 권한 거부 사전 차단(preflight·prompt 규약) + `/techdoc-update` SHA-256·자동 백업·롤백. SCHEMA_VERSION 유지. | (변동 없음) | 약 18k줄 |
| **v1.1.0** (2026-05-04) | `/techdoc-update`(자체 갱신) + `/techdoc-export-wiki`(LLM Wiki, D 하이브리드) + `/techdoc --export-wiki` 통합 옵션. pytest 인프라(85 tests). | 130+ | 약 17k줄 |
| **v1.0.0** (2026-04-29) | 정식 릴리스. plugin 단독 메인 구조. MIT 라이선스 + public 배포. | 100+ | 약 15k줄 |
| **v0.1.0** (2026-04-24) | 알파 릴리스. Cowork Plugin 전환. 카드 + 별첨 시스템. 5종 디자인 | 97 | 14,866줄 |

### 향후 로드맵

| 버전 | 예정 기능 |
|---|---|
| v1.15 | 편집 검토 남은 빈틈(풀이 없는 한글 전문어·같은 도표의 남은 문장·근거 귀속) · 표준 확인 화면 · 덱 품질 · 참고자료 등급 · 수준별 판(일반용·요약본) |
| v2.0 | 옛 단일파일 렌더 경로(`--legacy`) 제거, 다관점 reviewer 완성, CI·배치 모드, 다국어 지원 (영문 보고서) |
| 별도 product | Knowledge Base 시스템 (write → wiki → 사용자 검수 → consolidate → 보고서) |

### 의존성

Python 3.10+, pydantic, rapidfuzz, matplotlib, pyyaml, jinja2, rich, pymupdf, httpx, markdown (python-markdown — 웹북·IR 본문 변환, v1.12). 선택: playwright (PDF), pypdf[crypto] ≥4 (책 조판 PDF 후처리 — 책갈피·쪽 표지·메타, 배포본 AES-256 권한 암호, `[pdf]` extra에 함께 설치, v1.12), pymupdf (배포본 기관 워터마크 `--stamp-org`, core 의존), python-docx (DOCX), python-pptx ≥0.6.23·Pillow ≥10 (PPTX 덱 `scripts.deck_build`, `[deck]` extra — 없으면 덱 생성만 설치 안내, v1.12-h2)·pywin32 (Windows, `[deck]`에 함께 — PowerPoint 렌더 넘침 검사용). 책 조판 PDF(`--pdf`)의 머리글·쪽번호는 CSS `@page` 여백 상자라 Chromium 131+ 필요(`/techdoc-doctor`가 판을 알린다). doctor는 배포본 권한 암호 환경 변수 `TECHDOC_PDF_OWNER_PW`의 **설정 여부만**(값·길이 출력 없음)과 동봉 라이브러리 무결성도 점검한다.

웹북 동봉 라이브러리(v1.12, 브라우저용 — 파이썬 의존성 아님): mermaid 11.4.1 (MIT, 2.57 MB)·MathJax 3.2.2 `tex-svg-full.js` (Apache-2.0, 2.28 MB, 모든 TeX 확장·글꼴 내장 한 파일). `techdoc_core/renderers/assets/vendor/`에 LICENSE·판(README)·무결성 목록 `MANIFEST.sha256`과 함께 들어 있어 **배포 ZIP이 약 4.9 MB(압축 약 1.5 MB) 커진다**. 공개 경계 검사·발행 앞단 점검은 목록과 맞는 동봉 파일만 건너뛰고 목록 밖·해시 다름은 막는다. 웹북 출력에는 쓰는 쪽이 있을 때만 `assets/vendor/`로 복사된다.

본문 글꼴 동봉(Pretendard, OFL — v1.12.1, 검증 V-90): 공식 배포본 Pretendard 1.3.9의 정적 WOFF2(`dist/web/static/woff2/`, 전체 글자 — 부분집합 판 아님) 굵기 400·600·700·800 4파일을 **고치지 않고**(약 3.1 MB, 이미 압축된 꼴이라 **배포 ZIP도 약 3.1 MB 커진다**) 공식 `LICENSE`(저작권·예약 글꼴 이름 Pretendard·SIL OFL 1.1 원문 그대로)와 함께 `assets/vendor/pretendard/`에 무결성 목록과 함께 있다. 책 PDF는 시스템 글꼴을 찾지 않고 이 파일로 본문을 찍는다(Pretendard가 없는 PC에서도 본문이 내장 글꼴, Type3 아님). 웹북은 설치된 Pretendard를 먼저 쓰고 없으면 출력 `assets/vendor/pretendard/`의 파일을 싣는다(웹북 출력 약 3.1 MB 증가). 토큰 `font.body` 첫 글꼴을 다른 글꼴로 바꾼 프로젝트에는 면을 걸지 않는다. 예약 글꼴 이름 때문에 변환·부분집합본으로 바꿔 넣지 않는다(판을 올릴 때도 공식 정적 WOFF2를 그대로).

## 28. FAQ·트러블슈팅

### Q1. `/plugin` 명령이 인식 안 됨

Claude Code 구버전일 수 있음. `claude --version` 확인 후 최신 업그레이드.

### Q2. `plugin validation fail`

v1.1.0부터는 공식 스키마 준수. 구 버전 ZIP을 받았다면 최신 Release 재다운로드:
- https://github.com/ystar001/techdoc-plugin/releases/tag/v1.1.0

### Q3. `/techdoc-doctor`에서 `techdoc_core: [FAIL]`

Python 의존성 누락. 재설치:
```bash
cd ~/.claude/plugins/techdoc-plugin && pip install -e .
```

### Q4. `Korean font: [WARN]`

matplotlib 차트의 한글 폰트 없음. 운영체제별:
- Windows: 기본 Malgun Gothic 자동
- macOS: `brew install font-nanum-gothic`
- Linux: `sudo apt install fonts-nanum`

### Q5. PDF 생성 실패

playwright 미설치. PDF 불필요하면 무시 (HTML+MD는 정상). 필요 시:
```bash
pip install -e ".[pdf]"
playwright install chromium   # ~300MB
```

### Q6. 중간에 중단됐어요

`writer_state.json` 기반으로 카드 단위 재개:
```
/techdoc-resume --from write
```

### Q7. 특정 카드·별첨만 수정하고 싶어요

- 카드: `/techdoc-rewrite <id>` (예: `1.2.3`)
- 별첨: `/techdoc-deepdive <card-id>`

### Q8. WebSearch quota 초과

60초 대기 후:
```
/techdoc-resume --from research
```

또는 `--depth quick` 으로 검색량 축소.

### Q9. 기술보고서 외 다른 유형 가능?

네. 5종 자동 판별:
- 사업계획서 (`--type business_plan`)
- 정책보고서 (`--type policy_report` 또는 `--domain policy`)
- 연구보고서 (`--type research_report`)
- 교육자료 (`--type education_material`)

### Q10. ANTHROPIC_API_KEY 설정해야 하나요?

**아니요**. TechDoc Plugin은 Claude Code 세션 자격증명 사용. API 키 불필요. 구독 플랜의 WebSearch·Subagent 쿼터 내에서 동작.

### Q11. `/techdoc-update`가 v1.0.0 사용자에게 동작하나요? (v1.1.0 신규)

v1.0.0에는 `/techdoc-update` 명령이 없습니다. v1.0.0 사용자는 처음 한 번 수동으로 v1.1.0 zip을 다운로드·교체해야 합니다. 그 후부터는 `/techdoc-update`로 자동.

### Q12. Wiki vault에 사용자가 추가한 메모는 보존되나요? (v1.1.0 신규)

네. 모든 페이지에 `<!-- techdoc:auto-start -->`/`<!-- techdoc:auto-end -->` 마커가 있고, AI는 마커 사이만 갱신합니다. 마커 외부 사용자 메모는 절대 손대지 않습니다.

### Q13. Wiki 충돌 callout이 너무 많이 떠요. (v1.1.0 신규)

같은 엔티티가 보고서마다 다른 수치를 가진 정상 변동입니다. 사용자가 수동으로 정리하거나 callout을 삭제하면 다음 export 시 사라집니다 (충돌 ID 추적).

---

## 29. Notion 통합 (v1.2.0 신규)

`/techdoc-export-notion`이 TechDoc 보고서를 Notion 워크스페이스로 publish합니다.

### 사전 준비 (최초 1회)

1. **Notion integration 생성**: https://www.notion.so/my-integrations → "New integration" → token 발급.
2. **환경 변수**: `export NOTION_TOKEN=secret_xxx`.
3. **parent page 권한**: 보고서를 둘 부모 페이지의 `...` 메뉴 → "Add connections" → integration 추가.

### 사용

```bash
export NOTION_TOKEN=secret_xxx
/techdoc-export-notion --parent-page <32자-hex-UUID>
```

또는 `/techdoc` 통합 옵션:

```bash
/techdoc "title" --toc ... --push-notion <parent_page_id>
```

### 생성되는 Notion 구조

```
parent_page
└── 보고서 title                    ← 루트 페이지
    ├── 1.1 섹션 제목               ← 자식 페이지 (섹션마다)
    ├── 1.2 섹션 제목
    ├── 별첨 A.1 별첨 제목
    └── KeyRef                      ← inline database
         ├── REF-001 row
         └── ...
```

### delta sync

재실행 시 `output/notion_state.json`의 content hash와 비교해 **변경된 카드만 update_page** 호출. 50카드 중 1개 수정 → API ~1회.

### 충돌 대응

- v1.2.0은 **단방향(techdoc → Notion)**. Notion에서 수동 편집한 본문은 다음 push에서 덮어쓰여집니다.
- **권장**: Notion에서 본문 직접 편집보다 코멘트·제안 모드 사용. 작성자가 plugin에서 반영 후 재publish.
- 양방향 sync는 v1.3.x·v2.0 로드맵.

**spec**: `docs/superpowers/specs/2026-05-13-notion-push-integration-design.md`

---

## 30. Autopilot 자율 모드 (v1.3.0 신규)

`/techdoc-autopilot`이 보고서 1건을 walk-away 가능한 자율 모드로 실행합니다. 사용자가 1~2시간 동안 세션을 지켜볼 필요 없음.

### 동작 원리

superpowers `/loop` dynamic mode 위에 동작. 매 wake-up마다:

> **v1.13.0까지 자율 모드는 단계 이름만 돌고 보고서를 만들지 않았다.** v1.14부터 단계마다 실제 슬래시 명령을 내보내고, 완료는 세션의 「했다」가 아니라 디스크 산출물로만 정한다.

1. `halt_reason`이 남아 있으면 아무것도 내보내지 않고 그 사유만 알린다(재개 명령이 지워야 함). 상태 파일이 없으면 `state_corruption`
2. 기획 게이트(승인된 최신 기획서 — 없으면 `plan_not_approved`, 낡으면 `plan_stale`, v1.12 결정 E24)와 나머지 안전 트리거 점검 → 위반 시 즉시 halt
3. 진행 중이던 단계가 있으면 **산출물로 완료 판정**(`scripts/autopilot/done.py`) — 완료면 다음 단계, 아니면 실패 수 +1로 같은 명령을 다시 내보냄, 3번째면 `stage_failures_exceeded` halt
4. 다음 단계의 슬래시 명령을 JSON `command`로 내보냄(`scripts/autopilot/commands.py`). outline은 러너가 직접 하고(quality는 `check_quality` 트리거로 거른 뒤 `/techdoc-qc`를 내보냄), 기획 승인 명령은 내보내지 않음(승인은 사용자 전용)
5. `ScheduleWakeup` 60s(명령을 내보낸 뒤) 또는 `next_wake_up_seconds`

### 단계 여덟과 완료 조건

| 단계 | 내보내는 것 | 완료 조건(산출물) |
|---|---|---|
| `outline` | 러너가 `plan_gate outline` | `draft_outline.json` |
| `research` | `/techdoc-research` | `reference_list.json`의 REF마다 KeyRef(frontmatter `id`로 찾음 — 정본 이름 `<번호>_<출처 줄임>.md`, 옛 `REF-001.md`도 받음) |
| `write` | `/techdoc-write` | 목차의 장마다 카드 파일, 작성 중으로 남은 카드 0 |
| `review` | `/techdoc-review --domain <도메인>` | 도메인 검토 JSON 꼴 검사 통과(도메인 없으면 건너뜀) |
| `deepdive` | `/techdoc-deepdive <카드>` | 대상마다 별첨 카드 + 참고문헌이 KeyRef와 맞음(뒤처지면 러너가 `build_reflist`를 직접 돌림, 버려진 KeyRef가 있으면 `reflist_skipped`로 멈춤)(요청 없으면 건너뜀) |
| `edit` | `/techdoc-review --domain prose` | 편집 검토 상태 `done` |
| `quality` | 러너가 `check_quality` 트리거로 거른 뒤 `/techdoc-qc <설정 루트>` | 그 설정 위치의 `qc_report.json` 막음 0, 단계 시작·마지막 카드 변경보다 새로움 — 막음이 남으면 게이트·카드 위치·`/techdoc-rewrite` 꼴·교정기 dry-run 줄을 다시 내기 까닭으로 |
| `render` | `/techdoc-render --title <기획서 제목>`(+ 지정 시 Notion·wiki) | 기획서 3절 형식마다 이번 단계 뒤 결과 파일. 덱·표지 설계는 사용자 단계로 남겨 완료 때 알림 |

상태 파일은 schema `0.2.0` — 옛 상태(`0.1.0`)는 `autopilot_state.v0.1.bak.json`으로 백업한 뒤 산출물로 다시 판정한다.

### 8 safety 트리거

| 트리거 | 조건 |
|---|---|
| `quality_fail` | check_quality FAIL > 0 |
| `quality_warn_exceeded` | WARN > `--max-warnings` (기본 10) |
| `card_failures_exceeded` | `writer_state.json`의 실패 카드 수 > 5 (고정값 — 인자 없음) |
| `wall_clock_exceeded` | 시작 후 `--max-wall-clock` (기본 4h) 초과 |
| `state_corruption` | writer_state·autopilot_state 파싱 실패 |
| `manual_stop` | `$OUTPUT_DIR/autopilot.stop` 파일 존재 |
| `plan_stale` | 실행 중 기획서가 승인판과 달라짐 — 매 wake-up 앞에서 검사 (v1.12-p6, 결정 E24) |
| `stage_failures_exceeded` | 같은 단계가 3번 판정까지 산출물이 완료 조건에 못 미침 (v1.14) |

승인된 최신 기획서가 없으면 autopilot은 **시작하지 않는다**(`halt_reason: plan_not_approved`, 종료 5 — 상태·잠금 파일도 안 만듦). autopilot은 인터뷰·승인을 할 수 없으므로 `/techdoc-plan` → 사용자가 `/techdoc-plan-approve`를 먼저 거친다. `plan_stale`로 멈췄으면 기획서 개정 → 재승인 뒤 `/techdoc-autopilot-resume`. `stage_failures_exceeded`로 멈췄으면 `/techdoc-autopilot-status`의 `halt detail`로 까닭을 보고 고친 뒤 `/techdoc-autopilot-resume` — 멈춘 단계의 실패 수가 0이 되고 산출물로 다시 판정한다.

### 사용 예

```bash
# 자율 시작 + Notion publish
/techdoc-autopilot "AI 반도체 기술보고서" \
  --toc ./toc.txt \
  --domain tech \
  --deep-dive-auto 5 \
  --push-notion 2f1a9b8c4d5e6f7a8b9c0d1e2f3a4b5c

# 다른 일 하다가 진행 확인
/techdoc-autopilot-status

# 1시간 후 chat 확인 — 완료 또는 halt 알림
```

### 사용자 개입 시나리오

- **품질 미달로 halt** (`quality_fail` 또는 `quality_warn_exceeded`):
  ```bash
  /techdoc-rewrite <문제카드>   # 또는 직접 수정
  /techdoc-autopilot-resume
  ```
- **사용자가 중간 stop**:
  ```bash
  /techdoc-autopilot-stop       # autopilot.stop flag 생성
  # ... 나중에 ...
  /techdoc-autopilot-resume
  ```

### 알림 모드

| 모드 | 채팅 알림 |
|---|---|
| `anomalies_only` (기본) | 시작·완료·halt만 |
| `each-wake-up` | 매 wake-up 1줄 (단계 여덟에 재시도가 더해진 만큼 — 건수는 실행마다 다름) |

silent 모드에서도 `output/autopilot.log`에 모든 wake-up 기록.

상세는 spec `docs/superpowers/specs/2026-05-13-techdoc-autopilot-design.md` 참조.

---

## 관련 문서

| 문서 | 용도 |
|---|---|
| [USAGE.md](USAGE.md) | 샘플 예제·도메인별 사용 패턴 |
| [INSTALL.md](INSTALL.md) | 4가지 설치 방법·업데이트·제거 |
| [CHANGELOG.md](CHANGELOG.md) | 버전별 변경 이력 |
| [REQUIREMENTS_TRACEABILITY.md](REQUIREMENTS_TRACEABILITY.md) | 설계 ↔ 구현 매핑 |
| [LICENSE](LICENSE) | MIT |

---

## 기여·문의

- 저장소: [github.com/ystar001/techdoc-plugin](https://github.com/ystar001/techdoc-plugin)
- 최신 Release: [v1.13.0](https://github.com/ystar001/techdoc-plugin/releases/tag/v1.13.0)
- 이슈·제안: [GitHub Issues](https://github.com/ystar001/techdoc-plugin/issues)
- 라이선스: MIT
