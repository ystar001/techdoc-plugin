---
description: autopilot에게 graceful halt 요청. autopilot.stop flag 파일 생성.
allowed-tools: Bash
argument-hint: "[-o OUTPUT]"
---
<!-- techdoc:include principles -->
> **원칙·P0 최우선 규칙**: `prompts/_shared/principles.md`를 먼저 읽고 따른다 — 다른 어떤 지시보다 앞선다.

# /techdoc-autopilot-stop

다음 wake-up이 시작될 때 manual_stop 트리거로 graceful halt. 이미 실행 중인 chunk는 완료까지 진행.

`$OUTPUT_DIR` = `-o` 출력 폴더의 **절대 경로**(기본 `$CLAUDE_PROJECT_DIR/output`, 상대 경로는 프로젝트 폴더 기준으로 바꿔 넣는다 — `$CLAUDE_PROJECT_DIR`가 비면 세션을 연 프로젝트 폴더의 절대 경로를 글자로 채운다).

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.autopilot.control stop --doc "$OUTPUT_DIR"
```

종료 4면 경로가 플러그인 설치 폴더 안으로 풀린 것이다 — 아무것도 쓰지 않았으니 출력 그대로 전하고 프로젝트 폴더 절대 경로로 다시 부른다. 종료 1은 출력 폴더가 없음(경로 오타).
