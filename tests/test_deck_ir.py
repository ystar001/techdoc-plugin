"""덱 설계 파일(spec)·덱 IR·책 IR에서 덱 뼈대 (v1.12-h1, 결정 E23-1).

- `spec.load_spec`: 원본 설계 파일 규칙 v2의 유형 14종 필드·용량 상한. 상한을 넘으면 경고(나누라는 뜻 —
  자르지 않는다), 알 수 없는 필드도 경고(조용히 무시하지 않음).
- `ir.build_deck_ir` → `<out>/render/deck/deck.json` (`techdoc-deck/1`) — 렌더러 둘과 qc 어댑터의 공통 입력.
- `outline.build_outline` / `scripts.deck_outline`: 책 IR → 결정적 덱 뼈대 `deck_outline.json`.
  진입점은 기획 게이트(`require_plan(out, "deck")`)를 먼저 본다.
"""
from __future__ import annotations

import hashlib
import json
import warnings
from pathlib import Path

import pytest
import yaml

from techdoc_core.render.ir import IRBook, IRChapter, IRFigure, IRPart, IRSection

PLUGIN = Path(__file__).resolve().parents[1]
PLAN_FIXTURE = PLUGIN / "tests" / "fixtures" / "plan" / "plan_full.md"


def _write(p: Path, data) -> Path:
    p.parent.mkdir(parents=True, exist_ok=True)
    text = data if isinstance(data, str) else yaml.safe_dump(data, allow_unicode=True, sort_keys=False)
    p.write_text(text, encoding="utf-8")
    return p


def _spec_file(tmp_path: Path, slides: list[dict], name: str = "spec.yaml", **top) -> Path:
    return _write(tmp_path / name, {**top, "slides": slides})


# ── 설계 파일 규칙 ──

def test_spec_schema_fields_and_limits(tmp_path):
    from techdoc_core.deck.spec import (
        LIMITS,
        SLIDE_TYPES,
        TYPE_FIELDS,
        DeckLimitWarning,
        DeckSpecError,
        load_spec,
    )

    assert set(SLIDE_TYPES) == {"COVER", "TOC", "DIV", *(f"T{i}" for i in range(1, 12))}
    assert len(SLIDE_TYPES) == 14 and set(TYPE_FIELDS) == set(SLIDE_TYPES)
    assert TYPE_FIELDS["DIV"] == {"no", "name", "sections"}
    assert TYPE_FIELDS["T10"] == {"messages", "sections"}
    assert TYPE_FIELDS["T1"] == {"lead", "bullets", "side"}
    assert TYPE_FIELDS["T7"] == {"timeline", "gantt", "note"}
    assert TYPE_FIELDS["T11"] == {"image", "lead"}
    # 원본 3절 표의 상한 그대로
    assert LIMITS["headline"] == 40
    assert LIMITS["T10"] == {"messages": 3, "title": 18, "body": 55}
    assert LIMITS["T1"] == {"bullets": 5, "bullet": 120, "bullet_side": 80}
    assert LIMITS["T2"] == {"bullets": 5, "bullet": 85}
    assert LIMITS["T3"] == {"cards_min": 2, "cards_max": 4, "value": 8, "desc": 45}
    assert LIMITS["T4"] == {"rows": 8, "cols": 5, "cell": 45}
    assert LIMITS["T6"] == {"rows": 6, "cols": 5, "cell": 32}
    assert LIMITS["T7"] == {"lanes": 5, "cell": 30, "gantt_rows": 12}
    assert LIMITS["T8"] == {"bullets": 4, "bullet": 80}
    assert LIMITS["T9"] == {"cards_min": 2, "cards_max": 4, "items": 4, "bullet": 45}

    ok = _spec_file(tmp_path, [
        {"id": "1-01", "type": "DIV", "no": 1, "name": "도입", "sections": [["제1절", "배경"]]},
        {"id": "1-02", "type": "T1", "crumb": "제1절 배경", "headline": "지금 검색은 문서 절반을 놓친다",
         "source": "제1장 1절", "bullets": ["**35%** 문서를 못 찾는다", "표현이 다르면 놓친다"]},
        {"id": "1-03", "type": "T4", "headline": "방식별 결과", "table": {
            "header": ["방식", "재현율"], "rows": [["키워드", "0.52"], ["혼합", "0.81"]]}},
    ], defaults={"chap": "제1장 도입"})
    with warnings.catch_warnings():
        warnings.simplefilter("error")  # 상한 안·알려진 필드만 → 경고 0
        specs = load_spec(ok)
    assert [s.id for s in specs] == ["1-01", "1-02", "1-03"]
    assert specs[1].chap == "제1장 도입" and specs[1].body["bullets"][0].startswith("**35%")
    assert specs[0].body == {"no": 1, "name": "도입", "sections": [["제1절", "배경"]]}

    over = _spec_file(tmp_path, [
        {"id": "2-01", "type": "T1", "headline": "가" * 41, "bullets": ["나" * 121] + ["다"] * 5},
        {"id": "2-02", "type": "T4", "headline": "표", "table": {
            "header": list("가나다라마바"), "rows": [["x"] * 6] * 9}},
        {"id": "2-03", "type": "T3", "headline": "카드", "cards": [["라벨", "123456789", "설명"]]},
        {"id": "2-04", "type": "T10", "headline": "요약", "messages": [
            {"title": "제" * 19, "body": "본" * 56, "ref": "3-03"}], "sections": []},
    ], name="over.yaml")
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        load_spec(over)
    msgs = [str(x.message) for x in w if issubclass(x.category, DeckLimitWarning)]
    joined = "\n".join(msgs)
    for frag in ("[2-01] 헤드라인", "[2-01] 글머리 6개", "[2-01] 글머리 김",
                 "[2-02] 표 9행", "[2-02] 표 6열", "[2-03] 카드 1개", "[2-03] 카드 값",
                 "[2-04] 메시지 1개", "[2-04] 메시지 제목", "[2-04] 메시지 본문"):
        assert frag in joined, (frag, joined)

    missing = _spec_file(tmp_path, [{"id": "3-01", "type": "T4", "headline": "표 없음"}], name="m.yaml")
    with pytest.raises(DeckSpecError, match="table"):
        load_spec(missing)
    bad_type = _spec_file(tmp_path, [{"id": "3-02", "type": "T99", "headline": "?"}], name="t.yaml")
    with pytest.raises(DeckSpecError, match="T99"):
        load_spec(bad_type)


def test_spec_unknown_field_warns(tmp_path):
    from techdoc_core.deck.spec import DeckSpecWarning, load_deck_config, load_spec

    f = _spec_file(tmp_path, [
        {"id": "1-01", "type": "T1", "headline": "제목", "bulets": ["오타"]},
        {"id": "1-02", "type": "T1", "headline": "제목", "table": {"header": ["a"], "rows": []}},
    ], extra_top=1)
    with pytest.warns(DeckSpecWarning) as rec:
        specs = load_spec(f)
    text = "\n".join(str(r.message) for r in rec)
    assert "[1-01]" in text and "bulets" in text
    assert "[1-02]" in text and "table" in text  # 다른 유형의 필드도 이 유형에서는 모르는 필드
    assert "extra_top" in text
    assert "bulets" not in specs[0].body  # 모르는 필드는 IR에 싣지 않는다

    cfg = _write(tmp_path / "deck.yaml", {"title": "제목", "version": 1.0, "colour": "x"})
    with pytest.warns(DeckSpecWarning, match="colour"):
        c = load_deck_config(cfg)
    assert c.version == "1.0" and c.theme == "light"


# ── 덱 IR ──

def _deck_project(tmp_path: Path) -> Path:
    src = tmp_path / "proj"
    _write(src / "md" / "01_C1.md", "# C1\n\n본문 35%.\n")
    _write(src / "md" / "02_C2.md", "# C2\n\n본문 1,200건.\n")
    _spec_file(src, [
        {"id": "0-01", "type": "COVER", "kicker": "KICKER", "title1": "표지"},
        {"id": "1-01", "type": "DIV", "no": 1, "name": "도입", "sections": [["제1절", "배경"]]},
        {"id": "1-02", "type": "T1", "crumb": "제1절", "headline": "지금 검색은 문서 절반을 놓친다",
         "source": "제1장", "bullets": ["가", "나"], "plan_msg": "M1",
         "notes": ["말할 수치", "기획 의도"], "takeaway": "정리가 먼저다"},
        {"id": "1-03", "type": "T1", "headline": "숨김 장", "bullets": ["다"], "hidden": True},
    ], name="spec_1.yaml", defaults={"chap": "제1장"})
    _write(src / "deck.yaml", {
        "title": "시험 덱", "version": "v1.0", "label": "검토용", "org": "기관 A",
        "theme": "classic", "specs": ["spec_1.yaml"],
        "sources": {"2": ["md/02_*.md"], "1": "md/01_C1.md"},
    })
    return src


def test_deck_ir_deterministic(tmp_path):
    from techdoc_core.deck.ir import DECK_SCHEMA, build_deck_ir, write_deck_ir
    from techdoc_core.deck.spec import load_deck_config, load_specs
    from techdoc_core.plan import trace

    src = _deck_project(tmp_path)

    def build(out: Path) -> bytes:
        cfg = load_deck_config(src / "deck.yaml")
        p = write_deck_ir(build_deck_ir(cfg, load_specs(cfg)), out)
        assert p == out / trace.DECK_IR
        return p.read_bytes()

    a, b = build(tmp_path / "o1"), build(tmp_path / "o2")
    assert hashlib.sha256(a).hexdigest() == hashlib.sha256(b).hexdigest()
    data = json.loads(a.decode("utf-8"))
    assert data["schema"] == DECK_SCHEMA == "techdoc-deck/1"
    assert (data["title"], data["version"], data["label"], data["org"]) == ("시험 덱", "v1.0", "검토용", "기관 A")
    assert data["theme"] == "green"  # 옛 이름 classic → green
    assert list(data["sources"]) == ["1", "2"]
    assert data["sources"] == {"1": ["md/01_C1.md"], "2": ["md/02_C2.md"]}
    assert data["source_hash"].startswith("sha256:")
    s = {x["id"]: x for x in data["slides"]}
    assert s["1-02"]["type"] == "T1" and s["1-02"]["chap"] == "제1장"
    assert s["1-02"]["plan_msg"] == "M1" and s["1-02"]["notes"] == "말할 수치\n기획 의도"
    assert s["1-02"]["body"] == {"bullets": ["가", "나"]}
    assert s["1-03"]["hidden"] is True and "plan_msg" not in s["1-03"]
    assert s["0-01"]["body"]["kicker"] == "KICKER"
    # V104가 읽는 경로·꼴과 맞다
    errors: list[str] = []
    slides = trace._load_deck(tmp_path / "o1", errors)
    assert errors == [] and [x.get("plan_msg") for x in slides].count("M1") == 1
    # 원고가 바뀌면 source_hash가 바뀐다
    (src / "md" / "01_C1.md").write_text("# C1\n\n본문 36%.\n", encoding="utf-8")
    c = json.loads(build(tmp_path / "o3").decode("utf-8"))
    assert c["source_hash"] != data["source_hash"]


def test_deck_ir_carries_deck_options_and_cover(tmp_path):
    """리뷰 1차 I1 — 덱 단위 설정(word_wrap·show_source·editable)과 표지가 IR에 실린다.
    슬라이드 word_wrap은 「슬라이드 > 설계 파일 options > 설정」 순으로 합쳐 모든 장에 값이 있다."""
    from techdoc_core.deck.ir import build_deck_ir
    from techdoc_core.deck.spec import load_deck_config, load_specs

    src = tmp_path / "p"
    _spec_file(src, [
        {"id": "a1", "type": "T1", "headline": "가", "bullets": ["x"]},
        {"id": "a2", "type": "T1", "headline": "나", "bullets": ["y"], "word_wrap": True},
    ], name="a.yaml", options={"word_wrap": False})
    _spec_file(src, [{"id": "b1", "type": "T1", "headline": "다", "bullets": ["z"]}], name="b.yaml")
    _write(src / "deck.yaml", {
        "title": "t", "word_wrap": True, "show_source": False, "editable": True,
        "cover": {"kicker": "K", "title1": "표지", "motif_labels": ["단계 1", "단계 2"]},
        "specs": ["a.yaml", "b.yaml"]})
    cfg = load_deck_config(src / "deck.yaml")
    d = build_deck_ir(cfg, load_specs(cfg)).to_dict()
    assert d["options"] == {"word_wrap": True, "show_source": False, "editable": True}
    assert d["cover"] == {"kicker": "K", "title1": "표지", "motif_labels": ["단계 1", "단계 2"]}
    ww = {s["id"]: s["word_wrap"] for s in d["slides"]}
    assert ww == {"a1": False, "a2": True, "b1": True}  # 파일 options > 설정, 슬라이드 > 파일


def test_deck_sources_glob_escape_missing_and_relative(tmp_path):
    """리뷰 1차 M1·M2 — 설정 폴더 이름의 글롭 문자는 이스케이프, 0건 글롭은 missing으로 남고,
    절대 경로는 설정 폴더 기준 상대 경로로 실린다(기계 경로가 deck.json에 들어가지 않게)."""
    from techdoc_core.deck.ir import build_deck_ir, resolve_sources
    from techdoc_core.deck.spec import load_deck_config

    src = tmp_path / "p[1]"
    _write(src / "md" / "01.md", "가")
    _write(src / "deck.yaml", {"title": "t", "sources": {
        "1": "md/0*.md", "2": "md/none_*.md", "3": str((src / "md" / "01.md").resolve())}})
    cfg = load_deck_config(src / "deck.yaml")
    s = resolve_sources(cfg)
    assert s == {"1": ["md/01.md"], "2": ["md/none_*.md"], "3": ["md/01.md"]}
    h1 = build_deck_ir(cfg, []).source_hash
    _write(src / "md" / "none_x.md", "나")  # 0건이던 글롭이 이제 맞음 → 해시가 바뀐다
    assert build_deck_ir(load_deck_config(src / "deck.yaml"), []).source_hash != h1


def test_deck_config_slide_types_accepted_no_unsupported_warning(tmp_path):
    """h6 리뷰 1차에서 slide_types를 지원하게 바뀜 — 옛 h1 M3 경고 시험 대체.

    `slide_types`는 정식 설정 필드이므로 「지원하지 않」 경고가 나오면 안 되고,
    읽은 설정에 모듈 목록이 그대로 실려야 한다.
    """
    from techdoc_core.deck.spec import DeckSpecWarning, load_deck_config

    _write(tmp_path / "deck.yaml", {"title": "t", "slide_types": ["my_types.py"]})
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        cfg = load_deck_config(tmp_path / "deck.yaml")
    unsupported = [w for w in caught
                   if issubclass(w.category, DeckSpecWarning) and "지원하지 않" in str(w.message)]
    assert unsupported == []
    assert cfg.slide_types == ["my_types.py"]


# ── 책 IR → 덱 뼈대 ──

C1_MD = """# 1장 검색의 한계

들어가는 말.

## 1.1 지금 검색

키워드 검색은 문서의 **35%**를 놓친다[REF-012]. 2024년 조사에서 1,200건 중 420건을 못 찾았다.

*표 1.1 방식별 재현율*

| 방식 | 재현율 |
|---|---|
| 키워드 | 0.52 |
| 혼합 | 0.81 |

## 1.2 원인

표현이 다르면 찾지 못한다. 35% 가운데 절반이 표현 차이다.

```python
x = 999
```
"""

C2_MD = """# 2장 혼합 검색

## 2.1 구조

```mermaid
flowchart LR
  a-->b
```

*그림 2.1 혼합 검색 흐름*

정확도는 0.81, 비용은 1.5배다.
"""


def _sections(cid: str, titles: list[str]) -> list[IRSection]:
    return [IRSection(f"{cid}.s{i}", t, t.replace(" ", "-").replace(".", "")) for i, t in
            enumerate(titles, 1)]


def _book(out: Path, ids=("C1", "C2")) -> IRBook:
    mds = {"C1": C1_MD, "C2": C2_MD, "C3": "# 3장\n\n## 3.1 정리\n\n정리 3단계.\n"}
    secs = {"C1": ["1.1 지금 검색", "1.2 원인"], "C2": ["2.1 구조"], "C3": ["3.1 정리"]}
    chs = [IRChapter(cid, f"{cid} 장", f"md/{i:02d}_{cid}.md", _sections(cid, secs[cid]), mds[cid])
           for i, cid in enumerate(ids, 1)]
    figs = [IRFigure("C2-fig1", "C2", "그림 2.1 혼합 검색 흐름", "mermaid", "flowchart LR")] \
        if "C2" in ids else []
    book = IRBook("시험 책", [IRPart("A", "본편", chs)], [], {}, figs, "sha256:abc")
    book.write(out)
    return book


def test_deck_outline_from_book_ir(tmp_path):
    from techdoc_core.deck.outline import ASSIGN_OPTIONS, OUTLINE_SCHEMA, build_outline

    out = tmp_path / "out"
    _book(out)
    o = build_outline(out)
    assert o["schema"] == OUTLINE_SCHEMA and o["title"] == "시험 책"
    assert o["ir_source_hash"] == "sha256:abc" and o["edition"] is None
    divs = o["divs"]
    assert [d["chapter_id"] for d in divs] == ["C1", "C2"] and all(d["level"] == "chapter" for d in divs)
    assert divs[0]["no"] == 1 and divs[0]["name"] == "C1 장"
    assert divs[0]["sections"] == [["C1.s1", "1.1 지금 검색"], ["C1.s2", "1.2 원인"]]
    body = o["body_candidates"]
    assert [(b["chapter_id"], b["section_id"]) for b in body] == [
        ("C1", "C1.s1"), ("C1", "C1.s2"), ("C2", "C2.s1")]
    assert body[0]["anchor"] == "11-지금-검색" and body[0]["chars"] > 0
    assert body[0]["tables"] == 1 and body[2]["figures"] == 1
    # 코드 펜스 속 글자는 세지 않는다
    assert body[1]["chars"] == len("표현이다르면찾지못한다.35%가운데절반이표현차이다.")
    (t,) = o["tables"]
    assert t["id"] == "C1-tab1" and t["chapter_id"] == "C1" and t["section_id"] == "C1.s1"
    assert t["caption"] == "표 1.1 방식별 재현율" and (t["rows"], t["cols"]) == (2, 2)
    assert t["assign"] == ""
    (f,) = o["figures"]
    assert (f["id"], f["chapter_id"], f["section_id"], f["kind"]) == ("C2-fig1", "C2", "C2.s1", "mermaid")
    assert f["assign"] == "" and ASSIGN_OPTIONS == ["본편 가공", "부록 원표", "원고 참조"]
    nums = {c: [n["text"] for n in v] for c, v in o["numbers"].items()}
    assert nums["C1"][:5] == ["35%", "2024년", "1,200건", "420건", "0.52"]
    assert "012" not in " ".join(nums["C1"]) and "999" not in nums["C1"]  # REF·코드 제외
    assert {"text": "35%", "count": 2} in o["numbers"]["C1"]
    assert "1.1" not in nums["C1"]  # 헤딩 번호는 수치가 아니다
    assert nums["C2"] == ["0.81", "1.5배"]  # 헤딩 번호·캡션 번호(그림 2.1)는 빼고 값만
    assert o["sources"] == {"C1": ["render/ir/md/01_C1.md"], "C2": ["render/ir/md/02_C2.md"]}
    assert o["plan_flow"] == []
    # 같은 입력 → 같은 바이트
    from techdoc_core.deck.outline import outline_bytes
    assert outline_bytes(o) == outline_bytes(build_outline(out))


def test_deck_outline_edition_uses_edition_md(tmp_path):
    from techdoc_core.deck.outline import build_outline

    out = tmp_path / "out"
    _book(out)
    _write(out / "editions" / "general" / "md" / "01_C1.md",
           "# 1장\n\n## 1.1 지금 검색\n\n쉬운 말 77%.\n\n## 1.2 원인\n\n표현.\n")
    o = build_outline(out, edition="general")
    assert o["edition"] == "general"
    assert o["sources"]["C1"] == ["editions/general/md/01_C1.md"]
    assert o["sources"]["C2"] == ["render/ir/md/02_C2.md"]  # 판 md가 없는 장은 원본 + 경고
    assert any("C2" in w for w in o["warnings"])
    assert [n["text"] for n in o["numbers"]["C1"]] == ["77%"]
    with pytest.raises(FileNotFoundError):
        build_outline(out, edition="summary")


# ── 기획 연동 ──

def _book_only_plan() -> str:
    text = PLAN_FIXTURE.read_bytes().decode("utf-8")
    text = text.replace("- 종류: book+deck", "- 종류: book")
    text = text.replace("| pptx | general | 배포본 |\n", "")
    text = text.replace("| 청중 | 통과 | 0 |\n", "")
    text = text[:text.index("## 14. 덱 기획")] + text[text.index("## 15. 판 기획"):]
    return text.replace("## 15. 판 기획", "## 14. 판 기획")


def test_r_plan_deck_outline_requires_deck_section(tmp_path, approved_plan, capsys):
    from scripts import deck_outline
    from techdoc_core.plan.gate import PLAN_REFUSED_EXIT

    out = approved_plan(tmp_path / "out", text=_book_only_plan())
    _book(out, ("C1", "C2", "C3"))
    rc = deck_outline.main(["--doc", str(out)])
    assert rc == PLAN_REFUSED_EXIT
    assert "덱 기획 절" in capsys.readouterr().err
    assert not (out / "render" / "deck" / "deck_outline.json").exists()


def test_r_plan_deck_outline_carries_plan_flow(tmp_path, approved_plan, capsys):
    from scripts import deck_outline

    out = approved_plan(tmp_path / "out")
    _book(out, ("C1", "C2", "C3"))
    assert deck_outline.main(["--doc", str(out)]) == 0
    assert "plan: approved rev" in capsys.readouterr().out
    o = json.loads((out / "render" / "deck" / "deck_outline.json").read_text(encoding="utf-8"))
    assert o["plan"].startswith("approved rev")
    assert o["plan_flow"][0] == {"headline": "지금 검색은 문서 절반을 놓친다", "message_id": "M1",
                                 "claim_id": "A1", "chapter_id": "C1"}
    assert [x["message_id"] for x in o["plan_flow"]] == ["M1", "M2", "M3", "M4"]
    assert [x["chapter_id"] for x in o["plan_flow"]] == ["C1", "C2", "C2", "C3"]
    first = (out / "render" / "deck" / "deck_outline.json").read_bytes()
    assert deck_outline.main(["--doc", str(out)]) == 0
    assert (out / "render" / "deck" / "deck_outline.json").read_bytes() == first
    # SlideSpec 선택 필드 plan_msg
    from techdoc_core.deck.spec import SlideSpec

    assert SlideSpec(id="1", type="T1", headline="h", plan_msg="M2").plan_msg == "M2"
    assert SlideSpec(id="1", type="T1", headline="h").plan_msg is None
