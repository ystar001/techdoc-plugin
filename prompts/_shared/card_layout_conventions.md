# 카드 레이아웃 컨벤션 (writer·rewrite subagent 참조)

작성 산출 정본은 **카드 꼴**(아래 Self-model 모드 — `output/cards/<card_id>_card.json` + 진행 기록
`writer_state.json`)이다(검증 V-62). `/techdoc`·`/techdoc-write`·writer가 새로 쓰는 원고는 모두 이 꼴이다.

## 옛 standard 원고 (읽기 전용)

옛 standard 원고(`document_draft.json`·`document_final.json`·`sections/section_<id>.json`)는 새로 쓰지 않는다. 이미 있는 폴더는 qc·렌더·notion이 전처럼 읽는다. 그 꼴:

- 카드 = `blocks` dict, 키는 카드 type별 고정:
  - tech 7키: `overview`, `principle`, `components`, `performance`, `pros_cons`, `differentiation`, `references`
  - project 7키: `background`, `organization`, `methodology`, `results`, `implications`, `followup`, `references`
  - product 6키: `background`, `features`, `specifications`, `deployment`, `market`, `references`
- 각 키 값 = HTML fragment 문자열
- `self_check` 필드는 카드 JSON의 최상위에 위치 (Plan A — `SelfCheckResult` 스키마 참조)

## Self-model 모드 = 카드 꼴 (작성 산출 정본, v0.2.0 엄격 표준)

`output/cards/<card_id>_card.json` 1파일 = 카드 1개. 카드 = `sections` dict.

### 카드 종류별 블록 → 절 (검증 V-62 — writer가 읽는 지시문은 모두 이 꼴)

카드 종류별 블록은 블록 차례대로 `sec1`부터 한 절씩 담고 블록 이름은 절 `title`에 적는다(위치 기본 헤딩으로 바뀌지 않게). 절 `body`는 마크다운(표·목록·캡션은 「정본 캡션 꼴」).

| 카드 | `type` | 절 (`title` = 블록 이름) | 블록 밖 칸 |
|---|---|---|---|
| 기술 | `tech` | sec1 기술 개요·배경 · sec2 작동 원리 · sec3 구성 요소 · sec4 성능 지표 · sec5 기술적 장단점 · sec6 차별점·한계·발전방향 | — |
| 프로젝트 | `project` | sec1 프로젝트 배경·목적 · sec2 수행 체계 · sec3 연구 방법론 · sec4 핵심 결과 · sec5 시사점·기술 기여 · sec6 후속 연구·파급 효과 | `meta` |
| 제품 | `product` | sec1 배경·개발 동기 · sec2 핵심 기능·차별점 · sec3 기술 사양 · sec4 실제 도입 사례 · sec5 가격대·시장 위치 | `meta` |
| 장 개요 | `overview` | sec1 개요 | — |
| 종합 분석 | `analysis` | sec1부터 비교 매트릭스·타임라인·요약·한계(qc V110) | — |

- 「근거·인용」 블록은 절로 두지 않는다 — 핵심 출처 REF id는 `references_used`와 `ref_ids`에(카드 끝 「인용 참고문헌」 줄은 렌더가 본문·캡션·요약·결론이 실제로 인용한 `[REF-xxx]` 전부에서 만든다 — `references_used`에만 있고 본문에 인용하지 않은 id는 줄에 나오지 않는다), 각 REF가 무엇을 뒷받침하는지는 그 REF를 인용한 본문 문장에 쓴다. 참고문헌 목록은 렌더가 KeyRef에서 만든다.
- 메타 헤더는 카드 최상위 `meta`(dict) — 프로젝트 `institution`·`pi`·`period`·`budget`·`sponsor`, 제품 `model`·`maker`·`country`. 렌더가 카드 맨 앞 「개요 정보」 절(「- **수행 기관**: …」 목록)로 모든 형식에 싣는다. 이 밖의 키는 독자 글에 실리지 않는다(렌더 보고가 「실리지 않은 meta 키」로 알림). 분할 카드는 첫 조각에만 `meta`를 둔다 — 여러 조각에 있으면 「개요 정보」는 meta가 있는 첫 조각 것만 실리고, 다르면 렌더 보고가 알린다.
- 핵심요약 `quick_summary`, 시각 필드 `figures`·`diagrams`, 정형 블록 `formal_blocks`, 결론 `conclusion`도 카드 최상위 칸이다.
- `figures`의 `path`는 **출력 폴더 기준** 상대 경로다(예: `figures/A.1_fig_bench.png` = `<출력>/figures/A.1_fig_bench.png`). 렌더(`--cards-dir`)가 출력 폴더에서 찾아 IR로 옮긴다. 찾지 못한 그림은 `render/render_report.json`의 `missing_figures`에 남는다.

### 별첨 카드 (검증 V-62)

별첨은 분할 카드 둘 — `cards/A.<번호>.L1_card.json`·`cards/A.<번호>.L2_card.json`(`parent_id` = `A.<번호>`, `type` = `tech_appendix`|`project_appendix`, `source_card_id` = 본문 카드 ID, `title` = `[기술 심층분석] <이름>`·`[프로젝트 심층분석] <이름>`). 블록(기술 10·프로젝트 11)을 차례대로 L1 `sec1`~`sec6`, 남은 블록을 L2 `sec1`부터 담는다(블록 이름은 절 `title`). 「전문 참고문헌」 블록은 주석이 있는 독자 글이라 절로 둔다. 프로젝트 별첨 메타는 L1의 `meta`. 수식은 본문 `$$…$$`, 도식·차트는 `diagrams`·`figures`. 렌더(`--cards-dir`)가 두 조각을 `A.<번호>` 한 장으로 합쳐 별첨 부에 싣는다.
구 0.1.0 카드는 `python -m scripts.migrate output/`로 0.2.0 변환 후 사용한다.

### 카드 식별자 (F13 — 강제)

- `card_id`: split marker 포함 단일 식별자 (예: `A-14.1.L1`, `D1.L2`).
- `parent_id`: 부모·시리즈 ID (예: `14.1`). split 없는 카드는 빈 문자열.
- 구 `section_id`/`appendix_id` 이중 필드는 금지 — migrate가 통합한다.

### 제목 (F14 — 강제)

- `title`: 정제된 학술 제목만 (`농업 데이터 표준`).
- `split_summary`: 운영 미주(`분할 1/3`·`§1~§3`·`(L1, 10p)`)는 이 필드로 분리. 본 제목에 인라인 금지.

### 섹션 키 (F3 — 강제: 위치만)

- 섹션 키는 **위치만** `sec1`~`sec6`. 서술명·동의 변형(`sec3_trends_international` 등) 금지.
- 서술 헤딩은 각 섹션의 `title` 필드에 (위치 기본값: sec1 정의·범위 / sec2 원리·구조 / sec3 국내외 동향 / sec4 구성요소·방법론 / sec5 한계·도전 / sec6 전망).

분할 카드 예(별첨처럼 절이 여섯을 넘는 글):

```json
{
  "card_id": "A-14.1.L1",
  "parent_id": "14.1",
  "title": "농업 데이터 표준",
  "split_summary": "분할 1/3",
  "sections": {
    "sec1": {"title": "정의·범위", "body": "본문 ..."},
    "sec3": {"title": "국내외 동향", "body": "본문 ..."}
  }
}
```

### 본문 키 (F1 — 강제)

- 각 섹션 본문은 단일 `body` 키. `narrative`·`content`·`blocks` 변형 금지(migrate가 흡수).

### 본문 인라인 메모 금지 (F4)

- 자체 검증·운영 메모를 본문에 인라인 부착 금지. `self_check.notes` 배열로 분리.

## 서식·다이어그램 저작 규칙 (F39·F41·F24·F50)

두 모드 공통. 처음부터 아래대로 저작해야 render·gate에서 깨지지 않는다.
(`check_quality`/`format_gate`가 위반을 결정론적으로 측정한다.)

### 구조 데이터 표현 (F41)

- **구조 데이터**(매핑·비교·규약·계층 목록)는 **표 또는 리스트**로 작성한다. 산문 한 문단에
  녹여 넣지 않는다.
- **코드블록**(```` ``` ````)은 **진짜 의사코드·함수 signature·JSON·if/else 규칙**에만 쓴다.
  표기 규약·매핑표·비교표·ASCII 트리(`├─└─`)를 코드블록에 넣지 않는다 — 표/리스트/flowchart로.
- **병렬 열거**("첫째 …, 둘째 …, 셋째 …")는 **불릿 리스트**로 쪼갠다. 도입 문장("핵심은 세
  가지다")과 결론·전환 문장은 리스트 밖 별도 문단으로 보존한다.
- 인라인 가짜 계층번호 `(i)/(ii)/(a-1)`·상위 평문 라벨 `(a)(b)(c)`로 계층을 흉내내지 않는다.
  계층은 **중첩 md 리스트(2단계 이상 4칸 들여쓰기)**로 표현한다.

### mermaid 라벨 인용 (F39)

특수문자(공백·`·`·괄호·숫자로 시작하는 토큰)가 든 라벨은 **반드시 따옴표로 감싼다**. 안 그러면
mermaid parse가 실패해 그림이 통째로 안 나온다.

- subgraph 제목: `subgraph id["사과·감귤"]` (raw `subgraph 사과·감귤` 금지)
- 엣지 라벨: `A -->|"TAW=1000(θFC-θWP)Zr"| B` (raw `-->|…(…)…|` 금지)
- xychart 축: `x-axis ["기초선", "2026목표"]` (숫자머리 토큰 인용)
- 줄바꿈은 `<br/>`로 — mermaid는 리터럴 `\n`을 해석하지 않는다.

### 서식 혼용 (F24)

서술형과 개조식은 **상호배제가 아니다**. 한 카드 안에서 논문형 서술 문단과 불릿 리스트를
**자유롭게 혼용**한다(문서 style이 `혼합형`일 때 특히). 원리·배경·해석은 서술 문단으로,
병렬·순차 항목(요건·단계·비교·구성요소)은 리스트로 표현한다. "서술형이라 리스트를 쓰면 안
된다"는 오해로 열거를 산문에 뭉치지 말 것.

### 시각화 밀도 (F50)

문서는 텍스트 위주가 되지 않도록 **시각 요소를 적극 사용**한다.

- 섹션/카드당 **최소 1개** 시각 요소(표·그림·차트·mermaid)를 목표로 한다. 특히 본문이 긴
  카드(3000자 이상)는 시각 요소 없이 산문만으로 채우지 않는다.
- 수치·비교·분류·절차·구조는 **표 또는 다이어그램**으로 먼저 제시하고 본문으로 해석한다.
- 카드의 `figures`(`{path, caption}`)·`diagrams`(`{mermaid, caption}`) 필드를 적극 채운다.
- 그림·표 번호는 **`caption` 앞에** 적는다(예: `"caption": "그림 1.1-1. 관수 제어 흐름"`). 렌더 산출물에는
  캡션만 실리므로 번호를 `id`에만 넣으면 번호가 사라진다 — `/techdoc-qc` V89가 경고한다(F82).
- `check_quality` format_gate의 `visual_density`가 밀도 부족을 WARNING으로 표시한다.

### 정본 캡션 꼴 (검증 V-54)

qc(V6·V12·V17)와 렌더러가 같은 꼴로 읽는다. 이 꼴 밖이면 캡션 결손·결번으로 막힌다.

- 본문 캡션 줄: `**표 1.1-1.** 관측 항목과 주기` — 굵게 안에 「종류 + 번호 + 마침표」, 굵게 뒤 빈칸과 명사구 제목.
  도표에 붙여 한 줄로 둔다. 제목은 마침표로 끝내지 않고, 출처 `[REF-xxx]`는 캡션이 아니라 설명 글에 단다(V17).
- 카드 시각 필드·차트 블록: `"caption": "그림 1.1-1. 관수 제어 흐름"` — 번호 뒤 마침표와 빈칸.
- 번호: `<카드 id>-<카드 안 순번>` — 카드마다 표와 그림을 따로 1부터 등장 차례대로 매긴다(`1.1-1`, `1.1-2`, 별첨 `A.1-1`).
  결번·역전·0번은 V12가 막는다.
- 본문에서 부름: 도표마다 본문이 번호로 한 번 이상 부른다(「표 1.1-1에서 보듯 …」). 부르지 않은 도표는 V6이 「부르지 않음」으로 지적한다.
- `python -m scripts.check_prompts`(검사 `caption_examples`)가 지시문 안 캡션 예시를 이 꼴로 본다.

### 정형 사양 블록 (F32 — 방법론·표준 카드)

SW 정형화 대상(함수·상태벡터·파라미터)을 담는 방법론·표준 카드는 산문 대신 **구조화 `formal_blocks`**를 채운다. render가 본문 정형 박스로 출력하고 CSV/JSON Schema로 추출한다.

```json
"formal_blocks": {
  "function_spec": [{"name": "...", "signature": "f(x) -> R", "io": "...", "unit": "...", "range": "...", "default": "...", "source": "§..."}],
  "param_table": {"columns": ["param", "value", "unit", "source"], "rows": [["Kc", "1.15", "-", "REF-0012"]]},
  "state_vector_schema": { "type": "object", "properties": { "...": {"type": "number"} } }
}
```

- 함수 시그니처·파라미터 값·출처(`[REF-xxx]`)는 본문 근거와 일치시킨다.
- 이 카드는 `formal_section: true`로 표시하면 `--variant general`(일반용)에서 자동 제외된다(F36).

## 어느 모드를 사용해야 하나

- 새로 쓰는 원고는 언제나 카드 꼴 — `/techdoc` 통합 파이프라인·`/techdoc-write`·`/techdoc-rewrite`·`/techdoc-write --single-call` 모두.
- 옛 standard 원고 폴더는 읽기만 한다(qc·렌더 `--input`·notion). 고쳐 쓸 때는 `/techdoc-rewrite`의 옛 원고 분기.
- `output/`에 두 꼴이 섞이면 카드 꼴을 우선합니다 — `cards/*_card.json`이 있으면 `writer_state.json`·`document_draft.json`이 함께 있어도 카드 꼴(`scripts.card_layout.detect_mode`, 검증 V-62).
