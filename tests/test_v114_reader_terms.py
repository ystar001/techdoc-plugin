"""독자 용어 목록 — 용어 대장 아래 층으로 겹침 (v1.14 Task 1)."""
import json
from pathlib import Path

import techdoc_core.qc.gates  # noqa: F401 — 게이트 등록
from techdoc_core.bundles.loader import core_bundle_dir, load_gate_specs
from techdoc_core.edit import READER_TERMS_FILE
from techdoc_core.edit.reader_terms import ReaderTerm, load_reader_terms, merge_reader_terms
from techdoc_core.qc.adapters import build_model
from techdoc_core.qc.config import load_config
from techdoc_core.qc.engine import run_qc
from techdoc_core.qc.registry import REGISTRY, sample_model
from techdoc_core.terms import Rejected, Term, TermBook


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _project(root: Path, body: str, rows: object | None = None, raw: str | None = None) -> Path:
    _write(root / "techdoc.project.yaml", "schema: techdoc-project/1\n")
    _write(root / "output" / "cards" / "1.1_card.json",
           json.dumps({"sections": {"s1": {"title": "본문", "body": body}}}, ensure_ascii=False))
    if raw is not None:
        _write(root / "output" / READER_TERMS_FILE, raw)
    elif rows is not None:
        _write(root / "output" / READER_TERMS_FILE,
               json.dumps({"terms": rows}, ensure_ascii=False))
    return root


def _run(root: Path, gid: str) -> dict:
    cfg = load_config(root)
    model = build_model(root, cfg)
    specs = {gid: load_gate_specs([("core", core_bundle_dir())])[gid]}
    return run_qc(model, specs, {gid: REGISTRY[gid]}, cfg)


def _book() -> TermBook:
    return TermBook(terms={"응답 시간": Term(term="응답 시간", meaning="뜻 A", layer="plan",
                                         rejected=[Rejected(word="반응 시간")])})


def _row(term, meaning="뜻 B", variants=(), source="general") -> ReaderTerm:
    return ReaderTerm(term=term, meaning=meaning, variants=list(variants), source=source)


def test_missing_file_is_empty(tmp_path):
    assert load_reader_terms(tmp_path) == ([], [])


def test_broken_file_notes_and_keeps_gates(tmp_path):
    root = _project(tmp_path, "응답 시간이 길다.", raw="{깨진 json")
    rows, notes = load_reader_terms(root / "output")
    assert rows == [] and len(notes) == 1 and notes[0].startswith("독자 용어 목록을 읽지 못함")
    model = build_model(root, load_config(root))
    assert model.termbook is None            # 목록 없을 때와 같다(대장 없음)
    assert not model.terms_errors            # V93·V109를 끄지 않는다
    assert any("독자 용어 목록을 읽지 못함" in n for n in model.terms_notes)
    rep = _run(root, "V109")
    assert any("독자 용어 목록을 읽지 못함" in w for w in rep["warnings"])


def test_plan_row_wins():
    book, notes = merge_reader_terms(_book(), [_row("응답 시간", "뜻 B")])
    assert book.terms["응답 시간"].meaning == "뜻 A" and notes == []


def test_conflict_drops_only_that_row():
    rows = [_row("반응 시간"), _row("처리량", "초당 처리한 건수")]
    book, notes = merge_reader_terms(_book(), rows)
    assert "반응 시간" not in book.terms and "처리량" in book.terms
    assert len(notes) == 1 and "반응 시간" in notes[0]
    assert book.terms["처리량"].layer == "reader" and book.terms["처리량"].rejected == []


def test_variant_that_is_plan_term_drops_row():
    book, notes = merge_reader_terms(_book(), [_row("대기", variants=["응답 시간"])])
    assert "대기" not in book.terms and len(notes) == 1


def test_merge_into_none_book():
    book, notes = merge_reader_terms(None, [_row("처리량", variants=["스루풋"])])
    assert book is not None and book.reader_variants == {"처리량": ["스루풋"]} and notes == []
    assert merge_reader_terms(None, []) == (None, [])


def test_v109_sees_reader_term(tmp_path):
    root = _project(tmp_path, "지연 시간이 길면 사용자가 떠난다.",
                    rows=[{"term": "지연 시간", "meaning": "요청 뒤 답까지 걸린 시간",
                           "variants": [], "source": "general"}])
    res = _run(root, "V109")["results"][0]
    assert res["count"] == 1
    (root / "output" / READER_TERMS_FILE).unlink()   # 목록이 없으면 같은 본문은 0건
    assert _run(root, "V109")["results"][0]["count"] == 0


def test_v93_variants_are_checklist_only():
    from techdoc_core.qc.gates.terms import v93_terms_ledger

    def model(with_variant: bool):
        m = sample_model(cards={"1.1": {"sections": {"s": {"body": "대기 시간이 길다. 반응 시간도 길다."}}}})
        book = _book()
        if with_variant:
            book, _ = merge_reader_terms(book, [_row("지연 시간", variants=["대기 시간"])])
        m.termbook = book
        return m

    base = v93_terms_ledger(model(False))
    out = v93_terms_ledger(model(True))
    judged = lambda o: [f for f in o.findings if f.kind == ""]  # noqa: E731
    assert len(judged(out)) == len(judged(base)) == 1           # 판정 건수 그대로
    extra = [f for f in out.findings if f.kind == "record" and "대기 시간" in f.msg]
    assert len(extra) == 1


def test_v94_not_exempted():
    from techdoc_core.qc.gates.terms import v94_style_prohibitions

    m0 = sample_model(cards={"1.1": {"sections": {"s": {"body": "설계에 있어서 중요한 점은 안전이다."}}}})
    m1 = sample_model(cards={"1.1": {"sections": {"s": {"body": "설계에 있어서 중요한 점은 안전이다."}}}})
    m1.termbook, _ = merge_reader_terms(None, [_row("설계에 있어서", "겹침 시험")])
    assert len(v94_style_prohibitions(m0).findings) == 1
    assert len(v94_style_prohibitions(m1).findings) == 1


def test_reader_rows_clash_only_with_ledger_not_each_other():
    a = _row("대기", variants=["지연"])
    b = _row("지연", variants=["대기"])
    r1, n1 = merge_reader_terms(_book(), [a, b])
    r2, n2 = merge_reader_terms(_book(), [b, a])
    assert set(r1.terms) == set(r2.terms) == {"응답 시간", "대기", "지연"}
    assert n1 == n2 == []
