"""기획서 덱 절 다섯 칸 (v1.12-h0, 결정 E25 「발표자료 기획 강화」).

노트 `docs/superpowers/notes/2026-11-26-deck-planning.md` 3절(사용자 정의 다섯 칸) — 목적 / 무엇을 / 어떻게 /
잘(효과·디자인) / 질문과 답변. 기획서 `## 14. 덱 기획` 아래 `### 1. 목적` … `### 5. 질문과 답변` 소제목.
- V101: 덱 형식이 있으면 다섯 칸을 채움(선택 칸 brand_colors·backup_slide·흐름 minutes·reveal), reveal을 쓰면
  까닭 필수 — 막음. 뺄 것 빔 = 경고.
- V102: 주장마다 근거 · 흐름 항목마다 주장 id · ④ 장 계획이 흐름을 모두 덮음 · 시각은 보여 줄 것+청중이 얻을 것
  또는 시각 없음 이유 — 막음. 설득 쓰임새(briefing·seminar)에서 질문 3개 미만 = 경고.
- V103: 쓰임새 키가 `bundles/core/deck/usages.yaml`에 있음 — 막음. 명사형 헤드라인 · 구조 차례 · 발표용과 읽기용
  섞임 = 경고. 쓰임새 기본 틀은 안내만(상한 아님, P0-02).
- 기획 검토: 덱이면 청중·디자이너 관점 필수, 판정 「반대」(= 「반드시」 지적)는 승인 불가.
"""
from __future__ import annotations

import json
import shutil
import warnings
from pathlib import Path

import pytest

import techdoc_core.qc.gates  # noqa: F401 — 게이트 등록
from techdoc_core.plan import (
    PlanDoc,
    PlanParseWarning,
    load_deck_usages,
    parse_plan_md,
    plan_json_bytes,
    plan_sha256,
)
from techdoc_core.plan.gate import (
    PlanApprovalError,
    _review_problems,
    approve,
    completeness_blocking,
)
from techdoc_core.qc.registry import ADVISORY_KIND, REGISTRY, sample_model
from tests.plan_reviews import write_reviews

PLUGIN = Path(__file__).resolve().parents[1]
FIXTURE = PLUGIN / "tests" / "fixtures" / "plan" / "plan_full.md"
DEMO = PLUGIN / "tests" / "fixtures" / "demo"
USAGES = PLUGIN / "bundles" / "core" / "deck" / "usages.yaml"

SLIDE1 = ("| 1 | 물음 | 헤드라인, 막대, 출처 | 놓친 문서 막대 | - | - | 방식별 재현율 막대 | "
          "지금 방식이 문서 절반을 놓친다는 것 | - |")
SLIDE3 = ("| 3 | 근거 | 헤드라인, 균형점, 나머지 방식 | 혼합 검색 점 | 비용 축 → 정확도 축 → 균형점 | "
          "균형점을 마지막에 보여 결론으로 남긴다 | 방식별 정확도와 비용 | 혼합 검색이 균형점이라는 것 | - |")
SLIDE4 = ("| 4 | 요청 | 헤드라인, 첫 단계 | 문서 정리 단계 | - | - | - | - | "
          "요청은 한 문장과 단계 이름으로 충분하다 |")
FLOW4 = "| 문서 정리부터 시작해야 한다 | M4 | A3 | C3 | 6 |"
QA2 = "| 지금 검색을 버려야 하나 | 버리지 않고 함께 쓴다 | C2 | - |\n"
OMIT = "| 검색 엔진별 설정 값 | 도입 결정에 쓰이지 않는다 — 원고 2장으로 돌린다 |\n"


@pytest.fixture(autouse=True)
def _fixed_time(monkeypatch):
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "1764000000")


def _full() -> str:
    return FIXTURE.read_bytes().decode("utf-8")


def _edit(text: str, old: str, new: str) -> str:
    assert old in text, old
    return text.replace(old, new, 1)


def _plan(text: str | None = None) -> PlanDoc:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", PlanParseWarning)
        return parse_plan_md(text if text is not None else _full())


def _run(gid: str, text: str | None = None):
    m = sample_model()
    m.plan = _plan(text)
    return REGISTRY[gid](m)


def _blocks(out) -> list:
    return [f for f in out.findings if f.kind != ADVISORY_KIND]


def _advisories(out) -> list:
    return [f for f in out.findings if f.kind == ADVISORY_KIND]


def _deck_blocks(gid: str, text: str) -> list:
    return [f for f in _blocks(_run(gid, text)) if f.loc.startswith("기획서:덱 기획")]


# ── 파서 ──

def test_e25_deck_section_five_columns_parse():
    with warnings.catch_warnings():
        warnings.simplefilter("error", PlanParseWarning)
        plan = parse_plan_md(_full())
    d = plan.deck
    assert d is not None
    # ① 목적
    assert d.purpose.audience == "경영진"
    assert d.purpose.audience_now.startswith("지금 검색의 불편")
    assert d.purpose.criteria and d.purpose.audience_after == "도입 여부를 결정한다"
    assert d.purpose.one_sentence.endswith("찾는다.")
    # ② 무엇을
    assert [c.id for c in d.what.claims] == ["A1", "A2", "A3"]
    assert d.what.claims[0].evidence == ["C1", "C1-V1"]
    assert d.what.omit[0].item == "검색 엔진별 설정 값" and d.what.omit[0].why
    # ③ 어떻게
    h = d.how
    assert h.usage == ["briefing"] and h.minutes == 20
    assert h.delivery and h.venue == "회의실 큰 화면"
    assert h.structure == ["물음", "근거", "요청"]
    assert h.opening and h.closing and h.notes_policy
    assert [(f.message_id, f.claim_id, f.chapter_id, f.minutes) for f in h.flow] == [
        ("M1", "A1", "C1", 4), ("M2", "A2", "C2", 5), ("M3", "A2", "C2", 5), ("M4", "A3", "C3", 6)]
    # ④ 잘
    look = d.well.deck
    assert [(c.token, c.means) for c in look.color_map] == [("제안", "혼합 검색"),
                                                             ("기존", "지금 쓰는 키워드 검색")]
    assert look.motif and look.rhythm and look.cover_concept and look.tone and look.density
    assert look.brand_colors is None  # 선택 칸
    s = d.well.slides
    assert [x.flow_idx for x in s] == [1, 2, 3, 4]
    assert s[0].role == "물음" and s[0].eye_order == ["헤드라인", "막대", "출처"]
    assert s[0].reveal is None and s[0].visual.audience_gets
    assert s[2].reveal is not None and s[2].reveal.order == ["비용 축", "정확도 축", "균형점"]
    assert s[2].reveal.why.startswith("균형점을")
    assert s[3].visual.none_why and not s[3].visual.shows
    # ⑤ 질문과 답변
    assert len(d.qa) == 3 and d.qa[0].evidence == ["C2", "Q2"]
    assert d.qa[0].backup_slide == "부록 1" and d.qa[1].backup_slide is None
    # 파생 plan.json은 결정적이고 다시 읽힌다(필드 덤프 ↔ 모델)
    again = PlanDoc.model_validate(json.loads(plan_json_bytes(plan)))
    assert plan_json_bytes(again) == plan_json_bytes(plan)
    # 덱 절 소제목 밖 낱말·모르는 소제목은 알림
    bad = _edit(_full(), "### 5. 질문과 답변", "### 6. 덧붙임")
    with pytest.warns(PlanParseWarning, match="덧붙임"):
        p2 = parse_plan_md(bad)
    assert p2.deck is not None and p2.deck.qa == []


# ── V101 다섯 칸 채움 ──

def test_e25_v101_deck_fields_required_when_deck_format():
    assert _blocks(_run("V101")) == []
    for old, new, where in (
        ("- 핵심 한 문장: 문서를 정리하고 혼합 검색을 들이면 지금 놓치는 문서 절반을 찾는다.",
         "- 핵심 한 문장:", "목적"),
        ("- 판단 기준: 드는 비용에 비해 문서를 찾는 시간이 줄어드는가", "- 판단 기준:", "목적"),
        ("- 쓰임새: briefing", "- 쓰임새:", "어떻게"),
        ("- 끝맺음: 첫 물음의 답과 도입 결정 요청", "- 끝맺음:", "어떻게"),
        ("- 시간(분): 20", "- 시간(분):", "어떻게"),
        ("- 리듬: 수치가 빽빽한 장 뒤에 한 문장 장을 둔다", "- 리듬:", "잘"),
        ("| 제안 | 혼합 검색 |\n| 기존 | 지금 쓰는 키워드 검색 |\n", "", "잘"),
        (SLIDE1, SLIDE1.replace("| 놓친 문서 막대 |", "| - |"), "잘"),  # 강조 빈 칸
    ):
        found = _deck_blocks("V101", _edit(_full(), old, new))
        assert [f.loc for f in found] == [f"기획서:덱 기획/{where}"], (old, found)
    # 질문과 답변 칸이 비면 경고만(리뷰 1차 I2 — test_e25_qa_zero_warns_not_blocks_for_persuasive), 행의 빈 칸은 막음
    half_qa = _edit(_full(), QA2, "| 지금 검색을 버려야 하나 | - | C2 | - |\n")
    assert [f.loc for f in _deck_blocks("V101", half_qa)] == ["기획서:덱 기획/질문과 답변"]
    # 뺄 것 빔 = 경고(막지 않음)
    out = _run("V101", _edit(_full(), OMIT, ""))
    assert _blocks(out) == []
    assert any("뺄 것" in f.msg for f in _advisories(out))
    # 선택 칸(브랜드 색·백업 장·흐름 시간)은 비어도 막지 않는다
    opt = _edit(_full(), FLOW4, "| 문서 정리부터 시작해야 한다 | M4 | A3 | C3 | - |")
    opt = _edit(opt, "| C2, Q2 | 부록 1 |", "| C2, Q2 | - |")
    assert _blocks(_run("V101", opt)) == []
    with_brand = _edit(_full(), "- 톤: 조용하고 단정한\n- 글 밀도",
                       "- 톤: 조용하고 단정한\n- 브랜드 색: 남색, 회색\n- 글 밀도")
    assert _plan(with_brand).deck.well.deck.brand_colors == ["남색", "회색"]
    assert _blocks(_run("V101", with_brand)) == []


def test_e25_v101_reveal_needs_why():
    no_why = _edit(_full(), "| 균형점을 마지막에 보여 결론으로 남긴다 |", "| - |")
    found = _deck_blocks("V101", no_why)
    assert len(found) == 1 and "까닭" in found[0].msg and "흐름 3" in found[0].msg
    no_order = _edit(_full(), "| 비용 축 → 정확도 축 → 균형점 |", "| - |")
    found2 = _deck_blocks("V101", no_order)
    assert len(found2) == 1 and "드러내는 순서" in found2[0].msg


# ── V102 연결 ──

def test_e25_v102_claims_need_evidence():
    assert _blocks(_run("V102")) == []
    no_ev = _edit(_full(), "| A3 | 문서 정리가 먼저여야 검색 효과가 난다 | C3 |",
                  "| A3 | 문서 정리가 먼저여야 검색 효과가 난다 | - |")
    found = _deck_blocks("V102", no_ev)
    assert len(found) == 1 and "A3" in found[0].msg and "근거" in found[0].msg
    ghost = _edit(_full(), "| A3 | 문서 정리가 먼저여야 검색 효과가 난다 | C3 |",
                  "| A3 | 문서 정리가 먼저여야 검색 효과가 난다 | C9 |")
    found2 = _deck_blocks("V102", ghost)
    assert len(found2) == 1 and "C9" in found2[0].msg
    # REF id·원고 위치도 근거로 받는다
    ref = _edit(_full(), "| A3 | 문서 정리가 먼저여야 검색 효과가 난다 | C3 |",
                "| A3 | 문서 정리가 먼저여야 검색 효과가 난다 | REF-012, 원고 3.2절 |")
    assert _deck_blocks("V102", ref) == []


def test_e25_v102_flow_links_claims():
    bad = _edit(_full(), FLOW4, "| 문서 정리부터 시작해야 한다 | M4 | A9 | C3 | 6 |")
    found = _deck_blocks("V102", bad)
    assert any("A9" in f.msg for f in found), found
    blank = _edit(_full(), FLOW4, "| 문서 정리부터 시작해야 한다 | M4 | - | C3 | 6 |")
    assert any("주장" in f.msg and "흐름 4" in f.msg for f in _deck_blocks("V102", blank))
    # 흐름에 한 번도 쓰이지 않은 주장은 경고(막지 않음)
    unused = _edit(bad, "| A9 |", "| A2 |")
    out = _run("V102", unused)
    assert _deck_blocks("V102", unused) == []
    assert any("A3" in f.msg for f in _advisories(out))


def test_e25_v102_slides_cover_flow():
    gone = _edit(_full(), SLIDE4 + "\n", "")
    found = _deck_blocks("V102", gone)
    assert len(found) == 1 and "흐름 4" in found[0].msg
    stray = _edit(_full(), SLIDE4, SLIDE4.replace("| 4 |", "| 7 |", 1))
    msgs = [f.msg for f in _deck_blocks("V102", stray)]
    assert any("7" in m for m in msgs) and any("흐름 4" in m for m in msgs), msgs


def test_e25_v102_flow_needs_evidence_and_visual():
    half = _edit(_full(), "| 지금 방식이 문서 절반을 놓친다는 것 |", "| - |")
    found = _deck_blocks("V102", half)
    assert len(found) == 1 and "청중이 얻을 것" in found[0].msg
    none_ok = _edit(_full(), SLIDE1, SLIDE1.replace("| 방식별 재현율 막대 | 지금 방식이 문서 절반을 놓친다는 것 | - |",
                                                    "| - | - | 물음 장은 글 한 줄이 더 세다 |"))
    assert _deck_blocks("V102", none_ok) == []
    # 근거 없는 주장을 쓰는 흐름 항목도 막는다
    both = _edit(half, "| A1 | 키워드 검색은 표현이 다른 문서를 놓친다 | C1, C1-V1 |",
                 "| A1 | 키워드 검색은 표현이 다른 문서를 놓친다 | - |")
    assert len(_deck_blocks("V102", both)) == 2


def test_e25_qa_count_warns_for_briefing():
    two = _edit(_full(), QA2, "")
    out = _run("V102", two)
    assert _deck_blocks("V102", two) == []
    assert any("질문" in f.msg and "3" in f.msg for f in _advisories(out))
    lecture = _edit(two, "- 쓰임새: briefing", "- 쓰임새: lecture")
    assert not any("질문" in f.msg and "3" in f.msg for f in _advisories(_run("V102", lecture)))
    seminar = _edit(two, "- 쓰임새: briefing", "- 쓰임새: seminar")
    assert any("질문" in f.msg for f in _advisories(_run("V102", seminar)))


# ── V103 쓰임새·헤드라인·구조 ──

def test_e25_v103_unknown_usage_blocks():
    assert _blocks(_run("V103")) == []
    found = _deck_blocks("V103", _edit(_full(), "- 쓰임새: briefing", "- 쓰임새: keynote"))
    assert len(found) == 1 and "keynote" in found[0].msg


def test_e25_v103_noun_headline_warns_not_blocks():
    noun = _edit(_full(), "| 혼합 검색이 가장 균형이 좋다 |", "| 혼합 검색의 균형 |")
    out = _run("V103", noun)
    assert _deck_blocks("V103", noun) == []
    hits = [f for f in _advisories(out) if "결론형" in f.msg]
    assert len(hits) == 1 and "혼합 검색의 균형" in hits[0].msg
    q = _edit(_full(), "| 혼합 검색이 가장 균형이 좋다 |", "| 무엇이 균형점인가? |")
    assert not [f for f in _advisories(_run("V103", q)) if "결론형" in f.msg]


def test_e25_v103_flow_follows_structure_warns():
    swap = _edit(_full(), SLIDE1, SLIDE1.replace("| 1 | 물음 |", "| 1 | 요청 |"))
    out = _run("V103", swap)
    assert _deck_blocks("V103", swap) == []
    assert any("구조" in f.msg for f in _advisories(out))
    assert not any("구조" in f.msg for f in _advisories(_run("V103")))


def test_e25_v103_mixed_handout_advises_split():
    mixed = _edit(_full(), "- 쓰임새: briefing", "- 쓰임새: briefing, handout")
    out = _run("V103", mixed)
    assert _deck_blocks("V103", mixed) == []
    assert any("따로 기획" in f.msg for f in _advisories(out))
    alone = _edit(_full(), "- 쓰임새: briefing", "- 쓰임새: handout")
    assert not any("따로 기획" in f.msg for f in _advisories(_run("V103", alone)))
    two_talks = _edit(_full(), "- 쓰임새: briefing", "- 쓰임새: briefing, seminar")
    assert not any("따로 기획" in f.msg for f in _advisories(_run("V103", two_talks)))


def test_e25_usages_yaml_four_usages():
    import yaml

    raw = yaml.safe_load(USAGES.read_text(encoding="utf-8"))
    assert raw["schema"] == "techdoc-deck-usages/1"
    u = load_deck_usages()
    assert list(u) == ["briefing", "lecture", "seminar", "handout"]
    for key, spec in u.items():
        assert spec["label"], key
        assert isinstance(spec["persuasive"], bool) and isinstance(spec["presenter"], bool)
        # 안내만 — 장 수·글자 수 상한 칸이 없다(P0-02)
        flat = json.dumps(spec, ensure_ascii=False)
        assert not any(w in flat for w in ("max", "limit", "상한:")), key
    assert [k for k, s in u.items() if s["persuasive"]] == ["briefing", "seminar"]
    assert [k for k, s in u.items() if not s["presenter"]] == ["handout"]
    assert "상한이 아니다" in USAGES.read_text(encoding="utf-8")


NOTE = PLUGIN.parent / "docs" / "superpowers" / "notes" / "2026-11-26-deck-planning.md"


@pytest.mark.skipif(not NOTE.is_file(), reason="비공개 결정 노트(공개 미러에는 없음)")
def test_e25_usages_yaml_matches_note_table():
    """리뷰 1차 I1 — usages.yaml은 노트 부록 A 표 그대로(구조·밀도·노트·끝맺음·이름) + 섞임 안내·이름표 금지."""
    import yaml

    note = NOTE.read_text(encoding="utf-8")
    sec = note.split("## 부록 A.", 1)[1]
    rows = [ln for ln in sec.splitlines() if ln.startswith("| `")]
    u = load_deck_usages()
    assert len(rows) == 4
    for ln in rows:
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        key, label = cells[0].split("`")[1], cells[0].split("`")[2].strip()
        spec = u[key]
        assert (spec["label"], spec["structure"], spec["density"], spec["notes"], spec["closing"]) == (
            label, cells[1], cells[2], cells[3], cells[4]), key
        assert spec["density_level"] == cells[2].split("(")[0]
    assert {s["density_level"] for s in u.values()} == {"낮음", "중간", "높음"}
    raw = yaml.safe_load(USAGES.read_text(encoding="utf-8"))
    assert "따로 기획" in raw["mixed_advice"] and "섞지 않" in raw["mixed_advice"]
    assert "이름표를 화면에 달지 않는다" in raw["stage_labels"]


def test_e25_handout_needs_no_talk_situation():
    """리뷰 1차 I2 — 읽기용(handout)만이면 시간·장소·발표 방식은 선택, 질문 0개는 경고."""
    h = _edit(_full(), "- 쓰임새: briefing", "- 쓰임새: handout")
    for line in ("- 발표 방식: 발표자가 말하고, 끝난 뒤 배포본을 나눈다", "- 장소: 회의실 큰 화면",
                 "- 시간(분): 20"):
        h = _edit(h, line, line.split(":")[0] + ":")
    h = h.split("### 5. 질문과 답변")[0] + "### 5. 질문과 답변\n\n## 15. 판 기획" + h.split("## 15. 판 기획")[1]
    out = _run("V101", h)
    assert _deck_blocks("V101", h) == [], _deck_blocks("V101", h)
    assert any("예상 질문" in f.msg for f in _advisories(out))
    # 발표용이 하나라도 섞이면 시간·장소·발표 방식은 다시 필수
    mixed = _edit(h, "- 쓰임새: handout", "- 쓰임새: handout, lecture")
    assert len(_deck_blocks("V101", mixed)) == 3


def test_e25_qa_zero_warns_not_blocks_for_persuasive():
    """리뷰 1차 I2 — 설득 쓰임새도 질문 0개는 막지 않고 경고(노트 3절 「경고」)."""
    zero = _full().split("### 5. 질문과 답변")[0] + "### 5. 질문과 답변\n\n## 15. 판 기획" + \
        _full().split("## 15. 판 기획")[1]
    for gid in ("V101", "V102", "V103"):
        assert _deck_blocks(gid, zero) == [], gid
    assert any("질문" in f.msg for f in _advisories(_run("V102", zero)))


@pytest.mark.parametrize("head", ["어느 쪽을 고를 것인가", "왜 지금 정리해야 하나", "함께 시작합시다",
                                  "다음 달까지 승인해 주십시오", "이 순서로 하면 되지"])
def test_e25_question_request_headlines_no_warn(head):
    """리뷰 1차 M1 — 물음·요청 꼴 헤드라인은 결론형으로 본다."""
    text = _edit(_full(), "| 혼합 검색이 가장 균형이 좋다 |", f"| {head} |")
    assert not [f for f in _advisories(_run("V103", text)) if "결론형" in f.msg], head


# ── 기획 검토: 청중·디자이너 ──

def _out(tmp_path: Path, text: str | None = None) -> Path:
    out = tmp_path / "out"
    (out / "plan").mkdir(parents=True)
    (out / "plan" / "기획서.md").write_bytes((text if text is not None else _full()).encode("utf-8"))
    write_reviews(out)
    return out


def _approve(out: Path):
    md = out / "plan" / "기획서.md"
    return approve(out, typed=plan_sha256(md)[:8], quote="이 기획대로 진행해 주세요")


def test_e25_audience_review_required_for_deck(tmp_path):
    ok = _out(tmp_path / "ok")
    assert _approve(ok).revision == 1  # 다섯 칸을 채운 덱 기획은 승인된다
    missing = _out(tmp_path / "missing")
    (missing / "plan" / "reviews" / "청중.json").unlink()
    with pytest.raises(PlanApprovalError) as e:
        _approve(missing)
    assert e.value.reason == "reviews" and "청중" in str(e.value)
    against = _out(tmp_path / "against", _edit(_full(), "| 청중 | 통과 | 0 |", "| 청중 | 반대 | 0 |"))
    with pytest.raises(PlanApprovalError) as e2:
        _approve(against)
    assert e2.value.reason == "reviews" and "반대" in str(e2.value)
    assert not (against / "plan" / "approval.json").exists()
    assert any("청중" in f.msg and "반대" in f.msg
               for f in _blocks(_run("V101", _edit(_full(), "| 청중 | 통과 | 0 |", "| 청중 | 반대 | 0 |"))))


def test_e25_designer_review_required_for_deck(tmp_path):
    no_row = _out(tmp_path / "norow", _edit(_full(), "| 디자이너 | 통과 | 0 |\n", ""))
    with pytest.raises(PlanApprovalError) as e:
        _approve(no_row)
    assert e.value.reason == "reviews" and "디자이너" in str(e.value)
    against = _out(tmp_path / "against", _edit(_full(), "| 디자이너 | 통과 | 0 |", "| 디자이너 | 반대 | 0 |"))
    with pytest.raises(PlanApprovalError) as e2:
        _approve(against)
    assert e2.value.reason == "reviews" and "디자이너" in str(e2.value) and "반대" in str(e2.value)
    plan = _plan(_edit(_full(), "| 디자이너 | 통과 | 0 |", "| 디자이너 | 반대 | 0 |"))
    assert any("디자이너" in p and "반대" in p for p in _review_problems(plan))


# ── 책 기획·데모는 그대로 ──

def test_e25_book_only_plan_unaffected():
    text = _full().replace("- 종류: book+deck", "- 종류: book")
    text = text.replace("| pptx | general | 배포본 |\n", "").replace("| 청중 | 통과 | 0 |\n", "")
    text = text[:text.index("## 14. 덱 기획")] + text[text.index("## 15. 판 기획"):]
    plan = _plan(text)
    assert plan.deck is None
    for gid in ("V101", "V102", "V103"):
        out = _run(gid, text)
        assert _blocks(out) == [], (gid, _blocks(out))
        assert not [f for f in out.findings if "덱" in f.loc or "덱" in f.msg], gid
    # 게이트 표본(책 기획)도 그대로 통과·막음
    from techdoc_core.qc.engine import run_selftests

    assert run_selftests({g: REGISTRY[g] for g in ("V101", "V102", "V103")}) == []


def test_e25_demo_fixture_still_approved(tmp_path):
    out = tmp_path / "demo"
    shutil.copytree(DEMO, out)
    md = out / "plan" / "기획서.md"
    plan = _plan(md.read_bytes().decode("utf-8"))
    assert plan.deck is None and plan.kind == "book"
    assert completeness_blocking(out, plan) == []
    assert _review_problems(plan, out) == []
    stamp = json.loads((out / "plan" / "approval.json").read_text(encoding="utf-8"))
    assert stamp["plan_sha256"] == plan_sha256(md)
    # 파생 plan.json이 지금 파서 결과와 바이트까지 같다(모델 확장이 책 기획의 plan.json을 바꾸지 않음)
    assert (out / "plan" / "plan.json").read_bytes() == plan_json_bytes(plan)


# ── 지시문 ──

def test_e25_prompts_five_columns_and_backstage():
    prompts = PLUGIN / "prompts"
    interview = (prompts / "plan_interview.md").read_text(encoding="utf-8")
    draft = (prompts / "plan_draft.md").read_text(encoding="utf-8")
    review = (prompts / "plan_review.md").read_text(encoding="utf-8")
    for t in (interview, draft):
        for col in ("목적", "무엇을", "어떻게", "잘", "질문과 답변"):
            assert col in t, col
        assert "무대 뒤" in t and "발표자 노트" in t
        assert "usages.yaml" in t
    assert "칸마다" in interview  # 덱 절은 칸 단위로 묶어 묻는다
    assert "헤드라인 통독" in review and "반대" in review
    sec = review.split("### 디자이너", 1)[1].split("\n### ", 1)[0]
    assert "색의 뜻" in sec and "시선 순서" in sec
