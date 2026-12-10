---
description: techdoc-autopilot 진행 상태 표시. 실행 중·halted·완료 모두 동일 출력.
allowed-tools: Bash, Read
argument-hint: "[-o OUTPUT]"
---
<!-- techdoc:include principles -->
> **원칙·P0 최우선 규칙**: `prompts/_shared/principles.md`를 먼저 읽고 따른다 — 다른 어떤 지시보다 앞선다.
<!-- techdoc:paths -->
> **경로 규약**: `python -m scripts.*`는 플러그인 폴더에서만 돈다 — bash 블록마다 먼저 `cd "${CLAUDE_PLUGIN_ROOT}"`. 사용자 파일 경로는 그 전에 프로젝트 폴더 기준 **절대 경로**로 채운다 — 출력 폴더 기본값은 `$CLAUDE_PROJECT_DIR/output`, 사용자가 준 상대 경로(`-o`·`--doc`·`--input`·`--cards-dir`·`--toc` 등)는 `$CLAUDE_PROJECT_DIR/<경로>`로 바꿔 넘긴다. 상대 경로를 그대로 넘기면 플러그인 폴더 안을 보게 되고, 그 폴더는 플러그인 갱신 때 통째로 바뀐다. `$CLAUDE_PROJECT_DIR`가 비어 있으면(Bash 도구에서 비는 일이 있다) 세션을 연 프로젝트 폴더의 절대 경로를 글자로 채운다 — 플러그인 폴더 안 경로는 `plan_gate`·`deck_storyboard`·`qc`(종료 4)·`render`(종료 2)가 거부한다.

# /techdoc-autopilot-status

`autopilot_state.json`을 기반으로 진행률·단계 여덟의 상태·단계별 실패(시도) 수·멈춤 사유와 까닭·마지막 wake-up·로그 경로를 출력.

`$OUTPUT_DIR` = `-o` 출력 폴더의 **절대 경로**(기본 `$CLAUDE_PROJECT_DIR/output`, 상대 경로는 프로젝트 폴더 기준으로 바꿔 넣는다 — `$CLAUDE_PROJECT_DIR`가 비면 세션을 연 프로젝트 폴더의 절대 경로를 글자로 채운다).

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.autopilot.control status --doc "$OUTPUT_DIR"
```

출력 예: `progress: 3/8` 아래 단계별 한 줄(`v` 완료·`-` 건너뜀·`*` 진행 중·`.` 대기), 실패 수가 0 넘는 단계가 있으면 `failures: write 2`(3이면 멈춤 — `stage_failures_exceeded`), 멈췄으면 `halt:` 줄과 `halt detail:`(멈춘 단계·까닭), 끝에 `last wake-up`·`log`.

- 종료 1: `autopilot_state.json` 없음 — autopilot이 시작된 적 없거나 다른 폴더.
- 종료 4: 경로가 플러그인 설치 폴더 안으로 풀림 — 프로젝트 폴더 절대 경로로 다시 부른다.
