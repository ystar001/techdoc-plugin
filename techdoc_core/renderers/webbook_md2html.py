"""markdown → HTML 변환 + [REF-NNNN] 인용 앵커화 (순수 함수, LLM 0회).

웹북 렌더러(webbook.py)가 카드 markdown을 페이지 HTML로 변환할 때 사용한다.
자식 프로젝트의 `webbook/md2html.py`를 plugin으로 승격 (F52).

핵심:
  md_to_html(md, refs_href) -> (html_body, h2_toc)
    - python-markdown(tables·sane_lists·admonition·toc·fenced_code)로 본문 변환.
      attr_list는 끈다(표 셀 끝 `{…}`를 속성으로 소비해 내용을 지움 — F68), 설정으로만 opt-in.
    - ```mermaid 코드블록을 변환 전 보호 → <pre class="mermaid">로 치환 (F48).
      webbook.js가 mermaid로 렌더 — node.textContent를 읽으므로 내용을 HTML 이스케이프.
    - $$…$$·$…$ 수식을 변환 전 placeholder로 보호 → 변환 후 원본 복원 (F38).
      python-markdown이 밑줄(아래첨자)을 emphasis로 훼손하는 것을 방지, MathJax가 렌더.
    - 표를 <div class="table-wrap">로 감싸 모바일 가로 스크롤 지원.
    - 상자 `!!! 핵심 "제목"`의 종류를 범용 class로(정의 definition·주의 caution·수식 formula·
      핵심 key·예시 example — `ADMONITION_KINDS`, v1.12-b6). 모르는 종류는 그대로 둔다.
    - 인용은 markdown 변환 전에 자리표시로 보호(F80②) → 변환 뒤 `cite`가 있으면 저자-연도 링크,
      없으면 옛 번호 꼴 링크(`refs_href`가 있을 때만)로 되살린다 (v1.12-c1, `renderers/cite.py`).
    - H2 헤딩 목록을 (id, name)로 추출 → 페이지 내 TOC.
"""
from __future__ import annotations

import html as _html
import re

import markdown

from techdoc_core.constants import CAPTION_KINDS
from techdoc_core.renderers.cite import (
    CiteIndex,
    cited_ids,
    protect_refs,
    restore_plain,
    restore_refs,
)
from techdoc_core.text.currency import is_currency

# [REF-001] 또는 bare REF-001 (3~4자리). 앞에 #, =, ", 영숫자·/·- 가 오면 제외
# (이미 삽입된 href="#REF-…"·data-ref 속성 내부 오탐 방지 — 안전망 lookbehind).
_REF_TOKEN = re.compile(r'(?<![\w#="/-])(\[)?REF-(\d{3,4})(\])?')


def linkify_refs(html: str, refs_href: str) -> str:
    """HTML 문자열의 인용 토큰을 참고문헌 페이지 앵커로 치환.

    bracket 유무 보존: [REF-004]→[REF-004], REF-004→REF-004.
    """
    def repl(m: re.Match) -> str:
        lb = m.group(1) or ""
        num = m.group(2)
        rb = m.group(3) or ""
        rid = f"REF-{num}"
        visible = f"{lb}{rid}{rb}"
        return f'<a class="ref" data-ref="{rid}" href="{refs_href}#{rid}">{visible}</a>'

    return _REF_TOKEN.sub(repl, html)


# ```mermaid … ``` 펜스 블록 (변환 전 직접 추출·보호). 본문에 ```가 든 도표는 렌더러가 더 긴
# 펜스(````)로 감싼다 — 여는 백틱 수 이상의 백틱 줄에서만 닫는다(F83① 리뷰 1차, text/fence와 같은 규칙)
_MERMAID_FENCE = re.compile(
    r"^[ \t]*(`{3,})[ \t]*mermaid[ \t]*\n(.*?)\n[ \t]*\1`*[ \t]*$", re.M | re.S)
_MM_TOKEN = "MMDBLOCK{}MMDEND"


def _protect_mermaid(md: str) -> tuple[str, list[str]]:
    """```mermaid 블록을 placeholder 단락으로 치환하고 원본 코드를 보관."""
    codes: list[str] = []

    def repl(m: re.Match) -> str:
        codes.append(m.group(2).strip())
        return "\n" + _MM_TOKEN.format(len(codes) - 1) + "\n"

    return _MERMAID_FENCE.sub(repl, md), codes


def _restore_mermaid(html: str, codes: list[str]) -> str:
    """placeholder → <pre class="mermaid"> (코드는 HTML 이스케이프 — mermaid는 textContent 사용)."""
    for i, code in enumerate(codes):
        token = _MM_TOKEN.format(i)
        block = f'<pre class="mermaid">{_html.escape(code)}</pre>'
        html = html.replace(f"<p>{token}</p>", block).replace(token, block)
    return html


# ```chart … ``` 펜스 (v1.12-c3, F71①) — JSON 명세를 변환 전 보호했다가 인라인 SVG로 되돌린다.
# 차트 JSON 속 `$`·`_`·`*`가 수식·강조로 잠식되지 않도록 수식 보호보다 먼저 뗀다.
_CHART_FENCE = re.compile(
    r"^[ \t]*(`{3,})[ \t]*chart[ \t]*\n(.*?)\n[ \t]*\1`*[ \t]*$", re.M | re.S)
_CHART_TOKEN = "CHTBLOCK{}CHTEND"


def _protect_charts(md: str) -> tuple[str, list[str]]:
    """```chart 블록을 placeholder 단락으로 치환하고 JSON 원문을 보관."""
    codes: list[str] = []

    def repl(m: re.Match) -> str:
        codes.append(m.group(2).strip())
        return "\n" + _CHART_TOKEN.format(len(codes) - 1) + "\n"

    return _CHART_FENCE.sub(repl, md), codes


def _restore_charts(html: str, codes: list[str], tokens, errors: list[str] | None) -> str:
    """placeholder → `<figure class="chart-fig">SVG</figure>` (실패는 오류 상자 + errors 보고)."""
    if not codes:
        return html
    from techdoc_core.design.tokens import load_tokens
    from techdoc_core.renderers.charts import render_chart_block

    tok = tokens if tokens is not None else load_tokens()
    seen: dict[str, int] = {}  # 같은 명세의 쪽 안 등장 순번 — SVG id 중복 방지
    for i, code in enumerate(codes):
        token = _CHART_TOKEN.format(i)
        seen[code] = seen.get(code, 0) + 1
        block = render_chart_block(code, tok, errors, serial=seen[code])
        html = html.replace(f"<p>{token}</p>", block).replace(token, block)
    return html


# 수식 보호 (F38) — python-markdown이 $$…$$·$…$ 내부의 _(아래첨자)·*·\\ 를
# emphasis/이스케이프로 훼손하지 않도록 변환 전 추출·보관 후 복원(MathJax가 브라우저에서 렌더).
_DISPLAY_MATH = re.compile(r"\$\$.+?\$\$", re.S)
_INLINE_MATH = re.compile(r"(?<!\\)\$(?!\$)(?:\\.|[^$\n\\])+?(?<!\\)\$(?!\$)")
_MATH_TOKEN = "MATHBLK{}MATHEND"


def _inline_math_spans(md: str) -> list[tuple[int, int]]:
    """인라인 `$…$` 구간. 여는 `$` 뒤가 닫힌 통화 꼴이면 수식 짝으로 묶지 않는다(F74①·F83⑤)."""
    spans: list[tuple[int, int]] = []
    pos = 0
    while True:
        m = _INLINE_MATH.search(md, pos)
        if not m:
            return spans
        inner = m.group(0)[1:]
        seg_end = inner.find("$")
        segment = inner[: seg_end if seg_end >= 0 else len(inner)]
        if segment[:1].isdigit() and is_currency(segment):
            pos = m.start() + 1  # 이 `$`는 통화 — 다음 `$`부터 다시 본다
            continue
        spans.append((m.start(), m.end()))
        pos = m.end()


def protect_math(md: str) -> tuple[str, list[str]]:
    """$$…$$(디스플레이) → $…$(인라인) 순으로 placeholder 치환, 원본 보관."""
    store: list[str] = []

    def repl(m: re.Match) -> str:
        store.append(m.group(0))
        return _MATH_TOKEN.format(len(store) - 1)

    md = _DISPLAY_MATH.sub(repl, md)  # 먼저 $$…$$ (모든 이중 $ 소비)
    out: list[str] = []
    last = 0
    for a, b in _inline_math_spans(md):  # 남은 단일 $…$ (통화 제외)
        out.append(md[last:a])
        store.append(md[a:b])
        out.append(_MATH_TOKEN.format(len(store) - 1))
        last = b
    out.append(md[last:])
    return "".join(out), store


_protect_math = protect_math


def has_math(md: str) -> bool:
    """md에 MathJax가 그릴 수식이 있는가 — `md_to_html`과 같은 보호 규칙(mermaid 안 `$`·통화 `$` 제외)."""
    return bool(protect_math(_protect_mermaid(_protect_charts(md or "")[0])[0])[1])


def _restore_math(html: str, store: list[str]) -> str:
    """placeholder → 원본 수식(그대로). 디스플레이는 <p>token</p>도 복원."""
    for i, raw in enumerate(store):
        token = _MATH_TOKEN.format(i)
        html = html.replace(f"<p>{token}</p>", raw).replace(token, raw)
    return html


def _wrap_tables(html: str) -> str:
    """<table>을 가로 스크롤 래퍼로 감싼다 (모바일 오버플로 방지)."""
    return html.replace("<table>", '<div class="table-wrap"><table>').replace(
        "</table>", "</table></div>"
    )


def _extract_h2_toc(md_obj: markdown.Markdown) -> list[tuple[str, str]]:
    """toc 확장이 만든 toc_tokens에서 level-2 헤딩만 (id, name)로 평탄화."""
    toc: list[tuple[str, str]] = []
    for tok in getattr(md_obj, "toc_tokens", []) or []:
        _walk_toc(tok, toc)
    return toc


def _walk_toc(tok: dict, acc: list[tuple[str, str]]) -> None:
    if tok.get("level") == 2:
        acc.append((tok.get("id", ""), tok.get("name", "")))
    for ch in tok.get("children", []) or []:
        _walk_toc(ch, acc)


# 표 셀 code span의 `\|`(셀 분리자 회피용) — python-markdown은 code span 안 이스케이프를 정리하지
# 않아 백슬래시가 노출된다(F66). 인라인 `<code>`만 대상, 펜스 `<pre><code>`는 제외.
_CODE_SPAN = re.compile(r"(?<!<pre>)<code>([^<]*?)</code>")


def _unescape_pipe_in_code_spans(html: str) -> str:
    """인라인 code span 안 백슬래시 파이프를 `|`로 (GFM 동작). 펜스 코드·본문 텍스트는 그대로."""
    return _CODE_SPAN.sub(lambda m: "<code>" + m.group(1).replace("\\|", "|") + "</code>", html)


# 상자(admonition) 종류 → 범용 class 이름 (v1.12-b6, F93 부분 대응). 원고는 `!!! 핵심 "제목"`처럼
# 한국어 종류를 쓰고, CSS는 언어와 무관한 이름(`.admonition.key`)으로 꾸민다. 표에 없는 종류는 그대로.
ADMONITION_KINDS: dict[str, str] = {
    "정의": "definition", "definition": "definition",
    "주의": "caution", "경고": "caution", "caution": "caution", "warning": "caution",
    "수식": "formula", "formula": "formula", "math": "formula", "equation": "formula",
    "핵심": "key", "요점": "key", "key": "key", "important": "key",
    "예시": "example", "예": "example", "example": "example",
}
# 영문 종류를 제목 없이 쓰면 python-markdown이 「Key」처럼 영문 기본 제목을 단다 — 한국어로
_ADMONITION_LABELS = {"definition": "정의", "caution": "주의", "formula": "수식", "key": "핵심",
                      "example": "예시"}
_ADMONITION_DIV = re.compile(
    r'<div class="admonition ([^"]+)">(?:(\s*<p class="admonition-title">)([^<]*)</p>)?')


def _map_admonitions(html: str) -> str:
    """`<div class="admonition 핵심">` → `<div class="admonition key">` (+ 영문 기본 제목 한국어화)."""
    def repl(m: re.Match) -> str:
        classes = m.group(1).split()
        kind = next((ADMONITION_KINDS[c] for c in classes if c in ADMONITION_KINDS), None)
        if kind is None:
            return m.group(0)
        rest = [c for c in classes if c not in ADMONITION_KINDS]
        head = f'<div class="admonition {" ".join([kind, *rest])}">'
        if m.group(2) is None:  # 제목 없는 상자(`!!! 핵심 ""`)
            return head
        title = m.group(3)
        if title in {c.capitalize() for c in classes if c.isascii()}:
            title = _ADMONITION_LABELS[kind]
        return f"{head}{m.group(2)}{title}</p>"

    return _ADMONITION_DIV.sub(repl, html)


# 표 정규화 (v1.12-c5, F71③) — 표 행 사이 빈 줄은 표를 둘로 끊어 머리행·구분선이 원시 파이프 글로
# 남고, 표 마지막 행 바로 뒤 문단은 tables 확장이 표의 한 행으로 삼킨다. 변환 전에 둘 다 바로잡는다.
_TABLE_ROW = re.compile(r"^\s*\|.*\|\s*$")
_TABLE_SEP_ROW = re.compile(r"^\s*\|?\s*:?-+:?\s*(?:\|\s*:?-+:?\s*)+\|?\s*$")
_FENCE_LINE = re.compile(r"^\s*(`{3,}|~{3,})")


def _normalize_tables(md: str) -> str:
    """표 안 빈 줄을 걷고, 표 바로 뒤 문단 앞에 빈 줄을 넣는다. 코드 펜스 안은 건드리지 않는다.

    빈 줄 뒤의 표 행이 다음 줄에 구분선을 가지면(새 표의 머리행) 다른 표라 합치지 않는다.
    글자는 하나도 지우지 않는다 — 빈 줄만 빼거나 더한다.
    """
    lines = md.split("\n")
    out: list[str] = []
    fence: str | None = None
    i = 0
    while i < len(lines):
        cur = lines[i]
        fm = _FENCE_LINE.match(cur)
        if fence is not None:
            if fm and fm.group(1)[0] == fence[0] and len(fm.group(1)) >= len(fence):
                fence = None
            out.append(cur)
            i += 1
            continue
        if fm:
            fence = fm.group(1)
            out.append(cur)
            i += 1
            continue
        prev_row = bool(out) and bool(_TABLE_ROW.match(out[-1]))
        if prev_row and not cur.strip():
            j = i + 1
            while j < len(lines) and not lines[j].strip():
                j += 1
            nxt = lines[j] if j < len(lines) else ""
            new_table = (j + 1 < len(lines) and _TABLE_ROW.match(nxt)
                         and not _TABLE_SEP_ROW.match(nxt) and _TABLE_SEP_ROW.match(lines[j + 1]))
            if _TABLE_ROW.match(nxt) and not new_table:
                i = j  # 표 안 빈 줄 — 건너뛰고 다음 행을 붙인다
                continue
        elif prev_row and not _TABLE_ROW.match(cur) and not cur.startswith((" ", "\t")):
            out.append("")  # 표 바로 뒤 문단 — 표의 행으로 삼켜지지 않게 떼어 놓는다
        out.append(cur)
        i += 1
    return "\n".join(out)


# 캡션 단락 (v1.12-c5, F71③) — 「**그림 1-1.** …」·「표 2-3. …」·「*그림 1-1. …*」로 시작하는 단락에
# class="caption"(웹북 CSS가 가운데 정렬). 굵게·기울임으로 연 단락은 번호 뒤 마침표가 없어도
# (로마 숫자 문서 「**표 I.1-1 제목**」, F82) 캡션으로 본다. 맨 글 단락은 번호 뒤 마침표가 있어야
# 한다 — 본문 문장 「표 3-2는 …」을 캡션으로 잡지 않게.
_CAP_NUM = r"\s*[\dA-Za-z][0-9A-Za-z.\-]*"
_CAPTION_P = re.compile(
    rf"<p>((?:<strong>|<em>){CAPTION_KINDS}{_CAP_NUM}(?=[.\s:<])"
    rf"|{CAPTION_KINDS}\s[\dA-Za-z][0-9A-Za-z.\-]*?\.(?=\s|<))")


def _tag_captions(html: str) -> str:
    """캡션 단락 `<p>` → `<p class="caption">` (글은 그대로)."""
    return _CAPTION_P.sub(lambda m: '<p class="caption">' + m.group(1), html)


def md_to_html(
    md: str, refs_href: str = "", *, attr_list: bool = False, cite: CiteIndex | None = None,
    chart_tokens=None, chart_errors: list[str] | None = None,
) -> tuple[str, list[tuple[str, str]]]:
    """markdown → (html_body, h2_toc).

    attr_list: 설정 `render.markdown.attr_list: true`일 때만 켠다(기본 꺼짐 — F68).

    refs_href: 페이지에서 참고문헌 페이지까지의 상대 경로
               (예: '../references.html'). 비면 인용에 링크를 달지 않는다.
    chart_tokens: ```chart 펜스를 그릴 디자인 토큰(`Tokens`, 글꼴·색·글자 크기). 없으면 본체 + `light`.
    chart_errors: 주면 그리지 못한 차트의 오류 메시지를 덧붙인다(오류 상자는 본문에 남고 캡션도 보존).
    cite: 인용 색인(`techdoc_core.renderers.cite.CiteIndex`, v1.12-c1 F89). 주면 원고 `[REF-xxx]`를
        독자 표기 `(지은이, 연도)` 링크(`refs_href#ref-<번호>`)로 바꾼다. 없으면 옛 번호 꼴
        (`refs_href#REF-xxx`). 어느 쪽이든 인용은 markdown 변환 **전에** 자리표시로 바꿔 두므로
        `[REF-852](16.5절)`이 인라인 링크로 삼켜지지 않는다(F80②).
    """
    protected, chart_codes = _protect_charts(md or "")
    protected, mm_codes = _protect_mermaid(protected)
    protected, math_store = _protect_math(protected)
    if cite is not None:  # 수식 속 번호는 수식 보호가 먼저라 바꾸지 않는다 — 보고만(리뷰 1차)
        cite.note_in_math(i for raw in math_store for i in cited_ids(raw))
    protected, cite_tokens = protect_refs(protected)
    protected = _normalize_tables(protected)
    exts =["tables", "sane_lists", "admonition", "toc", "fenced_code"]
    if attr_list:
        exts.insert(2, "attr_list")
    md_obj = markdown.Markdown(extensions=exts, output_format="html5")
    html = _unescape_pipe_in_code_spans(md_obj.convert(protected))
    html = restore_refs(html, cite_tokens, cite, refs_href or None)
    html = _restore_math(html, math_store)
    html = _restore_mermaid(html, mm_codes)
    html = _restore_charts(html, chart_codes, chart_tokens, chart_errors)
    html = _wrap_tables(html)
    html = _map_admonitions(html)
    html = _tag_captions(html)
    toc =[(hid, restore_plain(name, cite_tokens, cite)) for hid, name in _extract_h2_toc(md_obj)]
    return html, toc
