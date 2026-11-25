from techdoc_core.models import Document, DocumentSection
from techdoc_core.renderers.md_export import MarkdownExporter
from techdoc_core.renderers.paragraph import enforce_length, format_paragraphs


def test_keyword_break_inserts_paragraph():
    # "본 " / "한편" / "또한" 등 단락 시작 키워드 앞에서 분리
    text = "앞 문장이다. 한편 새로운 논점이 시작된다."
    out = format_paragraphs(text)
    assert "\n\n" in out


def test_enforce_length_splits_long_paragraph():
    # 800자 ceiling 초과 시 문장 경계에서 분리
    long_para = ("이것은 한 문장이다. " * 60).strip()  # ~700+자
    out = enforce_length(long_para, max_chars=200)
    assert out.count("\n\n") >= 1


def test_already_broken_text_is_idempotent():
    text = "첫 단락.\n\n둘째 단락."
    assert format_paragraphs(format_paragraphs(text)) == format_paragraphs(text)


def _long_question_table() -> str:
    rows = ["| 코드 | 문서명 | 질문 |", "|---|---|---|"]
    for i in range(15):
        rows.append(f"| M{i} | 어떻게 쓰는가? 무엇인가? 어디에 쓰는가? | 왜 필요한가? 무엇을 하는가 어떻게 검증하는가 |")
    text = "\n".join(rows)
    assert len(text) > 800
    return text


def test_f65_long_table_with_question_marks_not_split():
    table = _long_question_table()
    for fn in (format_paragraphs, enforce_length):
        out = fn(table)
        assert out == table
        lines = out.splitlines()
        assert len(lines) == 17
        assert all(ln.count("|") == 4 for ln in lines)


def test_f65_table_inside_prose_survives():
    table = _long_question_table()
    text = f"앞 문단이다.\n\n{table}\n\n뒤 문단이다."
    assert format_paragraphs(text) == text


def test_f65_fence_not_split():
    code = "```text\n" + "\n\n".join(f"line {i}? yes. no!" for i in range(80)) + "\n```"
    assert len(code) > 800
    text = f"앞.\n\n{code}\n\n뒤."
    assert format_paragraphs(text) == text
    tilde = "~~~\n" + ("문장이다. 또 문장이다? " * 80) + "\n~~~"
    assert enforce_length(tilde) == tilde


def test_f65_blockquote_not_split():
    quote = "\n".join("> " + "인용 문장이다. 또 있다?" * 5 for _ in range(14))
    assert len(quote) > 800
    assert enforce_length(quote) == quote
    assert format_paragraphs(quote) == quote


def test_f65_list_and_math_and_html_not_split():
    lst = "\n".join(f"- 항목 {i}이다. 설명이다? 그렇다. 또 있다. 마지막이다. 끝이다." * 2 for i in range(20))
    math = "$$\n" + "a = b. " * 200 + "\n$$"
    html = "<div>\n" + "내용이다. 그렇다? " * 100 + "\n</div>"
    for block in (lst, math, html):
        assert len(block) > 800
        assert enforce_length(block) == block
        assert format_paragraphs(block) == block


def test_prose_still_split():
    long_para = ("이것은 한 문장이다. " * 120).strip()
    out = enforce_length(long_para)
    assert out.count("\n\n") >= 1
    assert all(len(p) <= 800 for p in out.split("\n\n"))


def test_short_single_paragraph_unchanged():
    assert format_paragraphs("짧은 한 문장.") == "짧은 한 문장."


def test_md_export_applies_paragraph_break(tmp_path):
    # MarkdownExporter.export(document, output_dir, filename, ref_list) -> Path:
    # 파일에 기록하고 경로를 반환한다. tmp_path에 저장 후 읽어 검증한다.
    sec = DocumentSection(
        section_id="1",
        title="섹션",
        html_content="<p>앞 문장이다. 한편 새로운 논점이 길게 이어진다.</p>",
    )
    doc = Document(title="T", sections=[sec])
    out_path = MarkdownExporter().export(doc, tmp_path, filename="document.md")
    md = out_path.read_text(encoding="utf-8")
    # 키워드 '한편' 앞에서 단락 분리(F10)가 적용됨
    assert "한편" in md
    assert "앞 문장이다.\n\n한편" in md
