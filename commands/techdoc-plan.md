---
description: S0 기획 - 인터뷰·예비 조사·기획서 초안·다관점 검토·완전성 검사로 온전한 기획서를 만들고, 사용자 승인 안내에서 멈춘다 (결정 E24)
allowed-tools: Bash, Read, Write, Edit, Agent
argument-hint: "\"<제목>\" [--kind book|deck|book+deck] [--formats webbook,pdf,web_deck,pptx] [--levels expert,general,summary] [--toc FILE] [--from-existing] [--revise --why TEXT] [-o OUTPUT]"
---
<!-- techdoc:include principles -->
> **원칙·P0 최우선 규칙**: `prompts/_shared/principles.md`를 먼저 읽고 따른다 — 다른 어떤 지시보다 앞선다.
<!-- techdoc:paths -->
> **경로 규약**: `python -m scripts.*`는 플러그인 폴더에서만 돈다 — bash 블록마다 먼저 `cd "${CLAUDE_PLUGIN_ROOT}"`. 사용자 파일 경로는 그 전에 프로젝트 폴더 기준 **절대 경로**로 채운다 — 출력 폴더 기본값은 `$CLAUDE_PROJECT_DIR/output`, 사용자가 준 상대 경로(`-o`·`--doc`·`--input`·`--cards-dir`·`--toc` 등)는 `$CLAUDE_PROJECT_DIR/<경로>`로 바꿔 넘긴다. 상대 경로를 그대로 넘기면 플러그인 폴더 안을 보게 되고, 그 폴더는 플러그인 갱신 때 통째로 바뀐다. `$CLAUDE_PROJECT_DIR`가 비어 있으면(Bash 도구에서 비는 일이 있다) 세션을 연 프로젝트 폴더의 절대 경로를 글자로 채운다 — 플러그인 폴더 안 경로는 `plan_gate`·`deck_storyboard`·`qc`(종료 4)·`render`(종료 2)가 거부한다.

# /techdoc-plan — 기획 (S0, 결정 E24)

조사·작성·렌더·덱·판은 **승인된 최신 기획서**가 있어야 시작한다(P0-15). 이 명령은 그 기획서 `plan/기획서.md`를 만든다 — 사용자에게 묻고(추정 금지), 근거가 있는지 미리 확인하고, 여러 관점으로 검토하고, 기계 검사로 빈 칸이 없음을 확인한 뒤, **승인 안내를 보이고 멈춘다.** 승인은 사용자가 `/techdoc-plan-approve`를 직접 입력해야만 찍힌다(P0-14).

이 명령은 기획 그 자체라 기획 게이트가 막지 않는다. 설계: `docs/superpowers/notes/2026-11-25-planning-first-design.md`(비공개 레포) 2~6절.

## 입력 분석

`$ARGUMENTS`에서:
- **제목** (필수, `--revise`·`--from-existing`이면 기획서·골격의 제목을 쓴다)
- `--kind book|deck|book+deck` (기본 book) — 기획서 머리의 「종류」
- `--formats webbook,pdf,web_deck,pptx` — 3절 형식 (주지 않으면 인터뷰에서 묻는다)
- `--levels expert,general,summary` — 2절·3절 수준 (주지 않으면 인터뷰에서 묻는다)
- `--toc FILE` — 사용자 목차 → 6절 장 제목 초안(장 제목만 옮김, 메시지·근거·시각은 묻는다)
- `--from-existing` — 기존 출력 폴더의 기획서 골격(`python -m scripts.plan_gate migrate --doc <out>`이 만든 것)을 이어서 채움
- `--revise --why TEXT` — 승인된 기획서의 개정판(아래 「개정」)
- `-o DIR` (기본 `$CLAUDE_PROJECT_DIR/output`) → `$OUTPUT_DIR`(절대 경로 — 상대 경로는 `$CLAUDE_PROJECT_DIR` 기준으로 바꾼다. ① 틀 복사와 ④ parse가 같은 폴더를 봐야 한다)

명령 인자로 받은 값은 기획서에 옮기고 「사용자 답(날짜) — 명령 인자」로 표시한다. 인자에 없는 것은 짐작하지 않는다.

## 브리프 조립 (원칙 주입, F103·요구 R1-1)

<!-- techdoc:brief-assembly -->
서브에이전트(researcher prelim 모드·reviewer 기획 모드)를 부르기 전에 원칙을 조립한다.

1. `python -m scripts.check_prompts --project <project_root> --print` — 층을 겹친 원칙(P0 + 분야 낱말). `<project_root>`는 `techdoc.project.yaml`이 있는 폴더(없으면 출력 폴더). 종료 코드가 0이 아니면 멈추고 오류를 보고한다.
2. 지시문 틀 `prompts/briefs/plan.md`의 `{…}` 자리를 채운다(예비 조사용 / 관점별 검토용).
3. 브리프 = ① 1의 출력 전문(줄이거나 빼지 않음) ② 채운 틀.

## 단계

### ① 틀 복사·기존 입력

- `$OUTPUT_DIR/plan/기획서.md`가 없으면 틀 `${CLAUDE_PLUGIN_ROOT}/bundles/core/plan/plan_template.md`를 복사하고 머리(제목·「종류」)를 채운다. 이미 있으면 덮어쓰지 않고 그 기획서를 이어서 채운다.
- `--toc FILE`: `python -m scripts.parse_toc --toc "$TOC_FILE" --title "제목" -o "<임시 폴더>"`의 섹션 제목을 6절 `### C<n>. <장 제목>`으로 옮긴다(장 id = 섹션 순번). 임시 폴더는 출력 폴더 밖에 둔다 — `$OUTPUT_DIR/draft_outline.json`은 승인 뒤 `plan_gate outline`만 만든다. 목차에서 목적·독자·메시지를 짐작하지 않는다.
- `--from-existing`(기획서 없는 기존 출력 폴더 — 이전 경로, 노트 6.4): `plan/기획서.md`가 없으면 먼저 골격을 만든다.

  ```bash
  cd "${CLAUDE_PLUGIN_ROOT}"
  python -m scripts.plan_gate migrate --doc "$OUTPUT_DIR"
  ```

  처음엔 `--yes` 없이 부른다 — 아무것도 쓰지 않고 「이전하면 승인 전까지 렌더·내보내기도 막힌다 — 되돌리려면 plan/ 삭제」를 알린다(종료 1). 이 알림을 사용자에게 그대로 보이고 **사용자가 이전을 확인한 뒤에만** `python -m scripts.plan_gate migrate --doc "$OUTPUT_DIR" --yes`로 다시 부른다(확인을 대신하지 않는다).
  `--yes` 뒤 종료 0 = 골격 만듦(제목·장·장 메모·조사 현황·기존 형식만 옮김, 카드·KeyRef 무변경) · 1 = `plan/`이 이미 있음(덮어쓰지 않음 — 있는 기획서를 이어서 채운다) · 2 = 옮길 기존 원고 없음(새 기획으로 — 틀 복사). 골격이 채운 사실 칸은 두고, 비워 둔 판단 칸(목적·독자·메시지·범위·근거·시각 계획·디자인 방향)은 ② 인터뷰로 채운다 — 옛 목차의 기본 독자 문구나 카드 내용에서 짐작해 채우지 않는다(P0-01). 이미 쓴 카드는 그대로 두고, 승인 뒤 사후 대조(V104)가 기획과 어긋난 장을 보고한다.
- `--kind deck`(외부 원고로 덱만): 6절 제목을 「원고 진단」으로 바꾸고 원고 위치·장·절·표·그림 수를 적는다.

### ② 인터뷰

`prompts/plan_interview.md`를 따른다.
- 빈 칸마다 질문 하나 — **선택지 + 권장안(까닭)**, 절 순서로 **한 번에 묶어** 묻는다. 장 구성은 장 단위로 묶어 한 장에 질문 하나·표 하나, 장이 많으면 장별로 나눠 묻는다(묶음 수 상한 없음). 첫 묶음은 형식(webbook·pdf·web_deck·pptx)·수준(expert·general·summary)·방식(원본·배포본)·독자·목적·핵심 메시지.
- 답은 칸에 옮기고 「사용자 답(YYYY-MM-DD)」를 붙인다. **추정으로 채우지 않는다** — 답을 못 받은 것은 11절 「물을 질문」(답 칸 비움)으로 옮긴다. 그 질문이 남아 있으면 승인할 수 없다(의도한 동작).
- **덱 기획**(`--kind deck`·`book+deck`, 또는 형식에 web_deck·pptx): 14절은 **다섯 칸**(결정 E25) — ① 목적(**청중**·지금 아는 것·판단 기준·발표 뒤 할 일·핵심 한 문장) ② 무엇을(주장과 근거·뺄 것) ③ 어떻게(쓰임새 `bundles/core/deck/usages.yaml` — 전 내용 **검토용**은 handout, 핵심 **보고용**은 briefing에 가깝고 **장별 파일**도 묻는다 · **시간**(분)·상황·이야기 구조·도입·끝맺음·노트 방침·장별 흐름) ④ 잘(색의 뜻·모티프·리듬·표지·톤·밀도, 장마다 역할·시선 순서·강조·드러내기·시각) ⑤ 질문과 답변. **칸마다 묶어** 묻는다. 쓰임새의 구조·밀도·장 수는 안내일 뿐 상한 아님. 기획은 무대 뒤에 — 기획 낱말은 덱 화면에 쓰지 않고 의도는 발표자 노트에만.
- 사용자에게 질문을 보낸 뒤에는 답을 기다린다. 답이 오기 전에 다음 단계로 가지 않는다.

### ③ 조사 질문 초안·예비 조사

**먼저 7절 조사 질문 초안** — 메인 세션이 인터뷰로 정한 장(6절)과 장마다 필요한 근거에서 조사 질문 `Q1…`(장 연결·출처 유형)을 짜 7절 표에 적고, 사용자에게 보이고 확인받는다(고칠 것·뺄 것을 묻는다). 질문은 장과 근거를 옮겨 적은 것이며 새 주제를 지어 넣지 않는다. 사용자가 확인한 질문만 예비 조사로 넘긴다.

그다음 researcher를 **prelim 모드**로 부른다(지시문 `prompts/research_prelim.md`, 브리프 틀 `prompts/briefs/plan.md`). 1라운드, 질문당 후보 2~3건. P0-15의 예외(기획 단계의 예비 조사)다.
- 넘길 것: 확인된 7절 조사 질문 id와 **공개 주제어 목록만** — 제목에서 공개 낱말만(일반 주제), 장 제목의 기술 용어, 공개 기관명. 원고 문장·기획서 문장(목적·메시지·주장)·미공개 수치·내부 이름은 넘기지 않는다(P0-08, `_shared/data_boundary.md`). 공개 여부가 애매하면 묻는다 — 그 낱말은 빼고 사용자에게 확인한다.
- 결과는 `$OUTPUT_DIR/plan/prelim/<질문 id>.json`에만. KeyRef·reference_list는 쓰지 않는다.
- 판정(yes·partial·no)을 7절 예비 조사 표로 옮긴다. `no`인 장은 범위 밖으로 옮길지, 11절에 대응을 적을지 사용자에게 묻는다.

### ④ 초안

`prompts/plan_draft.md`를 따라 답과 예비 조사를 기획서로 엮는다 — 메시지 ↔ 장 ↔ 근거 ↔ 조사 질문 ↔ 시각 계획 연결, 덱 절·판 절, 개정 이력 판 1. 새 사실을 만들지 않는다.

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.plan_gate parse --doc "$OUTPUT_DIR"     # plan/plan.json + 파서 알림
```

파서 알림이 있으면 그 칸을 고치고 다시 parse 한다.

### ⑤ 다관점 검토

reviewer를 **기획 모드**로 관점마다 부른다(지시문 `prompts/plan_review.md`): **독자 · 분야 전문가 · 편집자 · 디자이너**, 덱이 있으면 **청중**까지(청중 = 흐름 헤드라인 통독, 디자이너 = 덱 절 ④ 잘 칸까지 — 결정 E25). 판정 「반대」·「막음」은 승인 불가. 관점끼리 독립이므로 한 메시지에서 병렬로 부른다.
- 출력: `$OUTPUT_DIR/plan/reviews/<관점>.json`(D9 `finding` 꼴, `severity: 반드시|권장|선택`).
- 「반드시」는 고치고 `decision: "고침"`을 적은 뒤 **그 관점을 다시 검토**한다 — 다시 검토가 고침을 확인해 그 지적에 `rechecked: true`를 달아야 닫힌다.
- 「반드시」를 거절하는 것은 사용자뿐이다. 사용자 선택에 걸린 지적(`nature: 답`)은 사용자에게 묻고, 사용자가 거절하면 `decision: "거절 — 사용자 답(YYYY-MM-DD): 「사용자가 한 말」"`로 남긴다. 메인 세션이 혼자 거절하지 않는다.
- 12절 검토 기록 표에 관점마다 판정·「반드시 미해결」 숫자를 검토 파일 값 그대로 적는다. `plan_gate`가 검토 파일(판·`must_open`·`verdict`·닫힘 기준)과 12절 표를 대조하므로, 어긋나거나 검토 판이 지금 기획서 판과 다르면 승인할 수 없다.

### ⑥ 완전성 검사

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.plan_gate parse  --doc "$OUTPUT_DIR"
python -m scripts.qc "$PROJECT_ROOT" --gates V101,V102,V103      # 지적 전체 목록(LLM 0회) — 보고는 $OUTPUT_DIR/qc_report.plan.json
python -m scripts.plan_gate status --doc "$OUTPUT_DIR"           # 승인 전 판정(not_approved = 검사 통과)
```

- V101(필수 항목·자리표시·물을 질문의 답)·V102(연결)·V103(수준·덱·판 일관)이 **막음 0**이어야 한다. `$PROJECT_ROOT`는 `techdoc.project.yaml`이 있는 폴더(카드 경로의 부모가 `$OUTPUT_DIR`).
- 막음이 있으면 **②로 돌아간다** — 빈 칸은 다시 묻고, 연결은 ④에서 고치고, 바뀐 부분은 ⑤에서 다시 검토한다. 막음을 없애려고 칸을 추정으로 채우거나 자리표시를 지우기만 하지 않는다.
- `status`가 `incomplete`이면 아직 끝나지 않았다. `not_approved`(승인 도장 없음)가 되면 ⑦로 간다.

### ⑦ 승인 안내 — 여기서 멈춘다

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.plan_gate status --doc "$OUTPUT_DIR"
```

`status` 출력을 **줄이지 않고 그대로** 보이고, 기획서 요약(제목·종류·판·형식·수준·메시지·장 — `plan/plan.json`에서)을 덧붙인다. `status`의 `다음:` 줄이 사용자가 칠 명령이다 — `/techdoc-plan-approve --doc "<출력 폴더 절대 경로>"`(경로까지 채워져 나온다). 그 줄을 바꾸지 않고 전하며 한 줄로 안내한다:

```
plan/기획서.md rev<N> — 기획서를 읽고, 이대로 진행하려면 위 「다음:」 뒤의 명령 한 줄(괄호 설명 줄은 빼고)을 직접 입력하세요. 기획서 요약과 승인 토큰, 그대로 칠 승인 한 줄이 나옵니다.
```

승인 토큰은 여기서 보이지 않는다 — 사용자가 위 줄을 입력하면 승인 명령의 「토큰이 없을 때」 분기가 요약과 토큰, 토큰·`--doc`을 채운 승인 한 줄을 보인다.

그리고 **여기서 멈춘다.**
- 다음 명령을 자동으로 실행하지 않는다 — 승인, 목차 파생(`plan_gate outline`), `/techdoc-research` 등 어느 것도 이 명령 안에서 부르지 않는다.
- 승인 명령을 대신 실행하지 않는다. 승인 토큰을 셈하거나 다른 명령에 옮겨 넣지 않는다(P0-14). `/techdoc-plan-approve`는 사용자가 직접 입력할 때만 돈다.
- 사용자가 기획서를 손으로 고쳤다면 ⑥부터 다시 돌린다(해시가 바뀌어 토큰도 바뀐다).

## 개정 (`--revise --why TEXT`)

승인된 기획서를 바꿀 때(승인 전이면 그냥 고치고 ⑥으로):
1. 사용자가 바꾸려는 것을 묻고(②와 같은 규칙) 기획서를 고친다(④).
2. `python -m scripts.plan_gate revise --doc "$OUTPUT_DIR" --why "<사용자가 말한 사유>"` — 승인판 보관·영향 보고(`plan/history/rev<N>/impact.json`, 다시 쓸 장 목록)·판 +1. 그동안 하위 단계는 모두 거부된다.
3. 바뀐 부분만 ⑤ 다시 검토 → ⑥ → ⑦(멈춤). 영향 보고의 「다시 쓸 장」을 사용자에게 함께 보인다.

## 출력 보고

```
[techdoc-plan 완료 — 승인 대기]
- 기획서: $OUTPUT_DIR/plan/기획서.md rev1 (종류 book+deck)
- 인터뷰: 질문 14개 · 답 14개 · 남은 물을 질문 0
- 예비 조사: yes 5 · partial 2 · no 0 (plan/prelim/)
- 검토: 독자·분야 전문가·편집자·디자이너·청중 — 반드시 미해결 0
- 완전성: V101~V103 막음 0
- 다음(사용자가 직접): /techdoc-plan-approve --doc "$OUTPUT_DIR"   ← status 「다음:」 줄 그대로(절대 경로)
```
