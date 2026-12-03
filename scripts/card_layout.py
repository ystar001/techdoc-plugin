"""Plan D (F8) — 카드 레이아웃 모드 자동 판별.

plugin은 두 가지 카드 레이아웃을 읽는다:

1. **카드 꼴** (`self_model` — 작성 산출 정본, 검증 V-62):
   - `output/cards/<card_id>_card.json` 파일 1개 = 카드 1개
   - 카드 = sections dict (`sec1`~`sec6`, 각 키 아래 `title`·`body`)
   - `output/writer_state.json`은 카드 단위 진행 기록(있어도 카드 꼴)

2. **옛 standard 원고** (`standard` — 읽기 전용, 새로 쓰지 않음):
   - `output/document_draft.json`·`document_final.json`(또는 `sections/section_<id>.json`)에 카드 내용
   - 한 섹션 = 다수 카드 (tech/project/product 분리), 각 카드 = blocks dict (7/7/6 fields)

`/techdoc-rewrite`·`/techdoc-write`·`check_quality`·`export_notion`은 mode를 자동 판별해 적절한 경로로 분기.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

Mode = Literal["standard", "self_model", "unknown"]


def detect_mode(output_dir: Path) -> Mode:
    """output_dir의 파일 구조로 카드 레이아웃 모드 판별 (검증 V-62 — 카드 꼴이 작성 산출 정본).

    `writer_state.json`은 두 꼴 모두의 진행 기록이라 그것만으로는 꼴을 가르지 않는다.

    Priority:
    1. `cards/*_card.json` 존재 → "self_model" (정본 — 옛 원고 파일이 섞여 있어도)
    2. `document_final.json` 또는 `document_draft.json` 존재 → "standard" (옛 standard 원고, 읽기 전용)
    3. `writer_state.json`만 존재 → "standard" (옛 동작)
    4. 그 외 → "unknown"
    """
    output_dir = Path(output_dir)
    cards_dir = output_dir / "cards"
    if cards_dir.is_dir() and any(cards_dir.glob("*_card.json")):
        return "self_model"
    if any((output_dir / n).exists() for n in ("document_final.json", "document_draft.json")):
        return "standard"
    if (output_dir / "writer_state.json").exists():
        return "standard"
    return "unknown"


def load_self_model_card(output_dir: Path, card_id: str) -> dict:
    """self-model 모드에서 단일 카드 JSON 로드."""
    path = Path(output_dir) / "cards" / f"{card_id}_card.json"
    if not path.exists():
        raise FileNotFoundError(f"self-model 카드 파일이 없습니다: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def load_standard_card_state(output_dir: Path, card_id: str) -> dict:
    """standard 모드에서 writer_state.json에서 카드 상태 로드.

    카드 ID로 section/cards 트리를 탐색해 매칭 항목 반환.
    """
    state_path = Path(output_dir) / "writer_state.json"
    if not state_path.exists():
        raise FileNotFoundError(f"writer_state.json이 없습니다: {state_path}")
    state = json.loads(state_path.read_text(encoding="utf-8"))
    section_states = state.get("section_states", {})
    for sec in section_states.values():
        for card in sec.get("cards", []):
            if card.get("id") == card_id:
                return card
    raise KeyError(f"card_id {card_id}가 writer_state.json에 없습니다")
