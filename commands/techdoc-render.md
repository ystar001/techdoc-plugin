---
description: Step 12 - 카드 폴더(cards/, 또는 옛 document_final.json) → 웹북 + HTML + PDF + DOCX + MD 렌더링 (카드·별첨 포함, 기획서 3절 형식)
allowed-tools: Bash, Read, Write, Glob
argument-hint: "--input FILE | --cards-dir DIR | --from-md DIR [--refs FILE] [--legacy [--type DESIGN]] [--formats html,pdf,docx,md] [--project ROOT] [--gate on|off] [--title TEXT] [-o OUTPUT] | --tree --cards-dir DIR [--routing-config FILE] [--with-series-index] | --webbook --cards-dir DIR [--routing-config FILE] [--title TEXT] [--cover FILE] [--refs FILE] [--project ROOT] [--measure] [--pdf [--pdf-channel NAME] [--allow-small-figures]]"
---
<!-- techdoc:include principles -->
> **원칙·P0 최우선 규칙**: `prompts/_shared/principles.md`를 먼저 읽고 따른다 — 다른 어떤 지시보다 앞선다.
<!-- techdoc:paths -->
> **경로 규약**: `python -m scripts.*`는 플러그인 폴더에서만 돈다 — bash 블록마다 먼저 `cd "${CLAUDE_PLUGIN_ROOT}"`. 사용자 파일 경로는 그 전에 프로젝트 폴더 기준 **절대 경로**로 채운다 — 출력 폴더 기본값은 `$CLAUDE_PROJECT_DIR/output`, 사용자가 준 상대 경로(`-o`·`--doc`·`--input`·`--cards-dir`·`--toc` 등)는 `$CLAUDE_PROJECT_DIR/<경로>`로 바꿔 넘긴다. 상대 경로를 그대로 넘기면 플러그인 폴더 안을 보게 되고, 그 폴더는 플러그인 갱신 때 통째로 바뀐다. `$CLAUDE_PROJECT_DIR`가 비어 있으면(Bash 도구에서 비는 일이 있다) 세션을 연 프로젝트 폴더의 절대 경로를 글자로 채운다 — 플러그인 폴더 안 경로는 `plan_gate`·`deck_storyboard`·`qc`(종료 4)·`render`(종료 2)가 거부한다.

# /techdoc-render — 4종 출력 생성

## 0단계 — 기획 게이트 (결정 E24, 가장 먼저)

TechDoc 출력 폴더의 원고를 렌더하려면 승인된 최신 기획서가 있고, 만들 형식이 기획서 3절(산출 형식)에 있어야 한다. `$SRC_DIR` = `--cards-dir`·`--from-md` 폴더 또는 `--input` 파일이 있는 폴더, `$FORMATS` = 만들 형식(`--webbook` → `webbook`, `--pdf` → `webbook,pdf`, `--tree`·`--ir` → `md`, 그 밖에는 사용자가 준 `--formats` 값). 단일파일 렌더에서 사용자가 `--formats`를 주지 않았으면 `$FORMATS`를 비워 둔다. 그러면 게이트가 기획서 3절 매체에 맞는 형식(`webbook,html,pdf,docx,md` 가운데)을 정해 `렌더 형식(기획서 3절에서): …` 줄로 알린다. 렌더에도 `--formats`를 넘기지 않으면 `render.py`가 같은 형식을 만든다.

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.plan_gate check --doc "$SRC_DIR" --stage render ${FORMATS:+--formats "$FORMATS"}
```

- **실패면 이 명령의 다른 단계를 실행하지 않고 이유와 next_command만 보고**한다 — 출력의 `plan_gate <단계>: <이유>` 줄과 `다음:` 줄을 그대로 사용자에게 전하고 멈춘다(종료 1 막음 · 2 기획서 없음 · 4 설정 오류). 막힌 채로 아래 단계를 「일단」 진행하지 않는다.
- 게이트를 끄는 플래그·환경 변수는 없다. 승인 도장은 사용자가 `/techdoc-plan-approve`를 직접 입력할 때만 찍힌다 — 이 명령과 서브에이전트는 승인을 실행하지 않고, 승인 토큰을 셈하거나 옮겨 적지 않는다(P0-14).
- 승인 뒤 목차(`draft_outline.json`)는 `python -m scripts.plan_gate outline --doc <출력 폴더>`가 기획서 6절에서 만든다. 손으로 고친 목차는 낡음(`stale`)으로 거부되니 목차를 바꾸려면 기획서를 개정한다.
- **기존 원고(legacy)**: 기획 흔적이 있는 `plan/`이 없고 원고(`writer_state.json`·`draft_outline.json`·`document_final.json`·`cards/*_card.json`)만 있는 폴더는 내용을 바꾸지 않는 이 변환이 통과한다 — 종료 0, `plan_gate …: legacy`, 보고 첫 줄 `plan: legacy — 기존 원고, 새 작업 전 migrate 권장 — <이전 안내>`. 기획 흔적(`plan/` 아래 기획서·검토·예비 조사 등)이 생기면 전체 게이트가 적용된다.
- 외부 원고(입력 폴더에서 위로 프로젝트 경계까지 `writer_state.json`·`draft_outline.json`·기획 흔적이 있는 `plan/`이 없음)의 형식 변환은 게이트 밖이다 — 종료 0, `plan_gate render: external`. `render.py`도 같은 판정을 스스로 하고 보고 첫 줄에 `plan: external` 또는 `plan: approved rev<N>`을 남기며, 막히면 아무것도 만들지 않고 종료 5.

`scripts/render.py` 오케스트레이터가 수행. **v1.12-d4부터 입력을 먼저 중간 표현 IR(`<출력>/render/ir/`)로 만들고 HTML·PDF·DOCX·MD가 모두 IR을 읽는다**(설계 Q6). 카드·별첨 자동 포함.

- **HTML** — **혼자 서는 한 파일**(파일만 옮겨도 그대로). 웹북과 같은 md 변환·CSS(값은 모두 토큰), 인용은 저자-연도 링크 → 같은 파일 끝 참고문헌. 차트는 인라인 SVG, 도표(mermaid)·수식(MathJax)은 빌드 때 동봉 라이브러리로 인라인 SVG로 미리 그리고, 그림 파일은 data URI — 스크립트·외부 경로 없음. 브라우저(Playwright)가 없을 때만 동봉 mermaid·MathJax를 `<출력>/assets/vendor/`로 복사해 브라우저에서 그리고 stderr로 한 줄 알린다
- **PDF** — IR 웹북(`<출력>/render/webbook/`, webbook 형식도 함께면 `<출력>/render/webbook_print/`)을 인쇄한 책 조판 PDF(아래 `--pdf`와 같은 판면·프로필·책갈피 3단·쪽 표지·`pdf_report.json` 점검, 지적이 있으면 종료 1). playwright가 없거나 Chromium 131 미만이거나 인쇄하지 못하면 다른 형식은 그대로 만들고 **종료 2**(「Chromium 131+ 또는 `--legacy`」 안내). 색은 같은 실행의 `--theme`·`design.theme`과 무관하게 중립 `light`(d1 결정)
- **그림 파일** — IR을 만들 때 장 md 기준(편집된 md는 그 장 폴더 → md 루트, 카드는 카드 폴더, `document_final.json`은 입력 폴더·`cards/`)으로 찾아 `render/ir/figs/<내용 해시>_<이름>`에 품는다. HTML·DOCX·웹북(`assets/figs/`)이 모두 여기서 읽는다. 못 찾은 경로는 바꾸지 않고 알린다
- **DOCX** — IR md 구조 그대로(F84①): 제목 단계, 표(머리 행 반복·머리 칸 음영·colspan·rowspan 병합 칸), 중첩 목록·번호 목록(목록마다 1부터), 인용, 코드, 상자 5종(왼쪽 선 + 제목), 캡션, 그림(차트 SVG·mermaid는 Playwright로 PNG, 이미지 파일은 그대로), 수식(동봉 MathJax로 그린 그림, 대체 글 = LaTeX 원문 — 못 그리면 원문 글), Word 차례 필드(열 때 갱신), 바닥글 쪽 번호(표지·차례 구획 로마 숫자, 본문 구획 1부터), 저자-연도 인용 → 참고문헌 항목 책갈피 링크, 참고문헌 절(발췌 전문). 그림을 못 넣으면 **버리지 않고** 「[그림을 넣지 못함: 사유]」 + 도표 원문 코드 + 캡션을 남기고 stderr로 알린다. 같은 IR이면 같은 바이트(zip 시각·core properties = `SOURCE_DATE_EPOCH` 또는 IR 원천 해시)
- **MD** — IR 장 md 그대로(앞에 책 제목). 참고문헌 목록이 있으면 인용만 독자 표기 평문 `(지은이, 연도)`로 바꾸고 끝에 참고문헌 절. 코드·차트 명세 펜스 안은 원고 글자 그대로
- 글꼴·크기·색은 토큰(`--project` 설정 층 · 테마 `--theme` → 설정 `design.theme` → `light`, 웹북과 같은 우선순위). `design_templates/`는 쓰지 않는다(F92)
- **옛 경로는 `--legacy`** (v2.0에서 제거) — `document_final.json` → `design_templates` HTML → PDF·DOCX(HTML 평문)·MD. 옮길 때는 플래그만 빼면 된다(파일 이름 규칙 같음)

## 입력 분석
- `--input FILE` (document_final.json 또는 document_draft.json) — 또는 `--cards-dir DIR`(카드 JSON)·`--from-md DIR`(편집된 md 트리) 중 하나. 셋 다 IR로 간다
- `--legacy` (옵션) — 옛 단일파일 경로(`--input`만). v1.12에서 남기고 v2.0에서 없앤다
- `--type DESIGN` — 디자인 템플릿 이름. `--legacy`에서만 쓰인다(기본 경로에서는 경고 한 줄)
- `--refs FILE` (옵션, 참고문헌·각주 생성용)
- `--formats LIST` — 생략하면 승인된 기획서 3절 매체에 맞는 형식만 만든다(후보 `webbook,html,pdf,docx,md`: webbook → **다쪽 웹북**(`<출력>/render/webbook/index.html`)·html·docx·md, pdf → pdf·docx·md). 기획서가 없는 원고(legacy·외부)는 `html,pdf,docx,md` 그대로(웹북은 `--formats webbook`을 주면). 직접 준 형식이 3절에 없으면 게이트가 막는다(종료 5). 이 렌더가 만들지 않는 형식(`pptx`·`web_deck`)은 건너뛰되 stderr로 까닭(덱은 `/techdoc-deck`)을 알린다
- `-o DIR` (기본: `$CLAUDE_PROJECT_DIR/output`)
- 입력 파일·폴더가 없거나 TechDoc 원고 JSON이 아니면 아무것도 만들지 않고 한 줄(`오류: 입력 파일 없음 — <절대 경로> (…)`)로 알린 뒤 종료 2. 그 줄을 그대로 전한다
- `--gate on|off` (기본 on, v1.12-c2 F89·F80①) — 웹북·HTML·PDF·DOCX를 만들기 전에 **서지 게이트 V68·V8·V13·V45·V92**를 돈다. **v1.12부터 기본으로 켜져 있다 — 막히면 원고를 고치거나 `--gate off`**(이전 판에서 렌더되던 원고도 수식 속 인용 번호·범위/발췌 속 목록 밖 번호·`[REF-n](…)`가 있으면 막힐 수 있다). 막음 수준 지적이 있으면 렌더하지 않고 종료 1 + 지적 표, 경고는 표만 내고 진행한다. 수준은 `/techdoc-qc`와 같은 설정(`--project`의 `techdoc.project.yaml` — 문서 종류·시리즈가 V68을 막음으로 올릴 수 있다)을 따른다. 목록에만 있고 안 쓰인 문헌(V8 고아 REF)은 참고문헌 쪽이 쓰인 문헌만 싣기에 렌더에 영향이 없어 뺀다. V92는 `[REF-n](…)` 뒤 괄호·수식 속 번호·범위/발췌 속 목록 밖 번호를 잡는다. 참고문헌 목록이 없으면 건너뛰고, `md`만 낼 때와 `--tree`·`--ir`에는 돌지 않는다. `off`는 이 점검만 끈다
- `--measure` (`--webbook` 전용, v1.12-c4 F91) — 웹북을 만든 뒤 실제 브라우저(Playwright)로 도표(mermaid)·차트 SVG의 가장 작은 글자 크기를 화면 400·1280px에서 재어 `<출력>/figure_report.json`에 쓴다(게이트 `PLG-FIG-web_min_text`). `web.size.diagram_min`(11px) 미달은 글자를 줄이거나 숨기지 않고 실패(종료 1)로 보고하며, 브라우저가 없으면 종료 2. 좁은 화면의 그림은 줄이지 않고 좌우로 밀어 본다.
- `--pdf` (v1.12-d1 F90) — 웹북(`--cards-dir`·`--from-md`)을 만든 뒤 그 HTML을 IR 순서로 이어 **책 조판 PDF** `<출력>/pdf/<제목>.pdf`를 찍는다(`--webbook`을 함께 적지 않아도 웹북을 먼저 만든다). 판면·글자(본문 10.5pt·표·캡션 9.5pt·주 8.5pt·최소 7pt·A4 거울 여백·글 폭 178mm·양끝 맞춤)는 토큰, 쪽 구성은 `--project` 설정 `kind`의 프로필 `bundles/kinds/<kind>/pdf_profile.yaml` — 기본 `tech_report`는 빈 쪽·간지 없음, `methodology`는 부·간지 홀수(오른쪽) 시작·반표제지(장은 아무 쪽, `recto_level: chapter`로 장 층까지). 분권(`<제목>_<n>권.pdf`, 글은 자르지 않음) 쪽 수는 분야·시리즈 층 프로필이 준다. 장 첫 쪽엔 머리글 없음. 못 그린 도표는 stderr로 알리고 종료 1. 책갈피 3단(부·장·절)·앞붙이 로마 숫자 쪽 표지·`TwoPageRight`·제목 메타가 붙고, 조립 뒤 다시 잰 `pdf/pdf_report.json`(본문 pt·Type3 글자의 쪽·글자·장 시작 면·잘린 글자·합성 기울임 등)을 보고한다. 종료 코드(검증 V-03): **배포 막음**(잘린 글·판면보다 넓은 요소 — 쪽·선택자·폭·잘린 그림 글·못 그린 도표·두 쪽에 걸친 그림·로컬 파일 링크)이나 **실패**(그림 하한 미달 Q8-064)면 1, **경고**(합성 기울임·Type3·장 시작 면·제목 메타·넓은 표 칸 안 끊기)만이면 0, 브라우저 없음·Chromium 131 미만은 종료 2. 판면보다 넓은 표는 그 표만 90° 돌린 한 쪽, 안 되면 그 표만 칸 안 끊기(경고) — 책 전체를 줄이지 않는다(V-01). Type3 글자가 남으면 보고의 처방(글꼴 설치·토큰 `print.font.symbol`, 안 되면 원고에서 ㎡ → m²)을 사용자에게 전한다(V-60). 색은 웹북 테마와 무관하게 중립 light. 원본·배포본 두 벌은 `--release`(아래).
- `--pdf-channel NAME` (`--pdf` 전용, 기본 `chromium`) — 인쇄 브라우저(예: `msedge`). `@page` 여백 상자(머리글·쪽번호)를 지원하지 않는 판이면 실패한다(`/techdoc-doctor`가 판을 알린다)
- `--allow-small-figures` (`--pdf` 전용, v1.12-d3 F91) — 그림 실측 배치: 1회차 인쇄에서 그림(mermaid·차트)마다 인쇄된 최소 글자 pt를 재서 흐름, 아니면 한 쪽·90° 돌림 가운데 하한 `print.size.min`(7pt)을 지키는 자리(둘 다 되면 바로 선 한 쪽)에 둔다(쪼개지 않음, 캡션도 함께; `print.size.small` 미만은 `figures_below_small` 목록). 실패 문구는 원고에서 고치는 길(방향 바꾸기·두 그림으로 나누기·글 줄이기)을 알린다. 어디서도 못 지키면 **줄이지 않고 그대로 찍고 실패**(`pdf_report.json` `figures_below_min`, stderr, 종료 1) — 이 플래그는 그 실패만 경고로 낮춘다. 그림 글자는 본문 글꼴 토큰(`font.body`) 그대로(다르면 `figure_fonts_off`), `/techdoc-doctor`가 토큰 첫 글꼴 미설치를 경고한다
- `--release` (`--pdf` 필수, v1.12-d2 F90) — `--pdf` 결과를 `<출력>/원본/<이름>.pdf`(d1 산출 그대로)와 `<출력>/배포본/<이름>.pdf`(pypdf AES-256 권한 암호: 인쇄·고품질 인쇄·접근성 추출만 허용, 편집·글 복사·주석·양식·쪽 조립 막음, 열기 암호 없음)로 낸다. 폴더 이름은 설정 `render.release_dirs`(`original`·`distribution`). **권한 암호는 환경 변수 `TECHDOC_PDF_OWNER_PW`(12자 이상)로만** 받으며, 없거나 짧으면 빌드 전에 종료 1(값은 stdout·stderr·보고·로그 어디에도 찍지 않는다). 점검(쪽 수·책갈피·링크 같음, 권한 표 그대로)은 `release_report.json`. **원본은 늘 만든다** — 배포 막음 지적이나 배포본 점검 어긋남이 있으면 배포본만 만들지 않고 종료 1(지적마다 무엇·어디·고칠 길을 그대로 사용자에게 전한다), 경고만이면 두 벌을 만들고 `release_report.json`의 `warnings`(Q8-064 그림 하한 실패는 두 벌을 만들되 종료 1, `failures` 칸에 따로 — 사용자에게 실패로 전한다)·`pdf_report`·`qc_report`(없으면 「qc 보고 없음」 경고 — 배포 전 `/techdoc-qc`)에 싣고 종료 0. 막힌 빌드에서 남은 이전 배포본은 지우지 않고 `stale_distribution`으로 알린다(배포하지 말라고 전한다). 분권이면 권마다 두 벌(이번 빌드 산출물만, 전부 성공해야 내놓음). 이 도구가 이전에 낸 옛 권만 매니페스트 `.techdoc_release.json`으로 확인해 치우고 `release_report.json`의 `removed`에 남긴다(비슷한 이름의 사용자 파일은 둠; 폴더 안 순수 `.pdf` 이름이 아닌 항목은 건너뛰고 `skipped_manifest_entries`로 알림; 이번 산출물과 이름이 정확히 같은 파일은 덮어씀; 이번 실행이 만든 파일은 대소문자·8.3 별칭으로도 지우지 않음; `원본/`·`배포본/`이 junction/심볼릭 링크면 정리는 그 대상 안에서 일어남). AES가 난수를 쓰므로 배포본 바이트는 실행마다 다르다(점검 값은 결정적)
- `--stamp-org NAME` (`--release`와 함께, 암시) — 배포본에만 기관 이름 워터마크. PyMuPDF(core 의존)가 없으면 `pip install pymupdf` 안내와 함께 종료 1
- `--project ROOT` (옵션, v1.12 F92) — 디자인 토큰 층을 읽을 프로젝트 루트(`techdoc.project.yaml`). 본체 토큰(`bundles/core/tokens*.yaml`) 위에 문서 종류·분야·시리즈·프로젝트(`design.tokens`) 토큰을 겹쳐 **단일파일 HTML 인라인 색·PDF 여백·DOCX 색·글자 크기**와 웹북에 쓴다. 설정의 `design.theme`이 모르는 이름이거나 토큰 파일이 잘못되면 오류로 멈춘다(종료 2). `--tree`에는 쓰이지 않는다는 경고 한 줄. v1.12-d4부터 단일파일 기본 경로(IR)의 HTML·PDF·DOCX는 값을 토큰에서만 읽고 테마도 설정 `design.theme`을 따른다. `design_templates/` CSS는 `--legacy`에만 남으며 토큰을 읽지 않는다(v2.0에서 경로째 제거)

### 트리 디렉토리 출력 (--tree, F15·F17)
- `--tree` — 단일파일 대신 config 기반 트리 디렉토리 출력 (`--input` 대신 `--cards-dir` 사용)
- `--cards-dir DIR` — 입력 카드 JSON 디렉토리 (`*_card.json`)
- `--routing-config FILE` — 카드 ID → Part 라우팅 config (기본 `DEFAULT_ROUTING`; 프로젝트별 교체로 도메인 Part·카테고리·시리즈 라벨 지정)
- `--with-series-index` — 시리즈 폴더 INDEX 강제 (기본: F17 — 단일 카드 시리즈는 INDEX 생략)

출력: `Part-*/` 디렉토리 + (2+ 카드) 시리즈 하위폴더 + 부분별 INDEX + 최상위 표지·TOC INDEX. split 카드(L1/L2/L3)는 부모당 1파일 병합.

### 웹북 출력 (--webbook, F52)
- `--webbook` — 카드 디렉토리를 file:// 정적 **다중 페이지 HTML 웹북**으로 출력 (`--input` 대신 `--cards-dir` 사용)
- `--cards-dir DIR` — 입력 카드 JSON 디렉토리 (`*_card.json`)
- `--from-md DIR` — 입력을 편집된 md 디렉토리로 (**md 왕복 편집**, F51 — `--tree` 산출물을 편집 후 재렌더)
- `--routing-config FILE` — Part 라우팅 config (트리와 동일)
- `--title TEXT` — 표지 제목 (기본 "기술보고서")
- `--variant full|general` — 판본 (general은 `formal_section` 카드 제외, F36·F43)
- `--exclude-config FILE` — 판본 제외 규칙 JSON(`techdoc-exclude/1`: `cards`·`sections`·`appendix_letters_excluded`·`text_patches`·`badge`, F62). `--variant general`에서만 적용되며 뺀 카드·절·패치 건수를 출력한다(제외가 하나도 없으면 경고). routing config의 `chapters`(`{장 id: 라벨}`)는 사이드바·목차·트리·IR의 장 층 라벨
- `--doc-version TEXT` · `--edition TEXT` — 표지 버전·판본 배지 (F43)
- `--term-map FILE` — 용어 한글화 토큰맵 JSON (영문 sec제목·jargon → 한글, F29)
- `--theme light|green|premium|slate` — 디자인 테마 (기본 light=중립 라이트, green=그린 리포트). 색 팔레트만 교체, 구조 공유. 옛 이름 `classic`은 `green`의 별칭으로 계속 받는다(v1.11.0부터 기본이 light — 예전 모양이 필요하면 `--theme green`)
- `--logo FILE` · `--subtitle TEXT` · `--institutions "a,b,c"` — 표지 브랜딩(로고 이미지·영문 부제·기관 배지), 전 테마 공통
- `--cover FILE` — **책 표지 설계**(JSON·YAML, v1.12). 모티프·배치·팔레트·머리말·한 줄 문구·지은이·날짜·그림. 없으면 제목·목차 낱말로 표지를 제안한다. 책 PDF(`--pdf`) 표제지에도 쓰인다 — 제목·부제·기관·해·판(「원본」, `--release`의 배포본 사본만 「배포본」)·판 번호, 없는 칸은 비움(v1.12.1, 검증 V-09)
- `--project ROOT` — 디자인 토큰 층(v1.12 F92). 시리즈·프로젝트 토큰이 웹북 치수·테마 색·표지 팔레트(`cover.*`)를 덮는다. `--theme`이 없으면 설정 `design.theme`, 그것도 없으면 `light`
- `--refs FILE` — 참고문헌 목록 `reference_list.json`(v1.12-c1, F89·F83④). 없으면 설정 `paths.references` → 입력 폴더·그 위 두 단계의 `reference_list.json` 순으로 찾는다. 찾으면 본문 인용 `[REF-xxx]`를 **저자-연도 `(지은이, 연도)` 링크**로 바꾸고 맨 끝에 **참고문헌 쪽 `references.html`**(쓰인 문헌만, APA 7 순서 영문 → 국문, 앵커 `#ref-<번호>`, 발췌는 접은 상자)을 싣는다. 독자에게 REF 번호는 보이지 않는다. 옛 번호 꼴이 필요한 프로젝트는 설정 `render.citation: ref_number`. 못 찾으면 경고하고 원고 번호 꼴 그대로 둔다

출력: `index.html`(**책 표지만** — 본문·목차·통계·사이드바 없음) + `contents.html`(목차·분량 통계) + `Part-*/<card_id>.html`(Part별 카드/병합 페이지) + `assets/`(`webbook.css` 기본 층·`webbook-reader.css` 읽기 층·`webbook.js`·`search.js`·`search/{manifest.js,NN.js}` 전문 색인·쓰는 쪽이 있을 때 `vendor/{mermaid,mathjax}`). 수식 `$$…$$`·`$…$` 보호 후 MathJax 렌더(F38), fenced ```mermaid → `<pre class="mermaid">` `<br/>` 보존(F48), 2단 중첩 리스트(F26). 단일파일 render와 독립(opt-in).

본문 쪽 (v1.12, F93 부분 대응 — 카드·md 두 입력 모두 IR을 거쳐 렌더):
- **전문 검색** — 쪽 전문을 자르지 않고 색인, 검색창을 처음 쓸 때 조각을 불러온다. 결과는 제목·소제목·문맥 한 줄, 누르면 그 쪽의 첫 자리로(`/`·Ctrl+K로 검색창).
- **경로**(부 › 장 › 절 — 장은 routing `chapters` 라벨이 있을 때) · 오른쪽 **「이 페이지」** 레일(h2·h3).
- **상자 5종** — 카드 본문에 `!!! 정의 "제목"` 꼴(정의·주의·수식·핵심·예시, 내용은 4칸 들여쓰기)로 쓰면 상자로 렌더(class는 `definition`·`caution`·`formula`·`key`·`example`).
- **글자 단계** — 본문 > 표 = 캡션 = 그림(토큰 `web.size.body` > `web.size.small`). 그림·표 옆 캡션 줄이 캡션 — 원고에는 qc가 읽는 꼴 `**표 1.1-1.** 제목`으로 쓴다(`prompts/_shared/card_layout_conventions.md` 「정본 캡션 꼴」, 기울임 `*캡션*` 줄은 렌더가 카드 시각 필드에서 만드는 꼴이다).
- **오프라인** — mermaid·MathJax는 플러그인 동봉본(`techdoc_core/renderers/assets/vendor/`)을 복사해 쓴다. CDN을 부르지 않는다.
- `--from-md`에서 같은 부에 같은 장 id md가 둘이면 내용을 버리지 않고 오류(종료 2)로 멈춘다.
- **인용(v1.12-c1)** — 원고·IR의 `[REF-xxx]`는 그대로 두고 렌더 때만 바꾼다: `[REF-001]` → `(Kim, 2020)`, 2명 `(Kim & Lee, 2020)`·`(김철수·이영희, 2020)`, 3명 이상 `(Kim et al., 2020)`·`(김철수 외, 2020)`, 지은이 없으면 단체 지은이(`institution`) → 제목 앞부분, 연도 없으면 `n.d.`·`연도 미상`, 같은 지은이·해는 `2020a`·`2020b`, 여러 건은 `;`. 범위 `REF-205~208`·줄여 쓴 목록 `REF-136·144`도 펼친다. markdown 변환 전에 자리표시로 바꾸므로 `[REF-852](16.5절)`이 링크로 삼켜지지 않는다(F80②). `--from-md`도 같다. 참고문헌 목록에 없는 번호(본문·발췌)는 번호 대신 「[출처 미확인]」로 보이고 목록을 stderr로 경고한다. 링크 글자 속 번호도 바꾸고(링크 대상 유지), `(REF-001, p. 3)` → `(Kim, 2020, p. 3)`. 코드 안은 원고 글자 그대로, 수식 속 번호는 바꾸지 않고 경고한다.

#### 책 표지 설계 (v1.12) — `--webbook`이면 렌더 전에 먼저 한다

첫 페이지는 일반 책처럼 표지만 둔다. 표지는 **책 내용과 어울려야** 하므로 렌더 전에 Claude가 설계한다.

1. 사용자가 `--cover`를 주었으면 그 파일을 쓴다(이 단계 건너뜀).
2. 아니면 `prompts/webbook_cover.md`를 읽고, 제목·목차(카드 `title` 전체)·요지(개요·종합분석 첫 문단)를 읽은 뒤 `<문서 폴더>/cover.json`을 쓴다. 이미 있으면 내용이 바뀌었을 때만 고친다.
3. `--cover <문서 폴더>/cover.json`을 붙여 렌더한다.
4. 렌더 뒤 표지를 확인한다. 제목이 그림에 묻히거나 문구가 본문과 어긋나면 `cover.json`을 고쳐 다시 렌더한다.

자율 모드(`/techdoc-autopilot`)는 이 표지 설계를 하지 않는다. 기본 렌더(기획서 3절 형식, 웹북 포함)를 `--title`(승인된 기획서 제목)과 기본 표지로 만들고, 표지 설계는 완료 보고와 `/techdoc-autopilot-status`의 `user step` 줄로 사용자 단계로 남긴다.

설계 없이 렌더하면 렌더러가 낱말로 모티프·팔레트를 고른다. 이 경우 머리말·문구는 비어 있다.

**md 왕복 편집(F51)**: `render --tree`로 편집 가능한 md 트리를 산출 → 사용자가 md 편집 → `render --webbook --from-md <md트리>`로 최종 웹북 재렌더. md는 중간 편집물, 웹북은 최종 산출물.

## 완성 원고에서 웹북 → 책 PDF → IR → 덱까지 (순서)

파이프라인이 끝나면(`/techdoc-review` 뒤 카드 폴더 `$OUTPUT_DIR/cards/` — 옛 standard 원고 폴더는 `$OUTPUT_DIR/document_final.json`) 아래 차례로 간다. 각 형식은 승인된 기획서 3절에 있어야 한다(없으면 게이트가 막는다 — `/techdoc-plan --revise`로 더한다). 경로는 모두 절대 경로.

1. **웹북** — 기획서 3절에 `webbook`이 있으면 기본 렌더가 단일 HTML·DOCX·MD와 함께 다쪽 웹북 `$OUTPUT_DIR/render/webbook/index.html`을 만든다(`OK: 웹북 …` 줄). 표지 설계·판본·브랜딩까지 갖춘 웹북은 `--webbook --cards-dir "$OUTPUT_DIR/cards" -o "$OUTPUT_DIR/webbook" --cover …`(위 「책 표지 설계」 먼저).
2. **책 PDF** — `--pdf --cards-dir "$OUTPUT_DIR/cards" -o "$OUTPUT_DIR/webbook"` → 웹북을 다시 만들고 인쇄해 `$OUTPUT_DIR/webbook/pdf/<제목>.pdf`·`pdf_report.json`. 원본·배포본 두 벌은 `--release`(환경 변수 `TECHDOC_PDF_OWNER_PW`). 기획서 3절에 `pdf`가 있으면 기본 렌더도 `<출력>/<제목>_<시각>.pdf`를 만든다.
3. **IR** — `--ir --cards-dir "$OUTPUT_DIR/cards" -o "$OUTPUT_DIR"` → 덱이 읽는 `$OUTPUT_DIR/render/ir/`(1의 기본 렌더도 같은 자리에 만든다 — 카드를 고쳤으면 다시).
4. **덱** — `/techdoc-deck --doc "$OUTPUT_DIR"`(기획서 14절 덱 절 → 콘티 → 사용자 콘티 승인 → 빌드).

## 실행

```bash
PROJECT_DIR="${CLAUDE_PROJECT_DIR:-$PWD}"   # cd 전에
cd "${CLAUDE_PLUGIN_ROOT}"
# 웹북 (표지 설계 cover.json을 먼저 쓴 뒤)
python -m scripts.render --webbook --cards-dir "$CARDS_DIR" -o "$OUTPUT_DIR/webbook"   --title "$TITLE" --cover "$DOC_DIR/cover.json" ${THEME:+--theme "$THEME"} ${PROJECT:+--project "$PROJECT"} ${REFS:+--refs "$REFS"}

# 단일 파일 4종 (IR 경로 — v1.12-d4 기본). 입력은 카드 폴더(작성 산출 정본, 검증 V-62)
python -m scripts.render \
  --cards-dir "$CARDS_DIR" \
  ${REFS:+--refs "$REFS"} \
  ${FORMATS:+--formats "$FORMATS"} \
  ${PROJECT:+--project "$PROJECT"} \
  -o "$OUTPUT_DIR"

# 옛 standard 원고 폴더(카드 없이 document_final.json만)는 --input으로
python -m scripts.render \
  --input "$INPUT" \
  ${REFS:+--refs "$REFS"} \
  ${FORMATS:+--formats "$FORMATS"} \
  ${PROJECT:+--project "$PROJECT"} \
  -o "$OUTPUT_DIR"

# 옛 경로가 꼭 필요할 때만 (v2.0에서 없어짐)
python -m scripts.render --legacy --input "$INPUT" ${DESIGN:+--type "$DESIGN"} --formats "$FORMATS" -o "$OUTPUT_DIR"

# 예: 프로젝트 설정(techdoc.project.yaml의 design.theme·design.tokens)을 겹쳐 렌더
# ($PROJECT_DIR = cd 전에 잡은 "${CLAUDE_PROJECT_DIR:-$PWD}" — 위 블록 첫 줄)
python -m scripts.render --webbook --cards-dir "$PROJECT_DIR/output/cards" -o "$PROJECT_DIR/output/webbook" --project "$PROJECT_DIR"
python -m scripts.render --cards-dir "$PROJECT_DIR/output/cards" --formats html,docx --project "$PROJECT_DIR" -o "$PROJECT_DIR/output"
```

## 출력

파일명 규칙: `<제목_정리>_<YYYYMMDDhhmm>.<ext>`

예시:
- `스마트시티기술보고서_202604231430.html` (카드+별첨+참고문헌 한 파일)
- `스마트시티기술보고서_202604231430.pdf` (책 조판, 점검 보고 `pdf_report.json`)
- `스마트시티기술보고서_202604231430.docx`
- `스마트시티기술보고서_202604231430.md`
- `render/ir/` (중간 표현 — 네 형식의 공통 입력) · `render/webbook/` (다쪽 웹북 — webbook 형식일 때 테마·토큰 그대로. pdf만이면 PDF가 인쇄한 중립 웹북도 여기) · `render/webbook_print/` (webbook과 pdf를 함께 만들 때 PDF가 인쇄한 중립 light 웹북 — 테마 웹북을 덮지 않음)

## 의존성 선택적

- **playwright 없음** → PDF를 만들지 못해 종료 2(다른 형식은 만든다). DOCX 그림(차트·도표)도 PNG로 못 바꿔 자리에 표지·원문·캡션을 남기고(수식은 원문 글) 알린다(이미지 파일은 그대로 들어감). 단일 HTML은 동봉 라이브러리 폴백(`assets/vendor/`)
- **python-docx 없음** → DOCX 스킵, 경고만
- HTML + MD는 항상 생성 (core 의존성만 필요)

## 별첨·수식 렌더링

- 기본 경로: 수식·도표는 빌드 때 동봉 MathJax·mermaid로 인라인 SVG(HTML)·PNG(DOCX)로 미리 그린다(CDN 없음, 브라우저가 없을 때만 HTML이 `<출력>/assets/vendor/` 폴백). PDF는 웹북 인쇄가 그린다
- `--legacy`: 별첨 내 MathJax LaTeX·Mermaid → HTML에 CDN 로더 자동 주입, PDF 변환 시 playwright가 확정 렌더

## 실행 시간

- HTML: 즉시 (< 5초)
- MD: 즉시 (< 3초)
- PDF: 30초~2분 (페이지 수에 비례, MathJax·Mermaid 포함 시 증가)
- DOCX: 10~30초

## 출력 요약

```
[techdoc-render 완료] (1분 42초)
- HTML: 스마트시티기술보고서_202604231430.html (1.2 MB, 추정 287페이지)
- PDF:  스마트시티기술보고서_202604231430.pdf  (4.8 MB)
- DOCX: 스마트시티기술보고서_202604231430.docx (2.1 MB)
- MD:   스마트시티기술보고서_202604231430.md   (340 KB)

카드: 72개 (기술 38, 프로젝트 22, 제품 12)
별첨: 5개 (기술 3 + 프로젝트 2, 합 142p)
차트: 18개 (본문 10 + 별첨 8)

파일 위치: $OUTPUT_DIR/
```
