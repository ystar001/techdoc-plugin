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


@pytest.mark.parametrize("gid", sorted(REGISTRY))
def test_f111_all_gates_unique_loc_msg(gid):
    """F111: 자기검사 표본·같은 결손을 두 번 가진 표본에서 지적 (loc, msg)가 고유."""
    fn = REGISTRY[gid]
    bad = []
    for i, s in enumerate(fn.samples, 1):
        for tag, m in (("표본", s.model), ("두 번", _doubled(s.model))):
            out = fn(m)
            d = _dups(out.findings)
            if d:
                bad.append(f"{gid} {tag} {i}: {d[:2]}")
    assert not bad, "\n".join(bad)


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
