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
import re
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


SHOW_IDS = 10  # 틀린 id 알림에 보이는 있는 id 수(앞에서부터)


def _natural(cid: str) -> tuple:
    return tuple((0, int(t)) if t.isdigit() else (1, t) for t in re.split(r"(\d+)", cid) if t)


def known_card_ids(output_dir: Path) -> list[str]:
    """출력 폴더에 있는 카드·별첨 id(자연 순서). 카드 꼴은 `cards/*_card.json` 이름, 옛 standard 원고는
    `writer_state.json`의 섹션 카드와 별첨."""
    output_dir = Path(output_dir)
    ids: list[str] = []
    if detect_mode(output_dir) == "self_model":
        ids = [p.name[: -len("_card.json")] for p in (output_dir / "cards").glob("*_card.json")]
    else:
        state_path = output_dir / "writer_state.json"
        if state_path.is_file():
            try:
                state = json.loads(state_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                state = {}
            for sec in (state.get("section_states") or {}).values():
                ids += [str(c.get("id")) for c in sec.get("cards", []) if c.get("id")]
            ids += [str(a.get("id")) for a in state.get("appendices", []) if a.get("id")]
        else:  # writer_state.json 없는 옛 원고 — 원고 JSON의 카드·별첨 목록에서(리뷰 Minor 2)
            for name in ("document_final.json", "document_draft.json"):
                ids = _document_ids(output_dir / name)
                if ids:
                    break
    return sorted(set(ids), key=_natural)


_DOC_LISTS = ("tech_cards", "project_cards", "product_cards", "tech_appendices", "project_appendices")


def _document_ids(path: Path) -> list[str]:
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not isinstance(data, dict):
        return []
    return [str(c["id"]) for key in _DOC_LISTS for c in data.get(key) or []
            if isinstance(c, dict) and c.get("id")]


def card_id_problem(output_dir: Path, card_id: str) -> str | None:
    """`card_id`가 없으면 한 줄 알림(있는 id 앞 10개와 다음에 칠 명령, 검증 V-21), 있으면 None."""
    ids = known_card_ids(output_dir)
    if card_id in ids:
        return None
    if not ids:
        where = Path(output_dir).resolve()
        if detect_mode(Path(output_dir)) == "standard" and not (Path(output_dir) / "writer_state.json").is_file():
            return (f"카드 {card_id} 없음 — writer_state.json 없음, document_final·draft.json에서도 카드 id를 "
                    f"찾지 못함({where}). 다음: 출력 폴더 경로를 확인하거나 /techdoc-write")
        return f"카드 {card_id} 없음 — 이 출력 폴더에 카드가 없다({where}), 다음: /techdoc-write"
    shown = ", ".join(ids[:SHOW_IDS]) + (f" 외 {len(ids) - SHOW_IDS}개" if len(ids) > SHOW_IDS else "")
    return f"카드 {card_id} 없음 — 있는 id: {shown}, 다음: /techdoc-rewrite {ids[0]}"


def main(argv: list[str] | None = None) -> int:
    """`python -m scripts.card_layout check-id --doc 출력폴더 카드id` — 0 있음 · 1 없음(알림은 stderr)."""
    import argparse
    import sys

    ap = argparse.ArgumentParser(prog="card_layout")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("check-id", help="카드 id가 출력 폴더에 있는지")
    p.add_argument("--doc", required=True, help="출력 폴더(절대 경로)")
    p.add_argument("card_id")
    args = ap.parse_args(argv)
    problem = card_id_problem(Path(args.doc), args.card_id)
    if problem:
        print(problem, file=sys.stderr)
        return 1
    print(f"카드 {args.card_id} 있음 ({detect_mode(Path(args.doc))})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
