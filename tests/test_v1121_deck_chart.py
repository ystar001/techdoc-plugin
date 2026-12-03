"""v1.12.1 Task 6 — 작은 다듬기 ㄴ(덱·차트·렌더). 합성 입력만.

- V-59 연대표 정수 눈금·값 라벨 원고 자릿수(`112.0`)
- V-61 덱 표 행 칸 수 ≠ 머리 칸 수 → 어느 장·몇 행
- V-78 `qc --deck-draft` — V96~V98이 시안을 대상으로
- V-79 본문 「그림·표 N-N」 → 캡션 링크, 참고문헌 「본문으로」
- V-77 카드 틀이 목록을 요구하는 블록은 목록 비율 셈에서 뺌
- F4 재검토 사소 ① 웹 `_highlight`가 PPTX와 같은 점을 칠함
- qc 장 분류가 렌더 라우팅과 같게 `I.1`을 본문으로
- `-i document_final.json` 경로도 결론·한 줄 정리·요점을 싣고, 안 실은 칸을 보고
"""
from __future__ import annotations

import json
import re
import warnings
from itertools import pairwise
from pathlib import Path

import pytest

from techdoc_core.design.tokens import load_tokens
from techdoc_core.renderers.charts import render_chart_block

TOK = load_tokens()


# ── V-59 ──

def _ticks(svg: str) -> list[str]:
    return re.findall(r'class="ch-tick"[^>]*>([^<]*)<', svg)


def test_v59_timeline_integer_ticks():
    spec = {"type": "timeline", "rows": [{"label": "가 사업", "start": 2019, "end": 2023},
                                          {"label": "나 사업", "start": 2021, "end": 2028}]}
    ticks = _ticks(render_chart_block(json.dumps(spec), TOK))
    assert ticks, ticks
    assert all(re.fullmatch(r"\d+", t) for t in ticks), ticks  # 2019.78 같은 소수 연도 없음
    vals = [int(t) for t in ticks]
    assert vals[0] >= 2019 and vals[-1] <= 2028
    steps = {b - a for a, b in pairwise(vals)}
    assert len(steps) == 1  # 같은 간격
    # 소수가 낀 축은 그대로(구간 5등분)
    frac = {"type": "timeline", "rows": [{"label": "가", "start": 0.5, "end": 3.2}]}
    assert any("." in t for t in _ticks(render_chart_block(json.dumps(frac), TOK)))
    # 저자가 준 눈금은 그대로
    given = dict(spec, ticks=[2019, 2024, 2028])
    assert _ticks(render_chart_block(json.dumps(given), TOK)) == ["2019", "2024", "2028"]


def test_v59_label_keeps_significant_zero():
    svg = render_chart_block('{"type":"bar","categories":["가","나","다"],"values":[112.0, 98.50, 7]}', TOK)
    vals = re.findall(r'class="ch-val"[^>]*>([^<]*)<', svg)
    assert vals == ["112.0", "98.50", "7"], vals
    # 같은 명세면 같은 바이트(결정성), 눈금은 계산값 꼴 그대로
    assert svg == render_chart_block('{"type":"bar","categories":["가","나","다"],"values":[112.0, 98.50, 7]}',
                                     TOK)
    assert all("." not in t for t in _ticks(svg))


# ── V-61 ──

def test_v61_row_cell_count_error_names_slide_row(tmp_path, capsys):
    from scripts.deck_build import main
    from techdoc_core.deck.spec import DeckSpecError, load_spec

    (tmp_path / "spec.yaml").write_text(
        "slides:\n"
        "  - id: t1\n    type: T4\n    headline: 표를 본다\n"
        "    table: {header: [항목, 값], rows: [[가, '1'], [나, '2', '3']]}\n",
        encoding="utf-8")
    with pytest.raises(DeckSpecError) as e, warnings.catch_warnings():
        warnings.simplefilter("ignore")
        load_spec(tmp_path / "spec.yaml")
    assert "[장 t1] 표 2행 칸 3 ≠ 머리 2" in str(e.value)
    # 작은 표(시각 요소)도 같은 검사
    (tmp_path / "spec2.yaml").write_text(
        "slides:\n"
        "  - id: v1\n    type: T1\n    headline: 옆 표\n    bullets: [가]\n"
        "    side: {kind: table, header: [가, 나, 다], rows: [[1, 2]]}\n",
        encoding="utf-8")
    with pytest.raises(DeckSpecError, match=r"\[장 v1\] 표 1행 칸 2 ≠ 머리 3"), warnings.catch_warnings():
        warnings.simplefilter("ignore")
        load_spec(tmp_path / "spec2.yaml")
    # 빌드 — IndexError 추적 대신 그 한 줄과 설계 오류 종료 코드
    cfg = tmp_path / "deck.yaml"
    cfg.write_text("title: 합성\nversion: v1\nspecs: [spec.yaml]\n", encoding="utf-8")
    pytest.importorskip("pptx")
    capsys.readouterr()
    code = main(["--config", str(cfg), "--out", str(tmp_path / "o.pptx")])
    err = capsys.readouterr().err
    assert code == 4
    assert "[장 t1] 표 2행 칸 3 ≠ 머리 2" in err and "IndexError" not in err
    assert not (tmp_path / "o.pptx").exists()


# ── V-78 ──

def test_v78_deck_draft_is_target(tmp_path, capsys):
    from scripts import qc
    from tests.test_qc_deck import _book, _project, _slide, _write

    root = _project(tmp_path)
    _book(root, {"C1": "# C1\n\n값은 345이다.\n"})
    draft = root / "output" / "render" / "deck" / "draft" / "deck.json"
    _write(draft, json.dumps({"schema": "techdoc-deck/1", "title": "시안", "version": "1", "label": "",
                              "org": "", "theme": "light", "options": {}, "cover": {}, "sources": {},
                              "source_hash": "",
                              "slides": [_slide("a", headline="값은 345와 678이다")]}, ensure_ascii=False))
    out = tmp_path / "rep.json"
    qc.main([str(root), "--gates", "V96", "--json", str(out)])
    row = json.loads(out.read_text(encoding="utf-8"))["results"][0]
    assert row["verdict"] == "no-target"  # 정식 덱 없음 — 시안은 보지 않는다(옛 동작)
    capsys.readouterr()
    qc.main([str(root), "--gates", "V96", "--json", str(out), "--deck-draft", str(draft)])
    rep = json.loads(out.read_text(encoding="utf-8"))
    row = rep["results"][0]
    assert row["targets_read"] == 1 and row["verdict"] == "fail"
    assert any("678" in it["msg"] for it in row["items"])
    assert any("시안" in w for w in rep["warnings"])
    # 폴더를 줘도 같다
    qc.main([str(root), "--gates", "V96", "--json", str(out), "--deck-draft", str(draft.parent)])
    assert json.loads(out.read_text(encoding="utf-8"))["results"][0]["targets_read"] == 1
    # 없는 시안 — 설정 오류(종료 4), 보고를 쓰지 않음
    out.unlink()
    assert qc.main([str(root), "--deck-draft", str(tmp_path / "없음")]) == 4
    assert not out.exists()


# ── V-79 ──

def _webbook(tmp_path: Path, cards: dict[str, str], refs: list[dict] | None = None) -> Path:
    from techdoc_core.render.ir import build_ir_from_cards
    from techdoc_core.renderers.cite import CiteIndex
    from techdoc_core.renderers.webbook import WebbookExporter
    from techdoc_core.routing_config import DEFAULT_ROUTING

    cdir = tmp_path / "cards"
    cdir.mkdir()
    for cid, body in cards.items():
        (cdir / f"{cid}_card.json").write_text(json.dumps(
            {"card_id": cid, "title": f"카드 {cid}", "sections": {"sec1": {"title": "본문", "body": body}}},
            ensure_ascii=False), encoding="utf-8")
    book = build_ir_from_cards(cdir, tmp_path)
    out = tmp_path / "wb"
    WebbookExporter(DEFAULT_ROUTING).export_ir(book, out, title="책", refs=CiteIndex(refs) if refs else None)
    return out


def test_v79_figure_ref_links_to_caption(tmp_path):
    out = _webbook(tmp_path, {
        "1.1": "표 1.1-1과 그림 2.1-1을 본다. 지표 1.1-1은 링크가 아니다.\n\n"
               "**표 1.1-1.** 관수 비교\n\n| 가 | 나 |\n|---|---|\n| 1 | 2 |\n",
        "2.1": "그림 2.1-1에서 보듯 흐른다.\n\n```mermaid\nflowchart LR\nA-->B\n```\n\n"
               "**그림 2.1-1.** 관수 흐름\n"})
    pages = {p.relative_to(out).as_posix(): p.read_text(encoding="utf-8") for p in out.rglob("*.html")}
    p1 = next(t for u, t in pages.items() if u.endswith("1.1.html"))
    p2 = next(t for u, t in pages.items() if u.endswith("2.1.html"))
    # 캡션에 앵커, 본문 참조는 그 앵커로
    assert re.search(r'<p class="caption"[^>]*id="tbl-1\.1-1"', p1), p1
    assert 'href="#tbl-1.1-1"' in p1  # 같은 쪽
    m = re.search(r'<a class="figref" href="([^"]+)">그림 2\.1-1</a>', p1)
    assert m and m.group(1).endswith("2.1.html#fig-2.1-1"), m and m.group(1)  # 다른 쪽
    assert 'href="#fig-2.1-1"' in p2
    assert "지표 1.1-1" in p1 and not re.search(r'>1\.1-1</a>', p1)  # 낱말 속 「표」는 아님
    # 캡션 줄 자체는 링크가 아니다
    cap = re.search(r'<p class="caption"[^>]*id="tbl-1\.1-1"[^>]*>(.*?)</p>', p1, re.S).group(1)
    assert "figref" not in cap


def test_v79_reference_backlink(tmp_path):
    refs = [{"id": "REF-001", "authors": ["Kim, C."], "year": 2020, "title": "Soil", "source": "J"},
            {"id": "REF-002", "authors": ["Lee, D."], "year": 2021, "title": "Water", "source": "J"}]
    out = _webbook(tmp_path, {"1.1": "토양을 잰다 [REF-001]. 또 잰다 [REF-001].\n",
                              "2.1": "물을 잰다 [REF-002]. 다시 [REF-001].\n"}, refs)
    refs_page = (out / "references.html").read_text(encoding="utf-8")
    p1 = next(p for p in out.rglob("*1.1.html")).read_text(encoding="utf-8")
    p2 = next(p for p in out.rglob("*2.1.html")).read_text(encoding="utf-8")
    assert p1.count('id="cite-ref-001"') == 1 and 'id="cite-ref-001"' not in p2  # 첫 인용 자리 한 곳
    assert p2.count('id="cite-ref-002"') == 1
    back = dict(re.findall(r'<li class="ref-entry" id="(ref-\d+)">.*?<a class="cite-back" href="([^"]+)"',
                           refs_page, re.S))
    assert back["ref-001"].endswith("1.1.html#cite-ref-001")
    assert back["ref-002"].endswith("2.1.html#cite-ref-002")
    assert "본문으로" in refs_page


def test_v79_backlink_skips_reference_list_page(tmp_path):
    """V-79 「본문으로」는 본문 쪽의 첫 인용으로 — 원고 트리의 참고문헌 md 쪽(이름에 「참고문헌」, qc 어댑터와
    같은 규칙)은 읽는 순서가 앞이어도 건너뛴다. 본문에 인용이 없는 문헌에는 링크를 달지 않는다(M3 회귀)."""
    from techdoc_core.renderers.cite import CiteIndex
    from techdoc_core.renderers.webbook import WebbookExporter
    from techdoc_core.routing_config import DEFAULT_ROUTING

    refs = [{"id": f"REF-00{i}", "authors": [a], "year": 2020 + i, "title": t, "source": "J"}
            for i, a, t in ((1, "Kim, C.", "Soil"), (2, "Lee, D.", "Water"), (3, "Park, E.", "Air"))]
    tree = tmp_path / "tree"
    (tree / "제1부_가").mkdir(parents=True)
    (tree / "참고문헌.md").write_text(
        "# 참고문헌\n\n- Kim (2021). Soil. [REF-001]\n- Lee (2022). Water. [REF-002]\n"
        "- Park (2023). Air. [REF-003]\n", encoding="utf-8")
    (tree / "제1부_가" / "1.1. 가.md").write_text("# 1.1 — 가\n\n토양을 잰다 [REF-001].\n", encoding="utf-8")
    (tree / "제1부_가" / "1.2. 나.md").write_text("# 1.2 — 나\n\n물을 잰다 [REF-002]. 또 [REF-001].\n",
                                                encoding="utf-8")
    out = tmp_path / "wb"
    WebbookExporter(DEFAULT_ROUTING).export_md_dir(tree, out, title="책", refs=CiteIndex(refs))
    refs_page = (out / "references.html").read_text(encoding="utf-8")
    back = dict(re.findall(r'<li class="ref-entry" id="(ref-\d+)">(?:(?!</li>).)*?'
                           r'<a class="cite-back" href="([^"]+)"', refs_page, re.S))
    assert back.get("ref-001", "").endswith("1.1.%20가.html#cite-ref-001") or \
        back.get("ref-001", "").endswith("1.1. 가.html#cite-ref-001"), back
    assert "1.2" in back.get("ref-002", "") and back["ref-002"].endswith("#cite-ref-002"), back
    assert "ref-003" not in back, back  # 본문 인용 없음 — 지어낸 링크 금지
    assert not any("참고문헌" in h for h in back.values()), back
    assert 'id="cite-' not in (out / "참고문헌.html").read_text(encoding="utf-8")


# ── V-77 ──

def test_v77_required_list_blocks_not_counted():
    import techdoc_core.qc.gates  # noqa: F401
    from techdoc_core.qc.registry import REGISTRY, sample_model

    lst = "- 장점 하나다\n- 장점 둘이다\n- 단점 하나다\n- 단점 둘이다\n설명 한 줄이다."
    card = {"sections": {"sec1": {"title": "기술 개요·배경", "body": "개요를 서술한다. 배경도 서술한다."},
                         "sec5": {"title": "기술적 장단점", "body": lst}}}
    out = REGISTRY["PLG-FG-high_list_ratio"](sample_model(cards={"1.1": card}))
    assert out.findings == [], out.findings
    # 설명형 블록의 목록 과다는 그대로 잡는다
    card["sections"]["sec2"] = {"title": "작동 원리", "body": lst}
    out = REGISTRY["PLG-FG-high_list_ratio"](sample_model(cards={"1.1": card}))
    assert len(out.findings) == 1 and "sec2" in out.findings[0].msg and "sec5" not in out.findings[0].msg


# ── F4 재검토 사소 ① ──

_HL_KINDS = ("column", "bar", "stacked", "stacked_bar", "line", "doughnut")


def _hl_spec(tmp: Path) -> Path:
    slides = "".join(
        f"  - id: {k}\n    type: T8\n    headline: 셋째 값이 크다\n"
        f"    chart: {{kind: {k}, categories: [가, 나, 다], series: [[값, [10, 20, 30]], [둘, [5, 5, 5]]], "
        f"highlight: 2, tone: 제안}}\n" for k in _HL_KINDS)
    (tmp / "spec.yaml").write_text("slides:\n" + slides, encoding="utf-8")
    cfg = tmp / "deck.yaml"
    cfg.write_text("title: 합성 덱\nversion: v1\ntheme: light\nspecs: [spec.yaml]\n", encoding="utf-8")
    return cfg


def test_f4m1_highlight_parity_all_chart_kinds(tmp_path):
    from techdoc_core.deck.html_deck import HtmlDeckExporter
    from techdoc_core.deck.spec import tone_fill
    from tests.test_deck_meaning_colors import DATE, _hex, _load, _section

    config, ir, t = _load(_hl_spec(tmp_path))
    html = HtmlDeckExporter(t, base_dir=config.base_dir, date=DATE).export(ir, tmp_path).read_text(encoding="utf-8")
    grey, hot = t.get("deck.color.neutral").lower(), t.get(tone_fill("제안")).lower()
    web: dict[str, list[str]] = {}
    for k in _HL_KINDS:
        sec = _section(html, k)
        web[k] = [c.lower() for c in re.findall(
            r'<(?:rect|circle|path|polygon)\b[^>]*class="ch-s0 ch-(?:bar|dot)"[^>]*fill="(#[0-9a-fA-F]{6})"', sec)]
    for k in ("column", "bar", "stacked", "stacked_bar", "line"):
        assert web[k][:3] == [grey, grey, hot], (k, web[k])
    pytest.importorskip("pptx")
    from pptx import Presentation

    from techdoc_core.deck.measure import FontMissingError
    from techdoc_core.deck.pptx_builder import PptxDeckBuilder

    try:
        PptxDeckBuilder(t, base_dir=config.base_dir, date=DATE).build(ir, tmp_path / "d.pptx")
    except FontMissingError as e:
        pytest.skip(f"덱 글꼴 없음: {e}")
    prs = Presentation(str(tmp_path / "d.pptx"))
    for sl, k in zip(prs.slides, _HL_KINDS, strict=True):
        ser = next(sh for sh in sl.shapes if getattr(sh, "has_chart", False)).chart.plots[0].series[0]
        pptx = [_hex(ser.points[j].format.fill.fore_color.rgb) for j in range(3)]
        if k == "doughnut":  # PPTX 도넛은 강조를 쓰지 않는다(조각마다 범주색) — 웹도 칠하지 않는다
            assert hot not in web[k] and pptx.count(hot) <= 1
            continue
        assert pptx == web[k][:3], (k, pptx, web[k])


# ── qc 로마 숫자 장 ──

def test_qc_roman_chapter_is_body():
    from techdoc_core.card_id import parse_card_id_parts
    from techdoc_core.routing_config import parse_card_id

    for cid in ("I.1", "II.10", "IV.19.L2", "X.3.2"):
        assert parse_card_id(cid.removesuffix(".L2"))[0] == "body"
        assert parse_card_id_parts(cid).kind == "body", cid  # 기본 번호 꼴에서도 렌더와 같게
    for cid in ("A.1", "I-1", "C.1", "D1.L2"):
        assert parse_card_id_parts(cid).kind == "appendix", cid
    assert parse_card_id_parts("1.2").kind == "body"


# ── -i document_final.json 칸 누락 ──

def test_document_final_path_keeps_conclusion(tmp_path):
    from techdoc_core.models import Document
    from techdoc_core.render.document_ir import assemble_ir_from_document, document_field_report

    raw = {"title": "책", "sections": [], "tech_cards": [{
        "id": "1.1.1", "name": "토양 센서", "blocks": {"overview": "개요를 적는다.", "principle": "원리다."},
        "conclusion": ["결론 첫째 항목", "결론 둘째 항목"],
        "quick_summary": {"one_sentence": "한 줄 정리 문장", "key_points": ["요점 하나"], "mood": "x"},
        "mystery_field": "독자 글일지 모르는 칸"}]}
    book = assemble_ir_from_document(Document.from_dict(raw), raw=raw)
    md = "\n".join(ch.md for ch in book.chapters())
    for s in ("결론 첫째 항목", "결론 둘째 항목", "한 줄 정리 문장", "요점 하나", "개요를 적는다."):
        assert s in md, s
    assert "## 결론" in md or "결론" in md
    rep = document_field_report(raw)
    assert rep["unknown"] == {"mystery_field": 1, "quick_summary.mood": 1}, rep
    # raw 없이 부르면 옛 결과 그대로
    old = assemble_ir_from_document(Document.from_dict(raw))
    assert "결론 첫째 항목" not in "\n".join(ch.md for ch in old.chapters())
