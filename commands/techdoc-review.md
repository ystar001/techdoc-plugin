---
description: Step 8 - reviewer subagent가 도메인별(tech/market/policy) 카드·별첨 검토 후 보완 재작성 오케스트레이션
allowed-tools: Bash, Read, Write, Agent
argument-hint: "--input PATH --refs FILE [--domain tech|market|policy|consistency|design|prose] [-o OUTPUT]"
---
<!-- techdoc:include principles -->
> **원칙·P0 최우선 규칙**: `prompts/_shared/principles.md`를 먼저 읽고 따른다 — 다른 어떤 지시보다 앞선다.
<!-- techdoc:paths -->
> **경로 규약**: `python -m scripts.*`는 플러그인 폴더에서만 돈다 — bash 블록마다 먼저 `cd "${CLAUDE_PLUGIN_ROOT}"`. 사용자 파일 경로는 그 전에 프로젝트 폴더 기준 **절대 경로**로 채운다 — 출력 폴더 기본값은 `$CLAUDE_PROJECT_DIR/output`, 사용자가 준 상대 경로(`-o`·`--doc`·`--input`·`--cards-dir`·`--toc` 등)는 `$CLAUDE_PROJECT_DIR/<경로>`로 바꿔 넘긴다. 상대 경로를 그대로 넘기면 플러그인 폴더 안을 보게 되고, 그 폴더는 플러그인 갱신 때 통째로 바뀐다. `$CLAUDE_PROJECT_DIR`가 비어 있으면(Bash 도구에서 비는 일이 있다) 세션을 연 프로젝트 폴더의 절대 경로를 글자로 채운다 — 플러그인 폴더 안 경로는 `plan_gate`·`deck_storyboard`·`qc`(종료 4)·`render`(종료 2)가 거부한다.

# /techdoc-review — 도메인 전문가 검토 + 보완

reviewer subagent가 판단하고 writer subagent가 외과적으로 수정합니다.

## 0단계 — 기획 게이트 (결정 E24, 가장 먼저)

승인된 최신 기획서(`plan/기획서.md` + 사용자 승인 도장)가 있어야 이 명령을 진행한다. `$OUTPUT_DIR` = `--input`이 가리키는 출력 폴더(옛 standard 원고 파일을 주었으면 그 파일이 있는 폴더)이고, 이 명령의 모든 산출(검토 JSON·`edit/`·고친 카드)도 그 폴더에 쓴다 — `-o`는 생략하면 `$OUTPUT_DIR`과 같고, `--input`과 다른 폴더를 주면 멈추고 사용자에게 어느 쪽인지 묻는다.

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.plan_gate check --doc "$OUTPUT_DIR" --stage review
```

- **실패면 이 명령의 다른 단계를 실행하지 않고 이유와 next_command만 보고**한다 — 출력의 `plan_gate <단계>: <이유>` 줄과 `다음:` 줄을 그대로 사용자에게 전하고 멈춘다(종료 1 막음 · 2 기획서 없음 · 4 설정 오류). 막힌 채로 아래 단계를 「일단」 진행하지 않는다.
- 게이트를 끄는 플래그·환경 변수는 없다. 승인 도장은 사용자가 `/techdoc-plan-approve`를 직접 입력할 때만 찍힌다 — 이 명령과 서브에이전트는 승인을 실행하지 않고, 승인 토큰을 셈하거나 옮겨 적지 않는다(P0-14).
- 승인 뒤 목차(`draft_outline.json`)는 `python -m scripts.plan_gate outline --doc <출력 폴더>`가 기획서 6절에서 만든다. 손으로 고친 목차는 낡음(`stale`)으로 거부되니 목차를 바꾸려면 기획서를 개정한다.

## 입력 분석
- `--input PATH` (필수) — 출력 폴더(카드 꼴 `cards/*_card.json`, 작성 산출 정본 — 검증 V-62). 옛 standard 원고 폴더면 그 안의 `document_draft.json`·`document_final.json` 파일도 받는다(읽기·고치기만, 아래 「옛 standard 원고」 분기)
- `--refs FILE` (필수, reference_list.json)
- `--domain tech|market|policy|consistency|design|prose` (기본: tech — design은 디자인 검토 캡처·qc 실측을 입력으로, `prompts/design_review.md` · prose는 편집 검토, 아래 「편집 검토 갈래」)
- `-o DIR` (기본: `--input` 출력 폴더 = `$OUTPUT_DIR` — 위 0단계)

## 서브에이전트 브리프 조립 (원칙 주입, F103·요구 R1-1)

<!-- techdoc:brief-assembly -->
reviewer(와 보완 재작성 writer)를 부르기 전에 메인 세션이 브리프를 조립한다. 빼먹으면 문서 종류·분야·시리즈·프로젝트 층의 P0과 분야 낱말이 서브에이전트에 닿지 않는다.

1. `python -m scripts.check_prompts --project <project_root> --print` — 층을 겹친 원칙(P0 + 분야 낱말)을 얻는다. `<project_root>`는 `techdoc.project.yaml`이 있는 폴더(없으면 출력 폴더 — 본체 원칙만 나온다). 종료 코드가 0이 아니면 멈추고 오류를 보고한다.
2. 지시문 틀 `prompts/briefs/review.md`의 `{…}` 자리를 채운다(보완 재작성 writer는 `prompts/briefs/write.md`). `{brief_path}`는 아래 compile 출력 첫 줄.
3. 브리프 = ① 1의 출력 전문(줄이거나 빼지 않음) ② 채운 틀 ③ 관점 규칙(`scripts.review_rules` 출력)과 아래 호출 인자.

### 단계 규칙 묶음과 영수증 (v1.13 k11)

reviewer를 부르기 전에 관점마다 한 번, 보완 재작성 writer를 부르기 전에 한 번 compile한다. `$DOMAIN` = `--domain` 값(기본 tech), `$CARD_ID`·`$BRIEF_ID` = 끝 보고에서 받은 카드 id·brief_id.

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.compile_brief --run "$OUTPUT_DIR" --stage review --perspective "$DOMAIN"   # 검토(관점마다)
python -m scripts.compile_brief --run "$OUTPUT_DIR" --stage write                            # 보완 재작성
```

- 각 표준 출력 첫 줄(brief 경로)을 그 틀의 `{brief_path}`에 채운다. 종료 코드가 0이 아니면 오류를 보고하고 멈춘다.
- 끝 보고의 `brief_id`로 영수증을 남긴다 — 검토는 대상 `review-$DOMAIN`, 보완 재작성은 고친 카드 id마다:

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.compile_brief --receipt --run "$OUTPUT_DIR" --target "review-$DOMAIN" --stage review --perspective "$DOMAIN" --brief-id "$BRIEF_ID"
python -m scripts.compile_brief --receipt --run "$OUTPUT_DIR" --target "$CARD_ID" --stage write --brief-id "$BRIEF_ID"
```

- 종료 1(모르는 brief_id)이면 사용자에게 알린다. 끝 보고에 brief_id가 없으면 영수증을 쓰지 않는다. 영수증이 없어도 검토는 막지 않는다(qc `PLG-brief` 경고).

## 편집 검토 갈래 (`--domain prose`, v1.14)

편집자 눈으로 다섯 결함 — 도표 설명이 도표를 글로 옮김(`figure`) · 풀지 않은 용어(`term`) · 제작 과정 낱말(`production_word`) · 한 개념 여러 낱말(`variant`) · 핵심요약에서 빠진 조건(`summary_condition`) — 만 찾아 고친다. 지시문은 `prompts/review_prose.md`, 에이전트는 기존 reviewer·writer다. 내용을 바꾸는 단계(작성·분야 검토·별첨)가 다 끝난 뒤에 돌린다.

위 0단계 기획 게이트는 이 갈래에도 똑같이 걸린다(편집 검토도 내용 단계다 — 게이트가 막으면 ①로 가지 않는다).

이 갈래는 아래 「실행 흐름」을 쓰지 않는다 — 품질 지표(0), 관점별 사람 검토 규칙(0-1), 기획 발췌(0-2), 세 물음 판정과 그 꼴 검사를 하지 않는다. 문장 관점의 사람 검토 규칙은 편집 검토에 맡기지 않고 지금처럼 「검토 관점 없음」으로 보고한다(설계 4.2). 판정은 전용 산출(`edit/edit_review_r<N>.json`)과 전용 확인(`scripts.edit_check`)으로 한다. 편집 검토는 웹을 검색하지 않고, 사실·수치·REF를 바꾸지 않으며, 글을 줄이거나 늘리지 않는다.

회차 `N`은 1부터 최대 2(`MAX_EDIT_ROUNDS`)다. 상태는 언제든 아래로 본다(`none` 시작 전 · `in_progress` 진행 중 — 마지막 회차 전 결과에 `fixed`·`kept`·`retry`·`remaining` 가운데 하나라도 있거나 `carry`에 넘기지 않은 지적(`dropped`)이 있으면 아래 ⑥대로 다음 회차를 돈다 · `done` 끝 — 마지막 결과가 빈 결과(dropped도 없음)이거나 2회차 결과가 있음).

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.edit_check --doc "$OUTPUT_DIR" --status
```

`--status --json`은 `{"status", "round", "remaining_total"}`(마지막 결과 회차와 그 회차 남은 지적 수)를 한 줄 JSON으로 낸다.

카드 폴더는 `<출력>/cards`다(설정 `paths.cards`가 다른 곳을 가리키면 편집 검토는 그 폴더의 부모가 출력 폴더일 때만 그 폴더를 쓴다. `paths.cards`가 출력 폴더 아래 더 깊은 곳이면 편집은 `<출력>/cards`를 보지만 qc `PLG-edit`은 설정의 카드 폴더와 그 부모의 `edit/`를 보므로, 그 경우 qc가 「편집 검토 없음」 경고를 낸다 — 카드 폴더를 `<출력>/cards`나 출력 폴더 바로 아래로 두면 둘이 같은 짝을 본다). 아래 합치기 코드와 검토자 브리프의 경로는 `<출력>/cards` 기준이다.

### 재진입 — 어디서부터 이어 도나

중단 뒤 다시 부르거나 `/techdoc-resume --from edit`으로 들어오면 `--status`와 `edit/` 파일로 정한다(같은 표가 `/techdoc-resume`에 있다).

| `--status` | `edit/` 파일(`N` = 가장 큰 회차) | 이어 할 일 |
|---|---|---|
| `none` | 회차 파일 없음 | 1회차 ⓪부터 |
| `in_progress` | `candidates_r<N>.json`만 | N회차 ①(판정)부터 |
| `in_progress` | `edit_review_r<N>.json` 있음 · `handoff_r<N>.json` 없음 | N회차 ②(훑음·인용 확인)부터 |
| `in_progress` | `handoff_r<N>.json` 있음 · `edit_result_r<N>.json` 없음 | N회차 ③ 백업(이미 있으면 그대로)·④·⑤ |
| `in_progress` | `edit_result_r1.json`에 지적·dropped 있음 | ⑥ 2회차 ⓪부터 |
| `done` | 빈 결과, 또는 `edit_result_r2.json` | 끝 — ⑦ 보고만. 3회차는 없다. 다시 돌리려면 「처음부터 다시」 |

**처음부터 다시** — 카드가 편집 검토 뒤 바뀌었거나(qc `PLG-edit` 「편집 검토 뒤 바뀜·추가됨」) 끝난 편집 검토를 다시 돌릴 때는 앞 회차 파일을 지우지 않고 옮긴 뒤 1회차부터 돈다:

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.edit_check --doc "$OUTPUT_DIR" --restart
```

`edit/`의 회차 파일(`parts/` 포함 — 작성 단계가 만든 `reader_terms.json`은 그대로)과 회차 백업 `<카드 폴더>/_backup/*_card_pre_edit_r*.json`이 `edit/_prev_<시각>/`(백업은 그 아래 `backup/`)으로 옮겨지고 `--status`가 `none`이 된다. 같은 회차 ⑤(`--after`)를 다시 돌리는 것은 괜찮다 — 앞 결과는 `edit_result_r<N>.prev.json`으로 남고, 되돌림 기록(`restored`)과 되돌림 까닭의 `retry`·`remaining`은 이어받는다.

### ⓪ 판정 후보 추출

①을 부르기 전에 이 회차의 판정 후보를 결정론으로 뽑는다 — 용어(카드마다 처음 나온 약어·라틴 낱말·단위·통계 기호·표 머리 낱말·괄호 풀이 낱말)·여러 낱말 묶음(띄어쓰기·붙임표만 다른 꼴, 같은 괄호 풀이를 단 다른 낱말, 표준 낱말과 띄어쓰기만 다른 꼴)·도표 겹침 문장. 대상 카드는 ②의 훑음 대상과 같다(1회차 모든 카드, 2회차 1회차 넘김 대상). 검토자는 후보마다 판정을 달고, ②가 빠진 후보를 거부한다.

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.edit_check --doc "$OUTPUT_DIR" --round "$N" --candidates
```

- **종료 0**: `edit/candidates_r<N>.json`을 썼다 — ①로 간다.
- **종료 2**: 인자 오류(`--round` 없음 등) — 명령 줄을 고쳐 다시 돌린다.
- **종료 4**: 카드를 읽지 못했다 — 오류 줄을 사용자에게 알리고 멈춘다.
- 출력 끝 줄에 용어 후보의 출처별 수와 첫 자리 미풀림 수가 나온다. 훑음 강제(②)는 첫 자리에서 풀리지 않은(`glossed_at_first: false`) 용어 후보만 — 풀린 후보는 파일에 남지만 판정하지 않아도 된다.

### ① 편집 검토 — 장 묶음마다 reviewer, 최대 3 병렬

- **브리프**: 위 「서브에이전트 브리프 조립」 1의 원칙 출력 전문 + 아래 compile로 만든 단계 규칙 묶음 경로 + 호출 인자. 검토 틀 `prompts/briefs/review.md`의 산출·끝 기준(세 물음 판정)은 이 갈래에 쓰지 않는다 — 목표·산출·끝 기준은 `prompts/review_prose.md`가 정한다.

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.compile_brief --run "$OUTPUT_DIR" --stage review --perspective prose
```

- **장 묶음**: 카드 id의 장(첫 `.` 앞 — `C2.1` → `C2`)으로 나눈다. 장 수 ≤ 3이면 묶음 하나, 4~6이면 둘(앞 절반·나머지), 7 이상이면 셋(1~4·5~7·8~). 별첨 카드(`A.`로 시작)는 마지막 묶음에 넣는다. **한 묶음은 카드 8장 이하**다 — 넘으면 장 경계에서 앞뒤로 나누고(한 장이 8장을 넘으면 카드 차례로 8장씩), 별첨 카드만 따로 묶어도 된다. 묶음 글자는 `A`·`B`·`C`… 차례로 매기되 `W`는 건너뛰고(전체 낱말 검토자 머리), 한 메시지에 최대 3 묶음씩 부르며 남은 묶음은 다음 메시지에서 부른다(합치기는 모든 묶음 파일이 나온 뒤).
- **전체 낱말 검토자**: 1회차에는 장 **묶음 수와 상관없이 늘** reviewer를 하나 더 같은 메시지에서 부른다(모드 「전체 낱말 검토」, 지적 머리 `W`, `variant` 전담 — 후보 `variants` 판정과 카드를 건너는 변이). 묶음 검토자에게는 「전체 낱말 검토자 있음: 예」를 알려 `variant`를 내지 않게 한다. 2회차는 아래 ⑥대로 묶음 검토자 하나가 `variant`까지 맡는다.
- **글 쓴 서브에이전트는 검토자가 되지 않는다** — 새 reviewer 호출로 부른다.
- 준비: `mkdir -p "$OUTPUT_DIR/edit/parts"`.

```
[reviewer-prose-A]
도메인: prose
모드: 묶음 검토   (전체 낱말 검토자면 「전체 낱말 검토」, 묶음 글자 W)
회차: 1
묶음 글자(지적 id 머리): A
전체 낱말 검토자 있음: 예 | 아니오
검토 카드: $OUTPUT_DIR/cards/C1.1_card.json, … (이 묶음의 카드 파일 — 절대 경로)
기획서: $OUTPUT_DIR/plan/기획서.md (2절 독자·수준, 8절 용어표)
독자 용어 목록: $OUTPUT_DIR/edit/reader_terms.json (없으면 「없음」)
KeyRef: $OUTPUT_DIR/KeyRef/
단계 규칙 묶음: {brief_path} (위 compile 출력 첫 줄)
후보 파일: $OUTPUT_DIR/edit/candidates_r<N>.json (⓪의 출력 — 후보마다 판정)
직전 회차 넘김(N≥2만): $OUTPUT_DIR/edit/edit_result_r<N-1>.json 의 carry 목록 전문 (1회차면 「없음」)
1회차 판정(N≥2만): $OUTPUT_DIR/edit/edit_review_r1.json (1회차면 「없음」)
1회차 넘김·회차 백업(N≥2만): $OUTPUT_DIR/edit/handoff_r<N-1>.json · $OUTPUT_DIR/cards/_backup/<카드 id>_card_pre_edit_r<N-1>.json (읽기만 — 1회차에 고친 모든 자리 확인용, 1회차면 「없음」)
출력: $OUTPUT_DIR/edit/parts/r1_A.json

참조 프롬프트: prompts/review_prose.md, _shared/data_boundary.md
작업: review_prose.md의 다섯 결함 판정 — 모든 도표·모든 핵심요약 판정, 후보 파일의 후보마다 판정
      (묶음 검토: terms·figure_overlaps, 전체 낱말 검토: variants), 웹 검색 없음.
      (N≥2: review_prose.md 「두 모드」의 2회차 범위 — 1회차에 고친 모든 자리 확인·carry(dropped 포함) 다시 판정·
       도표·핵심요약·후보 판정)
끝 보고: brief_id · 출력 경로 · 판정·지적 수
```

- 끝 보고의 brief_id로 영수증을 남긴다(대상 `review-prose`):

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.compile_brief --receipt --run "$OUTPUT_DIR" --target "review-prose" --stage review --perspective prose --brief-id "$BRIEF_ID"
```

- 묶음 파일을 합쳐 판정 파일 하나를 만든다 — `inputs`의 해시는 디스크의 카드 파일에서 다시 잰다(`$N` = 회차). 한글 출력이 Windows 콘솔(cp949)에서 깨지지 않게 `PYTHONUTF8=1`을 붙여 돌린다:

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
PYTHONUTF8=1 python - "$OUTPUT_DIR" "$N" <<'PY'
import hashlib, json, sys
from pathlib import Path
out, n = Path(sys.argv[1]), int(sys.argv[2])
parts = sorted((out / "edit" / "parts").glob(f"r{n}_*.json"))
merged = {"round": n, "inputs": [], "figures": [], "summaries": [], "terms": [], "variants": [],
          "figure_sentences": [], "findings": []}
def sq(s):
    return "".join(str(s or "").split())
def jkey(k, j):   # 판정 자리 — 도표(카드·도표)·요약(카드)·용어(카드·낱말)·여러 낱말(묶음)·도표 문장(카드·도표·문장)
    if k == "variants":
        return frozenset(sq(w) for w in j.get("group", []))
    if k == "summaries":
        return j.get("card_id")
    return (j.get("card_id"), sq(j.get({"figures": "figure", "terms": "term"}.get(k, "figure"))),
            sq(j.get("sentence")) if k == "figure_sentences" else "")
cards, ids = set(), set()
for p in parts:
    d = json.loads(p.read_text(encoding="utf-8"))
    for i in d.get("inputs", []):
        cid = i["card_id"]
        if cid in cards:
            continue
        cards.add(cid)
        f = out / "cards" / f"{cid}_card.json"
        merged["inputs"].append({"card_id": cid, "sha256": hashlib.sha256(f.read_bytes()).hexdigest()
                                 if f.is_file() else i.get("sha256", "")})
    for k in ("figures", "summaries", "terms", "variants", "figure_sentences"):
        here = {}
        for j in d.get(k, []):   # 같은 자리 판정이 앞 파일에 있으면 뒤 파일(보충) 쪽으로 바꾼다 — 더하지 않는다
            key = jkey(k, j)
            if key in here and here[key].get("verdict") != j.get("verdict"):
                sys.exit(f"[ERR] 한 파일 안 같은 자리 판정이 엇갈림: {p.name} {k} "
                         f"{here[key].get('verdict')} / {j.get('verdict')}")
            here[key] = j
            hit = next((i for i, x in enumerate(merged[k]) if jkey(k, x) == key), None)
            if hit is None:
                merged[k].append(j)
            else:
                merged[k][hit] = j
    for f in d.get("findings", []):
        if f["id"] in ids:
            sys.exit(f"[ERR] 지적 id 겹침: {f['id']} ({p.name})")
        ids.add(f["id"])
        merged["findings"].append(f)
(out / "edit" / f"edit_review_r{n}.json").write_text(
    json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"합침: 묶음 파일 {len(parts)}개 · 카드 {len(merged['inputs'])} · 지적 {len(merged['findings'])}")
PY
```

### ② 훑음·인용 확인

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.edit_check --doc "$OUTPUT_DIR" --round "$N" --review
```

- **종료 0**: 넘길 지적이 `edit/handoff_r<N>.json`(`findings`)에 있다. 인용이 카드 글에 글자 그대로 없거나 `fix`가 원고에 없는 수치를 더하는 지적은 `dropped`(지적 전문과 뺀 까닭)로 빠진다(끝 보고에 싣고, 결과의 `carry`에도 실어 다음 회차 검토자가 까닭을 피한 꼴로 다시 낼 수 있게 한다). 넘길 지적이 0건이면 스크립트가 빈 결과 `edit/edit_result_r<N>.json`을 쓰고 이 회차는 끝 — ⑦로 간다. 2회차부터는 인용이 직전 회차 백업 카드에 그대로 있고(1회차에 손대지 않은 글) 직전 `carry` 자리도 아닌 지적의 id를 handoff의 `untouched`에 기록만 한다 — 진짜 결함일 수 있어 빼지 않고, ⑦ 보고가 그 수를 한 줄로 알린다.
- **종료 1**: 판정 `inputs`에 없는 훑음 대상 카드(`카드 id·inputs`), 판정에 빠진 `카드 id·도표`(또는 `카드 id·핵심요약`), 판정 없는 후보(`카드 id·용어 …`·`여러 낱말·…`·`카드 id·도표 문장 「…」`), 같은 자리 지적이 없는 결함 판정(`… — 「풀이 없음」 판정에 term 지적 없음` 꼴)이 한 줄씩 나온다. **빠진 것만** 그 카드 묶음의 reviewer에게 다시 판정하게 해 보충 파일 `edit/parts/r<N>_<묶음 글자>2.json`(지적 머리도 `A2` 꼴)에 쓰게 하고, 위 합치기를 다시 돌린 뒤 ②를 다시 돌린다. 합치기는 같은 자리 판정(같은 카드·도표·용어·묶음·문장)이 앞 파일에 있으면 보충 파일 쪽으로 바꾼다(더하지 않는다). 한 파일 안에서 같은 자리 판정이 엇갈리면 합치기가 `[ERR]`로 멈춘다(종료 1) — 그 파일을 쓴 reviewer에게 한 판정으로 고쳐 쓰게 한다. 보충 요청은 이 한 줄 틀에 ② 출력의 빠짐 줄을 그대로 붙여 넘긴다: 「빠진 것만 다시 판정 · 출력 `$OUTPUT_DIR/edit/parts/r<N>_<묶음 글자>2.json` · 지적 머리 `<묶음 글자>2` · 원래 묶음 파일은 고치지 않음 · 빠짐 줄:」.
- **종료 1 `[대장 어김]`**: 「같은 개념」 여러 낱말 판정의 `standard`가 용어 대장(V93과 같은 정본 — 층 대장 terms.yaml 포함, 기획서 8절 용어표·독자 용어 목록)을 어겼다 — 묶음에 대장 표준 용어가 있는데 그 용어를 고르지 않았거나, 대장의 버릴 동의어를 골랐다. 그 판정을 낸 reviewer에게 줄을 보여 그 판정과 딸린 `variant` 지적을 대장 용어로 고쳐 쓰게 하고(보충 파일이 아니라 원래 묶음 파일을 고친다) 합치기와 ②를 다시 돌린다.
- **[참고] 줄**(막지 않음): 스크립트 미풀림인데 「풀림」 판정 수, `why`(기획서 2절 근거)가 빈 「사전 지식 안」 판정 수. 끝 보고에 옮긴다.
- **종료 4**: 판정 파일 꼴이 틀렸다 — 오류 줄을 그 reviewer에게 보여 다시 쓰게 한다.

### ③ 고침 — 지적받은 카드만 writer revise

- 고치기 전 상태를 회차 백업으로 남긴다 — 넘길 지적의 대상 카드마다 `cards/_backup/<카드 id>_card_pre_edit_r<N>.json`(이미 있으면 덮어쓰지 않음). ⑤의 확인은 이 백업만 기준으로 대조하고 되돌린다. **writer는 편집 고침에서는 백업을 만들지 않는다**(명령이 미리 만든다):

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.edit_check --doc "$OUTPUT_DIR" --round "$N" --backup
```

- writer 브리프는 위 「서브에이전트 브리프 조립」 그대로(틀 `prompts/briefs/write.md`, compile `--stage write`, 고친 카드마다 영수증)다. 다만 틀 `briefs/write.md`의 끝 기준(qc 막음 0·세 물음 「예」·도표 설명 규칙 전반)은 이 갈래에 쓰지 않는다 — 끝 기준은 넘겨받은 지적의 문장만 고침·보존 규칙 지킴·고치지 않은 지적(kept)은 까닭이다(검토 쪽 ①과 같은 꼴, 고침 규칙은 `prompts/section_revise.md` 「편집 지적 고침」).
- 독자 용어 목록(`edit/reader_terms.json`)이 없으면 writer 호출 꼴에 「없음」이라 적어 넘긴다. prose 갈래는 독자 용어 목록을 만들지 않는다 — 만드는 곳은 `/techdoc-write`다.
- `handoff_r<N>.json`의 지적을 카드별로 묶어, 카드가 많으면 writer 1~3개에 나눠 한 메시지에서 부른다. 그 카드를 처음 쓴 호출이 아닌 **새 writer 호출**이다.

```
[writer-edit]
모드: revise (편집 지적 고침)
대상 카드와 지적: C2.1 — A-01, A-02 / C2.2 — A-03, A-04, A-05 (handoff_r<N>.json의 지적 전문을 그대로 넘김)
대상 카드 파일: $OUTPUT_DIR/cards/<카드 ID>_card.json
독자 용어 목록: $OUTPUT_DIR/edit/reader_terms.json (없으면 「없음」)
기획서: $OUTPUT_DIR/plan/기획서.md (8절 용어표)
KeyRef: $OUTPUT_DIR/KeyRef/

참조 프롬프트: prompts/section_revise.md(「편집 지적 고침」 절), 해당 카드 타입 지시문
작업: 지적된 문장만 고친다 — quote가 가리키는 그 문장을 바꾸거나 지운다(term만 그 용어의 첫 자리 앞에 풀이를
      넣어도 된다, variant만 그 카드 안에서 그 이형 낱말이 나오는 곳 전부). 새 사실·수치 금지.
      문장을 지울 때 그 문장의 [REF-…]는 함께 지운다. 그 근거가 같은 칸·표 칸에 남아 있으면 충분하다. 다른 문장에
      옮겨 붙이려면 그 문장 내용이 그 REF 발췌에 있을 때만(카드에 그 REF가 하나도 안 남으면 도표 캡션에).
      도표를 부르는 유일한 문장은 통째로 지우지 않고 「(판단)(표 X)」나 「표 X는 ~를 견준다」로 부름을 남긴다.
      고치지 않은 지적은 끝 보고 kept에 까닭과 함께.
      편집 고침에서는 백업을 만들지 않는다(명령이 회차 백업을 미리 만들었다).
      writer_state.json을 바꾸지 않는다(편집은 작성 진행이 아니다).
      `edit_check`의 `--after`·`--backup`·`--restart`는 돌리지 않는다 — 메인 세션만 돌린다(--after는 회차의 모든 카드를 되돌리므로 병렬 writer의 고침을 지운다).
      문장을 합쳐 고칠 때 인용([REF-xxx])은 각 주장 문장 끝 마침표 바로 앞에 그대로 둔다.
끝 보고: brief_id · 고친 카드 · kept: {finding_id: 까닭}
```

### ④ kept 기록 · ⑤ 고침·보존 확인

writer들의 끝 보고 `kept`를 합쳐 `$OUTPUT_DIR/edit/kept_r<N>.json`에 `{"<finding_id>": "<까닭>"}` 꼴로 쓴다(없으면 `{}`). 까닭을 지어내지 않는다 — 끝 보고에 없는 지적은 싣지 않는다.

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.edit_check --doc "$OUTPUT_DIR" --round "$N" --after
```

- 결과 `edit/edit_result_r<N>.json` `{fixed, kept, retry, remaining, restored, unverified, after_hashes, carry}`.
- **고침 판정**: 회차 백업 카드에서 지적 quote를 품은 문장을 찾아, 그 문장이 지금 카드에 같은 문장으로 그대로 남았으면 안 고침, 아니면 `fixed`다 — 용어 풀이·요약 조건을 덧붙인 고침도 `fixed`. `term` 지적은 문장이 그대로여도 그 카드에서 그 용어의 첫 자리 앞(같은 문장 포함)에 풀이 꼴(괄호·정의 문장·줄표 — 후보 추출의 `glossed_at_first`와 같은 판정)이 새로 생겼으면 `fixed`다(표 칸을 짚은 지적을 표 앞 정의 문장으로 고친 경우). 그 밖의 kind는 quote 문장이 바뀌어야 `fixed`다. 스크립트는 문장이 바뀌었는지만 본다: 잘못 고친 것(지우기만 한 것 포함)을 가려내는 일은 다음 회차 검토자 몫이다.
- **되돌림**: 회차 백업과 견줘 REF나 규격·규칙 식별자(`X-30` 꼴)가 사라지거나 생겼거나, 사라진 수치가 카드·차트 명세에 남지 않았으면 위반이다. 스크립트는 먼저 백업과 달라졌고 위반 수치·REF를 품은 글 칸(JSON 경로)만 백업 값으로 되돌리고, 그래도 위반이거나 칸 짜임이 바뀌었으면 카드 통째로 되돌린다 — `restored[카드 id] = {"scope": "fields"|"card", "paths": [...], "why": [...]}`. 되돌린 칸에 걸린 지적만 `retry`(되돌린 적 없는 카드·마지막 회차 아님)나 `remaining`(직전 회차에 되돌린 카드·마지막 회차)로 가고, 같은 카드의 다른 칸 고침은 그대로 남는다.
- **`remaining`의 뜻**(회차와 무관): 지적 자리의 문장이 그대로이고 kept도 아님 — 되돌림·보존 확인 못 함(`unverified`, 회차 백업 없음) 포함.
- **깨진 카드**: 대상 카드가 없거나 JSON이 깨졌으면 고침으로 치지 않는다 — 깨진 파일은 덮기 전에 `<카드 폴더>/_backup/<id>_card.broken.<UTC 시각>.json`으로 바이트 그대로 남긴다. 회차 백업의 sha256이 그 회차 판정 `inputs`의 해시(검토 때 카드)와 다르면 되돌리지 않고 `unverified`(「백업이 검토 때 카드와 다름 — 되돌리지 않음」)·`remaining`, inputs에 해시가 없거나 같으면 카드 통째로 되돌리고(`restored[카드 id] = {"scope": "card", "why": ["카드 읽기 실패"]}`) 지적은 `retry`(1회차)·`remaining`(2회차), 백업이 없으면 `unverified`·`remaining`. 읽기 오류는 `[경고]` 줄로 나온다.
- **`carry`**: kept·remaining·retry 지적마다 `{id, target, kind, quote, fix, status, why}`(kept는 작성자 까닭, remaining은 「문장 그대로」·「되돌림: …」·「보존 확인 못 함」), 그리고 그 회차 handoff의 넘기지 않은 지적(`status: "dropped"`, `why`는 뺀 까닭). 다음 회차 reviewer에게 넘기는 입력이다(넘길 지적이 없는 빈 결과에도 `carry`가 있다 — dropped가 없으면 `[]`).
- **되돌림 까닭 「근거 귀속 바뀜: 수치 → REF-…」**: 고친 문장의 수치가 고치기 전에는 다른 REF가 받치던 문장에 있었다(문장을 합치며 근거가 바뀜) — 그 칸을 되돌린다. 같은 REF끼리 합친 문장은 통과한다.
- **[알림] 용어 대장 표준 용어 줄어듦**: 고치기 전보다 카드의 용어 대장(V93과 같은 정본 — 층 대장 terms.yaml 포함) 표준 용어 건수가 줄면 한 줄 알린다 — 막지 않는다(정당한 삭제일 수 있다). 메인 세션은 판단하지 않고 ⑥에서 다음 회차 검토자 호출 꼴 끝에 그대로 붙인다.
- **[알림] 근거 새로 붙음: <카드> <REF> — <문장 앞 30자>**: 편집 전에 그 REF가 없던 문장에 편집 뒤 그 REF가 붙었다(지운 값 문장의 근거를 판단·부재 문장이나 표 칸에 옮겨 붙인 꼴). 같은 문장을 다듬은 것(편집 전 같은 REF 문장과 글자 그대로 같거나, 두 문장 길이 비율이 0.7 이상이면서 한쪽이 다른 쪽을 품거나 글자가 많이 겹침)은 알리지 않는다 — 값 문장을 품은 긴 판단 문장은 다듬기가 아니라 알린다. 도표 캡션(캡션 칸·본문 캡션 정의줄)에 붙은 것은 `[알림] 근거 새로 붙음(캡션): …`으로 따로 알린다 — 카드에 그 REF가 안 남아 캡션에 붙인 허용 자리라도 사람이 확인한다. 막지 않고 종료 코드도 바꾸지 않는다 — 결과의 `ref_attached`·`ref_attached_caption`에 남고, `[알림]` 줄과 함께 다음 회차 검토자 호출 꼴 끝에 그대로 붙인다. ⑦ 보고가 수를 한 줄로 싣는다.
- **[알림] 지적 문장과 함께 지운 수치**: 사라진 수치가 그 카드의 `production_word` 지적 quote(8자 이상, 회차 백업 카드에 실제로 있는 문장) 안에만 있었으면 지우라고 한 문장 속 숫자라 위반으로 보지 않는다 — 같은 수치가 **지적 밖 문장·표 칸·캡션**에도 있었으면 허용하지 않는다(사실 문장이나 표 값을 함께 지웠을 수 있다). kind와 관계없이 편집 뒤 표 칸·캡션에서 사라진 수치는 허용하지 않는다(편집은 표·캡션의 값을 지우지 않는다). quote가 여러 자리에 맞으면 처음 맞은 자리만 지적 문장으로 본다. `figure` 지적(값 옮김)은 지적 밖 **문장**에 같은 수치가 없어야 하고(표 값은 근거라 셈에서 뺀다), 같은 값이 편집 뒤 그 카드의 표 칸·캡션에 남았을 때만(값+단위 정규형 같음, 표 칸이 맨값이면 값 같음 — 지적 문장이 도표를 번호로 부르면 그 도표만 본다). 되돌린 칸·카드에서 되살아난 수치는 빠진다. 결과 `numbers_with_findings`(카드 → {수치: 지적 id})에 남기고 한 줄 알린다 — 막지 않는다. 그 밖의 수치 소실은 그대로 되돌린다.
- **되돌림 까닭 「도표 부름 사라짐: 표 X」**: 편집 전에 본문이 번호로 부르던 도표가 편집 뒤 한 번도 불리지 않는다(qc V6 막음 — 부름 판정은 V6과 같다). 부름 문장을 품었던 칸을 되돌린다. 원래 부르지 않던 도표는 보지 않는다.
- 종료 0 = 남은 것 없음 · 종료 3 = `retry`나 `remaining`이 있음 · 종료 4 = `handoff` 파일을 읽지 못함.

### ⑥ 2회차 — 고친 카드만 다시

1회차에 넘긴 지적이 있거나 넘기지 않은 지적(`dropped`)이 있으면(결과에 `fixed`·`kept`·`retry`·`remaining` 가운데 하나라도, 또는 `carry`에 dropped) `N=2`로 ⓪~⑤를 한 번 더 돈다. 2회차 검토 대상은 1회차에 지적을 넘긴 카드와 dropped 지적의 대상 카드다(`edit_check --review`가 훑음 대상으로 삼는 카드와 같다 — 고친 카드, 되돌린 `retry` 카드, 까닭을 피한 꼴로 다시 낼 dropped 카드가 여기 든다). reviewer 하나(묶음 글자 `A`, 「전체 낱말 검토자 있음: 아니오」 — 이 회차는 `variant`도 맡는다)로 부르고, ① 호출 꼴대로 2회차 후보 파일, `edit_result_r1.json`의 `carry`(dropped 포함), 1회차 판정 파일 `edit_review_r1.json`, 1회차 넘김 `handoff_r1.json`과 회차 백업 경로를 함께 넘긴다 — 검토자는 1회차에 고친 모든 자리(`handoff_r1.json` 지적 가운데 `fixed` 전부)를 백업과 견줘 확인한다. 1회차 ⑤ 출력에 `[알림]` 줄(용어 대장 표준 용어 줄어듦)이 있으면 메인 세션이 판단하지 않고 그 줄을 모두 호출 꼴 끝에 `⑤ 알림:` 아래 그대로 붙인다. 검토자가 dropped를 다시 낸 지적에는 `reraise_of`(그 dropped id)가 붙는다. 마지막 회차가 아니므로 1회차의 `remaining`·`kept` 지적은 이렇게 2회차 검토자에게 넘겨 다시 판정받는다(kept는 까닭이 맞지 않을 때만 다시 지적, remaining은 다시 판정). 1회차 결과가 빈 결과(넘길 지적 0건이고 dropped도 없음)면 2회차를 돌지 않는다 — `--status`도 이 규약대로 1회차에 지적이나 dropped가 있었으면 `in_progress`, 빈 결과면 `done`이다. 3회차는 없다 — 마지막 회차의 `remaining`·`kept`는 ⑦에서 사용자에게 보고한다.

### ⑦ 남은 지적 보고 — 렌더는 막지 않는다

마지막 회차 뒤 남은 것을 사용자에게 목록으로 보고하고 다음 단계(품질 검증·렌더)로 간다. 모든 회차를 합쳐 본다 — 마지막 회차의 남은 지적, 앞 회차의 작성자가 고치지 않은 지적(`kept`)·보존을 확인하지 못한 카드(`unverified`)·남은 지적 가운데 뒤 회차에서 같은 자리가 고쳐지지 않은 것, 회차마다 넘기지 않은 지적(`dropped`). 줄마다 회차(`r1`·`r2`)가 붙는다:

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.edit_check --doc "$OUTPUT_DIR" --report
```

뒤 회차 판정 파일이 같은 카드·같은 용어를 「풀림」으로 판정한 `term` 남음은 남음 줄에서 빠지고 `[검토자 해소] N건` 한 줄로 따로 나온다 — 끝 보고에서 남음과 따로 적는다.

앞 회차 dropped 지적을 뒤 회차가 다시 내 고쳤으면(뒤 회차 `fixed` 지적 가운데 `reraise_of`가 그 dropped id이거나, 같은 카드·같은 kind이고 quote가 한쪽이 다른 쪽을 품는 것 — 짝 규칙은 이 하나) 「넘기지 않음」 줄에서 빠지고 `[뒤 회차 해소] N건: r1 A-50 → r2 A-06` 꼴 한 줄로 따로 나온다. 회차마다 `--after`가 알린 근거 새로 붙음 수는 일반과 캡션을 나눠 `[참고] 근거 새로 붙음 N건 · 캡션 M건 (r1 a+c · r2 a+c)` 한 줄로 나온다 — 끝 보고에 옮겨, 그 문장·캡션 내용이 REF 발췌에 있는지 사용자가 확인하게 한다.

끝 보고 꼴:

```
[techdoc-review prose 완료]
- 회차: 2 · 검토 카드 72 · 도표 판정 33 · 핵심요약 판정 60
- 지적: 1회차 41건(도표 12 · 용어 15 · 제작 낱말 8 · 여러 낱말 4 · 요약 조건 2) → 고침 37 · 남음 4
- 남은 지적(사용자 확인): 위 목록 그대로
파일: $OUTPUT_DIR/edit/edit_review_r1.json · edit_result_r2.json
다음 단계: /techdoc-qc → /techdoc-render
```

## 실행 흐름

아래는 `--domain tech|market|policy|consistency|design` 갈래다. `prose`는 위 「편집 검토 갈래」만 따른다.

### 0. Phase A — 결정론적 품질 검사 (v1.1.3+)

domain reviewer 호출 전에 `scripts.check_quality`로 23지표 자동 측정. 카드 꼴(`cards/*_card.json`)이 있으면 `writer_state.json`이 함께 있어도 카드로 잰다(F5+F8 연계, 검증 V-62).

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.check_quality -i "$OUTPUT_DIR" -o "$OUTPUT_DIR/quality_report.json"
```

산출: `$OUTPUT_DIR/quality_report.json` (mode·overall·total_fail·issues 포함).
exit 2면 FAIL 우선 해소(Phase B 진입 전 `/techdoc-rewrite`로 카드 보강).

### 0-1. 관점별 사람 검토 규칙 (F104)

규칙 묶음에서 사람이 집행하는(`enforce: review`) 규칙을 이 도메인의 관점으로 골라 reviewer 지시문의 `<!-- techdoc:review-rules -->` 자리에 넣는다. 층 겹침은 qc와 같다(본체 → 문서 종류 → 분야 → 시리즈 → 프로젝트).

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.review_rules --perspective "$DOMAIN" --project "$PROJECT_ROOT" > "$OUTPUT_DIR/review_rules_$DOMAIN.md"
python -m scripts.review_rules --unassigned --project "$PROJECT_ROOT"   # 문장·현장 — 아직 reviewer 없음
```

관점 대응: tech·market → 분야 · policy → 정책 · consistency → 일관성 · design → 디자인(`prompts/design_review.md`, 요구 R4). 문장·현장 관점 규칙은 「검토 관점 없음」 목록으로 사용자에게 보고한다(관점 여섯 완성은 v2.0). `techdoc.project.yaml`이 없으면 `--project`를 빼고 본체 규칙만 쓴다.

### 0-2. 기획서 발췌 — 기획 대조 (결정 E24 ⑧)

검토할 장(또는 카드)마다 승인된 기획서에서 그 장의 메시지·주장·근거·시각 계획을 뽑아 reviewer 지시문의 `<!-- techdoc:plan-brief -->` 자리에 넣는다. 메시지가 원고에서 실제로 말해졌는지는 qc가 판정하지 않으므로(V104는 장·시각 수만 센다) reviewer가 이 발췌로 판정하고, 어긋나면 `nature: 답` 지적을 낸다.

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.review_rules --plan-brief "$CHAPTER_ID" --doc "$OUTPUT_DIR" > "$OUTPUT_DIR/plan_brief_$CHAPTER_ID.md"
```

카드 id(`C2.1`)를 주면 그 위 장(`C2`)을 찾는다. 기획서가 없는 기존 원고면 「기획서 없음 — 기획 대조 생략」이 나오고 0으로 끝난다. 종료 2(기획서에 없는 장)면 장 id를 확인하고, 장 구성이 바뀐 것이면 기획 개정을 안내한다.

### 1. Reviewer 호출 (단일 subagent, 도메인별)

```
[reviewer]
도메인: tech
원고: $OUTPUT_DIR/cards/   (카드 파일 *_card.json — 옛 standard 원고면 그 원고 파일. 절대 경로 — 아래 모두 같음)
ReferenceList: $OUTPUT_DIR/reference_list.json
검토 범위: all (섹션·카드·별첨)
출력: $OUTPUT_DIR/domain_review_$DOMAIN.json   (도메인마다 따로 — 옛 이름 domain_review.json 도 읽는다)

참조 프롬프트: prompts/review_tech.md, tech_depth.md, _shared/no_ai_inference.md, _shared/data_boundary.md
검토 규칙: $OUTPUT_DIR/review_rules_tech.md 내용을 지시문의 <!-- techdoc:review-rules --> 자리에 넣음
기획 발췌: $OUTPUT_DIR/plan_brief_<장 id>.md 내용을 지시문의 <!-- techdoc:plan-brief --> 자리에 넣음

작업:
  각 섹션·카드·별첨을 도메인 관점에서 평가 (overall_depth_score 0~10).
  보완 필요 항목에 구체적 revision_instruction 작성.
  Cross-phase 테마 (여러 카드 공통 문제) 탐지.
  출력: domain_review_$DOMAIN.json
```

Reviewer는 **판단만**. 실제 수정은 writer가 수행.

### 2. Review 결과 분석

```bash
python -c "
import json
r = json.load(open('$OUTPUT_DIR/domain_review_$DOMAIN.json', encoding='utf-8'))
s = r['summary']
print(f'overall: {s[\"overall_score\"]}/10')
print(f'보완 필요: {s[\"status_counts\"].get(\"보완 필요\", 0)}건')
print(f'High severity: {s[\"severity_counts\"].get(\"high\", 0)}건')
"
```

검토 JSON 꼴 검사(v1.13, 결정 E35) + 사실 추가 검사(QD-107·K-02, v1.12-k6) — 절마다(`sections[]`) 세 물음 Q-S1·Q-E1·Q-A1 판정이 다 있고 「부분」·「아니오」에 `where`가 있으며 관점이 일곱(분야·현장·정책·문장·디자인·일관성·독자) 가운데 하나인지, 원고에 없는 사실을 더하라는 지적(`adds_fact: true`)이 원문·초록 확인(`checked`)·위치(`locator`)·인용 REF를 갖췄고 더하는 수치가 그 REF 발췌에 있는지 본다:

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.review_rules --check-review "$OUTPUT_DIR/domain_review_$DOMAIN.json" --doc "$OUTPUT_DIR" --stage review
```

세 물음 판정이 빠졌으면 reviewer에게 그 절을 다시 판정하게 한다. 종료 1이면 `[막음]` 줄의 지적은 writer에 넘기지 않는다 — reviewer에게 원문·초록을 열어 `checked`·`locator`를 채우게 하거나(발췌에 값이 없으면 researcher가 KeyRef 발췌를 먼저 보강) 그 지적을 지운다. 다듬기·판·덱·디자인 검토 JSON은 `--stage enrich|edition|deck|design`으로 돌리며, 그 단계의 사실 추가 지적은 모두 막힌다.

### 3. 보완 대상 선별

`status == "보완 필요"` 이면서 `severity == "high"` 우선. medium·low는 사용자 선택 — **사용자에게 물을 수 없으면(자율 모드) high와 medium을 적용하고 low는 기록만 한다**(아래 「Low severity 처리」의 기본과 같다). 사실 추가 검사에서 막힌 지적은 빼고 고른다.

### 4. Writer 호출 (revise 모드, 병렬 가능)

high severity 카드 수에 따라 writer 1~3개 호출:

```
[writer-revise]
모드: revise
대상 ID: "1.1.1" (카드 ID) 또는 "A.2" (별첨 ID)
revision_instruction: "principle 블록이 「왜 그 순서인가」에 답하지 않음(Q-S1 부분) — 근거 REF와 함께 단계를 풀어 쓴다..."
대상 카드: $OUTPUT_DIR/cards/<카드 ID>_card.json   (옛 standard 원고면 그 원고 파일)
ReferenceList: $OUTPUT_DIR/reference_list.json

참조 프롬프트: prompts/section_revise.md, tech_card.md (또는 해당 타입)

작업:
  해당 카드·별첨만 수정. 다른 카드는 건드리지 말 것.
  writer_state.json 이벤트 update (attempts 증가).
  변경 사항 summary 반환.
```

### 4-1. 디자인 도메인 지적의 길 (`--domain design`)

디자인 reviewer는 `revision_instruction` 대신 D9 `finding` 목록(`$OUTPUT_DIR/review/design_findings.yaml` — `severity`·`nature: 디자인`·`loc`·`msg`·`suggestion`·`decision`)을 낸다. 지적은 고칠 자리에 따라 나눠 보낸다:

| 고칠 자리 | 판단 기준 | 보내는 곳 |
|---|---|---|
| 토큰 | 글자 하한·대비·행간·여백·색처럼 값의 문제(`suggestion`이 토큰 이름을 가리킴) | 프로젝트 층 토큰 파일(설정 `design.tokens`) 값을 고침 — 본체 토큰의 가독성 하한은 낮추지 않음(`override` 없이 거부) |
| 렌더러 | 정렬·쪽 나눔·겹침·그림 배치처럼 모든 문서에 같은 결함 | 플러그인 결함 보고(렌더러·`print.css` 수정 대상) — 원고를 고쳐 덮지 않음 |
| 표지 설계 | 제목 위계·판 배지·표지 대비 | 표지 설계 파일(`cover.json`, `prompts/webbook_cover.md` 단계)을 다시 만듦 |
| 원고 | 캡션이 결론을 말하지 않음·한 장에 메시지 둘 | writer `revision_instruction`(위 4단계)으로 |

`severity: 반드시`부터 처리하고, 고친 뒤 같은 관점으로 다시 캡처해 고쳐졌는지 본다. 사용자 수락·거절은 `decision`에 남긴다. 어느 경우에도 내용을 지우거나 줄여서 맞추지 않는다.

### 5. 원고 업데이트

writer가 대상 카드 파일(`$OUTPUT_DIR/cards/<카드 ID>_card.json`)을 바로 고친다 — 병합 단계는 없다. 고치기 전 상태는 `$OUTPUT_DIR/cards/_backup/`에 남는다. 변경 로그 별도 기록.

옛 standard 원고 폴더(카드 없이 `document_draft.json`만 있음)에서는 writer가 고친 카드를 그 파일에 바꿔 넣는다(`/techdoc-rewrite`의 옛 원고 분기와 같은 방법) — 새 원고는 이 꼴로 만들지 않는다.

```bash
# 변경 이력 파일
python -c "
import json
from datetime import datetime
log = {'ts': datetime.now().isoformat(), 'domain': '$DOMAIN', 'revisions': [...]}
open('$OUTPUT_DIR/revision_log.jsonl', 'a', encoding='utf-8').write(json.dumps(log, ensure_ascii=False) + '\n')
"
```

## 도메인 여러 개 실행

tech + market + policy 모두 받으려면:
```
/techdoc-review --input ... --domain tech
/techdoc-review --input ... --domain market
/techdoc-review --input ... --domain policy
```

각각 domain_review_{tech,market,policy}.json에 저장(도메인마다 따로 — 서로 덮어쓰지 않는다). 옛 출력 폴더의 `domain_review.json`·`revision_log.json`은 읽기만 하고 고치지 않는다(`techdoc_core.review_paths.find_domain_review`·`revision_log_files`).

## Low severity 처리

기본: 무시 (사용자에게 보고만).
`--apply-low` 플래그 시 모두 반영.

## 출력 요약

```
[techdoc-review 완료] (5분 32초)
- 도메인: tech
- 검토 카드: 72개, 별첨 5개
- 전체 점수: 7.4/10
- 보완 필요: 11건 (high 3, medium 6, low 2)
- 재작성 적용: 9건 (high 3 + medium 6)
- 저수준 2건: 미적용 (--apply-low 로 강제)
- Cross-phase 테마: "프로젝트 카드 meta 헤더 누락 3건" (researcher 재조사 권장)

파일:
  $OUTPUT_DIR/domain_review_$DOMAIN.json
  $OUTPUT_DIR/cards/*_card.json (보완한 카드 9장 갱신, 백업 cards/_backup/)
  $OUTPUT_DIR/revision_log.jsonl

다음 단계:
  최종 검증: python -m scripts.check_quality -i "$OUTPUT_DIR"
  렌더링: /techdoc-render --cards-dir "$OUTPUT_DIR/cards"
```
