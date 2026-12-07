---
description: 품질 게이트 — 렌더 트리·카드 경로만 받아 게이트를 돌리고, 결과마다 규칙 번호·층·대상 수·판정·집행 수준을 단다
argument-hint: <project_root> [--config techdoc.project.yaml] [--gates V8,V13] [--selftest] [--recurring [qc_report.json ...]]
---
<!-- techdoc:include principles -->
> **원칙·P0 최우선 규칙**: `prompts/_shared/principles.md`를 먼저 읽고 따른다 — 다른 어떤 지시보다 앞선다.
<!-- techdoc:paths -->
> **경로 규약**: `python -m scripts.*`는 플러그인 폴더에서만 돈다 — bash 블록마다 먼저 `cd "${CLAUDE_PLUGIN_ROOT}"`. 사용자 파일 경로는 그 전에 프로젝트 폴더 기준 **절대 경로**로 채운다 — 출력 폴더 기본값은 `$CLAUDE_PROJECT_DIR/output`, 사용자가 준 상대 경로(`-o`·`--doc`·`--input`·`--cards-dir`·`--toc` 등)는 `$CLAUDE_PROJECT_DIR/<경로>`로 바꿔 넘긴다. 상대 경로를 그대로 넘기면 플러그인 폴더 안을 보게 되고, 그 폴더는 플러그인 갱신 때 통째로 바뀐다. `$CLAUDE_PROJECT_DIR`가 비어 있으면(Bash 도구에서 비는 일이 있다) 세션을 연 프로젝트 폴더의 절대 경로를 글자로 채운다 — 플러그인 폴더 안 경로는 `plan_gate`·`deck_storyboard`·`qc`(종료 4)·`render`(종료 2)가 거부한다.

# /techdoc-qc — 품질 게이트 (v1.11)

문서 프로젝트 폴더 하나를 받아 본체·문서 종류·분야·시리즈 묶음의 게이트를 돌린다. LLM 호출은 0회이고 결정론적이다. 같은 입력이면 같은 결과가 나온다.

`$PROJECT_ROOT`는 사용자가 준 폴더의 절대 경로(기본 `$CLAUDE_PROJECT_DIR`). 프로젝트 루트(`techdoc.project.yaml`이 있는 곳)든 출력 폴더 자신이든 된다 — 설정 `paths:`가 없으면 `<루트>/output` → 루트 자신 → 루트 바로 아래 폴더 가운데 원고 표지(`plan/기획서.md`·`cards/*_card.json`·`writer_state.json`·`document_*.json` 등)가 있는 것 하나를 출력 폴더로 쓴다(이름이 `output`이 아니어도 된다). 못 찾으면 「입력 없음」에 찾아본 폴더를 모두 적고 종료 2 — 그 줄을 그대로 전하고, 출력 폴더를 직접 주거나 설정 `paths:`로 정하라고 안내한다. 후보가 여럿이면 경고로 알린다.

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.qc "$PROJECT_ROOT"                     # 전부
python -m scripts.qc "$PROJECT_ROOT" --gates V8,V68      # 일부만
python -m scripts.qc "$PROJECT_ROOT" --selftest          # 게이트 자기검사만
```

결과는 `<카드 폴더의 부모>/qc_report.json`(기본 `output/qc_report.json`)과 화면 표로 나온다. 원고가 아직 없는 기획 단계(V101~V103만 판정)의 보고는 `output/qc_report.plan.json`에 따로 남는다 — 뒤의 본 qc가 앞 단계 보고를 덮지 않는다(검증 V-86).

> **입력 범위**: self-model 카드(`cards/*_card.json`)·렌더 트리 md·md 직접 저작 원고(`draft/`)를 읽는다. self-model 카드가 없으면 플러그인 기본 **standard 모드 산출물**(카드 폴더의 부모, 기본 `output/`)에서 카드를 읽는다 — `document_final.json`이 읽히고 카드가 1장 이상이면 **final**, 아니면 `document_draft.json`(수정 시각은 선택에 쓰지 않는다 — git·복사·zip에서 달라지므로. draft가 final보다 최신이면 「재승격 필요」 경고만; 카드가 0장이거나 깨진 파일이면 다음 후보로 — 깨진 파일은 건너뛰고 보고), 모두 비면 `sections/section_*.json`의 `tech_cards·project_cards·product_cards`와 별첨(`tech_appendices`·`project_appendices`) 목록을 읽는다(별첨은 `blocks` dict, 또는 최상위에 펼쳐진 블록 필드(옛 꼴: `overview`·`theory`·`chronicle`…) 모두 읽는다; id가 없는 카드는 경고 + 위치 기반 id, blocks는 dict·list·문자열 모두). 카드는 `tech_cards`·`project_cards`·`product_cards`(본문 blocks 7/7/6)와 절 `html_content`(카드 id = 절 id). 카드 id는 카드의 `id`(예: `1.1.1`)이고, 종류가 다른 카드와 번호가 겹치면 `1.1.1~project`처럼 종류를 붙인다. 카드의 `ref_ids`는 작성기가 선언한 목록이라 인용으로 세지 않는다(V8은 본문 블록의 `[REF-…]`만 본다). 산문 게이트는 렌더 트리를 보므로, standard 모드에서 카드만 있으면 산문 게이트 다수가 「대상 없음」으로 나온다(통과가 아니다). 렌더 트리 위치가 기본값과 다르면 `paths.render_tree`로 알려 준다.

## 판정과 집행 수준 — 서로 다른 두 축

| 판정 | 뜻 |
|---|---|
| `pass` | 대상을 읽었고 지적 없음 |
| `fail` | 지적 있음, 또는 문서 종류상 **있어야 할 대상이 없음** |
| `no-target` | 읽은 대상 0 — **통과가 아니다**. 따로 보고한다 |
| `skip` | 설정으로 끔, 또는 명세는 있으나 아직 구현 없음, 또는 원고 없이 기획서만 있는 기획 단계의 원고 게이트(「기획 단계 — 원고 없음」) |

| 수준 | `fail`일 때 | 합계 |
|---|---|---|
| 막음 | 종료 코드 1 | `blocking_total` |
| 경고 | 진행 | `warning_total` |
| 기록만 | 진행 | `record_total` |
| 시범 | 진행 | `pilot_total` (합계 밖) |
| 구조 | 종료 코드 1 | `blocking_total` |

## 종료 코드

| 코드 | 뜻 |
|---|---|
| 0 | 막음 수준 실패 없음 |
| 1 | 막음 수준 실패 있음 |
| 2 | 입력 없음 — self-model 카드·standard 모드 카드(`document_draft.json` 등)·렌더 트리·기획서(`<out>/plan/기획서.md`)를 모두 못 찾음(경로 설정 확인), 또는 `--gates`로 남은 게이트가 없음 |
| 3 | 게이트 자기검사 실패, 또는 실행 중 게이트 오류(그 게이트만 건너뛰고 나머지는 끝까지 돈다) |
| 4 | 설정 오류 — `techdoc.project.yaml`의 문법·키·값이 틀림. 한 줄 메시지(파일·이유)만 내고 게이트는 돌리지 않음(막음 실패 1과 구별) |

## 프로젝트 설정 `techdoc.project.yaml` (선택)

없으면 플러그인 출력 관례(`output/cards`·`output/render/tree`·`output/reference_list.json`)로 돈다.

```yaml
schema: techdoc-project/1
kind: methodology              # 문서 종류 묶음 (기본 tech_report)
kind_dir: ../_bundles/kinds/my_kind   # 비공개 문서 종류 묶음 경로 (선택 — 없으면 플러그인 bundles/kinds/<kind>)
domain: ../_bundles/agriculture   # 분야 묶음 경로 (선택)
series: ../my-series/rules        # 시리즈 묶음 경로 (선택)
numbering: {section: arabic, appendix: letter}   # arabic(1.1) · roman(II.6) · letter_middle(2.A.7)
paths:
  cards: output/cards
  render_tree: output/render/tree
  references: output/reference_list.json
  draft: output/draft            # md 직접 저작 원고가 있으면 산문 게이트가 트리 대신 본다
  webbook: output/webbook        # 웹북 출력 폴더 — V91 렌더 결함 스캔(없으면 대상 없음)
gates:
  off: [V45]                     # 끌 게이트
  exempt:
    "1.1|sec2": {gates: [V13], why: "개정 이력 표가 옛 이름을 인용"}   # 그 카드의 그 섹션만
    "1.4": {gates: [V27], why: "법령 원문 인용 카드"}                    # 그 카드의 지적 전부
  level: {V68: 막음}             # 집행 수준 덮어쓰기 (V68 본체 기본은 경고)
expects: {V57: ">=1"}            # 이 문서에 있어야 할 대상(없으면 fail) — 보통 문서 종류 묶음이 싣는다
extra:
  citation:
    internal_files: [PLAN.md]    # 참고문헌에 나오면 안 되는 내부 작업 파일 이름
    nonprimary_ok: {REF-012: "1차 문헌이 없는 사실"}   # 백과사전 출처 면제(사유 필수)
    group_authors_ok: [R Core Team]   # 정당한 단체 지은이 — V68 「… Team」 자리표시로 안 잡음
  leak:
    plan_docs: [PRD, case_plan.md]    # 프로젝트 계획 문서 — 「PRD §1.2」·「PRD REQ-003」·파일 이름을 V87이 잡음
  readability:
    max_text_run: 1000           # PLG-RD-text_wall 글 덩어리 상한(자)
    min_visual_per_1000: 1.0     # 실으면 PLG-FG-visual_density가 천 자당 기준으로(tech_report 묶음 기본 1.0)
  recurring:                     # --recurring 반복 실수 후보 조건(아래 절) — 기본 3·2
    min_docs: 3                  # 서로 다른 문서 수
    min_editions: 2              # 한 문서의 판·회차 수
```

설정이 부르는 게이트 id가 없는 id면 경고가 나온다(조용히 무시하지 않음). `domain`·`series` 경로가 없거나 `kind`가 모르는 이름이어도 경고한다. `gates.exempt`의 카드 id는 **따옴표로 감싼다**(`"1.10"` — YAML은 따옴표 없는 1.10을 숫자 1.1로 읽는다, 그러면 오류로 멈춘다).

**면제 키 두 꼴**: `"<카드id>|<섹션키>"`는 그 섹션의 지적만, 파이프 없는 `"<카드id>"`는 **그 카드의 지적 전부**(그 카드의 모든 섹션·분할 조각 `cid|…`)를 면제한다 — 넓은 면제라 사유(`why`)를 꼭 적는다. 면제가 먹지 않는 게이트(명세 `exemptable: false` — V6·V7·V8·V13·V59 등 원본이 면제를 거치지 않던 것)에 적은 면제는 경고 한 줄을 남기고 지적은 그대로 둔다.

**문서 종류 묶음과 겹침 규칙**(v1.11-c): 설정은 **본체 기본 → 문서 종류 묶음(`bundles/kinds/<kind>/kind.yaml`, 또는 `kind_dir`) → 이 파일** 순서로 겹친다. 뒤가 이긴다.
- 표(dict) — `extra`·`gates.level`·`expects` — 는 키마다 재귀로 겹친다. 이 파일이 적은 키만 바뀐다.
- 값·목록 — `gates.off`, `extra.*`의 목록 — 은 **통째로 교체**한다(이어 붙이지 않음). 예: 이 파일에 `gates.off`를 적으면 문서 종류 묶음의 `off`는 버려진다.
- 문서 종류 묶음 꼴: `schema: techdoc-kind/1`, `gates: {level, off}`, `extra`, `expects`. 플러그인은 `tech_report`(분량 측정 기준 800자 — 기록만·V88 카드 블록 표제 `extra.repeat.block_heads`·시각 밀도 천 자당 1.0 경고 `extra.readability.min_visual_per_1000`·출처 비율 `PLG-CQ-academic_ratio`·`rd_ratio` 막음)와 `methodology`(분량 측정 기준 — 기록만)를 싣는다. 알려진 종류는 플러그인 디자인 종류(`tech_report`·`policy_report`·`business_plan`·`research_report`·`education_material`)와 `methodology`. 묶음이 없는 종류(`policy_report` 등)는 본체 기본으로 돌고 경고 한 줄을 남긴다(출처 비율은 본체에서 경고). 그 밖의 종류는 `kind_dir`로 비공개 묶음을 가리키면 모르는 종류로 보지 않는다.
- **분량은 품질 기준이 아니다(결정 E35, v1.13)**. 분량 게이트 넷(`PLG-CQ-section_length`·`PLG-CQ-undersized_cards`·`PLG-CQ-self_model_length`·`VC-C`)은 **기록만** — 지적은 결과 행 `records`(확인 목록)에만 실리고 판정·건수·종료 코드에 들지 않는다. 결과 행 꼴: `level: 기록만`·`items: []`·`count: 0`, 판정은 대상이 있으면 `pass`(없으면 `no-target`), 지적은 `records`(항목마다 `level: 기록만`)에 — 요약 `record_items`에 세고 `record_total`(기록만 게이트의 fail 건수)은 0. 문서 종류 `gates.level`·시리즈 층 게이트 명세·이 파일의 `gates.level`이 이 넷을 경고·막음으로 올려도 무시하고 표준 오류에 「E35: 분량 게이트 <id>는 기록만 — 설정 값 <값> 무시」를 (게이트, 값) 쌍마다 한 줄만 낸다(보고 `warnings`에도 한 번, 설정 오류 종료 4가 아니다 — 옛 설정 파일이 깨지지 않게). 측정 기준 값(시리즈 고유 분량, 예: 절 1만 자대)은 그대로 `extra.check_quality.size_thresholds`·`extra.verify_cards.thresholds`에 둔다 — 아무 층도 표를 싣지 않으면 범용 바닥 800자. 분량 셈에는 표 칸 글도 든다. CLI `check_quality`·`verify_cards`도 분량은 「기록」 줄만 내고 종료 코드에서 뺀다(`size_fail_ratio`는 기록 문구만 가른다). 글의 품질은 세 물음(필요한 설명이 충분한가·쉬운가·이해를 돕는 방법을 썼나 — `bundles/core/quality_questions.yaml`)으로 본다.
- 상한은 없다. 지시문의 상한은 안내값이고, 넘치면 별첨으로 옮긴다(내용 보존, 줄이거나 압축하지 않음).

**`extra.*` 형식 검사**: 게이트가 읽는 키는 형을 본다 — 목록 자리에 문자열(`allow_heads: "결론"`), 정수 자리에 글자(`max_repeats: "abc"`), `max_repeats: 0`(1 이상이어야 함)은 키 이름을 담은 오류로 멈춘다.

## 게이트 (v1.11~ — 112종)

판정 수준은 **플러그인 기본값**이다. 가독성·문체 게이트는 범용 기본을 「경고」로 두고(E18), 시리즈·문서 종류 설정(`gates.level`)이 「막음」으로 올릴 수 있다. 「시범」은 합계·종료 코드 밖.
명세의 `kinds`가 있는 게이트는 그 문서 종류에서만 돈다 — 다른 종류면 skip(「문서 종류 밖」), 합계 밖. 게이트 사전(`dicts/` 한계값·띄어쓰기 목록)은 본체 → 문서 종류 → 분야 → 시리즈 → 프로젝트(`.techdoc/dicts/`) 층 순서로 덮어쓰거나 `"extend": true`면 잇는다.

### 인용·서지 (5)

| id | 검사 | 층 | 수준 |
|---|---|---|---|
| V8 | 인용 REF가 참고문헌 목록에 있나·고아 REF | 본체 | 막음 |
| V13 | 참고문헌 중복 등록·백과사전·말미 목록 | 본체 | 막음 |
| V45 | [REF-n](…) 가짜 링크 | 본체 | 막음 |
| V68 | 참고문헌 내부 파일·지은이 빈칸·정렬 (단체 지은이 허용 `extra.citation.group_authors_ok`) | 문서종류 | 경고 |
| V92 | 렌더가 못 푸는 인용 — 인용 뒤 괄호 `[REF-n](…)`·수식 속 번호·범위/발췌 속 목록 밖 번호 (렌더 앞 서지 게이트 V68·V8·V13·V45·V92, `render --gate`) | 본체 | 막음 |

### 근거 대조 (2, v1.13 k9+s3)

입력은 출력 폴더 `KeyRef/`(없으면 `reference_list.json`의 refs). 둘 다 없으면 대상 없음. 독자가 되짚을 수 있는 글은 참고문헌의 **발췌**뿐이다(`key_numbers`는 조사자 메모).

| id | 검사 | 층 | 수준 |
|---|---|---|---|
| V107 | 인용이 붙은 카드 문장·표 줄의 수치(값·단위, 부호는 떼고 만 단위는 이어 봄)가 그 REF 발췌에 없음 — 「발췌에 없음(key_numbers에만) — 독자가 되짚을 수 없음」·「근거에 없는 값」. 셈한 값 표지 「(두 값에서 셈함)」(정한 꼴 괄호 「…에서 셈함·계산·환산」·「계산: …」)가 있는 문장, 문서 번호(표·그림·절·장·쪽, 괄호 안 번호 하나 「(3.2)」·「3.2에서 본·보듯」), 한 자리 수는 보지 않는다. 부호는 떼고 보므로 증감 방향이 반대인 주장은 못 잡는다(알려진 미검출). 발췌에 없는 고유명사 후보는 확인 목록(기록만) | 본체 | 경고 |
| V108 | KeyRef `key_numbers` 값이 그 KeyRef 발췌에 없음(지적 위치는 KeyRef 파일) | 본체 | 경고 |

### 구조·상호참조 (13)

| id | 검사 | 층 | 수준 |
|---|---|---|---|
| V2 | 끊어진 상호참조 | 문서종류 | 막음 |
| V21 | 핵심요약 규약 (methodology만) | 문서종류 | 막음 |
| V26 | 개요 절 아래 분업·항해 하위절 | 문서종류 | 막음 |
| V30 | md 상호참조 | 문서종류 | 막음 |
| V31 | 표제 형식 | 문서종류 | 경고 |
| V34 | 절 도입부 | 문서종류 | 막음 |
| V39 | 표제 꼴 | 본체 | 경고 |
| V44 | 물음꼴 볼드 소표제 | 본체 | 경고 |
| V57 | 절 끝 결론 (methodology만) | 문서종류 | 막음 |
| V59 | 별첨 문자가 A부터 건너뛰지 않음 | 문서종류 | 막음 |
| V72 | 별첨 번호 꼴 | 문서종류 | 막음 |
| V78 | 항 안 번호 층위 | 문서종류 | 시범 |
| V110 | 한계 항 — 장 종합 분석 카드(`type: analysis` 또는 제목 「종합 분석」)에 「한계」 블록·제목·문장이 없음 (v1.13, 결정 E35 ④ — 종합 분석 카드가 없으면 대상 없음) | 본체 | 경고 |

### 문장(산문) (18)

| id | 검사 | 층 | 수준 |
|---|---|---|---|
| V23 | 문장 접합 | 본체 | 막음 |
| V24 | 메타 서술 누수 | 문서종류 | 경고 |
| V25 | 도표 되읽기 | 문서종류 | 경고 |
| V27 | 문장 길이 160자 초과 | 본체 | 경고 |
| V28 | 줄표 남용 | 본체 | 경고 |
| V29 | 강조 밀도 | 본체 | 경고 |
| V35 | 낯선 표현 | 본체 | 경고 |
| V36 | 구성 설명 | 본체 | 경고 |
| V41 | 서수 나열 문단 | 본체 | 경고 |
| V41W | 흩어진 서수 나열(V41 넓힘) | 본체 | 시범 |
| V43 | 문서 주어 결손 | 본체 | 경고 |
| V50 | 겹친 말 | 본체 | 막음 |
| V53 | 그림 구성 설명 | 본체 | 경고 |
| V54 | 안내·제목 되풀이 | 문서종류 | 경고 |
| V56 | 문서 자기 선언 | 문서종류 | 경고 |
| V69 | 표 읽어 주기 | 본체 | 경고 |
| V76 | 띄어쓰기 | 본체 | 시범 |
| V81 | 굵은 글씨 | 본체 | 시범 |

### 캡션·도표 (12)

| id | 검사 | 층 | 수준 |
|---|---|---|---|
| V6 | 캡션·본문 연계 | 문서종류 | 막음 |
| V12 | 도표 번호 정합 | 문서종류 | 막음 |
| V15 | 표 뒤 빈 줄 | 문서종류 | 막음 |
| V17 | 캡션 규약 일관성 | 문서종류 | 경고 |
| V18 | 도표 아래 설명 문단의 가독성 | 문서종류 | 경고 |
| V40 | 근거 등급 열 | 문서종류 | 경고 |
| V62 | 표의 참조 열 | 문서종류 | 경고 |
| V63 | 표 열 이름 정규화 | 문서종류 | 경고 |
| V66 | 그림·표 자리 호출 | 본체 | 경고 |
| V73 | mermaid 홑 물결표 | 본체 | 막음 |
| V75 | 그래프 축 이름 | 본체 | 막음 |
| V80 | 그림 안 글 길이 | 본체 | 시범 |

### 용어·표기·기타 (11)

| id | 검사 | 층 | 수준 |
|---|---|---|---|
| V7 | 이미지 라이선스 대장 | 본체 | 막음 |
| V14 | 요약·본문 일치 | 문서종류 | 막음 |
| V22 | 콜아웃 본문 들여쓰기 | 본체 | 막음 |
| V37 | 수식 손상 | 본체 | 막음 |
| V42 | 사적 기호 | 본체 | 경고 |
| V46 | 한글이 든 인라인 코드 | 본체 | 경고 |
| V47 | 한글 기울임 | 본체 | 경고 |
| V48 | 수식 안 한글 | 본체 | 막음 |
| V49 | 이스케이프 안 된 통화 $ | 본체 | 막음 |
| V51 | 저작 도구 표시 | 본체 | 막음 |
| V64 | 약어 장 첫 등장 풀이 — 규약 선언 문서는 약어표, 선언 설정이 없으면 범용 규칙(장·카드 첫 등장 괄호 풀이, 알림 → 경고, 검증 V-56 — 설정은 있는데 문서에 규약 문장이 없으면 검사 안 함. 제품·상표 이름(「TEROS」「DJI」)도 약어로 잡히므로 프로젝트·문서 종류 층 `dicts/abbr_generic.json`의 `skip`에 더해 덜어 낸다 — 층 파일은 네 칸을 모두 적음) | 문서종류 | 막음 |

### 집필 흔적(신규) (1)

| id | 검사 | 층 | 수준 |
|---|---|---|---|
| V87 | 집필 흔적 — 호출 번호·작업 파일 이름·분할 안내·「카드」 낱말·내부 id 제목 | 본체 | 경고 |

### 같은 틀 되풀이(신규) (1)

| id | 검사 | 층 | 수준 |
|---|---|---|---|
| V88 | 같은 틀 되풀이 — 한 장 안 같은 표제 머리 3회 초과 · 같은 머리 틀이 한 장 안에서 2번 이상 · 같은 머리 묶음이 여러 장에 걸침 | 본체 | 경고 |

설정: V87 `extra.leak.file_patterns`(작업 파일 이름 글롭 — `allow`와 같은 `fnmatch` 꼴 `*.py`, 정규식은 `re:` 접두)·`extra.leak.allow`(글자 그대로 또는 글롭)·`extra.leak.plan_docs`(계획 문서 이름 — 본체 기본 없음, 문서 종류 `tech_report`·`methodology` 묶음이 TechDoc 표준 계획 문서 `PRD.md`·`progress.md`·`writing_plan.md`·`toc/toc.md`·`checkpoints/`를 기본으로 싣는다. 이름마다 「PRD §1.2」·「PRD REQ-003」 같은 절·요구 번호 인용, 확장자가 있으면 파일 이름, `/`로 끝나면 그 폴더 경로를 센다 — v1.12-f14 F115)·`extra.leak.card_fields`(독자 글이 없을 때만 읽는 카드 칸, 기본 `scope_note`·`split_continuation_note`). V87은 **독자 글(draft·렌더 트리)이 있으면 그것만** 본다 — 카드 칸은 렌더되지 않거나 이미 트리에 있다. 독자 글이 없는 카드 꼴 원고는 카드 본문 절·렌더되는 카드 칸·카드와 절 제목도 읽는다(v1.12.1). v1.12.1(검증 V-57)부터 「카드」가 수식어·차례 말·id와 붙은 꼴(「각 카드」「첫 카드는」「카드마다」「카드 C1.1」「C2.2 카드」 — 합성어 「카드뉴스」「신용카드」, 기기 이름 「SD 카드」는 아님)과 내부 id 제목(「C1 종합 분석」 — 머리가 영문 대문자인 id만, 숫자만인 「3.4 종합 분석」은 정상 절 번호로 봄, 렌더러 머리 「<id> — 」는 걷고 봄)도 센다 — 알림 지적(층이 V87을 올려도 이 꼴만이면 경고). 카드 꼴 원고의 본문·제목에서 나온 지적은 꼴과 무관하게 알림 지적이다(처음 읽는 자리). V88 `extra.repeat.max_repeats`(1 이상, 기본 3)·`allow_heads`(프로젝트)·`block_heads`(문서 종류 묶음 — 둘을 합쳐 세지 않음)·`frame_heads`(틀 길이, 기본 3)·`frame_chapters`(틀이 걸친 장 수 기준, 기본 4)·`frame_repeats_in_chapter`(같은 틀이 한 장 안에서 나온 횟수 기준, 기본 2 — 분할 L1~L3마다 같은 블록 표제를 되풀이하는 꼴, `0`이면 끔, v1.12-f12 F113. 같은 장의 같은 틀은 장을 가로지르는 지적으로 다시 세지 않는다). V21 분야 전문어는 `extra.structure.qs_jargon`과 층 사전 `dicts/qs_jargon.json`(`{"items": [...]}`)을 합친다.

프로젝트 고유 계획 문서(V87, F115)는 `file_patterns`로 더한다 — `plan_docs`를 적으면 목록이 통째로 바뀌어 문서 종류의 표준 계획 문서 기본이 사라지기 때문이다. `techdoc.project.yaml` 예:

```yaml
extra:
  leak:
    file_patterns: [case_plan.md, tool_selection.md, "notes/*.md"]   # 프로젝트 고유 계획·메모 문서
    allow: [PRD.md]          # 문서가 정당하게 다루는 이름은 허용(예: 요구 문서 작성법을 설명하는 글)
```

**실제 문서 검출 측정 반영(v1.11-c, F109~F117)** — 본체 기본을 넓히고, 원본 판정이 필요한 문서(시리즈)는 설정으로 되돌린다.

- V68 `extra.citation.group_author_fields`(기본 `[institution]`): `authors`가 비어도 이 칸에 이름이 있으면 단체 지은이로 본다. `[]`이면 `authors`만.
- V57 `extra.structure.conclusion_split_groups`(기본 켬): 부모 카드 없는 분할(`II.6.L1`~)을 부모 절 하나로 묶어 마지막 분할에서 결론을 본다. `conclusion_titles`(기본 결론·종합·맺음·마무리): 마지막 절 표제 머리가 이 낱말로 시작하면 결론이 있는 것으로 본다(`[]`이면 `conclusion` 칸만).
- V21 `extra.structure.summary_retired_fields`(기본 없음): 남아 있으면 결함인 폐지 칸(시리즈는 `[one_sentence]`). `summary_limits`(`min_chars`·`max_chars`·`min_sentences`·`max_sentences`·`sentence_max`, 기본 20·160·1·2·110). `summary_fields`(옛 꼴 요약 칸 이름, 기본 `[summary]`) — 문서 종류 묶음(`kind.yaml`)이 핵심요약 규약(칸 이름·한계)을 싣고, writer 지시문의 `quick_summary.summary`·20~160자·1~2문장과 같다(시험으로 고정, F117).
- **렌더되지 않는 칸은 막음에서 뺌(v1.12-f9, F117)** — 렌더러가 실제로 싣는 카드 칸(`markdown_tree.RENDERED_CARD_FIELDS`: 제목·`sections`/`blocks`·`figures`·`diagrams`·`formal_blocks`·참고문헌·카드 맨 위 「핵심요약」 상자의 `quick_summary.summary`·`.goal`·`.questions`)에 설정 `render.fields`(프로젝트 렌더러가 더 싣는 칸 목록, 하위 칸은 `quick_summary.summary` 꼴)를 더한 것 밖의 칸 지적은 「기록만」(확인 목록 `records`, 건수·판정 밖)이다. V21과 V87 카드 칸(`scope_note` 등 메모 칸)이 같은 판정을 쓴다. 상자에 나오지 않는 폐지 칸(`one_sentence`)의 잔존은 기록만 — 칸 전체를 싣는 렌더러(시리즈 웹북)는 `render: {fields: [quick_summary]}`로 막음 판정을 되살린다.
- V24 자칭 서술 낱말은 층 사전 `dicts/meta_self_reference.json`(`nouns`·`verbs` — 「섹션」·「정한다·정리한다·본다·묻는다」 포함). `extra.prose.selfref_nouns`·`selfref_verbs`는 목록을 통째로 바꾼다. 「보인다」는 추정(「…로 보인다」·「…어 보인다」)과 겹쳐 따로 본다 — 주어가 「이 장·절·섹션·문서(은·는·이·가)」이고(「…에서는」 장소 틀은 아님) 같은 절 안(쉼표·용언 뒤 「…고·며」·「지만」 등으로 끊기지 않음)에서 목적어 꼴(「…을/를·…만·…도 보인다」 — 사이에 다른 주어·주제어가 끼면 아님, 또는 안긴 물음절 「…는지·…는가를 보인다」)일 때만(사전 `clause_nouns`·`clause_verbs`, 설정 `extra.prose.selfref_clause_verbs`로 통째로 바꿈·`[]`이면 끔, v1.12-f13 F114). V56 자기 선언 꼴은 같은 사전의 `self_declaration`(정규식 조각 목록 — 아래 층 사전이 통째로 바꿈). 문체 금지 목록(V94 `style.yaml`)에는 자칭 서술 규칙이 없어 겹치지 않는다.
- **모든 게이트 지적은 (위치, 글) 고유(v1.12-f11, F111)** — V6·V14·V30·V68·V87은 지적마다 대상(표 번호·낱말·차례)을 글에 담고, 그 밖의 게이트에서 같은 자리에 같은 결손이 되풀이되면(꼴이 같은 표 두 개 등) 등록 단계가 두 번째부터 글 끝에 「(같은 자리 n번째)」를 단다 — 결손 수만큼 세되 건수 = 고유 지적 수. V7은 한 카드가 같은 이미지를 여러 번 불러도 대장에 빠진 항목 하나로 센다. 엔진의 `[중복] Vnn n건` 알림은 등록 밖 함수용 안전망으로 남는다.

### 시각 필드·코드 네임스페이스(신규) (2)

| id | 검사 | 층 | 수준 |
|---|---|---|---|
| V89 | 시각 필드 id에만 번호 — 캡션에 그림·표 번호 없음 | 본체 | 경고 |
| V90 | 코드 네임스페이스 — 같은 코드를 절마다 다른 뜻으로 정의 | 본체 | 경고 |

V89(F82): 카드 `diagrams[]`·`figures[]` 항목에 `id`가 있는데 `caption`에 「그림 1-2」·「표 II.8-1」 같은 번호가 없으면 경고 — 렌더에서는 캡션만 실려 번호가 사라진다.
V90(F75): 코드 토큰(기본 `[A-Z]-?\d{1,3}` 또는 `[A-Z]{2,3}-\d{1,3}` — 하이픈 없는 2~3글자 `CO2`·`PM10`은 화학식·단위라 기본에서 뺌, `REF-…` 제외)이 **정의**되는 곳은 ① 표의 첫 칸이 토큰 하나뿐인 행(뜻 = 다음 칸) ② 줄 첫머리(목록·표제 기호 허용)의 `토큰:`·`토큰 —`·`토큰(뜻)` 두 가지뿐이다. 한 토큰이 두 절 이상에서 뜻이 다르게 정의되면 토큰마다 경고 하나(같은 뜻·한쪽이 다른 쪽을 품는 줄임은 통과, 분할 카드 `.L1`·`.L2`는 같은 절). 설정 `extra.code_namespace.pattern`(토큰 정규식 — 프로젝트가 넓힘)·`extra.code_namespace.allow`(토큰 목록). 범용 허용 사전 `bundles/core/dicts/code_namespace_allow.json`(화학식·단위·용지 규격 꼴 — `CO2·PM2.5·H2O·O3·A4` 등, 층별 `dicts/`로 교체·`extend`)의 토큰은 패턴이 넓어져도 세지 않는다. 판정은 토큰마다 뜻 정규형 집합에서 가장 긴 뜻에 나머지가 드는지만 봐 정의 수에 비례하는 시간이다.

### 웹북 렌더 결함(신규) (1)

| id | 검사 | 층 | 수준 |
|---|---|---|---|
| V91 | 웹북 렌더 결함 — 원시 펜스·파이프·상자 표기·태그·$$ 짝·죽은 링크 8종 | 본체 | 경고(tech_report·methodology는 막음) |

V91(F74 ②③): 카드가 옳아도 렌더가 틀릴 수 있다 — 웹북 HTML의 `<main>`(표지·목차 포함)을 읽어 8종을 잡는다. `raw_fence`(본문 글에 ```` ``` ````)·`raw_pipe`(`<p>` 안 `|…|…|` 줄 — 표 변환 실패)·`raw_pre`(`<code>` 없는 `<pre>`가 마크다운 펜스·표 구분선·`!!!`을 담음)·`chart_err`(오류 상자 마크업 class `chart-error`·`chart-fallback`)·`raw_callout`(`!!! 종류` 글)·`raw_tag`(이스케이프된 블록 태그가 줄머리에 단독이거나 짝 태그가 통째로 노출)·`math_unpaired`(`$$` 짝 안 맞음, 통화 `$$` 제외)·`dead_ref`(내부 링크의 쪽·앵커 없음). 위양성 둘은 처음부터 제외한다 — 짝 맞는 `$$…$$`(MathJax 디스플레이)와 `<pre class="mermaid">`의 `&lt;br/&gt;`, 그리고 코드·수식 안의 태그 글. 지적은 (쪽 url, 종류, 줄 앞 40자)마다 하나. 웹북 폴더는 `paths.webbook` 지정이 있으면 그것, 없으면 `output/webbook/index.html` → `output/index.html`(render 기본 출력) 순 — 없거나 html이 없으면 「대상 없음」이다. `render --webbook`도 생성 직후 같은 스캔 요약을 출력한다(종료 코드는 그대로).

### 그림 설명·가독성·그림 글자 실측(신규, v1.12-c5) (6)

| id | 검사 | 층 | 수준 |
|---|---|---|---|
| V95 | 그림 설명 짜임 옮김 — 설명 문장이 모두 도표의 배치·구성·나열을 옮김, 또는 안내 틀·값 옮김 문장(문장마다, v1.12.1 검증 V-55), 캡션 되풀이·항목 수 세기 서두·열·행 이름 차례 옮김, 같은 절 떨어진 문단의 짜임·값 옮김(v1.13)(QF-007의 점검 쪽, v1.12-k6) | 본체 | 경고 |
| PLG-RD-text_wall | 무시각 글 덩어리 — 표·그림·상자 없이 1,000자 초과 | 본체 | 경고 |
| PLG-RD-quick_summary_missing | 핵심요약(`quick_summary`) 없음 (methodology는 V21이 세므로 끔) | 본체 | 경고 |
| PLG-RD-quick_summary_ref | 핵심요약 안 REF 토큰 | 본체 | 경고 |
| PLG-RD-table_split | 빈 줄로 끊긴 표 | 본체 | 경고 |
| PLG-FIG-web_min_text | 웹 그림 글자 실측 하한 미달 (V80 계열 화면 측, `figure_report.json`) | 본체 | 경고 |

V95(요구 R6-2, v1.12-k6부터 규칙 QF-007 「도표를 설명하는 글은 도표의 짜임·읽는 법·값을 글로 옮기지 않는다」의 점검 쪽 — 설명이 없는 도표는 지적하지 않는다, QF-008): 그림·표 캡션의 설명 묶음 — 캡션 바로 앞뒤 문단(그림·표 블록은 건너뛰고 다른 캡션·표제에서 멈춤), 캡션 글은 뺌 — 을 문장으로 나눠, **모든 문장**이 배치·구성·나열 표지어(「왼쪽에는」「위에는」「위쪽은」「구성은 다음과 같다」「~로 구성된다」「흐름은 ~로 이어진다」「A는 X를, B는 Y를 나타낸다/보여 준다」)를 가질 때만 지적한다. 표지어 없는 문장(뜻·결론을 말하는 문장) 하나가 있으면 이 묶음 판정은 통과 — 배치 언급 자체는 막지 않는다. v1.12.1(검증 V-55)부터 **문장 판정**을 더한다 — 다른 문장이 있어도 ① 안내 틀 문장(「표 X는 …을 정리한·모은·묶은·나타낸 것이다」, 사전 `template`) ② 값 옮김 문장(그 문장의 수치 — 소수·두 자리 이상·% — 가운데 캡션에 붙은 도표 안 값과 같은 것이 둘 이상이고 해석 표지가 없음)은 그 문장을 하나씩 지적한다. 원인·효과·뜻·시사·가능성·당위·조건을 말하는 판단 표지(사전 `judgement` — 「이는 …로 본다」「…를 뜻한다」「…의 효과다」「…할 수 있다」「…라면」)나 결론 연결어가 든 문장, 「…다는/라는 결과다」 같은 내용절 문장은 도표에 없는 판단이라 잡지 않는다. 보조 목록 `interpretive`(「따라서」「…므로」「때문이다」 같은 결론·근거 연결어)는 해석 문장을 가르는 데만 쓴다 — 수치 비교(숫자+%·「보다 높」·「가장 크」)는 도표를 읽으면 아는 것이라 해석 표지가 아니다(v1.12.1). 표지어는 사전 `dicts/caption_layout_words.json`(`layout`·`template`·`judgement`·`interpretive`, 아래 층이 통째로 덮음). 캡션 줄 판정은 웹북 캡션 태깅과 같은 함수(`techdoc_core.text.caption`). 원고는 카드(없으면 산문 원고), 웹북이 있으면 출력 모델의 `<figcaption>`·`<p class="caption">`도 같은 판정으로 보되 원고에서 이미 본 캡션은 다시 세지 않는다. v1.13(Task 4)부터 문장 판정에 셋을 더한다 — ③ 캡션 되풀이(「표 X는 …이다」가 캡션 낱말의 60% 이상을 다시 말함) ④ 항목 수 세기 서두(「참여 기관은 두 곳이다」처럼 수 하나로 끝나는 문장의 수가 붙은 표의 자료 행 수와 같음) ⑤ 짜임 옮김(「1열은 …, 2열은 …」 열·행·축 자리를 두 번 이상 부르거나, 붙은 표의 머리 칸 이름 셋 이상을 머리 차례대로 늘어놓음). ⑥ 안내 문장(주어에 붙은 표의 머리 칸 이름 둘 이상, 술어 「표 N과 같다·표 N에 정리했다·나타냈다·모았다」 — 그 캡션 번호일 때). ⑤의 머리 칸 이름 꼴은 이름이 연결어(쉼표·가운뎃점·와·과·및·그리고)로만 이어진 나열일 때. 캡션과 같은 절(앞뒤 표제 사이)의 떨어진 문단(가장 가까운 캡션에 붙임)은 ⑥·자리 부르기·값 옮김만 보며, **떨어진 문단 값 옮김은 시범**(확인 목록, 건수 밖 — 정본 정밀도 1/3, 85% 확인 뒤 올림)이다. 「주:」 줄은 잘못 읽힐 위험을 막는 조건 문장 자리라 보지 않고, 중요도(「…가 더 중요하다」)·대조(「전혀 다르다」)도 판단 표지다. 한 절에 도표가 여럿이어도 같은 문장은 한 번만 센다.

V-92(검증, v1.13): 시각 밀도(`PLG-FG-visual_density`, 천 자당 기준을 실으면 그 기준도)는 절 글의 표·mermaid·이미지에 더해 카드 `diagrams`·`figures` 칸 그림(렌더러가 그리는 키 — `diagrams`는 `mermaid`, `figures`는 `path`가 있는 항목)도 시각 요소로 센다 — 렌더가 카드에 그림으로 싣기 때문이다. CLI `check_quality`의 self-model 서식 게이트도 같다.

가독성(F71⑤): 지표 다섯 — 시각 밀도·무시각 글 덩어리·핵심요약 존재·핵심요약 속 REF·표 결함 — 중 이미 있는 게이트가 재는 것은 새로 만들지 않았다. 시각 밀도는 `PLG-FG-visual_density`(아래), 표 결함은 V15(표 뒤 빈 줄)·V91(렌더 뒤 원시 파이프)·`PLG-RD-table_split`(머리행·구분선을 가진 표 안의 빈 줄 하나 — 웹북 표 정규화가 잇는 자리와 같은 판정 `techdoc_core.text.tables`, 원고 결함으로 알림). 설정 `extra.readability.max_text_run`(글 덩어리 상한, 기본 1000)·`extra.readability.min_visual_per_1000`(실으면 `PLG-FG-visual_density`가 천 자당 기준으로 표·mermaid·차트·이미지·상자를 셈, 천 자 미만 카드는 보지 않음 — 문서 종류 `tech_report`가 1.0을 싣고, 설정이 없는 종류는 format_gate 기준 그대로). 핵심요약은 본문·별첨 카드만(앞붙이 0.x 제외), 칸은 `quick_summary.summary`(작성 지시문과 같은 이름).

PLG-FIG-web_min_text(F91): `render --webbook --measure`가 웹북 폴더에 쓴 `figure_report.json`을 출력 어댑터가 읽는다. 하한 미달 그림마다 (쪽·그림·화면 폭) 지적 하나 — 글자를 줄이지 말고 그림을 돌리거나 나눈다. 보고서가 없으면 「대상 없음」(실측은 선택 단계), 깨졌으면 지적 1건.

### 용어 대장·문체 금지 목록(신규, v1.12-e3 · 용어 첫 풀이 v1.13) (3)

| id | 검사 | 층 | 수준 |
|---|---|---|---|
| V93 | 용어 대장 대조 — 버린 동의어·code 핵심어 다른 뜻 정의·단위 변이 꼴 (원고·웹북·표지·추가 글) | 본체 | 경고 (뜻 한정 버린 말은 기록만) |
| V94 | 문체 금지 목록 — 번역투·명사 나열·외래어·표기 (`style.yaml`, 원고·웹북·표지·추가 글) | 본체 | 경고 |
| V109 | 용어 첫 풀이 — 용어 대장 용어가 장 안 첫 등장 문장에 풀이(괄호·「~(이)란」·정의 문장) 없이 쓰임(v1.13, 검증 V-47) | 본체 | 경고 |

두 게이트는 같은 글을 층마다 읽는다(F94·PD-03): **원고**(카드, 없으면 산문 원고) → **웹북**(쪽마다 `<main>` — 목차·참고문헌 쪽 밖) → **표지**(표지 설계 파일의 글 필드 — 설정 `extra.terms.cover`, 없으면 문서 폴더의 `cover.json`) → **추가**(`extra.terms.extra_texts` — 프로젝트 루트 기준 글롭 목록, 텍스트로 내보낸 덱 글 등). 지적 위치에 층이 붙는다: 원고 `1.1|s1:3 (원고)`, 출력 `웹북:p/1-1.html:4`·`표지:cover.json:tagline`·`추가:deck/slides.txt:2`. 원고에서 잡은 것과 같은 글은 출력 층에서 다시 세지 않는다 — 출력 층 지적은 원고에 없던 글(표지 문구·치환 결과·덱 글)이다. 코드(펜스·들여쓰기·인라인)·수식·인용(`>`)·인용 표지(`[REF-…]`, 웹북 인용 링크·저자-연도 괄호)·용어 대장 핵심어(고유 이름)와 웹북의 본문 밖 블록(탐색 `nav`·`aside`·`footer`·경로·쪽 넘김·쪽 안 목차 `toc-rail`·절 끝 인용 목록 `cite-list`·참고문헌 목록 `ref-list`/`references`·발췌)은 보지 않는다. V94는 표도 보지 않고(V93은 원고·웹북 표 칸도 봄), 규칙의 `skip_blocks`(명사 5연속 NC-02는 표제·캡션)·`mask_names`(NC-02는 굵게 쓴 말·참고문헌 제목도 가림)를 따른다. 표지 설계 파일이 지정 경로에 없거나 깨졌으면 실행 경고(`warnings`)에 한 줄.

V93(용어 대장 `terms.yaml` — 문서 종류·분야·시리즈·프로젝트 층, 설정 `terms:`): ① 버린 동의어(뒤에 조사까지만 — 「섹션을」은 잡고 「섹션화」는 안 잡음) ② 뜻 한정 버린 말(`only_in_sense`)은 사람이 뜻을 보고 가를 일이라 **기록만** — 결과 행의 `records`(확인 목록)에 실리고 건수·판정에 들지 않는다(PD-06) ③ `kind: code` 핵심어는 표 첫 칸·줄머리 정의(V90과 같은 원리)의 뜻을 대장 `meaning`과 대조 ④ 단위는 숫자 바로 뒤 변이 꼴을 정본 꼴로. 대장이 없으면 「대상 없음」(대장은 선택 산출물 — 초안은 `extract_glossary --terms-draft`), 문서 종류가 `expects: {V93: ">=1"}`로 요구하면 실패.

V94(문체 금지 목록 — 본체 `bundles/core/style.yaml` + 아래 층·설정 `style:`): 지적 글에 규칙 id·이름·묶음(`translationese` 번역투·`noun_chain` 명사 나열·`loanword`·`notation`)과 고쳐 쓰는 길(`replace_hint`)이 붙는다. `narration: 개조식`이면 명사형 종결(NC-04)을 끈다. 규칙별 수준은 규칙 `level`을 설정 `extra.style.levels: {규칙 id: 수준}`이 덮는다 — 시범·기록만 규칙의 지적은 결과 행 `records`(확인 목록, 항목마다 `level`)에 실리고 건수·판정 밖이다(요약 `record_items`·`pilot_items` — 기록만·시범 **게이트**의 fail 건수 `record_total`·`pilot_total`과 따로). 명사 5연속(NC-02)은 어느 문서 종류에서나 **시범**(확인 목록)이다 — 보류 표본 정밀도 67%(고유 이름·사업명이 많음). 보류 표본 정밀도 85% 이상이 확인된 뒤에만 `extra.style.levels: {NC-02: 경고}`로 올린다(프로젝트가 스스로 올릴 수는 있다). 웹북 층은 상자 제목(`p.admonition-title`)을 표제로, 「**표 N.** …」 문단을 원고와 같은 캡션 판정으로 보며, 깨진 HTML의 본문 밖 블록은 여는 태그만 빼고 실행 경고를 남긴다(뒤 글을 지우지 않음).

대장 출처(v1.13, 검증 V-76): 승인 여부와 관계없이 출력 폴더에 기획서(`plan/기획서.md`)가 있으면 8절 용어표(용어·뜻·버릴 동의어)를 층 대장(`terms.yaml`)에 더한다 — 같은 핵심어는 기획서 행이 이기고, 버릴 동의어는 뜻 한정 없는 버린 말이 된다. V93·V109가 이 한 대장을 읽는다. 한 말 한 뜻이 어긋나면(버릴 동의어가 다른 핵심어) V93이 「용어 대장을 읽지 못함 — 기획서 8절 용어표」로 알린다.

V94 번역투 넓힘(v1.13, 검증 V-75): 목록 밖 꼴 셋 — TR-15 가벼운 피동(「…로 구성되었다」「소개되었다」「계획되어 있다」)·TR-16 「~을 보였다」(결과·값·가능성을 목적어로 받는 꼴만 — 관심·반응·웃음·경향을 보였다는 놓아 줌)·TR-17 사물 주어 「보여 준다」(사례·연구·결과가 주어 — 그림·표 주어는 V95 몫) — 은 **시범**(확인 목록)이다. 보류 표본 정밀도 85% 이상이 확인된 뒤에만 올린다.

V109(용어 첫 풀이, 검증 V-47): 대장 핵심어(`kind: word`, 두 글자 이상 — 영문 대문자 약어는 V64 범용 규칙이 맡아 뺀다)가 장(카드 id 첫 마디, 카드가 없으면 렌더 트리 장 경로) 안에서 처음 나오는 본문 문장(표제·표·캡션·인용·코드 밖, 카드 핵심요약 상자 밖)에 풀이가 없으면 지적한다. 풀이로 치는 것: 용어 뒤 괄호 풀이 「용어(풀이)」, 풀이 뒤 괄호 속 용어 「풀이(용어)」, 「용어란·이란」「용어라고 한다·부른다」, 「용어는 …을 말한다·뜻한다·가리킨다·일컫는다」, 풀이 줄표·쌍점(「**용어** — 풀이」), 대장 뜻 낱말의 60% 이상이 그 문장에 있음. 대장이 없으면 「대상 없음」 — 범용 추측을 하지 않는다.

겹침(F111 — 같은 결함을 두 게이트가 세지 않는다): 대장의 code 핵심어는 V93만 세고 V90은 뺀다 · 대장이 버린 말로 적은 낱말(예: 데이타)은 V93만 세고 V94 글자 그대로 규칙은 뺀다 · standard 모드에서는 외래어 변형 사전 낱말을 `PLG-CQ-terminology_inconsistencies`가 세므로 V93·V94가 뺀다.

### 기획서 완전성(신규, v1.12-p2 — 결정 E24) (3)

| id | 검사 | 층 | 수준 |
|---|---|---|---|
| V101 | 기획서 필수 항목 — 절마다 찼다는 기준·자리표시(`미정`·`TBD`·`추후`·`검토 중`·`??`·`…`·`○○`)·`[추정]`·물을 질문의 답·메시지 수(0개 막음, 3~7개 밖 경고) | 본체 | 막음 |
| V102 | 기획서 연결 — 메시지↔장·장↔근거↔조사 질문·장↔시각 계획(「보여 주는 것」+「독자가 이해하게 되는 것」, `시각 없음`은 이유 + 디자이너 관점 동의)·예비 조사 `no` 장은 범위 밖 또는 위험 대응 | 본체 | 막음 |
| V103 | 기획서 변형 일관 — 독자 수준 ⊆ 형식 수준·종류 ↔ 덱 형식·덱 형식 ⇒ 덱 절(다섯 칸, 모든 메시지가 흐름에, 쓰임새 키)·일반용·요약본 ⇒ 판 절·「이해」 칸 배치 나열(V95 사전, 경고) | 본체 | 막음 |

입력은 문서 폴더의 `plan/기획서.md`(정본)를 결정적 파서로 읽은 것이다. 기획서가 없으면 「대상 없음」(단계 거부는 `plan_gate`가 따로 한다), 있는데 읽지 못하면(필수 절 누락 등) V101 막음 1건. **원고 없이 기획서만 있고 기획 다음 단계의 산출물(`writer_state.json`·`plan/approval.json`·`document_*.json`·카드 폴더)도 없으면**(S0 기획 단계) 입력 없음(종료 2)이 아니고, 원고 게이트는 「기획 단계 — 원고 없음」으로 끄고 V101~V103만 판정한다 — 실행 경고에 「기획 단계로 판정 — 원고 없음(찾은 경로 …)」 한 줄, 사람용 표는 끈 원고 게이트를 한 줄로 접는다. 다음 단계 산출물이 있는데 원고를 못 찾으면 경로 문제라 예전처럼 입력 없음(종료 2). 자리표시는 칸 전체가 자리표시뿐일 때 막고(`TBD`·`??`·`○○`·`[추정]`은 칸 어디서든 막음), 문장 안의 「미정·추후·검토 중·…」은 경고. 판 절은 책 형식(webbook·pdf)에 일반용·요약본이 있을 때만 요구한다(덱만 만드는 기획은 판 절 없음). 경고 항목 — 메시지 수 3~7개 밖(「묶기 권장」 안내, 메시지를 자르지 않음)·파서 알림·「이해」 칸이 배치 나열뿐 — 은 알림 지적이라, 그것만 있으면 행이 경고로 낮아져 막지 않는다. 파서 알림 가운데 필수 절의 `malformed_row`(칸 수가 머리와 달라 값이 밀린 행)·`empty_value`(이유 없는 `시각 없음` 등)는 막음. 읽지 못한 숫자(「반드시 미해결」 빈 칸)는 0이 아니라 막음. 지적 위치는 `기획서:<절>[/<장 id>[/<시각 id>]]`. 자리표시 사전은 층 사전 `dicts/plan_placeholders.json`.

**덱 절 다섯 칸(v1.12-h0, 결정 E25)** — 덱 형식이 있으면 14절 「덱 기획」은 `### 1. 목적`·`2. 무엇을`·`3. 어떻게`·`4. 잘`·`5. 질문과 답변` 다섯 칸이고, 지적 위치는 `기획서:덱 기획/<칸>`. V101: 다섯 칸 채움(선택 칸 브랜드 색·백업 장·흐름 시간·드러내기, 드러내기를 쓰면 까닭 필수) 막음 · 뺄 것 빔 경고 · 12절 판정 「반대」·「막음」 막음. V102: 주장마다 근거(장 id·REF id·원고 위치, 장 id 꼴인데 장 구성에 없으면 막음) · 흐름 항목마다 ②의 주장 id · ④ 장 계획이 흐름 항목을 모두 덮음 · 시각은 「보여 줄 것」+「청중이 얻을 것」 또는 「시각 없음 이유」 — 막음, 흐름에 안 쓰인 주장·의사결정·설득 쓰임새(briefing·seminar)의 예상 질문 3개 미만 — 경고. V103: 쓰임새 키가 `bundles/core/deck/usages.yaml`에 있음 — 막음, 명사형 헤드라인(층 사전 `dicts/deck_headline.json`의 결론형 끝 꼴 대조)·장 역할이 이야기 구조 차례를 거스름·발표용과 읽기용(handout) 섞임 「따로 기획」·「청중이 얻을 것」 배치 나열 — 경고. 쓰임새의 구조·밀도는 안내만(상한 아님). 읽기용(handout, `presenter: false`)만이면 발표 방식·장소·시간은 선택, 예상 질문 0개는 어느 쓰임새든 경고(막지 않음). 역할 값은 h1d 역할 패턴 묶음이 생기기 전까지 빈 칸만 본다.

### 기획 이행 대조(신규, v1.12-p7 — 결정 E24 ⑧) (1)

| id | 검사 | 층 | 수준 |
|---|---|---|---|
| V104 | 기획 이행 대조 — 기획 장이 결과물(IR)에 있나 · 장마다 계획 시각 수 > 실제(그림·표·도식) · 덱 흐름 항목마다 보이는 슬라이드의 `plan_msg` · 판 manifest 수준이 기획서 판 절에 있나 | 본체 | 경고 |

입력은 기획서와 결과물 — 책 IR `render/ir/`(장 md·그림 manifest) · 덱 IR `render/deck/deck.json` · 판 manifest `editions/<수준>/edition_manifest.json`(있는 것만). **구조로만** 맞춘다: 기획 장 `C1`은 IR 장 `C1`과 그 아래 점 경로(`C1.1` — 카드 장), 없으면 같은 제목(공백 무시 완전 일치)의 장. 유사도·LLM은 쓰지 않는다. 계획 시각 수는 시각 계획 행 가운데 `시각 없음`이 아닌 것, 실제는 IR 그림 manifest(그림·도식) + 장 md의 표. 장별 계획/실제 수는 측정으로 행의 확인 목록(`records`, 기록만 — 건수 밖)에 남는다. 기획에 없는 본편 장·기획서에 없는 메시지를 단 슬라이드는 알림 「기획 밖 내용 — 기획 개정 또는 별첨」(자르라고 하지 않는다, 별첨 부의 장은 알리지 않음). 기획서가 없는 기존 원고(legacy)·결과물 없음은 「대상 없음」. 메시지가 원고에서 실제로 말해졌는지는 판정하지 않는다 — `/techdoc-review`가 `review_rules --plan-brief`로 검토 지시문의 `<!-- techdoc:plan-brief -->` 자리에 기획서 발췌를 넣고 reviewer가 `nature: 답`으로 지적한다. V104 지적은 규칙 id 그대로 `qc --recurring`이 반복 실수 후보로 모은다.

### 덱(신규, v1.12-h4 — 결정 E23-1·E25) (3)

| id | 검사 | 층 | 수준 |
|---|---|---|---|
| V96 | 덱 수치 대조 — 장 글(헤드라인·글머리·표·차트·카드·takeaway)의 숫자가 원고에 있나 | 본체 | 경고 |
| V97 | 덱 용량·넘침 — 용량 상한 넘음(알림 — 나눈다) · 넘침 예측·웹 실측·PowerPoint 렌더 실측(막음) | 본체 | 막음 |
| V98 | 덱 기획 노출·디자인 — 화면의 기획 낱말·메시지 id·자기 선언·구조 이름표만 단 목차·간지 · 장마다 강조 2곳 이상 · 쓰임새 글 밀도 안내 넘음 | 본체 | 경고 |

입력은 덱 IR `<out>/render/deck/deck.json`(다른 곳이면 설정 `extra.deck.dir`, 껍데기 사용이면 `extra.deck.config: deck.yaml` — deck.json이 없으면 설계 파일에서 만든다). 덱이 없으면 셋 다 「대상 없음」. 지적 위치는 `덱:<장 id>`(칸이 있으면 `덱:<장 id>:<칸>`).

- **V96**: 발표 생성기 수치 대조 그대로 — 식별자·그리기 지시 값·출처 줄·발표자 노트(`notes`)는 보지 않고, 설정 `numcheck_skip_types`의 장 유형은 뺀다. 한 자리 수는 보지 않는다. 원고는 TechDoc 덱이면 **그 판의 책 IR md**(`render/ir/`, 판 덱은 `editions/<판>/md/`), 껍데기 사용이면 설정 `sources` 글롭. 숫자는 값으로 맞춘다(쉼표·전각·소수 끝 0·만/억/조 — `techdoc_core.textnum`, 판 사실 보존 게이트와 같은 함수) — 「12」가 「123」 속에 있다고 통과시키지 않는다. 한글 바로 뒤 숫자(「약30%」·「총3,000명」)는 숫자로 보고 라틴 글자에 붙은 번호(「A12」·「v1.12」)는 보지 않으며, 마침표로 셋 이상 이은 숫자 열(「2026.11.24」)은 성분마다 본다(「11월 24일」과 맞음). 판 덱의 원고는 `editions/<판>/<IR 장 파일 상대 경로>`. 덱 IR만 있는 껍데기 덱은 IR이 적은 기준 `sources_base`(설정 폴더)로 sources를 푼다.
- **V97**: 용량 상한(헤드라인 40자·글머리 5개·표 8행 5열 … 원본 표)은 알림 — 자르지 말고 장을 나누라는 안내, 알림만 있으면 경고로 낮춘다. 넘침은 덱 폴더 `overflow_report.json`에서 읽는다 — `deck_build --report-dir`(생성기 넘침 예측) · `deck_render_check --web`(웹 실측) · `deck_render_check <pptx>`(PowerPoint 렌더 실측, Windows·PowerPoint가 있을 때만 — 없으면 「건너뜀」을 확인 목록에). 그려진 글이 상자 밖이면 **막음**. 측정이 지금 덱 IR과 다르면(낡은 측정) 그 출처 지적은 알림으로 낮추고 다시 재라고 알린다.
- **V98**: 화면 글만(발표자 노트 제외) — 기획 낱말 사전 `dicts/deck_plan_words.json`(적용 규칙은 사전 `_note`) · 자기 선언(V24·V56 꼴, `meta_self_reference.json`) → 「내용으로 바꿔 쓰기」. 강조 자리 = 차트 `highlight`(목록이면 칸마다) · 색 칸(수치 카드·kpis·흐름 단계·층의 색 자리, 카드 `tone`)의 회색 아닌 칸 · 굵게 `**…**` — 색 칸이 모두 서로 다른 뜻 색인 묶음(KPI 3색·단계별 색)은 범주 색이라 세지 않고, 표 칸 글은 색 칸이 아니다. 장마다 한 곳(`deck/roles.yaml emphasis_rule`). 글 밀도는 쓰임새(기획서 덱 절, 없으면 `extra.deck.usage`)의 밀도 단계 → `gate_limits.json` V98 안내 글자 수(상한 아님 — 나누기 안내, 숨김 장·구조 장 제외).
- V93·V94·V95도 덱 화면 글을 읽는다(층 `덱` — `extra.terms.extra_texts` 없이 직접). V95는 시각이 있는 장의 설명 글(리드·글머리·시사점)을 본다.

### 단계 규칙 전달(신규, v1.13 k11 — 설계 G.6) (1)

| id | 검사 | 층 | 수준 |
|---|---|---|---|
| PLG-brief | 카드마다 단계 규칙 묶음(brief) 전달 영수증 — 「규칙 미전달」(영수증 없음) · 「잘못된 영수증」(brief_id가 compile 기록에 없음) · 「낡은 규칙으로 씀」(그 brief 해시 ≠ 지금 규칙으로 다시 compile한 해시) | 본체 | 경고 |

입력은 출력 폴더 곁 파일 `.techdoc/compile_log.jsonl`(`python -m scripts.compile_brief`가 남김)·`.techdoc/brief_receipts.jsonl`(`--receipt`) — 카드 스키마·`writer_state.json`은 보지 않는다. 둘 다 없으면(옛 프로젝트) 「대상 없음」. 영수증이 없어도 작성은 막지 않는다(경고).

### 기존 품질 도구 흡수 (29)

`check_quality`·`format_gate`·`verify_cards`의 지표가 게이트가 됐다(지표 이름·판정 그대로, 측정 함수를 CLI와 함께 씀). 기존 CLI는 같은 결과 계약(`total_fail`·`total_warning`·종료 코드 2)을 내는 래퍼로 남는다. 수준은 도구의 FAIL → 막음, WARNING → 경고 — 단 **분량 게이트는 기록만**(결정 E35 — 어느 층 설정도 올리지 못함; CLI `check_quality`·`verify_cards`도 분량은 「기록」 줄만, 종료 코드 밖). PLG-CQ 문서 지표는 standard 모드에서, self-model 지표·PLG-FG·VC는 self-model 카드에서만 돈다(다른 모드면 「대상 없음」). `--strict` 승격·baseline 회귀는 CLI 전용. 임계 덮어쓰기: `extra.check_quality.size_thresholds`·`extra.verify_cards.thresholds`(예 `{S: 3000}`). standard 모드 카드 분량 기록(PLG-CQ-undersized_cards)은 `extra.check_quality.card_min_chars` **하나**를 측정 기준과 기록 문구에 같이 쓴다 — `tech_report` 800(= `constants.CARD_LENGTH_BY_IMPORTANCE`의 가장 낮은 값). 설정이 없으면(CLI `check_quality` 기본) 종류별 `CARD_LENGTH_RULES` 하한(기술 1500·프로젝트 1800) 그대로. 캡션 번호 꼴은 `numbering.section`을 따른다(F82 — CLI도 프로젝트 설정을 읽는다).

| id | 검사 | 층 | 수준 |
|---|---|---|---|
| PLG-CQ-section_length | 섹션 본문 길이 하한 미달 | 본체 | 기록만 (E35) |
| PLG-CQ-section_citations | 섹션 인용 수 하한 미달 | 본체 | 경고 |
| PLG-CQ-ai_estimate_ratio | AI 추정 표현 비율 초과 | 본체 | 막음 |
| PLG-CQ-undefined_abbreviations | 풀이 없는 약어 3종 초과 | 본체 | 경고 |
| PLG-CQ-terminology_inconsistencies | 외래어 비표준 표기 | 본체 | 경고 |
| PLG-CQ-academic_ratio | 학술 출처 비율 0.35 미만 (`tech_report` 막음) | 본체 | 경고 |
| PLG-CQ-rd_ratio | 기업 R&D 출처 비율 0.24 미만 (`tech_report` 막음) | 본체 | 경고 |
| PLG-CQ-tech_cards_per_section | 섹션당 기술 카드 수 하한 미달 | 본체 | 경고 |
| PLG-CQ-tech_card_block_fill | 기술 카드 7블록 충족률 0.85 미만 | 본체 | 막음 |
| PLG-CQ-undersized_cards | 최소 길이 미달 기술 카드 | 본체 | 기록만 (E35) |
| PLG-CQ-caption_duplicate | 캡션 번호 중복 | 본체 | 경고 |
| PLG-CQ-caption_gap | 캡션 번호 결번 (self-model) | 본체 | 경고 |
| PLG-CQ-caption_dangling_ref | 정의 없는 캡션 번호 참조 | 본체 | 경고 |
| PLG-CQ-self_model_length | self-model 카드 사이즈별 본문 분량 | 본체 | 기록만 (E35) |
| PLG-FG-inline_hierarchy | 인라인 계층번호 (i)(ii)·(a-1) | 본체 | 경고 |
| PLG-FG-top_plain_label | 상위 평문 라벨 (a)(b)(c) | 본체 | 경고 |
| PLG-FG-nonbullet_indent | 불릿 아닌 2·3칸 들여쓰기 줄 | 본체 | 경고 |
| PLG-FG-flatten_risk_indent | 4배수 아닌 리스트 들여쓰기 | 본체 | 경고 |
| PLG-FG-high_list_ratio | 섹션 리스트 비율 50% 초과 | 본체 | 경고 |
| PLG-FG-redundant_summary | 중복 요약 단락 — 종합하면·정리하면 | 본체 | 경고 |
| PLG-FG-control_chars | 본문 제어문자 | 본체 | 경고 |
| PLG-FG-mermaid_label_risk | mermaid 라벨 미인용 특수문자 | 본체 | 경고 |
| PLG-FG-inline_enumeration | 인라인 병렬 열거 — 첫째·둘째 | 본체 | 경고 |
| PLG-FG-visual_density | 시각화 밀도 — 4,000자당 표·그림 1개 미만(`extra.readability.min_visual_per_1000`을 실으면 천 자당 기준) | 본체 | 경고 |
| VC-A | 카드 JSON 읽기 실패 | 본체 | 막음 |
| VC-B | 모르는 schema_version | 본체 | 경고 |
| VC-C | 사이즈별 본문 분량 | 본체 | 기록만 (E35) |
| VC-D | 본문 종결부 컷오프 의심 | 본체 | 경고 |
| VC-E | citation_count 0 | 본체 | 막음 |

standard 모드 산출물 읽기와 기존 품질 도구 흡수는 v1.11-c에서 들어왔다.

## 교정기 제안 — 게이트가 찾고 교정기가 고친다 (v1.12-f2-2)

fail 게이트의 규칙 id(규칙이 없는 신규 게이트는 게이트 id)로 맞는 본체 교정기를 결과 끝 `[교정기 제안]` 줄과
`qc_report.json`의 `fix_suggestions`로 **제안만** 한다. qc는 교정기를 실행하지 않는다.

| 교정기 | 규칙 | 게이트 | 하는 일 |
|---|---|---|---|
| `FX-ledger` | W-021 | — | 사람이 쓴 치환 대장(`--ledger`) 적용 — 행마다 정확히 한 곳, 값·출처·도표 번호 불변 |
| `FX-terms` | P-003 | V93 | 용어 대장 버린 말 → 핵심어, 단위 변이 꼴 → 정본 꼴(조사를 갈라야 하면 보류) |
| `FX-abbr_origin` | Q3-010 | V64 | 약어 장 첫 풀이에 영문 원어 — 문서 안 정의가 근거(사전 `dicts/abbr_origin.json`·`--abbr-dict`에만 있으면 제안) |
| `FX-figure_call` | Q7-006 | V6 | 본문이 부르지 않는 도표 — 아래 설명 문단 첫 문장 끝에 「(표 N)」 |

실행은 사람이 한다. 기본은 dry-run(파일을 쓰지 않고 바꿀 자리만 지적 꼴로), `--apply`일 때만 카드를 고친다.
`--apply`도 문서 자체(이미 있는 정의·캡션)나 확정 대장(terms.yaml·치환 대장)이 뒷받침하는 바꿈만 쓴다 — 사전에만
있는 원어 같은 「확인 필요」 제안은 dry-run 지적 id(내용 주소 `FIX-…`)를 `--accept`로 하나하나 승인해야 적용된다
(지금 제안에 없는 id는 거부). 원어는 풀이 전체가 문서 안 정의와 같을 때만 넣고, 제목·상자 제목에는 넣지 않는다.
인용·코드·수식·인용 표지·링크·굵게 쓴 이름은 건드리지 않고, 바꾸기 전 카드는 `<이름>.bak`으로 남는다.

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.qc_fix "$PROJECT_ROOT" --fixers FX-figure_call            # dry-run
python -m scripts.qc_fix "$PROJECT_ROOT" --fixers FX-figure_call --apply    # 적용
```

## 반복 실수 → P0 승격 — `--recurring` (v1.12-f2-3, 요구 R1-3)

같은 규칙이 여러 문서·여러 판에서 되풀이해 지적되면 지시문이 그 실수를 막지 못한다는 뜻이다. `--recurring`은
게이트를 돌리지 않고 이미 만든 `qc_report.json` 여럿을 읽어 「반복 실수 후보」를 모은다. **보고만 한다** —
`principles.yaml`은 쓰지 않는다. LLM 호출 0회, 입력 순서와 무관하게 같은 보고.

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.qc "$DOC_ROOT" --edition expert            # 판마다 보고에 판 이름을 적어 둔다(선택)
python -m scripts.qc "$WORK_ROOT" --recurring                 # WORK_ROOT 아래 qc_report*.json 모두
python -m scripts.qc "$WORK_ROOT" --recurring a/output/qc_report.json b/output/qc_report.json
```

- **묶음 키** = 규칙 id(게이트 id·`PLG-*`). 문서 = 보고의 `doc`(qc `--doc`, 없으면 `root` 끝 이름), 판 = 보고의
  `edition`(qc `--edition` — expert·general·summary 꼴). 판 이름이 없는 보고는 문서마다 **한 판**으로 접는다 — 같은 문서를 다시 돌린 회차는 판이 아니고 `runs`(보고 수)로만 보인다. 같은 파일, 그리고 같은 문서·같은 판·같은 결과의 보고는 한 번만 센다. 루트 끝 이름이 겹치면(`…/output`) 경로 끝 마디를 늘려 문서를 가르고 경고한다.
- **후보 조건**(둘 중 하나): 서로 다른 문서 `min_docs`(기본 **3**) 이상, 또는 한 문서의 판·회차 `min_editions`
  (기본 **2**) 이상. 값은 `root`의 `techdoc.project.yaml` `extra.recurring`. 보고 머리에 쓴 값과 출처(기본값·설정)를 적는다.
- **결과** `<root>/recurring_report.json`(`techdoc-recurring/1`, `--json`으로 위치 지정) + 사람용 표 `recurring_report.md`.
  항목마다 `rule_id`·`docs`·`editions`·`runs`(보고 수)·`hits`(건수)·세부 규칙 건수(V94 `TR-01` 꼴)·보기 자리 ≤5
  (문서마다 돌아가며)·`already_p0`·`p0_ids`·`findings_refs`·맞는 교정기·**P0 초안**(principles.yaml 형식 검사를 통과하는 꼴,
  문구는 사람이 고친다).
- **「분량 게이트 — P0 승격 대상 아님」**: 게이트 명세에 `measure: size`를 단 분량 게이트(`PLG-RD-text_wall`·`PLG-CQ-section_length`·`PLG-CQ-undersized_cards`·`PLG-CQ-self_model_length`·`VC-C`)는 후보와 따로 묶고 보존 문구 초안만 싣는다(`size_rule: true`). 아래 층 게이트도 `measure: size`를 달면 같다.
- **「이미 P0 — 그래도 되풀이됨」**: `principles.yaml` 항목의 `source`에 그 게이트·규칙 id가 있는 것은 따로 묶는다.
  P0 출처는 규칙 id 단위로 본다 — 세부 규칙(`TR-01`)만 단 P0은 같은 게이트의 다른 세부 규칙을 가리지 않는다(`p0_sub_rules`). 지시문 주입이 듣지 않는 규칙이므로 승격이 아니라 게이트 수준 올림(`gates.level`)·교정기를 검토한다.
- 종료 코드: 0 보고함 · 2 보고 입력 없음 · 4 설정 오류.

**승격 절차(사람)**:

1. `recurring_report.md`를 읽고 후보마다 보기 자리를 확인한다 — 오탐·의도된 예외면 승격하지 않는다. **「분량 게이트」 묶음(게이트 명세 `measure: size`)은 승격하지 않는다** — 분량을 맞추라는 P0은 P0-02와 부딪힌다(보고는 「모자라면 보강, 넘치면 별첨·시각화로 나눔 — 자르거나 메우지 않음」 보존 문구만 싣는다).
2. 승격할 항목을 `bundles/core/principles.yaml`(분야·시리즈·프로젝트 층이면 그 층의 `principles.yaml`, 새 id는 층 머리글자
   `P0-D01` 꼴)에 더한다 — 보고의 P0 초안을 고쳐 쓰고, `source`에 qc 규칙 id와 findings 번호를 단다(`why`에 보고 파일 이름).
3. `python -m scripts.check_prompts --sync-p0`로 지시문 P0 블록을 맞추고 `python -m scripts.check_prompts`로 검사한다.
4. 해당 findings 카드(자식 프로젝트 `plugin_findings.md`)에 승격 사실을 기록한다.
