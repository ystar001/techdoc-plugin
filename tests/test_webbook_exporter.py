"""WebbookExporter 테스트 (v1.9.0 워크스트림 A — F52 A2).

카드 JSON 디렉토리 → file:// 정적 다중 페이지 HTML 웹북 (index + Part 페이지 + assets).
"""
import json
import re
import sys
from pathlib import Path

import pytest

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


# ── v1.12-a3 (F92): 렌더러 디자인 값은 토큰에서만 — 이전 출력과 같은지 스냅숏 대조 ──
_A3 = Path(__file__).resolve().parent / "fixtures" / "design_a3"
_STRUCT_VARS = {"sb", "radius", "mono", "sans", "serif"}


def _book_css(tmp_path, theme, **kw):
    cards = tmp_path / f"cards-{theme}"
    cards.mkdir(exist_ok=True)
    _write_card(cards, "1.1", "제목", "본문.")
    out = tmp_path / f"wb-{theme}"
    WebbookExporter().export(cards, out, theme=theme, **kw)
    return (out / "assets" / "webbook.css").read_text(encoding="utf-8")


@pytest.mark.parametrize("theme", ["light", "green", "premium", "slate"])
def test_theme_css_values_unchanged(tmp_path, theme):
    """F92 — 토큰화 뒤에도 테마 4종의 CSS 변수 값이 a3 이전 스냅숏과 같다(Review Focus 1)."""
    snap = json.loads((_A3 / "theme_css_vars.json").read_text(encoding="utf-8"))[theme]
    css = _book_css(tmp_path, theme)
    got = {k: v.strip() for k, v in re.findall(r"--([a-z0-9-]+):([^;]+);", css)
           if not k.startswith("tok-") and k not in _STRUCT_VARS and not k.startswith("cv-")}
    assert got == snap


@pytest.mark.parametrize("theme", ["light", "slate"])
def test_struct_css_resolves_to_previous(tmp_path, theme):
    """F92 — 구조·표지 CSS의 var(--tok-*)를 토큰 값으로 풀면 a3 이전 글과 바이트 같다."""
    css = _book_css(tmp_path, theme)
    toks = dict(re.findall(r"(--tok-[a-z0-9-]+): ([^;\n]+);", css))
    start = css.index(":root{--sb:")
    resolved = re.sub(r"var\((--tok-[a-z0-9-]+)\)", lambda m: toks[m.group(1)], css[start:])
    assert resolved == (_A3 / "struct_pre_a3.css").read_text(encoding="utf-8")


def test_webbook_css_deterministic(tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    a = _book_css(tmp_path / "a", "light")
    b = _book_css(tmp_path / "b", "light")
    assert a == b and "--tok-" in a


def test_cover_unchanged_after_tokens():
    """F92 — 표지 팔레트가 토큰(cover.*)으로 옮겨도 같은 설계 → 같은 표지 HTML 해시(34250be)."""
    import hashlib

    from techdoc_core.renderers.webbook_cover import render_cover_page, resolve_cover

    snap = json.loads((_A3 / "cover_hashes.json").read_text(encoding="utf-8"))
    labels = ["기술 개요", "사례 분석", "토양 관수", "데이터 플랫폼"]
    for key, row in snap.items():
        spec = resolve_cover(row["spec"], "로봇 설계 자동화 보고서", labels)
        html = render_cover_page(spec, title="로봇 설계 자동화 보고서", head='<meta charset="utf-8">',
                                 first_url="1/1.1.html", logo_src="assets/logo.png")
        assert hashlib.sha256(html.encode("utf-8")).hexdigest() == row["sha256"], key


def test_webbook_tokens_from_project_layer(tmp_path, monkeypatch):
    """F92 층 — 프로젝트(시리즈) 층 토큰이 웹북에 반영되고, --theme 없으면 설정 design.theme."""
    import yaml

    from scripts.render import main

    proj = tmp_path / "proj"
    proj.mkdir()
    (proj / "techdoc.project.yaml").write_text("design:\n  theme: slate\n  tokens: t.yaml\n",
                                               encoding="utf-8")
    (proj / "t.yaml").write_text(yaml.safe_dump({"schema": "techdoc-tokens/1", "tokens": [
        {"name": "web.layout.sidebar_w", "value": 320, "unit": "px", "class": "readability",
         "why": "긴 편 이름"}]}), encoding="utf-8")
    cards = tmp_path / "cards"
    cards.mkdir()
    _write_card(cards, "1.1", "제목", "본문.")
    out = tmp_path / "wb"
    monkeypatch.setattr(sys, "argv", ["render", "--webbook", "--cards-dir", str(cards),
                                      "--project", str(proj), "-o", str(out)])
    assert main() == 0
    css = (out / "assets" / "webbook.css").read_text(encoding="utf-8")
    assert "--tok-web-layout-sidebar-w: 320px;" in css
    assert "--ink:#111318" in css  # slate (설정 테마)


# ── F83 부분 대응 (③) — md 왕복 웹북의 부 순서·라벨 ─────────────────────────────
def _md(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_f83_from_md_roman_part_order(tmp_path):
    md_dir = tmp_path / "md"
    _md(md_dir / "Part-III_셋" / "III.1.md", "# III.1 — 셋째 부\n\n셋.")
    _md(md_dir / "Part-II_둘" / "II.1.md", "# II.1 — 둘째 부\n\n둘.")
    _md(md_dir / "Part-I_하나" / "s" / "1.10.md", "# 1.10 — 열째\n\n열.")
    _md(md_dir / "Part-I_하나" / "s" / "1.2.md", "# 1.2 — 둘째\n\n둘.")
    out = tmp_path / "wb"
    WebbookExporter().export_md_dir(md_dir, out)
    contents = (out / "contents.html").read_text(encoding="utf-8")
    # 문자열 정렬이면 Part-III_ < Part-II_ < Part-I_, 1.10 < 1.2 — 자연 정렬로 바로잡는다
    order = [contents.index(s) for s in ("1.2.html", "1.10.html", "II.1.html", "III.1.html")]
    assert order == sorted(order)
    # 쪽 넘김(다음 쪽)도 같은 순서
    first = (out / "Part-I_하나" / "s" / "1.2.html").read_text(encoding="utf-8")
    assert "1.10.html" in first


def test_f83_from_md_labels_from_config(tmp_path):
    routing = {"parts": [
        {"key": "p2", "pattern": r"^II\.", "dir": "Part-II_둘", "label": "제2부 운용"},
        {"key": "p1", "pattern": r"^I\.", "dir": "Part-I_하나", "label": "제1부 설계"},
    ]}
    md_dir = tmp_path / "md"
    _md(md_dir / "Part-I_하나" / "I.1.md", "# I.1 — 하나\n\n가.")
    _md(md_dir / "Part-II_둘" / "II.1.md", "# II.1 — 둘\n\n나.")
    _md(md_dir / "Part-기타" / "Z.1.md", "# Z.1 — 기타\n\n다.")
    out = tmp_path / "wb"
    WebbookExporter(routing).export_md_dir(md_dir, out)
    contents = (out / "contents.html").read_text(encoding="utf-8")
    # 라벨은 config label, 없으면 폴더 이름 / 순서는 config 순서(p2 먼저) → 그 밖
    labels = re.findall(r'class="plabel">([^<]*)<', contents)
    assert labels == ["제2부 운용", "제1부 설계", "Part-기타"]
