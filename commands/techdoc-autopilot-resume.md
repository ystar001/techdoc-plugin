---
description: halted autopilot 재개. halt_reason 클리어 + /loop 재진입.
allowed-tools: Bash, Read
argument-hint: "[--resume-from-disk] [-o OUTPUT]"
---
<!-- techdoc:include principles -->
> **원칙·P0 최우선 규칙**: `prompts/_shared/principles.md`를 먼저 읽고 따른다 — 다른 어떤 지시보다 앞선다.
<!-- techdoc:paths -->
> **경로 규약**: `python -m scripts.*`는 플러그인 폴더에서만 돈다 — bash 블록마다 먼저 `cd "${CLAUDE_PLUGIN_ROOT}"`. 사용자 파일 경로는 그 전에 프로젝트 폴더 기준 **절대 경로**로 채운다 — 출력 폴더 기본값은 `$CLAUDE_PROJECT_DIR/output`, 사용자가 준 상대 경로(`-o`·`--doc`·`--input`·`--cards-dir`·`--toc` 등)는 `$CLAUDE_PROJECT_DIR/<경로>`로 바꿔 넘긴다. 상대 경로를 그대로 넘기면 플러그인 폴더 안을 보게 되고, 그 폴더는 플러그인 갱신 때 통째로 바뀐다. `$CLAUDE_PROJECT_DIR`가 비어 있으면(Bash 도구에서 비는 일이 있다) 세션을 연 프로젝트 폴더의 절대 경로를 글자로 채운다 — 플러그인 폴더 안 경로는 `plan_gate`·`deck_storyboard`·`qc`(종료 4)·`render`(종료 2)가 거부한다.

# /techdoc-autopilot-resume

`autopilot_state.halt_reason` 클리어 + `autopilot.stop` 삭제 후 /loop 재진입. `quality_fail`·`card_failures_exceeded`의 경우 사용자가 문제 해결(`/techdoc-rewrite` 등) 후 호출하길 권장.

## 0단계 — 기획 게이트 (결정 E24, 가장 먼저)

승인된 최신 기획서(`plan/기획서.md` + 사용자 승인 도장)가 있어야 이 명령을 진행한다. `$OUTPUT_DIR` = `-o` 출력 폴더(절대 경로, 기본 `$CLAUDE_PROJECT_DIR/output`).

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.plan_gate check --doc "$OUTPUT_DIR" --stage autopilot
```

- **실패면 이 명령의 다른 단계를 실행하지 않고 이유와 next_command만 보고**한다 — 출력의 `plan_gate <단계>: <이유>` 줄과 `다음:` 줄을 그대로 사용자에게 전하고 멈춘다(종료 1 막음 · 2 기획서 없음 · 4 설정 오류). 막힌 채로 아래 단계를 「일단」 진행하지 않는다.
- 게이트를 끄는 플래그·환경 변수는 없다. 승인 도장은 사용자가 `/techdoc-plan-approve`를 직접 입력할 때만 찍힌다 — 이 명령과 서브에이전트는 승인을 실행하지 않고, 승인 토큰을 셈하거나 옮겨 적지 않는다(P0-14).
- 승인 뒤 목차(`draft_outline.json`)는 `python -m scripts.plan_gate outline --doc <출력 폴더>`가 기획서 6절에서 만든다. 손으로 고친 목차는 낡음(`stale`)으로 거부되니 목차를 바꾸려면 기획서를 개정한다.
- **`halt_reason`이 `plan_stale`(7번째 트리거 — 실행 중 기획서가 바뀜)이나 `plan_not_approved`이면** 위 게이트가 막는다. halt_reason만 지우고 다시 돌리지 않는다 — 기획서 개정(`/techdoc-plan --revise --why "…"`) → 사용자가 `/techdoc-plan-approve` → 이 명령. 재개 뒤에도 매 wake-up이 게이트를 다시 본다. 영향 보고(`plan/history/rev<N>/impact.json`)의 「다시 쓸 장」은 `/techdoc-rewrite`로 처리한다.

## 중반 재개 (`--resume-from-disk`)

`autopilot_state.json`이 유실되었거나 외부에서 일부 산출물(`/techdoc` 부분 실행 등)을 만든 상태에서 자율 모드로 이어가려면, state 신규 생성 시 디스크 산출물을 스캔해 완료 stage를 자동 마킹할 수 있다.

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.autopilot "<title>" --doc "$OUT" --resume-from-disk --print-loop-prompt
```

`scan_completed_stages`가 `draft_outline.json`(outline)·`reference_list.json`(merge_research)·`research_*.json`(research_A/B/C)·`cards/*_card.json`(write_*)·`reviews/*.md`(review)·`document_final.json`(render)를 검사해 해당 stage를 `completed`로 표시한다. 산출물이 없는 stage는 `pending`을 유지하므로, autopilot은 중단 지점부터 이어서 처리한다. (결정론적·LLM 호출 0회)

```bash
OUT="${OUTPUT_DIR:-${CLAUDE_PROJECT_DIR:-$PWD}/output}"   # 절대 경로(변수가 비면 지금 폴더 — 플러그인 폴더면 경로를 채워 넣는다)
python -c "
import json
from pathlib import Path

state_path = Path('$OUT') / 'autopilot_state.json'
if not state_path.exists():
    print('오류: autopilot_state.json 없음', flush=True)
    raise SystemExit(1)
s = json.loads(state_path.read_text(encoding='utf-8'))
if not s.get('halt_reason'):
    print('이미 halted 상태가 아닙니다 (halt_reason=null).')
    raise SystemExit(1)
prev = s['halt_reason']
s['halt_reason'] = None
state_path.write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding='utf-8')
stop_flag = Path('$OUT') / 'autopilot.stop'
if stop_flag.exists():
    stop_flag.unlink()
lock_path = Path('$OUT') / 'autopilot.lock'
if lock_path.exists():
    lock_path.unlink()
print(f'resume: halt_reason \"{prev}\" 클리어. /loop 재진입 진행.')
"

# /loop prompt 출력 (autopilot.py와 같은 형식)
LOOP_PROMPT="techdoc autopilot loop iteration for output directory: $OUT

1. Run python -m scripts.autopilot_step --doc \"$OUT\"
2. Parse stdout JSON: status, next_wake_up_seconds, reason
3. If \"done\" or \"halt\": stop loop.
4. If \"continue\": ScheduleWakeup with delaySeconds=next_wake_up_seconds, reason=\"techdoc autopilot continuation\"
"
echo "$LOOP_PROMPT"
echo "위 prompt를 /loop dynamic mode로 전달하세요."
```
