"""본체 교정기·qc_fix (v1.12-f2-2, F105 부분 대응 · F104 ④ · 설계 D18).

교정기 공통 규약: 규칙 id 동반 · 멱등(두 번째 실행 변경 0) · 바꾼 자리를 지적 꼴(D9 `finding`,
`source: fix`)로 · `--dry-run` 기본 · qc는 맞는 교정기를 제안만(자동 실행 없음) · 내용을 지우지 않는다.
"""
import json
from collections import Counter
from pathlib import Path

import pytest

from techdoc_core.bundles.loader import core_bundle_dir, load_rule_specs
from techdoc_core.qc.fixers import (
    FIX_SCHEMA,
    FIXERS,
    FixContext,
    public_tool_entries,
    run_fixers,
    suggest_fixers,
    tool_kind,
)
from techdoc_core.rules.legacy_view import core_rows
from techdoc_core.terms import Rejected, Term, TermBook, Unit

TABLE = "| 가 | 나 |\n|---|---|\n| 1 | 2 |"


def _write_cards(root: Path, cards: dict[str, dict], indent=2) -> Path:
    d = root / "output" / "cards"
    d.mkdir(parents=True, exist_ok=True)
    for cid, card in cards.items():
        (d / f"{cid}_card.json").write_text(
            json.dumps(card, ensure_ascii=False, indent=indent) + "\n", encoding="utf-8")
    return d


def _card(body: str, **kw) -> dict:
    return {"card_id": kw.pop("cid", "1.1"), "title": kw.pop("title", "제목"),
            "sections": {"s1": {"title": "가", "body": body}}, **kw}


def _book() -> TermBook:
    return TermBook(terms={"절": Term(term="절", meaning="장 아래 번호 단위",
                                     rejected=[Rejected(word="섹션"), Rejected(word="파트"),
                                               Rejected(word="단락", only_in_sense="문단")])},
                    units=[Unit(canonical="°C", variants=["℃"])])


# 교정기마다 (카드, 맥락) — 고칠 자리가 있는 합성 원고
CASES = {
    "FX-figure_call": (
        {"1.1": _card(f"**표 1.1-1.** 값 표\n\n{TABLE}\n\n이 표는 두 값을 견준다. 둘째 문장이다.")},
        FixContext()),
    # 문서 안 정의(9장)가 근거 — 같은 한글 풀이의 다른 장 첫 풀이에 그 원어를 단다
    "FX-abbr_origin": (
        {"1.1": _card("표준 운영 절차(SOP)를 먼저 둔다. 다시 표준 운영 절차(SOP)라 한다."),
         "1.2": _card("SOP를 따른다.\n\n주: FAO: 식량농업기구"),
         "2.1": _card("표준 운영 절차(SOP)는 장마다 처음에 푼다."),
         "9.1": _card("표준 운영 절차(SOP, Standard Operating Procedure)를 둔다. "
                      "식량농업기구(FAO, Food and Agriculture Organization)도 있다.")},
        FixContext()),
    "FX-terms": (
        {"1.1": _card("이 섹션에서는 25℃를 다룬다. 다음 파트를 본다.")},
        FixContext(termbook=_book())),
    "FX-ledger": (
        {"1.1": _card("그 값은 목적유형이 정한다 [REF-001]. 3.5배 늘었다.")},
        FixContext(ledger=[{"id": "L-1", "card": "1.1", "before": "목적유형이 정한다",
                            "after": "목적유형에 따라 정해진다"}])),
}


def _proposed(rep: dict, fixer: str | None = None) -> list[dict]:
    return [f for f in rep["findings"] if f["decision"] in ("제안", "적용")
            and (fixer is None or f["fixer"] == fixer)]


def test_registry_has_ported_fixers_with_rule_ids():
    rules = load_rule_specs([("core", core_bundle_dir())])
    assert set(FIXERS) == set(CASES)
    for fid, fx in FIXERS.items():
        assert fx.rules, fid
        assert all(r in rules for r in fx.rules), (fid, fx.rules)


@pytest.mark.parametrize("fid", sorted(CASES))
def test_f105_fixer_idempotent(tmp_path, fid):
    """F105 — 교정기마다: 적용 뒤 다시 돌리면 변경 0, 파일 바이트도 그대로."""
    cards, ctx = CASES[fid]
    d = _write_cards(tmp_path, cards)
    first = run_fixers(d, [fid], ctx, apply=True)
    assert _proposed(first, fid), first["findings"]
    snap = {p.name: p.read_bytes() for p in d.glob("*.json")}
    second = run_fixers(d, [fid], ctx, apply=True)
    assert _proposed(second, fid) == []
    assert second["written"] == []
    assert {p.name: p.read_bytes() for p in d.glob("*.json")} == snap


def test_f105_dry_run_default(tmp_path):
    """F105 — 기본은 dry-run: 지적만 내고 파일은 그대로."""
    cards, ctx = CASES["FX-figure_call"]
    d = _write_cards(tmp_path, cards)
    before = {p.name: p.read_bytes() for p in d.glob("*.json")}
    rep = run_fixers(d, None, ctx)
    assert rep["mode"] == "dry-run" and rep["written"] == []
    assert _proposed(rep) and all(f["decision"] == "제안" for f in _proposed(rep))
    assert {p.name: p.read_bytes() for p in d.glob("*.json")} == before


def test_f105_dry_run_default_cli(tmp_path, capsys):
    from scripts import qc_fix

    cards, _ = CASES["FX-figure_call"]
    d = _write_cards(tmp_path, cards)
    before = {p.name: p.read_bytes() for p in d.glob("*.json")}
    out = tmp_path / "fix.json"
    rc = qc_fix.main([str(tmp_path), "--json", str(out)])
    assert rc == 1  # 고칠 자리가 있으면 검사기로 실패(W-077)
    assert {p.name: p.read_bytes() for p in d.glob("*.json")} == before
    rep = json.loads(out.read_text(encoding="utf-8"))
    assert rep["mode"] == "dry-run"
    assert "dry-run" in capsys.readouterr().out
    assert qc_fix.main([str(tmp_path), "--apply"]) == 0
    assert qc_fix.main([str(tmp_path)]) == 0


def test_f105_fix_findings_format(tmp_path):
    """F105 — 바꾼 자리는 D9 지적 꼴 {id, source: fix, rules[], layer, severity, nature, loc, msg,
    suggestion, decision}이고 규칙 id를 단다."""
    cards, ctx = CASES["FX-terms"]
    d = _write_cards(tmp_path, cards)
    rep = run_fixers(d, ["FX-terms"], ctx)
    assert rep["schema"] == FIX_SCHEMA
    keys = {"id", "source", "fixer", "rules", "layer", "severity", "nature", "loc", "msg",
            "suggestion", "decision"}
    assert rep["findings"]
    for f in rep["findings"]:
        assert set(f) == keys
        assert f["source"] == "fix" and f["rules"] == list(FIXERS["FX-terms"].rules)
        assert f["loc"].startswith("1.1|sections.s1.body:")
    assert len({f["id"] for f in rep["findings"]}) == len(rep["findings"])


def test_f104_tool_rules_mapped_to_fixers():
    """F104 ④ — 공개 본체 규칙의 도구 집행 항목은 모두 종류(교정기·검사기·생성기)로 갈리고,
    교정기 종류는 본체 교정기에 이어지거나 「본체 교정기 없음」을 밝힌다. 교정기 ↔ 규칙 대응은
    코드(FIXERS)와 rules.yaml이 같다."""
    rows = core_rows()  # v1.12-k5: 본체 규칙 정본의 옛 꼴 보기
    tool = [(r["id"], e) for r in rows for e in r["enforce"] if "tool" in e]
    assert len({rid for rid, _ in tool}) >= 20
    by_rule = {r["id"]: r for r in rows}
    for rid, e in tool:
        assert e["tool"] in ("교정기", "검사기", "생성기"), (rid, e)
        if e["tool"] == "교정기":
            has_fixer = any("fixer" in x for x in by_rule[rid]["enforce"])
            assert has_fixer or e.get("pending"), (rid, e)
    yaml_pairs = {(r["id"], e["fixer"]) for r in rows for e in r["enforce"] if "fixer" in e}
    code_pairs = {(rid, fid) for fid, fx in FIXERS.items() for rid in fx.rules}
    assert yaml_pairs == code_pairs


def test_tool_kind_classifies_generic_names():
    assert tool_kind("fix_*.py(T1~T6)") == "교정기"
    assert tool_kind("기계 교정기(재구성 때)") == "교정기"
    assert tool_kind("build_pdf.py(글꼴 실측)") == "생성기"
    assert tool_kind("palette.py(고정)") == "생성기"
    assert tool_kind("verify_cards.py") == "검사기"
    assert tool_kind("check_v2(V1~V84)") == "검사기"


def test_public_tool_entries_shape():
    rule = {"id": "W-077", "enforce": [{"tool": "fix_*.py(T1~T6)", "level": "기록만"},
                                      {"tool": "check_x", "level": "막음"},
                                      {"tool": "check_y", "level": "막음"},
                                      {"gate": "V1", "level": "막음"}]}
    out = public_tool_entries(rule)
    assert {"tool": "검사기", "level": "막음"} in out
    assert sum(1 for e in out if e.get("tool") == "검사기") == 1  # 같은 종류·수준은 하나로
    assert any(e.get("fixer") for e in out)  # W-077은 모든 교정기의 규약
    orphan = public_tool_entries({"id": "Q8-029", "enforce": [{"tool": "기계 교정기", "level": "기록만"}]})
    assert orphan == [{"tool": "교정기", "level": "기록만", "pending": orphan[0]["pending"]}]
    assert orphan[0]["pending"]


# ── 교정기별 동작 ──

def _apply(tmp_path, fid, cards, ctx):
    d = _write_cards(tmp_path, cards)
    rep = run_fixers(d, [fid], ctx, apply=True)
    got = {p.name.removesuffix("_card.json"): json.loads(p.read_text(encoding="utf-8"))
           for p in d.glob("*_card.json")}
    return rep, got


def _body(card):
    return card["sections"]["s1"]["body"]


def test_figure_call_appends_call_to_existing_sentence_and_keeps_text(tmp_path):
    """Q7-006 — 없는 문장을 짓지 않고 표 아래 설명 문단 첫 문장이 표를 부르게 한다. 원문 글자는 모두 남는다."""
    cards, ctx = CASES["FX-figure_call"]
    _, got = _apply(tmp_path, "FX-figure_call", cards, ctx)
    new = _body(got["1.1"])
    assert "이 표는 두 값을 견준다(표 1.1-1). 둘째 문장이다." in new
    assert not Counter(_body(cards["1.1"])) - Counter(new)


def test_figure_call_puts_call_before_citation(tmp_path):
    body = f"**표 2.1-1.** 값\n\n{TABLE}\n\n두 값이 다르다 [REF-012]. 끝."
    _, got = _apply(tmp_path, "FX-figure_call", {"2.1": _card(body)}, FixContext())
    assert "두 값이 다르다(표 2.1-1) [REF-012]. 끝." in _body(got["2.1"])


def test_figure_call_reports_only_when_no_description_paragraph(tmp_path):
    body = f"**표 1.1-1.** 값\n\n{TABLE}\n\n- 목록 항목이다."
    rep, got = _apply(tmp_path, "FX-figure_call", {"1.1": _card(body)}, FixContext())
    assert _body(got["1.1"]) == body
    held = [f for f in rep["findings"] if f["decision"] == "보류"]
    assert held and "표 1.1-1" in held[0]["msg"]


def test_figure_call_leaves_called_tables(tmp_path):
    body = f"**표 1.1-1.** 값\n\n{TABLE}\n\n표 1.1-1은 두 값을 견준다."
    rep, _ = _apply(tmp_path, "FX-figure_call", {"1.1": _card(body)}, FixContext())
    assert rep["findings"] == []


def test_abbr_origin_first_expansion_per_chapter(tmp_path):
    cards, ctx = CASES["FX-abbr_origin"]
    _, got = _apply(tmp_path, "FX-abbr_origin", cards, ctx)
    b11 = _body(got["1.1"])
    assert b11.count("(SOP, Standard Operating Procedure)") == 1
    assert b11.endswith("다시 표준 운영 절차(SOP)라 한다.")  # 장 안 둘째 풀이는 그대로
    assert "주: FAO(Food and Agriculture Organization): 식량농업기구" in _body(got["1.2"])
    assert "(SOP, Standard Operating Procedure)" in _body(got["2.1"])  # 새 장
    for cid in cards:
        assert not Counter(_body(cards[cid])) - Counter(_body(got[cid]))


SOP_DEF = _card("표준 운영 절차(SOP, Standard Operating Procedure)를 정의한다.")


def _decisions(rep: dict) -> list[tuple[str, str]]:
    return [(f["loc"].split("|")[0], f["decision"]) for f in rep["findings"]]


def test_abbr_origin_skips_code_fences(tmp_path):
    body = "```mermaid\nA[표준 운영 절차(SOP)]\n```\n\n표준 운영 절차(SOP)를 둔다."
    _, got = _apply(tmp_path, "FX-abbr_origin", {"1.1": _card(body), "9.1": SOP_DEF}, FixContext())
    new = _body(got["1.1"])
    assert "A[표준 운영 절차(SOP)]" in new  # W-088 — 도해 마디는 건드리지 않음
    assert "절차(SOP, Standard Operating Procedure)를 둔다." in new


def test_c1_abbr_dict_only_origin_is_suggestion_not_applied(tmp_path):
    """C1(P0-01) — 사전에만 있고 문서가 정의하지 않은 원어는 --apply로도 넣지 않고 「제안」."""
    cards = {"1.1": _card("표준 운영 절차(SOP)를 둔다.")}
    rep, got = _apply(tmp_path, "FX-abbr_origin", cards,
                      FixContext(abbr={"SOP": "Standard Operating Procedure"}))
    assert _body(got["1.1"]) == "표준 운영 절차(SOP)를 둔다."
    assert _decisions(rep) == [("1.1", "제안")] and rep["written"] == []
    assert "확인 필요" in rep["findings"][0]["msg"]


def test_c1_abbr_doc_defined_origin_applied_and_dict_conflict_held(tmp_path):
    """문서 안 정의와 같은 한글 풀이면 적용, 사전 원어가 문서 정의와 어긋나면 보류."""
    cards = {"1.1": _card("표준 운영 절차(SOP)를 둔다."), "9.1": SOP_DEF}
    _, got = _apply(tmp_path, "FX-abbr_origin", cards, FixContext())
    assert "절차(SOP, Standard Operating Procedure)를" in _body(got["1.1"])
    rep2, got2 = _apply(tmp_path / "b", "FX-abbr_origin", cards,
                        FixContext(abbr={"SOP": "Sales Order Process"}))
    assert _body(got2["1.1"]) == "표준 운영 절차(SOP)를 둔다."
    assert ("1.1", "보류") in _decisions(rep2)


def test_c1_abbr_not_an_expansion_or_origin_already_present_held(tmp_path):
    """괄호 앞이 한글 풀이가 아님(「회사 B(SOP)」)·원어가 이미 앞에 있음·풀이 말이 문서 정의와 다름 → 보류."""
    cards = {"1.1": _card("회사 B(SOP)의 문서다."),
             "2.1": _card("Standard Operating Procedure, 곧 표준 운영 절차(SOP)다."),
             "3.1": _card("작업 지침(SOP)을 둔다."),
             "9.1": SOP_DEF}
    rep, got = _apply(tmp_path, "FX-abbr_origin", cards, FixContext())
    for cid in ("1.1", "2.1", "3.1"):
        assert _body(got[cid]) == _body(cards[cid])
    assert sorted(d for d in _decisions(rep) if d[0] != "9.1") == [
        ("1.1", "보류"), ("2.1", "보류"), ("3.1", "보류")]


def test_c1_abbr_confirmation_does_not_grow_on_rerun(tmp_path):
    """적용한 풀이가 새 문서 정의가 되어도, 다시 돌릴 때 처음엔 보류였던 자리가 적용으로 바뀌지 않는다."""
    cards = {"1.1": _card("한국형 표준 연구개발(R&D)을 한다."),
             "2.1": _card("정부 연구개발(R&D)을 늘린다."),
             "9.1": _card("자사의 기술개발(R&D, Research and Development) 투자.")}
    first, _ = _apply(tmp_path, "FX-abbr_origin", cards, FixContext())
    d = tmp_path / "output" / "cards"
    second = run_fixers(d, ["FX-abbr_origin"], FixContext(), apply=True)
    assert [f for f in second["findings"] if f["decision"] == "적용"] == []
    assert _decisions(first) == _decisions(second)


@pytest.mark.parametrize("site,definition", [
    ("물 관리 시스템(WMS)을 쓴다.", "창고 관리 시스템(WMS, Warehouse Management System)이다."),
    ("토양 수분 지수(SMI)를 잰다.", "스트레스 모니터링 지수(SMI, Stress Monitoring Index)다."),
])
def test_n1_same_last_word_different_gloss_is_only_suggested(tmp_path, site, definition):
    """N1 — 약어가 같고 풀이의 마지막 낱말만 같으면 다른 뜻일 수 있다 — 풀이 전체가 같을 때만 적용."""
    cards = {"1.1": _card(site), "9.1": _card(definition)}
    rep, got = _apply(tmp_path, "FX-abbr_origin", cards, FixContext())
    assert _body(got["1.1"]) == site
    assert ("1.1", "제안") in _decisions(rep)


@pytest.mark.parametrize("site,definition", [
    ("토양의 관리 시스템(WMS)을 쓴다.", "창고의 관리 시스템(WMS, Warehouse Management System)이다."),
    ("작물의 예측 모델(PM)을 쓴다.", "기상의 예측 모델(PM, Predictive Maintenance)이다."),
    ("토양 및 관리 시스템(WMS)을 쓴다.", "창고 및 관리 시스템(WMS, Warehouse Management System)이다."),
])
def test_n1b_match_needing_a_cut_is_only_suggested(tmp_path, site, definition):
    """N1' — 꾸밈·이음말을 잘라 내야 같아지는 풀이는 다른 뜻일 수 있다 — 자르지 않고 그대로 같을 때만 적용."""
    cards = {"1.1": _card(site), "9.1": _card(definition)}
    rep, got = _apply(tmp_path, "FX-abbr_origin", cards, FixContext())
    assert _body(got["1.1"]) == site
    assert ("1.1", "제안") in _decisions(rep)


_WMS = "관리 시스템(WMS, Warehouse Management System)이다."
_WMS2 = "창고 관리 시스템(WMS, Warehouse Management System)이다."


@pytest.mark.parametrize("site,definition", [
    ("(토양)의 관리 시스템(WMS)을 쓴다.", _WMS),
    ("‘수분’ 관리 시스템(WMS)을 쓴다.", _WMS),  # noqa: RUF001 — 둥근 작은따옴표가 시험 대상
    ("IoT 관리 시스템(WMS)을 쓴다.", _WMS),
    ("토양/창고 관리 시스템(WMS)을 쓴다.", _WMS2),
    ("(토양)와 창고 관리 시스템(WMS)을 쓴다.", _WMS2),
    ("(토양) 및 관리 시스템(WMS)을 쓴다.", _WMS),
])
def test_n1c_gloss_with_unclean_left_boundary_is_only_suggested(tmp_path, site, definition):
    """N1'' — 풀이 왼쪽이 한글 밖 글자(괄호·따옴표·영문·빗금)나 이음말에 붙어 있으면 꾸밈이 잘린 것일 수
    있다 — 경계가 깨끗할 때만 적용, 아니면 제안."""
    cards = {"1.1": _card(site), "9.1": _card(definition)}
    rep, got = _apply(tmp_path, "FX-abbr_origin", cards, FixContext())
    assert _body(got["1.1"]) == site
    assert ("1.1", "제안") in _decisions(rep)


def test_n1c_definition_with_unclean_boundary_is_not_apply_evidence(tmp_path):
    """정의 쪽도 같은 경계 규칙 — 「…Procedure)와 식량농업기구(FAO, …)」는 적용 근거가 아니다."""
    cards = {"1.1": _card("식량농업기구(FAO)가 있다."),
             "9.1": _card("절차(SOP, Standard Operating Procedure)와 식량농업기구(FAO, Food and "
                          "Agriculture Organization).")}
    rep, got = _apply(tmp_path, "FX-abbr_origin", cards, FixContext())
    assert _body(got["1.1"]) == "식량농업기구(FAO)가 있다."
    assert ("1.1", "제안") in _decisions(rep)


def test_dry_run_label_distinguishes_planned_apply_from_approval(tmp_path):
    from scripts.qc_fix import format_fix_report

    cards = {"1.1": _card("표준 운영 절차(SOP)를 둔다."), "2.1": _card("폴리프로필렌(PP) 관이다."),
             "9.1": SOP_DEF}
    d = _write_cards(tmp_path, cards)
    rep = run_fixers(d, ["FX-abbr_origin"], FixContext(abbr={"PP": "Polypropylene"}))
    text = format_fix_report(rep)
    assert "적용 예정(근거)" in text and "제안(승인 필요)" in text


def test_n2_accept_ids_are_content_addressed_and_stale_ids_refused(tmp_path):
    """N2 — 지적 id는 내용 주소(카드·자리·약어·제안 글)라 --apply 뒤에도 같은 제안을 가리키고, 지금 제안에
    없는 id로 승인하면 거부한다."""
    cards = {"1.1": _card("표준 운영 절차(SOP)를 둔다."), "2.1": _card("폴리프로필렌(PP) 관이다.")}
    ctx = FixContext(abbr={"SOP": "Standard Operating Procedure", "PP": "Polypropylene"})
    d = _write_cards(tmp_path, cards)
    dry = {f["loc"].split("|")[0]: f["id"] for f in run_fixers(d, ["FX-abbr_origin"], ctx)["findings"]}
    run_fixers(d, ["FX-abbr_origin"], ctx, apply=True, accept={dry["1.1"]})
    again = {f["loc"].split("|")[0]: f["id"] for f in run_fixers(d, ["FX-abbr_origin"], ctx)["findings"]}
    assert again == {"2.1": dry["2.1"]}  # PP 제안의 id는 그대로, SOP 자리는 끝남
    with pytest.raises(ValueError, match=dry["1.1"]):
        run_fixers(d, ["FX-abbr_origin"], ctx, apply=True, accept={dry["1.1"]})
    assert "Polypropylene" not in (d / "2.1_card.json").read_text(encoding="utf-8")


def test_n2_accept_error_tells_stale_from_confirmed(tmp_path):
    cards = {"1.1": _card("표준 운영 절차(SOP)를 둔다."), "9.1": SOP_DEF}
    d = _write_cards(tmp_path, cards)
    sure = run_fixers(d, ["FX-abbr_origin"], FixContext())["findings"][0]["id"]
    with pytest.raises(ValueError, match="확정 제안 id") as e:
        run_fixers(d, ["FX-abbr_origin"], FixContext(), apply=True, accept={sure, "FIX-0000000000"})
    assert "낡은 id" in str(e.value)


def test_n2_stale_accept_cli_exit_4(tmp_path):
    from scripts import qc_fix

    _write_cards(tmp_path, {"1.1": _card("표준 운영 절차(SOP)를 둔다.")})
    assert qc_fix.main([str(tmp_path), "--apply", "--accept", "FIX-deadbeef00"]) == 4


def test_minor_abbr_origin_in_titles_only_suggested(tmp_path):
    """제목·상자 제목에는 원어를 넣지 않는다 — 문서 근거가 있어도 제안만."""
    cards = {"1.1": _card("본문.", title="표준 운영 절차(SOP) 개요"),
             "1.2": {"card_id": "1.2", "sections": {"s1": {"title": "표준 운영 절차(SOP)", "body": "본문."}}},
             "2.1": _card('!!! note "표준 운영 절차(SOP)"\n    상자 글.'),
             "9.1": SOP_DEF}
    rep, got = _apply(tmp_path, "FX-abbr_origin", cards, FixContext())
    assert got["1.1"]["title"] == "표준 운영 절차(SOP) 개요"
    assert _body(got["2.1"]) == _body(cards["2.1"])
    assert all(dec != "적용" for _, dec in _decisions(rep))


def test_minor_first_backup_is_kept(tmp_path):
    """가장 처음의 원본 `.bak`을 지킨다 — 뒤 적용이 덮어쓰지 않는다."""
    body = f"**표 1.1-1.** 값\n\n{TABLE}\n\n이 표는 값이다."
    d = _write_cards(tmp_path, {"1.1": _card(body)})
    original = (d / "1.1_card.json").read_bytes()
    run_fixers(d, ["FX-figure_call"], FixContext(), apply=True)
    data = json.loads((d / "1.1_card.json").read_text(encoding="utf-8"))
    data["sections"]["s2"] = {"body": f"**표 1.1-2.** 값\n\n{TABLE}\n\n둘째 표다."}
    (d / "1.1_card.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    rep = run_fixers(d, ["FX-figure_call"], FixContext(), apply=True)
    assert rep["written"] == ["1.1_card.json"]
    assert (d / "1.1_card.json.bak").read_bytes() == original


def test_c1_abbr_origin_already_after_in_note_held(tmp_path):
    """「주: NPV: net present value」처럼 풀이가 이미 원어면 원어를 또 달지 않고 보류."""
    cards = {"1.1": _card("값이다.\n\n주: NPV: net present value")}
    rep, got = _apply(tmp_path, "FX-abbr_origin", cards, FixContext(abbr={"NPV": "Net Present Value"}))
    assert _body(got["1.1"]) == _body(cards["1.1"]) and _decisions(rep) == [("1.1", "보류")]


def test_c1_accept_applies_only_listed_suggestions(tmp_path):
    """항목별 승인 — `accept`에 든 지적 id만 적용(교정기 전부·전무가 아니게)."""
    cards = {"1.1": _card("표준 운영 절차(SOP)를 둔다."), "2.1": _card("식량농업기구(FAO)가 있다.")}
    ctx = FixContext(abbr={"SOP": "Standard Operating Procedure",
                           "FAO": "Food and Agriculture Organization"})
    d = _write_cards(tmp_path, cards)
    dry = run_fixers(d, ["FX-abbr_origin"], ctx)
    sop = next(f["id"] for f in dry["findings"] if f["loc"].startswith("1.1"))
    rep = run_fixers(d, ["FX-abbr_origin"], ctx, apply=True, accept={sop})
    body = lambda c: _body(json.loads((d / f"{c}_card.json").read_text(encoding="utf-8")))  # noqa: E731
    assert "(SOP, Standard Operating Procedure)" in body("1.1")
    assert body("2.1") == "식량농업기구(FAO)가 있다."
    assert {f["id"]: f["decision"] for f in rep["findings"]}[sop] == "적용"


def test_c1_accept_cli(tmp_path):
    from scripts import qc_fix

    d = _write_cards(tmp_path, {"1.1": _card("표준 운영 절차(SOP)를 둔다.")})
    (tmp_path / "abbr.json").write_text('{"SOP": "Standard Operating Procedure"}', encoding="utf-8")
    out = tmp_path / "fix.json"
    assert qc_fix.main([str(tmp_path), "--abbr-dict", str(tmp_path / "abbr.json"), "--apply",
                        "--json", str(out)]) == 0
    assert "(SOP)를" in (d / "1.1_card.json").read_text(encoding="utf-8")
    fid = json.loads(out.read_text(encoding="utf-8"))["findings"][0]["id"]
    assert qc_fix.main([str(tmp_path), "--abbr-dict", str(tmp_path / "abbr.json"), "--apply",
                        "--accept", fid]) == 0
    assert "(SOP, Standard Operating Procedure)를" in (d / "1.1_card.json").read_text(encoding="utf-8")


def test_abbr_origin_meaning_by_context_reverse_form_and_table_rows(tmp_path):
    """같은 약어가 뜻마다 다르면 풀이 앞 글로 고르고(문서 근거 없으면 제안), 못 고르면 보류. 「(원어, 약어)」는
    원어 있음으로 세고(그 장의 첫 풀이), 표 행 안 풀이는 둔다(Q3-011)."""
    abbr = {"AI": [{"ko": "인공지능", "origin": "Artificial Intelligence"},
                   {"ko": "유효성분", "origin": "Active Ingredient"}],
            "SOP": "Standard Operating Procedure", "EIL": "Economic Injury Level"}
    cards = {"1.1": _card("인공지능(AI)을 쓴다. 피해수준(economic injury level, EIL)과 피해수준(EIL)."),
             "2.1": _card("| 절차(SOP) | 값 |\n|---|---|\n\n유효성분(AI)은 적다."),
             "3.1": _card("계산법(AI)을 쓴다.")}
    d = _write_cards(tmp_path, cards)
    rep = run_fixers(d, ["FX-abbr_origin"], FixContext(abbr=abbr))
    got = {f["loc"].split("|")[0]: (f["decision"], f["suggestion"]) for f in rep["findings"]}
    assert got["1.1"][0] == "제안" and "Artificial Intelligence" in got["1.1"][1]
    assert got["2.1"][0] == "제안" and "Active Ingredient" in got["2.1"][1]
    assert got["3.1"][0] == "보류"
    assert len(rep["findings"]) == 3  # EIL(원어 있는 꼴이 첫 풀이)·표 행 SOP는 대상 아님


def test_fixers_touch_only_rendered_fields(tmp_path):
    """렌더에 실리지 않는 칸(작성 메모·인용 목적)은 고쳐도 독자에게 닿지 않아 두고, 설정
    `render.fields`가 더 싣는 칸은 고친다(F117)."""
    card = _card("본문.", scope_note="표준 운영 절차(SOP).",
                 citations=[{"purpose": "표준 운영 절차(SOP)."}])
    _, got = _apply(tmp_path, "FX-abbr_origin", {"1.1": card, "9.1": SOP_DEF}, FixContext())
    assert got["1.1"]["scope_note"] == "표준 운영 절차(SOP)."
    assert got["1.1"]["citations"][0]["purpose"] == "표준 운영 절차(SOP)."
    _, got2 = _apply(tmp_path / "b", "FX-abbr_origin", {"1.1": card, "9.1": SOP_DEF},
                     FixContext(render_fields=("scope_note",)))
    assert got2["1.1"]["scope_note"] == "표준 운영 절차(SOP, Standard Operating Procedure)."
    assert got2["1.1"]["citations"][0]["purpose"] == "표준 운영 절차(SOP)."


def test_abbr_origin_without_evidence_does_nothing(tmp_path):
    d = _write_cards(tmp_path, {"1.1": _card("표준 운영 절차(SOP)")})
    rep = run_fixers(d, ["FX-abbr_origin"], FixContext())
    assert rep["findings"] == []


# ── C2 — 용어 교정기는 V93이 가리는 자리를 건드리지 않는다 ──

def test_c2_terms_leaves_quotes_code_bold_citations_and_other_core_terms(tmp_path):
    book = TermBook(terms={"절": Term(term="절", meaning="장 아래 번호 단위",
                                     rejected=[Rejected(word="섹션")]),
                           "섹션 구조": Term(term="섹션 구조", meaning="문서 틀 이름")})
    body = ("> 원문: 이 섹션에서는 값을 본다.\n\n"
            "명령 `섹션` 을 쓴다. **섹션** 이라는 이름이다. 섹션 구조를 따른다. "
            "(섹션연구회, 2020)도 있다. [REF-001](섹션) 이다. 이 섹션에서는 끝.")
    rep, got = _apply(tmp_path, "FX-terms", {"1.1": _card(body)}, FixContext(termbook=book))
    new = _body(got["1.1"])
    assert new == body.replace("이 섹션에서는 끝.", "이 절에서는 끝.")
    assert len(_proposed(rep)) == 1


def test_i_protected_spans_share_v93_masks():
    """가림 규칙은 한 곳 — 교정기 보호 자리는 V93 `_clean`이 가리는 꼴(`INLINE_MASKS`)을 모두 덮는다."""
    from techdoc_core.qc.fixers import protected_spans
    from techdoc_core.qc.gates import terms as tg

    line = "값 `섹션` $x$ [REF-001] (Kim, 2020) ![g](a.png) [글](u) **이름** 끝"
    spans = protected_spans(line)
    masked = tg.mask_inline(line)
    for rx in tg.INLINE_MASKS:
        for m in rx.finditer(line):
            assert any(a <= m.start() and m.end() <= b for a, b in spans), m.group(0)
    assert masked.count(tg.MASK) == 5  # _clean과 같은 가림(코드·수식·REF·저자-연도·그림)
    assert protected_spans.__module__ == "techdoc_core.qc.fixers"


# ── I3 — 적용은 원자 쓰기·백업·중간 실패 되돌림 ──

def test_i3_apply_backup_and_rollback_on_failure(tmp_path, monkeypatch):
    import techdoc_core.qc.fixers as fx_mod

    body = f"**표 1.1-1.** 값\n\n{TABLE}\n\n이 표는 값이다."
    cards = {"1.1": _card(body), "1.2": _card(body.replace("1.1-1", "1.2-1"))}
    d = _write_cards(tmp_path, cards)
    before = {p.name: p.read_bytes() for p in d.glob("*_card.json")}
    real = fx_mod.os.replace
    calls = {"n": 0}

    def flaky(src, dst):
        calls["n"] += 1
        if calls["n"] == 2:
            raise OSError("디스크 가득")
        return real(src, dst)

    monkeypatch.setattr(fx_mod.os, "replace", flaky)
    with pytest.raises(OSError):
        run_fixers(d, ["FX-figure_call"], FixContext(), apply=True)
    assert {p.name: p.read_bytes() for p in d.glob("*_card.json")} == before
    assert not [p for p in d.iterdir() if p.name.endswith(".fixtmp")]
    monkeypatch.setattr(fx_mod.os, "replace", real)
    rep = run_fixers(d, ["FX-figure_call"], FixContext(), apply=True)
    assert sorted(rep["backups"]) == ["1.1_card.json.bak", "1.2_card.json.bak"]
    assert (d / "1.1_card.json.bak").read_bytes() == before["1.1_card.json"]


# ── I4 — 대장 행이 글을 지우려면 delete: true ──

def test_i4_ledger_shrinking_row_needs_explicit_delete(tmp_path):
    cards = {"1.1": _card("첫 문장이다. 지울 문장이다. 끝 문장이다.")}
    rows = [{"id": "L-1", "card": "1.1", "before": " 지울 문장이다.", "after": ""}]
    rep, got = _apply(tmp_path, "FX-ledger", cards, FixContext(ledger=rows))
    assert _body(got["1.1"]) == _body(cards["1.1"]) and _decisions(rep) == [("1.1", "보류")]
    rows[0]["delete"] = True
    _, got2 = _apply(tmp_path / "b", "FX-ledger", cards, FixContext(ledger=rows))
    assert _body(got2["1.1"]) == "첫 문장이다. 끝 문장이다."
    again = run_fixers(tmp_path / "b" / "output" / "cards", ["FX-ledger"], FixContext(ledger=rows))
    assert again["findings"] == []  # 명시한 지움 행은 다시 돌려도 조용히 건너뜀


def test_i4_already_applied_shrinking_row_is_silent(tmp_path):
    """이미 적용된 줄이는 행(after가 있음)은 delete 표시가 없어도 보류로 떠들지 않는다(멱등)."""
    rows = [{"id": "L-1", "card": "1.1", "before": "그 값은 목적유형이 정한다", "after": "목적유형이 낸다"}]
    rep, _ = _apply(tmp_path, "FX-ledger", {"1.1": _card("목적유형이 낸다.")}, FixContext(ledger=rows))
    assert rep["findings"] == []


def test_c1_doc_definition_needs_acronym_like_origin(tmp_path):
    """괄호 속 영문이 약어 머리글자와 맞지 않으면(단위·판 번호·인용) 정의로 보지 않는다."""
    cards = {"1.1": _card("물 생산성(WP)과 시스템(ARS)을 본다."),
             "9.1": _card("물 생산성(WP, kg/m³)과 시스템(ARS, v1.4.0) 그리고 지침(FAO, Ayers & Westcot)."),
             "9.2": _card("주: RMSE(Root Mean Square Error): 평균제곱근오차")}
    from techdoc_core.qc.fixers.abbr_origin import doc_definitions

    assert set(doc_definitions(cards, FixContext())) == {"RMSE"}


def test_terms_replaces_only_josa_safe_and_reports_rest(tmp_path):
    """P-003 — 버린 말은 대장 핵심어로. 받침이 달라 조사를 갈라야 하면 고치지 않고 보류(W-008)."""
    cards, ctx = CASES["FX-terms"]
    rep, got = _apply(tmp_path, "FX-terms", cards, ctx)
    new = _body(got["1.1"])
    assert "이 절에서는" in new  # 「에서는」은 받침과 무관 — 바꿈
    assert "25°C를" in new  # 단위 변이 꼴
    assert "다음 파트를" in new  # 파트(받침 없음) → 절(받침): 「를」→「을」 판단은 사람
    held = [f for f in rep["findings"] if f["decision"] == "보류"]
    assert [h["msg"].split("」")[0] for h in held] == ["버린 말 「파트"]
    # 바뀐 것은 대장의 낱말 자리뿐 — 되돌리면 원문과 같다(다른 글자는 그대로)
    assert new.replace("절", "섹션").replace("°C", "℃") == _body(cards["1.1"])


def test_terms_same_final_class_replaced(tmp_path):
    book = TermBook(terms={"문단": Term(term="문단", meaning="글 묶음",
                                       rejected=[Rejected(word="단락")])})
    body = "이 단락은 짧다. 단락과 단락 사이."
    rep, got = _apply(tmp_path, "FX-terms", {"1.1": _card(body)}, FixContext(termbook=book))
    assert _body(got["1.1"]) == "이 문단은 짧다. 문단과 문단 사이."
    assert len(_proposed(rep)) == 3


def test_terms_only_in_sense_never_replaced(tmp_path):
    cards = {"1.1": _card("한 단락을 쓴다.")}
    rep, got = _apply(tmp_path, "FX-terms", cards, FixContext(termbook=_book()))
    assert _body(got["1.1"]) == "한 단락을 쓴다." and rep["findings"] == []


def test_ledger_exactly_once_and_value_invariance(tmp_path):
    """W-021 — 대장 행은 그 카드에서 정확히 한 번 맞아야 하고, 값·출처·도표 번호가 바뀌면 거부."""
    cards = {"1.1": _card("가는 3.5배다 [REF-001]. 나는 정한다. 나는 정한다.")}
    ledger = [
        {"id": "L-1", "card": "1.1", "before": "가는 3.5배다", "after": "가는 3.5배에 이른다"},
        {"id": "L-2", "card": "1.1", "before": "나는 정한다", "after": "나는 결정한다"},
        {"id": "L-3", "card": "1.1", "before": "가는 3.5배다 [REF-001]",
         "after": "가는 4배다 [REF-002]"},
        {"id": "L-4", "card": "1.1", "before": "없는 글", "after": "새 글"},
    ]
    rep, got = _apply(tmp_path, "FX-ledger", cards, FixContext(ledger=ledger))
    held = {f["msg"].split(" ")[0]: f for f in rep["findings"] if f["decision"] == "보류"}
    assert set(held) == {"L-2", "L-3", "L-4"}
    assert "3.5배에 이른다" in _body(got["1.1"])
    assert _body(got["1.1"]).count("나는 정한다") == 2


def test_ledger_already_applied_is_skipped(tmp_path):
    cards = {"1.1": _card("나는 결정한다.")}
    ledger = [{"id": "L-1", "card": "1.1", "before": "나는 정한다", "after": "나는 결정한다"}]
    rep, _ = _apply(tmp_path, "FX-ledger", cards, FixContext(ledger=ledger))
    assert rep["findings"] == []


def test_card_with_unknown_layout_is_not_rewritten(tmp_path):
    """직렬화 왕복이 안 되는 카드(손으로 맞춘 줄바꿈 등)는 쓰지 않고 보류 — 원고 꼴을 지키는 쪽."""
    d = tmp_path / "output" / "cards"
    d.mkdir(parents=True)
    raw = ('{"card_id": "1.1",   "sections": {"s1": {"body": '
           + json.dumps(f"**표 1.1-1.** 값\n\n{TABLE}\n\n이 표는 값이다.", ensure_ascii=False)
           + "}}}\n")
    (d / "1.1_card.json").write_text(raw, encoding="utf-8")
    rep = run_fixers(d, ["FX-figure_call"], FixContext(), apply=True)
    assert (d / "1.1_card.json").read_text(encoding="utf-8") == raw
    assert rep["written"] == [] and any(f["decision"] == "보류" for f in rep["findings"])


def test_suggest_fixers_from_qc_report_only_suggests():
    """qc 결과 규칙 id(또는 게이트 id)로 맞는 교정기를 제안만 한다 — 실행하지 않는다."""
    report = {"results": [
        {"gate": "V6", "rules": ["Q7-006", "Q7-039"], "verdict": "fail", "count": 2},
        {"gate": "V64", "rules": ["Q3-009", "Q3-010"], "verdict": "pass", "count": 0},
        {"gate": "V93", "rules": [], "verdict": "fail", "count": 1},
    ]}
    got = suggest_fixers(report)
    assert got == [{"gate": "V6", "fixers": ["FX-figure_call"], "rules": ["Q7-006"]},
                   {"gate": "V93", "fixers": ["FX-terms"], "rules": []}]


def test_qc_cli_prints_fixer_suggestion_without_running(tmp_path, capsys):
    from scripts import qc

    cards, _ = CASES["FX-figure_call"]
    d = _write_cards(tmp_path, cards)
    before = {p.name: p.read_bytes() for p in d.glob("*.json")}
    out = tmp_path / "qc.json"
    qc.main([str(tmp_path), "--json", str(out), "--gates", "V6"])
    rep = json.loads(out.read_text(encoding="utf-8"))
    assert rep["fix_suggestions"] == [{"gate": "V6", "fixers": ["FX-figure_call"],
                                       "rules": ["Q7-006"]}]
    assert "qc_fix" in capsys.readouterr().out
    assert {p.name: p.read_bytes() for p in d.glob("*.json")} == before
