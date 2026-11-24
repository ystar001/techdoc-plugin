"""WebbookExporter 테스트 (v1.9.0 워크스트림 A — F52 A2).

카드 JSON 디렉토리 → file:// 정적 다중 페이지 HTML 웹북 (index + Part 페이지 + assets).
"""
import json
import sys

from techdoc_core.renderers.webbook import WebbookExporter


def _write_card(d, cid, title, body, formal_section=False):
    card = {"card_id": cid, "title": title, "sections": {"s1": {"body": body}}}
    if formal_section:
        card["formal_section"] = True
    (d / f"{cid}_card.json").write_text(json.dumps(card, ensure_ascii=False), encoding="utf-8")


def test_export_produces_index_and_pages(tmp_path):
    """A2 — index.html + Part 페이지 생성, index가 페이지로 링크."""
    cards = tmp_path / "cards"
    cards.mkdir()
    _write_card(cards, "1.1", "기술 개요", "이것은 1.1 본문 내용이다.")
    _write_card(cards, "2.1", "프로젝트 개요", "이것은 2.1 본문 내용이다.")
    out = tmp_path / "webbook"

    stats = WebbookExporter().export(cards, out, title="테스트 보고서")

    assert (out / "index.html").exists()
    index_html = (out / "index.html").read_text(encoding="utf-8")
    assert "테스트 보고서" in index_html
    # 두 카드 페이지가 존재하고 index에서 링크된다
    pages = list(out.rglob("*.html"))
    assert len(pages) >= 3  # index + 2 페이지
    assert stats["pages"] == 2
    # 페이지 본문이 렌더된다
    all_page_text = "\n".join(p.read_text(encoding="utf-8") for p in pages if p.name not in ("index.html", "contents.html"))
    assert "1.1 본문 내용" in all_page_text and "2.1 본문 내용" in all_page_text


def test_export_merges_split_cards(tmp_path):
    """A2 — split 카드(2.1.L1/L2)는 parent(2.1) 1페이지로 병합."""
    cards = tmp_path / "cards"
    cards.mkdir()
    _write_card(cards, "3.1.L1", "분할 상", "상 파트 본문.")
    _write_card(cards, "3.1.L2", "분할 하", "하 파트 본문.")
    out = tmp_path / "webbook"

    stats = WebbookExporter().export(cards, out)

    assert stats["pages"] == 1  # 병합
    pages = [p for p in out.rglob("*.html") if p.name not in ("index.html", "contents.html")]
    merged = pages[0].read_text(encoding="utf-8")
    assert "상 파트 본문" in merged and "하 파트 본문" in merged


def test_theme_selection_changes_palette(tmp_path):
    """디자인 테마 선택 — premium·light가 서로 다른 CSS 팔레트."""
    cards = tmp_path / "cards"
    cards.mkdir()
    _write_card(cards, "1.1", "제목", "본문.")
    sp = WebbookExporter().export(cards, tmp_path / "p", theme="premium")
    sl = WebbookExporter().export(cards, tmp_path / "l", theme="light")
    assert sp["theme"] == "premium" and sl["theme"] == "light"
    css_p = (tmp_path / "p" / "assets" / "webbook.css").read_text(encoding="utf-8")
    css_l = (tmp_path / "l" / "assets" / "webbook.css").read_text(encoding="utf-8")
    assert css_p != css_l
    assert "#0e9384" in css_p  # premium 티일
    assert "#2f5fe0" in css_l  # light 네이비


def test_theme_default_is_neutral_light(tmp_path):
    """기본 테마 = light(중립) — 한 기관의 색이 모든 문서의 기본이 되지 않게(E18 6)."""
    cards = tmp_path / "cards"
    cards.mkdir()
    _write_card(cards, "1.1", "제목", "본문.")
    out = tmp_path / "d"
    stats = WebbookExporter().export(cards, out)
    assert stats["theme"] == "light"
    css = (out / "assets" / "webbook.css").read_text(encoding="utf-8")
    assert "#2f5fe0" in css and "#147646" not in css
    assert (out / "index.html").is_file()  # 기본값으로도 렌더된다
    assert "본문." in "".join(p.read_text(encoding="utf-8") for p in out.rglob("*.html"))


def test_theme_green_and_classic_alias(tmp_path):
    """그린 테마는 green — 옛 이름 classic은 별칭으로 받아 green으로(하위 호환)."""
    cards = tmp_path / "cards"
    cards.mkdir()
    _write_card(cards, "1.1", "제목", "본문.")
    g = WebbookExporter().export(cards, tmp_path / "g", theme="green")
    c = WebbookExporter().export(cards, tmp_path / "c", theme="classic")
    assert g["theme"] == "green" and c["theme"] == "green"
    css_g = (tmp_path / "g" / "assets" / "webbook.css").read_text(encoding="utf-8")
    css_c = (tmp_path / "c" / "assets" / "webbook.css").read_text(encoding="utf-8")
    assert css_g == css_c and "#147646" in css_g and "#009e4d" in css_g


def test_theme_invalid_falls_back_to_default(tmp_path):
    cards = tmp_path / "cards"
    cards.mkdir()
    _write_card(cards, "1.1", "제목", "본문.")
    stats = WebbookExporter().export(cards, tmp_path / "o", theme="없는테마")
    css = (tmp_path / "o" / "assets" / "webbook.css").read_text(encoding="utf-8")
    assert stats["theme"] == "light" and "#2f5fe0" in css  # light 폴백


def test_render_cli_theme_choices_accept_classic_alias():
    """CLI --theme: 기본 light, green 선택지, classic은 별칭으로 계속 받는다."""
    import os
    import subprocess
    from pathlib import Path
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    r = subprocess.run([sys.executable, "-m", "scripts.render", "--help"],
                       capture_output=True, text=True, encoding="utf-8", env=env,
                       cwd=Path(__file__).resolve().parent.parent)
    assert r.returncode == 0
    assert "green" in r.stdout and "classic" in r.stdout and "light" in r.stdout


def test_cover_branding_institutions_subtitle(tmp_path):
    """표지 브랜딩 — 기관 배지·영문 부제가 표지에 렌더(전 테마 공통)."""
    cards = tmp_path / "cards"
    cards.mkdir()
    _write_card(cards, "1.1", "제목", "본문.")
    out = tmp_path / "wb"
    WebbookExporter().export(cards, out, subtitle="How to Monitor Crop Growth",
                             institutions=["가나시청", "가나기술센터", "가나산업사업단"])
    idx = (out / "index.html").read_text(encoding="utf-8")
    assert "How to Monitor Crop Growth" in idx
    assert "가나시청" in idx and "가나기술센터" in idx and "가나산업사업단" in idx


def test_cover_logo_copied_and_referenced(tmp_path):
    """표지 로고 — 이미지가 assets로 복사되고 표지에서 참조."""
    logo = tmp_path / "brand.png"
    logo.write_bytes(b"\x89PNG\r\n\x1a\n")
    cards = tmp_path / "cards"
    cards.mkdir()
    _write_card(cards, "1.1", "제목", "본문.")
    out = tmp_path / "wb"
    WebbookExporter().export(cards, out, logo=str(logo))
    assert (out / "assets" / "logo.png").exists()
    assert 'cover-logo' in (out / "index.html").read_text(encoding="utf-8")


def test_export_writes_css_asset(tmp_path):
    """A2 — assets/webbook.css 생성."""
    cards = tmp_path / "cards"
    cards.mkdir()
    _write_card(cards, "1.1", "제목", "본문.")
    out = tmp_path / "webbook"

    WebbookExporter().export(cards, out)

    assert (out / "assets" / "webbook.css").exists()


def test_webbook_localizes_terms(tmp_path):
    """F29 — term_map으로 영문 용어를 한글화하여 렌더."""
    cards = tmp_path / "cards"
    cards.mkdir()
    _write_card(cards, "1.1", "State Vector 개요", "The State Vector holds GDD daily.")
    out = tmp_path / "wb"

    WebbookExporter().export(cards, out, term_map={"State Vector": "상태벡터", "GDD": "생육도일"})

    page = next(
        p for p in out.rglob("*.html") if p.name not in ("index.html", "contents.html")
    ).read_text(encoding="utf-8")
    assert "상태벡터" in page and "생육도일" in page
    assert "State Vector" not in page


def test_webbook_renders_formal_blocks(tmp_path):
    """F32 — formal_blocks(파라미터 표준표 등)가 웹북 페이지에 정형 박스로 렌더."""
    cards = tmp_path / "cards"
    cards.mkdir()
    card = {
        "card_id": "5.1", "title": "방법론",
        "sections": {"s1": {"body": "본문 설명."}},
        "formal_blocks": {"param_table": {"columns": ["param", "value"], "rows": [["Kc", "1.15"]]}},
    }
    (cards / "5.1_card.json").write_text(json.dumps(card, ensure_ascii=False), encoding="utf-8")
    out = tmp_path / "wb"

    WebbookExporter().export(cards, out)

    page = next(
        p for p in out.rglob("*.html") if p.name not in ("index.html", "contents.html")
    ).read_text(encoding="utf-8")
    assert "파라미터 표준표" in page and "Kc" in page


def test_variant_general_excludes_formal_cards(tmp_path):
    """F36·F43 — variant='general'은 formal_section 카드를 제외, 'full'은 전부 포함."""
    cards = tmp_path / "cards"
    cards.mkdir()
    _write_card(cards, "1.1", "일반 개요", "일반 본문.")
    _write_card(cards, "1.2", "SW 정형 사양", "정형 본문.", formal_section=True)

    full = WebbookExporter().export(cards, tmp_path / "full", variant="full")
    general = WebbookExporter().export(cards, tmp_path / "general", variant="general")

    assert full["pages"] == 2
    assert general["pages"] == 1  # formal 카드 제외


def test_cover_shows_version_and_edition_badge(tmp_path):
    """F43 — 표지에 문서 버전·판본 배지 표시."""
    cards = tmp_path / "cards"
    cards.mkdir()
    _write_card(cards, "1.1", "제목", "본문.")
    out = tmp_path / "wb"

    WebbookExporter().export(cards, out, version="v3.0", edition="전문가판")

    index = (out / "index.html").read_text(encoding="utf-8")
    assert "v3.0" in index and "전문가판" in index


def test_export_md_dir_round_trip(tmp_path):
    """F51 — 편집된 md 디렉토리(--tree 중간물)에서 웹북 재렌더."""
    md_dir = tmp_path / "md"
    (md_dir / "Part-본문").mkdir(parents=True)
    (md_dir / "Part-본문" / "1.1.md").write_text(
        "# 1.1 편집한 제목\n\n사용자가 편집한 본문 [REF-0001].\n\n- 첫째 항목\n- 둘째 항목",
        encoding="utf-8",
    )
    out = tmp_path / "wb"

    stats = WebbookExporter().export_md_dir(md_dir, out, title="편집본")

    assert (out / "index.html").exists()
    assert (out / "Part-본문" / "1.1.html").exists()
    page = (out / "Part-본문" / "1.1.html").read_text(encoding="utf-8")
    assert "사용자가 편집한 본문" in page and "<li>첫째 항목</li>" in page
    assert stats["pages"] == 1


def test_render_cli_webbook_from_md(tmp_path, monkeypatch):
    """F51 — `render --webbook --from-md <md_dir>`."""
    from scripts.render import main

    md_dir = tmp_path / "md"
    (md_dir / "Part-A").mkdir(parents=True)
    (md_dir / "Part-A" / "2.1.md").write_text("# 2.1 제목\n\n본문.", encoding="utf-8")
    out = tmp_path / "wb"
    monkeypatch.setattr(
        sys, "argv",
        ["render", "--webbook", "--from-md", str(md_dir), "-o", str(out)],
    )
    assert main() == 0
    assert (out / "index.html").exists()


def test_render_cli_webbook(tmp_path, monkeypatch):
    """A3 — `render --webbook --cards-dir …`가 웹북을 생성."""
    from scripts.render import main

    cards = tmp_path / "cards"
    cards.mkdir()
    _write_card(cards, "1.1", "제목", "본문 내용.")
    out = tmp_path / "wb"
    monkeypatch.setattr(
        sys, "argv",
        ["render", "--webbook", "--cards-dir", str(cards), "-o", str(out)],
    )
    assert main() == 0
    assert (out / "index.html").exists()
