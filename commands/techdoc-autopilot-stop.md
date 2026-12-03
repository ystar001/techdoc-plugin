---
description: autopilot에게 graceful halt 요청. autopilot.stop flag 파일 생성.
allowed-tools: Bash, Write
argument-hint: "[-o OUTPUT]"
---
<!-- techdoc:include principles -->
> **원칙·P0 최우선 규칙**: `prompts/_shared/principles.md`를 먼저 읽고 따른다 — 다른 어떤 지시보다 앞선다.

# /techdoc-autopilot-stop

다음 wake-up이 시작될 때 manual_stop 트리거로 graceful halt. 이미 실행 중인 chunk는 완료까지 진행.

```bash
OUT="${OUTPUT_DIR:-${CLAUDE_PROJECT_DIR:-$PWD}/output}"   # 절대 경로(상대 경로는 프로젝트 폴더 기준으로 바꿔 넣는다 — 변수가 비고 지금 폴더가 플러그인 폴더면 경로를 채워 넣는다)
touch "$OUT/autopilot.stop"
echo "autopilot.stop 생성: $OUT/autopilot.stop"
echo "다음 wake-up에 graceful halt됩니다."
```
