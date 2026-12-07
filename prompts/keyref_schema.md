<!-- techdoc:include principles -->
> **원칙·P0 최우선 규칙**: `prompts/_shared/principles.md`를 먼저 읽고 따른다 — 다른 어떤 지시보다 앞선다.

# KeyRef 메타데이터 스키마

researcher subagent는 수집한 각 레퍼런스를 `KeyRef/<index>_<source_short>.md` 파일로 저장한다. 파일 상단에 YAML frontmatter로 구조화 데이터를 기록하며, `pydantic KeyRefSchema`로 엄격 검증된다.

## 파일 포맷

```
---
<YAML frontmatter>
---

<원문 요약 또는 원문 일부 — 한국어/영어 모두 허용. 2,000자를 넘는 긴 발췌는 맨 앞 `## 발췌` 절에(아래)>

[인용 위치 메모]
- 섹션 1.1.1에서 정확도 수치 인용 예정
- 섹션 2.3의 프로젝트 타임라인 참조
```

## 필수 필드 (schema validation 필수)

```yaml
schema_version: "0.2.0"          # techdoc_core.constants.SCHEMA_VERSION과 같은 값
id: REF-023                      # REF-xxx 형식, 3자리 숫자
category: 학술                    # 정부공공|국제기구|학술|기업R&D|전문연구기관|산업시장|뉴스
source: MIT CSAIL                 # 기관·출판사·사이트
institution: MIT CSAIL            # 연구 소속 (선택)
authors: [Park, J., Smith, K.]    # 저자 리스트
year: 2024                        # 발행 연도. 모르면 null — 「연도 미상」으로 렌더 (v1.13, 지어내지 않음)
venue: IEEE IoT Journal           # 학회·저널·기업명 (선택)
title: "Low-power LoRa mesh for precision irrigation"
url: https://...                  # 원본 URL (WebFetch 가능한 경우)
excerpt: "..."                    # 원문 문장 그대로 — key_numbers 값이 든 문장 포함 (2,000자 넘으면 본문 `## 발췌` 절로, 자르지 않음)
reliability: 확인됨                # 확인됨|단일출처|미확인|AI지식
related_sections: ["1.1", "2.3"]  # 본 REF가 인용될 섹션 ID
```

## 확인 수준·기준 시점 (선택 칸, v1.13 k9 — QD-101)

칸이 없는 옛 KeyRef는 그대로 읽힌다(`verified` = 미확인으로 셈). `schema_version`은 0.2.0 그대로.

```yaml
verified: 원문          # 원문 > 초록 > 발췌만 > 미확인 — 실제로 읽은 것만 (기본 미확인)
locator: "4절 표 2"     # 원문·초록이면 확인 위치(쪽·절·표). `verified: {level: 원문, locator: …}` 꼴도 읽는다
as_of: "2024-06"        # 값의 기준 시점 YYYY 또는 YYYY-MM (발행 연도와 다를 때)
source_kind: 학술       # 학술|정부공공|기관보고|산업|보도|협동지도|기타 — 협동지도 자료를 학술로 세지 않게
```

- 참고문헌(웹북·HTML·DOCX·MD)은 적힌 칸을 「확인 수준: 원문 · 기준 시점: 2024-06」 한 줄로 같은 문구로 보인다.
- 검토자가 `adds_fact` 지적에 `checked: 원문`을 달았는데 이 KeyRef의 `verified`가 더 낮으면 `review_rules --check-facts`가 「확인 수준 어긋남」으로 막는다(QD-107).

## 긴 발췌 — 본문 `## 발췌` 절 (F106)

원문 발췌가 2,000자를 넘으면 frontmatter `excerpt`에 넣지 않고 **본문 맨 앞 `## 발췌` 절에 글자 그대로** 둔다. frontmatter `excerpt`는 빈 문자열(`excerpt: ""`)로 남긴다(스키마는 그대로). **자르지 않는다** — 근거를 분량 때문에 버리지 않는다.

```
---
...
excerpt: ""
...
---

## 발췌

<원문 발췌 전문 — 글자 그대로>

<!-- techdoc:excerpt-end -->

원문 요약 메모 …
```

이미 frontmatter에 긴 발췌를 넣은 KeyRef는 `python -m scripts.keyref_tidy <KeyRef 폴더> --apply`가 같은 꼴로 옮긴다(기본은 보고만, 원본은 `KeyRef_backup_tidy/`). `build_reflist`·참고문헌 쪽·`dedupe_keyref`는 frontmatter가 비면 이 절을 발췌로 읽는다(같은 전문).

## 확장 메타데이터 (기술연구·카드 연결)

### key_numbers
문서에서 직접 인용 가능한 구체 수치. **문자열만** — `{항목: 값}` dict 대신 `"항목: 값"` 문자열로 쓴다 (F61).
**발췌 속 원문 문장에서만** 뽑는다 — 값마다 그 값이 든 원문 문장을 발췌에 둔다(발췌 상한 없음, F106). key_numbers는 독자에게 보이지 않으므로 발췌에 없는 값은 독자가 되짚을 수 없다(qc V108, 본문 수치는 V107 — 경고):
```yaml
key_numbers:
  - "정확도 94.3% (기존 81% 대비 13.3%p 향상)"
  - "소비전력 0.8W (업계 평균 2.1W)"
  - "배포 규모 500 노드, 농지 12km²"
```

### technologies (카드 생성용)
본 REF에 등장하는 기술 (하나 이상):
```yaml
technologies:
  - name: "LoRa-Mesh Precision Irrigation"
    type_tag: "통신·센싱"
    key_metrics: ["정확도 94.3%", "소비전력 0.8W"]
    importance: high              # high|medium|low
  - name: "Adaptive Water Scheduling Algorithm"
    type_tag: "제어"
    importance: medium
```

### projects (카드 생성용)
본 REF에 등장하는 연구 프로젝트:
```yaml
projects:
  - name: "SMART-IRRI-2024"
    institution: "MIT CSAIL"
    pi: "Dr. Park, Junho"
    period: "2023.01-2025.12"
    budget: "$3.2M"
    sponsor: "NSF IoT-Agri"
    importance: high
```

### products (카드 생성용)
본 REF에 등장하는 제품·솔루션:
```yaml
products:
  - name: "AgriLink X2"
    maker: "AgroTech Inc."
    country: "USA"
    deployed_at: "California Central Valley, 500 nodes"
    price_range: "$500-800/node"
    importance: medium
```

## 검증 실패 처리 (schema drift)
researcher subagent가 생성한 YAML이 KeyRefSchema 검증 실패 시:
1. **1차 재생성 요청**: 실패 이유 알려주고 다시 YAML만 출력
2. **2차 실패**: 해당 REF 스킵, `TECHDOC-E022` 로그
3. 최종 `build_reflist.py`가 유효 REF만 `reference_list.json`에 포함

## 파일명 규칙
```
KeyRef/
├── index.json           # 모든 REF의 인덱스 (build_reflist.py 출력)
├── 001_국토부_스마트시티.md
├── 002_FAO_SmartIrrigation.md
├── 023_MIT_LoRaMesh.md
└── ...
```
- `<index>_<source_short>.md`
- index는 3자리 (001~999)
- source_short는 공백·특수문자 제거, 최대 20자

## 연결 관계

### REF → 카드
카드 작성 시 `ref_ids` 배열에 포함된 REF만 인용 가능.

### REF → 별첨
별첨 작성 시 Round 6 추가 REF를 별첨 전용으로 수집 가능 (본문 REF와 중복 허용).

### 섹션 매핑
`related_sections` 필드로 섹션별 REF 커버리지 계산 (섹션당 18~22건 목표).
