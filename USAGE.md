# TechDoc Plugin 사용법

> **v1.14.0** | 설치: [INSTALL.md](INSTALL.md) | 명령 25종

v1.12부터 모든 문서는 **기획서를 먼저 쓰고 사용자가 승인한 뒤에만** 조사·작성·렌더·덱이 열린다. 순서는 **기획 → 사용자 승인 → 조사·작성·검토 → 렌더(웹북·책 PDF) → 덱**이다.

---

## 1. 첫 실행 체크리스트

```
1. /techdoc-doctor                     # 환경 진단 22항목 — FAIL 0이면 된다
2. /techdoc-demo                       # 3분 점검 (동봉 승인 fixture → demo_output/)
3. /techdoc-plan "테스트 제목"          # 실제 기획 시작 (승인 안내에서 멈춤)
```

---

## 2. 출력은 어디에 생기나

- `-o`·`--doc`를 주지 않으면 **지금 연 프로젝트 폴더의 `output/`**(`$CLAUDE_PROJECT_DIR/output`)에 쓴다.
- 상대 경로(`-o reports/2026`)는 프로젝트 폴더 기준으로 풀린다. 절대 경로도 된다.
- 플러그인 폴더에는 쓰지 않는다(갱신 때 통째로 바뀐다). 출력 경로가 플러그인 설치 폴더 안으로 풀리면 스크립트가 거부하고 다음 할 일을 알린다.
- 안내 메시지에 나오는 경로는 모두 절대 경로다 — 그대로 복사해 쓰면 된다.

---

## 3. 기본 흐름 — 기획 → 승인 → 보고서

### 3.1 기획서 쓰기

```
/techdoc-plan "정밀농업 기술 동향 보고서" --toc ./toc.txt
```

① 틀 복사 → ② 인터뷰(모르는 것은 묻는다 — 짐작하지 않음) → ③ 조사 질문·예비 조사(공개 주제어만) → ④ 기획서 초안 → ⑤ 다관점 검토(독자·분야 전문가·편집자·디자이너, 덱이 있으면 청중) → ⑥ 완전성 검사(V101~V103 막음 0) → ⑦ **승인 안내에서 멈춘다**.

| 옵션 | 뜻 |
|---|---|
| `--kind book\|deck\|book+deck` | 책·발표자료·둘 다 (기본 book) |
| `--formats webbook,pdf,web_deck,pptx` | 기획서 3절 산출 형식(주지 않으면 인터뷰에서 묻는다) |
| `--levels expert,general,summary` | 수준 |
| `--toc FILE` | 목차 → 6절 장 제목 초안 |
| `--from-existing` | 기획서 없는 옛 출력 폴더를 이어서 기획 |
| `--revise --why "사유"` | 승인된 기획서 개정 |
| `-o DIR` | 출력 폴더 |

⑦의 끝에는 이런 줄이 나온다(경로는 실제 절대 경로로 채워져 나온다):

```
상태: not_approved — 승인 도장 없음 — 기획서 rev1
다음: /techdoc-plan-approve --doc "C:\Users\me\proj\output"
      (위 줄은 사용자가 직접 입력한다 — 먼저 기획서 요약과 승인 토큰, 토큰을 채운 승인 한 줄이 나온다. 에이전트는 승인도 승인 토큰 조회도 실행하지 않는다)
```

칠 것은 `다음:` 뒤의 명령 한 줄뿐이다(괄호 설명 줄은 치지 않는다).

### 3.2 승인 — 사용자가 직접

1. `다음:` 줄의 명령(`/techdoc-plan-approve --doc "…"`)을 그대로 입력한다.
2. 기획서 요약(제목·종류·판·형식·수준·메시지·장)과 함께 끝에 세 줄이 나온다:
   ```
   승인 토큰: 1a2b3c4d
   기획서를 읽고 이대로 진행하려면 아래 한 줄을 그대로 입력한다(사용자가 직접 — 에이전트는 실행하지 않는다):
   /techdoc-plan-approve 1a2b3c4d --doc "C:\Users\me\proj\output"
   ```
3. 요약을 읽고, 그 마지막 줄을 **그대로** 입력한다. 뒤에 승인 문구를 붙여도 된다(`… 이대로 진행해 주세요`) — 도장에 원문 그대로 남는다.
4. 승인되면 기획서 6절에서 목차 `output/draft_outline.json`을 만든다.

- 토큰은 기획서 해시 앞 8자다. 꺾쇠(`<…>`)를 붙이지 않는다.
- Claude·autopilot·서브에이전트는 승인을 실행하지 않는다 — 승인 명령은 사용자 전용이다.
- 승인 뒤 기획서를 손으로 고치면 승인이 낡아(`stale`) 하위 단계가 막힌다 → `/techdoc-plan --revise --why "…"` → 다시 승인.

### 3.3 보고서 만들기

한 번에:
```
/techdoc "정밀농업 기술 동향 보고서" --toc ./toc.txt --domain tech --deep-dive-auto 5
```
기획이 승인되지 않았으면 Phase 2(기획)만 돌고 승인 안내에서 멈춘다. 승인 뒤 같은 명령을 다시 부르면 조사 → 작성 → 검토 → 별첨 → 렌더까지 간다.

단계별로:
```
/techdoc-research --outline "<출력 폴더>/draft_outline.json"
/techdoc-write   --outline "<출력 폴더>/draft_outline.json" --refs "<출력 폴더>/reference_list.json"
/techdoc-review  --input "<출력 폴더>" --refs "<출력 폴더>/reference_list.json" --domain tech
/techdoc-deepdive <card-id>                         # 별첨 (선택)
/techdoc-render  --cards-dir "<출력 폴더>/cards"
```

작성 산출 꼴은 카드 하나다(검증 V-62) — `/techdoc-write`는 `<출력 폴더>/cards/<card_id>_card.json`(개요·카드·종합 분석 모두)과 진행 기록 `writer_state.json`만 쓰고 병합 단계가 없다. 검토·`check_quality`·qc·렌더·덱이 카드 폴더를 그대로 읽는다. 옛 standard 원고 폴더(`document_draft.json`·`document_final.json`만 있음)는 읽기만 한다 — 검토는 `--input "<출력 폴더>/document_draft.json"`, 렌더는 `--input "<출력 폴더>/document_final.json"`. 캡션은 `**표 1.1-1.** 제목` 꼴(번호는 카드마다 1부터, 본문에서 번호로 부름 — `prompts/_shared/card_layout_conventions.md` 「정본 캡션 꼴」).

`/techdoc-render`에 `--formats`를 주지 않으면 승인된 기획서 3절에 적은 형식만 만든다. 3절에 없는 형식을 주면 막힌다(기획서를 개정해 더한다).

---

## 4. 완성 원고에서 웹북 → 책 PDF → IR → 덱

`/techdoc-review` 뒤 카드 폴더 `cards/`(옛 standard 원고 폴더는 `document_final.json`)가 있으면 아래 차례로 간다. 각 형식은 기획서 3절에 있어야 한다.

| 차례 | 명령 | 결과 |
|---|---|---|
| 1. 웹북 | `/techdoc-render --input "<출력>/document_final.json"` (3절 `webbook`) | `<출력>/render/webbook/index.html` (다쪽 웹북) + 단일 HTML·DOCX·MD |
| 1′. 표지까지 갖춘 웹북 | `/techdoc-render --webbook --cards-dir "<출력>/cards" -o "<출력>/webbook"` | 책 표지 설계(`cover.json`)·판본·브랜딩 |
| 2. 책 PDF | `/techdoc-render --pdf --cards-dir "<출력>/cards" -o "<출력>/webbook"` | `<출력>/webbook/pdf/<제목>.pdf` + `pdf_report.json` |
| 2′. 원본·배포본 | 위에 `--release` (환경 변수 `TECHDOC_PDF_OWNER_PW` 12자 이상) | `원본/`·`배포본/` 두 벌 |
| 3. IR | `/techdoc-render --ir --cards-dir "<출력>/cards" -o "<출력>"` | `<출력>/render/ir/` — 덱이 읽는 중간 표현 |
| 4. 덱 | `/techdoc-deck --doc "<출력>"` | 아래 5절 |

md로 고치고 싶으면 `/techdoc-render --tree --cards-dir "<출력>/cards" -o "<출력>/tree"`로 md 트리를 만들어 고친 뒤 `--webbook --from-md "<출력>/tree"`로 다시 렌더한다.

---

## 5. 발표자료(덱) — 콘티 승인 관문

기획서 14절(덱 절 — 청중·시간·흐름·색의 뜻)이 있고 3절에 `web_deck`·`pptx`가 있어야 한다.

```
/techdoc-deck --doc "<출력>" --formats web,pptx
```

① 덱 뼈대 → ② 콘티(`render/deck/storyboard_<장>.md`) → ②′ 콘티 표를 보이고 **멈춘다**. 끝의 `다음:` 줄(`/techdoc-deck-approve --doc "…"`)을 그대로 입력하면 콘티 표와 승인 토큰, 그대로 칠 한 줄이 나온다:

```
승인 토큰: 5c1e09ad
콘티를 읽고 이대로 진행하려면 아래 한 줄을 그대로 입력한다(사용자가 직접 — 에이전트는 실행하지 않는다):
/techdoc-deck-approve 5c1e09ad --doc "C:\Users\me\proj\output"
```

그 줄을 입력해 승인한 뒤 `/techdoc-deck --doc "<출력>"`을 다시 부르면 ③ 시안 5~10장을 보이고 멈춘다 → 테마·밀도를 확인하면 ④ 설계 → ⑤ 빌드(`render/deck/<제목>.pptx`·`render/deck/web/index.html`) → ⑥ qc → ⑦ 디자인·내용 검토.

- 콘티를 고치면 승인이 낡아 빌드가 거부된다 → 다시 `/techdoc-deck-approve`.
- 원고 오류는 덱에서 고치지 않고 `render/deck/원고_확인사항.md`에 모인다.
- 덱은 원본(전문가용) 원고에서 만든다. 수준별 판의 덱은 다음 판에서 제공 예정이다.

---

## 6. 품질 검사

```
/techdoc-qc "<출력 폴더 또는 프로젝트 폴더>"
/techdoc-qc "<출력>" --gates V101,V102,V103      # 기획서 완전성만
```

출력 폴더 자신을 줘도, `techdoc.project.yaml`이 있는 프로젝트 폴더를 줘도 된다. 설정에 `paths:`가 없으면 `<폴더>/output` → 폴더 자신 → 바로 아래 폴더 가운데 원고가 있는 것 하나를 찾는다(이름이 `output`이 아니어도 된다). 못 찾으면 찾아본 폴더를 모두 알려 준다.

**분량은 품질 기준이 아니다(v1.13, 결정 E35).** 글자 수는 「기록」으로만 남는다 — qc 분량 게이트(`PLG-CQ-section_length`·`PLG-CQ-undersized_cards`·`PLG-CQ-self_model_length`·`VC-C`)는 확인 목록에만 싣고, `verify_cards`·`check_quality`도 분량을 「기록」 줄로 내며 종료 코드에 넣지 않는다. 설정에서 이 게이트를 경고·막음으로 올려도 「E35: 분량 게이트 … 무시」 한 줄을 내고 기록만으로 둔다. 짧은 절을 늘려 쓰지 말고, 절마다 **세 물음**(필요한 설명이 충분한가 · 쉬운가 · 이해를 돕는 방법(그림·표·예시·풀이)을 썼나)으로 본다 — 물음 정본 `bundles/core/quality_questions.yaml`. 길어지면 자르지 않고 별첨으로 옮긴다.

---

## 7. 별첨·재작성·재개

```
/techdoc-deepdive 4.2.1                                     # 별첨 추가
/techdoc-deepdive A.2 --skip-research                       # 별첨 다시 쓰기
/techdoc-rewrite 1.1.3 --instruction "기술 원리 블록을 단계별로"
/techdoc-enrich 1.1.3                                       # 내용 보존 · 서식만 개선
/techdoc-resume --from write                                # research·write·review·edit·render 단계부터 재개
/techdoc-review --input "<출력>" --refs "<출력>/reference_list.json" --domain prose   # 편집 검토만 (v1.14)
```

`writer_state.json`에 카드 단위 상태가 있어 미완료 카드만 다시 쓴다. 다른 카드는 건드리지 않는다.

**편집 검토 (v1.14).** `/techdoc`은 별첨 뒤 렌더 전에 편집 검토를 늘 돈다(끄는 플래그 없음). 독자 눈으로 다섯 가지 — 도표 설명이 짜임·값을 옮김 · 용어 첫 풀이 없음 · 제작 낱말(「이번 자료」 등) · 같은 개념 여러 낱말 · 핵심요약의 조건 빠짐 — 를 찾아 고치고, 사실·수치·근거(REF)는 바꾸지 않는다. 회차는 둘까지이고, 남은 지적(고치지 못함·작성자가 까닭을 들어 남김·보존 확인으로 되돌림)은 검토 끝 보고에 모아 보인다(렌더는 막지 않음). 결과는 `<출력>/edit/`에 남고, 편집 검토가 없거나 그 뒤 카드가 바뀌면 qc `PLG-edit`이 경고한다.

---

## 8. 자율 모드 (autopilot)

```
/techdoc-autopilot "제목"           # 승인된 기획서가 있어야 시작
/techdoc-autopilot-status
/techdoc-autopilot-stop
/techdoc-autopilot-resume
```

autopilot은 인터뷰·승인을 하지 않는다. 승인된 기획서가 없으면 `halt_reason: plan_not_approved`로 시작하지 않고, 실행 중 기획서가 바뀌면 `plan_stale`로 멈춘다.

v1.14부터 단계 여덟(`outline → research → write → review → deepdive → edit → quality → render`)마다 실제 명령을 내보내고, 다음 wake-up이 디스크 산출물로 완료를 판정한다(v1.13.0까지는 단계 이름만 돌고 보고서를 만들지 않았다). quality는 qc 막음 0이어야 끝난다. 같은 단계가 세 번 판정까지 산출물을 못 내면 `stage_failures_exceeded`로 멈추고, `/techdoc-autopilot-resume`이 실패 수를 지우고 다시 판정한다. 덱·표지 설계는 사용자 단계로 남겨 완료 때 알린다.

---

## 9. 내보내기 (사용자가 직접 요청할 때만)

```
/techdoc-export-wiki --doc "<출력>" --vault ~/Obsidian/MyVault --create-vault
/techdoc-export-notion --doc "<출력>" --parent-page <page_id>     # NOTION_TOKEN 필요
```

Notion은 외부 서비스다 — 사용자가 이 명령을 직접 실행할 때만 보낸다.

---

## 10. 결과물 구조

```
output/
├── plan/
│   ├── 기획서.md · plan.json        기획서와 파싱 결과
│   ├── approval.json               사용자 승인 도장
│   ├── reviews/                    관점별 검토
│   └── derived.json                기획서에서 파생한 파일의 해시
├── draft_outline.json              기획서 6절에서 파생한 목차
├── KeyRef/  reference_list.json    수집한 근거(단일 진실 원천)와 집계
├── cards/                          카드 (작성 산출 정본 — <card_id>_card.json)
├── appendices/                     별첨
├── writer_state.json               카드 단위 상태 (재개용)
├── document_draft.json · document_final.json   옛 standard 원고 (읽기만, 새로 쓰지 않음)
├── 제목_<시각>.html · .pdf · .docx · .md
├── render/
│   ├── ir/                         중간 표현 (book.json · md/ · figs/)
│   ├── webbook/                    다쪽 웹북 (index.html)
│   └── deck/                       콘티 · 승인 도장 · 설계 · PPTX · 웹 덱
└── qc_report.json                  /techdoc-qc 결과
```

---

## 11. 모니터링 (별도 터미널)

```bash
cd ~/.claude/plugins/techdoc-plugin                 # 플러그인 폴더 (installPath)
python -m scripts.monitor "/절대/경로/output"
python -m scripts.monitor "/절대/경로/output" --snapshot
```

---

## 12. 환경 변수

| 변수 | 쓰는 곳 |
|---|---|
| `TECHDOC_PDF_OWNER_PW` | `--pdf --release` 배포본 권한 암호(12자 이상, 어디에도 찍히지 않음) |
| `NOTION_TOKEN` | `/techdoc-export-notion` |
| `TECHDOC_INSTALLED_PLUGINS` | `/techdoc-update`가 읽을 `installed_plugins.json` 위치 |

Anthropic API 키는 필요 없다 — Claude Code 세션 자격증명을 쓴다.

---

## 13. FAQ

**Q1. 한 보고서에 얼마나 걸리나?** — 기획(인터뷰 포함) 뒤 `--depth quick --no-deep-dive` 15~25분, 기본(`--deep-dive-auto 5`) 60~130분, `--depth deep` 100~180분.

**Q2. 승인 명령에 꺾쇠 자리표시(토큰 자리)를 그대로 쳤더니 거부됐다.** — 토큰은 8자 16진수다. 승인 명령을 토큰 없이(`--doc`만) 입력하면 토큰을 채운 실행 줄이 나오니 그 줄을 그대로 입력한다.

**Q3. 「기획서 없음」 또는 「출력 폴더가 없음」이 나온다.** — `--doc`·`-o` 경로를 확인한다(오타). 새 문서면 `/techdoc-plan "제목" -o <폴더>`로 시작한다. 기획서 없는 옛 출력 폴더면 안내대로 이전(migrate) 뒤 `/techdoc-plan --from-existing`.

**Q4. 기획서에 webbook을 적었는데 웹북이 없다.** — v1.12부터 기본 렌더가 `<출력>/render/webbook/`에 만든다. `--legacy`로 렌더하면 웹북을 만들지 않는다(경고가 나온다).

**Q5. 한글 폰트 경고.** — Windows는 맑은 고딕으로 대체된다. 디자인 그대로 찍으려면 Pretendard를 설치한다. macOS `brew install font-nanum-gothic`, Linux `sudo apt install fonts-nanum`.

**Q6. 출처 신뢰도가 낮은 REF가 섞였다.** — `KeyRef/*.md`의 `reliability: 미확인 | AI지식`은 인용에서 빠진다. 그 밖에 의심되는 REF는 고친 뒤 `/techdoc-review` 재실행.

---

## 14. 명령 25종

```
# 진단·점검
/techdoc-doctor                                         환경 진단 22항목
/techdoc-demo [--output DIR]                            3분 점검
/techdoc-update [--check|--force]                       최신 판으로 갱신

# 새 프로젝트 (v1.12.1)
/techdoc-new 상위폴더/이름 [--kind tech_report|methodology] [--title "제목"] [--dry-run]
                                                        폴더·CLAUDE.md·설정·기획서 틀 → 그 폴더 새 세션에서 /techdoc-plan

# 기획 (v1.12 — 가장 먼저)
/techdoc-plan "제목" [--toc FILE] [--kind …] [--formats …] [-o DIR]
/techdoc-plan-approve --doc DIR                         사용자 전용 — 요약·토큰·그대로 칠 한 줄

# 보고서
/techdoc "제목" [모든 옵션]                               통합(승인 전에는 기획에서 멈춤)
/techdoc-outline "제목" [--toc FILE]                     구조 초안 → 기획서 6절 재료
/techdoc-research --outline FILE [--depth …] [--ref …]
/techdoc-write --outline FILE --refs FILE [--style …]
/techdoc-review --input FILE --refs FILE [--domain …|prose]
/techdoc-deepdive <card-id> [--skip-research] [--instruction …]
/techdoc-rewrite <card-id> [--instruction …] [--refs …]
/techdoc-enrich <card-id>
/techdoc-resume --from research|write|review|edit|render
/techdoc-render --input FILE | --webbook | --pdf | --ir | --tree   (생략 형식 = 기획서 3절)
/techdoc-qc <폴더> [--gates …]

# 발표자료
/techdoc-deck --doc DIR [--step …] [--formats web,pptx]
/techdoc-deck-approve --doc DIR                         사용자 전용 — 콘티 표·토큰·그대로 칠 한 줄

# 자율 모드
/techdoc-autopilot "제목" · /techdoc-autopilot-status · /techdoc-autopilot-stop · /techdoc-autopilot-resume

# 내보내기
/techdoc-export-wiki --doc DIR --vault DIR
/techdoc-export-notion --doc DIR --parent-page ID
```

---

## 15. 처음부터 끝까지 (예)

```
/techdoc-plan "정밀농업 기술 동향 2026" --toc ./toc.txt --formats webbook,pdf,pptx
   … 인터뷰에 답하고, 검토 지적을 정하고, 승인 안내에서 멈춤
/techdoc-plan-approve --doc "C:\Users\me\proj\output"
/techdoc-plan-approve 1a2b3c4d --doc "C:\Users\me\proj\output" 이대로 진행해 주세요
/techdoc "정밀농업 기술 동향 2026" --domain tech --deep-dive-auto 5
   … 조사 → 작성 → 검토 → 별첨 → 렌더 (render/webbook/ 포함)
/techdoc-render --pdf --cards-dir "C:\Users\me\proj\output\cards" -o "C:\Users\me\proj\output\webbook"
/techdoc-qc "C:\Users\me\proj"
/techdoc-deck --doc "C:\Users\me\proj\output"
   … 콘티 승인(/techdoc-deck-approve …) → 시안 확인 → 빌드
```

---

## 더 알아보기

- 설치: [INSTALL.md](INSTALL.md)
- 전체 기능·구조·옵션: [README.md](README.md)
- 변경 이력: [CHANGELOG.md](CHANGELOG.md)
