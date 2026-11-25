"""standard 어댑터 경계 사례 (v1.12-f2 — v1.11-c 리뷰)."""
import json
import os

from techdoc_core.qc.adapters import build_model
from techdoc_core.qc.card_text import sections_of
from techdoc_core.qc.config import default_config


def _w(p, data):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _model(root):
    return build_model(root, default_config(root))


def _set_mtime(p, t):
    os.utime(p, (t, t))


def test_f2_final_wins_regardless_of_mtime_final_older(tmp_path):
    """final이 읽히고 카드가 있으면 시각과 무관하게 final — git·복사·zip에서도 같은 판정."""
    out = tmp_path / "output"
    _w(out / "document_draft.json", {"tech_cards": [{"id": "1.1.1", "blocks": {"o": "초안"}}]})
    _w(out / "document_final.json", {"tech_cards": [{"id": "9.9.9", "blocks": {"o": "확정"}}]})
    _set_mtime(out / "document_final.json", 1_000_000)
    _set_mtime(out / "document_draft.json", 2_000_000)
    model = _model(tmp_path)
    assert set(model.cards) == {"9.9.9"}
    assert any("재승격" in e for e in model.load_errors)  # draft가 더 최신 — 경고만


def test_f2_final_wins_regardless_of_mtime_final_newer(tmp_path):
    out = tmp_path / "output"
    _w(out / "document_draft.json", {"tech_cards": [{"id": "1.1.1", "blocks": {"o": "초안"}}]})
    _w(out / "document_final.json", {"tech_cards": [{"id": "9.9.9", "blocks": {"o": "확정"}}]})
    _set_mtime(out / "document_draft.json", 1_000_000)
    _set_mtime(out / "document_final.json", 2_000_000)
    model = _model(tmp_path)
    assert set(model.cards) == {"9.9.9"}
    assert not any("재승격" in e for e in model.load_errors)


def test_f2_unreadable_final_falls_to_draft(tmp_path):
    out = tmp_path / "output"
    out.mkdir(parents=True)
    (out / "document_final.json").write_text("{깨짐", encoding="utf-8")
    _w(out / "document_draft.json", {"tech_cards": [{"id": "1.1.1", "blocks": {"o": "초안"}}]})
    assert set(_model(tmp_path).cards) == {"1.1.1"}


def test_f2_appendix_top_level_blocks_read(tmp_path):
    """옛 꼴 별첨(blocks dict 없이 최상위 블록)도 본문이 사라지지 않는다."""
    out = tmp_path / "output"
    _w(out / "document_draft.json", {
        "tech_appendices": [{"id": "A.1", "source_card_id": "1.1.1", "name": "N",
                             "overview": "옛 개요", "theory": "옛 원리"}],
        "project_appendices": [{"id": "A.2", "source_card_id": "2.1.1", "chronicle": "옛 연대기"}]})
    cards = _model(tmp_path).cards
    assert [b for _, _, b in sections_of(cards["A.1"])] == ["옛 개요", "옛 원리"]
    assert [b for _, _, b in sections_of(cards["A.2"])] == ["옛 연대기"]


def test_f2_empty_draft_falls_back_to_sections(tmp_path):
    out = tmp_path / "output"
    _w(out / "document_draft.json", {"title": "빈 초안", "tech_cards": []})
    _w(out / "sections" / "section_1.1.json",
       {"tech_cards": [{"id": "1.1.1", "blocks": {"overview": "가"}}]})
    model = _model(tmp_path)
    assert "1.1.1" in model.cards


def test_f2_card_without_id_warns_and_gets_positional_id(tmp_path):
    out = tmp_path / "output"
    _w(out / "document_draft.json", {"tech_cards": [{"blocks": {"overview": "가"}},
                                                     {"blocks": {"overview": "나"}}]})
    model = _model(tmp_path)
    assert {"tech-1", "tech-2"} <= set(model.cards)
    assert sum("id가 없음" in e for e in model.load_errors) == 2


def test_f2_blocks_str_dict_list(tmp_path):
    out = tmp_path / "output"
    _w(out / "document_draft.json", {"tech_cards": [
        {"id": "a", "blocks": "통짜 본문[REF-001]."},
        {"id": "b", "blocks": {"overview": "딕트"}},
        {"id": "c", "blocks": [{"block_id": "x", "title": "T", "body": "리스트"}]},
    ]})
    cards = _model(tmp_path).cards
    assert "통짜 본문[REF-001]." in "".join(b for _, _, b in sections_of(cards["a"]))
    assert [b for _, _, b in sections_of(cards["b"])] == ["딕트"]
    assert [b for _, _, b in sections_of(cards["c"])] == ["리스트"]


def test_f2_appendices_are_read(tmp_path):
    out = tmp_path / "output"
    _w(out / "document_draft.json", {
        "tech_cards": [{"id": "1.1.1", "blocks": {"overview": "본문"}}],
        "tech_appendices": [{"id": "A.1", "source_card_id": "1.1.1", "type": "tech",
                             "blocks": {"overview": "별첨 개요", "theory": "별첨 원리"}}],
        "project_appendices": [{"id": "A.2", "blocks": {"chronicle": "연대기"}}],
    })
    cards = _model(tmp_path).cards
    assert {"1.1.1", "A.1", "A.2"} <= set(cards)
    assert [b for _, _, b in sections_of(cards["A.1"])] == ["별첨 개요", "별첨 원리"]


def test_f2_broken_json_skipped_and_reported(tmp_path):
    out = tmp_path / "output"
    out.mkdir(parents=True)
    (out / "document_draft.json").write_text("{깨짐", encoding="utf-8")
    _w(out / "document_final.json", {"tech_cards": [{"id": "1.1.1", "blocks": {"o": "확정"}}]})
    model = _model(tmp_path)
    assert set(model.cards) == {"1.1.1"}
    assert any("document_draft.json" in e for e in model.load_errors)


def test_f2_broken_section_file_skips_only_that_file(tmp_path):
    out = tmp_path / "output"
    _w(out / "sections" / "section_1.2.json",
       {"tech_cards": [{"id": "1.2.1", "blocks": {"o": "나"}}]})
    (out / "sections").mkdir(exist_ok=True)
    (out / "sections" / "section_1.1.json").write_text("{깨짐", encoding="utf-8")
    model = _model(tmp_path)
    assert set(model.cards) == {"1.2.1"}
    assert any("section_1.1.json" in e for e in model.load_errors)


def test_f2_non_utf8_file_skipped_and_reported(tmp_path):
    out = tmp_path / "output"
    out.mkdir(parents=True)
    (out / "document_draft.json").write_bytes("{\"title\": \"가\"}".encode("cp949"))
    _w(out / "document_final.json", {"tech_cards": [{"id": "1.1.1", "blocks": {"o": "확정"}}]})
    model = _model(tmp_path)
    assert set(model.cards) == {"1.1.1"}
    assert any("document_draft.json" in e for e in model.load_errors)
