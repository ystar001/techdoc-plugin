---
description: Step 2 - researcher subagent × 3 병렬로 5라운드 본문 자료 조사. 대학·기업·연구기관 77% 가중, 섹션 범위 분할 (A/B/C)
allowed-tools: Bash, Read, Write, Agent
argument-hint: "--outline FILE [--type 기술보고서|연구보고서|사업계획서|정책보고서|교육자료] [--depth quick|standard|deep] [--ref file:...|url:...|site:...] [-o OUTPUT]"
---
<!-- techdoc:include principles -->
> **원칙·P0 최우선 규칙**: `prompts/_shared/principles.md`를 먼저 읽고 따른다 — 다른 어떤 지시보다 앞선다.
<!-- techdoc:paths -->
> **경로 규약**: `python -m scripts.*`는 플러그인 폴더에서만 돈다 — bash 블록마다 먼저 `cd "${CLAUDE_PLUGIN_ROOT}"`. 사용자 파일 경로는 그 전에 프로젝트 폴더 기준 **절대 경로**로 채운다 — 출력 폴더 기본값은 `$CLAUDE_PROJECT_DIR/output`, 사용자가 준 상대 경로(`-o`·`--doc`·`--input`·`--cards-dir`·`--toc` 등)는 `$CLAUDE_PROJECT_DIR/<경로>`로 바꿔 넘긴다. 상대 경로를 그대로 넘기면 플러그인 폴더 안을 보게 되고, 그 폴더는 플러그인 갱신 때 통째로 바뀐다. `$CLAUDE_PROJECT_DIR`가 비어 있으면(Bash 도구에서 비는 일이 있다) 세션을 연 프로젝트 폴더의 절대 경로를 글자로 채운다 — 플러그인 폴더 안 경로는 `plan_gate`·`deck_storyboard`·`qc`(종료 4)·`render`(종료 2)가 거부한다.

# /techdoc-research — 자료 조사 (5라운드)

3개 researcher subagent를 **병렬**로 호출해 섹션 범위를 나눠 조사합니다.

## 0단계 — 기획 게이트 (결정 E24, 가장 먼저)

승인된 최신 기획서(`plan/기획서.md` + 사용자 승인 도장)가 있어야 이 명령을 진행한다. `$OUTPUT_DIR` = `-o` 출력 폴더(없으면 `--outline` 파일이 있는 폴더).

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.plan_gate check --doc "$OUTPUT_DIR" --stage research --outline "$OUTLINE_FILE"
```

- **실패면 이 명령의 다른 단계를 실행하지 않고 이유와 next_command만 보고**한다 — 출력의 `plan_gate <단계>: <이유>` 줄과 `다음:` 줄을 그대로 사용자에게 전하고 멈춘다(종료 1 막음 · 2 기획서 없음 · 4 설정 오류). 막힌 채로 아래 단계를 「일단」 진행하지 않는다.
- 게이트를 끄는 플래그·환경 변수는 없다. 승인 도장은 사용자가 `/techdoc-plan-approve`를 직접 입력할 때만 찍힌다 — 이 명령과 서브에이전트는 승인을 실행하지 않고, 승인 토큰을 셈하거나 옮겨 적지 않는다(P0-14).
- 승인 뒤 목차(`draft_outline.json`)는 `python -m scripts.plan_gate outline --doc <출력 폴더>`가 기획서 6절에서 만든다. 손으로 고친 목차는 낡음(`stale`)으로 거부되니 목차를 바꾸려면 기획서를 개정한다.
- `$OUTLINE_FILE` = `--outline` 파일. 승인된 기획서 프로젝트에서는 기획서에서 파생한 `<출력 폴더>/draft_outline.json`만 읽는다 — 다른 목차(`final_outline.json`·손으로 만든 파일)를 주면 게이트가 `stage_requirement`로 막는다. `extract_glossary`는 파생 목차를 고치지 않고 곁 용어집 `outline_glossary.json`에 더한다(용어를 목차에 넣으려면 기획서 8절 개정).
- **기존 원고(legacy)**: 기획서 없는 기존 원고 폴더는 이 명령이 막힌다(내용 단계) — 다음 명령은 이전 경로 `/techdoc-plan --from-existing`(골격 `python -m scripts.plan_gate migrate --doc <출력 폴더>`).

## 입력 분석
`$ARGUMENTS`에서 추출:
- `--outline FILE` (필수, draft_outline.json 경로)
- `--type <문서유형>` (기본: 기술보고서)
- `--depth quick|standard|deep` (기본: standard)
- `--ref file:path | url:URL | site:URL` (옵션, 사용자 참고자료)
- `-o DIR` (기본: `$CLAUDE_PROJECT_DIR/output`)

## 섹션 범위 분할 규칙

outline의 섹션 개수 N에 따라 분할:
- N ≤ 3: researcher 1개만 호출 (분할 의미 없음)
- 4 ≤ N ≤ 6: 2개 (A, B)
- N ≥ 7: 3개 (A: 1~4, B: 5~7, C: 8~N)

섹션 ID 리스트를 각 researcher에 정확히 전달 (중복·누락 금지).

## 서브에이전트 브리프 조립 (원칙 주입, F103·요구 R1-1)

<!-- techdoc:brief-assembly -->
researcher를 부르기 전에 메인 세션이 브리프를 조립한다. 빼먹으면 문서 종류·분야·시리즈·프로젝트 층의 P0과 분야 낱말이 서브에이전트에 닿지 않는다.

1. `python -m scripts.check_prompts --project <project_root> --print` — 층을 겹친 원칙(P0 + 분야 낱말)을 얻는다. `<project_root>`는 `techdoc.project.yaml`이 있는 폴더(없으면 출력 폴더 — 본체 원칙만 나온다). 종료 코드가 0이 아니면 멈추고 오류를 보고한다.
2. 지시문 틀 `prompts/briefs/research.md`의 `{…}` 자리를 채운다(목표·입력·산출·끝 기준·관련 규칙 id). `{brief_path}`는 아래 compile 출력 첫 줄.
3. 브리프 = ① 1의 출력 전문(줄이거나 빼지 않음) ② 채운 틀 ③ 아래 호출 인자. 병렬 호출이면 모든 호출에 같은 ①과 같은 `{brief_path}`를 넣는다.

### 단계 규칙 묶음과 영수증 (v1.13 k11)

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.compile_brief --run "$OUTPUT_DIR" --stage research
```

- 표준 출력 첫 줄(brief 경로)을 틀의 `{brief_path}`에 채운다. 종료 코드가 0이 아니면 오류를 보고하고 멈춘다.
- researcher 끝 보고의 `brief_id`로 그룹마다 영수증을 남긴다(대상 `research-A`·`research-B`·`research-C` — `$GROUP`은 그 호출의 그룹, `$BRIEF_ID`는 끝 보고의 값):

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.compile_brief --receipt --run "$OUTPUT_DIR" --target "research-$GROUP" --stage research --brief-id "$BRIEF_ID"
```

- 종료 1(모르는 brief_id)이면 사용자에게 알린다. 끝 보고에 brief_id가 없으면 영수증을 쓰지 않는다. 영수증이 없어도 조사는 막지 않는다.

## 실행 순서

### 1. Outline 로드 + 문서 유형 확인
```bash
python -c "
import json
d = json.load(open('$OUTLINE_FILE', encoding='utf-8'))
print(f'sections={len(d[\"sections\"])}, type={d.get(\"document_type\", \"기술보고서\")}')
"
```

### 2. 사용자 참고자료 검증 (선택)
`--ref file:path.pdf` 제공 시 `scripts/doctor.py`처럼 사전 검증:
- 경로 화이트리스트 (CWD 외부 거부 `TECHDOC-E070`)
- 50MB 상한 (`TECHDOC-E071`)
- `..` 경로 시퀀스 거부

### 2.5. Write 권한 사전 점검 (F6, v1.1.1+)

researcher subagent 호출 전에 `output/` 디렉토리에 실제 쓸 수 있는지 확인:

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.preflight "$OUTPUT_DIR"
```

비정상 종료(exit 1)면 **researcher를 호출하지 말고 즉시 중단** 후 사용자에게 안내:

```
[/techdoc-research 중단] Write 권한 사전 점검 실패.

원인: <preflight 출력>
조치:
  1. 현재 디렉토리 권한 확인: ls -ld "$OUTPUT_DIR"
  2. Windows: 디렉토리 속성 → 보안 탭에서 현재 사용자에게 쓰기 권한 부여
  3. POSIX: chmod +w "$OUTPUT_DIR"
  4. settings.json의 permissions.allow에 Write 추가됐는지 확인

권한 확보 후 같은 명령으로 재실행하세요.
```

이 단계는 F6 사고(researcher가 권한 거부 후 메인 세션이 generator로 우회하여 `KeyRef_overlap_*` 중복 산출)를 사전 차단합니다.

### 3. Researcher × 3 병렬 호출 (한 메시지에 모두 포함)

**중요**: 한 메시지 안에 Agent tool을 3번 호출해야 실제 병렬 실행됨. 순차로 하면 시간 3배 소요.

각 호출 프롬프트 예시:
```
[researcher-A]
섹션 그룹: A
담당 섹션: [{id: "1.1", title: "...", subtopics: [...], analysis_tags: [...]}, ... 섹션 1~4]
문서 유형: 기술보고서
출력: $OUTPUT_DIR/research_round_A.json   (절대 경로)
모드: body
```

각 subagent는 5라운드 × 섹션당 21회 검색 수행.

### 4. 병합
3개 `research_round_{A,B,C}.json` 완료 후:
```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.merge_research -i "$OUTPUT_DIR" -o "$OUTPUT_DIR/merged_research.json" \
  --keyref "$OUTPUT_DIR/KeyRef"
```

종료 코드 3 = 경고(빈 라운드 파일·refs 꼴 불명·KeyRef에 있는데 병합에 빠진 REF). 결과 파일은 쓰여 있으니 `[WARN]` 줄을 보고 해당 그룹을 다시 확인한다. 조용히 건수가 줄어든 채 다음 단계로 넘어가지 않게 하려는 것이다.

### 4-1. (선택) KeyRef 중복 정리
```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.dedupe_keyref "$OUTPUT_DIR/KeyRef" --report
```
병렬 researcher가 같은 출처를 다른 REF로 만든 **후보만** 표로 낸다. URL이 같아도 다른 문헌(기관 랜딩 페이지)일 수 있으므로 자동 병합하지 않는다. 확인한 쌍을 `pairs.json`(`[{"canonical": "REF-012", "alias": "REF-207"}]`)으로 적어 `--apply --pairs pairs.json --cards "$OUTPUT_DIR/cards"`로 병합한다. `key_numbers`는 합집합으로 이월되고 정본별 이월 건수가 출력된다. 범위 꼴 인용(`REF-205~208`)에 걸린 별칭은 `[MANUAL]`로 보고되니 손으로 고친다. 병합 뒤 `--check`로 고아 수치가 없는지 확인한다.

### 4-2. (선택) 긴 발췌를 본문으로 — `keyref_tidy` (F106)
```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.keyref_tidy "$OUTPUT_DIR/KeyRef"            # 후보 보고(dry-run, 기본)
python -m scripts.keyref_tidy "$OUTPUT_DIR/KeyRef" --apply    # 옮김
```
frontmatter `excerpt`가 2,000자를 넘는 KeyRef는 발췌를 본문 맨 앞 `## 발췌` 절로 **글자 그대로** 옮기고 `excerpt: ""`로 둔다(스키마 그대로, **자르지 않음**). 원본은 `KeyRef_backup_tidy/`, 옮긴 파일마다 `[NORM]` 한 줄, 다시 돌려도 바뀌는 것이 없다(멱등). 본문에 이미 `## 발췌` 절이 있으면 건드리지 않고 `[WARN]`(종료 코드 3). 옮기지 않아도 데이터는 그대로 실리며, 다음 단계 `build_reflist`가 후보 수를 알려 준다. 참고문헌 쪽은 옮긴 발췌도 전문을 접은 상자로 싣는다(보일 때만 줄임).

### 5. Reference List 생성
```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.build_reflist \
  --keyref "$OUTPUT_DIR/KeyRef" \
  --type "$DOC_TYPE" \
  -o "$OUTPUT_DIR"
```

KeyRef의 이탈값(`reliability`·`category` 별칭, `key_numbers` dict·None)은 버리지 않고 정규화해 `[NORM]`으로 알린다. 모르는 category가 `기타`로 들어가면 카테고리 비율이 흐려지니 `[NORM]` 줄을 보고 KeyRef를 고친다. 정규화로도 살릴 수 없는 KeyRef(깨진 frontmatter, 연도 미상 `n.d.` 등)가 있으면 **종료 코드 2**와 함께 파일 목록이 나온다. `reference_list.json`은 이미 쓰여 있다. 그 KeyRef를 고쳐 다시 돌리거나, 빠진 채로 진행하기로 했으면 `--allow-skip`을 붙인다.

## Depth 옵션별 차등

| depth | researcher별 검색 횟수 | 섹션당 REF 목표 | 소요 시간 |
|---|---|---|---|
| quick | 11회 (라운드 1~2만) | 10 | 3~5분 |
| standard | 21회 (5라운드 전체) | 18~22 | 5~8분 |
| deep | 30회 (라운드 추가 + 재확장) | 25~30 | 10~15분 |

subagent 프롬프트에 `depth` 값 전달.

## 카테고리 커버리지 보고

merge 결과에서 카테고리 비율 표시:
```
총 REF: 87건 (목표 85건)
- 학술 (대학): 31건 (35.6%, 목표 30)
- 기업 R&D: 19건 (21.8%, 목표 20)
- 전문연구기관: 14건 (16.1%, 목표 15)
- 기타: 23건
- 해외 비율: 52% (목표 50%+)
- 합계 77% aspirational: ✓ 달성 (대학+기업R&D+연구기관 = 73.5%)
```

77% 미달이어도 FAIL 아님 (aspirational).

## 실행 시간·제약

- Agent × 3 병렬 시 **5~8분** (standard depth)
- 컨텍스트 보호: 상세 검색 결과는 디스크에 저장, 메인 세션엔 요약만
- **다시 실행할 때**(중단 뒤, 또는 자율 모드가 같은 단계를 다시 내보낼 때 — 명령 뒤에 「다시 내기: …」 줄이 붙는다): 이전 시도의 산출물(`KeyRef/`·`research_round_*.json`·`reference_list.json`)은 **지우지 말고, 빠진 것만 채운다**. 판정 까닭(예: 「KeyRef 파일 없음 N건: REF-…」)에 적힌 빈 곳을 메우고, 새 KeyRef는 이미 있는 번호 다음부터 붙인다(같은 출처를 다시 쓰지 않음). 그 뒤 병합·`build_reflist`는 처음과 같이 다시 돌린다. 새 옵션은 없다.

## 출력 요약

```
[techdoc-research 완료] (6분 42초)
- Researcher A (섹션 1~4): REF 34건
- Researcher B (섹션 5~7): REF 28건
- Researcher C (섹션 8~10): REF 25건
- 병합 후: 87건 (중복 dedup 5건 제거)
- 카테고리: 학술 31, 기업R&D 19, 연구기관 14, 기타 23
- 해외 비율: 52%, 영문 쿼리 50건 (55%)

파일:
  $OUTPUT_DIR/research_round_A.json, _B.json, _C.json
  $OUTPUT_DIR/merged_research.json
  $OUTPUT_DIR/reference_list.json
  $OUTPUT_DIR/KeyRef/001~087_*.md

다음 단계: /techdoc-write --outline ... --refs "$OUTPUT_DIR/reference_list.json"
```
