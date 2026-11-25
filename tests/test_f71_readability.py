"""F71 ②~⑤ — 캡션 태깅·표 정규화·핵심요약 작성 규칙·가독성 게이트 (v1.12-c5).

c3(차트 ①)·c4(웹 그림 글자)에 이어 콜아웃·캡션·표 정규화·핵심요약 지시·가독성 정량 게이트를 채운다.
가독성 지표 5종 중 이미 있는 게이트(PLG-FG-visual_density·V15·V91)와 겹치는 것은 새로 만들지 않고
대응만 둔다(F111 — 같은 결함을 두 게이트가 세지 않는다).
"""

from pathlib import Path

import techdoc_core.qc.gates  # noqa: F401 — 게이트 등록
from techdoc_core.bundles.loader import (
    core_bundle_dir,
    kinds_bundle_dir,
    load_gate_specs,
    read_kind_bundle,
)
from techdoc_core.qc.adapters_output import build_output_model
from techdoc_core.qc.config import default_config
from techdoc_core.qc.engine import run_qc, run_selftests
from techdoc_core.qc.gates.readability import READABILITY_INDICATORS
from techdoc_core.qc.registry import REGISTRY, sample_model
from techdoc_core.renderers.webbook_md2html import md_to_html

PLUGIN = Path(__file__).resolve().parents[1]
PROMPTS = PLUGIN / "prompts"
CSS = PLUGIN / "techdoc_core" / "renderers" / "assets" / "webbook-reader.css"


def _card(body: str, **kw) -> dict:
    return {"sections": {"s1": {"title": "본문", "body": body}}, **kw}


def _run(gid: str, model):
    return REGISTRY[gid](model)


# ── ③ 캡션 태깅 ──────────────────────────────────────────────────────────


def test_f71_caption_tagged_and_centered():
    """F71 ③ — `**그림 N-M.**`·`표 N-M.` 단락에 class="caption"(웹북 CSS가 가운데 정렬)."""
    html, _ = md_to_html("**그림 1-1.** 관수 흐름\n\n본문 문장이다.\n\n표 2-3. 센서 사양\n")
    assert '<p class="caption"><strong>그림 1-1.</strong> 관수 흐름</p>' in html
    assert '<p class="caption">표 2-3. 센서 사양</p>' in html
    assert "<p>본문 문장이다.</p>" in html  # 일반 문단은 그대로
    css = CSS.read_text(encoding="utf-8")
    rule = css[css.index(".article .caption{") :]
    assert "text-align:center" in rule[: rule.index("}")]


def test_f71_caption_tag_skips_body_sentences():
    """F71 ③ — 본문 문장 「표 3-2는 …」·「그림처럼 …」은 캡션이 아니다."""
    html, _ = md_to_html("표 3-2는 값이 크다.\n\n그림처럼 물이 흐른다.\n")
    assert 'class="caption"' not in html


def test_f71_caption_tag_roman_bold_without_period():
    """F71 ③·F82 — 로마 숫자 문서의 「**표 I.1-1 제목**」(번호 뒤 마침표 없음)도 캡션."""
    html, _ = md_to_html("**표 II.3-1 관측 항목**\n")
    assert '<p class="caption"><strong>표 II.3-1 관측 항목</strong></p>' in html


# ── ③ 표 정규화 ──────────────────────────────────────────────────────────


def test_f71_tables_normalized():
    """F71 ③ — 표 행 사이 빈 줄을 걷어 한 표로, 표 바로 뒤 문단은 빈 줄로 떼어 삼켜지지 않게."""
    md = "| 항목 | 값 |\n\n|---|---|\n| 가 | 1 |\n\n| 나 | 2 |\n바로 뒤 문단이다.\n"
    html, _ = md_to_html(md)
    assert html.count("<table>") == 1
    assert "<td>나</td>" in html and "<p>바로 뒤 문단이다.</p>" in html
    assert "| 항목 |" not in html  # 원시 파이프가 남지 않음


def test_f71_tables_normalize_keeps_separate_tables_and_code():
    """F71 ③ — 구분선을 가진 다음 표는 합치지 않고, 코드 블록 안 빈 줄은 건드리지 않는다."""
    md = (
        "| a | b |\n|---|---|\n| 1 | 2 |\n\n| c | d |\n|---|---|\n| 3 | 4 |\n\n"
        "```text\n| x |\n\n| y |\n```\n"
    )
    html, _ = md_to_html(md)
    assert html.count("<table>") == 2
    assert "| x |\n\n| y |" in html


def test_f71_tables_normalize_deterministic():
    md = "| a | b |\n\n|---|---|\n| 1 | 2 |\n텍스트\n"
    assert md_to_html(md) == md_to_html(md)


def test_f71_caption_tag_skips_emphasized_body_sentences():
    """F71③ 리뷰 1차 — 「**그림 1**에서 보듯 …」「*그림 2* 참고하라는 문장이다.」는 본문이다."""
    html, _ = md_to_html("**그림 1**에서 보듯 증가한다.\n\n*그림 2* 참고하라는 문장이다.\n")
    assert 'class="caption"' not in html
    html, _ = md_to_html("*그림 3-1. 관수 흐름*\n")
    assert '<p class="caption"><em>그림 3-1. 관수 흐름</em></p>' in html


def test_f71_tables_normalize_review1_no_overjoin():
    """F71③ 리뷰 1차 — 구분선 없는 파이프 문단 둘·두 줄 띄운 주석 행은 표로 잇지 않는다."""
    from techdoc_core.renderers.webbook_md2html import _normalize_tables

    two_paras = "| 가 나 |\n\n| 다 라 |\n"
    assert _normalize_tables(two_paras) == two_paras
    note = "| a | b |\n|---|---|\n| 1 | 2 |\n\n\n| 주: 단위 원 |\n"
    assert _normalize_tables(note) == note
    # 머리행·구분선을 가진 표의 한 줄 띈 연속 행은 잇는다
    assert _normalize_tables("| a | b |\n|---|---|\n| 1 | 2 |\n\n| 3 | 4 |\n") == (
        "| a | b |\n|---|---|\n| 1 | 2 |\n| 3 | 4 |\n"
    )


def test_f71_table_split_gate_matches_normalizer():
    """끊긴 표 게이트는 렌더러가 잇는 자리만 센다(같은 판정)."""
    for body in ("| 가 나 |\n\n| 다 라 |\n", "| a | b |\n|---|---|\n| 1 | 2 |\n\n\n| 주: 원 |\n"):
        assert _run("PLG-RD-table_split", sample_model(cards={"1.1": _card(body)})).findings == []


def test_f71_tech_report_visual_density_per_1000_default():
    """F71⑤ 리뷰 1차 — 기술보고서 문서 종류는 천 자당 1.0을 싣는다(경고, 요구 R6-1)."""
    from techdoc_core.qc.config import validate_extra

    extra = read_kind_bundle(kinds_bundle_dir() / "tech_report")["extra"]
    assert extra["readability"]["min_visual_per_1000"] == 1.0
    validate_extra(extra)
    spec = load_gate_specs([("core", core_bundle_dir())])["PLG-FG-visual_density"]
    assert spec.level == "경고"
    assert (
        "PLG-FG-visual_density" not in read_kind_bundle(kinds_bundle_dir() / "tech_report")["level"]
    )


# ── ② 콜아웃(b6에서 들어옴) — 다섯 종류가 범용 class로 ─────────────────────────


def test_f71_callouts_five_kinds():
    """F71 ② — 정의·주의·수식·핵심·예시 상자가 범용 class와 CSS를 갖는다(v1.12-b6 흡수분 확인)."""
    css = CSS.read_text(encoding="utf-8")
    for ko, en in (
        ("정의", "definition"),
        ("주의", "caution"),
        ("수식", "formula"),
        ("핵심", "key"),
        ("예시", "example"),
    ):
        html, _ = md_to_html(f'!!! {ko} "제목"\n    내용이다.\n')
        assert f'class="admonition {en}"' in html, ko
        assert f".admonition.{en}" in css, en


# ── ④ 핵심요약 작성 규칙 ──────────────────────────────────────────────────


def test_f71_writer_prompts_have_quick_summary_rule():
    """F71 ④ — 작성 지시문 셋이 `quick_summary.summary`를 채우게 한다(V21 옛 꼴 칸과 같은 이름)."""
    for name in ("tech_card.md", "project_card.md", "product_card.md"):
        text = (PROMPTS / name).read_text(encoding="utf-8")
        assert "quick_summary" in text and '"summary"' in text, name
        sec = text[text.index("## 핵심요약") :]
        for must in ("고유 명제", "수치", "상투구", "행위 서술", "REF"):
            assert must in sec, (name, must)
        assert "`quick_summary`" in text[text.index("## 출력 형식") :], name


# ── ⑤ 가독성 게이트 ──────────────────────────────────────────────────────


def test_f71_readability_gates_registered():
    """F71 ⑤ — 지표 5종이 새 게이트 또는 기존 게이트에 대응한다(겹치는 지표는 새로 만들지 않음)."""
    specs = load_gate_specs([("core", core_bundle_dir())])
    assert set(READABILITY_INDICATORS) == {
        "visual_density",
        "text_wall",
        "quick_summary_present",
        "quick_summary_no_ref",
        "table_defects",
    }
    for ind, gids in READABILITY_INDICATORS.items():
        assert gids, ind
        for gid in gids:
            assert gid in REGISTRY and gid in specs, (ind, gid)
    # 겹치는 지표는 기존 게이트로 — 새 게이트를 만들지 않는다
    assert READABILITY_INDICATORS["visual_density"] == ("PLG-FG-visual_density",)
    assert "V15" in READABILITY_INDICATORS["table_defects"]
    assert "V91" in READABILITY_INDICATORS["table_defects"]
    for gid in (
        "PLG-RD-text_wall",
        "PLG-RD-quick_summary_missing",
        "PLG-RD-quick_summary_ref",
        "PLG-RD-table_split",
    ):
        assert specs[gid].level == "경고" and specs[gid].layer == "본체", gid  # E18 ④
        assert run_selftests({gid: REGISTRY[gid]}) == [], gid


def test_f71_methodology_quick_summary_left_to_v21():
    """F71 ⑤·F111 — methodology는 V21이 핵심요약 없음을 세므로 같은 지적을 끈다."""
    off = read_kind_bundle(kinds_bundle_dir() / "methodology")["off"]
    assert "PLG-RD-quick_summary_missing" in off


def test_f71_text_wall_flagged_and_ok():
    wall = "가" * 1200
    split = "가" * 600 + "\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\n" + "나" * 600
    out = _run("PLG-RD-text_wall", sample_model(cards={"1.1": _card(wall)}))
    assert len(out.findings) == 1 and "1200" in out.findings[0].msg
    assert _run("PLG-RD-text_wall", sample_model(cards={"1.1": _card(split)})).findings == []
    # 상자·도표 펜스도 글 덩어리를 끊는다
    boxed = "가" * 600 + '\n\n!!! 핵심 "요점"\n    상자 글이다.\n\n' + "나" * 600
    assert _run("PLG-RD-text_wall", sample_model(cards={"1.1": _card(boxed)})).findings == []


def test_f71_text_wall_limit_from_config():
    m = sample_model(
        cards={"1.1": _card("가" * 1200)}, extra={"readability": {"max_text_run": 2000}}
    )
    assert _run("PLG-RD-text_wall", m).findings == []


def test_f71_quick_summary_missing_and_present():
    body = "본문이다."
    miss = sample_model(cards={"1.1": _card(body), "0.1": _card(body)})
    out = _run("PLG-RD-quick_summary_missing", miss)
    assert [f.loc.split("|")[0] for f in out.findings] == ["1.1"]  # 앞붙이(0.x)는 요약을 두지 않음
    ok = sample_model(
        cards={
            "1.1": _card(body, quick_summary={"summary": "토양 수분 센서는 관수량을 18% 줄였다."})
        }
    )
    assert _run("PLG-RD-quick_summary_missing", ok).findings == []


def test_f71_quick_summary_ref_flagged_and_ok():
    bad = sample_model(
        cards={"1.1": _card("x", quick_summary={"summary": "관수량을 18% 줄였다 [REF-012]."})}
    )
    out = _run("PLG-RD-quick_summary_ref", bad)
    assert len(out.findings) == 1 and "REF-012" in out.findings[0].msg
    ok = sample_model(cards={"1.1": _card("x", quick_summary="관수량을 18% 줄였다.")})
    assert _run("PLG-RD-quick_summary_ref", ok).findings == []


def test_f71_table_split_flagged_and_ok():
    split = "| a | b |\n\n|---|---|\n| 1 | 2 |\n\n| 3 | 4 |\n"
    out = _run("PLG-RD-table_split", sample_model(cards={"1.1": _card(split)}))
    assert len(out.findings) == 2  # 머리행-구분선 사이, 행 사이
    assert len({(f.loc, f.msg) for f in out.findings}) == 2  # 고유 지적(F111)
    two = "| a | b |\n|---|---|\n| 1 | 2 |\n\n| c | d |\n|---|---|\n| 3 | 4 |\n"
    assert _run("PLG-RD-table_split", sample_model(cards={"1.1": _card(two)})).findings == []


def test_f71_visual_density_per_1000_from_config():
    """F71 ⑤ — 시각 밀도는 기존 PLG-FG-visual_density가 맡고, 천 자당 기준은 설정으로 올린다.

    기본(설정 없음)은 format_gate 기준(4,000자당 1개) 그대로 — 범용 기본값(E17)."""
    body = "가" * 1900 + "\n\n| a | b |\n|---|---|\n| 1 | 2 |\n"
    plain = sample_model(cards={"1.1": _card(body)})
    assert _run("PLG-FG-visual_density", plain).findings == []
    strict = sample_model(
        cards={"1.1": _card(body)}, extra={"readability": {"min_visual_per_1000": 1.0}}
    )
    out = _run("PLG-FG-visual_density", strict)
    assert len(out.findings) == 1 and "천 자당" in out.findings[0].msg
    chart = '\n\n```chart\n{"type": "bar"}\n```\n'
    dense = sample_model(
        cards={"1.1": _card(body + chart)}, extra={"readability": {"min_visual_per_1000": 1.0}}
    )
    assert _run("PLG-FG-visual_density", dense).findings == []  # 차트도 시각 요소


# ── c4에서 넘어온 것: figure_report.json → qc ───────────────────────────────


def _webbook(tmp_path: Path) -> Path:
    (tmp_path / "index.html").write_text(
        '<!doctype html><html><head><title>t</title></head><body><main class="cover">표지</main>'
        "</body></html>",
        encoding="utf-8",
    )
    return tmp_path


def test_f91_qc_reads_figure_report(tmp_path):
    """F91 — `render --webbook --measure`가 쓴 figure_report.json을 qc가 V80 계열 게이트로 보고한다."""
    from techdoc_core.render.measure import FIG_GATE_ID, build_report, write_report

    wb = _webbook(tmp_path)
    write_report(
        build_report(
            [
                {"page": "p/a.html", "fig_id": "fig-1", "viewport": 400, "min_px": 8.0},
                {"page": "p/a.html", "fig_id": "fig-2", "viewport": 400, "min_px": 12.0},
                {"page": "p/a.html", "fig_id": "fig-3", "viewport": 400, "min_px": None},
            ],
            min_px=11,
        ),
        wb,
    )
    model = sample_model(root=tmp_path, cards={"1.1": _card("글")})
    model.output = build_output_model(wb)
    assert model.output.figure_report["gate"] == FIG_GATE_ID
    specs = {FIG_GATE_ID: load_gate_specs([("core", core_bundle_dir())])[FIG_GATE_ID]}
    rep = run_qc(model, specs, {FIG_GATE_ID: REGISTRY[FIG_GATE_ID]}, default_config(tmp_path))
    r = rep["results"][0]
    assert r["verdict"] == "fail" and r["count"] == 1 and r["targets_read"] == 3
    assert "fig-1" in r["items"][0]["msg"] and "8" in r["items"][0]["msg"]
    assert "V80" in specs[FIG_GATE_ID].title  # V80 계열(화면 측 그림 글자)


def test_f91_figure_report_absent_is_no_target(tmp_path):
    from techdoc_core.render.measure import FIG_GATE_ID

    model = sample_model(root=tmp_path, cards={"1.1": _card("글")})
    model.output = build_output_model(_webbook(tmp_path))
    assert model.output.figure_report is None
    specs = {FIG_GATE_ID: load_gate_specs([("core", core_bundle_dir())])[FIG_GATE_ID]}
    rep = run_qc(model, specs, {FIG_GATE_ID: REGISTRY[FIG_GATE_ID]}, default_config(tmp_path))
    assert rep["results"][0]["verdict"] == "no-target"
    model.output = None  # 웹북 자체가 없어도 대상 없음
    rep = run_qc(model, specs, {FIG_GATE_ID: REGISTRY[FIG_GATE_ID]}, default_config(tmp_path))
    assert rep["results"][0]["verdict"] == "no-target"


def test_f91_figure_report_broken_json_reported(tmp_path):
    """깨진 보고서는 조용히 통과시키지 않는다 — 지적 1건."""
    from techdoc_core.render.measure import FIG_GATE_ID, REPORT_NAME

    wb = _webbook(tmp_path)
    (wb / REPORT_NAME).write_text("{깨짐", encoding="utf-8")
    model = sample_model(root=tmp_path)
    model.output = build_output_model(wb)
    out = REGISTRY[FIG_GATE_ID](model)
    assert len(out.findings) == 1 and "읽지 못" in out.findings[0].msg
