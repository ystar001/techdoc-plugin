"""중간 표현 IR (D5.1·G13) — 카드·md 두 경로가 같은 book.json·md·그림 목록을 낸다.

- 결정성: 같은 입력 → 같은 폴더 해시 (시각·dict 순서·rglob 순서 의존 없음)
- 정렬: routing config 순서 → 자연 정렬(2 < 10, 로마 숫자 값) — F83③ 전제
- 원고 표기 `[REF-xxx]`는 IR md에 그대로 (인용 변환은 렌더 단계 c1)
- 기존 `--tree` 출력은 바이트 그대로
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

import pytest

from techdoc_core.render import IR_SCHEMA, build_ir_from_cards, build_ir_from_md, load_ir
from techdoc_core.render.ir import natural_key

MERMAID_BODY = "흐름은 다음과 같다.\n\n```mermaid\ngraph TD; A-->B\n```\n\n*그림 1. 처리 흐름*"


def _card(d: Path, cid: str, title: str, body: str = "본문.", **extra) -> Path:
    data = {"card_id": cid, "title": title,
            "sections": {"sec1": {"title": "정의", "body": body},
                         "sec2": {"title": "원리", "body": "원리 설명[REF-003]."}}}
    data.update(extra)
    p = d / f"{cid}_card.json"
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return p


@pytest.fixture
def cards(tmp_path: Path) -> Path:
    d = tmp_path / "cards"
    d.mkdir()
    _card(d, "1.1", "관개 개요", "관개 시스템은 물을 아낀다[REF-012](16.5절). "
          "범위는 REF-205~208에 정리했다.", references_used=["REF-012"])
    _card(d, "1.2", "토양 센서")
    _card(d, "1.10", "열 번째 절")
    _card(d, "2.1", "제어 흐름", MERMAID_BODY)
    _card(d, "10.1", "열 번째 장")
    _card(d, "1.4.L1", "컴퓨팅 — 분할 1/2", "앞쪽.")
    _card(d, "1.4.L2", "컴퓨팅 — 분할 2/2", "뒤쪽.")
    _card(d, "A-1", "별첨 가")
    _card(d, "B-2", "별첨 나")
    return d


def _folder_hash(root: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(root.rglob("*"), key=lambda x: x.relative_to(root).as_posix()):
        if p.is_file():
            h.update(p.relative_to(root).as_posix().encode("utf-8") + b"\0")
            h.update(p.read_bytes() + b"\0")
    return h.hexdigest()


def _book(out: Path) -> dict:
    return json.loads((out / "render" / "ir" / "book.json").read_text(encoding="utf-8"))


def _chapter_ids(book: dict) -> list[str]:
    return [c["id"] for p in book["parts"] for c in p["chapters"]]


# ── 결정성 (G13) ─────────────────────────────────────────────────
def test_ir_deterministic(cards: Path, tmp_path: Path):
    a, b = tmp_path / "a", tmp_path / "b"
    build_ir_from_cards(cards, a)
    build_ir_from_cards(cards, b)
    ha = _folder_hash(a / "render" / "ir")
    assert ha == _folder_hash(b / "render" / "ir")
    # 같은 폴더에 다시 지어도 같고, 묵은 파일이 남지 않는다
    (a / "render" / "ir" / "md" / "99_stale.md").write_text("x", encoding="utf-8")
    build_ir_from_cards(cards, a)
    assert _folder_hash(a / "render" / "ir") == ha
    raw = (a / "render" / "ir" / "book.json").read_bytes()
    assert b"\r\n" not in raw
    for md in (a / "render" / "ir" / "md").iterdir():
        assert b"\r\n" not in md.read_bytes()


def test_ir_book_schema_and_layout(cards: Path, tmp_path: Path):
    out = tmp_path / "out"
    book = build_ir_from_cards(cards, out)
    data = _book(out)
    assert data["schema"] == IR_SCHEMA == "techdoc-ir/1"
    assert set(data) == {"schema", "title", "parts", "refs_used", "front_matter",
                         "figures", "source_hash"}
    assert data["source_hash"].startswith("sha256:")
    assert [p["id"] for p in data["parts"]] == ["body", "appendix"]
    first = data["parts"][0]["chapters"][0]
    assert set(first) == {"id", "label", "file", "sections"}
    assert first["file"] == "md/01_1.1.md"
    assert (out / "render" / "ir" / first["file"]).is_file()
    assert set(first["sections"][0]) == {"id", "title", "anchor"}
    # 분할 카드는 부모 한 장으로
    assert "1.4" in _chapter_ids(data) and "1.4.L1" not in _chapter_ids(data)
    assert book.to_dict() == data
    manifest = json.loads((out / "render" / "ir" / "figs" / "manifest.json")
                          .read_text(encoding="utf-8"))
    assert manifest == [{"id": "2.1-fig1", "caption": "그림 1. 처리 흐름", "kind": "mermaid",
                         "source": "graph TD; A-->B"}]
    assert data["figures"] == [{"id": "2.1-fig1", "chapter": "2.1"}]


def test_ir_source_hash_tracks_input(cards: Path, tmp_path: Path):
    h1 = build_ir_from_cards(cards, tmp_path / "o1").source_hash
    _card(cards, "1.2", "토양 센서", "바뀐 본문.")
    h2 = build_ir_from_cards(cards, tmp_path / "o2").source_hash
    assert h1 != h2
    refs = tmp_path / "reference_list.json"
    refs.write_text('{"refs": []}', encoding="utf-8")
    h3 = build_ir_from_cards(cards, tmp_path / "o3", refs=refs).source_hash
    assert h3 != h2


# ── 두 경로 일치 ─────────────────────────────────────────────────
def test_ir_card_and_md_paths_agree(cards: Path, tmp_path: Path):
    from scripts.render import render_md_tree

    tree = tmp_path / "tree"
    render_md_tree(cards, tree)
    a, b = tmp_path / "from_cards", tmp_path / "from_md"
    build_ir_from_cards(cards, a)
    build_ir_from_md(tree, b)
    da, db = _book(a), _book(b)
    da.pop("source_hash")
    db.pop("source_hash")
    assert da == db
    for p in ("md", "figs"):
        pa, pb = a / "render" / "ir" / p, b / "render" / "ir" / p
        assert sorted(x.name for x in pa.iterdir()) == sorted(x.name for x in pb.iterdir())
        for f in pa.iterdir():
            assert f.read_bytes() == (pb / f.name).read_bytes(), f.name


# ── 자연 정렬 (F83③ 전제) ────────────────────────────────────────
ROMAN_ROUTING = {"parts": [
    {"key": "body", "pattern": r"^\d+(?:\.\d+)*$", "dir": "Part-본문", "label": "본문"},
    {"key": "appendix", "pattern": r"^[A-Za-z]", "dir": "Part-별첨", "label": "별첨",
     "numbering": "roman"},
]}


def test_ir_natural_order_roman_and_numeric(tmp_path: Path):
    d = tmp_path / "cards"
    d.mkdir()
    for cid in ("10.1", "2.1", "1.10", "1.2", "1.1"):
        _card(d, cid, f"장 {cid}")
    for cid in ("X.1", "IX.1", "II.1", "IV.1", "I.1", "III.1"):
        _card(d, cid, f"편 {cid}")
    # 로마 숫자 정렬은 설정(routing rule `numbering: roman`)으로만 켠다
    book = build_ir_from_cards(d, tmp_path / "o", routing_config=ROMAN_ROUTING)
    ids = _chapter_ids(book.to_dict())
    assert ids == ["1.1", "1.2", "1.10", "2.1", "10.1",
                   "I.1", "II.1", "III.1", "IV.1", "IX.1", "X.1"]
    # md 경로도 같은 순서 (rglob·파일명 사전순에 기대지 않음)
    from scripts.render import render_md_tree

    render_md_tree(d, tmp_path / "tree", ROMAN_ROUTING)
    md_ids = _chapter_ids(build_ir_from_md(tmp_path / "tree", tmp_path / "m",
                                           routing_config=ROMAN_ROUTING).to_dict())
    assert md_ids == ids


def test_ir_roman_from_project_numbering(tmp_path: Path):
    from techdoc_core.qc.config import default_config

    root = tmp_path / "proj"
    d = root / "output" / "cards"
    d.mkdir(parents=True)
    for cid in ("X.1", "IX.1", "II.1", "IV.1", "I.1"):
        _card(d, cid, f"편 {cid}")
    cfg = default_config(root)
    cfg.numbering = {"section": "roman", "appendix": "letter"}
    ids = _chapter_ids(build_ir_from_cards(d, tmp_path / "o", project=cfg).to_dict())
    assert ids == ["I.1", "II.1", "IV.1", "IX.1", "X.1"]


def test_ir_no_roman_guess_without_config(tmp_path: Path):
    # 설정이 없으면 CI·CC·MD 같은 약어를 로마 숫자 값으로 읽지 않는다 — 글자 사전순
    d = tmp_path / "cards"
    d.mkdir()
    for cid in ("MD-1", "CI-1", "CC-1", "II-1"):
        _card(d, cid, f"별첨 {cid}")
    ids = _chapter_ids(build_ir_from_cards(d, tmp_path / "o").to_dict())
    assert ids == ["CC-1", "CI-1", "II-1", "MD-1"]
    # 별첨 글자(A·B·C·D)는 로마 숫자로 읽지 않는다
    assert sorted(["D-1", "C-1", "B-1", "A-1"], key=natural_key) == ["A-1", "B-1", "C-1", "D-1"]
    assert sorted(["2", "10", "1"], key=natural_key) == ["1", "2", "10"]


def test_ir_routing_config_part_order(cards: Path, tmp_path: Path):
    cfg = {"parts": [
        {"key": "appendix", "pattern": r"^[A-Za-z]", "dir": "Part-별첨", "label": "별첨"},
        {"key": "body", "pattern": r"^\d+(?:\.\d+)*$", "dir": "Part-본문", "label": "본문"},
    ]}
    book = build_ir_from_cards(cards, tmp_path / "o", routing_config=cfg).to_dict()
    assert [p["id"] for p in book["parts"]] == ["appendix", "body"]
    assert [p["label"] for p in book["parts"]] == ["별첨", "본문"]
    assert book["parts"][0]["chapters"][0]["file"] == "md/01_A-1.md"


# ── 원고 표기 보존 ───────────────────────────────────────────────
def test_ir_keeps_ref_tokens_verbatim(cards: Path, tmp_path: Path):
    out = tmp_path / "o"
    book = build_ir_from_cards(cards, out)
    md = (out / "render" / "ir" / "md" / "01_1.1.md").read_text(encoding="utf-8")
    assert "물을 아낀다[REF-012](16.5절)." in md
    assert "REF-205~208" in md
    assert "원리 설명[REF-003]." in md
    # 쓰인 REF 목록: 범위는 펼치고, 자연 정렬
    assert book.refs_used == ["REF-003", "REF-012", "REF-205", "REF-206", "REF-207", "REF-208"]


def test_ir_card_visual_fields_kept(tmp_path: Path):
    d = tmp_path / "cards"
    d.mkdir()
    _card(d, "1.1", "시각", figures=[{"path": "assets/a.png", "caption": "현장 사진"}],
          diagrams=[{"mermaid": "graph LR; X-->Y", "caption": "구성도"}])
    out = tmp_path / "o"
    build_ir_from_cards(d, out)
    manifest = json.loads((out / "render" / "ir" / "figs" / "manifest.json")
                          .read_text(encoding="utf-8"))
    assert [(m["kind"], m["caption"], m["source"]) for m in manifest] == [
        ("image", "현장 사진", "assets/a.png"), ("mermaid", "구성도", "graph LR; X-->Y")]


def test_ir_keeps_formal_blocks_f32(tmp_path: Path):
    # F32 정형 블록은 웹북과 같은 자리(본문 뒤)에 IR md로 — b6에서 웹북이 IR을 읽어도 남게
    from techdoc_core.formal_blocks import render_formal_blocks

    d = tmp_path / "cards"
    d.mkdir()
    formal = {"param_table": {"columns": ["항목", "값"], "rows": [["정격 전압", "24 V"]]}}
    _card(d, "1.1", "정형", formal_section=True, formal_blocks=formal)
    card = json.loads((d / "1.1_card.json").read_text(encoding="utf-8"))
    block = render_formal_blocks(card)
    assert block, "fixture가 정형 블록을 만들어야 한다"
    out = tmp_path / "o"
    build_ir_from_cards(d, out)
    md = (out / "render" / "ir" / "md" / "01_1.1.md").read_text(encoding="utf-8")
    assert block.strip() in md
    assert md.index("원리 설명") < md.index(block.strip())


def test_ir_md_duplicate_chapter_id_errors(cards: Path, tmp_path: Path):
    from scripts.render import render_md_tree

    tree = tmp_path / "tree"
    render_md_tree(cards, tree)
    src = next(tree.rglob("1.2. *.md"))
    dup = src.parent.parent / "복사본" / "사본.md"
    dup.parent.mkdir()
    dup.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    with pytest.raises(ValueError) as ei:
        build_ir_from_md(tree, tmp_path / "o")
    msg = str(ei.value)
    assert "1.2" in msg and "중복" in msg
    assert src.relative_to(tree).as_posix() in msg and "복사본/사본.md" in msg


def test_ir_md_path_project_meta_agrees(tmp_path: Path):
    from scripts.render import render_md_tree
    from techdoc_core.qc.config import default_config

    root = tmp_path / "proj"
    d = root / "output" / "cards"
    d.mkdir(parents=True)
    for cid in ("II.1", "I.1", "X.1"):
        _card(d, cid, f"편 {cid}")
    (root / "output" / "final_outline.json").write_text(
        json.dumps({"title": "노지 관개 보고서"}, ensure_ascii=False), encoding="utf-8")
    cfg = default_config(root)
    cfg.numbering = {"section": "roman", "appendix": "letter"}
    tree = tmp_path / "tree"
    render_md_tree(d, tree)
    a = build_ir_from_cards(d, tmp_path / "a", project=cfg).to_dict()
    b = build_ir_from_md(tree, tmp_path / "b", project=cfg).to_dict()
    assert a["title"] == b["title"] == "노지 관개 보고서"
    assert a["front_matter"] == b["front_matter"] == {"kind": "tech_report"}
    assert _chapter_ids(a) == _chapter_ids(b) == ["I.1", "II.1", "X.1"]


def test_ir_paths_agree_with_card_visuals(tmp_path: Path):
    # F83① — --tree md가 figures·diagrams를 싣는다(b4) → 두 경로 IR이 같다
    from scripts.render import render_md_tree

    d = tmp_path / "cards"
    d.mkdir()
    _card(d, "1.1", "시각", figures=[{"path": "assets/a.png", "caption": "현장 사진"}],
          diagrams=[{"mermaid": "graph LR; X-->Y", "caption": "구성도"}])
    render_md_tree(d, tmp_path / "tree")
    a = build_ir_from_cards(d, tmp_path / "a").to_dict()
    b = build_ir_from_md(tmp_path / "tree", tmp_path / "b").to_dict()
    a.pop("source_hash")
    b.pop("source_hash")
    assert a == b


def test_ir_load_roundtrip(cards: Path, tmp_path: Path):
    out = tmp_path / "o"
    book = build_ir_from_cards(cards, out)
    again = load_ir(out / "render" / "ir")
    assert again.to_dict() == book.to_dict()
    assert again.chapter_md("1.1") == book.chapter_md("1.1")


def test_ir_project_numbering_and_title(tmp_path: Path):
    from techdoc_core.qc.config import default_config

    root = tmp_path / "proj"
    d = root / "output" / "cards"
    d.mkdir(parents=True)
    _card(d, "1.1", "첫 장")
    (root / "output" / "final_outline.json").write_text(
        json.dumps({"title": "노지 관개 보고서"}, ensure_ascii=False), encoding="utf-8")
    cfg = default_config(root)
    book = build_ir_from_cards(d, root / "output", project=cfg)
    assert book.title == "노지 관개 보고서"
    assert book.front_matter == {"kind": "tech_report"}


# ── CLI ───────────────────────────────────────────────────────────
def test_render_cli_ir(cards: Path, tmp_path: Path, monkeypatch, capsys):
    from scripts import render

    out = tmp_path / "o"
    monkeypatch.setattr(sys, "argv", ["render", "--ir", "--cards-dir", str(cards),
                                      "-o", str(out), "--title", "관개 보고서"])
    assert render.main() == 0
    assert _book(out)["title"] == "관개 보고서"
    assert "book.json" in capsys.readouterr().out
    tree = tmp_path / "tree"
    render.render_md_tree(cards, tree)
    out2 = tmp_path / "o2"
    monkeypatch.setattr(sys, "argv", ["render", "--ir", "--from-md", str(tree), "-o", str(out2),
                                      "--title", "관개 보고서"])
    assert render.main() == 0
    b1, b2 = _book(out), _book(out2)
    b1.pop("source_hash")
    b2.pop("source_hash")
    assert b1 == b2


# ── 기존 --tree 출력 불변 ────────────────────────────────────────
# 같은 fixture를 렌더한 결과의 해시 — 발행일 줄만 날짜와 무관하게 바꿔 비교.
# b4(F83②)에서 한 번 갱신: fixture 카드의 절에 `title`(「정의」·「원리」)이 있어 헤딩이 고정 라벨
# (「정의·범위」·「원리·구조」, 분할 병합은 「1.~4.」 이어 번호)에서 절 제목 원문으로 바뀐 것뿐이다
# (변경 전 b998d97 해시 c59ea8e9…, 헤딩 줄 외 차이 없음을 diff로 확인). 절 제목·도표·정형 블록이
# 없는 카드가 바이트 그대로인지는 test_tree_output_unchanged_without_titles_or_visuals_f83이 본다.
# v1.13 V-93에서 한 번 더 갱신: 「인용 참고문헌」 줄을 references_used가 아니라 본문 인용 전부로 만든다
# (옛 해시 9decfd83… — 줄만 옛 꼴로 되돌리면 같은 해시임을 확인. 1.1은 REF-012 → 6건, 나머지는 REF-003 줄이 생김).
TREE_SNAPSHOT = "3d516fafc77206994dd23c2c04d553854c2d8531501674cba0b9f22a3c182f6e"


def _tree_hash(root: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(root.rglob("*"), key=lambda x: x.relative_to(root).as_posix()):
        if p.is_file():
            text = p.read_text(encoding="utf-8")
            text = re.sub(r"\| 발행일 \| [0-9-]+ \|", "| 발행일 | DATE |", text)
            h.update(p.relative_to(root).as_posix().encode("utf-8") + b"\0")
            h.update(text.encode("utf-8") + b"\0")
    return h.hexdigest()


def test_tree_output_unchanged(cards: Path, tmp_path: Path):
    from scripts.render import render_md_tree

    tree = tmp_path / "tree"
    stats = render_md_tree(cards, tree, None, True)
    assert stats == {"body": 6, "appendix": 2}
    assert _tree_hash(tree) == TREE_SNAPSHOT


# 절 제목·시각 필드·정형 블록이 없는 카드는 b4(F83) 뒤에도 --tree 출력이 바이트 그대로여야 한다.
# 해시는 b4 변경 전 코드(6913039)로 같은 fixture를 렌더한 값.
# v1.13 V-93: 1.1 본문이 [REF-001]을 인용해 「인용 참고문헌 (1건).」 줄이 생긴 것만 다르다
# (옛 해시 686e1969… — 그 줄을 걷어내면 같은 해시임을 확인).
TREE_SNAPSHOT_PLAIN = "d407f5a1a8ad094d726db6b792774dd4c9ffe14028b55b8fd941aca4df87e27d"


def _plain_cards(d: Path) -> Path:
    d.mkdir()
    specs = [("1.1", {"sec1": {"body": "관개 본문[REF-001]."}, "sec2": "원리 본문."}),
             ("1.2", {"sec3": {"body": "동향 본문."}}),
             ("1.4.L1", {"sec1": {"body": "앞쪽."}}),
             ("1.4.L2", {"sec2": {"body": "뒤쪽."}, "sec3": {"body": "더 뒤쪽."}}),
             ("A-1", {"sec1": {"body": "별첨 본문."}})]
    for cid, sections in specs:
        data = {"card_id": cid, "title": f"제목 {cid}", "sections": sections}
        (d / f"{cid}_card.json").write_text(json.dumps(data, ensure_ascii=False, indent=2),
                                            encoding="utf-8")
    return d


def test_tree_output_unchanged_without_titles_or_visuals_f83(tmp_path: Path):
    # F83①② — 바뀌는 것은 절 제목·도표·정형 블록이 있는 카드뿐
    from scripts.render import render_md_tree

    d = _plain_cards(tmp_path / "cards")
    tree = tmp_path / "tree"
    render_md_tree(d, tree, None, True)
    assert _tree_hash(tree) == TREE_SNAPSHOT_PLAIN


def test_ir_paths_agree_with_formal_blocks_f32_f83(tmp_path: Path):
    # F83①·F32 — --tree md도 정형 블록을 싣는다 → 카드 경로·md 경로 IR이 같다
    from scripts.render import render_md_tree
    from techdoc_core.formal_blocks import render_formal_blocks

    d = tmp_path / "cards"
    d.mkdir()
    formal = {"param_table": {"columns": ["항목", "값"], "rows": [["정격 전압", "24 V"]]}}
    _card(d, "1.1", "정형", formal_section=True, formal_blocks=formal)
    _card(d, "1.2", "보통")
    block = render_formal_blocks(json.loads((d / "1.1_card.json").read_text(encoding="utf-8")))
    render_md_tree(d, tmp_path / "tree")
    tree_md = next((tmp_path / "tree").rglob("1.1. *.md")).read_text(encoding="utf-8")
    assert block.strip() in tree_md
    a = build_ir_from_cards(d, tmp_path / "a")
    b = build_ir_from_md(tmp_path / "tree", tmp_path / "b")
    da, db = a.to_dict(), b.to_dict()
    da.pop("source_hash")
    db.pop("source_hash")
    assert da == db
    assert a.chapter_md("1.1") == b.chapter_md("1.1")
    assert a.chapter_md("1.1").count(block.strip()) == 1


def test_f83_c7_p1_md_heading_without_id_falls_back_to_filename(tmp_path: Path):
    """c7 P1 (F83③ 후속) — `# 머리말`처럼 `<id> — <제목>` 꼴이 아닌 헤딩이면 장 id를 파일 이름
    `<id>. <제목>`에서 읽어 자연 순서(0.1 → 0.2 → 0.3 → 0.5)를 지킨다. 제목 글자순이 아니다."""
    from techdoc_core.render.ir import assemble_ir_from_md

    part = tmp_path / "md" / "개요"
    part.mkdir(parents=True)
    for name, head in (("0.1. 머리말", "머리말"), ("0.2. 목적", "목적과 범위"),
                       ("0.3. 구조", "구조와 읽는 법"), ("0.5. 일러두기", "일러두기")):
        (part / f"{name}.md").write_text(f"# {head}\n\n본문.\n", encoding="utf-8")
    (part / "0.4. 표준.md").write_text("# 0.4 — 표준 헤딩\n\n본문.\n", encoding="utf-8")
    book = assemble_ir_from_md(tmp_path / "md")
    chapters = [c for p in book.parts for c in p.chapters]
    assert [c.id for c in chapters] == ["0.1", "0.2", "0.3", "0.4", "0.5"]
    assert [c.label for c in chapters] == ["머리말", "목적과 범위", "구조와 읽는 법", "표준 헤딩",
                                           "일러두기"]
