"""markdown_tree (F15 + F17) 회귀 테스트.

config 기반 트리 디렉토리 빌더 — 카드 버킷팅·parent 병합·카드/병합 MD 렌더·
트리 emit·조건부 시리즈 INDEX(F17)·render.py --tree 통합.
"""
import json

from techdoc_core.renderers.markdown_tree import bucket_cards, group_by_parent


def _card(tmp, cid, title="제목"):
    p = tmp / f"{cid}_card.json"
    p.write_text(json.dumps({"card_id": cid, "title": title,
                             "sections": {"sec1": {"title": "정의", "body": "본문."}}},
                            ensure_ascii=False), encoding="utf-8")
    return p


def test_bucket_cards_by_part(tmp_path):
    files = [_card(tmp_path, "1.1"), _card(tmp_path, "1.2"), _card(tmp_path, "A-1")]
    buckets = bucket_cards(files)
    assert set(buckets) >= {"body", "appendix"}
    assert len(buckets["body"]) == 2 and len(buckets["appendix"]) == 1


def test_bucket_split_body_card_routes_to_body_not_misc(tmp_path):
    # split body 카드(2.1.L1)는 부모(2.1) 기준으로 body Part에 들어가야 함(misc 아님)
    files = [_card(tmp_path, "2.1.L1"), _card(tmp_path, "2.1.L2")]
    buckets = bucket_cards(files)
    assert "body" in buckets and len(buckets["body"]) == 2
    assert "misc" not in buckets


def test_group_by_parent_merges_splits(tmp_path):
    files = [_card(tmp_path, "1.4.L1"), _card(tmp_path, "1.4.L2"), _card(tmp_path, "1.5")]
    groups = group_by_parent(files)
    # 1.4.L1·L2는 parent 1.4로 묶이고, 1.5는 단독
    assert sorted(groups) == ["1.4", "1.5"]
    assert len(groups["1.4"]) == 2 and len(groups["1.5"]) == 1


# ── Task 2: 카드/병합 MD 렌더 ──────────────────────────────────


def test_render_card_md_uses_korean_heading():
    from techdoc_core.renderers.markdown_tree import render_card_md

    card = {"card_id": "1.1", "title": "관개", "sections": {"sec1": {"body": "본문 텍스트."}}}
    md = render_card_md(card, card_id="1.1")
    assert "# 1.1" in md or "관개" in md
    assert "정의·범위" in md  # sec1 → 한글 헤딩(section_heading)


def test_render_merged_md_sequential_sections():
    from techdoc_core.renderers.markdown_tree import render_merged_md

    cards = [
        {"card_id": "1.4.L1", "title": "컴퓨팅 — 분할 1/2", "sections": {"sec1": {"body": "a."}}},
        {"card_id": "1.4.L2", "title": "컴퓨팅 — 분할 2/2", "sections": {"sec2": {"body": "b."}}},
    ]
    md = render_merged_md("1.4", cards)
    assert "컴퓨팅" in md and "분할" not in md.split("\n")[0]  # 부모 제목 정리(clean_parent_title)
    assert "a." in md and "b." in md


# ── Task 3: 트리 emit + 조건부 시리즈 INDEX (F17) ───────────────


def test_export_creates_part_dirs_and_files(tmp_path):
    from techdoc_core.renderers.markdown_tree import MarkdownTreeExporter

    cards = tmp_path / "cards"
    cards.mkdir()
    for cid in ("1.1", "1.2", "A-1"):
        (cards / f"{cid}_card.json").write_text(
            f'{{"card_id":"{cid}","title":"제목{cid}","sections":{{"sec1":{{"body":"본문."}}}}}}',
            encoding="utf-8")
    out = tmp_path / "tree"
    MarkdownTreeExporter().export(cards, out)
    assert (out / "INDEX.md").exists()  # 최상위 표지+TOC
    md_files = list(out.rglob("*.md"))
    assert any("1.1" in p.name for p in md_files)


def test_f17_single_card_series_skips_index(tmp_path):
    from techdoc_core.renderers.markdown_tree import MarkdownTreeExporter

    cards = tmp_path / "cards"
    cards.mkdir()
    # A-1 시리즈에 카드 1개 → 시리즈 INDEX 생략
    (cards / "A-1_card.json").write_text(
        '{"card_id":"A-1","title":"별첨","sections":{"sec1":{"body":"본문."}}}', encoding="utf-8")
    out = tmp_path / "tree"
    MarkdownTreeExporter().export(cards, out, emit_series_index=True)
    # 단일 카드 시리즈 폴더엔 INDEX.md 없음(F17)
    series_indexes = [p for p in out.rglob("INDEX.md")
                      if p.parent != out and "Part" not in p.parent.name]
    assert all(len(list(p.parent.glob("*.md"))) > 2 for p in series_indexes)


# ── Task 4: render.py --tree 통합 ──────────────────────────────


def test_render_md_tree_helper(tmp_path):
    from scripts.render import render_md_tree

    cards = tmp_path / "cards"
    cards.mkdir()
    for cid in ("1.1", "1.2"):
        (cards / f"{cid}_card.json").write_text(
            f'{{"card_id":"{cid}","title":"제목{cid}","sections":{{"sec1":{{"body":"본문."}}}}}}',
            encoding="utf-8")
    out = tmp_path / "tree"
    stats = render_md_tree(cards, out)
    assert (out / "INDEX.md").exists()
    assert isinstance(stats, dict) and sum(stats.values()) >= 1


def test_render_main_tree_flag(tmp_path, capsys):
    import sys

    from scripts import render

    cards = tmp_path / "cards"
    cards.mkdir()
    (cards / "1.1_card.json").write_text(
        '{"card_id":"1.1","title":"제목","sections":{"sec1":{"body":"본문."}}}', encoding="utf-8")
    out = tmp_path / "tree"
    argv = ["render", "--tree", "--cards-dir", str(cards), "-o", str(out)]
    old = sys.argv
    sys.argv = argv
    try:
        rc = render.main()
    finally:
        sys.argv = old
    assert rc == 0
    assert (out / "INDEX.md").exists()


# ── F83 부분 대응 (①②) — 카드 도표·그림 렌더, 절 제목 원문, 분할 병합 번호 ─────────
F83_CARD = {
    "card_id": "1.1", "title": "관개 제어",
    "sections": {
        "sec1": {"title": "1.1.1 처리 흐름", "body": "첫 문단.\n\n흐름은 그림 1-1과 같다.\n\n마지막 문단."},
        # 본문 인용[REF-001] — 「인용 참고문헌」 줄은 본문 인용에서 만든다(V-93)
        "sec2": {"title": "1.1.2 원리", "body": "원리 문단. 그림 1-10은 따로 없다[REF-001]."},
    },
    "diagrams": [
        {"id": "그림 1-1", "caption": "처리 흐름", "mermaid": "graph LR; A-->B"},
        {"caption": "그림 1-2 예외 흐름", "mermaid": "graph TD; C-->D"},
    ],
    "figures": [{"id": "그림 1-3", "caption": "그림 1-3 현장 사진", "path": "assets/a.png"}],
    "references_used": ["REF-001"],
}


def test_f83_diagrams_rendered_in_tree_and_webbook(tmp_path):
    from scripts.render import render_md_tree
    from techdoc_core.renderers.webbook import WebbookExporter

    cards = tmp_path / "cards"
    cards.mkdir()
    (cards / "1.1_card.json").write_text(json.dumps(F83_CARD, ensure_ascii=False),
                                         encoding="utf-8")
    tree = tmp_path / "tree"
    render_md_tree(cards, tree)
    md = next(p for p in tree.rglob("1.1. *.md")).read_text(encoding="utf-8")

    dia1 = "```mermaid\ngraph LR; A-->B\n```\n\n*그림 1-1 처리 흐름*"  # id 번호를 캡션 앞에(V89)
    dia2 = "```mermaid\ngraph TD; C-->D\n```\n\n*그림 1-2 예외 흐름*"
    fig = "![그림 1-3 현장 사진](assets/a.png)\n\n*그림 1-3 현장 사진*"
    for block in (dia1, dia2, fig):
        assert md.count(block) == 1, block
    # 번호가 처음 나오는 문단 바로 뒤 — 「그림 1-10」은 「그림 1-1」 언급이 아니다
    assert md.index("흐름은 그림 1-1과 같다.") < md.index(dia1) < md.index("마지막 문단.")
    # 언급이 없으면 카드 끝(참고문헌 줄 앞) — 그림 먼저, 도표 다음
    assert md.index("원리 문단.") < md.index(fig) < md.index(dia2) < md.index("인용 참고문헌")

    out = tmp_path / "wb"
    WebbookExporter().export(cards, out)
    page = next(p for p in out.rglob("1.1.html")).read_text(encoding="utf-8")
    assert '<pre class="mermaid">graph LR; A--&gt;B</pre>' in page
    assert '<pre class="mermaid">graph TD; C--&gt;D</pre>' in page
    assert "그림 1-1 처리 흐름" in page and 'src="assets/a.png"' in page


def test_f83_section_title_from_card():
    from techdoc_core.renderers.markdown_tree import render_card_md
    from techdoc_core.renderers.section_heading import section_key_to_heading

    assert section_key_to_heading("sec1", card_title="1.1.1 처리 흐름") == "1.1.1 처리 흐름"
    assert section_key_to_heading("sec1", card_title="  ") == "정의·범위"
    assert section_key_to_heading("sec1") == "정의·범위"
    md = render_card_md(F83_CARD, card_id="1.1")
    assert "## 1.1.1 처리 흐름" in md and "## 1.1.2 원리" in md
    assert "정의·범위" not in md and "원리·구조" not in md


def test_f83_split_cards_keep_numbers():
    from techdoc_core.renderers.markdown_tree import render_merged_md

    cards = [
        {"card_id": "A-1.XL1", "title": "가이드 — 분할 1/2",
         "sections": {"sec1": {"title": "A.1 읽는 법", "body": "a."},
                      "sec2": {"title": "A.1.1 설치", "body": "b."}}},
        {"card_id": "A-1.XL2", "title": "가이드 — 분할 2/2",
         "sections": {"sec1": {"title": "A.2 읽는 법", "body": "c."},
                      "sec2": {"body": "d."}}},
    ]
    md = render_merged_md("A-1", cards)
    heads = [ln for ln in md.splitlines() if ln.startswith("## ")]
    # 절 제목은 원문 그대로, 제목 없는 절은 원래 번호(sec2 → 2) — L 분할을 이어 3·4로 매기지 않는다
    assert heads == ["## A.1 읽는 법", "## A.1.1 설치", "## A.2 읽는 법", "## 2. 원리·구조"]


# ── F83① 리뷰 1차 — 내용 보존: 원본 없는 시각 항목·백틱 든 mermaid·캡션 강조 기호 ──────
def _one_card_dir(tmp_path, **extra):
    cards = tmp_path / "cards"
    cards.mkdir()
    card = {"card_id": "1.1", "title": "시각",
            "sections": {"sec1": {"title": "1.1.1 개요", "body": "본문 문단."}}}
    card.update(extra)
    (cards / "1.1_card.json").write_text(json.dumps(card, ensure_ascii=False), encoding="utf-8")
    return cards


def test_f83_visual_without_source_keeps_caption():
    from techdoc_core.renderers.markdown_tree import render_card_md

    card = {"card_id": "1.1", "title": "시각", "sections": {"sec1": {"body": "본문."}},
            "diagrams": [{"id": "그림 1-1", "caption": "흐름", "mermaid": "  "}],
            "figures": [{"caption": "그림 1-2 현장 사진", "path": ""}]}
    md = render_card_md(card, card_id="1.1")
    # 캡션은 조용히 사라지지 않고 「원본 없음」 표식과 함께 남는다
    assert "*그림 1-1 흐름*" in md and "(도표 원본 없음" in md
    assert "*그림 1-2 현장 사진*" in md and "(그림 원본 없음" in md
    assert "```mermaid" not in md and "![" not in md


def test_f83_mermaid_with_backticks_uses_longer_fence(tmp_path):
    from scripts.render import render_md_tree
    from techdoc_core.render import build_ir_from_cards, build_ir_from_md
    from techdoc_core.renderers.webbook import WebbookExporter

    src = 'graph LR; A["```코드```"]-->B'
    cards = _one_card_dir(tmp_path, diagrams=[{"caption": "그림 1-1 흐름", "mermaid": src}])
    render_md_tree(cards, tmp_path / "tree")
    md = next((tmp_path / "tree").rglob("1.1. *.md")).read_text(encoding="utf-8")
    assert f"````mermaid\n{src}\n````" in md  # 본문 최장 백틱 3 → 펜스 4
    a = build_ir_from_cards(cards, tmp_path / "a")
    b = build_ir_from_md(tmp_path / "tree", tmp_path / "b")
    assert [(f.kind, f.source, f.caption) for f in a.figures] == [("mermaid", src, "그림 1-1 흐름")]
    assert a.to_dict()["parts"] == b.to_dict()["parts"]
    assert a.manifest() == b.manifest()
    WebbookExporter().export(cards, tmp_path / "wb")
    page = next((tmp_path / "wb").rglob("1.1.html")).read_text(encoding="utf-8")
    assert '<pre class="mermaid">graph LR; A[&quot;```코드```&quot;]--&gt;B</pre>' in page


def test_f83_caption_emphasis_chars_escaped(tmp_path):
    from scripts.render import render_md_tree
    from techdoc_core.render import build_ir_from_cards
    from techdoc_core.renderers.webbook import WebbookExporter

    cap = "그림 1-1 a*b*c 와 x_y_z 비교"
    cards = _one_card_dir(tmp_path, diagrams=[{"caption": cap, "mermaid": "graph LR; A-->B"}])
    render_md_tree(cards, tmp_path / "tree")
    md = next((tmp_path / "tree").rglob("1.1. *.md")).read_text(encoding="utf-8")
    assert r"*그림 1-1 a\*b\*c 와 x\_y\_z 비교*" in md
    book = build_ir_from_cards(cards, tmp_path / "a")
    assert book.figures[0].caption == cap  # IR manifest는 원문 캡션
    WebbookExporter().export(cards, tmp_path / "wb")
    page = next((tmp_path / "wb").rglob("1.1.html")).read_text(encoding="utf-8")
    assert "a*b*c 와 x_y_z 비교" in page and "<em>b</em>" not in page


# ── 검증 V-93 — 「인용 참고문헌」 줄은 references_used가 아니라 본문 인용 전부 ──────────
def _ref_line(md: str) -> str:
    return next(ln for ln in md.splitlines() if ln.startswith("**인용 참고문헌"))


def test_v93_ref_line_lists_all_body_citations():
    from techdoc_core.renderers.markdown_tree import render_card_md

    card = {"card_id": "1.1", "title": "관개",
            "quick_summary": {"summary": "요약 글이다[REF-010]."},
            "sections": {"sec1": {"title": "원리", "body": "가는 이렇다[REF-002]. 나는 저렇다[REF-001]."},
                         "sec2": {"title": "사례", "body": "다른 사례다[REF-002, REF-003]."}},
            "references_used": ["REF-001", "REF-099"]}
    line = _ref_line(render_card_md(card, card_id="1.1"))
    # 본문이 인용한 넷 전부(요약 상자 포함), references_used에만 있는 REF-099는 넣지 않는다
    assert line == "**인용 참고문헌 (4건).** REF-001, REF-002, REF-003, REF-010"


def test_v93_ref_line_three_body_refs_one_listed():
    from techdoc_core.renderers.markdown_tree import render_group_md

    card = {"card_id": "1.2", "title": "센서",
            "sections": {"sec1": {"body": "갑이다[REF-003]. 을이다[REF-001]. 병이다[REF-002]."}},
            "references_used": ["REF-001"]}
    line = _ref_line(render_group_md("1.2", [card])[1])
    assert line == "**인용 참고문헌 (3건).** REF-001, REF-002, REF-003"


def test_v93_ref_line_caption_conclusion_and_range():
    from techdoc_core.renderers.markdown_tree import render_card_md

    card = {"card_id": "1.3", "title": "흐름",
            "sections": {"sec1": {"body": "범위는 REF-205~207에 정리했다."}},
            "diagrams": [{"caption": "그림 1-1 흐름 [REF-009]", "mermaid": "graph LR; A-->B"}],
            "conclusion": ["결론이다[REF-012]."]}
    line = _ref_line(render_card_md(card, card_id="1.3"))
    assert line == ("**인용 참고문헌 (5건).** REF-009, REF-012, REF-205, REF-206, REF-207")


def test_v93_merged_ref_line_unions_all_split_bodies():
    from techdoc_core.renderers.markdown_tree import render_merged_md

    cards = [
        {"card_id": "1.4.L1", "title": "컴퓨팅 — 분할 1/2",
         "sections": {"sec1": {"body": "앞쪽이다[REF-010]. 또[REF-002]."}},
         "references_used": ["REF-010"]},
        {"card_id": "1.4.L2", "title": "컴퓨팅 — 분할 2/2",
         "sections": {"sec2": {"body": "뒤쪽이다[REF-002]. 그리고[REF-030]."}},
         "references_used": []},
    ]
    line = _ref_line(render_merged_md("1.4", cards))
    assert line == "**인용 참고문헌 (3건).** REF-002, REF-010, REF-030"


def test_v93_dot_list_and_user_ref_counted():
    """V-93 고침 1회차(I1·I2) — 줄여 쓴 목록 `REF-136·144`는 두 문헌, `[USER-REF-xxx]`도 인용(REF 뒤에 둔다)."""
    from techdoc_core.renderers.markdown_tree import render_card_md

    card = {"card_id": "1.6", "title": "목록",
            "sections": {"sec1": {"body": "갑이다[REF-136·144]. 을이다[USER-REF-003]. 병이다[REF-002]."}}}
    line = _ref_line(render_card_md(card, card_id="1.6"))
    assert line == "**인용 참고문헌 (4건).** REF-002, REF-136, REF-144, USER-REF-003"


def test_v93_code_path_and_other_doc_numbers_not_counted():
    """V-93 리뷰 Minor 4 —도표 원문·인라인 코드·그림 경로·다른 문서 번호(「편:REF-162」)는 인용이 아니다."""
    from techdoc_core.renderers.markdown_tree import render_card_md

    card = {"card_id": "1.7", "title": "경계",
            "sections": {"sec1": {"body": "인용이다[REF-001]. 코드 `REF-090`. 앞 편:REF-162 참고."}},
            "diagrams": [{"caption": "그림 1-1 흐름", "mermaid": "graph LR; A[REF-077]-->B"}],
            "figures": [{"caption": "그림 1-2 사진", "path": "figs/REF-012_a.png"}]}
    line = _ref_line(render_card_md(card, card_id="1.7"))
    assert line == "**인용 참고문헌 (1건).** REF-001"


def test_v93_no_body_citation_no_ref_line():
    from techdoc_core.renderers.markdown_tree import render_card_md

    card = {"card_id": "1.5", "title": "빈", "sections": {"sec1": {"body": "인용 없는 글."}},
            "references_used": ["REF-001"]}
    assert "인용 참고문헌" not in render_card_md(card, card_id="1.5")
