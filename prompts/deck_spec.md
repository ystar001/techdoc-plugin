<!-- techdoc:include principles -->
> **원칙·P0 최우선 규칙**: `prompts/_shared/principles.md`를 먼저 읽고 따른다 — 다른 어떤 지시보다 앞선다.

# 덱 설계 YAML 작성 지시문 (`/techdoc-deck` ④, v1.12-h5, 결정 E23-1)

**승인된 최신 콘티**(`render/deck/storyboard_<장>.md`)를 설계 파일 `render/deck/spec_<장>.yaml`로 옮긴다. 시작 전에 `python -m scripts.deck_storyboard check --doc <out>`이 통과해야 한다(종료 0). 콘티에 없는 장·메시지를 설계에서 새로 만들지 않는다 — 바꾸려면 콘티를 고치고 다시 승인받는다.

본보기: `bundles/core/deck/samples.yaml`(유형 14종 한 장씩, 가상 주제 — 이 품질이 기준). 생성기: `python -m scripts.deck_build`. 설계 규칙은 발표 생성기의 「검토 덱 설계 파일 작성 규칙 v2」를 이식했고, 필드 정의의 정본은 `techdoc_core/deck/spec.py`(`TYPE_FIELDS`·`LIMITS`)다.

## 1. 파일 구조

```yaml
defaults:
  chap: 제2장 시범 운영            # 모든 장의 장 알약(장에서 덮어쓸 수 있음)
options:
  word_wrap: true                  # 선택 — 한글 어절 단위 줄바꿈
slides:
  - {id: 2-01, type: DIV, "no": 2, name: 시범 운영, sections: [[제1절, 반납 절차], [제2절, 시범 일정]]}
  - id: 2-02
    type: T10
    …
```

덱 폴더의 `deck.yaml`이 제목·판·표식·기관·테마·설계 파일 차례(`specs`)·표지·원고 출처(`sources`)를 묶는다. TechDoc 덱에서는 `sources`를 비워 두면 qc V96이 책 IR(판이면 그 판의 md)과 수치를 대조한다.

**모든 본문 장(T1~T11) 공통 필드**: `id`(콘티 장 번호 그대로), `type`, `crumb`(절 이름 · 항 번호), `headline`, `source`(원고 위치 — 「제2장 제1절 · 표 2-4」), 선택 `takeaway`(아래 시사점 띠 한 문장), 선택 `badge`(확정되지 않은 수치 — 「예산 확정 전」), 선택 `item`(항 제목), 선택 `notes`(발표자 노트 — 문자열 또는 목록), 선택 `hidden: true`(숨김 장), 선택 `plan_msg`(콘티 「메시지」 칸의 기획서 메시지 id — 구조 장·질문 대비 장은 생략), 선택 `emphasis`(강조 칸 — 3절). 모르는 필드는 경고되고 덱에 실리지 않는다.

## 2. 내용 원칙

- **원고 그대로**: 수치·단위·명칭은 원고 md에서 그대로 옮긴다. 계산해서 새 숫자를 만들지 않는다 — 원고에 없는 숫자는 qc V96이 잡는다. 원고에 없는 주장·해석·평가어를 더하지 않는다(P0-01·P0-16).
- **헤드라인**: 덱 종류의 헤드라인 꼴(`tok.deck.headline_form`, 본체 기본 결론형 — DP-02) 한 문장, 36자 안팎(최대 40자), 한 줄. 콘티 헤드라인이 길면 뜻을 지키며 고쳐 쓰되, 바뀐 헤드라인은 콘티에도 되돌려 적고 다시 승인받는다.
- **문체**: 원고의 문체 규약·용어 대장을 따른다(qc V93·V94·V95가 덱 글도 본다). 평서문, 비유·의인화·구어 금지, 줄임표 「…」 금지.
- **강조 한 곳**: 콘티 「강조」 칸의 자리에 색 칸·강조 칸 `emphasis`(3절)를 쓰고, 그런 칸이 없는 자리(헤드라인·카드 값 속 낱말)만 `**…**`로 굵게 한다(장마다 강조 한 곳 — qc V98). 굵은 표식은 `<br>`을 넘기지 않게 닫는다.
- **takeaway**: 장 내용을 한 문장으로 묶는 원고의 판단. 원고에 없으면 생략한다(억지로 만들지 않음).
- **badge**: 확정되지 않은 수치가 나오는 장에 단다.
- **source**: 모든 본문 장에 단다(검토자가 원고로 바로 간다). 출처 줄을 그리지 않으려면 deck.yaml `show_source: false` — 그래도 `source`는 남긴다.
- **기획은 무대 뒤에**: 「결론」·「핵심 메시지」·메시지 id·「이번 발표에서는」 같은 기획 낱말은 화면 필드에 쓰지 않는다(`bundles/core/dicts/deck_plan_words.json`, qc V98). 기획 의도는 `notes`에.

## 3. 유형별 필드와 용량 상한 — 넘치면 나눈다

상한을 넘으면 생성기가 경고(`!`)한다. **글씨를 줄이거나 내용을 자르지 말고**, 다른 헤드라인을 가진 장 둘로 나눈다(콘티에도 반영해 다시 승인). 「(이어서)」 장은 만들지 않는다.

| 유형 | 필드 | 상한(넘으면 나눈다) |
|---|---|---|
| **COVER** 표지 | `kicker`·`title1`·`title2`·`subtitle`·`stats: [[이름, 값]]`·`image`·`logo`·`colophon` | — |
| **TOC** 차례 | `headline`·`items: [[번호, 제목, 한 줄 설명]]` | — |
| **DIV** 간지 | `no`, `name`, `sections: [[제1절, 제목], …]` | — |
| **T10** 장 요약 | `messages: [{title, body, ref}] ×3`, `sections: [[제1절, 제목, 장 범위]]` | title 18자, body 55자 |
| **T1** 글머리 | `lead`(선택), `bullets`, `side`(선택, 시각 요소 하나 — 오른쪽) | 글머리 ≤5, 각 80자(side 없으면 120자) |
| **T2** 좌우 분할 | `bullets`(왼쪽), `visuals: [v1, v2?]`(오른쪽 위아래), `ratios`(선택) | 글머리 ≤5, 각 85자 |
| **T3** 수치 카드 | `cards: [[이름, 값, 설명, 색?]] ×2~4`, `visuals`(선택), `ratios` | 값 8자, 설명 45자 |
| **T4** 요약표 | `lead`(선택), `table: {header, rows, widths?}` | 8행 × 5열, 칸 45자 |
| **T5** 도식 | `diagram: {kind: flow｜tiers｜tree｜exchange, …, note?}` | 아래 4절 |
| **T6** 매트릭스 | `matrix: {cols, rows: [[행 이름, 부제?, [[상태, 칸 글], …]]], legend?}` | 6행 × 5열, 칸 32자 |
| **T7** 타임라인 | `timeline: {periods, lanes: [[이름, [칸…]]]}` 또는 `gantt: {years, rows}`, `note` | 레인 ≤5, 칸 30자 / 간트 ≤12행 |
| **T8** 차트 | `chart: {kind, title, categories, series, …}`, `bullets`(선택, 오른쪽) | 글머리 ≤4, 각 80자 |
| **T9** 비교 카드 | `cards: [{title, sub?, tone?, items: [[이름, 값]]} 또는 {title, bullets}] ×2~4`, `note` | 항목 ≤4, 글머리 각 45자 |
| **T11** 그림 | `image: {src, caption?}`, `lead`(선택), `takeaway`(선택) | 그림 안 글자가 화면에서 12pt 이상 |

**색 이름 = 뜻 이름**: 색 칸(카드·kpis 넷째 칸, 흐름 단계·층 셋째 칸, T9 카드 `tone`, 차트 `tone`, 강조 칸 `emphasis.tone`)에는 콘티 「색」 칸의 **뜻 이름을 그대로** 쓴다 — `제안`·`주의`·`위험`·`참고`·`기존`·`중립`(`roles.yaml` `meanings`, 영문 id `proposal`·`caution`·`risk`·`reference`·`current`·`neutral`도 같다). 원본 색 이름 `green`(=제안)·`amber`(=주의)·`red`(=위험)·`blue`(=참고)·`grey`(=중립)도 받지만 뜻 이름을 먼저 쓴다. 뜻은 테마 강조색이 아니다 — 생성기가 테마마다 그 뜻의 색(제안 녹색 계열·주의 주황 계열)으로 그린다. 색을 적지 않은 칸·장식(장 알약·글머리 점·시사점 띠 기본)은 뜻 없는 장식색(회색 계열)과 중립으로 그린다 — 뜻을 칠하려면 반드시 뜻 이름을 적는다. `accent`는 「뜻 없는 장식색」이라 경고가 난다. 같은 대상·같은 값은 덱 내내 한 뜻. 기획서 「색의 뜻」이 기본과 다른 색을 정했으면(예: 「파랑 = 제안」) `deck.yaml`에 `meaning_colors: {제안: '#1d4ed8'}`로 적는다.

**강조 칸 `emphasis`**(장마다 하나 — 콘티 「강조」 칸의 자리): 색 칸이 없는 글머리·표 행·열·lead·시사점 띠·수치 카드에 뜻 색과 흑백 단서(굵게·막대·굵은 테두리)를 단다. 자리 하나 + 뜻(선택, 없으면 굵기만):

| 자리 | 쓰는 장 | 예 |
|---|---|---|
| `bullet: 번호`(1부터) | T1·T2·T8 | `emphasis: {bullet: 2, tone: 주의}` — 「설치 조건」 글머리 |
| `row: 번호`(머리행 빼고 1부터) | T4 | `emphasis: {row: 4, tone: 주의}` — 「제조사 보정식」 행 |
| `col: 번호`(1부터) | T4 | `emphasis: {col: 2, tone: 주의}` — 「맞지 않으면」 열 |
| `lead: true` | T1·T4·T11 | `emphasis: {lead: true, tone: 주의}` — 「확인한 자료에 없다」 |
| `card: 번호` | T3 | `emphasis: {card: 3}` — 회색 카드 가운데 결론 값(뜻 없이 굵은 테두리) |
| `takeaway: true` | 본문 장 | `emphasis: {takeaway: true, tone: 제안}` — 점검 요청 띠(띠는 기본이 회색 장식이라 뜻 색을 칠하려면 tone을 적는다 — 없으면 회색 띠 그대로) |

강조 칸을 쓴 자리에는 `**…**`를 따로 달지 않는다(생성기가 굵게 그린다 — 굵게까지 달면 강조가 둘로 세어진다). 차트 막대를 회색으로 두고 글머리를 강조하려면 차트에 `tone: 중립`. 번호가 범위를 벗어나거나 그 장에 없는 자리면 생성기가 설계 오류로 멈춘다.

매트릭스 상태: `done`(확보) · `doing`(진행) · `todo`(착수 전) · `hi`/`mid`/`lo` · `risk` · `info` · `na`(해당 없음) · `plain`.

## 4. 시각 요소 `visuals`·`side`·`chart`·`diagram`

모두 `title`(선택)과 `note`(선택)를 가질 수 있다.

| kind | 필드 | 쓰는 곳 |
|---|---|---|
| `column`·`bar`·`line`·`stacked`·`stacked_bar`·`doughnut` | `categories`, `series: [[이름, [값…]]]`(≤3계열, ≤10범주), `fmt`(정수 `"#,##0"`), `axis: [최소, 최대]`(선 그래프만), `highlight: 범주 번호`(강조 한 곳 — 그 막대의 뜻은 `tone: 제안`처럼 적는다. tone이 없으면 뜻 없는 장식색, 나머지 막대는 회색), `tone`(highlight가 없으면 첫 계열 전체의 뜻 — 회색 막대는 `tone: 중립`) | 통계·추이·구성 |
| `table` | `header`, `rows`, `widths` | 작은 표(≤6행) |
| `steps` | `steps: [[이름, 값]]` ≤4 | 층위·단계 수치 |
| `kpis` | `items: [[이름, 값, 설명, 색?]]` ≤4 | 오른쪽 작은 수치 카드 |
| `boxes` | `items: [[제목, 본문]]` ≤5(본문 60자) | 항목 나열 |
| `bars` | `items: [[이름, 값]]`, `unit`, `max` | 응답률·비중 |
| `stages` | `items: [[이름, 단계(-1~3), 표기]]` | 대상별 단계 |
| `bullets` | `items: […]` | 보조 글머리 |
| `image` | `src`(설계 파일 기준 상대 경로, .svg·.png) | 작은 그림 |

**도식(`diagram`, T5)**: `flow` 단계 2~5(제목 16자, 본문 50자) · `tiers` 층 2~5(이름 12자) · `tree` 뿌리·갈래 2~5·갈래당 자식 ≤2 · `exchange` 두 주체가 서로 주는 것(이름 16자, 설명 40자).

## 5. YAML 주의

- 쉼표·콜론·`#`·`[`·`{`가 든 문자열, `**`·`-`·`>`·`%`로 시작하는 문자열은 큰따옴표로 감싼다.
- 연도 범주는 문자열로: `categories: ["2025", "2026"]`. 차트 값은 숫자(따옴표 없이).
- `no:`는 YAML에서 거짓으로 읽히므로 `"no": 2`처럼 따옴표를 단다.

## 6. 그림

- `T11`·`kind: image`는 `.svg`·`.png`를 받는다. 발표용 그림은 제목 띠를 빼고 본문 영역 비율(약 2.2:1)로, 글자 20px(≈11pt) 이상.
- **도판은 병렬로 맡기지 않는다** — 조정자가 직접 만들거나 직접 검수한다.
- qc V96은 SVG 안 글자를 대조하지 않는다 — 그림 속 수치는 그림을 만든 데이터를 원고와 따로 대조한다.

## 7. 검사 (설계 파일마다, 경고를 0으로)

```bash
cd ${CLAUDE_PLUGIN_ROOT}
python -m scripts.deck_build --doc "$OUTPUT_DIR" --config "$OUTPUT_DIR/render/deck/deck.yaml" --formats pptx   # 경고(!) 0
python -m scripts.qc "$PROJECT_ROOT" --gates V96,V97,V98      # 원고에 없는 숫자 0 · 넘침 0 · 기획 노출 0
```

남은 숫자는 계산값·오기·연도 축 이름표 가운데 무엇인지 확인해 고치거나 사유를 보고한다. 원고 쪽 오류면 덱에서 고치지 않고 `render/deck/원고_확인사항.md`에 적는다.

## 8. 끝 기준

- 콘티 장 번호·차례·헤드라인·메시지(`plan_msg`)와 설계 장이 일치
- 생성기 경고 0 · V96 미대조 숫자 0(남으면 사유) · V97 넘침 0
- 본문 장마다 `source`, 확정 전 수치에 `badge`, 장마다 강조 한 곳
- 끝에 한 줄 보고: 설계 파일 · 장 수 · 경고 · 미대조 숫자 · `원고_확인사항.md` 건수
