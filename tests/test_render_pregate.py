"""렌더 앞 서지 게이트와 V92 인용 점검 (v1.12-c2 — F89·F80①).

`render`는 웹북·단일파일 HTML·PDF·DOCX를 만들기 전에 서지 게이트(V68·V8·V13·V92)를 돌린다.
막음 수준 지적이 있으면 렌더하지 않고 종료 1, 경고는 표만 내고 진행한다. `--gate off`로 끈다.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

import techdoc_core.qc.gates  # noqa: F401 — 게이트 등록
from scripts.render import main
from techdoc_core.qc.registry import REGISTRY, sample_model

REFS = [
    {"id": "REF-001", "authors": ["Kim, C."], "year": 2020, "title": "Soil", "source": "S"},
    {"id": "REF-205", "authors": ["Adams, R."], "year": 2015, "title": "R5", "source": "S"},
    {"id": "REF-206", "authors": ["Baker, R."], "year": 2015, "title": "R6", "source": "S"},
    {"id": "REF-900", "authors": ["Unused, U."], "year": 2010, "title": "쓰이지 않음", "source": "S"},
]


def _card(body: str) -> dict:
    return {"card_id": "1.1", "title": "t", "sections": {"s": {"title": "개요", "body": body}}}


def _v92(cards=None, refs=REFS, **kw) -> list:
    m = sample_model(cards=cards or {}, references=refs, **kw)
    return REGISTRY["V92"](m).findings


# ── V92 게이트 ────────────────────────────────────────────────────
def test_f89_c7_i2_v92_warns_ambiguous_shortened_list():
    """c7 리뷰 I2 — 줄여 쓴 번호 목록의 뒤 번호가 적힌 그대로·앞 자리 공유 둘 다 목록에 있으면 V92가 알린다."""
    refs = [{"id": "REF-2001"}, {"id": "REF-002"}, {"id": "REF-2002"}]
    hits = _v92({"1.1": _card("근거 [REF-2001·002] 참조.")}, refs=refs)
    assert any("모호" in f.msg and "REF-002" in f.msg for f in hits)
    assert not _v92({"1.1": _card("근거 [REF-2001·002] 참조.")}, refs=refs[:2])


def test_f89_c7_i1_v92_reads_chart_citations():
    """c7 리뷰 I1 — 차트 명세 속 인용도 V92가 읽는다(목록 밖 번호 → 지적)."""
    body = '본문.\n\n```chart\n{"type": "bar", "title": "x [REF-777]", "categories": ["a"], "values": [1]}\n```\n'
    hits = _v92({"1.1": _card(body)})
    assert any("REF-777" in f.msg for f in hits)


def test_f89_c7_i2_render_stderr_ambiguous(tmp_path, monkeypatch, capsys):
    md = tmp_path / "md" / "Part-본문"
    md.mkdir(parents=True)
    (md / "1.1.md").write_text("# 1.1 — 장\n\n근거 [REF-2001·002] 참조.\n", encoding="utf-8")
    ref = tmp_path / "reference_list.json"
    refs = [{"id": i, "authors": [n], "year": 2020, "title": n, "source": "S"}
            for i, n in (("REF-2001", "Head, H."), ("REF-002", "Short, S."), ("REF-2002", "Long, L."))]
    ref.write_text(json.dumps({"refs": refs}), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["render", "--webbook", "--from-md", str(tmp_path / "md"),
                                      "--refs", str(ref), "-o", str(tmp_path / "wb")])
    assert main() == 0
    assert "모호" in capsys.readouterr().err
def test_f80_v92_flags_ref_paren():
    """F80 ① 재현 — `[REF-852](16.5절)`은 마크다운이 링크로 삼키는 꼴 — 렌더 앞에 잡는다."""
    hit = _v92({"1.1": _card("참여해야 합니다 [REF-001](16.5절).")})
    assert len(hit) == 1 and "괄호" in hit[0].msg and hit[0].loc.startswith("1.1")
    assert _v92({"1.1": _card("참여해야 합니다 [REF-001] (16.5절).")}) == []
    assert _v92({"1.1": _card("예: `[REF-001](x)` 는 코드.")}) == []


def test_f89_v92_flags_ref_in_math():
    """F89 — 수식 속 REF 번호는 렌더러가 바꾸지 않아 독자에게 번호가 보인다 → 원고 결함."""
    hit = _v92({"1.1": _card("식 $E = mc^2 \\text{[REF-001]}$ 과 본문 [REF-001].")})
    assert len(hit) == 1 and "수식" in hit[0].msg
    assert _v92({"1.1": _card("가격은 $5 이고 [REF-001] 다. $10 도.")}) == []  # 통화는 수식 아님


def test_f89_v92_flags_orphan_range_and_excerpt():
    """F89 — 범위·발췌 속 목록 밖 번호도 렌더 뒤 「[출처 미확인]」이 된다 → 앞에서 잡는다."""
    hit = _v92({"1.1": _card("여러 연구 [REF-205~208].")})
    assert [f.msg for f in hit if "REF-207" in f.msg or "REF-208" in f.msg]
    refs = [*REFS[:2], {**REFS[2], "excerpt": "관련 [REF-777] 참조"}]
    hit = _v92({"1.1": _card("본문 [REF-001].")}, refs=refs)
    assert len(hit) == 1 and "REF-777" in hit[0].msg and hit[0].loc.startswith("REF-206")
    assert _v92({"1.1": _card("본문 [REF-001]. [REF-205~206]")}) == []


def test_f89_v92_registered_and_spec():
    from techdoc_core.bundles.loader import load_gate_specs
    from techdoc_core.qc.config import default_config, layer_dirs

    assert len(REGISTRY["V92"].samples) >= 2
    specs = load_gate_specs(layer_dirs(default_config(Path("."))))
    assert specs["V92"].level == "막음"
    assert len(specs) == 113  # v1.14 T5: PLG-edit · v1.12-c5: V95·PLG-FIG-web_min_text·PLG-RD 4종 · e3: V93·V94 · p2: V101~V103 · p7: V104 · h4: V96~V98 · v1.13 k11: PLG-brief · k9: V107·V108 · T4: V109·V110


# ── render 앞 게이트 ──────────────────────────────────────────────
def _setup(tmp_path: Path, body: str, refs=REFS) -> tuple[Path, Path]:
    cards = tmp_path / "cards"
    cards.mkdir()
    (cards / "1.1_card.json").write_text(json.dumps(_card(body), ensure_ascii=False),
                                         encoding="utf-8")
    ref = tmp_path / "reference_list.json"
    ref.write_text(json.dumps({"total_refs": len(refs), "refs": refs}, ensure_ascii=False),
                   encoding="utf-8")
    return cards, ref


def _run(monkeypatch, cards: Path, ref: Path, out: Path, *extra: str) -> int:
    monkeypatch.setattr(sys, "argv", ["render", "--webbook", "--cards-dir", str(cards),
                                      "--refs", str(ref), "-o", str(out), *extra])
    return main()


def test_f89_render_stops_on_blocking_bib_gate(tmp_path, monkeypatch, capsys):
    cards, ref = _setup(tmp_path, "근거 [REF-001]. 없는 문헌 [REF-999].")
    out = tmp_path / "wb"
    assert _run(monkeypatch, cards, ref, out) == 1
    assert not (out / "index.html").exists()
    text = capsys.readouterr().out
    assert "V8" in text and "REF-999" in text and "서지 게이트" in text


def test_f80_render_stops_on_ref_paren(tmp_path, monkeypatch, capsys):
    cards, ref = _setup(tmp_path, "참여해야 합니다 [REF-001](16.5절).")
    assert _run(monkeypatch, cards, ref, tmp_path / "wb") == 1
    assert "V92" in capsys.readouterr().out


def test_f89_render_continues_on_warning(tmp_path, monkeypatch, capsys):
    """V68 지은이 빈칸은 본체 경고 — 표만 내고 렌더를 계속한다."""
    refs = [*REFS, {"id": "REF-002", "authors": [], "year": 2021, "title": "무명", "source": "S"}]
    cards, ref = _setup(tmp_path, "근거 [REF-001], [REF-002], [REF-205], [REF-206], [REF-900].",
                        refs=refs)
    out = tmp_path / "wb"
    assert _run(monkeypatch, cards, ref, out) == 0
    assert (out / "index.html").exists()
    assert "V68" in capsys.readouterr().out


def test_f89_render_blocks_when_project_raises_level(tmp_path, monkeypatch, capsys):
    """문서 종류·시리즈 층이 V68을 막음으로 올리면 렌더 앞에서 멈춘다."""
    refs = [*REFS, {"id": "REF-002", "authors": [], "year": 2021, "title": "무명", "source": "S"}]
    cards, ref = _setup(tmp_path, "근거 [REF-001], [REF-002].", refs=refs)
    proj = tmp_path / "proj"
    proj.mkdir()
    (proj / "techdoc.project.yaml").write_text("gates:\n  level:\n    V68: 막음\n",
                                               encoding="utf-8")
    assert _run(monkeypatch, cards, ref, tmp_path / "wb", "--project", str(proj)) == 1
    assert "V68" in capsys.readouterr().out


def test_f89_render_unused_ref_does_not_block(tmp_path, monkeypatch, capsys):
    """목록에만 있고 안 쓰인 문헌(V8 고아)은 독자 산출물에 안 나온다 — 렌더를 막지 않는다."""
    cards, ref = _setup(tmp_path, "근거 [REF-001]. 범위 [REF-205~206].")
    assert _run(monkeypatch, cards, ref, tmp_path / "wb") == 0
    assert "어디서도" not in capsys.readouterr().out  # V8 고아 지적 문구


def test_render_gate_off_skips(tmp_path, monkeypatch, capsys):
    cards, ref = _setup(tmp_path, "근거 [REF-001]. 없는 문헌 [REF-999].")
    out = tmp_path / "wb"
    assert _run(monkeypatch, cards, ref, out, "--gate", "off") == 0
    assert (out / "index.html").exists()
    assert "서지 게이트" not in capsys.readouterr().out


def test_render_gate_without_reflist_skips_quietly(tmp_path, monkeypatch, capsys):
    """목록이 없으면 인용 검사가 성립하지 않는다 — 렌더는 옛 동작대로(경고만) 간다."""
    cards = tmp_path / "cards"
    cards.mkdir()
    (cards / "1.1_card.json").write_text(json.dumps(_card("근거 [REF-001]."), ensure_ascii=False),
                                         encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["render", "--webbook", "--cards-dir", str(cards),
                                      "-o", str(tmp_path / "wb")])
    assert main() == 0


@pytest.mark.parametrize("flag", ["on", "off"])
def test_render_gate_flag_choices(flag, tmp_path, monkeypatch):
    cards, ref = _setup(tmp_path, "근거 [REF-001].")
    assert _run(monkeypatch, cards, ref, tmp_path / "wb", "--gate", flag) == 0


# ── 리뷰 1차 (F111 중복·kind·줄바꿈·설정 오류) ───────────────────
def _qc_counts(model) -> dict:
    from techdoc_core.bundles.loader import load_gate_specs
    from techdoc_core.qc.config import default_config, layer_dirs
    from techdoc_core.qc.engine import run_qc

    cfg = default_config(Path("."))
    specs = {g: s for g, s in load_gate_specs(layer_dirs(cfg)).items() if g in ("V45", "V92")}
    rep = run_qc(model, specs, dict(REGISTRY), cfg)
    return {r["gate"]: r["count"] for r in rep["results"]}


def test_f111_v45_v92_report_one_defect_once():
    """md 원고의 같은 `[REF-n](…)`는 V45만 센다 — 합계가 부풀지 않는다(V92는 V45가 제외하는 꼴만 더 봄)."""
    both = sample_model(draft={"a.md": "참여 [REF-001](16.5절)."}, references=REFS)
    assert _qc_counts(both) == {"V45": 1, "V92": 0}
    url = sample_model(draft={"a.md": "참조 [REF-001](https://x.org/a)."}, references=REFS)
    assert _qc_counts(url) == {"V45": 0, "V92": 1}
    card = sample_model(cards={"1.1": _card("참여 [REF-001](16.5절).")}, references=REFS)
    assert _qc_counts(card) == {"V45": 0, "V92": 1}  # 카드는 V45가 읽지 않는다


def test_f111_f80_underscore_draft_counted_by_v92():
    """`_`로 시작하는 md는 V45(prose 규칙)가 안 읽는다 — V92가 세서 두 게이트 모두 0이 되지 않게."""
    m = sample_model(draft={"_x.md": "참여 [REF-001](16.5절).", "a.md": "정상 [REF-001]."},
                     references=REFS)
    assert _qc_counts(m) == {"V45": 0, "V92": 1}


def test_f89_v92_reads_escaped_newline_fence():
    """JSON에서 두 번 이스케이프된 `\\n` 줄바꿈 속 코드 펜스 안의 `[REF](`는 지적하지 않는다."""
    body = "앞 \\n```\\n예 [REF-001](x)\\n```\\n뒤 [REF-001]."
    assert _v92({"1.1": _card(body)}) == []
    assert len(_v92({"1.1": _card("앞 \\n실제 [REF-001](16.5절)\\n뒤.")})) == 1


def test_f89_v8_orphan_has_kind_code():
    from techdoc_core.render.pregate import _refine

    f = REGISTRY["V8"](sample_model(cards={"1.1": _card("[REF-001]")}, references=REFS)).findings
    assert {x.kind for x in f if "REF-900" in x.msg} == {"orphan"}
    # 글머리가 달라져도 kind로 가른다 — 같은 글을 가진 다른 종류는 남는다
    report = {"summary": {}, "results": [{"gate": "V8", "verdict": "fail", "level": "막음", "count": 2,
                                          "items": [{"loc": "a", "msg": "고아 REF(말만 같음)"},
                                                    {"loc": "b", "msg": "x", "kind": "orphan"}]}]}
    _refine(report)
    assert [i["loc"] for i in report["results"][0]["items"]] == ["a"]


def test_f89_render_config_error_reports_cleanly(tmp_path, monkeypatch, capsys):
    cards, ref = _setup(tmp_path, "근거 [REF-001].")
    proj = tmp_path / "proj"
    proj.mkdir()
    (proj / "techdoc.project.yaml").write_text("gates: [unclosed\n", encoding="utf-8")
    with pytest.raises(SystemExit) as e:
        _run(monkeypatch, cards, ref, tmp_path / "wb", "--project", str(proj), "--gate", "on")
    assert e.value.code == 2
    assert "Traceback" not in capsys.readouterr().err


def test_f89_from_md_pregate_includes_v45(tmp_path, monkeypatch, capsys):
    md = tmp_path / "md"
    md.mkdir()
    (md / "1.1.md").write_text("# 1.1\n\n참여 [REF-001](16.5절).\n", encoding="utf-8")
    ref = tmp_path / "reference_list.json"
    ref.write_text(json.dumps({"refs": REFS}), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["render", "--webbook", "--from-md", str(md), "--refs",
                                      str(ref), "-o", str(tmp_path / "wb")])
    assert main() == 1
    assert "V45" in capsys.readouterr().out
