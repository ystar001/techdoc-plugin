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

BAD_QS = {"summary": "짧다.", "one_sentence": "남은 한 줄 정리."}  # 길이 미달 + 폐지 칸


def _card(**more):
    return {"sections": {"sec1": {"title": "본문", "body": "본문 글 " * 40}}, **more}


def _model(render_fields=(), **kw):
    m = sample_model(kind="methodology", cards={"1.1": _card(quick_summary=BAD_QS)},
                     extra={"structure": {"summary_retired_fields": ["one_sentence"]}}, **kw)
    m.render_fields = tuple(render_fields)
    return m


def _engine(model, gid):
    spec = GateSpec(id=gid, title=gid, layer="본체", level="막음", inputs=["cards"])
    rep = run_qc(model, {gid: spec}, {gid: REGISTRY[gid]}, default_config(Path(".")))
    return rep["results"][0], rep["summary"]


def test_f117_rendered_card_fields_constant_shared():
    assert webbook.RENDERED_CARD_FIELDS == markdown_tree.RENDERED_CARD_FIELDS
    assert {"sections", "blocks", "figures", "diagrams"} <= set(markdown_tree.RENDERED_CARD_FIELDS)
    assert "quick_summary" not in markdown_tree.RENDERED_CARD_FIELDS
    assert "scope_note" not in markdown_tree.RENDERED_CARD_FIELDS


def test_f117_unrendered_field_not_blocking():
    """quick_summary가 실리지 않으면(기본 렌더러) V21 지적은 기록만 — 막음 건수 0, 확인 목록에 남음."""
    out = REGISTRY["V21"](_model())
    assert len(out.findings) == 2  # 지적은 사라지지 않는다(기록)
    assert all(f.kind == RECORD_KIND for f in out.findings)
    assert all("렌더되지 않는 칸" in f.msg for f in out.findings)
    row, summary = _engine(_model(), "V21")
    assert row["count"] == 0 and summary["blocking_total"] == 0
    assert len(row["records"]) == 2 and summary["record_items"] == 2


def test_f117_rendered_field_checked():
    """설정 `render.fields`가 칸을 실으면 V21이 그대로 판정(막음)."""
    out = REGISTRY["V21"](_model(render_fields=["quick_summary"]))
    assert len(out.findings) == 2 and all(f.kind == "" for f in out.findings)
    row, summary = _engine(_model(render_fields=["quick_summary"]), "V21")
    assert row["count"] == 2 and summary["blocking_total"] == 2
    # 하위 칸만 실리면 그 칸만 — 요약은 판정, 실리지 않는 폐지 칸은 기록만
    out = REGISTRY["V21"](_model(render_fields=["quick_summary.summary"]))
    kinds = sorted((("한 줄 정리" in f.msg), f.kind) for f in out.findings)
    assert kinds == [(False, ""), (True, RECORD_KIND)]


def test_f117_missing_summary_record_when_unrendered():
    m = sample_model(kind="methodology", cards={"1.1": _card()})
    out = REGISTRY["V21"](m)
    assert len(out.findings) == 1 and out.findings[0].kind == RECORD_KIND
    m.render_fields = ("quick_summary",)
    assert REGISTRY["V21"](m).findings[0].kind == ""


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
