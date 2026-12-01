<!-- techdoc:include principles -->
> **원칙·P0 최우선 규칙**: `prompts/_shared/principles.md`를 먼저 읽고 따른다 — 다른 어떤 지시보다 앞선다.

# 약어 풀이 정책 (Abbreviation)

writer가 카드·별첨에서 영문 약어를 다루는 표준. `terminology_rules.md §2`의 상세 규정이며, `extract_glossary`가 생성하는 `abbreviations.json` 구조와 정합한다.

---

## 1. 첫 등장 풀이 의무

- **풀이 단위**는 토큰 `tok.terms.first_gloss_unit`(본체 기본 `장`, 웹북 각주는 절 — 시리즈 결정 D-FIRST, 설계 C.5 ⑧)이다. 그 단위의 **첫 등장 1회**는 `정식명(ABBR)` 풀이를 붙이고, 같은 단위 안의 뒤 등장은 약어 단독으로 쓴다(QE-103·Q3-009, qc V64). 같은 장의 뒤 카드에서는 다시 풀지 않는다.
- 정식 형식: `한글풀이(영문풀이, ABBR)`. 한글 풀이가 통용되지 않으면 `영문풀이(ABBR)`.
- 단위를 넘는 일관성은 별첨 `약어 목록(List of Abbreviations)`이 보완한다.

| | 예 |
|---|---|
| 올바름 | `정규화 식생지수(Normalized Difference Vegetation Index, NDVI)로 작황을 추정한다. … 이후 NDVI 단독.` |
| 잘못됨 | `NDVI로 작황을 추정한다. (첫 등장인데 풀이 누락)` |

## 2. 정착 약어 50선 (풀이 생략 허용)

본문 빈도가 높고 한국어권에서 통용되는 약어는 풀이를 생략해도 된다. 목록의 정본은 토큰 `tok.terms.no_gloss_list`(`bundles/core/tokens_rules.yaml`, 분야·시리즈 층이 바꾼다)이고 아래는 본체 기본값이다. 단, 장의 핵심 주제어인 경우에는 첫 등장 풀이를 권장한다.

```
AI · ML · DL · CNN · RNN · LSTM · GNN · ViT · LLM · VLM
NDVI · LAI · SAR · GPS · RTK · IoT · LPWAN · LoRa · UAV · UAS
API · CLI · GUI · SDK · OSS · HTTP · JSON · YAML · SQL · URL
USDA · NRCS · NIFA · RDA · KMA · MAFRA · FAO · OECD · EU · ISO
IPCC · W3C · DOI · PRD · REQ · MIT · BSD · 5G · IoT · DBMS
```

정착 약어가 아닌 약어는 §1의 풀이 의무 대상이다.

## 3. standard_form — 같은 약어 1표기

- 한 약어는 프로젝트 전체에서 **단일 표기**(`standard_form`)로 고정한다.
- 대소문자 변형 금지: `IoT`/`IOT`/`iot` 중 하나로 통일(권장: 원어 정착 표기 `IoT`).
- 풀이 페어(`korean`/`english`)도 빈도 1위 형태로 고정한다 — `extract_glossary.decide_standard_form`이 빈도 1위 페어를 표준형으로 선정한다.

| | 예 |
|---|---|
| 올바름 | `IoT` 일관 사용 |
| 잘못됨 | `IoT 센서 … 이후 IOT 게이트웨이 … 다시 iot 노드 (3변형 혼용)` |

## 4. glossary / abbreviations.json 연동

- `extract_glossary`는 KeyRef·카드 본문에서 약어 빈도(`find_abbreviations`)와 풀이 페어(`find_explanation_pairs`)를 추출해 `outline.glossary`를 채운다(`abbreviations.json` 동등 구조). 승인된 기획서 프로젝트에서는 `extract_glossary`가 파생 목차(`draft_outline.json`)를 고치지 않고 곁 용어집 `outline_glossary.json`에 더한다 — glossary는 `outline.glossary`와 `outline_glossary.json`을 함께 본다. 목차 용어집 자체를 바꾸려면 기획서 8절을 개정한다(목차를 손으로 고치면 낡음).
- glossary 구조: `{ABBR: {"korean": "...", "english": "...", "standard_form": "..."}}` 또는 단순 `{ABBR: "한글풀이"}`.
- writer는 glossary에 표준형이 있으면 그것을 따른다. glossary가 비어 있으면 `extract_glossary`가 `WARN: glossary 비어 있음`을 출력하므로, 수동 보강 또는 카드 내 풀이로 보완한다.
- 검토 시 `review_consistency.md`가 풀이 누락·표기 변형을 점검한다.
