---
description: 기획서 승인 도장 - 사용자가 기획서 요약을 읽고 승인 토큰(해시 앞 8자)을 직접 입력할 때만 실행 (결정 E24)
allowed-tools: Bash, Read
argument-hint: "<승인 토큰 8자> [--doc OUTPUT]"
disable-model-invocation: true
---
<!-- techdoc:include principles -->
> **원칙·P0 최우선 규칙**: `prompts/_shared/principles.md`를 먼저 읽고 따른다 — 다른 어떤 지시보다 앞선다.

# /techdoc-plan-approve — 기획서 승인 (사용자 전용, 결정 E24)

**이 명령은 사용자가 직접 입력했을 때만 실행한다. 다른 명령·autopilot·에이전트가 대신 부르지 않는다.** 앞머리의 `disable-model-invocation: true`가 모델의 호출을 막고, P0-14가 에이전트의 직접 실행을 금한다. 승인은 사람이 「이 기획대로」라고 정하는 행위다 — 위임·일괄 승인은 없다.

## 입력 분석

`$ARGUMENTS`에서:
- **승인 토큰** (8자) — 사용자가 이번 메시지에서 직접 친 값. 인자에 없으면 아래 「토큰이 없을 때」.
- `--doc DIR` (기본 `./output`) → `$OUTPUT_DIR`

승인 문구는 **사용자가 이번에 보낸 메시지 글 전체를 그대로** 쓴다(바꾸거나 줄이지 않음). 도장에 남아 사후에 누가 무엇을 승인했는지 확인하는 기록이 된다.

## 토큰이 없을 때 — 요약을 보이고 멈춘다

```bash
cd ${CLAUDE_PLUGIN_ROOT}
python -m scripts.plan_gate show-token --doc "$OUTPUT_DIR"     # 사람이 읽는 기획서 요약 + 승인 토큰
```

출력을 그대로 보이고 「기획서를 읽고 이대로 진행하려면 `/techdoc-plan-approve <승인 토큰>`을 직접 입력하세요」라고 안내한 뒤 **멈춘다.** 토큰을 사용자 대신 넣어 승인을 실행하지 않는다 — 승인은 사용자가 토큰을 직접 친 그 메시지에서만 한다.

## 승인

```bash
cd ${CLAUDE_PLUGIN_ROOT}
python -m scripts.plan_gate approve --doc "$OUTPUT_DIR" --typed "<사용자가 친 토큰>" --quote "<사용자가 보낸 메시지 그대로>"
```

- `--typed`에는 사용자가 친 값만 넣는다. 셈하거나 `show-token` 출력에서 옮겨 적지 않는다.
- 도장 조건(`plan_gate`가 검사): 방식 「직접」 · 승인 문구 있음 · 토큰 = 지금 기획서 해시 앞 8자 · 필수 관점 검토와 「반드시」 미해결 0 · 완전성 V101~V103 막음 0.
- 거부되면(종료 1·2) 이유를 그대로 보이고 멈춘다 — 토큰이 틀렸으면 `show-token`으로 지금 판의 요약을 다시 보이고, 불완전·검토 미해결이면 `/techdoc-plan`으로 돌아가라고 안내한다. 거부를 피하려고 기획서·검토 기록·도장 파일을 고치지 않는다.

## 승인 뒤 — 목차 파생

```bash
cd ${CLAUDE_PLUGIN_ROOT}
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
