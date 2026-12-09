---
description: TechDoc 통합 파이프라인 - 기획(승인에서 멈춤)→목차 파생→조사→작성→검토→별첨→렌더링. 60~130분. 분량은 목표가 아니고 기록만(절마다 품질 세 물음으로 점검)
allowed-tools: Bash, Read, Write, Agent
argument-hint: "<제목> [--toc FILE] [--mode exact|enhance] [--outline FILE] [--domain tech|market|policy] [--style 서술형|개조식] [--depth quick|standard|deep] [--ref file:|url:|site:] [--deep-dive IDs] [--no-deep-dive] [-o OUTPUT] [--export-wiki <vault>] [--push-notion <parent_page_id>]"
---
<!-- techdoc:include principles -->
> **원칙·P0 최우선 규칙**: `prompts/_shared/principles.md`를 먼저 읽고 따른다 — 다른 어떤 지시보다 앞선다.
<!-- techdoc:paths -->
> **경로 규약**: `python -m scripts.*`는 플러그인 폴더에서만 돈다 — bash 블록마다 먼저 `cd "${CLAUDE_PLUGIN_ROOT}"`. 사용자 파일 경로는 그 전에 프로젝트 폴더 기준 **절대 경로**로 채운다 — 출력 폴더 기본값은 `$CLAUDE_PROJECT_DIR/output`, 사용자가 준 상대 경로(`-o`·`--doc`·`--input`·`--cards-dir`·`--toc` 등)는 `$CLAUDE_PROJECT_DIR/<경로>`로 바꿔 넘긴다. 상대 경로를 그대로 넘기면 플러그인 폴더 안을 보게 되고, 그 폴더는 플러그인 갱신 때 통째로 바뀐다. `$CLAUDE_PROJECT_DIR`가 비어 있으면(Bash 도구에서 비는 일이 있다) 세션을 연 프로젝트 폴더의 절대 경로를 글자로 채운다 — 플러그인 폴더 안 경로는 `plan_gate`·`deck_storyboard`·`qc`(종료 4)·`render`(종료 2)가 거부한다.

# /techdoc — 전체 파이프라인 통합 실행

기획(승인에서 멈춤)·목차 파생·조사·작성·검토·별첨·렌더링 전 단계 순차 실행. 기획서가 승인되기 전에는 Phase 2(기획)까지만 돈다. 13단계 중 조건에 맞게 호출.

## 0단계 — 기획 게이트 (결정 E24, 가장 먼저)

승인된 최신 기획서(`plan/기획서.md` + 사용자 승인 도장)가 있어야 이 명령을 진행한다. `$OUTPUT_DIR`(= 아래 `$OUTPUT`) = `-o` 출력 폴더의 절대 경로(기본 `$CLAUDE_PROJECT_DIR/output`).

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.plan_gate check --doc "$OUTPUT_DIR" --stage research
```

- **실패면 이 명령의 다른 단계를 실행하지 않고 이유와 next_command만 보고**한다 — 출력의 `plan_gate <단계>: <이유>` 줄과 `다음:` 줄을 그대로 사용자에게 전하고 멈춘다(종료 1 막음 · 2 기획서 없음 · 4 설정 오류). 막힌 채로 아래 단계를 「일단」 진행하지 않는다.
- 게이트를 끄는 플래그·환경 변수는 없다. 승인 도장은 사용자가 `/techdoc-plan-approve`를 직접 입력할 때만 찍힌다 — 이 명령과 서브에이전트는 승인을 실행하지 않고, 승인 토큰을 셈하거나 옮겨 적지 않는다(P0-14).
- 승인 뒤 목차(`draft_outline.json`)는 `python -m scripts.plan_gate outline --doc <출력 폴더>`가 기획서 6절에서 만든다. 손으로 고친 목차는 낡음(`stale`)으로 거부되니 목차를 바꾸려면 기획서를 개정한다.
- **기존 원고(legacy)**: 기획서 없는 기존 원고 폴더는 이 명령이 막힌다(내용 단계) — 다음 명령은 이전 경로 `python -m scripts.plan_gate migrate --doc <출력 폴더>` 뒤 `/techdoc-plan --from-existing`.
- **위 멈춤 규칙의 유일한 예외 — 이 통합 명령만의 갈래(Phase 2 = 기획)**: 게이트가 막혀도 기획 그 자체(`/techdoc-plan` 흐름, 막지 않는 명령 — 노트 6.1)는 돌릴 수 있다. 그 밖의 단계(Phase 3 이후)는 위 규칙대로 실행하지 않는다.
  - 새 문서와 기존 원고 가르기: 이유가 `no_plan`이고 **`next_command`에 `plan_gate migrate`가 있으면 기존 원고(legacy)** — 예외가 아니다. 이전 안내(`python -m scripts.plan_gate migrate --doc <출력 폴더>` → 사용자 확인 → `--yes`)만 보고하고 멈춘다. `next_command`가 `/techdoc-plan "<제목>"`이면 새 문서 → Phase 2.
  - `incomplete`·`not_approved` → Phase 2(①~⑦)만 돌리고 승인 안내에서 멈춘다(`next_command`가 `/techdoc-plan --from-existing`이면 이전한 골격 — Phase 2를 `--from-existing`으로).
  - `stale` → Phase 2의 개정 흐름(`/techdoc-plan --revise`)만.
  - 통과(`ok`) → Phase 2는 목차 파생만 하고 Phase 3으로 간다.

## 입력 분석

`$ARGUMENTS`에서 추출:

**필수**:
- 제목 (첫 번째 positional)

**옵션**:
- `--toc FILE` — 사용자 목차 파일
- `--mode exact|enhance` — 목차 모드 (기본: exact)
- `--outline FILE` — 기존 outline JSON을 기획서 6절 장 구성 초안의 재료로 씀(기획·승인을 건너뛰지 않음)
- `--domain tech|market|policy` — 도메인 검토
- `--style 서술형|개조식` — 기본 서술형
- `--depth quick|standard|deep` — 검색 깊이 (기본: standard)
- `--ref file:path | url:URL | site:URL` — 사용자 참고자료 (다중 가능)
- `--deep-dive "이름1,이름2"` — 별첨 수동 지정
- `--deep-dive-ids "1.1.1,2.3.2"` — 카드 ID로 별첨 지정
- `--deep-dive-auto N` — 자동 선정 개수
- `--no-deep-dive` — 별첨 생략
- `-o DIR` — 출력 디렉토리 (기본: `$CLAUDE_PROJECT_DIR/output`, 상대 경로는 프로젝트 폴더 기준)
- `--export-wiki <vault>` — 렌더링 완료 후 vault에 LLM Wiki 자동 export (D 하이브리드: 옵시디언·MkDocs·표준 마크다운 호환). `/techdoc-export-wiki --doc <output> --vault <vault> --create-vault`를 마지막 Step으로 자동 호출.
- `--push-notion <parent_page_id>` — 렌더링 완료 후 Notion 워크스페이스로 자동 publish. `NOTION_TOKEN` 환경 변수 필수. `/techdoc-export-notion --parent-page <id>`를 마지막 Step으로 자동 호출.

## 서브에이전트 브리프 조립 (원칙 주입, F103·요구 R1-1)

<!-- techdoc:brief-assembly -->
단계마다 서브에이전트를 부르기 전에 메인 세션이 브리프를 조립한다. 빼먹으면 문서 종류·분야·시리즈·프로젝트 층의 P0과 분야 낱말이 서브에이전트에 닿지 않는다.

1. 시작할 때 한 번 `python -m scripts.check_prompts --project <project_root> --print` — 층을 겹친 원칙(P0 + 분야 낱말)을 얻는다. `<project_root>`는 `techdoc.project.yaml`이 있는 폴더(없으면 출력 폴더 — 본체 원칙만 나온다). 종료 코드가 0이 아니면 멈추고 오류를 보고한다.
2. 단계에 맞는 지시문 틀을 채운다 — 기획(Phase 2, `/techdoc-plan` 흐름) `prompts/briefs/plan.md` · 목차 `prompts/briefs/outline.md` · 조사 `prompts/briefs/research.md` · 작성·별첨·보완 `prompts/briefs/write.md` · 검토 `prompts/briefs/review.md`.
3. 브리프 = ① 1의 출력 전문(줄이거나 빼지 않음) ② 채운 틀 ③ 단계별 호출 인자. 병렬 호출이면 모든 호출에 같은 ①을 넣는다.
4. 단계 규칙 묶음(v1.13 k11) — 조사·작성·검토 서브에이전트를 부르기 전에 단계마다 한 번 compile해 틀의 `{brief_path}`에 표준 출력 첫 줄을 채우고(병렬 호출은 같은 파일), 끝 보고의 `brief_id`로 영수증을 남긴다. 세부(대상 이름·종료 코드)는 `/techdoc-research`·`/techdoc-write`·`/techdoc-review`의 「단계 규칙 묶음과 영수증」과 같다. `$DOMAIN` = `--domain` 값, `$GROUP` = 조사 그룹(A·B·C), `$CARD_ID`·`$BRIEF_ID` = 끝 보고의 카드 id·brief_id.

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.compile_brief --run "$OUTPUT_DIR" --stage research   # Phase 조사 앞
python -m scripts.compile_brief --run "$OUTPUT_DIR" --stage write      # 작성·별첨·보완 앞
python -m scripts.compile_brief --run "$OUTPUT_DIR" --stage review --perspective "$DOMAIN"   # 검토 앞(관점마다)
# 끝 보고의 brief_id를 받으면 — 카드는 카드 id, 조사는 research-$GROUP, 검토는 review-$DOMAIN:
python -m scripts.compile_brief --receipt --run "$OUTPUT_DIR" --target "$CARD_ID" --stage write --brief-id "$BRIEF_ID"
```

## 실행 흐름 (사용자 확인 포인트 포함)

### Phase 1: 환경 진단 (선택, 처음 실행 시 권장)
```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.doctor
# FAIL 있으면 중단, 사용자에게 수정 안내
```

### Phase 2: 기획 (S0 — 승인에서 항상 멈춘다)

목차 한 장이 아니라 **기획서**를 만든다(설계 노트 3절 S0). 0단계 게이트의 이유에 따라 갈린다.

```
0단계 이유가 no_plan(새 문서)·incomplete·not_approved:
  /techdoc-plan "제목" [--toc FILE] [--kind …] [--formats …] [--levels …] -o $OUTPUT
    ① 틀 복사(--toc는 6절 장 구성 초안으로) → ② 인터뷰 → ③ 조사 질문·예비 조사 → ④ 초안
    → ⑤ 다관점 검토 → ⑥ 완전성 검사(V101~V103 막음 0까지 ②로 반복) → ⑦ 승인 안내
  여기서 멈춘다 — Phase 3 이후를 실행하지 않는다.
0단계 이유가 stale:
  /techdoc-plan --revise --why "<사용자가 말한 사유>" -o $OUTPUT   (⑤~⑦ — 역시 승인 안내에서 멈춤)
0단계 통과(ok — 사용자가 이미 승인함):
  cd "${CLAUDE_PLUGIN_ROOT}" && python -m scripts.plan_gate outline --doc "$OUTPUT"   → draft_outline.json(기획서 6절에서 파생)
  outline_path = $OUTPUT/draft_outline.json  → Phase 3
```

- **승인에서 항상 멈춘다.** `--auto`·`a`(모두 자동)도 이 멈춤을 건너뛰지 못한다 — 기획 승인은 「단계 간 확인」이 아니라 사용자의 결정이다. 다음 단계를 자동으로 이어 가지 않고, 승인 명령을 대신 실행하거나 승인 토큰을 셈하지 않는다(P0-14).
- 멈출 때 보고: `python -m scripts.plan_gate status --doc $OUTPUT` 출력 그대로(`다음:` 줄 = `/techdoc-plan-approve --doc "<절대 경로>"`, 바꾸지 않음) + 한 줄 안내 「기획서를 읽고, 이대로 진행하려면 위 「다음:」 뒤의 명령 한 줄을 직접 입력해 승인한 뒤 같은 `/techdoc` 명령을 다시 부르세요」. 사용자가 승인하고 다시 부르면 0단계가 통과해 위 「통과」 갈래로 이어 간다.
- `--outline FILE`(기존 목차 JSON)은 기획서를 대신하지 못한다 — 승인된 프로젝트는 기획서에서 파생한 `draft_outline.json`만 읽는다(`plan_gate check --outline`이 다른 목차를 거부). 기존 목차는 `--toc`처럼 기획서 6절 초안의 재료로만 쓴다.
- 목차를 바꾸려면 `draft_outline.json`이 아니라 기획서를 개정한다(손으로 고친 목차 = 낡음).

### Phase 3: 자료 조사 (5~8분)
```
/techdoc-research --outline "$outline_path" [옵션]
산출: reference_list.json, KeyRef/*.md
```

카테고리 비율 미달 시 경고만, 계속 진행 (aspirational).

### Phase 4: 섹션 작성 (10~15분)
```
/techdoc-write --outline ... --refs ... [--style 서술형]
산출: $OUTPUT/cards/<card_id>_card.json (카드 하나에 파일 하나 — 개요·카드·종합 분석)
writer_state.json 실시간 이벤트 (진행 기록)
```

작성 산출 꼴은 카드 하나다(검증 V-62) — 병합 단계 없이 검토·품질 검증·렌더가 `$OUTPUT/cards/`를 그대로 읽는다.

### Phase 5: 도메인 검토 + 보완 (선택, 5~8분)
```
if --domain 제공됨:
  /techdoc-review --input "$OUTPUT" --refs ... --domain tech
  high severity 자동 보완 (writer가 해당 카드 파일만 고침)
```

### Phase 6: 별첨 심층분석 (20~30분)
```
if --no-deep-dive 아니면:
  별첨 대상 선정:
    --deep-dive-ids 제공: 해당 카드들
    --deep-dive 이름: 이름 매칭
    자동 (기본): prompts/appendix_selection.md 로직 (high importance 3~7개)

  각 별첨에 대해 (3개씩 병렬):
    /techdoc-deepdive <card_id>
산출: $OUTPUT/cards/A.<번호>.L1_card.json · …L2_card.json (별첨 카드 — Phase 8 렌더가 별첨 부에 싣는다)
```

### Phase 6.5: 편집 검토 (필수 — 끄는 플래그 없음)
```
/techdoc-review --input "$OUTPUT" --refs ... --domain prose
```
별첨까지 끝난 원고를 독자 눈으로 편집 검토한다(도표 설명·용어 첫 풀이·제작 낱말·표기 변이·핵심요약 조건) — 지적은 편집 고침·보존 확인(`scripts.edit_check`)을 거쳐 판정 파일 `$OUTPUT/edit/`에 남는다. 사실·수치·근거(REF)는 바꾸지 않고 웹도 검색하지 않는다. 이 단계를 끄는 플래그는 없으며, 단계 사이 확인에서 `s`(skip)를 고르면 건너뛴다(건너뛴 출력은 qc `PLG-edit`이 「편집 검토 없음」 경고).

### Phase 7: 최종 품질 검증
```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.check_quality -i "$OUTPUT" -o "$OUTPUT/quality_report.json"
```

`check_quality -i <출력 폴더>`는 카드가 있으면 카드 꼴로 잰다(`writer_state.json`이 함께 있어도). 종료 2(FAIL)면 사용자에게 보고 + `/techdoc-rewrite` 권장.

### Phase 8: 렌더링
```
/techdoc-render --cards-dir "$OUTPUT/cards" --refs "$OUTPUT/reference_list.json" -o "$OUTPUT"
```

승격·병합 단계는 없다 — 카드 폴더를 바로 렌더한다.

옛 standard 원고 폴더(`document_final.json`·`document_draft.json`만 있는 기존 출력)는 `/techdoc-render --input "$OUTPUT/document_final.json"`으로 읽어 렌더한다 — 새 작성은 그 파일을 만들지 않는다.

`--formats`를 넘기지 않는다 — 렌더 게이트와 `render.py`가 승인된 기획서 3절 매체에 맞는 형식만 만든다(웹북만 기획했으면 다쪽 웹북 `$OUTPUT/render/webbook/`·html·docx·md). 사용자가 `/techdoc` 인자로 형식을 따로 주었을 때만 넘기며, 3절에 없는 형식이면 렌더 게이트가 막는다.

**완성 원고에서 웹북·책 PDF·덱까지** — 이 통합 명령은 Phase 8에서 멈춘다. 그다음은 사용자가 고르며 차례는 `/techdoc-render` 「완성 원고에서 웹북 → 책 PDF → IR → 덱까지」와 같다:
1. 웹북 — Phase 8 결과의 `$OUTPUT/render/webbook/index.html`(3절 webbook), 표지 설계까지는 `/techdoc-render --webbook --cards-dir "$OUTPUT/cards" -o "$OUTPUT/webbook"`
2. 책 PDF — `/techdoc-render --pdf --cards-dir "$OUTPUT/cards" -o "$OUTPUT/webbook"`(배포본은 `--release`)
3. IR — `/techdoc-render --ir --cards-dir "$OUTPUT/cards" -o "$OUTPUT"` → `$OUTPUT/render/ir/`
4. 덱 — `/techdoc-deck --doc "$OUTPUT"`(콘티 승인은 사용자가 직접)

### Phase 9: Wiki export (선택, `--export-wiki <vault>` 제공 시)

```bash
/techdoc-export-wiki --doc "$OUTPUT_DIR" --vault "$VAULT_PATH" --create-vault
```

### Phase 10: Notion publish (선택, `--push-notion <id>` 제공 시)

`--push-notion <parent_page_id>` 인자가 있으면 보고서 생성 완료 후 자동으로:

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.export_notion --doc "$OUTPUT_DIR" --parent-page "$NOTION_PARENT_PAGE"
```

`NOTION_TOKEN` 환경 변수 필수. 미설정 시 경고 출력 후 보고서 산출은 유지 (Notion push만 skip).

이 단계는 `/techdoc-export-notion` 단독 호출과 동등 — 사용자는 둘 다 가능.

## 단계 간 사용자 확인 (기본 ON)

Phase 3 이후 각 Phase 종료 시 요약 표시 후 "계속? [Y/n/s(skip next)/a(all auto)]":
- `Y` (기본): 다음 단계 진입
- `n`: 중단, 사용자 검토 후 `/techdoc-resume --from <next>`로 재개
- `s`: 다음 단계 skip
- `a`: 이후 모든 단계 자동 진행

`--auto` 플래그로 처음부터 이 확인들을 skip 가능. **단 Phase 2의 기획 승인은 확인이 아니라 멈춤이다** — `--auto`·`a`·`s` 어느 것도 기획 승인을 건너뛰지 못한다(설계 노트 6.3). 승인은 사용자가 `/techdoc-plan-approve`를 직접 입력할 때만 찍힌다.

## 예상 실행 시간

| depth | 별첨 | 총 시간 |
|---|---|---|
| quick | 없음 | 15~25분 |
| standard | 없음 | 40~60분 |
| standard | 3~7개 (기본) | **60~130분** |
| deep | 5~7개 | 100~180분 |

## 실패·중단 시

- 각 Phase 종료 후 writer_state.json 상태 저장
- 중단 시 `/techdoc-resume --from <phase>` 로 재개
- 개별 카드 실패 → 전체 중단 없이 기록 후 계속, 최종에 `/techdoc-rewrite` 권장

## 출력 요약

파이프라인 전 단계 완료 시 최종 요약:

```
[techdoc 전체 완료] (87분 42초)

목차: 10섹션, 42 subtopics, glossary 14개
자료: REF 145건 (본문 92 + 별첨 53)
  - 카테고리: 학술 34, 기업R&D 22, 연구기관 18, 기타 71
  - 해외 비율: 53%
작성: 72 카드 (기술 38, 프로젝트 22, 제품 12) + 종합분석 10
검토: tech 도메인, overall 7.4/10, 보완 9건 (자동 적용)
별첨: 5개 (기술 3 + 프로젝트 2)
  - 평균 분량(기록): 24,800자
  - 블록 충족률: 평균 96%
차트: 28개 (본문 10 + 별첨 18)
품질: overall 4.3/5.0, FAIL 0, WARN 3

출력:
  스마트시티기술보고서_202604231430.html (2.1 MB, 287페이지)
  스마트시티기술보고서_202604231430.pdf  (7.8 MB)
  스마트시티기술보고서_202604231430.docx (3.4 MB)
  스마트시티기술보고서_202604231430.md   (518 KB)

특정 카드 재작성: /techdoc-rewrite <id>
별첨 추가·재작성: /techdoc-deepdive <card-id>
```

## 개별 명령으로 단계 호출

사용자가 원하면 단일 통합 명령 대신 단계별 명령 직접 호출 가능:
- `/techdoc-plan` → (사용자가 직접) `/techdoc-plan-approve` → `python -m scripts.plan_gate outline` → `/techdoc-research` → `/techdoc-write` → `/techdoc-review` → `/techdoc-deepdive ... ` → `/techdoc-render`

통합 명령은 이들을 순차 연결한 편의 래퍼입니다.
