"""PDF 그림 실측 배치 (v1.12-d3 — F91 PDF 부분).

그림마다 인쇄된 가장 작은 글자(pt)를 재서 흐름·90° 돌림·한 쪽 배치를 정하고, 그래도 하한
(`print.size.min`) 아래면 줄여 맞추지 않고 실패로 보고한다(쪼개기 없음). 배치 판단은 브라우저 없이
항상 시험하고, 실제 인쇄 시험은 브라우저가 없으면 사유를 밝히고 건너뛴다.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

import pytest

pytest.importorskip("pypdf", reason="pypdf 미설치 — pip install techdoc-plugin[pdf]")
from pypdf import PdfReader

from techdoc_core.design.tokens import load_tokens
from techdoc_core.render.ir import IRBook, IRChapter, IRPart
from techdoc_core.render.measure import place_figures, predict_figure
from techdoc_core.renderers import pdf_book as pb
from techdoc_core.renderers.pdf_book import PdfBookExporter, PdfUnavailableError, load_pdf_profile

_PARA = "그림 앞뒤 본문 문단이다. 그림 배치가 본문 흐름을 깨지 않는지 본다. " * 6


def _require_browser() -> None:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        pytest.skip("playwright 미설치 — 실측 시험 건너뜀")
    try:
        with sync_playwright() as p:
            p.chromium.launch().close()
    except Exception as e:
        pytest.skip(f"chromium을 띄우지 못함 — {e}")


def _svg_fig(w: int, h: int, fs: float, label: str) -> str:
    """표 같은 합성 차트 SVG — 지정한 글자 크기(px)의 칸 글자를 폭 전체에 깐다."""
    fam = load_tokens().css("font.body").replace('"', "'")
    cols = max(1, w // 160)
    rows = max(1, h // 60)
    texts = "".join(
        f'<text x="{10 + c * 160}" y="{30 + r * 60}" font-size="{fs}">{label}{r}-{c}</text>'
        for r in range(rows) for c in range(cols))
    return (f'<figure class="chart-fig"><svg class="chart" viewBox="0 0 {w} {h}" width="{w}" '
            f'height="{h}" font-family="{fam}"><rect x="0" y="0" width="{w}" height="{h}" '
            f'fill="none" stroke="black"/>{texts}</svg>'
            f'<figcaption class="chart-caption">그림. {label} 시험 그림</figcaption></figure>')


WIDE = _svg_fig(1300, 300, 14, "넓은")  # 흐름 약 5.4pt → 돌리면 약 7.7pt
TALL = _svg_fig(500, 1300, 14, "긴")  # 흐름 약 6.9pt(높이 상한) → 한 쪽이면 약 7.4pt
SMALL = _svg_fig(600, 200, 5, "작은")  # 글자 5px = 3.75pt → 어디에 두어도 7pt 아래


def _export(tmp: Path, body: str, *, allow: bool = False, name: str = "o.pdf"):
    _require_browser()
    wb = tmp / "wb"
    (wb / "P").mkdir(parents=True, exist_ok=True)
    (wb / "P" / "a.html").write_text(f'<main class="article" id="main">\n{body}\n</main>',
                                     encoding="utf-8")
    book = IRBook("그림 시험", [IRPart("P", "부", [IRChapter("1", "그림", "md/1.md")])],
                  [], {}, [], "sha256:" + "11" * 32)
    out = tmp / "out" / name
    try:
        rep = PdfBookExporter(load_tokens(), load_pdf_profile("tech_report")).export(
            wb, book, out, page_urls=["P/a.html"], allow_small_figures=allow)
    except PdfUnavailableError as e:
        pytest.skip(f"PDF 인쇄 불가 — {e}")
    return out, rep


def _body(*figs: str) -> str:
    parts = ['<h1 id="t">그림 배치</h1>', f"<p>{_PARA}</p>"]
    for f in figs:
        parts += [f, f"<p>{_PARA}</p>"]
    return "\n".join(parts)


@pytest.fixture(scope="module")
def placed(tmp_path_factory):
    return _export(tmp_path_factory.mktemp("f91"), _body(WIDE, TALL))


def _fig(rep, n: int) -> dict:
    return next(f for f in rep.figures if f["fig"].endswith(f"-{n}"))


def _rotated_chars(page) -> tuple[int, int]:
    """쪽 글자 가운데 (90° 돌아간 글자 수, 바로 선 글자 수)."""
    rot = [0, 0]

    def visit(text, cm, tm, _fd, _fs):
        n = len(text.strip())
        if not n:
            return
        b = tm[0] * cm[1] + tm[1] * cm[3]
        a = tm[0] * cm[0] + tm[1] * cm[2]
        rot[0 if abs(b) > abs(a) else 1] += n

    page.extract_text(visitor_text=visit)
    return rot[0], rot[1]


# ── 배치 판단(브라우저 없이) ──────────────────────────────────────
def _m(fig: str, min_pt, w, h, cap=20.0) -> dict:
    return {"fig": fig, "min_pt": min_pt, "w_pt": w, "h_pt": h, "cap_h_pt": cap}


def test_f91_place_flow_when_text_meets_min():
    t = load_tokens()
    assert place_figures([_m("a", 9.5, 300, 200)], t) == {"a": "flow"}
    assert place_figures([_m("b", None, 0, 0)], t) == {"b": "flow"}  # 글자 없는 그림


def test_f91_place_rotate_then_own_page_then_keep():
    t = load_tokens()
    tw, th = t.pt("print.page.text_width"), t.pt("print.page.text_height")
    wide = _m("wide", 5.4, tw, tw * 0.25)  # 판면 폭을 다 쓰는 넓은 그림 → 돌리면 커진다
    tall = _m("tall", 6.9, tw * 0.7, t.pt("print.figure_max_h"))  # 높이 상한에 걸린 그림
    tiny = _m("tiny", 3.0, tw * 0.9, tw * 0.3)
    got = place_figures([wide, tall, tiny], t)
    # tiny는 어디서도 하한을 못 지킨다 → v1.14 V-96: 글자가 가장 크게 나오는 자리(돌림 약 4.7pt > 한 쪽 약 3.3pt > 흐름 3.0pt)
    assert got == {"wide": "rotate90", "tall": "own_page", "tiny": "rotate90"}
    pt = predict_figure(tiny, t)
    assert pt["rotate90"] > pt["own_page"] > pt["flow"] and pt["rotate90"] < t.pt("print.size.min")
    p = predict_figure(wide, t)
    assert p["rotate90"] >= t.pt("print.size.min") > p["flow"]
    assert p["rotate90"] == pytest.approx(5.4 * min(th * pb.FIG_PAGE_FILL / tw,
                                                    (tw - 20) / (tw * 0.25)), abs=0.01)


def test_f91_place_prefers_upright_own_page_when_both_pass():
    """돌림·한 쪽 둘 다 하한을 지키면 바로 선 한 쪽(돌리지 않아도 읽힘)을 고른다(리뷰 1차)."""
    t = load_tokens()
    m = _m("both", 6.0, 200, 100)  # 제 크기로 찍힌 작은 그림 — 어느 상자에 맞춰 넣어도 커진다
    p = predict_figure(m, t)
    assert p["rotate90"] >= 7 and p["own_page"] >= 7
    assert place_figures([m], t) == {"both": "own_page"}


def test_f91_public_rule_q8_064_says_failure():
    """공개 규칙 Q8-064가 코드와 같은 말을 한다 — 하한 미달은 실패, 허용 옵션만 경고, small 미만은 목록."""
    from techdoc_core.rules.legacy_view import core_rows

    rules = core_rows()  # v1.12-k5: 본체 규칙 정본(bundles/core/rules/<영역>.yaml)의 옛 꼴 보기
    r = next(x for x in rules if x["id"] == "Q8-064")
    assert "실패" in r["title"] and "빌드는 막지 않" not in r["rule"]
    assert "tok.print.size.small" in r["rule"] and "tok.print.size.min" in r["rule"]
    assert all(e.get("level") != "경고" for e in r["enforce"])


def test_f91_below_small_listed_and_advice():
    """print.size.small 미만 그림은 목록(측정), 실패 문구는 원고에서 고칠 길을 구체적으로 안내한다."""
    rep = pb.PdfReport(path="o.pdf", kind="tech_report", pages=1, body_pt_mode=10.5, body_share=1,
                       type3_fonts=0, title_meta=True, outline_count=0, link_count=0,
                       chapter_start_wrong=[], overflow=[],
                       figures=[{"fig": "a", "page": 1, "placement": "flow", "min_pt": 8.0},
                                {"fig": "b", "page": 2, "placement": "flow", "min_pt": 9.5}],
                       figures_below_min=[{"fig": "c", "page": 3, "min_pt": 5.0, "floor_pt": 7.0,
                                           "best_pt": 6.0, "placement": "flow"}])
    assert pb.below_small(rep.figures, load_tokens()) == ["a"]
    text = "\n".join(rep.lines())
    assert "graph LR" in text and "나누" in text and "줄이" in text


def test_f91_figure_css_from_tokens_and_unsplittable():
    css = pb.figure_css()
    assert "break-inside:avoid" in css.replace(" ", "")
    assert "var(--tok-print-page-text-height)" in css and "rotate(-90deg)" in css
    from scripts.check_design_literals import scan

    assert scan([Path(pb.__file__)]) == []


# ── 실제 인쇄 ───────────────────────────────────────────────────
def test_f91_small_text_figure_rotated(placed):
    """흐름에서 하한 미달인 넓은 그림은 90° 돌린 한 쪽에 놓여 하한을 지킨다(줄이지 않음)."""
    out, rep = placed
    t = load_tokens()
    f = _fig(rep, 1)
    assert f["placement"] == "rotate90"
    assert f["flow_min_pt"] < t.pt("print.size.min") <= f["min_pt"]
    page = PdfReader(out).pages[f["page"] - 1]
    rot, upright = _rotated_chars(page)
    assert rot > upright  # 그 쪽은 그림 글(돌림)만 — 본문 문단은 앞뒤 쪽
    # 캡션도 같은 쪽에 함께 돌아 있다(변환 전 자리가 쪽 밖이면 다음 쪽으로 밀려 찍힌다)
    assert "넓은 시험 그림" in page.extract_text().replace("\n", "")
    assert not rep.figures_below_min


def test_f91_still_small_goes_own_page(placed):
    """돌려도 미달인 긴 그림은 한 쪽(세로) 전체에 놓여 하한을 지킨다."""
    out, rep = placed
    t = load_tokens()
    f = _fig(rep, 2)
    assert f["placement"] == "own_page"
    assert f["flow_min_pt"] < t.pt("print.size.min") <= f["min_pt"]
    text = PdfReader(out).pages[f["page"] - 1].extract_text()
    assert "긴0-0" in text and "그림 앞뒤 본문" not in text  # 한 쪽에 그림만
    assert "긴 시험 그림" in text.replace("\n", "")  # 캡션도 같은 쪽
    assert not rep.problems(), rep.lines()


def test_f91_no_figure_split(placed, tmp_path):
    """어떤 그림도 두 쪽에 걸치지 않는다 — 시작·끝 자리가 같은 쪽(쪼개기 없음)."""
    _out, rep = placed
    assert rep.figures and rep.figures_split == []
    for f in rep.figures:
        assert f["page"] == f["end_page"]
    # 쪽 끝 가까이에 오는 흐름 그림도 다음 쪽으로 통째로 넘어간다
    body = _body(*([_svg_fig(600, 380, 14, f"흐름{i}") for i in range(6)]))
    _o, rep2 = _export(tmp_path, body)
    assert len(rep2.figures) == 6 and rep2.figures_split == []
    assert {f["placement"] for f in rep2.figures} == {"flow"}
    assert len({f["page"] for f in rep2.figures}) > 1


def test_f91_below_min_fails_not_shrinks(tmp_path):
    """어디에 두어도 하한 미달이면 실패(problems) — 글자를 줄이거나 지우지 않고 그대로 둔다."""
    out, rep = _export(tmp_path, _body(SMALL))
    t = load_tokens()
    assert len(rep.figures_below_min) == 1
    bad = rep.figures_below_min[0]
    # 줄이지 않는다: 원래 흐름 크기(글자 5px = 3.75pt) 이상이고, 하한 미만이면 실패(v1.14 V-96: 자리는 글자가
    # 가장 크게 나오는 배치라 흐름보다 커질 수 있다)
    flow_pt = 5 * 0.75
    assert bad["min_pt"] >= flow_pt - 0.05
    assert bad["floor_pt"] == t.pt("print.size.min") and bad["min_pt"] < bad["floor_pt"]
    assert bad["best_pt"] < bad["floor_pt"]
    assert bad["placement"] in ("flow", "rotate90", "own_page")
    assert _fig(rep, 1)["placement"] == bad["placement"]
    assert rep.problems() and any("하한" in x for x in rep.lines())
    assert "작은0-0" in "".join(p.extract_text() for p in PdfReader(out).pages)
    data = json.loads((out.parent / "pdf_report.json").read_text(encoding="utf-8"))
    assert data["figures_below_min"][0]["fig"] == bad["fig"]
    # --allow-small-figures 만 경고로 강등한다
    _o2, rep2 = _export(tmp_path / "allow", _body(SMALL), allow=True)
    assert rep2.figures_below_min and not rep2.problems()
    assert any("경고" in x and "하한" in x for x in rep2.lines())


def test_f91_figure_font_is_body_font(tmp_path):
    """mermaid·차트 그림 글자의 글꼴은 본문 글꼴 토큰 그대로(다른 글꼴로 바꾸지 않음)."""
    mer = '<pre class="mermaid">graph LR\n  A[관측] --&gt; B[판단]</pre>'
    _o, rep = _export(tmp_path, _body(mer, _svg_fig(400, 120, 13, "글꼴")))
    body = load_tokens().css("font.body")
    assert len(rep.figures) == 2
    norm = pb.norm_family
    for f in rep.figures:
        assert f["fonts"] and all(norm(x) == norm(body) for x in f["fonts"]), f
    assert rep.figure_fonts_off == []


_KINDS = {
    "gantt": "gantt\n dateFormat YYYY-MM-DD\n title 일정\n section 준비\n 설치 :a1, 2024-01-01, 10d\n"
             " 시험 :after a1, 5d",
    "sequence": "sequenceDiagram\n 농가-&gt;&gt;센서: 요청\n Note right of 센서: 메모\n"
                " 센서--&gt;&gt;농가: 응답",
    "pie": 'pie title 비중\n "관수" : 40\n "방제" : 60',
}


def test_f91_mermaid_kinds_token_font_and_size(tmp_path):
    """간트·시퀀스·파이도 그림 글자 = 본문 글꼴 토큰·한 크기(print.size.small) — 종류별 기본값이 새지 않는다
    (리뷰 1차: 간트 축이 다른 글꼴이면 figure_fonts_off로 정상 원고가 종료 1)."""
    figs = [f'<pre class="mermaid">{src}</pre>' for src in _KINDS.values()]
    _o, rep = _export(tmp_path, _body(*figs), allow=True)
    t = load_tokens()
    assert len(rep.figures) == 3 and not rep.figure_errors
    assert rep.figure_fonts_off == [], rep.figure_fonts_off
    for f, kind in zip(rep.figures, _KINDS, strict=True):
        assert f["text_pt"] == [t.pt("print.size.small")], (kind, f["text_pt"])


def test_f91_webbook_and_pdf_share_mermaid_config(tmp_path):
    """웹북(webbook.js)과 PDF 인쇄 HTML이 같은 mermaid 설정 함수(assets/mermaid-config.js)를 쓴다."""
    from techdoc_core.renderers.webbook import ASSETS_DIR, WebbookExporter

    shared = (ASSETS_DIR / "mermaid-config.js").read_text(encoding="utf-8")
    assert "window.tdMermaidConfig" in shared
    cards = tmp_path / "cards"
    cards.mkdir()
    card = {"card_id": "1.1", "title": "도표",
            "sections": {"s1": {"title": "개요", "body": "본문.\n\n```mermaid\ngraph LR\n  A --> B\n```"}}}
    (cards / "1.1_card.json").write_text(json.dumps(card, ensure_ascii=False), encoding="utf-8")
    wb = tmp_path / "wb"
    WebbookExporter().export(cards, wb, title="공용")
    js = (wb / "assets" / "webbook.js").read_text(encoding="utf-8")
    assert "window.tdMermaidConfig = function" in js and "tdMermaidConfig(" in js.split(
        "window.tdMermaidConfig = function", 1)[1]
    assert "window.tdMermaidConfig = function" in pb._BOOT


def test_f91_pdf_figures_deterministic(placed, tmp_path):
    """G13 — 돌림·한 쪽 배치가 든 PDF도 두 번 만들면 같은 바이트."""
    out, _rep = placed
    again, _r = _export(tmp_path, _body(WIDE, TALL))
    assert hashlib.sha256(out.read_bytes()).hexdigest() == \
        hashlib.sha256(again.read_bytes()).hexdigest()


def test_f91_render_cli_small_figure_exit_code(tmp_path, monkeypatch, capsys):
    """render --pdf: 하한 미달 그림은 종료 1·stderr, --allow-small-figures면 경고·종료 0."""
    _require_browser()
    from scripts import render

    cards = tmp_path / "cards"
    cards.mkdir()
    chain = " --> ".join(f"N{i}[단계{i}]" for i in range(60))  # 아주 긴 가로 도표
    card = {"card_id": "1.1", "title": "도표",
            "sections": {"s1": {"title": "개요", "body": f"본문.\n\n```mermaid\ngraph LR\n  {chain}\n```"}}}
    (cards / "1.1_card.json").write_text(json.dumps(card, ensure_ascii=False), encoding="utf-8")
    codes = []
    for extra in ([], ["--allow-small-figures"]):
        out = tmp_path / ("o" + str(len(codes)))
        monkeypatch.setattr("sys.argv", ["render", "--pdf", "--cards-dir", str(cards), "-o",
                                         str(out), "--title", "도표 시험", "--gate", "off", *extra])
        codes.append(render.main())
        if codes[-1] == 2:
            pytest.skip("PDF 인쇄 불가")
        codes.append(capsys.readouterr().err)
    assert codes[0] == 1 and "하한" in codes[1] and "그림" in codes[1]
    assert codes[2] == 0 and "경고" in codes[3]


def test_f91_doctor_warns_when_body_font_missing():
    """그림·본문 글꼴은 토큰 첫 글꼴 — 설치돼 있지 않으면 doctor가 경고(대체 글꼴 이름을 알린다)."""
    from scripts.doctor import DoctorResult, check_body_font

    r = DoctorResult()
    check_body_font(r, available={"Malgun Gothic"}, bundled=[])   # 동봉 글꼴이 없는 경우(V-90 뒤)
    c = r.checks[-1]
    assert c["status"] == "WARN" and "Malgun Gothic" in c["detail"]
    r2 = DoctorResult()
    first = load_tokens().get("font.body")[0]
    check_body_font(r2, available={first}, bundled=[])
    assert r2.checks[-1]["status"] == "OK"


def test_f91_doctor_survives_cp949_console(monkeypatch, tmp_path):
    """글꼴 경고 상세의 「—」·한글이 cp949 콘솔에서 진단 전체를 멈추지 않는다(리뷰 1차, G14 공용 가드)."""
    import io
    import sys

    from scripts import doctor

    raw = io.BytesIO()
    monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(raw, encoding="cp949"))
    monkeypatch.setattr(sys, "argv", ["doctor", "--output", str(tmp_path)])
    monkeypatch.setattr(doctor, "check_playwright_chromium", lambda r: None)
    real = doctor.check_body_font
    monkeypatch.setattr(doctor, "check_body_font", lambda r: real(r, available={"Malgun Gothic"},
                                                                    bundled=[]))
    doctor.main()
    sys.stdout.flush()
    out = raw.getvalue().decode("utf-8", errors="replace")
    assert "body font" in out and "Malgun Gothic" in out


def test_f91_prediction_matches_math():
    """예측 = 지금 최소 글자 x 상자 비율(둘 중 작은 쪽) — 반올림만."""
    t = load_tokens()
    tw = t.pt("print.page.text_width")
    th = t.pt("print.page.text_height") * pb.FIG_PAGE_FILL
    p = predict_figure(_m("x", 6.0, 300, 600, cap=30), t)
    assert p["own_page"] == pytest.approx(6.0 * min(tw / 300, (th - 30) / 600), abs=0.01)
    assert p["rotate90"] == pytest.approx(6.0 * min(th / 300, (tw - 30) / 600), abs=0.01)
    assert math.isclose(p["flow"], 6.0)
