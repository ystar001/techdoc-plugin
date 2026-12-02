"""F117 — 렌더되지 않는 칸은 막음에서 뺀다 (v1.12-f9).

렌더러가 실제로 싣는 카드 칸(`RENDERED_CARD_FIELDS`, 설정 `render.fields`로 더함)에 없는 칸의 지적은
독자가 보지 못하는 결함이라 V21이 「기록만」(확인 목록)으로 낸다. 칸이 실리면 그대로 판정한다.
V87 카드 칸 판정도 같은 상수를 쓴다(F109 일관). 핵심요약 칸 이름·한계는 문서 종류 규약(kind.yaml)이고
writer 지시문과 같아야 한다.
"""
from __future__ import annotations

import re
from pathlib import Path

import yaml

from techdoc_core.bundles.schema import GateSpec
from techdoc_core.qc.config import default_config, load_config
from techdoc_core.qc.engine import run_qc
from techdoc_core.qc.gates import leak, structure  # noqa: F401  (게이트 등록)
from techdoc_core.qc.registry import RECORD_KIND, REGISTRY, sample_model
from techdoc_core.renderers import markdown_tree, webbook

PLUGIN = Path(__file__).resolve().parents[1]

# 길이 미달 + 폐지 칸. 폐지 칸 이름은 렌더러가 싣지 않는 하위 칸(`tldr`)으로 — `one_sentence`는 검증
# V-08부터 핵심요약 상자에 실린다(실리는 폐지 칸의 지적은 막음 판정, 아래 test_v08_*).
BAD_QS = {"summary": "짧다.", "tldr": "남은 한 줄 정리."}


def _card(**more):
    return {"sections": {"sec1": {"title": "본문", "body": "본문 글 " * 40}}, **more}


def _model(render_fields=(), **kw):
    m = sample_model(kind="methodology", cards={"1.1": _card(quick_summary=BAD_QS)},
                     extra={"structure": {"summary_retired_fields": ["tldr"]}}, **kw)
    m.render_fields = tuple(render_fields)
    return m


def _engine(model, gid):
    spec = GateSpec(id=gid, title=gid, layer="본체", level="막음", inputs=["cards"])
    rep = run_qc(model, {gid: spec}, {gid: REGISTRY[gid]}, default_config(Path(".")))
    return rep["results"][0], rep["summary"]


def test_f117_rendered_card_fields_constant_shared():
    assert webbook.RENDERED_CARD_FIELDS == markdown_tree.RENDERED_CARD_FIELDS
    assert {"sections", "blocks", "figures", "diagrams"} <= set(markdown_tree.RENDERED_CARD_FIELDS)
    # 카드 맨 위 핵심요약 상자 — 한 줄 정리·요약·목표·핵심 질문·요점이 실린다(검증 V-08), 메모 칸은 아니다
    assert {"quick_summary.summary", "quick_summary.goal", "quick_summary.questions",
            "quick_summary.one_sentence", "quick_summary.key_points"} <= set(
        markdown_tree.RENDERED_CARD_FIELDS)
    assert "scope_note" not in markdown_tree.RENDERED_CARD_FIELDS
    m = sample_model()
    assert m.field_rendered("quick_summary")  # 실리는 하위 칸이 있으면 칸 자체도(없음 판정)
    assert m.field_rendered("quick_summary.summary")
    assert m.field_rendered("quick_summary.one_sentence")
    assert not m.field_rendered("quick_summary.tldr")


def test_f117_unrendered_field_not_blocking():
    """실리지 않는 칸(폐지 칸 tldr — 상자에 나오지 않음)의 V21 지적은 기록만, 실리는 요약은 막음."""
    out = REGISTRY["V21"](_model())
    assert len(out.findings) == 2  # 지적은 사라지지 않는다
    rec = [f for f in out.findings if f.kind == RECORD_KIND]
    assert len(rec) == 1 and "tldr" in rec[0].msg and "렌더되지 않는 칸" in rec[0].msg


def test_v08_rendered_retired_one_sentence_is_judged():
    """검증 V-08 — 한 줄 정리는 이제 상자에 실리므로, 문서 규약이 폐지한 칸이면 독자가 보는 지적(판정)."""
    m = sample_model(kind="methodology",
                     cards={"1.1": _card(quick_summary={"summary": "짧다.", "one_sentence": "남음."})},
                     extra={"structure": {"summary_retired_fields": ["one_sentence"]}})
    out = REGISTRY["V21"](m)
    left = [f for f in out.findings if "one_sentence" in f.msg]
    assert len(left) == 1 and left[0].kind == ""
    row, summary = _engine(_model(), "V21")
    assert row["count"] == 1 and summary["blocking_total"] == 1
    assert len(row["records"]) == 1 and summary["record_items"] == 1


def test_f117_rendered_field_checked():
    """기본 렌더러가 싣는 요약은 판정(막음), 설정 `render.fields`가 칸을 더 실으면 그 칸도 판정."""
    out = REGISTRY["V21"](_model())
    assert [f.kind for f in out.findings if "핵심요약 —" in f.msg] == [""]
    out = REGISTRY["V21"](_model(render_fields=["quick_summary"]))
    assert len(out.findings) == 2 and all(f.kind == "" for f in out.findings)
    row, summary = _engine(_model(render_fields=["quick_summary"]), "V21")
    assert row["count"] == 2 and summary["blocking_total"] == 2


def test_f117_missing_summary_blocks_when_box_rendered():
    m = sample_model(kind="methodology", cards={"1.1": _card()})
    out = REGISTRY["V21"](m)
    assert len(out.findings) == 1 and out.findings[0].kind == ""


def _plain_card():
    return {"id": "1.1", "title": "센서 교정",
            "sections": {"sec1": {"title": "원리", "body": "교정은 기준값과 비교한다."}}}


def test_f117_card_without_quick_summary_renders_unchanged():
    """핵심요약이 없는 카드의 md는 이전과 같다(상자 없음)."""
    _title, md = markdown_tree.render_group_md("1.1", [_plain_card()])
    assert md == "# 1.1 — 센서 교정\n\n## 원리\n\n교정은 기준값과 비교한다.\n"


def test_f117_quick_summary_box_rendered_top_of_card():
    """카드 맨 위(제목 바로 아래)에 핵심요약 상자 — 트리·IR·웹북·PDF·DOCX가 같은 md를 쓴다."""
    card = {**_plain_card(), "quick_summary": {"summary": "교정 주기를 두 배로 늘리면 오차가 30% 커진다.",
                                               "one_sentence": "한 줄 정리 칸."}}
    _title, md = markdown_tree.render_group_md("1.1", [card])
    head = md.split("## 원리")[0]
    assert '!!! 핵심 "핵심요약"' in head and "    교정 주기를 두 배로" in head
    assert "    한 줄 정리 칸." in head  # 검증 V-08 — 옛 원고의 한 줄 정리도 싣는다(상자 첫 줄)
    goal = {**_plain_card(), "quick_summary": {"goal": "교정 원리를 설명할 수 있다.",
                                               "questions": ["기준값은 무엇인가?", "주기는?"]}}
    _t, md = markdown_tree.render_group_md("1.1", [goal])
    assert "이 절의 목표" in md and "    - 기준값은 무엇인가?" in md
    from techdoc_core.renderers.webbook_md2html import md_to_html
    html = md_to_html(md.split("## 원리")[0])[0]
    assert 'class="admonition key' in html and "기준값은 무엇인가?" in html
    # 분할 카드 — 조각마다 제 요약을 그 조각 앞에
    a = {**_plain_card(), "id": "1.1.L1", "quick_summary": {"summary": "첫 조각 요약 문장이다."}}
    b = {"id": "1.1.L2", "sections": {"sec2": {"title": "사례", "body": "사례 글."}},
         "quick_summary": {"summary": "둘째 조각 요약 문장이다."}}
    _t, md = markdown_tree.render_group_md("1.1", [a, b])
    assert md.index("첫 조각 요약") < md.index("## 원리") < md.index("둘째 조각 요약") < md.index("## 사례")


def test_f117_render_fields_config(tmp_path):
    (tmp_path / "techdoc.project.yaml").write_text(
        "kind: methodology\nrender:\n  fields: [quick_summary]\n", encoding="utf-8")
    assert load_config(tmp_path).render_fields == ["quick_summary"]
    (tmp_path / "techdoc.project.yaml").write_text("render:\n  fields: quick_summary\n",
                                                   encoding="utf-8")
    import pytest

    from techdoc_core.qc.config import ConfigError
    with pytest.raises(ConfigError, match=r"render.fields"):
        load_config(tmp_path)


def test_f117_adapter_passes_render_fields(tmp_path):
    from techdoc_core.qc.adapters import build_model

    (tmp_path / "techdoc.project.yaml").write_text(
        "kind: methodology\nrender:\n  fields: [quick_summary]\n", encoding="utf-8")
    cfg = load_config(tmp_path)
    assert build_model(tmp_path, cfg).render_fields == ("quick_summary",)


def test_f117_v87_card_fields_follow_rendered_constant():
    """V87(카드만 있는 산출물) — 실리지 않는 메모 칸의 흔적은 기록만, 실리는 칸이면 판정(F109 일관)."""
    cards = {"3.2.L1": {"scope_note": "이 카드는 원리만 다룬다."}}
    m = sample_model(cards=cards)
    out = REGISTRY["V87"](m)
    assert len(out.findings) == 1 and out.findings[0].kind == RECORD_KIND
    m.render_fields = ("scope_note",)
    assert REGISTRY["V87"](m).findings[0].kind == ""


def _kind_extra(kind: str) -> dict:
    data = yaml.safe_load((PLUGIN / "bundles" / "kinds" / kind / "kind.yaml").read_text(
        encoding="utf-8"))
    return data["extra"]["structure"]


def test_f117_writer_prompt_fields_match_kind_convention():
    """writer 지시문(c5)의 핵심요약 칸 이름·한계가 문서 종류 규약과 같다."""
    conv = _kind_extra("tech_report")
    fields, lim = conv["summary_fields"], conv["summary_limits"]
    assert fields == ["summary"]
    assert lim == structure.SUMMARY_LIMITS  # 규약 값 = V21 옛 꼴 한계
    for name in ("tech_card.md", "project_card.md", "product_card.md"):
        text = (PLUGIN / "prompts" / name).read_text(encoding="utf-8")
        keys = set(re.findall(r'"quick_summary": \{"(\w+)"', text))
        assert keys and keys <= set(fields), (name, keys)
        assert f"{lim['min_sentences']}~{lim['max_sentences']}문장" in text, name
        assert f"{lim['min_chars']}~{lim['max_chars']}자" in text, name
        assert f"한 문장 {lim['sentence_max']}자" in text, name
    meth = _kind_extra("methodology")
    assert set(fields) <= set(meth["summary_fields"]) and meth["summary_limits"] == lim
