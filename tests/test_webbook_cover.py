"""웹북 책 표지 (v1.12) — 첫 페이지는 표지만(본문·목차·사이드바 없음), 내용에 맞춘 디자인."""
import json
import os
import re
import xml.etree.ElementTree as ET

import pytest

from techdoc_core.renderers.webbook import WebbookExporter
from techdoc_core.renderers.webbook_cover import (
    COVER_LAYOUTS,
    COVER_MOTIFS,
    CoverSpecError,
    contrast_ratio,
    cover_art_svg,
    load_cover_spec,
    resolve_cover,
    suggest_cover,
)


def _write_card(d, cid, title, body):
    card = {"card_id": cid, "title": title, "sections": {"s1": {"body": body}}}
    (d / f"{cid}_card.json").write_text(json.dumps(card, ensure_ascii=False), encoding="utf-8")


def _book(tmp_path, **kw):
    cards = tmp_path / "cards"
    cards.mkdir()
    _write_card(cards, "1.1", "기술 개요", "본문 하나.")
    _write_card(cards, "2.1", "사례 분석", "본문 둘.")
    out = tmp_path / "wb"
    WebbookExporter().export(cards, out, title="로봇 설계 자동화", **kw)
    return out


def test_index_is_cover_only_no_sidebar_no_contents(tmp_path):
    out = _book(tmp_path)
    idx = (out / "index.html").read_text(encoding="utf-8")
    assert "로봇 설계 자동화" in idx
    assert 'class="sidebar"' not in idx and "part-row" not in idx
    assert "본문 하나" not in idx and "기술 개요" not in idx  # 내용·목차 없음
    assert 'class="book-cover' in idx and "<svg" in idx
    assert 'href="contents.html"' in idx


def test_contents_page_lists_all_pages(tmp_path):
    out = _book(tmp_path)
    toc = (out / "contents.html").read_text(encoding="utf-8")
    assert "기술 개요" in toc and "사례 분석" in toc
    assert 'href="index.html"' in toc  # 표지로 돌아가기


def test_sidebar_links_contents_and_first_page_prev_is_contents(tmp_path):
    out = _book(tmp_path)
    pages = sorted(p for p in out.rglob("*.html") if p.parent != out)
    first = pages[0].read_text(encoding="utf-8")
    assert 'href="../contents.html"' in first
    assert re.search(r'class="prev" href="\.\./contents\.html"', first)


@pytest.mark.parametrize("title,labels,motif", [
    ("AI 기반 CAD 설계 자동화", ["로봇 설계", "기구 해석"], "blueprint"),
    ("토양 수분과 작물 생육", ["관수", "지형"], "contour"),
    ("데이터 플랫폼 구축", ["딥러닝", "네트워크"], "network"),
    ("배터리 에너지 저장", ["전력 변환"], "wave"),
    ("위성 궤도 설계", ["우주 환경"], "orbit"),
    ("신소재 분자 구조", ["화학 합성", "바이오"], "lattice"),
    ("반도체 칩 회로", ["전자 회로"], "circuit"),
    ("정책 시장 동향", ["경제 효과", "산업 전망"], "strata"),
])
def test_suggest_cover_picks_motif_from_content(title, labels, motif):
    assert suggest_cover(title, labels)["motif"] == motif


def test_suggest_cover_unknown_topic_is_deterministic():
    a = suggest_cover("무제", [])
    assert a == suggest_cover("무제", []) and a["motif"] in COVER_MOTIFS
    assert a["layout"] in COVER_LAYOUTS


@pytest.mark.parametrize("motif", COVER_MOTIFS)
def test_each_motif_is_valid_svg_and_seeded(motif):
    a = cover_art_svg(motif, 7)
    ET.fromstring(a)  # 올바른 XML
    assert a == cover_art_svg(motif, 7)
    assert a != cover_art_svg(motif, 8)
    assert "#" not in re.sub(r'xmlns="[^"]+"', "", a)  # 색은 CSS 변수로만(팔레트 교체 가능)
    assert len(re.findall(r"<(path|circle|line|ellipse|polyline|rect)\b", a)) >= 12


def test_load_cover_spec_validates(tmp_path):
    p = tmp_path / "cover.json"
    p.write_text(json.dumps({"motif": "volcano"}), encoding="utf-8")
    with pytest.raises(CoverSpecError, match="motif"):
        load_cover_spec(p)
    p.write_text(json.dumps({"palette": {"bg": "green"}}), encoding="utf-8")
    with pytest.raises(CoverSpecError, match="palette"):
        load_cover_spec(p)
    p.write_text(json.dumps({"layout": "split", "tagline": "한 줄"}), encoding="utf-8")
    assert load_cover_spec(p)["layout"] == "split"


def test_resolve_cover_fixes_low_contrast_text():
    spec = resolve_cover({"palette": {"bg": "#101010", "fg": "#202020"}}, "제목", [])
    assert contrast_ratio(spec["palette"]["fg"], spec["palette"]["bg"]) >= 4.5


def test_resolve_cover_spec_overrides_suggestion_and_keeps_rest():
    spec = resolve_cover({"motif": "orbit", "tagline": "핵심 한 줄"}, "토양 수분", [])
    assert spec["motif"] == "orbit" and spec["tagline"] == "핵심 한 줄"
    assert spec["layout"] in COVER_LAYOUTS and spec["palette"]["bg"].startswith("#")


def test_cover_spec_rendered_with_tagline_authors_and_layout(tmp_path):
    out = _book(tmp_path, cover={"layout": "split", "motif": "network", "eyebrow": "기술 분석",
                                 "tagline": "설계를 데이터로", "authors": ["홍길동"]})
    idx = (out / "index.html").read_text(encoding="utf-8")
    assert "layout-split" in idx and "motif-network" in idx
    assert "설계를 데이터로" in idx and "홍길동" in idx and "기술 분석" in idx


def test_cover_palette_theme_follows_theme_variables(tmp_path):
    out = _book(tmp_path, cover={"palette": "theme"})
    idx = (out / "index.html").read_text(encoding="utf-8")
    assert "--cv-bg:var(--ink)" in idx


def test_long_title_gets_smaller_type(tmp_path):
    cards = tmp_path / "cards"
    cards.mkdir()
    _write_card(cards, "1.1", "가", "나")
    out = tmp_path / "wb"
    WebbookExporter().export(cards, out, title="아주 긴 제목이 들어가는 기술보고서의 표지 글자 크기 조정 확인")
    assert re.search(r"title-x?long", (out / "index.html").read_text(encoding="utf-8"))


def test_cli_cover_option(tmp_path):
    import subprocess
    import sys
    from pathlib import Path
    cards = tmp_path / "cards"
    cards.mkdir()
    _write_card(cards, "1.1", "가", "나")
    spec = tmp_path / "cover.json"
    spec.write_text(json.dumps({"tagline": "명령줄 표지", "layout": "band"}, ensure_ascii=False),
                    encoding="utf-8")
    out = tmp_path / "wb"
    r = subprocess.run([sys.executable, "-m", "scripts.render", "--webbook", "--cards-dir",
                        str(cards), "-o", str(out), "--cover", str(spec)],
                       capture_output=True, text=True, encoding="utf-8",
                       env={**os.environ, "PYTHONIOENCODING": "utf-8"},
                       cwd=Path(__file__).resolve().parent.parent)
    assert r.returncode == 0, r.stderr
    assert "표지 " in r.stdout
    idx = (out / "index.html").read_text(encoding="utf-8")
    assert "명령줄 표지" in idx and "layout-band" in idx


def test_cover_image_replaces_generated_art(tmp_path):
    img = tmp_path / "art.png"
    img.write_bytes(b"\x89PNG\r\n\x1a\n")
    out = _book(tmp_path, cover={"image": str(img)})
    idx = (out / "index.html").read_text(encoding="utf-8")
    assert (out / "assets" / "cover.png").exists() and 'src="assets/cover.png"' in idx
    assert "<svg" not in idx
