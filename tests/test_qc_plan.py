"""기획서 완전성 게이트 V101~V103 (v1.12-p2, 결정 E24).

설계 노트 `docs/superpowers/notes/2026-11-25-planning-first-design.md` 2.2(찼다는 기준)·2.3(덱 절·판 절)·
2.4(연결 규칙)·4절 ④. 입력은 `<out>/plan/기획서.md`를 결정적 파서로 읽은 `PlanDoc`이다.
- V101 필수 항목 — 절마다 「찼다」 기준·자리표시·`[추정]`·물을 질문의 답·메시지 수(0 막음, 3~7 밖 경고).
- V102 연결 — 메시지 ↔ 장 ↔ 근거 ↔ 조사 질문 ↔ 시각 계획, 예비 조사 `no` 장의 처리.
- V103 변형 일관 — 독자 수준 ⊆ 형식 수준, 덱 형식 ⇒ 덱 절, 일반용·요약본 ⇒ 판 절, 「이해」 칸 배치 나열 경고.
"""
from __future__ import annotations

import json
import warnings
from pathlib import Path

import pytest

import techdoc_core.qc.gates  # noqa: F401 — 게이트 등록
from techdoc_core.bundles.loader import core_bundle_dir, load_gate_specs
from techdoc_core.plan import PlanParseWarning, parse_plan_md
from techdoc_core.qc.adapters import build_model
from techdoc_core.qc.adapters_plan import build_plan_model
from techdoc_core.qc.config import default_config
from techdoc_core.qc.engine import exit_code, run_qc, run_selftests
from techdoc_core.qc.registry import ADVISORY_KIND, REGISTRY, sample_model

PLUGIN = Path(__file__).resolve().parents[1]
FIXTURE = PLUGIN / "tests" / "fixtures" / "plan" / "plan_full.md"
PLAN_GATES = ("V101", "V102", "V103")


def _full() -> str:
    return FIXTURE.read_text(encoding="utf-8")


def _edit(text: str, old: str, new: str) -> str:
    assert old in text, old
    return text.replace(old, new)


def _plan(text: str | None = None):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", PlanParseWarning)
        return parse_plan_md(text if text is not None else _full())


def _model(text: str | None = None):
    m = sample_model()
    m.plan = _plan(text)
    return m


def _run(gid: str, text: str | None = None):
    return REGISTRY[gid](_model(text))


def _blocks(out) -> list:
    return [f for f in out.findings if f.kind != ADVISORY_KIND]


def _advisories(out) -> list:
    return [f for f in out.findings if f.kind == ADVISORY_KIND]


def _specs():
    return load_gate_specs([("core", core_bundle_dir())])


def _report(model):
    from techdoc_core.qc.config import default_config as dc

    specs = {g: s for g, s in _specs().items() if g in PLAN_GATES}
    return run_qc(model, specs, {g: REGISTRY[g] for g in PLAN_GATES}, dc(Path(".")))


def _row(report, gid):
    return next(r for r in report["results"] if r["gate"] == gid)


# ── 통과 표본·명세 ──

def test_r_plan_full_fixture_passes_all_gates():
    """다 찬 합성 기획서는 세 게이트 모두 지적 0."""
    for gid in PLAN_GATES:
        out = _run(gid)
        assert out.findings == [], (gid, out.findings)
        assert out.targets_read >= 1


def test_r_plan_gate_specs_and_selftests():
    """V101~V103: 본체·막음·입력 plan, 표본 자기검사 통과(위반·통과 표본 각 1 이상)."""
    specs = _specs()
    for gid in PLAN_GATES:
        s = specs[gid]
        assert s.layer == "본체" and s.level == "막음"
        assert s.inputs == ["plan"]
        samples = REGISTRY[gid].samples
        assert any(x.expect == 0 for x in samples) and any(x.expect > 0 for x in samples)
    assert not run_selftests({g: REGISTRY[g] for g in PLAN_GATES})
    assert len(specs) == 113  # v1.14 T5: PLG-edit · p7: V104 · h4: V96~V98 · v1.13 k11: PLG-brief · k9: V107·V108 · T4: V109·V110


def test_r_plan_placeholder_dict_values():
    """사전 값은 설계 노트 2.2 그대로 — 자리표시 7개와 추정 표지."""
    d = json.loads((core_bundle_dir() / "dicts" / "plan_placeholders.json").read_text("utf-8"))
    assert d["placeholders"] == ["미정", "TBD", "추후", "검토 중", "??", "…", "○○"]
    assert d["guess_markers"] == ["[추정]"]
    # 리뷰 1차 I2: 칸 어디서든 막는 낱말(뜻이 하나뿐인 표지) — 나머지는 칸 전체가 자리표시일 때만 막음
    assert d["anywhere"] == ["TBD", "??", "○○"]


def test_r_plan_placeholder_words_in_sentence_warn_only():
    """리뷰 1차 I2 — 「미정·추후·검토 중·…」이 문장 안에 쓰이면 알림(경고)만, 칸 전체가 그것이면 막음."""
    text = _edit(_full(), "| 외부 웹 검색 | 사내 문서만 대상으로 한다 |",
                 "| 외부 웹 검색 | 추후 별도 보고서에서 다룬다 |\n"
                 "| 가격 비교 | 가격 미정 제품은 비교에서 뺀다 |\n"
                 "| 표준 동향 | …표준 검토 중 |")
    out = _run("V101", text)
    assert _blocks(out) == [], _blocks(out)
    adv = [f for f in _advisories(out) if f.loc == "기획서:범위"]
    assert len(adv) == 3, adv
    # 칸 전체가 자리표시(앞뒤 문장부호·빈칸 무시)면 막음
    for cell in ("추후", "「미정」", "…", "검토 중.", "??", "○○"):
        t = _edit(_full(), "| 외부 웹 검색 | 사내 문서만 대상으로 한다 |", f"| 외부 웹 검색 | {cell} |")
        assert [f.loc for f in _blocks(_run("V101", t))] == ["기획서:범위"], cell
    # 뜻이 하나뿐인 표지는 문장 안에서도 막음
    for word in ("TBD", "??", "○○", "[추정]"):
        t = _edit(_full(), "| 외부 웹 검색 | 사내 문서만 대상으로 한다 |",
                  f"| 외부 웹 검색 | 사내 문서만 {word} 대상으로 한다 |")
        assert [f.loc for f in _blocks(_run("V101", t))] == ["기획서:범위"], word


def test_r_plan_deck_only_general_needs_no_editions():
    """리뷰 1차 M1 — 판 절은 책 형식(webbook·pdf)의 판. 덱만 만드는 기획은 일반 청중이어도 판 절이 없어도 된다."""
    text = _edit(_full(), "- 종류: book+deck", "- 종류: deck")
    text = _edit(text, "| webbook | expert, general | 원본 |\n| pdf | expert | 원본, 배포본 |\n"
                       "| pptx | general | 배포본 |", "| pptx | expert, general | 배포본 |")
    text = text.split("## 15. 판 기획")[0]
    for gid in PLAN_GATES:
        assert _blocks(_run(gid, text)) == [], (gid, _blocks(_run(gid, text)))
    # 책 형식에 general이 있으면 여전히 판 절 필요
    book = _full().split("## 15. 판 기획")[0]
    assert any(f.loc == "기획서:판 기획" for f in _blocks(_run("V103", book)))


# ── V101 필수 항목 ──

def test_r_plan_v101_empty_purpose_blocks():
    out = _run("V101", _edit(_full(), "- 목적: 사내 문서 검색 시스템을 새로 들일지 판단할 근거를 한 권으로 모은다.",
                             "- 목적:"))
    assert [f.loc for f in _blocks(out)] == ["기획서:목적"]


def test_r_plan_placeholder_and_guess_marker_block():
    """「미정」 같은 자리표시나 `[추정]`이 남은 절은 빈 절 — 막음, 절·칸을 짚는다."""
    text = _edit(_full(), "- 톤: 차분하고 믿음직한", "- 톤: 미정")
    text = _edit(text, "| 정보시스템 담당자 | 검색 엔진 운영 경험 | expert |",
                 "| 정보시스템 담당자 | 검색 엔진 운영 경험 [추정] | expert |")
    text = _edit(text, "- 테마: light", "- 테마: tbd")
    out = _run("V101", text)
    blocks = _blocks(out)
    locs = sorted(f.loc for f in blocks)
    assert locs == ["기획서:독자·수준", "기획서:디자인 방향", "기획서:디자인 방향"], blocks
    msgs = " ".join(f.msg for f in blocks)
    assert "미정" in msgs and "[추정]" in msgs and "TBD" in msgs.upper()


def test_r_plan_unanswered_question_blocks_in_v101():
    out = _run("V101", _edit(_full(), "| 발표 시간은 몇 분인가 | 20분 |", "| 발표 시간은 몇 분인가 |  |"))
    assert [f.loc for f in _blocks(out)] == ["기획서:위험·미확인 사항"]


def test_r_plan_message_count_outside_3_7_warns_not_blocks():
    """메시지 8개 — 경고(묶기 권장)만, 막지 않고 메시지를 줄이지 않는다. 0개면 막음."""
    extra = "".join(f"- M{i}: 추가 주장 {i}은 근거로 뒷받침된다.\n" for i in range(5, 9))
    text = _edit(_full(), "- M4: 도입은 문서 정리부터 시작해야 효과가 난다.\n",
                 "- M4: 도입은 문서 정리부터 시작해야 효과가 난다.\n" + extra)
    text = _edit(text, "- 메시지: M4\n", "- 메시지: M4, M5, M6, M7, M8\n")
    # 덱 흐름(다섯 칸 ③, E25)과 그 장 계획(④)에도 같은 수를 더한다
    rows = "".join(f"| 추가 주장 {i}은 뒷받침된다 | M{i} | A3 | C3 | - |\n" for i in range(5, 9))
    text = _edit(text, "| 문서 정리부터 시작해야 한다 | M4 | A3 | C3 | 6 |\n",
                 "| 문서 정리부터 시작해야 한다 | M4 | A3 | C3 | 6 |\n" + rows)
    slides = "".join(f"| {i} | 근거 | 헤드라인, 그림 | 수치 | - | - | 추가 그림 | 추가 결론 | - |\n"
                     for i in range(5, 9))
    text = _edit(text, "| 요청은 한 문장과 단계 이름으로 충분하다 |\n",
                 "| 요청은 한 문장과 단계 이름으로 충분하다 |\n" + slides)
    model = _model(text)
    assert len(model.plan.messages) == 8
    out = REGISTRY["V101"](model)
    assert _blocks(out) == []
    adv = _advisories(out)
    assert len(adv) == 1 and "8개" in adv[0].msg and "묶" in adv[0].msg
    rep = _report(model)
    row = _row(rep, "V101")
    assert row["verdict"] == "fail" and row["level"] == "경고"
    assert exit_code(rep) == 0
    assert len(model.plan.messages) == 8  # 자르지 않음
    # 0개 — 막음
    zero = _full()
    for line in [ln for ln in zero.splitlines() if ln.startswith("- M")]:
        zero = zero.replace(line + "\n", "")
    out0 = _run("V101", zero)
    assert any("메시지" in f.msg and "0개" in f.msg for f in _blocks(out0))


def test_r_plan_v101_malformed_row_blocks_other_parse_notes_warn():
    """p1 리뷰 요구: 필수 절의 `malformed_row`·`empty_value`는 막음, 그 밖의 파서 알림은 경고로 보인다."""
    text = _edit(_full(), "| 경영진 | 업무 흐름은 알지만 기술 용어는 낯섦 | general |",
                 "| 경영진 | 업무 흐름은 알지만 | 기술 용어는 낯섦 | general |")
    text = _edit(text, "- 서술 형식: 서술형\n", "- 서술 형식: 서술형\n- 모르는 라벨: 값\n")
    out = _run("V101", text)
    blocks = _blocks(out)
    assert any(f.loc == "기획서:독자·수준" and "malformed_row" in f.msg for f in blocks), blocks
    adv = _advisories(out)
    assert any(f.loc == "기획서:용어·문체 방침" and "unknown_label" in f.msg for f in adv), adv
    # 빈 「시각 없음 이유:」(empty_value)도 막음
    text2 = _edit(_full(), "- 주장: 문서 정리가 먼저여야 검색 품질이 오른다.\n",
                  "- 주장: 문서 정리가 먼저여야 검색 품질이 오른다.\n- 시각 없음 이유:\n")
    assert any("empty_value" in f.msg for f in _blocks(_run("V101", text2)))


def test_r_plan_v101_reviews_must_open_none_is_not_zero():
    """「반드시 미해결」을 읽지 못한 칸(None)은 0이 아니다 — 막음. 1 이상도 막음."""
    out = _run("V101", _edit(_full(), "| 편집자 | 통과 | 0 |", "| 편집자 | 통과 |  |"))
    assert [f.loc for f in _blocks(out)] == ["기획서:검토 기록"]
    out2 = _run("V101", _edit(_full(), "| 편집자 | 통과 | 0 |", "| 편집자 | 보완 | 2 |"))
    assert [f.loc for f in _blocks(out2)] == ["기획서:검토 기록"]
    out3 = _run("V101", _edit(_full(), "| 청중 | 통과 | 0 |\n", ""))  # 덱이 있으면 청중 관점 필수
    assert any("청중" in f.msg for f in _blocks(out3))


def test_r_plan_v101_parse_error_blocks():
    """필수 절이 없어 파서가 멈추면 기획서는 있되 읽지 못함 — 대상 있음·막음(대상 없음이 아님)."""
    m = sample_model()
    m.plan_error = "기획서 [purpose] 필수 절 「목적」이 없음"
    out = REGISTRY["V101"](m)
    assert out.targets_read == 1 and len(_blocks(out)) == 1
    for gid in ("V102", "V103"):
        assert REGISTRY[gid](m).findings == []


# ── V102 연결 ──

def test_r_plan_v102_message_and_chapter_links():
    # 장이 맡지 않는 메시지 + 메시지 없는 장 + 없는 메시지 id
    text = _edit(_full(), "- 메시지: M4\n", "- 메시지: M9\n")
    out = _run("V102", text)
    msgs = [f.msg for f in _blocks(out)]
    assert any("M4" in m for m in msgs) and any("M9" in m for m in msgs), msgs
    text2 = _edit(_full(), "- 메시지: M4\n", "")
    out2 = _run("V102", text2)
    assert any(f.loc == "기획서:장 구성/C3" for f in _blocks(out2))


def test_r_plan_v102_evidence_needs_question():
    text = _edit(_full(), "| 도입 사례의 단계별 효과 | Q3 | 기업, 기관 |", "| 도입 사례의 단계별 효과 | - | 기업, 기관 |")
    out = _run("V102", text)
    assert any(f.loc == "기획서:장 구성/C3" and "질문" in f.msg for f in _blocks(out))


def test_r_plan_visual_needs_reader_understands():
    """시각 계획마다 「보여 주는 것」과 「독자가 이해하게 되는 것」 둘 다 — 하나라도 비면 막음."""
    text = _edit(_full(), "| 키워드 검색이 놓치는 문서가 얼마나 많은지 안다 |", "|  |")
    out = _run("V102", text)
    assert [(f.loc, "이해" in f.msg) for f in _blocks(out)] == [("기획서:장 구성/C1/C1-V1", True)]
    text2 = _edit(_full(), "| C3-V1 | table | 도입 단계별 할 일과 기간 |", "| C3-V1 | table |  |")
    assert [f.loc for f in _blocks(_run("V102", text2))] == ["기획서:장 구성/C3/C3-V1"]


_C3_VISUAL = ("| id | 종류 | 보여 주는 것 | 독자가 이해하게 되는 것 | 자료 출처 |\n"
              "|---|---|---|---|---|\n"
              "| C3-V1 | table | 도입 단계별 할 일과 기간 | 무엇부터 해야 하는지 안다 | Q3 조사 |\n")


def test_r_plan_visual_none_needs_designer_agree():
    """`시각 없음`은 이유가 있고 디자이너 관점 검토가 동의(통과)일 때만 시각 계획으로 인정."""
    base = _full()
    assert _C3_VISUAL in base
    none = base.replace(_C3_VISUAL, "- 시각 없음 이유: 순서를 말로 적으면 충분하다\n")
    assert _blocks(_run("V102", none)) == []
    disagree = _edit(none, "| 디자이너 | 통과 | 0 |", "| 디자이너 | 보완 요청 | 0 |")
    out = _run("V102", disagree)
    assert [f.loc for f in _blocks(out)] == ["기획서:장 구성/C3"]
    assert "디자이너" in _blocks(out)[0].msg
    no_designer = _edit(none, "| 디자이너 | 통과 | 0 |\n", "")
    assert [f.loc for f in _blocks(_run("V102", no_designer))] == ["기획서:장 구성/C3"]
    # 시각 계획이 아예 없으면 막음
    bare = base.replace(_C3_VISUAL, "")
    assert any("시각" in f.msg for f in _blocks(_run("V102", bare)))


def test_r_plan_v102_infeasible_chapter_needs_scope_or_risk():
    """예비 조사 `no`인 장 — 범위 밖으로 옮기거나 위험 절에 대응이 있어야."""
    text = _edit(_full(), "| Q3 | partial | 공개 사례가 적다 |", "| Q3 | no | 공개 사례가 없다 |")
    out = _run("V102", text)
    assert [f.loc for f in _blocks(out)] == ["기획서:장 구성/C3"]
    ok = _edit(text, "| 국내 비용 자료 부족 | 해외 자료를 쓰고 환율·시점을 밝힌다 |",
               "| 국내 비용 자료 부족 | 해외 자료를 쓰고 환율·시점을 밝힌다 |\n"
               "| C3 도입 사례 근거 없음 | 사례 대신 단계별 점검표로 바꾼다 |")
    assert _blocks(_run("V102", ok)) == []
    # C3을 짚는 위험이 C30 같은 다른 id로 오인되지 않는다
    near = _edit(text, "| 국내 비용 자료 부족 | 해외 자료를 쓰고 환율·시점을 밝힌다 |",
                 "| C30 자료 없음 | 대체 |")
    assert [f.loc for f in _blocks(_run("V102", near))] == ["기획서:장 구성/C3"]


# ── V103 변형 일관 ──

def test_r_plan_deck_flow_covers_all_messages():
    """덱 형식이 있으면 덱 절 — 흐름 항목마다 메시지 id, 모든 메시지가 흐름에 한 번 이상."""
    # 흐름은 덱 절 ③ 어떻게(다섯 칸, E25) — 지적 위치 `기획서:덱 기획/어떻게`
    text = _edit(_full(), "| 문서 정리부터 시작해야 한다 | M4 | A3 | C3 | 6 |\n", "")
    out = _run("V103", text)
    assert [(f.loc, "M4" in f.msg) for f in _blocks(out)] == [("기획서:덱 기획/어떻게", True)]
    text2 = _edit(_full(), "| 문서 정리부터 시작해야 한다 | M4 | A3 | C3 | 6 |",
                  "| 문서 정리부터 시작해야 한다 | - | A3 | C3 | 6 |")
    msgs = [f.msg for f in _blocks(_run("V103", text2))]
    assert any("메시지 id" in m for m in msgs) and any("M4" in m for m in msgs), msgs
    no_deck = _full().split("## 14. 덱 기획")[0] + "## 15. 판 기획" + _full().split("## 15. 판 기획")[1]
    out3 = _run("V103", no_deck)
    assert any(f.loc == "기획서:덱 기획" and "없음" in f.msg for f in _blocks(out3))


def test_r_plan_levels_match_editions():
    """독자 수준 ⊆ 형식 수준, 일반용·요약본이면 판 절에 그 수준 키."""
    no_ed = _full().split("## 15. 판 기획")[0]
    out = _run("V103", no_ed)
    assert any(f.loc == "기획서:판 기획" and "general" in f.msg for f in _blocks(out))
    wrong_key = _edit(_full(), "### general", "### summary")
    msgs = [f.msg for f in _blocks(_run("V103", wrong_key))]
    assert any("general" in m for m in msgs) and any("summary" in m for m in msgs), msgs
    lvl = _edit(_full(), "| webbook | expert, general | 원본 |", "| webbook | expert | 원본 |")
    lvl = _edit(lvl, "| pptx | general | 배포본 |", "| pptx | expert | 배포본 |")
    out3 = _run("V103", lvl)
    assert any(f.loc == "기획서:산출 형식·판" and "general" in f.msg for f in _blocks(out3))


def test_r_plan_layout_only_understanding_warns():
    """「이해」 칸이 V95 배치 표지어뿐이면 경고(막지 않음) — 해석 문장이 같이 있으면 통과."""
    text = _edit(_full(), "| 두 결과를 합치는 까닭을 이해한다 |",
                 "| 왼쪽에는 키워드 검색, 오른쪽에는 의미 검색 단계를 놓았다 |")
    model = _model(text)
    out = REGISTRY["V103"](model)
    assert _blocks(out) == []
    adv = _advisories(out)
    assert [f.loc for f in adv] == ["기획서:장 구성/C2/C2-V1"] and "왼쪽에는" in adv[0].msg
    rep = _report(model)
    assert _row(rep, "V103")["level"] == "경고" and exit_code(rep) == 0
    ok = _edit(_full(), "| 두 결과를 합치는 까닭을 이해한다 |",
               "| 왼쪽에는 키워드 검색을 놓았다. 두 결과를 합쳐야 빠짐이 준다 |")
    assert REGISTRY["V103"](_model(ok)).findings == []


# ── 대상 없음·어댑터 ──

def _write_plan(out_dir: Path, text: str) -> None:
    (out_dir / "plan").mkdir(parents=True, exist_ok=True)
    (out_dir / "plan" / "기획서.md").write_text(text, encoding="utf-8")


def test_r_plan_absent_is_no_target(tmp_path):
    """기획서가 없으면 V101~V103은 대상 없음(no-target) — 단계 거부는 p4 게이트 몫."""
    out = tmp_path / "output"
    (out / "cards").mkdir(parents=True)
    (out / "cards" / "1.1_card.json").write_text(json.dumps(
        {"card_id": "1.1", "sections": {"s1": {"title": "본문", "body": "글."}}}, ensure_ascii=False),
        encoding="utf-8")
    assert build_plan_model(out) is None
    cfg = default_config(tmp_path)
    model = build_model(tmp_path, cfg)
    assert model.plan is None and model.plan_error is None
    rep = _report(model)
    for gid in PLAN_GATES:
        assert _row(rep, gid)["verdict"] == "no-target"


def test_r_plan_adapter_reads_plan_and_plan_only_project_runs(tmp_path):
    """`<out>/plan/기획서.md`를 읽는다. 원고 없이 기획서만 있는 프로젝트(S0)도 입력 없음이 아니고,
    원고 게이트는 「기획 단계」로 끔 — 기획 게이트만 판정한다."""
    out = tmp_path / "output"
    _write_plan(out, _full())
    plan = build_plan_model(out)
    assert plan is not None and len(plan.chapters) == 3
    cfg = default_config(tmp_path)
    model = build_model(tmp_path, cfg)
    assert model.plan is not None and not model.is_empty()
    specs = _specs()
    rep = run_qc(model, specs, dict(REGISTRY), cfg)
    assert not rep["input_empty"]
    for gid in PLAN_GATES:
        assert _row(rep, gid)["verdict"] == "pass", _row(rep, gid)
    v8 = _row(rep, "V8")
    assert v8["verdict"] == "skip" and "기획" in v8["reason"]
    assert exit_code(rep) == 0
    # 리뷰 1차 I1 — 기획 단계 판정은 늘 경고 줄로 알린다(찾은 경로)
    assert any("기획 단계로 판정" in w and "원고 없음" in w for w in rep["warnings"]), rep["warnings"]
    # 리뷰 1차 M3 — 사람용 표는 원고 게이트 「끔」 행을 한 줄로 접고 V101~V103 행은 보인다
    from techdoc_core.qc.engine import format_report

    text = format_report(rep)
    assert text.count("기획 단계 — 원고 없음") == 1, text
    assert "V101" in text and "V103" in text
    assert not any(ln.startswith("V8 ") for ln in text.splitlines())
    # 읽지 못하는 기획서 — 막음(대상 없음이 아님)
    _write_plan(out, _full().replace("## 1. 목적", "## 1. 목표"))
    model2 = build_model(tmp_path, cfg)
    assert model2.plan is None and model2.plan_error
    rep2 = run_qc(model2, specs, dict(REGISTRY), cfg)
    assert _row(rep2, "V101")["verdict"] == "fail" and exit_code(rep2) == 1


@pytest.mark.parametrize("artifact", ["writer_state.json", "plan/approval.json",
                                      "document_draft.json", "cards/"])
def test_r_plan_stage_not_entered_with_downstream_artifacts(tmp_path, artifact):
    """리뷰 1차 I1 — 기획 다음 단계 산출물(writer_state·승인 도장·document_*.json·카드 폴더)이 있는데
    원고(카드)를 못 찾으면 기획 단계가 아니라 예전처럼 입력 없음(종료 2)과 경고."""
    out = tmp_path / "output"
    _write_plan(out, _full())
    p = out / artifact
    if artifact.endswith("/"):
        p.mkdir(parents=True)
    else:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("{}", encoding="utf-8")
    cfg = default_config(tmp_path)
    model = build_model(tmp_path, cfg)
    rep = run_qc(model, _specs(), dict(REGISTRY), cfg)
    assert rep["input_empty"] and exit_code(rep) == 2, rep["warnings"]
    assert rep["warnings"] and rep["warnings"][0].startswith("입력 없음")
    assert not any("기획 단계로 판정" in w for w in rep["warnings"])


# ── F111 ──

@pytest.mark.parametrize("gid", PLAN_GATES)
def test_r_plan_gates_unique_findings(gid):
    """F111 규약 — 같은 결손이 여러 자리에 있어도 원 출력(`__wrapped__`)의 (loc, msg)가 고유."""
    text = _full()
    for cell in ("| 키워드 검색이 놓치는 문서가 얼마나 많은지 안다 |", "| 어떤 문서가 주로 빠지는지 안다 |",
                 "| 두 결과를 합치는 까닭을 이해한다 |", "| 혼합 검색이 균형점인 이유를 안다 |"):
        text = _edit(text, cell, "| 왼쪽에는 가, 오른쪽에는 나를 놓았다 |" if gid == "V103" else "|  |")
    text = _edit(text, "- 톤: 차분하고 믿음직한", "- 톤: 미정 미정")
    text = _edit(text, "- 쪽 밀도: 보통", "- 쪽 밀도: 미정")
    text = _edit(text, "| 발표 시간은 몇 분인가 | 20분 |",
                 "| 발표 시간은 몇 분인가 |  |\n| 발표 시간은 몇 분인가 |  |")
    text = _edit(text, "| 문서 정리부터 시작해야 한다 | M4 | A3 | C3 | 6 |",
                 "| 문서 정리부터 시작해야 한다 | - | A3 | C3 | 6 |\n| 같은 줄 | - | A3 | C3 | 6 |")
    raw = REGISTRY[gid].__wrapped__(_model(text)).findings
    assert raw, gid
    keys = [(f.loc, f.msg) for f in raw]
    assert len(keys) == len(set(keys)), [k for k in keys if keys.count(k) > 1]
