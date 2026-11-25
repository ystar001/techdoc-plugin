"""F111 — 모든 등록 게이트의 지적이 (위치, 글) 고유인가 (v1.12-f11).

「위반 잔뜩」 표본: 게이트 자기검사 표본 그대로 + 같은 결손을 두 번 가진 표본(카드 본문·렌더 트리·
원고·참고문헌 md 글을 되풀이). 같은 (위치, 글)이 두 번 나오면 건수가 부푼다 — 게이트가 지적마다
다른 대상(순번·항목)을 글에 담아야 한다. 등록 데코레이터가 남은 되풀이에 「같은 자리 n번째」를 단다.
"""
import copy

import pytest

import techdoc_core.qc.gates  # noqa: F401
from techdoc_core.qc.model import TreeFile
from techdoc_core.qc.registry import REGISTRY, Finding, sample_model, unique_findings


def _twice(s):
    return s + "\n\n" + s if isinstance(s, str) and s.strip() else s


def _double_card(card: dict) -> None:
    for k in ("sections", "blocks"):
        v = card.get(k)
        items = v.values() if isinstance(v, dict) else (v if isinstance(v, list) else [])
        if isinstance(v, dict):
            for kk in list(v):
                if isinstance(v[kk], str):
                    v[kk] = _twice(v[kk])
        for s in items:
            if isinstance(s, dict):
                for f in ("body", "content", "narrative", "text"):
                    s[f] = _twice(s.get(f)) if f in s else s.get(f)
                    if s[f] is None:
                        del s[f]
    for f in ("section_overview", "scope_note"):
        if f in card:
            card[f] = _twice(card[f])


def _doubled(m):
    m2 = copy.deepcopy(m)
    m2.tree = [TreeFile(t.rel, _twice(t.text)) for t in m.tree]
    m2.draft = [TreeFile(t.rel, _twice(t.text)) for t in m.draft]
    m2.reference_md = [TreeFile(t.rel, _twice(t.text)) for t in m.reference_md]
    for c in m2.cards.values():
        if isinstance(c, dict):
            _double_card(c)
    return m2


def _dups(findings) -> list:
    seen, out = set(), []
    for f in findings:
        if (f.loc, f.msg) in seen:
            out.append((f.loc, f.msg))
        seen.add((f.loc, f.msg))
    return out


# 같은 자리에 같은 결손이 정당하게 되풀이될 수 있는 게이트(꼴이 같은 표 두 개·같은 캡션 결함 두 번 등) —
# 등록 단계가 순번을 단다. 이 밖의 게이트가 원 출력에서 같은 (위치, 글)을 내면 같은 결함을 두 번 센 것
# (V7처럼)이라 게이트가 고칠 일이다(f11 리뷰 1차)
REPEAT_OK = {"V2", "V15", "V17", "V18", "V22", "V23"}


@pytest.mark.parametrize("gid", sorted(REGISTRY))
def test_f111_all_gates_unique_loc_msg(gid):
    """F111: 자기검사 표본·같은 결손을 두 번 가진 표본에서 게이트 원 출력(`__wrapped__`)의 (loc, msg)가
    고유 — 허용 목록 밖 게이트의 중복은 같은 결함을 두 번 센 것. 등록된 함수의 출력은 늘 고유."""
    fn = REGISTRY[gid]
    raw = fn.__wrapped__
    bad = []
    for i, s in enumerate(fn.samples, 1):
        for tag, m in (("표본", s.model), ("두 번", _doubled(s.model))):
            d = _dups(raw(m).findings)
            if d and gid not in REPEAT_OK:
                bad.append(f"{gid} {tag} {i}: {d[:2]}")
            assert not _dups(fn(m).findings), f"{gid} {tag} {i} 등록 출력 중복"
    assert not bad, "\n".join(bad)


def test_f111_repeat_ok_gates_really_repeat():
    """허용 목록은 실제로 되풀이를 내는 게이트만 — 낡은 항목이 남지 않게."""
    hit = set()
    for gid in REPEAT_OK:
        fn = REGISTRY[gid]
        for s in fn.samples:
            if _dups(fn.__wrapped__(_doubled(s.model)).findings):
                hit.add(gid)
    assert hit == REPEAT_OK


def test_f111_v7_raw_output_unique_regression():
    """V7 같은 이미지 두 번 — 원 출력에서도 하나(데코레이터에 기대지 않음)."""
    body = "![가](a.png)\n\n![나](a.png)"
    out = REGISTRY["V7"].__wrapped__(sample_model(cards={"1.1": {"sections": {"s1": {"body": body}}}}))
    assert len(out.findings) == 1


def test_f111_renumbered_reported_in_row():
    """순번을 단 지적 수는 결과 행 `renumbered`와 보고 줄로 보인다(건수에는 듦)."""
    from pathlib import Path

    from techdoc_core.bundles.schema import GateSpec
    from techdoc_core.qc.config import Paths, ProjectConfig
    from techdoc_core.qc.engine import format_report, run_qc

    body = "| 가 | 나 |\n|---|---|\n| 1 | 2 |\n다음 문단이다."
    m = _doubled(sample_model(cards={"1.1": {"sections": {"s1": {"title": "t", "body": body}}}}))
    spec = GateSpec(id="V15", title="표 뒤 빈 줄", layer="본체", core=["품질"], level="경고",
                    inputs=["cards"])
    p = Path(".")
    rep = run_qc(m, {"V15": spec}, {"V15": REGISTRY["V15"]},
                 ProjectConfig(root=p, paths=Paths(p, p, p, p, p, p)))
    row = rep["results"][0]
    assert row["count"] == 2 and row["renumbered"] == 1 and "duplicates" not in row
    assert "[순번] V15 1건" in format_report(rep)


def test_f111_counts_kept_when_defect_repeats():
    """F111: 같은 결손이 두 번이면 지적도 두 번 — 건수는 줄지 않고 글이 다르다(원본 「결손 수만큼」)."""
    body = "| 가 | 나 |\n|---|---|\n| 1 | 2 |\n다음 문단이다."
    m = sample_model(cards={"1.1": {"sections": {"s1": {"title": "t", "body": body}}}})
    one = len(REGISTRY["V15"](m).findings)
    out = REGISTRY["V15"](_doubled(m)).findings
    assert one == 1 and len(out) == 2
    assert len({(f.loc, f.msg) for f in out}) == 2


def test_f111_unique_findings_helper():
    fs = [Finding("a", "m"), Finding("a", "m"), Finding("b", "m"), Finding("a", "m", "record")]
    out = unique_findings(fs)
    assert len(out) == 4 and len({(f.loc, f.msg) for f in out}) == 4
    assert out[0] == fs[0] and out[2] == fs[2]  # 첫 번째는 그대로
    assert "2번째" in out[1].msg and out[3].kind == "record"


# 엔진 [중복] 알림(안전망)은 test_qc_measured_findings.py의
# test_f111_engine_reports_duplicates_without_changing_count가 지킨다.


def test_f111_v7_same_image_twice_one_finding():
    """F111: 한 카드가 같은 이미지를 두 번 불러도 대장에 빠진 항목은 하나."""
    body = "![가](assets/images/a.png)\n\n![나](assets/images/a.png)\n\n![다](b.png)"
    out = REGISTRY["V7"](sample_model(cards={"1.1": {"sections": {"s1": {"body": body}}}}))
    assert [f.loc for f in out.findings] == ["1.1 이미지: a.png", "1.1 이미지: b.png"]
    assert out.targets_read == 3
