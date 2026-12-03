---
description: autopilot에게 graceful halt 요청. autopilot.stop flag 파일 생성.
allowed-tools: Bash
argument-hint: "[-o OUTPUT]"
---
<!-- techdoc:include principles -->
> **원칙·P0 최우선 규칙**: `prompts/_shared/principles.md`를 먼저 읽고 따른다 — 다른 어떤 지시보다 앞선다.
<!-- techdoc:paths -->
> **경로 규약**: `python -m scripts.*`는 플러그인 폴더에서만 돈다 — bash 블록마다 먼저 `cd "${CLAUDE_PLUGIN_ROOT}"`. 사용자 파일 경로는 그 전에 프로젝트 폴더 기준 **절대 경로**로 채운다 — 출력 폴더 기본값은 `$CLAUDE_PROJECT_DIR/output`, 사용자가 준 상대 경로(`-o`·`--doc`·`--input`·`--cards-dir`·`--toc` 등)는 `$CLAUDE_PROJECT_DIR/<경로>`로 바꿔 넘긴다. 상대 경로를 그대로 넘기면 플러그인 폴더 안을 보게 되고, 그 폴더는 플러그인 갱신 때 통째로 바뀐다. `$CLAUDE_PROJECT_DIR`가 비어 있으면(Bash 도구에서 비는 일이 있다) 세션을 연 프로젝트 폴더의 절대 경로를 글자로 채운다 — 플러그인 폴더 안 경로는 `plan_gate`·`deck_storyboard`·`qc`(종료 4)·`render`(종료 2)가 거부한다.

# /techdoc-autopilot-stop

다음 wake-up이 시작될 때 manual_stop 트리거로 graceful halt. 이미 실행 중인 chunk는 완료까지 진행.

`$OUTPUT_DIR` = `-o` 출력 폴더의 **절대 경로**(기본 `$CLAUDE_PROJECT_DIR/output`, 상대 경로는 프로젝트 폴더 기준으로 바꿔 넣는다 — `$CLAUDE_PROJECT_DIR`가 비면 세션을 연 프로젝트 폴더의 절대 경로를 글자로 채운다).

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.autopilot.control stop --doc "$OUTPUT_DIR"
```

종료 4면 경로가 플러그인 설치 폴더 안으로 풀린 것이다 — 아무것도 쓰지 않았으니 출력 그대로 전하고 프로젝트 폴더 절대 경로로 다시 부른다. 종료 1은 출력 폴더가 없음(경로 오타).
