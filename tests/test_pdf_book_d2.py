"""F90 기대 점검 — 짝수 쪽·양끝 맞춤·시리즈 층 글자 크기 (v1.12-d2 fix round 1)."""
from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("pypdf", reason="pypdf 미설치")
import yaml
from pypdf import PdfReader, PdfWriter

from techdoc_core.design.tokens import load_tokens
from techdoc_core.qc.config import default_config
from techdoc_core.renderers import pdf_book as pb
from techdoc_core.renderers.pdf_book import load_pdf_profile


def _odd_pdf(path: Path, n: int = 5) -> Path:
    w = PdfWriter()
    for _ in range(n):
        w.add_blank_page(width=420, height=595)
    with open(path, "wb") as f:
        w.write(f)
    return path


def test_f90_even_total_pages_pads_one_blank(tmp_path):
    src = _odd_pdf(tmp_path / "s.pdf")
    h = "sha256:" + "ab" * 32
    assert pb.finalize_pdf(src, tmp_path / "a.pdf", title="t", outline=[], front_pages=0,
                           source_hash=h, even_total_pages=True) is True
    assert len(PdfReader(tmp_path / "a.pdf").pages) == 6
    assert pb.finalize_pdf(src, tmp_path / "b.pdf", title="t", outline=[], front_pages=0,
                           source_hash=h) is False
    assert len(PdfReader(tmp_path / "b.pdf").pages) == 5
    even = _odd_pdf(tmp_path / "e.pdf", 4)
    assert pb.finalize_pdf(even, tmp_path / "c.pdf", title="t", outline=[], front_pages=0,
                           source_hash=h, even_total_pages=True) is False


def test_f90_even_total_pages_profile_keys():
    assert load_pdf_profile("methodology").even_total_pages is True
    assert load_pdf_profile("tech_report").even_total_pages is False
    assert "even_pad" in pb.PdfReport.__dataclass_fields__


def test_f90_even_total_pages_rejects_non_bool(tmp_path):
    p = tmp_path / "pdf_profile.yaml"
    p.write_text("schema: techdoc-pdf-profile/1\neven_total_pages: 1\n", encoding="utf-8")
    with pytest.raises(ValueError):
        pb.read_pdf_profile(p)


def test_f90_justified_body_keeps_korean_word_break():
    css = (Path(pb.__file__).parent / "assets" / "print.css").read_text(encoding="utf-8")
    rule = next(r for r in css.split("}") if ".article p" in r and "text-align:justify" in r)
    assert "word-break:keep-all" in rule


def test_f90_series_layer_tokens_can_set_book_sizes(tmp_path):
    """본체 토큰은 9.5/8.5pt(가독성 결정) — 시리즈 층 토큰이 시리즈 관례 9/8pt로 덮을 수 있다."""
    base = load_tokens(theme="light")
    assert (base.pt("print.size.small"), base.pt("print.size.note")) == (9.5, 8.5)
    cfg = default_config(tmp_path)
    cfg.series = tmp_path / "series"
    cfg.series.mkdir()
    rows = [{"name": n, "value": v, "unit": "pt", "class": "readability", "why": "시리즈 관례",
             "override": True} for n, v in (("print.size.small", 9), ("print.size.note", 8))]
    (cfg.series / "tokens.yaml").write_text(
        yaml.safe_dump({"schema": "techdoc-tokens/1", "tokens": rows}, allow_unicode=True),
        encoding="utf-8")
    t = load_tokens(cfg, theme="light")
    assert (t.pt("print.size.small"), t.pt("print.size.note")) == (9, 8)
