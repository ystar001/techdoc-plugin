---
description: 발표자료(덱) - 승인된 기획서 덱 절 → 진단 → 콘티(사용자 승인 관문) → 시안 확인 → 설계 YAML → 웹·PPTX 빌드 → qc → 디자인·내용 검토 (결정 E23·E25, 요구 R2)
allowed-tools: Bash, Read, Write, Edit, Glob, Agent
argument-hint: "--doc OUTPUT [--step outline|storyboard|spec|build|check|review] [--formats web,pptx] [--theme light|green|premium|slate | --theme-file P] [--config deck.yaml]"
---
<!-- techdoc:include principles -->
> **원칙·P0 최우선 규칙**: `prompts/_shared/principles.md`를 먼저 읽고 따른다 — 다른 어떤 지시보다 앞선다.
<!-- techdoc:paths -->
> **경로 규약**: `python -m scripts.*`는 플러그인 폴더에서만 돈다 — bash 블록마다 먼저 `cd "${CLAUDE_PLUGIN_ROOT}"`. 사용자 파일 경로는 그 전에 프로젝트 폴더 기준 **절대 경로**로 채운다 — 출력 폴더 기본값은 `$CLAUDE_PROJECT_DIR/output`, 사용자가 준 상대 경로(`-o`·`--doc`·`--input`·`--cards-dir`·`--toc` 등)는 `$CLAUDE_PROJECT_DIR/<경로>`로 바꿔 넘긴다. 상대 경로를 그대로 넘기면 플러그인 폴더 안을 보게 되고, 그 폴더는 플러그인 갱신 때 통째로 바뀐다. `$CLAUDE_PROJECT_DIR`가 비어 있으면(Bash 도구에서 비는 일이 있다) 세션을 연 프로젝트 폴더의 절대 경로를 글자로 채운다 — 플러그인 폴더 안 경로는 `plan_gate`·`deck_storyboard`·`qc`(종료 4)·`render`(종료 2)가 거부한다.

# /techdoc-deck — 한 장 한 메시지 발표자료

원고를 슬라이드에 흘려 붓지 않는다. 승인된 기획서의 덱 절(청중·시간·장 예산·메시지 흐름·원 표 배정 방침)을 콘티로 구체화하고, **사용자가 콘티를 승인한 뒤에만** 설계 YAML을 쓰고 빌드한다. 판단(콘티·설계)은 LLM, 진단·빌드·검사·도장은 결정적 스크립트(LLM 0회)다.

원칙(지시문과 P0-16): **한 장 한 메시지** · **원고 그대로**(새 숫자·주장 0) · **넘치면 나눈다**(글자 축소·자르기·「(이어서)」 0) · **출처**(본문 장마다 `source`) · 확정 전 수치는 **`badge`**. 원고 오류는 덱에서 고치지 않고 덱 폴더 `원고_확인사항.md`로 넘긴다.

## 입력 분석

`$ARGUMENTS`에서:
- `--doc DIR` (필수) → `$OUTPUT_DIR` — TechDoc 출력 폴더(절대 경로 — 상대 경로는 `$CLAUDE_PROJECT_DIR` 기준으로 바꾼다). 덱 폴더 `$DECK_DIR` = `$OUTPUT_DIR/render/deck`(뼈대·콘티·도장·설계·덱 IR·출력이 모두 여기)
- 덱은 원본(전문가용) 책 IR에서 만든다. 수준별 판(일반용·요약본)과 그 판에서 덱 만들기는 **다음 판에서 제공 예정**이다. 사용자가 일반용·요약본 덱을 청하면 그렇게 알리고, 원본에서 덱을 만들지 물어본다
- `--step outline|storyboard|spec|build|check|review` (선택) — 그 단계만. 없으면 ①부터 차례로, 관문(②′·③)에서 멈춘다. 다시 부르면 끝난 단계를 건너뛴다(뼈대 있음 → ① 건너뜀, `deck_storyboard check` 통과 → ②·②′ 건너뜀, 설계 파일 있음 → ④ 건너뜀)
- `--formats web,pptx` (기본 `web,pptx`) → `$FORMATS` — 기획서 3절 매체(`web_deck`·`pptx`)에 있어야 한다
- `--theme light|green|premium|slate` 또는 `--theme-file P`(원본 꼴 테마 파일) → `$THEME_ARGS` (기본: 설정 `deck.yaml`의 `theme`, 없으면 `light`)
- `--config deck.yaml` (선택) — 덱 설정 경로(기본 `$DECK_DIR/deck.yaml`, 없으면 ③에서 만든다)
- `$PROJECT_ROOT` = `techdoc.project.yaml`이 있는 폴더(없으면 `$OUTPUT_DIR`의 부모)

## ⓪ 기획 게이트 (결정 E24, 가장 먼저)

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.plan_gate check --doc "$OUTPUT_DIR" --stage deck --formats "$FORMATS"
```

- **실패면 이 명령의 다른 단계를 실행하지 않고 이유와 next_command만 보고**한다 — 출력의 `plan_gate deck: <이유>` 줄과 `다음:` 줄을 그대로 사용자에게 전하고 멈춘다(종료 1 막음 · 2 기획서 없음 · 4 설정 오류).
- 덱 기획 = **기획서 14절 덱 절**(① 목적 · ② 무엇을 · ③ 어떻게 — 쓰임새·이야기 구조·흐름 · ④ 잘 — 색의 뜻·장 계획 · ⑤ 질문과 답변). 발표 생성기의 「진단·기획 틀」 단계는 여기로 흡수됐다 — 덱 폴더에 `_framework.md`를 따로 만들지 않는다. 덱 절이 없거나 흐름을 바꾸려면 `/techdoc-plan --revise --why "…"` → 사용자가 `/techdoc-plan-approve`.
- 게이트를 끄는 플래그·환경 변수는 없다. 이 명령과 서브에이전트는 기획·콘티 승인을 실행하지 않고 승인 토큰을 셈하거나 옮겨 적지 않는다(P0-14).
- 외부 원고(프로젝트 흔적 없는 폴더)는 `plan_gate deck: external`로 통과한다 — 흐름 대조 없이 콘티 칸만 검사하지만 **콘티 승인 관문(②′)은 그대로** 거친다.

## ① 진단 — 덱 뼈대 (`--step outline`, 결정적)

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.deck_outline --doc "$OUTPUT_DIR"   # → $DECK_DIR/deck_outline.json
```

- 책 IR(`render/ir/`, 없으면 먼저 `/techdoc-render --ir`)에서 간지 후보·본문 후보·표·그림 목록·원고 위치와 기획서 덱 흐름(`plan_flow`)을 싣는다. 판단은 하지 않는다.
- 보고: 간지·본문 후보·표·그림 수, 흐름 항목 수, 기획 상태 첫 줄(`plan: approved rev<N>`).

## ② 콘티 (`--step storyboard`, LLM)

<!-- techdoc:brief-assembly -->
writer를 부르기 전에 메인 세션이 브리프를 조립한다.

1. `python -m scripts.check_prompts --project <project_root> --print` — 층을 겹친 원칙(P0 + 분야 낱말). 종료 코드가 0이 아니면 멈추고 오류를 보고한다.
2. 지시문 틀 `prompts/briefs/deck.md`의 `{…}` 자리를 채운다 — 입력에 기획서 덱 절의 **쓰임새(usage)·이야기 구조·흐름 항목과 그 근거·시각**(결정 E25), 덱 뼈대, 쓰임새 기본 틀(`bundles/core/deck/usages.yaml`)을 넣는다.
3. 브리프 = ① 1의 출력 전문 ② 채운 틀 ③ 지시문 `prompts/deck_storyboard.md`. 틀의 `{brief_path}`는 아래 콘티 단계 compile 출력 첫 줄.

단계 규칙 묶음과 영수증(v1.13 k11) — writer를 부르기 전에 한 번 compile한다(병렬 writer는 같은 파일). 덱 원칙 DP 규칙과 작성 영향 디자인 규칙이 들어 있다.

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.compile_brief --run "$OUTPUT_DIR" --stage deck_storyboard
# writer 끝 보고의 brief_id를 받으면(대상 = 콘티 파일 이름, $BRIEF_ID = 끝 보고의 값):
python -m scripts.compile_brief --receipt --run "$OUTPUT_DIR" --target "$STORYBOARD_FILE" --stage deck_storyboard --brief-id "$BRIEF_ID"
```

- 종료 코드가 0이 아니면(compile) 오류를 보고하고 멈춘다. 영수증 종료 1(모르는 brief_id)이면 사용자에게 알린다. 끝 보고에 brief_id가 없으면 영수증을 쓰지 않는다.

- 산출: `$DECK_DIR/storyboard_<장>.md`(콘티 표 · 도표 배정표 · 장 끝 요약). 장마다 「메시지」 칸 = 흐름의 메시지 id(`plan_msg`). **흐름에 없는 메시지를 새로 만들지 않는다** — 바꾸려면 기획서 개정.
- 긴 원고는 장마다 writer 하나로 **병렬** 작성할 수 있다(한 메시지 안에서 Agent 여러 개, 같은 ①을 넣음). **도판(그림 중심 장의 SVG)은 병렬로 맡기지 않는다** — 메인 세션이 직접 만들거나 직접 검수한다.
- 원고에서 찾은 문제는 `$DECK_DIR/원고_확인사항.md`에 적기만 한다.

## ②′ 콘티 승인 관문 (결정 E25) — 사용자 확인 뒤에만 ④·⑤

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.deck_storyboard check --doc "$OUTPUT_DIR"
```

- 종료 0(승인된 최신 콘티)이면 ③으로. 종료 1(`not_approved`·`stale`·`incomplete`)이면 콘티 표 전체(장 번호·헤드라인·역할·시선 순서·강조 요소·드러내는 순서·시각·근거·발표 시간 — 기획서 ④ 칸을 장 단위로 구체화한 것)를 사람이 보는 화면으로 보이고 **멈춘다**:

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.deck_storyboard show --doc "$OUTPUT_DIR"     # 콘티 표 전체 + 상태 (승인 토큰은 싣지 않음)
```

- 출력을 그대로 보이고(끝의 `다음:` 줄 = `/techdoc-deck-approve --doc "<출력 폴더 절대 경로>"`, 바꾸지 않고 전한다) 「콘티를 읽고 이대로 진행하려면 위 「다음:」 뒤의 명령 한 줄(괄호 설명 줄은 빼고)을 직접 입력하세요 — 콘티 표와 승인 토큰, 그대로 칠 승인 한 줄이 나옵니다. 고칠 곳이 있으면 말씀해 주세요」라고 안내한 뒤 **멈춘다**. 승인 토큰은 여기서 보이지 않는다 — 토큰은 사용자가 부르는 `/techdoc-deck-approve`만 보인다(기획 승인과 같은 꼴). 승인은 사용자가 그 명령을 직접 칠 때만 찍힌다(`disable-model-invocation: true`, P0-14) — 이 명령은 승인을 대신 실행하지 않고 토큰을 조회하지도 않는다.
- `incomplete`(칸 빠짐·흐름에 없는 메시지·흐름 메시지 누락)는 콘티를 고친 뒤 다시 보인다. 승인 뒤 콘티를 고치면 낡음(`stale`) → 다시 보이고 다시 승인받는다. 기획서가 바뀌어도 낡음이다.
- 이후 단계는 승인된 최신 콘티에서만 한다 — `deck_build`도 같은 관문을 스스로 다시 보고 막히면 아무것도 쓰지 않고 종료 5.

## ③ 시안 — 5~10장 빌드 후 사용자 확인 (`--step spec`의 앞부분)

- `$DECK_DIR/deck.yaml`이 없으면 만든다: 제목·판·기관·`theme`(또는 `--theme`)·`specs` 차례·표지(기획서 ④ 표지 개념).
- 승인된 콘티에서 쓰인 유형마다 한 장, 모두 5~10장을 골라 `prompts/deck_spec.md` + 본보기 `bundles/core/deck/samples.yaml`로 `$DECK_DIR/spec_시안.yaml`을 쓴다(`deck.yaml`의 `specs`에는 넣지 않음).

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.deck_build --doc "$OUTPUT_DIR" --config "$DECK_DIR/deck.yaml" "$DECK_DIR/spec_시안.yaml" --formats "$FORMATS" $THEME_ARGS --draft
```

- `--draft`: 시안은 시안 폴더 `$DECK_DIR/draft/`(`deck.json`·`web/index.html`·`시안.pptx`·`overflow_report.json`)에만 쓴다 — ⑤ 정식 빌드의 `$DECK_DIR/deck.json`·웹 덱·넘침 보고를 덮지 않는다. 같은 기획 게이트·콘티 승인 관문을 거친다.
- 시안 웹 덱(`$DECK_DIR/draft/web/index.html`)·PPTX(`$DECK_DIR/draft/시안.pptx`) 경로와 경고를 보이고, 디자인(테마·색의 뜻)·글 밀도·도판 꼴을 사용자에게 확인받을 때까지 **멈춘다**. 사용자가 고르면 테마·밀도를 `deck.yaml`·콘티에 반영한다(콘티를 고쳤으면 ②′로 돌아감).

## ④ 설계 YAML (`--step spec`, LLM)

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.deck_storyboard check --doc "$OUTPUT_DIR"     # 종료 0이 아니면 ④를 시작하지 않는다(②′로)
```

- 브리프 = 위 ② 조립(같은 원칙 출력·`prompts/briefs/deck.md`) + 지시문 `prompts/deck_spec.md` + 본보기 `bundles/core/deck/samples.yaml` + 승인된 콘티 파일. 틀의 `{brief_path}`는 설계 단계 묶음:

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.compile_brief --run "$OUTPUT_DIR" --stage deck_spec
# writer 끝 보고의 brief_id를 받으면(대상 = 설계 파일 이름):
python -m scripts.compile_brief --receipt --run "$OUTPUT_DIR" --target "$SPEC_FILE" --stage deck_spec --brief-id "$BRIEF_ID"
```

- 산출: `$DECK_DIR/spec_<장>.yaml` — 콘티 장 번호·차례·헤드라인·`plan_msg`를 그대로. 장마다 writer 하나로 병렬 가능(도판은 병렬 금지). 설정 `specs`에 차례대로 적는다.
- 각 writer는 맡은 설계 파일을 `deck_build … --formats pptx`로 빌드해 경고(`!`) 0까지 고친다 — 넘치면 글자를 줄이지 말고 장을 나누고, 나눈 장은 콘티에도 되돌려 적는다(콘티가 바뀌면 다시 승인).

## ⑤ 빌드 (`--step build`, 결정적)

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.deck_build --doc "$OUTPUT_DIR" --config "$DECK_DIR/deck.yaml" --formats "$FORMATS" $THEME_ARGS
```

- 기획 게이트·콘티 승인 관문을 다시 본다(막히면 종료 5, 아무것도 쓰지 않음). 덱 IR `$DECK_DIR/deck.json` · PPTX `$DECK_DIR/<제목>.pptx` · 웹 덱 `$DECK_DIR/web/index.html`(오프라인·키보드 넘김) · 넘침 예측 `$DECK_DIR/overflow_report.json`.
- 종료 3은 `pip install techdoc-plugin[deck]`, 6은 덱 글꼴 설치를 안내(`/techdoc-doctor`의 deck 항목).

## ⑥ 검사 (`--step check`, 결정적)

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.qc "$PROJECT_ROOT" --gates V96,V97,V98,V93,V94,V95
python -m scripts.deck_render_check "$DECK_DIR/<제목>.pptx" --png --sheet --report-dir "$DECK_DIR"   # 선택 — Windows·PowerPoint
python -m scripts.deck_render_check --web "$DECK_DIR/web/index.html" --report-dir "$DECK_DIR"      # 선택 — Playwright
```

- V96 원고에 없는 숫자 · V97 용량·넘침(실측 넘침은 막음) · V98 기획 노출·강조·밀도 · V93 용어 대장 · V94 문체 금지 · V95 가독성. 렌더 실측이 없으면 「건너뜀」(실패 아님).
- **PowerPoint 렌더는 한 번에 하나만** 돌린다(병렬 금지 — COM 충돌).
- 막음이 있으면 ④로 돌아가 고친다(장 나누기·원고 그대로 옮기기). 원고 쪽 오류는 `원고_확인사항.md`.

## ⑦ 디자인 검토 — 핵심 관문 (`--step review`)

1. **캡처** — 디자인 검토 캡처 `qc_capture`(v1.12-h7)로 표지·간지·유형마다 첫 장을 찍는다:
   ```bash
   cd "${CLAUDE_PLUGIN_ROOT}"
   python -m scripts.qc_capture --deck "$DECK_DIR/deck.json" --out "$DECK_DIR/capture"
   ```
   `$DECK_DIR/capture/`에 장 PNG·흑백 한 벌·모아 보기 `sheet.png`·`manifest.json`이 생긴다. 캡처가 실패하면 manifest에 실패 항목으로 남고 종료 1이다 — 조용히 넘기지 말고 원인(웹 덱 없음·브라우저 없음)을 해결하거나 ⑥의 `deck_render_check --png --sheet` 모아 보기로 같은 자리를 직접 본다.
2. **디자인 검토** — reviewer(Agent `techdoc-reviewer`)에게 `prompts/design_review.md`의 「덱 — 다섯 물음」을 **디자이너·청중 두 관점**으로 맡긴다. 입력: 캡처·승인된 콘티·기획서 ④ 잘 칸·`bundles/core/deck/{principles,roles}.yaml`. 다섯 물음: 3초 안에 결론이 보이나 · 시선 순서 = 이야기 순서 · 의미색·모양이 덱 내내 한 뜻 · 기획이 글로 드러난 곳 없음 · 각 장이 다음 물음을 낳나.
3. **내용 전문가 검토** — reviewer 분야 관점(`prompts/review_tech.md` 등 그 문서의 분야 지시문): 헤드라인 주장이 원고에 있는가, 수치·단정의 강도가 원고와 같은가. 원고 오류는 덱에서 고치지 않고 `원고_확인사항.md`로.
4. 판정이 **「반대」면 고친다** — ④ 설계(또는 콘티 → ②′ 재승인) → ⑤ → ⑥ → ⑦을 「반드시」 지적 0까지 반복한다. 지적은 `finding` 꼴로 `$OUTPUT_DIR/review/design_findings.json`에 규칙 id(`DP-NN`·qc 규칙 id)와 함께 남긴다 — `python -m scripts.qc "$PROJECT_ROOT" --recurring`이 반복 실수를 모아 학습한다.

## 출력 보고

```
[techdoc-deck 완료]
- plan: approved rev<N> · 콘티: 승인됨 (storyboard_*.md N개)
- 덱: $DECK_DIR/<제목>.pptx (N장) · $DECK_DIR/web/index.html
- 검사: 경고 0 · V96 미대조 0 · V97 넘침 0 · 렌더 실측(건너뜀|0)
- 검토: 디자인 다섯 물음 통과 · 내용 전문가 통과 · 원고_확인사항 N건
```

다음 단계(배포 등)는 안내만 하고 실행하지 않는다. 데이터는 로컬에서만 다룬다 — 원고·덱을 외부 서비스·공개 URL로 보내지 않는다(P0-08).
