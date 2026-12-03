---
description: 기획서 승인 도장 - 사용자가 기획서 요약을 읽고 승인 토큰(해시 앞 8자)을 직접 입력할 때만 실행 (결정 E24)
allowed-tools: Bash, Read
argument-hint: "<승인 토큰 8자> [승인 문구…] [--doc OUTPUT]"
disable-model-invocation: true
---
<!-- techdoc:include principles -->
> **원칙·P0 최우선 규칙**: `prompts/_shared/principles.md`를 먼저 읽고 따른다 — 다른 어떤 지시보다 앞선다.
<!-- techdoc:paths -->
> **경로 규약**: `python -m scripts.*`는 플러그인 폴더에서만 돈다 — bash 블록마다 먼저 `cd "${CLAUDE_PLUGIN_ROOT}"`. 사용자 파일 경로는 그 전에 프로젝트 폴더 기준 **절대 경로**로 채운다 — 출력 폴더 기본값은 `$CLAUDE_PROJECT_DIR/output`, 사용자가 준 상대 경로(`-o`·`--doc`·`--input`·`--cards-dir`·`--toc` 등)는 `$CLAUDE_PROJECT_DIR/<경로>`로 바꿔 넘긴다. 상대 경로를 그대로 넘기면 플러그인 폴더 안을 보게 되고, 그 폴더는 플러그인 갱신 때 통째로 바뀐다. `$CLAUDE_PROJECT_DIR`가 비어 있으면(Bash 도구에서 비는 일이 있다) 세션을 연 프로젝트 폴더의 절대 경로를 글자로 채운다 — 플러그인 폴더 안 경로는 `plan_gate`·`deck_storyboard`·`qc`(종료 4)·`render`(종료 2)가 거부한다.

# /techdoc-plan-approve — 기획서 승인 (사용자 전용, 결정 E24)

**이 명령은 사용자가 직접 입력했을 때만 실행한다. 다른 명령·autopilot·에이전트가 대신 부르지 않는다.** 앞머리의 `disable-model-invocation: true`가 모델의 호출을 막고, P0-14가 에이전트의 직접 실행을 금한다. 승인은 사람이 「이 기획대로」라고 정하는 행위다 — 위임·일괄 승인은 없다.

## 입력 분석

`$ARGUMENTS`에서:
- **승인 토큰** — 옵션(`--doc DIR`, 경로는 따옴표 가능)을 뺀 첫 낱말. 사용자가 이번 메시지에서 직접 친 값이고 `^[0-9a-f]{8}$`(소문자 16진 8자)이어야 한다. 이 꼴이 아니면 아무것도 실행하지 않고 형식을 알린 뒤 멈춘다. 옵션만 있고 낱말이 없으면(예: 안내의 `/techdoc-plan-approve --doc "…"`) 아래 「토큰이 없을 때」. 읽는 규칙은 `techdoc_core.plan.gate.parse_approve_args`와 같다.
- `[승인 문구…]` — 토큰 뒤에 사용자가 쓴 말(예: `/techdoc-plan-approve 3f9ac21b 이 기획대로 진행해 주세요`).
- `--doc DIR` (기본 `$CLAUDE_PROJECT_DIR/output`, 상대 경로는 프로젝트 폴더 기준 절대 경로로) → `$OUTPUT_DIR`

승인 문구(`quote`)는 **`$ARGUMENTS` 원문 그대로**다(토큰·문구 모두, 바꾸거나 줄이지 않음). 도장에 남아 사후에 누가 무엇을 승인했는지 확인하는 기록이 된다. 문구를 셸 인자에 넣지 않는다 — `$()`·백틱·`$VAR`·따옴표가 펼쳐지지 않게 아래처럼 따옴표 heredoc으로 표준 입력에 넘긴다.

## 토큰이 없을 때 — 요약을 보이고 멈춘다

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.plan_gate show-token --doc "$OUTPUT_DIR"     # 사람이 읽는 기획서 요약 + 승인 토큰
```

출력을 **줄이지 않고 그대로** 보인다 — 끝의 세 줄(`승인 토큰: …` · 안내 · 토큰과 `--doc` 절대 경로를 채운 `/techdoc-plan-approve 1a2b3c4d --doc "…"` 한 줄)을 고치거나 자리표시(꺾쇠)로 바꾸지 않고, HTML로 바꾸지 않는다(코드 블록 안에 그대로). 「기획서를 읽고 이대로 진행하려면 마지막 줄을 그대로 입력하세요」라고 안내한 뒤 **멈춘다.** 토큰을 사용자 대신 넣어 승인을 실행하지 않는다 — 승인은 사용자가 토큰을 직접 친 그 메시지에서만 한다.

## 승인

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.plan_gate approve --doc "$OUTPUT_DIR" --typed <사용자가 친 토큰> --quote-stdin <<'TECHDOC_QUOTE'
$ARGUMENTS
TECHDOC_QUOTE
```

- `$ARGUMENTS` 자리에는 사용자가 친 인자 원문을 한 글자도 바꾸지 않고 넣는다. `<<'TECHDOC_QUOTE'`(따옴표 붙은 끝 표지)라 셸이 아무것도 펼치지 않는다. 원문에 `TECHDOC_QUOTE`만 있는 줄이 있으면 승인하지 않고 문구를 바꿔 다시 입력해 달라고 한다.
- `--typed`에는 사용자가 친 토큰만 넣고, 넣기 전에 `^[0-9a-f]{8}$` 꼴인지 본다(`plan_gate`도 먼저 다시 검사해 꼴이 틀리면 아무것도 쓰지 않고 종료 1). 셈하거나 다른 출력에서 옮겨 적지 않는다.
- 도장 조건(`plan_gate`가 검사): 방식 「직접」 · 승인 문구 있음 · 토큰 = 지금 기획서 해시 앞 8자 · 필수 관점 검토 파일과 12절 표가 맞고 「반드시」 미해결 0 · 완전성 V101~V103 막음 0.
- 거부되면(종료 1·2) 이유를 그대로 보이고 멈춘다 — 토큰이 틀렸으면 토큰 없이 `/techdoc-plan-approve`를 다시 입력해 지금 판의 요약을 보라고 안내하고, 불완전·검토 미해결이면 `/techdoc-plan`으로 돌아가라고 안내한다. 거부를 피하려고 기획서·검토 기록·도장 파일을 고치지 않는다.

## 승인 뒤 — 목차 파생

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.plan_gate outline --doc "$OUTPUT_DIR"     # 승인된 기획서 6절 → draft_outline.json + plan/derived.json
```

책 장 구성이 없는 기획(덱 단독, 종료 1 「장 구성이 없음」)은 목차를 만들지 않는다 — 정상이다.

## 출력 보고

```
[techdoc-plan-approve 완료]
- 승인: plan/기획서.md rev1 (plan/approval.json)
- 목차: $OUTPUT_DIR/draft_outline.json (기획서에서 파생, 섹션 6개)
- 다음(사용자가 고름): /techdoc-research --outline "$OUTPUT_DIR/draft_outline.json"
```

다음 단계는 안내만 하고 실행하지 않는다. 승인 뒤 기획서를 고치면 낡음(stale) → 하위 단계가 거부되므로 `/techdoc-plan --revise --why "…"` → 다시 승인한다.
