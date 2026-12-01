"""규칙 체계 — 규칙 기록 꼴 `techdoc-rule/2`·층 로더·계산 집행 상태·예외 읽기 (v1.12-k4, 결정 E28).

설계 `docs/superpowers/specs/2026-11-26-rule-system-design.md` B·D·E·F. 모듈:
- `schema` — 기록 꼴(pydantic)·id 접두 레지스트리·판 번호
- `loader` — 층 로더(본체 → 문서 종류 → 분야 → 시리즈 → 프로젝트), 옛 `rules.yaml`·`principles.yaml` 읽기
- `status` — 집행 상태 계산(선언 칸을 믿지 않음)·등급별 허용 상태·경과
- `exceptions` — 예외 기록·오탐 판정·정정 대장 읽기(쓰기·승인 명령은 k12)

LLM 호출 0회. 게이트 동작을 바꾸지 않는다(읽기만). 이 파일은 하위 모듈을 미리 불러오지 않는다 —
`bundles.schema`가 `rules.schema`의 접두 레지스트리를 쓰므로 순환 import를 막는다.
"""
