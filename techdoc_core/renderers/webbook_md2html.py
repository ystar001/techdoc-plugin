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

from techdoc_core.renderers.cite import (
    CiteIndex,
    cited_ids,
    protect_refs,
    restore_plain,
    restore_refs,
)
from techdoc_core.text.caption import caption_head, is_caption_line
from techdoc_core.text.currency import is_currency
from techdoc_core.text.tables import ROW as TABLE_ROW
from techdoc_core.text.tables import SEP as TABLE_SEP
from techdoc_core.text.tables import table_gaps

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


def _restore_mermaid(html: str, codes: list[str], render=None) -> str:
    """placeholder → <pre class="mermaid"> (코드는 HTML 이스케이프 — mermaid는 textContent 사용).

    render: 주면 `render(code) -> HTML | None` — 미리 그린 블록(단일 HTML의 인라인 SVG 등, v1.12-d4).
    None을 돌려주면 그 도표는 `<pre class="mermaid">` 그대로."""
    for i, code in enumerate(codes):
        token = _MM_TOKEN.format(i)
        block = render(code) if render is not None else None
        if block is None:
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


def _restore_charts(html: str, codes: list[str], tokens, errors: list[str] | None,
                    cite=None, refs_href: str = "") -> str:
    """placeholder → `<figure class="chart-fig">SVG</figure>` (실패는 오류 상자 + errors 보고).

    cite·refs_href: SVG 글 속 인용은 링크 없는 저자-연도 글, 캡션 속 인용은 링크(c7 P4·P5)."""
    if not codes:
        return html
    from techdoc_core.design.tokens import load_tokens
    from techdoc_core.renderers.charts import render_chart_block

    tok = tokens if tokens is not None else load_tokens()
    seen: dict[str, int] = {}  # 같은 명세의 쪽 안 등장 순번 — SVG id 중복 방지
    for i, code in enumerate(codes):
        token = _CHART_TOKEN.format(i)
        seen[code] = seen.get(code, 0) + 1
        block = render_chart_block(code, tok, errors, serial=seen[code], cite=cite,
                                   refs_href=refs_href)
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
        # 닫는 `$` 바로 뒤가 숫자면 짝이 아니라 다음 금액의 여는 `$`다(pandoc tex_math_dollars 규칙) —
        # `$12.75~15.25/ac … 총비용($278.67)`이 수식으로 묶이지 않게(c7 P6). 여는 `$`가 금액 꼴일 때만 본다.
        if segment[:1].isdigit() and md[m.end():m.end() + 1].isdigit():
            pos = m.start() + 1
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


def _restore_math(html: str, store: list[str], render=None) -> str:
    """placeholder → 원본 수식(그대로). 디스플레이는 <p>token</p>도 복원.

    render: 주면 `render(tex, display) -> HTML | None` — 미리 그린 수식(v1.12-d4). None이면 원본 그대로."""
    for i, raw in enumerate(store):
        token = _MATH_TOKEN.format(i)
        out = None
        if render is not None:
            display = raw.startswith("$$")
            out = render(raw[2:-2] if display else raw[1:-1], display)
        if out is None:
            out = raw
        html = html.replace(f"<p>{token}</p>", out).replace(token, out)
    return html


_PRE_CODE = re.compile(r"(<pre\b[^>]*>.*?</pre>|<code\b[^>]*>.*?</code>|<[^<>]+>)", re.S)


def _unescape_dollar(html: str) -> str:
    """수식 없는 쪽의 `\\$` → `$` (c7 P10). MathJax를 싣지 않는 쪽이라 이스케이프가 그대로 보인다.
    코드·pre 안과 태그 속성(링크 주소·title)은 원고 글자 그대로(c7 리뷰 M3)."""
    parts = _PRE_CODE.split(html)
    return "".join(p if i % 2 else p.replace("\\$", "$") for i, p in enumerate(parts))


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
# 잇는 자리는 qc PLG-RD-table_split과 같은 판정(`techdoc_core.text.tables.table_gaps`).
_FENCE_LINE = re.compile(r"^\s*(`{3,}|~{3,})")


def _normalize_tables(md: str) -> str:
    """표 안 빈 줄(`table_gaps`)을 걷고, 표 바로 뒤 문단 앞에 빈 줄을 넣는다. 코드 펜스 안은 그대로.

    머리행·구분선을 가진 표만 잇는다 — 구분선 없는 파이프 문단끼리, 두 줄 이상 띄운 행은 잇지 않는다.
    글자는 하나도 지우지 않는다 — 빈 줄만 빼거나 더한다.
    """
    lines = md.split("\n")
    drop = {g for g, _ in table_gaps(lines)}
    out: list[str] = []
    fence: str | None = None
    in_table = False
    for i, cur in enumerate(lines):
        if i in drop:
            continue
        fm = _FENCE_LINE.match(cur)
        if fence is not None:
            if fm and fm.group(1)[0] == fence[0] and len(fm.group(1)) >= len(fence):
                fence = None
            out.append(cur)
            continue
        if fm:
            fence, in_table = fm.group(1), False
            out.append(cur)
            continue
        if TABLE_ROW.match(cur):
            if TABLE_SEP.match(cur) and out and TABLE_ROW.match(out[-1]):
                in_table = True
        else:
            if (in_table and cur.strip() and not cur.startswith((" ", "\t"))
                    and out and TABLE_ROW.match(out[-1])):
                out.append("")  # 표 바로 뒤 문단 — 표의 행으로 삼켜지지 않게 떼어 놓는다
            in_table = False
        out.append(cur)
    return "\n".join(out)


# 캡션 단락 (v1.12-c5, F71③) — 캡션 줄(`techdoc_core.text.caption.is_caption_line`, qc V95와 같은
# 판정)로 된 단락에 class="caption"(웹북 CSS가 가운데 정렬). 「**그림 1**에서 보듯 …」 같은 본문은 아니다.
_PLAIN_P = re.compile(r"<p>(.*?)</p>", re.S)


def _tag_captions(html: str) -> str:
    """캡션 단락 `<p>` → `<p class="caption">` (글은 그대로)."""
    def repl(m: re.Match) -> str:
        inner = m.group(1)
        return f'<p class="caption">{inner}</p>' if is_caption_line(inner) else m.group(0)

    return _PLAIN_P.sub(repl, html)


# ── 도표 참조 링크 (검증 V-79) ── 캡션에 앵커(`fig-1.1-1`·`tbl-1.1-1`)를 달고, 본문의 「그림 1.1-1」「표 1.1-1」을
# 그 앵커 링크로. 캡션 번호와 같은 꼴만 — 캡션이 없는 번호는 글 그대로(지어낸 링크 없음).
_KIND_ID = {"그림": "fig", "표": "tbl", "차트": "chart", "사진": "photo", "다이어그램": "diag"}
_CAPTION_EL = re.compile(r'<(p|figcaption) class="(caption|chart-caption)"((?:\s[^>]*)?)>(.*?)</\1>', re.S)
_FIG_REF = re.compile(r"(?<![가-힣A-Za-z0-9])(그림|표|차트|사진|다이어그램)(\s?)"
                      r"([0-9A-Za-z]+(?:[.\-][0-9A-Za-z]+)*)")
_VOID = {"br", "img", "hr", "input", "meta", "link", "source", "col", "wbr", "area", "base", "embed",
         "param", "track"}
_NO_LINK = {"a", "code", "pre", "script", "style", "svg", "figcaption", "textarea", "title",
            "h1", "h2", "h3", "h4", "h5", "h6"}


def caption_key(inner_html: str) -> str | None:
    """캡션 요소 속 HTML → 앵커 id(`fig-1.1-1`), 캡션이 아니면 None. 판정은 `is_caption_line`과 같은 함수."""
    text = _html.unescape(re.sub(r"<(?!/?(?:strong|em)\b)[^>]+>", "", inner_html))
    head = caption_head(text)
    return f"{_KIND_ID[head[0]]}-{head[1]}" if head else None


def anchor_captions(body: str) -> tuple[str, list[str]]:
    """캡션 요소(`p.caption`·`figcaption.chart-caption`)에 앵커 id — 쪽 안 같은 번호는 첫 것만. (본문, 단 id 목록)."""
    keys: list[str] = []

    def repl(m: re.Match) -> str:
        key = caption_key(m.group(4))
        if not key or key in keys or " id=" in m.group(3):
            return m.group(0)
        keys.append(key)
        return f'<{m.group(1)} class="{m.group(2)}" id="{key}"{m.group(3)}>{m.group(4)}</{m.group(1)}>'

    return _CAPTION_EL.sub(repl, body), keys


def link_figure_refs(body: str, targets: dict[str, str]) -> str:
    """본문 글의 「그림 N-N」「표 N-N」 → `<a class="figref" href=…>` (targets: 앵커 id → href). 링크·코드·
    제목·캡션·mermaid·수식 속 글은 그대로 둔다."""
    if not targets:
        return body
    out: list[str] = []
    stack: list[tuple[str, bool]] = []
    for tok in re.split(r"(<[^>]+>)", body):
        if tok.startswith("<"):
            m = re.match(r"<(/?)([A-Za-z][\w:-]*)", tok)
            if m:
                name = m.group(2).lower()
                if m.group(1):
                    while stack:
                        if stack.pop()[0] == name:
                            break
                elif name not in _VOID and not tok.endswith("/>"):
                    cls = re.search(r'\sclass="([^"]*)"', tok)
                    classes = cls.group(1).split() if cls else []
                    skip = (name in _NO_LINK or "caption" in classes or "mermaid" in classes
                            or name.startswith("mjx"))
                    stack.append((name, skip))
            out.append(tok)
            continue
        if not tok or any(s for _n, s in stack):
            out.append(tok)
            continue

        def repl(m: re.Match) -> str:
            href = targets.get(f"{_KIND_ID[m.group(1)]}-{m.group(3)}")
            if href is None:
                return m.group(0)
            return f'<a class="figref" href="{_html.escape(href, quote=True)}">{m.group(0)}</a>'

        out.append(_FIG_REF.sub(repl, tok))
    return "".join(out)


def md_to_html(
    md: str, refs_href: str = "", *, attr_list: bool = False, cite: CiteIndex | None = None,
    chart_tokens=None, chart_errors: list[str] | None = None,
    mermaid_html=None, math_html=None,
) -> tuple[str, list[tuple[str, str]]]:
    """markdown → (html_body, h2_toc).

    attr_list: 설정 `render.markdown.attr_list: true`일 때만 켠다(기본 꺼짐 — F68).

    refs_href: 페이지에서 참고문헌 페이지까지의 상대 경로
               (예: '../references.html'). 비면 인용에 링크를 달지 않는다.
    chart_tokens: ```chart 펜스를 그릴 디자인 토큰(`Tokens`, 글꼴·색·글자 크기). 없으면 본체 + `light`.
    chart_errors: 주면 그리지 못한 차트의 오류 메시지를 덧붙인다(오류 상자는 본문에 남고 캡션도 보존).
    mermaid_html·math_html: 미리 그리는 쪽(단일 HTML·DOCX, v1.12-d4)이 주는 `(code) -> HTML|None`·
        `(tex, display) -> HTML|None`. 없거나 None을 돌려주면 이전과 같다(웹북은 쓰지 않음).
    cite: 인용 색인(`techdoc_core.renderers.cite.CiteIndex`, v1.12-c1 F89). 주면 원고 `[REF-xxx]`를
        독자 표기 `(지은이, 연도)` 링크(`refs_href#ref-<번호>`)로 바꾼다. 없으면 옛 번호 꼴
        (`refs_href#REF-xxx`). 어느 쪽이든 인용은 markdown 변환 **전에** 자리표시로 바꿔 두므로
        `[REF-852](16.5절)`이 인라인 링크로 삼켜지지 않는다(F80②).
    """
    protected, chart_codes = _protect_charts(md or "")
    protected, mm_codes = _protect_mermaid(protected)
    protected, math_store = _protect_math(protected)
    if cite is not None:  # 수식 속 번호는 수식 보호가 먼저라 바꾸지 않는다 — 보고만(리뷰 1차)
        cite.note_in_math(i for raw in math_store for i in cited_ids(raw, cite))
    protected, cite_tokens = protect_refs(protected, cite)
    protected = _normalize_tables(protected)
    exts = ["tables", "sane_lists", "admonition", "toc", "fenced_code"]
    if attr_list:
        exts.insert(2, "attr_list")
    md_obj = markdown.Markdown(extensions=exts, output_format="html5")
    html = _unescape_pipe_in_code_spans(md_obj.convert(protected))
    html = restore_refs(html, cite_tokens, cite, refs_href or None)
    html = _restore_math(html, math_store, math_html)
    if not math_store:  # 수식 없는 쪽 — MathJax가 없어 `\$`가 그대로 보인다(c7 P10)
        html = _unescape_dollar(html)
    html = _restore_mermaid(html, mm_codes, mermaid_html)
    html = _restore_charts(html, chart_codes, chart_tokens, chart_errors, cite, refs_href)
    html = _wrap_tables(html)
    html = _map_admonitions(html)
    html = _tag_captions(html)
    toc = [(hid, restore_plain(name, cite_tokens, cite)) for hid, name in _extract_h2_toc(md_obj)]
    return html, toc
