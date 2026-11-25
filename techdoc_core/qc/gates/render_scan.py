"""웹북 렌더 결함 스캔 — V91 (v1.12-b3, F74 ②③).

카드 층 게이트는 카드 글만 본다. 카드가 옳아도 렌더가 틀리면(표가 `<p>` 안 원시 파이프로 남음 등)
산출물에서만 드러나므로, 웹북 `<main>`을 읽어 8종을 잡는다. 지적 = (쪽 url, 종류, 줄 앞 40자) 고유.

- raw_fence  본문 글(코드 밖)에 ``` 가 남음
- raw_pipe   `<p>` 안에 `|…|…|` 줄 — 표 변환 실패
- raw_pre    `<code>` 없는 `<pre>`가 마크다운 흔적(표 구분선·펜스·`!!!`)을 담음 — 변환 실패로 삼켜짐.
             `<pre><code>`(코드 블록이 마크다운 표를 보여 주는 정상 경우)는 제외
- chart_err  차트 오류 상자 마크업(class `chart-error`·`chart-fallback`) — 본문 글은 보지 않음
- raw_callout `!!! 종류` 글이 상자로 안 바뀌고 남음
- raw_tag    이스케이프된 블록 태그가 줄머리에 단독으로 있거나 짝 태그(`<x>…</x>`)가 통째로 노출
             (코드·수식·mermaid 안, 부등식 `a<b … c>d`, 태그를 설명하는 문장 속 `<div>`는 정상)
- math_unpaired `$$` 개수가 홀수 — 짝 맞는 `$$…$$`(MathJax 디스플레이)와 통화 `$$`(`$$ 단위`·`$$420 …`)는 정상
- dead_ref   내부 링크의 대상 쪽·앵커가 없음

위양성 둘(짝 맞는 `$$…$$`·`<pre class="mermaid">`의 `&lt;br/&gt;`)은 처음부터 제외한다.
"""
from __future__ import annotations

import html as _html
import posixpath
import re
from urllib.parse import unquote

from techdoc_core.qc.adapters_output import html_to_text
from techdoc_core.qc.model import DocModel, OutputModel, OutputPage
from techdoc_core.qc.registry import Finding, GateOutput, Sample, gate, sample_model
from techdoc_core.text.currency import is_currency

KINDS = ("raw_fence", "raw_pipe", "raw_pre", "chart_err", "raw_callout", "raw_tag",
         "math_unpaired", "dead_ref")
LABELS = {
    "raw_fence": "코드 펜스(```)가 글로 남음",
    "raw_pipe": "표가 변환되지 않고 원시 파이프 줄로 남음",
    "raw_pre": "<pre>가 코드 대신 마크다운 펜스·표를 담음",
    "chart_err": "차트 오류 상자",
    "raw_callout": "「!!!」 상자 표기가 글로 남음",
    "raw_tag": "이스케이프된 태그 글이 본문에 노출",
    "math_unpaired": "$$ 짝이 맞지 않음",
    "dead_ref": "내부 링크 대상이 없음",
}

_PRE = re.compile(r"<pre\b([^>]*)>(.*?)</pre\s*>", re.S | re.I)
_CODE = re.compile(r"<code\b[^>]*>.*?</code\s*>", re.S | re.I)
_P = re.compile(r"<p\b[^>]*>(.*?)</p\s*>", re.S | re.I)
_PIPE_ROW = re.compile(r"^\s*\|[^|\n]*\|[^|\n]*\|")
_TABLE_SEP = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?\s*$")
# 시리즈 웹북의 오류 상자 CSS(`.chart-error`)와 스캔(`chart-error|chart-fallback`)에서 확인한 class
_CHART_CLASS = re.compile(r"""class\s*=\s*["'][^"']*\bchart-(?:error|fallback)\b""", re.I)
_CALLOUT = re.compile(r"^\s*!!!\s*\w+")
_BLOCK_TAGS = ("div|span|table|thead|tbody|tr|td|th|ul|ol|li|p|pre|section|figure|figcaption|"
               "blockquote|h[1-6]|details|summary")
# 줄머리에 단독인 블록 태그(여는·닫는) — `<div class="x">` · `</div>`
_TAG_ALONE = re.compile(rf"^\s*</?(?:{_BLOCK_TAGS})\b[^<>\n]*>\s*$", re.I)
# 같은 이름의 짝 태그가 통째로 노출 — `<span>노출</span>`
_TAG_PAIR = re.compile(rf"<({_BLOCK_TAGS}|b|i|em|strong|a|sub|sup)\b[^<>\n]*>[^<\n]*</\1\s*>", re.I)
_MATH = re.compile(r"\$\$.*?\$\$|\$[^$\n]+\$", re.S)
_HREF = re.compile(r"""<a\b[^>]*?\bhref\s*=\s*["']([^"']*)["']""", re.I | re.S)
_SCHEME = re.compile(r"^(?:[a-z][a-z0-9+.\-]*:|//)", re.I)


def _unclosed_dollar2(text: str) -> int | None:
    """짝이 안 맞는 `$$`의 위치 — 없으면 None.

    왼쪽부터 짝을 지운다. 닫힌 상태에서 만난 `$$`가 통화(뒤가 한글 낱말 `$$ 단위`, 또는 통화 금액
    `$$420 이다`, 앞이 공백)이면 구분자가 아니므로 건너뛴다. 열린 상태의 `$$`는 항상 닫는 것."""
    opened: int | None = None
    for m in re.finditer(r"\$\$", text):
        if opened is not None:
            opened = None
            continue
        rest = text[m.end():].splitlines()[0] if text[m.end():] else ""
        spaced = m.start() == 0 or text[m.start() - 1].isspace()
        if spaced and (re.match(r"[ ]+[가-힣]", rest) or is_currency(rest.split("$", 1)[0] + " ")):
            continue
        opened = m.start()
    return opened


def _line40(line: str) -> str:
    return " ".join(line.split())[:40]


def _prose(main_html: str) -> str:
    """코드 밖 본문 글 — `<pre>`(mermaid 포함)·`<code>`를 먼저 걷는다."""
    return html_to_text(_CODE.sub("", _PRE.sub("", main_html)))


def _hits_in(text: str, pred) -> list[str]:
    return [_line40(ln) for ln in text.splitlines() if ln.strip() and pred(ln)]


def _resolve(page_url: str, href: str) -> tuple[str, str] | None:
    """href → (대상 파일 상대 경로, 앵커). 쪽 밖 링크(외부·`mailto:`)는 None."""
    href = href.strip()
    if not href or _SCHEME.match(href):
        return None
    path, _, frag = href.partition("#")
    path = unquote(path.partition("?")[0])
    if not path:
        return page_url, unquote(frag)
    target = posixpath.normpath(posixpath.join(posixpath.dirname(page_url), path))
    if path.endswith("/"):
        target = posixpath.join(target, "index.html")
    return target, unquote(frag)


def _dead_refs(page: OutputPage, out: OutputModel) -> list[str]:
    ids_by_url = {p.url: p.ids for p in out.pages}
    dead: list[str] = []
    for href in _HREF.findall(page.main_html):
        res = _resolve(page.url, _html.unescape(href))
        if res is None:
            continue
        target, frag = res
        missing_page = target.startswith("..") or target not in out.files
        missing_anchor = (bool(frag) and frag.lower() != "top" and target in ids_by_url
                          and frag not in ids_by_url[target])
        if missing_page or missing_anchor:
            dead.append(href)
    return dead


def _scan_page(page: OutputPage, out: OutputModel) -> list[tuple[str, str, str]]:
    hits: list[tuple[str, str, str]] = []
    html = page.main_html
    prose = _prose(html)
    for ln in _hits_in(prose, lambda s: "```" in s):
        hits.append((page.url, "raw_fence", ln))
    for inner in _P.findall(_CODE.sub("", _PRE.sub("", html))):
        for ln in _hits_in(html_to_text(inner), lambda s: bool(_PIPE_ROW.match(s))):
            hits.append((page.url, "raw_pipe", ln))
    for attrs, inner in _PRE.findall(html):
        if "mermaid" in attrs or re.search(r"<code\b", inner, re.I):
            continue
        lines = [ln for ln in html_to_text(inner).splitlines() if ln.strip()]
        if lines and ("```" in lines[0] or _CALLOUT.match(lines[0])
                      or any(_TABLE_SEP.match(ln) for ln in lines)):
            hits.append((page.url, "raw_pre", _line40(lines[0])))
    for m in _CHART_CLASS.finditer(html):
        gt = html.find(">", m.end())  # 여는 태그가 끝난 뒤의 글
        start = gt + 1 if gt >= 0 else m.end()
        hits.append((page.url, "chart_err", _line40(html_to_text(html[start:start + 200]))))
    for ln in _hits_in(prose, lambda s: bool(_CALLOUT.match(s))):
        hits.append((page.url, "raw_callout", ln))
    no_math = _MATH.sub(lambda m: " " * len(m.group(0)), prose)
    for ln in _hits_in(no_math, lambda s: bool(_TAG_ALONE.match(s) or _TAG_PAIR.search(s))):
        hits.append((page.url, "raw_tag", ln))
    pos = _unclosed_dollar2(prose)
    if pos is not None:
        nl = chr(10)
        line = prose[:pos].split(nl)[-1] + prose[pos:].split(nl)[0]
        hits.append((page.url, "math_unpaired", _line40(line)))
    for href in _dead_refs(page, out):
        hits.append((page.url, "dead_ref", _line40(href)))
    return hits


def scan_output(out: OutputModel) -> list[tuple[str, str, str]]:
    """(쪽 url, 종류, 줄 앞 40자) 고유 목록 — 쪽·등장 순서 고정."""
    seen: dict[tuple[str, str, str], None] = {}
    for page in out.pages:
        for h in _scan_page(page, out):
            seen.setdefault(h, None)
    return list(seen)


def _sample_out(main: str) -> OutputModel:
    page = OutputPage(url="a.html", title="a", main_html=main, main_text=html_to_text(main))
    return OutputModel(pages=(page,), files=frozenset({"a.html"}))


@gate("V91", samples=[
    Sample(sample_model(output=_sample_out("<p>```py x ```</p>")), 1),
    Sample(sample_model(output=_sample_out(
        '<pre class="mermaid">A[a&lt;br/&gt;b]</pre><p>$$x$$</p>')), 0),
])
def v91(model: DocModel) -> GateOutput:
    out = model.output
    if out is None or not out.pages:
        return GateOutput(0, [])
    items = [Finding(f"{url}:{kind}", f"{LABELS[kind]} — 「{line}」")
             for url, kind, line in scan_output(out)]
    return GateOutput(len(out.pages), items)
