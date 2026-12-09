"""덱 qc 게이트 — V96 수치 대조 · V97 용량·넘침 · V98 기획 노출·디자인, V93·V94 덱 글 (v1.12-h4, E23-1·E25).

덱 출력 모델(`adapters_output.build_deck_model`)은 덱 IR(`<out>/render/deck/deck.json`)을 읽고, 수치 대조 원고는
TechDoc 덱이면 그 판의 책 IR md, 껍데기 사용이면 설정 `sources` 글롭이다. 숫자 정규화는 i4와 같은
`techdoc_core.textnum.normalize_number`.
"""
import json
from pathlib import Path

import techdoc_core.qc.gates  # noqa: F401 — 게이트 등록
from techdoc_core.bundles.loader import core_bundle_dir, load_gate_specs
from techdoc_core.qc.adapters import build_model
from techdoc_core.qc.config import load_config
from techdoc_core.qc.engine import run_qc, run_selftests
from techdoc_core.qc.registry import REGISTRY

EXEMPLARS = Path(__file__).parent / "fixtures" / "deck_exemplars"
# 괄호에 든 메시지 id 꼬리표는 공개 경계 낱말과 겹친다 — 글자 그대로 쓰지 않고 이어 붙인다
MSG_TAG = "(" + "M2)"


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _project(root: Path, extra: str = "", terms: str | None = None) -> Path:
    _write(root / "techdoc.project.yaml",
           "schema: techdoc-project/1\n" + ("terms: terms.yaml\n" if terms else "") + extra)
    if terms:
        _write(root / "terms.yaml", terms)
    _write(root / "output" / "cards" / "1.1_card.json",
           json.dumps({"sections": {"s1": {"title": "본문", "body": "측정을 적는다."}}},
                      ensure_ascii=False))
    return root


def _book(root: Path, chapters: dict[str, str]) -> None:
    ir = root / "output" / "render" / "ir"
    _write(ir / "book.json", json.dumps({
        "schema": "techdoc-ir/1", "title": "책", "refs_used": [], "front_matter": {}, "figures": [],
        "source_hash": "x",
        "parts": [{"id": "P1", "label": "본편", "chapters": [
            {"id": cid, "label": cid, "file": f"md/{cid}.md", "sections": []} for cid in chapters]}],
    }, ensure_ascii=False))
    for cid, md in chapters.items():
        _write(ir / "md" / f"{cid}.md", md)


def _slide(sid: str, stype: str = "T2", headline: str = "결론 한 줄", body: dict | None = None,
           **kw) -> dict:
    return {"id": sid, "type": stype, "crumb": "", "headline": headline, "source": "",
            "hidden": False, "word_wrap": False, "body": body if body is not None else {}, **kw}


def _deck(root: Path, slides: list[dict], **extra) -> Path:
    p = root / "output" / "render" / "deck" / "deck.json"
    data = {"schema": "techdoc-deck/1", "title": "덱", "version": "1", "label": "", "org": "",
            "theme": "light", "options": {}, "cover": {}, "slides": slides, "sources": {},
            "source_hash": "", **extra}
    _write(p, json.dumps(data, ensure_ascii=False, indent=2))
    return p


def _row(root: Path, gid: str) -> dict:
    cfg = load_config(root)
    model = build_model(root, cfg)
    specs = {gid: load_gate_specs([("core", core_bundle_dir())])[gid]}
    rep = run_qc(model, specs, {gid: REGISTRY[gid]}, cfg)
    return rep["results"][0]


# ── 숫자 정규화 (i4와 같은 함수) ──

def test_normalize_number_shared_forms():
    from techdoc_core.textnum import iter_numbers, normalize_number

    fw = "".join(chr(0xFF10 + int(c)) for c in "1187")  # 전각 1187
    assert normalize_number("1,187").value == normalize_number(fw).value == "1187"
    assert normalize_number("+3.50%") == ("3.5", "%", "3.5")
    assert normalize_number("1만").value == "10000" and normalize_number("1만").raw == "1"
    assert normalize_number("2.0").value == "2"
    assert [r for r, _t in iter_numbers("주 120시간, A12 모델, 2026-11-24")] == ["120", "2026", "11", "24"]


def test_textnum_hangul_prefix_tokens():
    """리뷰 1차 I1 — 한글 바로 뒤 숫자(「약30%」·「총3,000명」·「연12회」)도 토큰. 라틴 글자에 붙은 번호(A12·v1.12)는 아님."""
    from techdoc_core.textnum import iter_numbers

    toks = list(iter_numbers("약30% 총3,000명 연12회 A12 v1.12 x2.5"))
    assert [r for r, _t in toks] == ["30", "3,000", "12"]
    assert [t.value for _r, t in toks] == ["30", "3000", "12"]
    assert toks[0][1].unit == "%"


def test_textnum_dotted_sequence_components():
    """리뷰 1차 I1 — 마침표로 셋 이상 이은 숫자 열(날짜 2026.11.24·절 번호 4.5.6)은 성분마다 토큰, 마침표 하나는 소수."""
    from techdoc_core.textnum import iter_numbers

    assert [r for r, _t in iter_numbers("2026.11.24 기준")] == ["2026", "11", "24"]
    assert [r for r, _t in iter_numbers("기준일 2026.11.24.")] == ["2026", "11", "24"]
    assert [r for r, _t in iter_numbers("1.5배와 3.14")] == ["1.5", "3.14"]


def test_v96_hangul_prefixed_and_dotted_date(tmp_path):
    """리뷰 1차 I1 — 원고 「약30%」·「총3,000명」·「2026.11.24」와 장 글 「약30%」·「3,000명」·「11월 24일」이 맞는다."""
    root = _project(tmp_path)
    _book(root, {"C1": "# C1\n\n빈 예약이 약30% 줄었다. 총3,000명, 연12회. 2026.11.24 기준.\n"})
    _deck(root, [
        _slide("ok", headline="약30%가 줄었다", body={"bullets": ["3,000명이 연12회", "11월 24일 기준"]}),
        _slide("bad", headline="약40%가 줄었다"),
    ])
    row = _row(root, "V96")
    assert [(i["loc"], "40" in i["msg"]) for i in row["items"]] == [("덱:bad", True)], row["items"]


# ── V96 덱 수치 대조 ──

def test_v96_number_not_in_source_flagged(tmp_path):
    root = _project(tmp_path)
    _book(root, {"C1": "# C1\n\n빈 예약은 31%에서 9%로 줄었다. 주 120시간, 1187건.\n"})
    fw120 = "".join(chr(0xFF10 + int(c)) for c in "120")
    _deck(root, [
        _slide("s1", headline="빈 예약 31%가 12%로", body={"bullets": ["주 120시간", "1,187건 처리"]}),
        _slide("s2", headline=f"주 {fw120}시간 · 1,187건"),  # 전각·쉼표 꼴도 같은 값
    ])
    row = _row(root, "V96")
    assert (row["verdict"], row["level"]) == ("fail", "경고"), row
    assert [i["loc"] for i in row["items"]] == ["덱:s1"], row["items"]
    msg = row["items"][0]["msg"]
    assert "12" in msg and "1,187" not in msg and "120" not in msg.replace("12,", "")


def test_v96_skip_keys_and_notes_respected(tmp_path):
    root = _project(tmp_path)
    _book(root, {"C1": "# C1\n\n본문에는 숫자가 2026 하나뿐이다.\n"})
    _deck(root, [
        _slide("9-05", stype="T8", headline="2026년에 바뀐다",
               body={"chart": {"kind": "column", "categories": ["가", "나"], "series": [["값", [2026, 2026]]],
                               "highlight": 77, "axis": [0, 3000], "fmt": "#,##0"}},
               notes="원고에 없는 777과 9-05 같은 장 번호", mark=55, refs="원고 4.5.6"),
        _slide("t-1", stype="T4", headline="표 장은 다른 검사가 본다",
               body={"table": {"header": ["가", "나"], "rows": [["555", "666"]], "widths": [33, 67]}}),
    ], numcheck_skip_types=["T4"])
    row = _row(root, "V96")
    assert row["verdict"] == "pass", row["items"]
    assert row["targets_read"] == 1  # 대조한 장 — 뺀 유형(T4)은 세지 않음


def test_v96_uses_ir_md_sources_for_techdoc_deck(tmp_path):
    """TechDoc 덱의 원고는 그 판의 책 IR md — 덱 IR `sources`(설정 원고 글롭)가 아니다."""
    root = _project(tmp_path)
    _book(root, {"C1": "# C1\n\n2026년 계획.\n"})
    _write(root / "output" / "elsewhere.md", "다른 글의 4242건\n")
    slides = [_slide("a", headline="2026년 계획"), _slide("b", headline="4242건을 본다")]
    _deck(root, slides, sources={"x": ["../../elsewhere.md"]})
    row = _row(root, "V96")
    assert [i["loc"] for i in row["items"]] == ["덱:b"], row["items"]
    # 판 덱 — 그 판의 md(editions/<판>/md/<같은 이름>)에서 찾는다
    _write(root / "output" / "editions" / "general" / "md" / "C1.md", "# C1\n\n3131건만 남았다.\n")
    _deck(root, [_slide("a", headline="2026년 계획"), _slide("c", headline="3131건")], edition="general")
    row = _row(root, "V96")
    assert [i["loc"] for i in row["items"]] == ["덱:a"], row["items"]


def test_v96_shell_config_sources_glob(tmp_path):
    """껍데기 사용(TechDoc 밖) — 설정 deck.yaml의 sources 글롭과 numcheck_skip_types."""
    from techdoc_core.deck.checks import check_numbers
    from techdoc_core.qc.adapters_output import build_deck_model

    deck = tmp_path / "decks"
    _write(deck / "md" / "01.md", "값은 345이다.\n")
    _write(deck / "deck.yaml", "title: t\nspecs: [s.yaml]\nsources: {a: 'md/*.md'}\n"
                               "numcheck_skip_types: [T4]\n")
    _write(deck / "s.yaml", "slides:\n  - {id: x1, type: T1, headline: 345와 678, bullets: [가]}\n")
    om = build_deck_model(deck / "render", config=deck / "deck.yaml")
    d = om.deck
    assert d is not None and d.source_kind == "sources" and d.skip_types == ("T4",)
    miss = check_numbers(d.slides, d.source_text, d.skip_types)
    assert [(m.slide_id, m.numbers) for m in miss] == [("x1", ("678",))]


# ── V97 덱 용량·넘침 ──

def test_v97_capacity_warns_not_truncates(tmp_path):
    root = _project(tmp_path)
    _book(root, {"C1": "# C1\n\n글\n"})
    bullets = [f"글머리 {c}" for c in "가나다라마바사"]
    p = _deck(root, [_slide("s1", body={"bullets": bullets})])
    before = p.read_bytes()
    row = _row(root, "V97")
    assert (row["verdict"], row["level"]) == ("fail", "경고"), row  # 용량만 — 알림이라 경고로 낮춤
    assert len(row["items"]) == 1 and "7개 > 5개" in row["items"][0]["msg"]
    assert "나누" in row["items"][0]["msg"] and "자르지" in row["items"][0]["msg"]
    assert p.read_bytes() == before  # 덱을 고치지 않는다
    assert json.loads(before)["slides"][0]["body"]["bullets"] == bullets


def test_v97_user_type_slide_not_capacity_failure(tmp_path):
    """사용자 장 유형(slide_types, v1.12-h6) 장은 모양·상한을 그 모듈이 정한다 — V97이 「용량 검사 못 함」으로 잡지
    않는다. 웹 실측 넘침이 없으면(PPTX 전용 장 표지) 통과."""
    root = _project(tmp_path)
    _book(root, {"C1": "# C1\n\n글\n"})
    user = {"id": "u1", "type": "BANNER", "crumb": "", "headline": "", "source": "", "hidden": False,
            "word_wrap": False, "user_type": {"module": "my_types", "spec_dir": "."},
            "body": {"title": "가", "lines": ["나", "다"]}}
    _deck(root, [_slide("s1", body={"bullets": ["가"]}), user])
    row = _row(root, "V97")
    assert not [i for i in row["items"] if "u1" in i["loc"]], row


def test_v97_measured_overflow_blocks(tmp_path):
    from techdoc_core.deck.checks import (
        ir_digest,
        items_from_build,
        items_from_web,
        write_overflow_report,
    )

    root = _project(tmp_path)
    _book(root, {"C1": "# C1\n\n글\n"})
    p = _deck(root, [_slide("s1", body={"bullets": ["가"]}), _slide("s2", body={"bullets": ["나"]})])
    deck_dir = p.parent
    web = items_from_web([{"n": 1, "id": "s1", "type": "T2", "hidden": False, "overflow": True,
                           "parts": [{"part": "body", "scroll": 900, "client": 600}]},
                          {"n": 2, "id": "s2", "type": "T2", "hidden": False, "overflow": False,
                           "parts": []}])
    write_overflow_report(deck_dir, "web", web, digest=ir_digest(p))
    row = _row(root, "V97")
    assert (row["verdict"], row["level"]) == ("fail", "막음"), row
    assert [i["loc"] for i in row["items"]] == ["덱:s1"]
    assert "웹 실측" in row["items"][0]["msg"] and "body 900>600px" in row["items"][0]["msg"]
    # 생성기 넘침 예측도 막음, 낡은 측정(덱 IR 지문 다름)은 알림
    write_overflow_report(deck_dir, "pred", items_from_build(
        [{"slide_id": "s2", "kind": "overflow_pred", "msg": "헤드라인 두 줄 [s2] 나"},
         {"slide_id": "s2", "kind": "capacity", "msg": "용량"}]), digest=ir_digest(p))
    write_overflow_report(deck_dir, "pptx", [{"slide_id": "s1", "msg": "넘침 7.2in"}], digest="sha256:old")
    row = _row(root, "V97")
    assert row["level"] == "막음"
    kinds = {(i["loc"], i.get("kind", "")) for i in row["items"]}
    assert ("덱:s2", "") in kinds and ("덱:s1", "") in kinds
    stale = [i for i in row["items"] if "낡" in i["msg"]]
    assert stale and all(i.get("kind") == "advisory" for i in stale)


def test_deck_absent_is_no_target(tmp_path):
    root = _project(tmp_path)
    for gid in ("V96", "V97", "V98"):
        assert _row(root, gid)["verdict"] == "no-target", gid


# ── V93·V94 덱 글 직접 (extra_texts 없이) ──

TERMS = ("schema: techdoc-terms/1\nterms:\n"
         "  - {term: 절, meaning: 장 아래 번호 단위, rejected: [섹션]}\n")


def test_v93_v94_read_deck_text(tmp_path):
    root = _project(tmp_path, terms=TERMS)
    _book(root, {"C1": "# C1\n\n글\n"})
    _deck(root, [_slide("s1", headline="섹션마다 물을 필요로 한다",
                        notes="섹션 — 노트는 화면 글이 아니다", body={"bullets": ["가"]})])
    v93 = _row(root, "V93")
    assert [i["loc"] for i in v93["items"]] == ["덱:s1:headline"], v93["items"]
    v94 = _row(root, "V94")
    hits = [i for i in v94["items"] if i["loc"] == "덱:s1:headline"]
    assert hits and any("TR-08" in i["msg"] for i in hits), v94["items"]
    assert not any("notes" in i["loc"] for i in v94["items"] + v93["items"])


def test_v95_reads_deck_text(tmp_path):
    """V95 덱 층 — 시각이 있는 장의 설명(리드·글머리·시사점)이 배치 나열뿐이면 지적, 해석 문장이 있으면 통과."""
    root = _project(tmp_path)
    _book(root, {"C1": "# C1\n\n글\n"})
    vis = {"visuals": [{"kind": "bars", "items": [["가", 1]]}]}
    _deck(root, [
        _slide("s1", body={**vis, "bullets": ["왼쪽에는 기존, 오른쪽에는 제안이 있다."]}),
        _slide("s2", body={**vis, "bullets": ["왼쪽에는 기존이 있다.", "따라서 제안이 빈방을 줄인다."]}),
        _slide("s3", body={"bullets": ["왼쪽에는 기존이 있다."]}),  # 시각 없는 장은 보지 않음
    ])
    row = _row(root, "V95")
    assert [i["loc"] for i in row["items"]] == ["덱:s1"], row["items"]
    assert row["targets_read"] == 2


# ── PowerPoint 렌더 실측 — COM 없으면 「건너뜀」 보고 ──

def test_render_check_skips_without_powerpoint(tmp_path, monkeypatch, capsys):
    from scripts import deck_render_check as rc
    from techdoc_core.deck.checks import read_overflow_report

    def no_com():
        raise ImportError("pywin32 없음")

    monkeypatch.setattr(rc, "_load_com", no_com)
    pptx = tmp_path / "a.pptx"
    pptx.write_bytes(b"PK")
    res = rc.render_check(pptx)
    assert res.status == "건너뜀" and res.items == [] and "pywin32" in res.reason
    code = rc.main([str(pptx), "--report-dir", str(tmp_path / "deck")])
    out = capsys.readouterr().out
    assert code == 0 and "건너뜀" in out
    rep = read_overflow_report(tmp_path / "deck")
    assert rep["sources"]["pptx"]["status"] == "건너뜀" and rep["sources"]["pptx"]["items"] == []


def test_render_check_only_kills_new_pids(monkeypatch):
    """원본 안전 동작 — Quit 뒤에도 남은 프로세스 중 실행 전에 없던 PID만 끈다."""
    from scripts import deck_render_check as rc

    killed = []
    seq = iter([{10, 20, 30}] * 12)
    monkeypatch.setattr(rc, "ppt_pids", lambda: next(seq))
    monkeypatch.setattr(rc, "_sleep", lambda s: None)
    monkeypatch.setattr(rc, "_kill", killed.append)
    rc.cleanup_new_pids(before={10, 20})
    assert killed == [30]


# ── 게이트 명세 ──

def test_deck_gate_numbering_unique():
    import yaml

    raw = yaml.safe_load((core_bundle_dir() / "gates.yaml").read_text(encoding="utf-8"))
    ids = [g["id"] for g in (raw["gates"] if isinstance(raw, dict) else raw)]
    assert len(ids) == len(set(ids))
    specs = load_gate_specs([("core", core_bundle_dir())])
    assert len(specs) == 113  # v1.14 T5: PLG-edit · v1.12-h4: V96·V97·V98 · v1.13 k11: PLG-brief · k9: V107·V108 · T4: V109·V110
    levels = {g: (specs[g].layer, specs[g].level) for g in ("V96", "V97", "V98")}
    assert levels == {"V96": ("본체", "경고"), "V97": ("본체", "막음"), "V98": ("본체", "경고")}
    assert all("output" in specs[g].inputs for g in ("V96", "V97", "V98"))
    assert run_selftests({g: REGISTRY[g] for g in ("V96", "V97", "V98")}) == []


# ── V98 기획 노출·디자인 기계 검사 (E25) ──

def test_e25_v98_plan_words_on_slide_warn(tmp_path):
    root = _project(tmp_path)
    _book(root, {"C1": "# C1\n\n글\n"})
    _deck(root, [
        _slide("s1", headline="본 발표의 목적은 도입 결정이다", body={"bullets": ["비용이 든다 " + MSG_TAG]}),
        {"id": "d1", "type": "DIV", "crumb": "", "headline": "", "source": "", "hidden": False,
         "word_wrap": False, "body": {"no": 1, "name": "결과", "sections": [["1", "새는 곳 찾기"]]}},
        _slide("s2", headline="이 장은 비용 구조를 다룬다", body={"bullets": ["가"]}),
        _slide("s3", headline="결과가 달라졌다", body={"table": {"header": ["방법", "결과"], "rows": [["가", "나"]]}},
               stype="T4"),
    ])
    row = _row(root, "V98")
    assert (row["verdict"], row["level"]) == ("fail", "경고"), row
    locs = [i["loc"] for i in row["items"]]
    assert "덱:s1:headline" in locs and "덱:s1:body" in locs and "덱:d1:DIV.name" in locs
    assert "덱:s2:headline" in locs  # 자기 선언(F114 꼴)
    assert not any(loc.startswith("덱:s3") for loc in locs)  # 내용 낱말·표 머리는 잡지 않음
    assert all("내용으로 바꿔" in i["msg"] for i in row["items"])


def test_e25_v98_notes_excluded(tmp_path):
    root = _project(tmp_path)
    _book(root, {"C1": "# C1\n\n글\n"})
    _deck(root, [_slide("s1", headline="빈 회의실이 돌아온다", body={"bullets": ["가"]},
                        notes="핵심 메시지 M2 — 본 발표는 도입 결정을 청한다. 이 장은 결론이다 " + MSG_TAG,
                        plan_msg="M2")])
    row = _row(root, "V98")
    assert row["verdict"] == "pass", row["items"]


def test_e25_v98_multi_emphasis_warns(tmp_path):
    root = _project(tmp_path)
    _book(root, {"C1": "# C1\n\n글\n"})
    chart = {"kind": "column", "categories": ["가", "나", "다"], "series": [["값", [1, 2, 3]]]}
    _deck(root, [
        _slide("s1", stype="T8", body={"chart": {**chart, "highlight": [0, 1]}}),
        _slide("s2", stype="T8", body={"chart": {**chart, "highlight": 0}}),
        _slide("s3", stype="T3", body={"cards": [["지금", "31%", "설명", "grey"], ["뒤", "9%", "설명", "green"]]}),
    ])
    row = _row(root, "V98")
    assert [i["loc"] for i in row["items"]] == ["덱:s1"], row["items"]
    assert "강조 2곳" in row["items"][0]["msg"]


def test_e25_v98_exemplars_clean():
    """본보기 덱 4종(사용자 승인 전 표본)은 V98 지적 0 — 사전·강조 셈·밀도 안내의 거짓 양성 확인."""
    import warnings

    from techdoc_core.deck.ir import _slide as ir_slide
    from techdoc_core.deck.spec import load_deck_config, load_specs
    from techdoc_core.plan import parse_plan_md
    from techdoc_core.qc.gates.deck import v98_issues

    for d in sorted(p for p in EXEMPLARS.iterdir() if p.is_dir()):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            cfg = load_deck_config(d / "deck.yaml")
            slides = [ir_slide(s, cfg.word_wrap) for s in load_specs(cfg)]
            plan = parse_plan_md((d / "기획서.md").read_bytes().decode("utf-8"))
        usage = list(plan.deck.how.usage) if plan.deck else []
        assert usage, d.name
        assert v98_issues(slides, usage=usage) == [], d.name


# ── 리뷰 1차 ──

def test_v98_emphasis_counts_only_emphasis_slots():
    """M1 — 강조 자리는 highlight·tone 칸뿐. 범주 색(KPI 3색·단계별 색·서로 다른 색의 카드 묶음)과 표 칸 글 「risk」는
    강조가 아니다. 회색 사이에 칠한 칸·같은 색 여러 칸·highlight 여러 칸은 강조다."""
    from techdoc_core.deck.checks import emphasis_count

    def sl(body: dict) -> dict:
        return {"id": "x", "type": "T2", "headline": "결론", "body": body}

    kpis = {"kind": "kpis", "items": [["가", "1", "설명", "green"], ["나", "2", "설명", "blue"],
                                      ["다", "3", "설명", "amber"]]}
    assert emphasis_count(sl({"visuals": [kpis]})) == 0
    steps = {"kind": "flow", "steps": [["모으기", "글", "green"], ["나누기", "글", "blue"], ["쓰기", "글", "amber"]]}
    assert emphasis_count(sl({"diagram": steps})) == 0
    table = {"header": ["구분", "등급"], "rows": [["가", "risk"], ["나", "info"], ["다", "green"]]}
    assert emphasis_count(sl({"table": table})) == 0
    t9 = [{"title": "지금", "tone": "red", "bullets": ["가"]}, {"title": "뒤", "tone": "green", "bullets": ["나"]}]
    assert emphasis_count(sl({"cards": t9})) == 0  # 대비 장의 두 범주 색
    # 진짜 강조
    assert emphasis_count(sl({"cards": [["지금", "31%", "설명", "grey"], ["뒤", "9%", "설명", "green"]]})) == 1
    assert emphasis_count(sl({"cards": [["가", "1", "설명", "grey"], ["나", "2", "설명", "green"],
                                         ["다", "3", "설명", "green"]]})) == 2
    assert emphasis_count(sl({"chart": {"kind": "column", "categories": ["가", "나"], "highlight": [0, 1]}})) == 2
    assert emphasis_count(sl({"bullets": ["**하나**와 **둘**"]})) == 2
    assert emphasis_count(sl({"side": {"kind": "boxes", "tone": "green", "items": []}})) == 1


def test_build_deck_model_errors_once(tmp_path):
    """M2 — 읽기 오류는 errors에 한 번씩만."""
    from techdoc_core.qc.adapters_output import build_deck_model

    out = tmp_path / "out"
    deck_dir = out / "render" / "deck"
    _write(deck_dir / "deck.json", json.dumps({"slides": [], "sources": {"a": ["없는.md", "또없음/*.md"]}}))
    errors: list[str] = []
    om = build_deck_model(deck_dir, out_dir=out, errors=errors)
    assert om.deck is not None
    assert len(errors) == len(set(errors)) == 2, errors
    assert list(om.deck.errors) == errors


def test_deck_sources_base_recorded_in_ir(tmp_path):
    """M3 — 덱 IR이 설정 폴더 기준(`sources_base`, 덱 IR 폴더에서 본 상대 경로)을 실어 qc가 같은 기준으로 원고를 푼다.
    sources가 없는 IR은 바이트가 그대로(선택 칸)."""
    from techdoc_core.deck.ir import build_deck_ir, deck_ir_bytes, write_deck_ir
    from techdoc_core.deck.spec import load_deck_config, load_specs
    from techdoc_core.qc.adapters_output import build_deck_model

    src = tmp_path / "proj" / "decks"
    _write(src / "md" / "01.md", "값은 345이다.\n")
    _write(src / "deck.yaml", "title: t\nspecs: [s.yaml]\nsources: {a: 'md/*.md'}\n")
    _write(src / "s.yaml", "slides:\n  - {id: x1, type: T1, headline: 345와 678, bullets: [가]}\n")
    cfg = load_deck_config(src / "deck.yaml")
    out = tmp_path / "out"  # 설정 폴더와 다른 곳에 출력 — 책 IR 없음
    p = write_deck_ir(build_deck_ir(cfg, load_specs(cfg)), out)
    data = json.loads(p.read_bytes())
    assert data["sources_base"] == "../../../proj/decks"
    d = build_deck_model(p.parent, out_dir=out).deck
    assert d.source_files and "값은 345" in d.source_text
    from techdoc_core.deck.checks import check_numbers

    assert [m.numbers for m in check_numbers(d.slides, d.source_text)] == [("678",)]
    # sources가 없으면 칸을 싣지 않는다(기존 IR 바이트 불변)
    _write(src / "deck2.yaml", "title: t\nspecs: [s.yaml]\n")
    cfg2 = load_deck_config(src / "deck2.yaml")
    ir2 = build_deck_ir(cfg2, load_specs(cfg2))
    before = deck_ir_bytes(ir2)
    p2 = write_deck_ir(ir2, tmp_path / "out2")
    assert p2.read_bytes() == before and b"sources_base" not in before


def test_edition_md_matched_by_full_relative_path(tmp_path):
    """M4 — 판 md는 IR 장 파일의 상대 경로 전체로 찾는다(하위 폴더의 같은 이름 파일이 섞이지 않게)."""
    from techdoc_core.qc.adapters_output import build_deck_model

    out = tmp_path / "output"
    ir = out / "render" / "ir"
    _write(ir / "book.json", json.dumps({"schema": "techdoc-ir/1", "parts": [{"id": "P1", "label": "본편", "chapters": [
        {"id": "A", "label": "A", "file": "md/a/C1.md", "sections": []},
        {"id": "B", "label": "B", "file": "md/b/C1.md", "sections": []}]}]}))
    _write(ir / "md" / "a" / "C1.md", "원본 A 1111\n")
    _write(ir / "md" / "b" / "C1.md", "원본 B 2222\n")
    _write(out / "editions" / "general" / "md" / "a" / "C1.md", "판 A 3333\n")
    _deck(tmp_path, [_slide("s")], edition="general")
    d = build_deck_model(out / "render" / "deck", out_dir=out).deck
    assert "3333" in d.source_text and "2222" in d.source_text
    assert "1111" not in d.source_text
    assert d.source_files == ("editions/general/md/a/C1.md", "render/ir/md/b/C1.md")
