"""저자-연도 인용·참고문헌 쪽 (v1.12-c1 — F89 부분 대응·F80②·F83④, 설계 D5.2).

원고 표기 `[REF-xxx]`는 원고·IR에 그대로 두고, 렌더 때만 독자 표기 `(지은이, 연도)` 링크로 바꾼다.
markdown 변환 **전에** 인용을 자리표시로 바꿔 `[REF-012](16.5절)`가 링크로 삼켜지지 않게 한다(F80②).
"""
from __future__ import annotations

import hashlib
import html as _html
import json
import re
from pathlib import Path

import pytest

from techdoc_core.renderers.cite import CiteIndex, protect_refs, restore_refs
from techdoc_core.renderers.webbook import WebbookExporter
from techdoc_core.renderers.webbook_md2html import md_to_html

REFS = [
    {"id": "REF-001", "authors": ["Kim, C."], "year": 2020, "title": "Soil sensing",
     "source": "Elsevier", "venue": "Computers and Electronics in Agriculture",
     "url": "https://doi.org/10.1/abc", "excerpt": "첫 발췌 " * 200 + "발췌끝단"},
    {"id": "REF-002", "authors": ["Kim, C.", "Lee, Y."], "year": 2020, "title": "Irrigation",
     "source": "MDPI"},
    {"id": "REF-003", "authors": ["김철수", "이영희"], "year": 2020, "title": "관수 연구", "source": "학회"},
    {"id": "REF-004", "authors": ["Park, J.", "Choi, H.", "Jung, K."], "year": 2019,
     "title": "Drones", "source": "IEEE"},
    {"id": "REF-005", "authors": ["김철수", "이영희", "박민수"], "year": 2018, "title": "병해충",
     "source": "학회"},
    {"id": "REF-006", "authors": [], "institution": "농촌진흥청", "year": 2021,
     "title": "스마트팜 기술 보고서", "source": "농촌진흥청"},
    {"id": "REF-007", "authors": [], "institution": "World Bank", "year": 0,
     "title": "Climate-smart agriculture", "source": "World Bank"},
    {"id": "REF-008", "authors": ["홍길동"], "year": None, "title": "연도 없는 자료", "source": "기관"},
    {"id": "REF-009", "authors": ["Smith, A."], "year": 2022, "title": "Beta study", "source": "S"},
    {"id": "REF-010", "authors": ["Smith, A."], "year": 2022, "title": "Alpha study", "source": "S"},
    {"id": "REF-011", "authors": [], "year": 2023,
     "title": "Smart Farming Guide: Field Practice", "source": "Web"},
    {"id": "REF-012", "authors": ["Lee, Y."], "year": 2021, "title": "Sensors", "source": "S"},
    {"id": "REF-136", "authors": ["Brown, T."], "year": 2017, "title": "B1", "source": "S"},
    {"id": "REF-144", "authors": ["Green, P."], "year": 2016, "title": "G1", "source": "S"},
    {"id": "REF-205", "authors": ["Adams, R."], "year": 2015, "title": "R5", "source": "S"},
    {"id": "REF-206", "authors": ["Baker, R."], "year": 2015, "title": "R6", "source": "S"},
    {"id": "REF-207", "authors": ["Clark, R."], "year": 2015, "title": "R7", "source": "S"},
    {"id": "REF-208", "authors": ["Davis, R."], "year": 2015, "title": "R8", "source": "S"},
    {"id": "REF-852", "authors": ["Evans, Q."], "year": 2024, "title": "Q", "source": "S"},
    {"id": "REF-900", "authors": ["Unused, U."], "year": 2010, "title": "쓰이지 않는 문헌",
     "source": "S"},
]


def _write_reflist(path: Path, refs=REFS) -> Path:
    path.write_text(json.dumps({"total_refs": len(refs), "refs": refs}, ensure_ascii=False),
                    encoding="utf-8")
    return path


@pytest.fixture
def cite(tmp_path) -> CiteIndex:
    return CiteIndex.from_reference_list(_write_reflist(tmp_path / "reference_list.json"))


def _visible_text(html: str) -> str:
    """독자에게 보이는 글 — 스크립트·스타일을 빼고 태그를 지운 뒤 엔티티를 푼다."""
    html = re.sub(r"<(script|style)\b.*?</\1>", " ", html, flags=re.S | re.I)
    html = re.sub(r"</?(?:a|span|em|strong|code)\b[^>]*>", "", html)  # 인라인 태그는 글을 끊지 않음
    return _html.unescape(re.sub(r"<[^>]+>", " ", html))


# ── 본문 인용 꼴 ──────────────────────────────────────────────────
def test_f89_author_year_label_rules(cite):
    """F89 — APA 7 본문 인용: 1·2·3명 이상(영·한), 단체 지은이, 연도 미상, 같은 지은이·해, 여러 건."""
    assert cite.label(["REF-001"]) == "(Kim, 2020)"
    assert cite.label(["REF-002"]) == "(Kim & Lee, 2020)"
    assert cite.label(["REF-003"]) == "(김철수·이영희, 2020)"
    assert cite.label(["REF-004"]) == "(Park et al., 2019)"
    assert cite.label(["REF-005"]) == "(김철수 외, 2018)"
    assert cite.label(["REF-006"]) == "(농촌진흥청, 2021)"  # 단체 지은이(institution)
    assert cite.label(["REF-007"]) == "(World Bank, n.d.)"
    assert cite.label(["REF-008"]) == "(홍길동, 연도 미상)"
    # 같은 지은이·같은 해 — 참고문헌 정렬(제목 순) 순서로 a·b
    assert cite.label(["REF-010"]) == "(Smith, 2022a)"
    assert cite.label(["REF-009"]) == "(Smith, 2022b)"
    assert cite.label(["REF-009", "REF-010"]) == "(Smith, 2022a, 2022b)"
    # 여러 건은 `;`로, APA 순서(지은이 알파벳 → 한글)
    assert cite.label(["REF-003", "REF-002", "REF-001"]) == (
        "(Kim, 2020; Kim & Lee, 2020; 김철수·이영희, 2020)")
    # 지은이도 단체도 없으면 제목 앞부분
    assert cite.label(["REF-011"]) == "(“Smart Farming Guide”, 2023)"


def test_f89_et_al_collision_names_more_authors():
    """F89 — APA 8.18: 「et al.」 꼴이 같아지는 다른 지은이 목록은 갈라질 때까지 이름을 더 적는다.
    지은이 목록이 같으면(같은 지은이·같은 해) 제목 순 a·b."""
    refs = [
        {"id": "REF-101", "authors": ["Wang, A.", "Yang, B.", "Zhou, C."], "year": 2024, "title": "X"},
        {"id": "REF-102", "authors": ["Wang, A.", "Chen, D.", "Zhou, C."], "year": 2024, "title": "Y"},
        {"id": "REF-103", "authors": ["강마야", "이다영", "채종현"], "year": 2025, "title": "가"},
        {"id": "REF-104", "authors": ["강마야", "이다영", "황영모"], "year": 2025, "title": "나"},
        {"id": "REF-105", "authors": ["Lee, K.", "Park, M.", "Han, S."], "year": 2020, "title": "B"},
        {"id": "REF-106", "authors": ["Lee, K.", "Park, M.", "Han, S."], "year": 2020, "title": "A"},
    ]
    c = CiteIndex(refs)
    assert c.label(["REF-101"]) == "(Wang, Yang, et al., 2024)"
    assert c.label(["REF-102"]) == "(Wang, Chen, et al., 2024)"
    assert c.label(["REF-103"]) == "(강마야·이다영·채종현, 2025)"
    assert c.label(["REF-104"]) == "(강마야·이다영·황영모, 2025)"
    assert c.label(["REF-106"]) == "(Lee et al., 2020a)" and c.label(["REF-105"]) == "(Lee et al., 2020b)"


def test_f89_group_author_fields_setting(tmp_path):
    """단체 지은이 칸은 qc V68과 같은 설정 `extra.citation.group_author_fields`(기본 institution,
    []면 끈다 — 지은이 칸만 보는 문서 규약은 제목 앞부분을 쓴다)."""
    refs = [{"id": "REF-006", "authors": [], "institution": "농촌진흥청", "year": 2021,
             "title": "스마트팜 기술 보고서"}]
    assert CiteIndex(refs).label(["REF-006"]) == "(농촌진흥청, 2021)"
    assert CiteIndex(refs, group_author_fields=()).label(["REF-006"]) == (
        "(“스마트팜 기술 보고서”, 2021)")


def test_f89_excerpt_ref_mentions_become_citations(tmp_path):
    """F89 — 발췌 속 다른 문헌 번호(`REF-012`)도 독자 표기로 — 참고문헌 쪽에 REF 글자 0."""
    refs = [dict(r) for r in REFS]
    refs[0]["excerpt"] = "앞선 측정(REF-012)과 같고, 목록 밖 REF-900과도 비슷하다."
    c = CiteIndex(refs).subset(["REF-001", "REF-012"])
    html = c.references_html(c.by_id)
    text = _visible_text(html)
    assert "REF-" not in text
    assert "앞선 측정(Lee, 2021)과" in text and 'href="#ref-012"' in html
    assert "Unused(2010)" in text  # 쪽에 없는 문헌은 링크 없이 표기만


def test_f89_label_forms_in_markdown(cite):
    """F89 — 원고 꼴별 독자 표기: 괄호 인용·서술형(조사 맞춤)·번호 뒤 출처 설명."""
    html, _ = md_to_html("효과가 있다 [REF-001][REF-012].", refs_href="r.html", cite=cite)
    text = _visible_text(html)
    assert "효과가 있다 (Kim, 2020; Lee, 2021)." in text
    html, _ = md_to_html("REF-006은 지침을 냈고 REF-012는 측정했다.", refs_href="r.html", cite=cite)
    text = _visible_text(html)
    assert "농촌진흥청(2021)은 지침을 냈고 Lee(2021)는 측정했다." in text
    html, _ = md_to_html("앞선 연구(REF-001)와 같다.", refs_href="r.html", cite=cite)
    assert "앞선 연구(Kim, 2020)와 같다." in _visible_text(html)


# ── F80② ─────────────────────────────────────────────────────────
def test_f80_ref_followed_by_paren_not_link(cite):
    """F80② — `[REF-852](16.5절)`은 인라인 링크가 아니다: 죽은 링크·중첩 `<a>` 없음."""
    md = "참여해야 합니다 [REF-852](16.5절).\n"
    for kw in ({"cite": cite}, {"cite": None}):
        html, _ = md_to_html(md, refs_href="../references.html", **kw)
        assert 'href="16.5절"' not in html
        assert not re.search(r"<a\b[^>]*>(?:(?!</a>).)*<a\b", html, re.S)  # 중첩 a 없음
        assert "(16.5절)" in _visible_text(html)
    html, _ = md_to_html(md, refs_href="../references.html", cite=cite)
    assert "(Evans, 2024)(16.5절)" in _visible_text(html)
    assert 'href="../references.html#ref-852"' in html
    # 변환은 렌더 때만 — 원고 md는 그대로
    assert md == "참여해야 합니다 [REF-852](16.5절).\n"


def test_f80_range_and_list_forms(cite):
    """F80② — 범위 `REF-205~208`·줄여 쓴 목록 `REF-136·144`·대괄호 목록을 모두 인용으로."""
    html, _ = md_to_html("여러 연구 [REF-205~208]가 있다.", refs_href="r.html", cite=cite)
    assert "(Adams, 2015; Baker, 2015; Clark, 2015; Davis, 2015)" in _visible_text(html)
    for n in (205, 206, 207, 208):
        assert f'href="r.html#ref-{n}"' in html
    html, _ = md_to_html("범위 REF-205~REF-208 참조.", refs_href="r.html", cite=cite)
    assert "ref-206" in html and "ref-208" in html
    html, _ = md_to_html("두 연구 [REF-136·144].", refs_href="r.html", cite=cite)
    assert "(Brown, 2017; Green, 2016)" in _visible_text(html)
    html, _ = md_to_html("REF-136·144가 보고했다.", refs_href="r.html", cite=cite)
    text = _visible_text(html)
    assert "Brown(2017)" in text and "Green(2016)" in text
    html, _ = md_to_html("묶음 [REF-001, REF-012] 끝.", refs_href="r.html", cite=cite)
    assert "(Kim, 2020; Lee, 2021)" in _visible_text(html)
    for h in (html,):
        assert not re.search(r"REF-\d", _visible_text(h))


def test_protect_restore_round_trip(cite):
    """자리표시는 markdown이 건드리지 않는 꼴이고, 코드 span·펜스 안 REF는 그대로 둔다."""
    md = "본문 [REF-001] 과 `REF-002` 코드.\n\n```\nREF-003 원문\n```\n"
    protected, tokens = protect_refs(md)
    assert "[REF-001]" not in protected and "`REF-002`" in protected and "REF-003 원문" in protected
    assert len(tokens) == 1
    out = restore_refs(protected, tokens, cite, "r.html")
    assert "(<a" in out and "Kim, 2020" in out


def test_heading_with_ref_keeps_heading_id(cite):
    """헤딩 속 인용 — 헤딩 id는 자리표시 없이 변환하던 때와 같고, 자리표시 글자가 남지 않는다."""
    import markdown

    src = "## 결론 [REF-001]\n\n본문."
    before = re.search(r'id="([^"]*)"', markdown.Markdown(extensions=["toc"]).convert(src)).group(1)
    html, toc = md_to_html(src, refs_href="r.html", cite=cite)
    assert "citetok" not in html.lower()
    assert f'id="{before}"' in html
    assert toc[0][1] == "결론 (Kim, 2020)"


def test_unknown_ref_kept_and_reported(cite):
    """목록에 없는 번호는 지어내지 않고(링크 없음) 번호도 보이지 않는 「[출처 미확인]」 표지 —
    missing에 기록해 보고하고, 렌더 앞 게이트(c2)가 잡는다 (리뷰 1차)."""
    html, _ = md_to_html("없는 문헌 [REF-999](1.2절).", refs_href="r.html", cite=cite)
    text = _visible_text(html)
    assert "[출처 미확인](1.2절)" in text and "REF-" not in text and 'href="1.2절"' not in html
    assert "REF-999" in cite.missing


# ── 웹북 — 참고문헌 쪽 ────────────────────────────────────────────
def _card(d: Path, cid: str, title: str, body: str) -> None:
    card = {"card_id": cid, "title": title, "sections": {"s1": {"title": "개요", "body": body}}}
    (d / f"{cid}_card.json").write_text(json.dumps(card, ensure_ascii=False), encoding="utf-8")


BODY_1 = ("토양 수분 연구가 있다 [REF-001]. 참여해야 합니다 [REF-852](16.5절).\n\n"
          "| 구분 | 근거 |\n|---|---|\n| 관수 | REF-012 |\n\n"
          "REF-006은 지침을 냈다. 여러 연구 [REF-205~208]와 [REF-136·144].")
BODY_2 = "같은 지은이 [REF-009][REF-010]. 한글 [REF-003]. 단체 [REF-007]."


def _build(tmp_path: Path, name: str = "wb", **kw) -> Path:
    cards = tmp_path / "cards"
    if not cards.exists():
        cards.mkdir()
        _card(cards, "1.1", "첫 장", BODY_1)
        _card(cards, "1.2", "둘째 장", BODY_2)
    reflist = tmp_path / "reference_list.json"
    if not reflist.exists():
        _write_reflist(reflist)
    out = tmp_path / name
    WebbookExporter().export(cards, out, refs=reflist, **kw)
    return out


def _html_pages(out: Path) -> dict[str, str]:
    return {p.relative_to(out).as_posix(): p.read_text(encoding="utf-8")
            for p in sorted(out.rglob("*.html"))}


def test_f89_ref_code_hidden_in_html(tmp_path):
    """F89 — 렌더 HTML 본문 글에 `REF-\\d` 0 (쪽·목차·참고문헌·검색 색인 모두)."""
    out = _build(tmp_path)
    pages = _html_pages(out)
    assert "references.html" in pages
    for rel, html in pages.items():
        assert not re.search(r"REF-\d", _visible_text(html)), rel
    for js in sorted((out / "assets" / "search").glob("*.js")):
        assert not re.search(r"REF-\d", js.read_text(encoding="utf-8")), js.name


def test_f89_every_cite_links_to_reference_anchor(tmp_path):
    """F89 — 모든 인용 링크가 참고문헌 쪽의 실제 앵커로 간다."""
    out = _build(tmp_path)
    pages = _html_pages(out)
    refs_html = pages["references.html"]
    anchors = set(re.findall(r'<li[^>]*\bid="(ref-[^"]+)"', refs_html))
    assert anchors
    links = 0
    for rel, html in pages.items():
        for href in re.findall(r'<a class="ref[^"]*"[^>]*href="([^"]+)"', html):
            path, _, frag = href.partition("#")
            target = (out / Path(rel).parent / path).resolve()
            assert target == (out / "references.html").resolve(), (rel, href)
            assert frag in anchors, (rel, href)
            links += 1
    assert links >= 14
    from techdoc_core.qc.adapters_output import build_output_model
    from techdoc_core.qc.gates.render_scan import scan_output
    dead = [h for h in scan_output(build_output_model(out, reachable=True)) if h[1] == "dead_ref"]
    assert dead == []


def test_f89_bibliography_no_duplicate_tag(tmp_path):
    """F89 — 참고문헌: 쓰인 REF만·한 번씩, 꼬리표 없음, APA 꼴, 발췌는 접기(글은 자르지 않음)."""
    out = _build(tmp_path)
    refs_html = (out / "references.html").read_text(encoding="utf-8")
    ids = re.findall(r'<li[^>]*\bid="(ref-[^"]+)"', refs_html)
    assert len(ids) == len(set(ids))
    assert "ref-900" not in ids  # 쓰이지 않은 문헌은 없다
    assert {"ref-001", "ref-852", "ref-206", "ref-144", "ref-009", "ref-010"} <= set(ids)
    text = _visible_text(refs_html)
    assert "[REF-" not in text and "REF-0" not in text
    assert "Kim, C. (2020). Soil sensing. Computers and Electronics in Agriculture." in text
    assert "Smith, A. (2022a). Alpha study." in text and "Smith, A. (2022b). Beta study." in text
    assert "World Bank. (n.d.). Climate-smart agriculture." in text
    # 영문 묶음이 앞, 국문 묶음이 뒤(시리즈 정렬) — 묶음 안은 지은이 순
    assert text.index("Adams") < text.index("Kim, C.") < text.index("김철수")
    # 발췌: 접은 상자 안에 전문(상한 없음)
    assert '<details class="ref-excerpt">' in refs_html
    assert "발췌끝단" in refs_html


def test_f89_citation_ref_number_mode(tmp_path):
    """설정 render.citation: ref_number — 옛 번호 꼴(번호 노출)을 고른 프로젝트만. 링크·앵커는 같은 규칙."""
    out = _build(tmp_path, citation="ref_number")
    page = (out / "Part-본문" / "1.1.html").read_text(encoding="utf-8") if (
        out / "Part-본문" / "1.1.html").exists() else next(
        v for k, v in _html_pages(out).items() if k.endswith("1.1.html"))
    assert "[REF-001]" in _visible_text(page)
    assert 'href="16.5절"' not in page
    assert re.search(r'href="(\.\./)*references\.html#ref-001"', page)


def test_citation_setting_parsed(tmp_path):
    """`render.citation`은 author_year(기본)·ref_number 중 하나 — 다른 값은 설정 오류."""
    from techdoc_core.qc.config import load_config

    (tmp_path / "techdoc.project.yaml").write_text("render:\n  citation: ref_number\n",
                                                   encoding="utf-8")
    assert load_config(tmp_path).render_citation == "ref_number"
    (tmp_path / "techdoc.project.yaml").write_text("kind: tech_report\n", encoding="utf-8")
    assert load_config(tmp_path).render_citation == "author_year"
    (tmp_path / "techdoc.project.yaml").write_text("render:\n  citation: numeric\n",
                                                   encoding="utf-8")
    with pytest.raises(ValueError):
        load_config(tmp_path)


def test_f83_from_md_has_reference_page(tmp_path):
    """F83④ — `--from-md`(편집된 md 왕복)에도 참고문헌 쪽과 인용 링크."""
    md_dir = tmp_path / "md"
    (md_dir / "Part-A").mkdir(parents=True)
    (md_dir / "Part-A" / "1.1.md").write_text(
        "# 1.1 편집한 장\n\n편집한 본문 [REF-001]. 범위 [REF-205~208].\n", encoding="utf-8")
    reflist = _write_reflist(tmp_path / "reference_list.json")
    out = tmp_path / "wb"
    stats = WebbookExporter().export_md_dir(md_dir, out, title="편집본", refs=reflist)
    page = (out / "Part-A" / "1.1.html").read_text(encoding="utf-8")
    assert 'href="../references.html#ref-001"' in page
    assert "(Kim, 2020)" in _visible_text(page)
    refs_html = (out / "references.html").read_text(encoding="utf-8")
    assert 'id="ref-207"' in refs_html and 'id="ref-012"' not in refs_html
    assert stats["citations"]["cited"] == 5 and stats["citations"]["missing"] == []


def test_f83_render_cli_from_md_finds_reflist(tmp_path, monkeypatch, capsys):
    """F83④ — CLI `--from-md`: `--refs`를 주면 참고문헌 쪽을 만든다."""
    import sys

    from scripts.render import main

    md_dir = tmp_path / "md"
    (md_dir / "Part-A").mkdir(parents=True)
    (md_dir / "Part-A" / "2.1.md").write_text("# 2.1 제목\n\n근거 [REF-012].\n", encoding="utf-8")
    reflist = _write_reflist(tmp_path / "reference_list.json")
    out = tmp_path / "wb"
    monkeypatch.setattr(sys, "argv", ["render", "--webbook", "--from-md", str(md_dir),
                                      "--refs", str(reflist), "-o", str(out)])
    assert main() == 0
    assert (out / "references.html").exists()
    assert "references.html#ref-012" in (out / "Part-A" / "2.1.html").read_text(encoding="utf-8")


def test_render_cli_project_citation_settings(tmp_path, monkeypatch):
    """CLI `--project` — `paths.references`로 목록을 찾고, `extra.citation.group_author_fields: []`
    (시리즈 층)이면 단체 지은이 칸을 끄고, `render.citation`을 따른다."""
    import sys

    from scripts.render import main

    md_dir = tmp_path / "md"
    (md_dir / "Part-A").mkdir(parents=True)
    (md_dir / "Part-A" / "2.1.md").write_text("# 2.1 제목\n\n지침 [REF-006].\n", encoding="utf-8")
    proj = tmp_path / "proj"
    proj.mkdir()
    _write_reflist(proj / "refs.json")
    (proj / "techdoc.project.yaml").write_text(
        "paths:\n  references: refs.json\nextra:\n  citation:\n    group_author_fields: []\n",
        encoding="utf-8")
    out = tmp_path / "wb"
    monkeypatch.setattr(sys, "argv", ["render", "--webbook", "--from-md", str(md_dir),
                                      "--project", str(proj), "-o", str(out)])
    assert main() == 0
    page = _visible_text((out / "Part-A" / "2.1.html").read_text(encoding="utf-8"))
    assert "(“스마트팜 기술 보고서”, 2021)" in page


# ── c1 리뷰 1차 ───────────────────────────────────────────────────
def test_f89_orphan_ref_marked_not_visible(tmp_path):
    """F89 리뷰 1차 — 목록에 없는 번호(본문·발췌)는 번호를 보이지 않고 「[출처 미확인]」 표지로,
    둘 다 통계 missing에 든다(조용히 감추지 않음)."""
    cards = tmp_path / "cards"
    cards.mkdir()
    _card(cards, "1.1", "장", "근거 [REF-001]. 고아 [REF-999](1.2절).")
    refs = [dict(r) for r in REFS]
    refs[0]["excerpt"] = "다른 문헌 REF-777과 비교."
    reflist = _write_reflist(tmp_path / "reference_list.json", refs)
    out = tmp_path / "wb"
    stats = WebbookExporter().export(cards, out, refs=reflist)
    assert stats["citations"]["missing"] == ["REF-777", "REF-999"]
    for rel, html in _html_pages(out).items():
        assert not re.search(r"REF-\d", _visible_text(html)), rel
        assert 'title="REF' not in html
    for js in sorted((out / "assets" / "search").glob("*.js")):
        assert not re.search(r"REF-\d", js.read_text(encoding="utf-8")), js.name
    page = next(v for k, v in _html_pages(out).items() if k.endswith("1.1.html"))
    assert '<span class="cite-missing">[출처 미확인]</span>(1.2절)' in page
    refs_html = (out / "references.html").read_text(encoding="utf-8")
    assert 'class="cite-missing"' in refs_html


def test_f89_orphan_partial_run_keeps_known(cite):
    """한 덩이에 아는 번호와 모르는 번호가 섞이면 아는 것은 인용, 모르는 것은 표지."""
    html, _ = md_to_html("근거 [REF-001][REF-999].", refs_href="r.html", cite=cite)
    text = _visible_text(html)
    assert "(Kim, 2020)[출처 미확인]" in text and "REF-" not in text
    assert "REF-999" in cite.missing


def test_f89_ref_inside_link_text(cite):
    """F89 리뷰 1차 — 링크 글자 안 REF도 저자-연도 글로, 링크 대상은 그대로, 중첩 <a> 없음."""
    html, _ = md_to_html("[보기 REF-012](http://e.com) 끝.", refs_href="r.html", cite=cite)
    assert 'href="http://e.com"' in html
    assert not re.search(r"<a\b[^>]*>(?:(?!</a>).)*<a\b", html, re.S)
    text = _visible_text(html)
    assert "보기 Lee(2021)" in text and "REF-" not in text


def test_f89_ref_in_math_untouched_but_reported(cite):
    """수식 속 REF는 건드리지 않되(수식 보호) 색인에 기록해 보고한다."""
    html, _ = md_to_html("식 $x_{REF-012}$ 끝 [REF-001].", refs_href="r.html", cite=cite)
    assert "$x_{REF-012}$" in html
    assert cite.in_math == ["REF-012"]


def test_indented_code_block_no_cite_link(cite):
    """4칸 들여쓴 코드 블록 안에는 인용 링크를 넣지 않는다(원고 글자 그대로)."""
    html, _ = md_to_html("본문 [REF-001].\n\n    code REF-001 here [REF-012]\n", refs_href="r.html",
                         cite=cite)
    pre = re.search(r"<pre>.*?</pre>", html, re.S).group(0)
    assert "<a" not in pre and "code REF-001 here [REF-012]" in pre
    assert "(Kim, 2020)" in _visible_text(html)


def test_f89_paren_with_locator(cite):
    """APA 쪽 위치 — `(REF-001, p. 3)` → `(Kim, 2020, p. 3)`."""
    html, _ = md_to_html("측정했다(REF-001, p. 3).", refs_href="r.html", cite=cite)
    assert "측정했다(Kim, 2020, p. 3)." in _visible_text(html)


def test_narrative_with_paren_raw_kept_for_legacy():
    """번호 꼴(cite 없음)에서 서술형 뒤 괄호 글이 사라지지 않는다."""
    html, _ = md_to_html("REF-001, REF-012(2020) 참조.", refs_href="r.html")
    assert "(2020)" in _visible_text(html)


def _doc_json(tmp_path: Path) -> Path:
    from techdoc_core.models import Document, DocumentSection

    doc = Document(title="T", sections=[DocumentSection(
        section_id="1", title="섹션", html_content="<p>지침이 있다 [REF-006].</p>")])
    p = tmp_path / "document_final.json"
    doc.save(p)
    return p


def test_render_cli_md_refs_missing_warns(tmp_path, monkeypatch, capsys):
    """단일파일 `--formats md --refs 없는경로` — 조용히 넘기지 않고 경고."""
    import sys

    from scripts.render import main

    monkeypatch.setattr(sys, "argv", ["render", "-i", str(_doc_json(tmp_path)), "--formats", "md",
                                      "--refs", str(tmp_path / "없음.json"), "-o",
                                      str(tmp_path / "out")])
    assert main() == 0
    assert "없음.json" in capsys.readouterr().err


def test_render_cli_md_uses_project_citation(tmp_path, monkeypatch):
    """단일파일 MD 참고문헌 절도 --project 설정(group_author_fields)을 웹북과 같게 따른다."""
    import sys

    from scripts.render import main

    proj = tmp_path / "proj"
    proj.mkdir()
    reflist = _write_reflist(proj / "refs.json")
    (proj / "techdoc.project.yaml").write_text(
        "extra:\n  citation:\n    group_author_fields: []\n", encoding="utf-8")
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["render", "-i", str(_doc_json(tmp_path)), "--formats", "md",
                                      "--refs", str(reflist), "--project", str(proj),
                                      "-o", str(out)])
    assert main() == 0
    md = next(out.glob("*.md")).read_text(encoding="utf-8")
    refs_part = md[md.index("## 참고문헌"):]
    assert refs_part.startswith("## 참고문헌") and "스마트팜 기술 보고서. (2021)." in refs_part


def test_render_cli_autofind_reports_level(tmp_path, monkeypatch, capsys):
    """자동 찾기 — 찾은 목록이 입력 폴더 기준 몇 단계 위인지 알린다."""
    import sys

    from scripts.render import main

    md_dir = tmp_path / "doc" / "md"
    (md_dir / "Part-A").mkdir(parents=True)
    (md_dir / "Part-A" / "2.1.md").write_text("# 2.1 제목\n\n근거 [REF-012].\n", encoding="utf-8")
    _write_reflist(tmp_path / "doc" / "reference_list.json")
    monkeypatch.setattr(sys, "argv", ["render", "--webbook", "--from-md", str(md_dir),
                                      "-o", str(tmp_path / "wb")])
    assert main() == 0
    assert "1단계 위" in capsys.readouterr().err


def test_cite_deterministic(tmp_path):
    """G13 — 같은 입력 → 같은 출력 해시, 참고문헌 목록 순서가 바뀌어도 표기·a/b가 같다."""
    a = _build(tmp_path, "wb1")
    b = _build(tmp_path, "wb2")

    def tree(root: Path) -> dict[str, str]:
        return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted(root.rglob("*")) if p.is_file()}

    assert tree(a) == tree(b)
    rev = CiteIndex.from_reference_list(
        _write_reflist(tmp_path / "rev.json", list(reversed(REFS))))
    fwd = CiteIndex.from_reference_list(tmp_path / "reference_list.json")
    for rid in ("REF-009", "REF-010", "REF-001", "REF-003"):
        assert rev.label([rid]) == fwd.label([rid])
    assert rev.references_html(["REF-009", "REF-010"]) == fwd.references_html(["REF-010", "REF-009"])


def test_f89_md_export_uses_cite_index(tmp_path):
    """F89 — 단일파일 MD: 인용 색인을 주면 참고문헌 절이 쓰인 문헌만 APA로(번호. 출처 꼴 아님)."""
    from techdoc_core.models import Document, DocumentSection
    from techdoc_core.renderers.md_export import MarkdownExporter

    sec = DocumentSection(section_id="1", title="섹션",
                          html_content="<p>근거가 있다 [REF-001]. 한글 [REF-003].</p>")
    doc = Document(title="T", sections=[sec])
    out = MarkdownExporter().export(doc, tmp_path, filename="d.md", cite=CiteIndex(REFS))
    md = out.read_text(encoding="utf-8")
    refs_part = md[md.index("## 참고문헌"):]
    assert "Kim, C. (2020). Soil sensing." in refs_part and "김철수" in refs_part
    assert "REF-900" not in refs_part and "Unused" not in refs_part
    assert refs_part.count("REF-001") == 1  # 원고 대조용 번호는 항목당 한 번


def test_md_export_references_apa(tmp_path):
    """단일파일 MD 참고문헌 절 — APA 정렬, 원고 대조용 번호는 항목당 한 번만."""
    c = CiteIndex(REFS)
    md = c.references_md(["REF-001", "REF-003"], with_ids=True)
    assert md.startswith("## 참고문헌")
    assert md.count("REF-001") == 1 and md.count("REF-003") == 1
    assert md.index("Kim, C.") < md.index("김철수")


# ── v1.12-c7 — 비공개 웹북 대조 회귀(c6)가 찾은 인용 결함 P2·P3·P7·P8·P9 (합성 자료) ──
C7_REFS = [
    {"id": "REF-101", "authors": ["Alpha Flow", "Encyclopedia.com"], "year": 2024,
     "title": "Alpha Flow company history", "institution": "Alpha Flow Corporation (USA)",
     "source": "Alpha Flow"},
    {"id": "REF-102", "authors": ["Baker, R.", "Cole, S."], "year": 2020, "title": "B", "source": "S"},
    {"id": "REF-103", "authors": ["Bianco, T."], "year": 2019, "title": "C", "source": "S"},
    {"id": "REF-104", "authors": ["Zeta Instruments", "WEATHERNET"], "year": 2024,
     "title": "Zeta stations", "institution": "Zeta Instruments GmbH", "source": "Zeta"},
    {"id": "REF-105", "authors": [f"Author{i:02d}, A." for i in range(1, 20)] + ["…", "Omega, Z."],
     "year": 2024, "title": "Many authors", "source": "J"},
    {"id": "REF-106", "authors": ["Gault, A."], "year": 2025, "title": "G", "source": "S"},
    {"id": "REF-107", "authors": ["Kras, B."], "year": 2026, "title": "K", "source": "S"},
    {"id": "REF-108", "authors": ["Dero, C."], "year": 2026, "title": "D", "source": "S"},
    {"id": "REF-109", "authors": ["Lim, D.", "Moon, E.", "Noh, F."], "year": 2025, "title": "L",
     "source": "S"},
    {"id": "REF-110", "authors": ["Jiwon Yoon", "Minsu Park"], "year": 2022, "title": "J",
     "source": "S"},
    {"id": "REF-111", "authors": ["LI-COR Labs"], "year": 2022, "title": "Li", "source": "S"},
    {"id": "REF-112", "authors": ["Liao, X."], "year": 2021, "title": "Lia", "source": "S"},
    {"id": "REF-605", "authors": ["Six, F."], "year": 2021, "title": "605", "source": "S"},
    {"id": "REF-691", "authors": ["Nine, N."], "year": 2022, "title": "691", "source": "S"},
    {"id": "REF-2160", "authors": ["Two, T."], "year": 2020, "title": "2160", "source": "S"},
    {"id": "REF-2170", "authors": ["Seven, S."], "year": 2023, "title": "2170", "source": "S"},
    {"id": "REF-2691", "authors": ["Other, O."], "year": 2019, "title": "2691", "source": "S"},
]


def _c7_text(md: str) -> str:
    html, _ = md_to_html(md, refs_href="r.html", cite=CiteIndex(C7_REFS))
    return re.sub(r"\s+", " ", _visible_text(html)).strip()


def test_f89_c7_p2_group_author_sorted_by_full_name():
    """P2 — 지은이 칸의 단체 이름(「Alpha Flow」)은 끝 낱말(Flow)이 아니라 이름 전체 첫 글자로 정렬(APA 9.44).
    항목에 보이는 첫 지은이 글자 순 — 뒤집히지 않은 원자료 이름(「Jiwon Yoon」)은 J, 문장 부호는 무시(LI-COR)."""
    c = CiteIndex(C7_REFS)
    order = c.ordered(["REF-101", "REF-102", "REF-103", "REF-104", "REF-110", "REF-111", "REF-112"])
    assert order.index("REF-101") < order.index("REF-102")  # A(lpha) < B(aker)
    assert order[-1] == "REF-104"  # Zeta Instruments → Z (I 자리가 아님)
    assert order.index("REF-103") < order.index("REF-110") < order.index("REF-112")  # Bianco < Jiwon < Liao
    assert order.index("REF-112") < order.index("REF-111")  # liao < licor
    assert c.label(["REF-110"]) == "(Yoon & Park, 2022)"  # 본문 인용은 그대로 성


def test_f89_c7_p3_ellipsis_author_kept():
    """P3 — 원자료 지은이 목록의 줄임표(21명 이상 APA 꼴)는 버리지 않고 `… 마지막` 꼴을 지킨다(APA 9.8)."""
    entry = CiteIndex(C7_REFS).entry_text("REF-105")
    assert "Author19, A., … Omega, Z." in entry
    assert "& Omega" not in entry


def test_f89_c7_p7_middle_dot_list_spacing():
    """P7 — `REF-a · REF-b · REF-c` 서술형 목록은 원고 구분자 그대로(공백 겹침·유실 없음)."""
    assert "Gault(2025) · Kras(2026) · Dero(2026) 끝" in _c7_text("본문 REF-106 · REF-107 · REF-108 끝")
    assert "Gault(2025)·Kras(2026)" in _c7_text("본문 REF-106·REF-107 끝")


def test_f89_c7_p8_paren_after_text_semicolon():
    """P8 — 괄호 안 다른 글 뒤 `; REF-n, 설명)`은 괄호형(지은이, 연도)으로 — 서술형이 아니다."""
    out = _c7_text("감소(질소 328→166; REF-109, 근거는 13.1)가 그 예다.")
    assert "(질소 328→166; Lim et al., 2025, 근거는 13.1)" in out
    assert "Lim et al.(2025)" not in out
    assert "(Lim et al., 2025, 근거는 6.2)" in _c7_text("줄인다(REF-109, 근거는 6.2).")
    assert "(질소 230; Lim et al., 2025)를" in _c7_text("수지(질소 230; REF-109)를 본다.")
    # 괄호 안이면 어느 자리든 괄호형(APA — 괄호 속 괄호 없음): 다른 글 뒤 `— a, b)`·괄호 든 출처 설명
    assert "(공통 — Gault, 2025; Kras, 2026)" in _c7_text("보정(공통 — REF-106, REF-107)이다.")
    assert "IPM(Lim et al., 2025, 2025 MDPI (Basel))은" in _c7_text("IPM(REF-109, 2025 MDPI (Basel))은 앞섰다.")
    # 이름표가 붙은 인용은 서술형으로 일관(한 괄호 안에서 꼴이 섞이지 않게)
    assert "(틀 Gault(2025)·모형 Kras(2026))" in _c7_text("확률적(틀 REF-106·모형 REF-107)이다.")


def test_f89_c7_p9_shortened_list_prefix_or_as_written():
    """P9 — `REF-2160·605·691`: 뒤 번호는 `REF-`만 줄인 것 — 적힌 그대로(605·691)로 읽는다. 앞 자리
    공유(2691)도 목록에 있어 모호하면 원문대로(691). 적힌 그대로가 목록에 없으면 앞 자리 공유
    (`REF-2160·170` → 2170). 아무 후보도 없으면 출처 미확인으로 보고."""
    from techdoc_core.renderers.cite import cited_ids

    c = CiteIndex(C7_REFS)
    assert cited_ids("근거 REF-2160·605·691 참조", known=c) == ["REF-2160", "REF-605", "REF-691"]
    assert cited_ids("근거 [REF-2160·170] 참조", known=c) == ["REF-2160", "REF-2170"]
    out = _c7_text("근거 [REF-2160·605·691] 참조")
    assert "Six, 2021" in out and "Nine, 2022" in out and "출처 미확인" not in out
    assert "Other" not in out
    c2 = CiteIndex(C7_REFS)
    html, _ = md_to_html("근거 [REF-2160·999] 참조", refs_href="r.html", cite=c2)
    assert "출처 미확인" in _visible_text(html) and c2.missing == ["REF-999"]


AMBIG_REFS = [
    {"id": "REF-2001", "authors": ["Head, H."], "year": 2020, "title": "H", "source": "S"},
    {"id": "REF-002", "authors": ["Short, S."], "year": 2021, "title": "S", "source": "S"},
    {"id": "REF-2002", "authors": ["Long, L."], "year": 2022, "title": "L", "source": "S"},
]


def test_f89_c7_i2_ambiguous_shortened_list_reported():
    """c7 리뷰 I2 — `REF-2001·002`에서 적힌 그대로(002)와 앞 자리 공유(2002)가 둘 다 목록에 있으면 적힌
    그대로를 고르되 조용히 넘기지 않고 `ambiguous`에 기록한다(웹북 stats·render stderr·qc V92 경고)."""
    from techdoc_core.renderers.cite import cited_ids

    c = CiteIndex(AMBIG_REFS)
    assert cited_ids("근거 REF-2001·002 참조", known=c) == ["REF-2001", "REF-002"]
    assert len(c.ambiguous) == 1 and "REF-002" in c.ambiguous[0] and "REF-2002" in c.ambiguous[0]
    # 모호하지 않으면 기록하지 않는다
    c2 = CiteIndex(AMBIG_REFS[:2])
    cited_ids("근거 REF-2001·002 참조", known=c2)
    assert c2.ambiguous == []


def test_f89_c7_i2_ambiguous_in_webbook_stats(tmp_path):
    from techdoc_core.renderers.webbook import WebbookExporter

    md_dir = tmp_path / "md"
    (md_dir / "Part-본문").mkdir(parents=True)
    (md_dir / "Part-본문" / "1.1.md").write_text("# 1.1 — 장\n\n근거 [REF-2001·002] 참조.\n",
                                                encoding="utf-8")
    stats = WebbookExporter().export_md_dir(md_dir, tmp_path / "wb", title="t",
                                            refs=CiteIndex(AMBIG_REFS))
    amb = stats["citations"]["ambiguous"]
    assert len(amb) == 1 and "REF-2001·002" in amb[0]


GROUP_REFS = [
    {"id": "REF-401", "authors": ["Rain Bird", "Encyclopedia.com"], "year": 2024, "title": "RB",
     "institution": "Rain Bird Corporation (USA)", "source": "Rain Bird"},
    {"id": "REF-402", "authors": ["Acme Water Systems", "John Smith"], "year": 2023, "title": "AW",
     "source": "S"},
    {"id": "REF-403", "authors": ["John Smith", "Mary Jones"], "year": 2022, "title": "JS",
     "source": "S"},
    {"id": "REF-404", "authors": ["Kim, C.", "Jose Luis de la Cruz Perez"], "year": 2021, "title": "K",
     "source": "S"},
    {"id": "REF-405", "authors": ["Evan Vale", "Mia Rho"], "year": 2019, "title": "V",
     "institution": "Some University", "source": "Evan Vale (Some University)"},
]


def test_f89_c7_group_author_not_shortened_in_text():
    """c7 리뷰 3 — 여러 지은이 중 단체·도메인 꼴·4어 이상 이름은 성으로 줄이지 않는다(APA 8.11·9.44 —
    본문 인용의 첫 요소가 참고문헌 항목의 첫 요소와 같아야 찾을 수 있다). 사람 이름 꼴(2~3어)만 성으로."""
    c = CiteIndex(GROUP_REFS)
    assert c.label(["REF-401"]) == "(Rain Bird & Encyclopedia.com, 2024)"  # 기관·출처 칸과 같은 이름
    assert c.label(["REF-402"]) == "(Acme Water Systems & Smith, 2023)"     # 단체 낱말
    assert c.label(["REF-403"]) == "(Smith & Jones, 2022)"                   # 사람 이름은 그대로 성
    assert c.label(["REF-404"]) == "(Kim & Jose Luis de la Cruz Perez, 2021)"  # 4어 이상은 전체
    assert c.label(["REF-405"]) == "(Vale & Rho, 2019)"  # 출처 칸에 사람 이름이 있어도 사람


def test_f89_c7_m2_paren_with_second_citation_not_locator():
    """c7 리뷰 M2 — `(A, REF-001, 그리고 REF-002의 방법)`: 뒤 글에 다른 인용이 있으면 출처 설명(locator)이
    아니다. 판단: 앞 인용을 괄호형 「Kim, 2020, 그리고 …」로 만들면 「그리고 …」가 Kim의 쪽 위치처럼 읽히므로
    두 인용 모두 서술형으로 둔다 — 「(A, Kim(2020), 그리고 Lee(2021)의 방법)」."""
    out = re.sub(r"\s+", " ", _visible_text(md_to_html(
        "비교(A, REF-001, 그리고 REF-012의 방법)를 본다.", refs_href="r.html",
        cite=CiteIndex(REFS))[0])).strip()
    assert "(A, Kim(2020), 그리고 Lee(2021)의 방법)" in out
