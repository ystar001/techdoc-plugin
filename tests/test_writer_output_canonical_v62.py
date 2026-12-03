"""검증 V-62 — 작성 산출 꼴은 카드 하나(`cards/<card_id>_card.json` + `writer_state.json` 진행 기록).

옛 standard 원고(`document_draft.json`·`document_final.json`)는 읽기만 한다 — 새로 쓰지 않지만 qc·렌더·notion이
전처럼 읽는다(Review Focus 2). 합성 고정물만 쓴다.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LEGACY_MARK = "옛 standard 원고"


def _w(p: Path, data) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _card(cid: str) -> dict:
    return {"card_id": cid, "parent_id": "", "title": f"합성 카드 {cid}", "type": "tech",
            "sections": {"sec1": {"title": "개요", "body": "합성 본문 문장이다. " * 60}}}


def _cards_folder(tmp_path: Path) -> Path:
    out = tmp_path / "output"
    for cid in ("1.1", "1.2"):
        _w(out / "cards" / f"{cid}_card.json", _card(cid))
    _w(out / "writer_state.json", {"schema_version": "0.1.0", "section_states": {}, "events": []})
    return out


def test_v62_cards_win_over_writer_state(tmp_path):
    from scripts.card_layout import detect_mode
    from scripts.check_quality import run_quality_check

    out = _cards_folder(tmp_path)
    assert detect_mode(out) == "self_model"
    result = run_quality_check(out)
    assert result["mode"] == "self_model"
    assert "document_draft.json" not in str(result.get("error", ""))


def test_v62_autopilot_disk_scan_sees_cards(tmp_path):
    """autopilot 디스크 스캔(`--resume-from-disk`)은 카드가 있으면 작성 단계를 끝난 것으로 본다."""
    from scripts.autopilot.state import scan_completed_stages

    out = _cards_folder(tmp_path)
    assert {"write_A", "write_B", "write_C"} <= scan_completed_stages(out)


def test_v62_legacy_standard_folder_still_reads(tmp_path, fake_document_final):
    from scripts.card_layout import detect_mode
    from scripts.check_quality import run_quality_check
    from scripts.export_notion import _load_standard_sections
    from techdoc_core.qc.adapters import build_model
    from techdoc_core.qc.config import default_config

    out = tmp_path / "output"
    _w(out / "writer_state.json", {"schema_version": "0.1.0", "section_states": {}})
    _w(out / "document_draft.json", fake_document_final)
    assert detect_mode(out) == "standard"
    result = run_quality_check(out)
    assert result["mode"] == "standard" and "error" not in result
    model = build_model(tmp_path, default_config(tmp_path))  # qc standard 어댑터
    assert {"1.1.1", "2.1.1", "3.1.1"} <= set(model.cards)
    title, sections, _ = _load_standard_sections(out)  # notion 로드
    assert title == fake_document_final["title"] and sections


def test_v62_legacy_final_only_and_writer_state_only(tmp_path):
    from scripts.card_layout import detect_mode

    a = tmp_path / "a"
    _w(a / "document_final.json", {"title": "t", "sections": []})
    assert detect_mode(a) == "standard"
    b = tmp_path / "b"
    _w(b / "writer_state.json", {"section_states": {}})
    assert detect_mode(b) == "standard"  # 옛 동작 — writer_state만 있으면 standard


OUTPUT_DOCS = ("agents/techdoc-writer.md", "commands/techdoc.md", "commands/techdoc-write.md",
               "prompts/briefs/write.md", "prompts/section_write.md")
CARD_FORM = re.compile(r"cards/(?:<[^>\s]+>|\$\{?[A-Z_]+\}?|\{[^}\s]+\})_card\.json")
OLD_FORMS = ("sections/section_", "# TODO", "document_draft.json")


def _paragraphs(text: str) -> list[str]:
    return [p for p in re.split(r"\n\s*\n", text) if p.strip()]


def _is_legacy(par: str) -> bool:
    head = par.lstrip().lstrip(">-*# ").lstrip("*「 ")
    return head.startswith(LEGACY_MARK)


def test_v62_docs_name_one_output_form():
    for rel in OUTPUT_DOCS:
        t = (ROOT / rel).read_text(encoding="utf-8")
        assert CARD_FORM.search(t), f"{rel}: 산출에 cards/<card_id>_card.json 꼴이 없다"
        for par in _paragraphs(t):
            if _is_legacy(par):
                continue
            for old in OLD_FORMS:
                assert old not in par, f"{rel}: 옛 산출 꼴 「{old}」가 새 산출로 나옴 — {par[:80]!r}"


def test_v62_export_wiki_cards_only_message(tmp_path, capsys):
    from scripts.export_wiki import main

    out = _cards_folder(tmp_path)
    code = main(["--doc", str(out), "--vault", str(tmp_path / "vault"), "--create-vault"])
    assert code == 1
    err = capsys.readouterr().err
    assert "--webbook" in err
    assert not (tmp_path / "vault").exists()  # 쓰기 전에 멈춘다
