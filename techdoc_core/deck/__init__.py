"""덱(발표자료) — 설계 파일·덱 IR·책 IR에서 덱 뼈대 (v1.12-h1, 결정 E23-1).

- `spec`: 프로젝트 설정 `deck.yaml`(`DeckConfig`)·설계 파일(`SlideSpec`, 유형 14종 필드·용량 상한) ·
  원본 꼴 테마 파일 변환(`load_legacy_theme`)
- `ir`: 덱 IR `techdoc-deck/1` → `<out>/render/deck/deck.json` — 렌더러(PPTX·웹)와 qc 어댑터의 공통 입력
- `outline`: 책 IR(`render/ir/`) → 결정적 덱 뼈대 `deck_outline.json` — 콘티(LLM)의 입력

LLM 호출 0회·결정론적.
"""
