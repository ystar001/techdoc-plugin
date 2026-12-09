"""v1.14 Task 7 — V-96 가로로 긴 흐름도: 넘친 그림에만 안내, PDF는 가장 큰 글자 배치."""
import re
from pathlib import Path

from techdoc_core.render.measure import PLACEMENTS, pick_placement

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "techdoc_core" / "renderers" / "assets"


def test_webbook_wide_hint_class_only():
    js = (ASSETS / "webbook.js").read_text(encoding="utf-8")
    assert "is-wide" in js and "scrollWidth" in js and "clientWidth" in js
    assert "resize" in js
    css = (ASSETS / "webbook-reader.css").read_text(encoding="utf-8")
    assert "is-wide::after" in css
    # 안내 규칙은 미디어 쿼리 밖 — 미디어 블록을 걷어낸 뒤에도 남아야 한다
    outside = re.sub(r"@media[^{]*\{(?:[^{}]*\{[^{}]*\})*[^{}]*\}", "", css)
    assert "is-wide::after" in outside
    assert "overflow-x:scroll" in outside.replace(" ", "")
    # 옛 규칙(모든 그림에 좁은 화면 안내)은 없다
    assert not re.search(r"pre\.mermaid::after", css)


def test_pdf_below_min_picks_largest_font():
    assert PLACEMENTS == ("flow", "rotate90", "own_page")
    floor = 9.0
    pred = {"flow": 6.0, "rotate90": 7.0, "own_page": 8.0}
    assert pick_placement(pred, floor) == "own_page"
    assert pick_placement({"flow": 6.0, "rotate90": 8.0, "own_page": 7.0}, floor) == "rotate90"
    # 흐름이 가장 크거나 같으면 그대로
    assert pick_placement({"flow": 8.0, "rotate90": 7.0, "own_page": 8.0}, floor) == "flow"
    # 하한을 넘는 것이 있으면 기존 규칙(바로 선 한 쪽 우선)
    assert pick_placement({"flow": 6.0, "rotate90": 9.5, "own_page": 9.2}, floor) == "own_page"
    assert pick_placement({"flow": 9.5, "rotate90": 12.0, "own_page": 12.0}, floor) == "flow"
    # 재지 못한 그림
    assert pick_placement({"flow": None}, floor) == "flow"


def test_writer_prompt_vertical_flow():
    for rel in ("prompts/section_write.md", "agents/techdoc-writer.md"):
        text = (ROOT / rel).read_text(encoding="utf-8")
        assert "graph TD" in text and "가로" in text, rel
