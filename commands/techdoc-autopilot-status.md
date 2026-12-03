---
description: techdoc-autopilot 진행 상태 표시. 실행 중·halted·완료 모두 동일 출력.
allowed-tools: Bash, Read
argument-hint: "[-o OUTPUT]"
---
<!-- techdoc:include principles -->
> **원칙·P0 최우선 규칙**: `prompts/_shared/principles.md`를 먼저 읽고 따른다 — 다른 어떤 지시보다 앞선다.

# /techdoc-autopilot-status

`autopilot_state.json`을 기반으로 진행률·stage별 상태·최근 quality·다음 예정 wake-up을 출력.

`$OUTPUT_DIR` = `-o` 출력 폴더의 **절대 경로**(기본 `$CLAUDE_PROJECT_DIR/output`, 상대 경로는 프로젝트 폴더 기준으로 바꿔 넣는다 — `$CLAUDE_PROJECT_DIR`가 비면 세션을 연 프로젝트 폴더의 절대 경로를 글자로 채운다).

```bash
cd "${CLAUDE_PLUGIN_ROOT}"
python -m scripts.autopilot.control status --doc "$OUTPUT_DIR"
```

- 종료 1: `autopilot_state.json` 없음 — autopilot이 시작된 적 없거나 다른 폴더.
- 종료 4: 경로가 플러그인 설치 폴더 안으로 풀림 — 프로젝트 폴더 절대 경로로 다시 부른다.
