"""용어·문체 게이트 — V93 용어 대장 대조 · V94 문체 금지 목록 (v1.12-e3, F94·PD-03·PD-06, 요구 R5).

원고만 보면 원고 밖에서 생긴 말(표지 설계 글·웹북 치환 결과·덱 글)을 놓친다(PD-03). 두 게이트는 같은 글
덩이를 층마다 읽는다 — **원고**(카드, 없으면 산문 파일) → **웹북**(쪽마다 `<main>`, 목차·참고문헌 쪽 밖) →
**표지**(표지 설계 `cover.json`의 글 필드) → **추가**(`extra.terms.extra_texts` 글롭 — 텍스트로 내보낸 덱 글
등) → **덱**(덱 IR 화면 글 — 발표자 노트·출처 줄 제외, v1.12-h4 E23-1, 위치 `덱:<장 id>:<칸>`). 지적 위치에 층을 단다: 원고 `<카드>|<섹션>:<줄> (원고)`
(면제 키와 같은 머리), 출력 `웹북:<쪽>:<줄>`·`표지:<파일>:<필드>`·`추가:<파일>:<줄>`.

- **같은 결함은 한 번**(F111): 원고에서 잡은 것과 같은 글(규칙·낱말과 앞뒤 한글·영숫자 6자 — 인용 표기·
  문장부호 차이는 넘는다)은 출력 층에서 다시 세지 않는다 — 웹북은 원고를 렌더한 것이므로 원고에 없는 글
  (치환·표지·덱)만 출력 층 지적으로 남는다.
- **건너뛰는 글**: 코드(펜스·물결 펜스·들여쓰기·인라인·웹북 `<pre>`·`<code>`)·수식(`$…$`·`$$`)·인용(`>`·
  `<blockquote>`)·인용 표지(`[REF-…]`, 웹북 인용 링크 `a.ref`·`a.cite`, 저자-연도 괄호)·참고문헌 쪽,
  웹북의 본문 밖 블록(`nav`·`aside`·`footer`·경로 `breadcrumb`·쪽 넘김 `pager`·쪽 안 목차 `toc-rail`·
  절 끝 인용 목록 `cite-list`·참고문헌 목록 `ref-list`/`references`·발췌 `ref-excerpt` — 남의 글·목차),
  용어 대장 핵심어(고유 이름 — 가린 뒤 본다). V94는 표도 건너뛰고(표 칸은 명사구가 정상), 규칙의
  `skip_blocks`(표제·캡션)·`mask_names`(굵게 쓴 말·참고문헌 제목도 가림)를 따른다. V93은 원고·웹북 표 칸도
  본다(표에 쓴 버린 말·단위도 독자에게 보인다).

**V93 용어 대장 대조** (`DocModel.termbook` — 설정 층 `terms.yaml`, 없으면 대상 없음. 문서 종류가 `expects`로
요구하면 엔진이 실패로):
  ① 버린 동의어 — 낱말 머리 고정, 뒤는 조사까지만(「섹션을」은 잡고 「섹션화」는 안 잡음). 경고.
  ② 뜻 한정 버린 말(`only_in_sense`) — 사람이 뜻을 보고 가를 일이라 **기록만**(행의 `records`, PD-06).
  ③ `kind: code` 핵심어 — 표 첫 칸·줄머리 정의(V90 `definitions`)의 뜻이 대장 `meaning`과 다르면 경고.
     같은 토큰을 V90이 다시 세지 않게 V90은 대장 code 핵심어를 뺀다(F111).
  ④ 단위 — 숫자 바로 뒤 변이 꼴(「25도씨」)을 정본 꼴로(PD-04).
**V94 문체 금지 목록** (`DocModel.style_rules` — `load_style` 층, 없으면 본체 `style.yaml`): 규칙마다 찾은 글에
규칙 id·이름·묶음(`translationese`·`noun_chain`·`loanword`·`notation`)·`replace_hint`를 단다. 규칙별 수준은
규칙 `level`을 `extra.style.levels`(문서 종류·설정)가 덮는다 — 시범·기록만 규칙의 지적은 확인 목록(엔진
`records`, 합계 `pilot_items`·`record_items`)으로, 경고·막음 규칙은 게이트 수준으로 센다. NC-02(명사 5연속)는
어디서나 시범(e3 리뷰 2차 — 보류 표본 정밀도 67%). 보류 표본 정밀도 85% 이상이 확인된 뒤에만 올린다.
웹북 층은 상자 제목(`p.admonition-title`)을 표제로, 「**표 N.** …」 문단을 원고와 같은 캡션 판정으로 본다.

겹침 지도(F111 — 같은 결함을 두 게이트가 세지 않는다):
  · V94 LW-01·LW-02(데이타·알고리듬) ↔ PLG-CQ-terminology_inconsistencies(standard 모드 외래어 변형 사전) —
    standard 모드에서는 그 사전에 있는 글자 그대로 규칙을 V94가 세지 않는다.
  · V94 글자 그대로 규칙 ↔ V93 버린 말 — 대장이 버린 말로 적은 낱말이면 V93만 센다.
  · V93 code 핵심어 ↔ V90 — 위 ③.
  · V35(낯선 비유)·V36(구성 설명)·V43·V50·V23은 꼴이 겹치지 않는다(표본 대조로 확인).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

from techdoc_core.qc.adapters_output import drop_nonbody, html_to_text
from techdoc_core.qc.gates.codes import _same, definitions
from techdoc_core.qc.gates.codes import norm as code_norm
from techdoc_core.qc.model import DocModel
from techdoc_core.qc.registry import (
    PILOT_KIND,
    RECORD_KIND,
    Finding,
    GateOutput,
    Sample,
    gate,
    sample_model,
)
from techdoc_core.terms import term_meaning
from techdoc_core.text.caption import is_caption_line

# ── 글 덩이 ──


@dataclass(frozen=True)
class Line:
    loc: str
    kind: str  # prose · heading · caption · table
    text: str  # 인라인 표시를 걷고 가린 글
    named: str = ""  # text에서 고유 이름 후보(굵게 쓴 말·참고문헌 제목)까지 가린 글 — 규칙 mask_names


@dataclass
class Source:
    layer: str  # 원고 · 웹북 · 표지 · 추가
    lines: list[Line]
    raw: str | None = None  # md 원문(코드 정의 찾기, V93 ③) — 웹북·표지는 None
    loc_of: object = None  # 원문 줄 번호 → 위치


MASK = "◇"  # 가린 자리 — 한글·영숫자·빈칸이 아니라 어느 꼴에도 이어 붙지 않는다
_FENCE = re.compile(r"^\s{0,3}(`{3,}|~{3,})")
_HEAD = re.compile(r"^\s{0,3}#{1,6}\s+")
_BOX = re.compile(r"^\s*(?:!!!|\?\?\?\+?)\s")
_TABLE = re.compile(r"^\s*\|")
_QUOTE = re.compile(r"^\s{0,3}>")
_LIST = re.compile(r"^\s*(?:[-*+•]|\d+[.)])\s")
_INDENT = re.compile(r"^(?: {4}|\t)")
_INLINE_CODE = re.compile(r"(`+)(?!`)(.+?)(?<!`)\1(?!`)")
_MATH = re.compile(r"\$\$.+?\$\$|(?<![\\$])\$(?!\s)[^$\n]+?(?<!\s)\$|\\\(.+?\\\)|\\\[.+?\\\]")
_CITE = re.compile(r"\[REF-[^\]\n]*\]|\(REF-[^)\n]*\)")
_IMAGE = re.compile(r"!\[[^\]\n]*\]\([^)\n]*\)")
_LINK = re.compile(r"\[([^\]\n]+)\]\([^)\n]*\)")
_TAGS = re.compile(r"<[A-Za-z/!][^>]*>")
_EMPH = re.compile(r"\*\*|__")
_BOLD = re.compile(r"\*\*(?!\s)(.+?)(?<!\s)\*\*|__(?!\s)(.+?)(?<!\s)__")
# 렌더된 저자·연도 인용 「(Kim, 2020)」「(Lee & Park, 2021a; 김철수 외, 2021)」 — 원고 [REF-…]와 같은 자리로
# 가린다. 지은이 꼴만: 대문자로 시작하는 영문 이름(et al.·&·and 이음)이나 띄어쓰기 없는 한글 이름·기관(외·등
# 이음) 바로 뒤 「, 연도」. 「(데이타 수집 단계, 2020)」「(2부 A4, 2021)」 같은 보통 괄호는 가리지 않는다(e3 리뷰 2차)
_NAME = r"[A-Z][A-Za-z'\u2019\-]+"  # 아포스트로피 두 꼴(곧은 것·둥근 것 U+2019)
_AUTH_LAT = (rf"{_NAME}(?:\s+(?:et\s+al\.?|&|and|van|von|de|der|{_NAME}))*"
             rf"(?:,\s+(?:&\s+|and\s+)?{_NAME}(?:\s+et\s+al\.?)?)*")
_AUTH_KO = r"[가-힣]{2,12}(?:\s?(?:외|등))?(?:\s?[·,]\s?[가-힣]{2,12})*"
_CITE_ONE = (rf"(?:{_AUTH_LAT}|{_AUTH_KO}),\s*(?:\d{{4}}[a-z]?|n\.d\.)"
             r"(?:,\s*pp?\.\s*[\d\-–]+)?")  # noqa: RUF001 — 쪽 범위 en 줄표
_AUTHOR_YEAR = re.compile(rf"\((?:e\.g\.,\s*|cf\.\s*|see\s+)?{_CITE_ONE}(?:\s*;\s*{_CITE_ONE})*\)")


# 줄 안에서 가리는 꼴(차례대로) — V93·V94 `_clean`과 교정기 `protected_spans`가 함께 쓴다(f2-2 리뷰 2차)
INLINE_MASKS: tuple[re.Pattern, ...] = (_INLINE_CODE, _MATH, _CITE, _AUTHOR_YEAR, _IMAGE)
# 교정기만 더 가리는 꼴 — 게이트는 링크 글·굵게 쓴 말을 읽지만(링크는 글만 남기고 굵게는 둘째 글에서 가림),
# 교정기는 이름·링크 글을 바꾸지 않는다
FIX_ONLY_MASKS: tuple[re.Pattern, ...] = (_LINK, _TAGS, _BOLD)


def mask_inline(s: str) -> str:
    """`INLINE_MASKS`를 차례로 `MASK` 한 글자로 바꾼 글 — `_clean`의 첫 단계."""
    for rx in INLINE_MASKS:
        s = rx.sub(MASK, s)
    return s


def protected_spans(text: str, keep: re.Pattern | None = None) -> list[tuple[int, int]]:
    """교정기가 건드리지 않는 자리 [(시작, 끝)] — V93이 읽지 않는 줄(`md_lines`가 싣지 않는 코드 울타리·들여쓰기
    코드·$$ 수식과 인용 `>` 줄) 전체, 줄 안 `INLINE_MASKS`·`FIX_ONLY_MASKS` 자리, `keep`(대장 핵심어 등)."""
    starts = [0]
    for ln in text.split("\n"):
        starts.append(starts[-1] + len(ln) + 1)
    kept = {n for n, kind, _ in md_lines(text) if kind != "quote"}
    spans = [(starts[n - 1], starts[n] - 1) for n in range(1, len(starts)) if n not in kept]
    for rx in (*INLINE_MASKS, *FIX_ONLY_MASKS, keep):
        if rx is not None:
            spans += [m.span() for m in rx.finditer(text)]
    return spans


def _clean(s: str, terms_rx: re.Pattern | None, names_rx: re.Pattern | None = None
           ) -> tuple[str, str]:
    """(글, 이름까지 가린 글) — 인라인 코드·수식·인용 표지(번호·저자-연도)·그림을 가리고, 링크는 글만,
    태그·굵게 표시는 걷는다. 대장 핵심어는 둘 다에서, 굵게 쓴 말·참고문헌 제목은 둘째 글에서만 가린다."""
    s = mask_inline(s)
    s = _LINK.sub(r"\1", s)
    s = _TAGS.sub("", s)
    if terms_rx is not None:
        s = terms_rx.sub(MASK, s)
    named = _BOLD.sub(MASK, s)
    if names_rx is not None:
        named = names_rx.sub(MASK, named)
    return _EMPH.sub("", s), _EMPH.sub("", named)


def md_lines(text: str) -> list[tuple[int, str, str]]:
    """md 글 → [(줄 번호, 종류, 줄)] — 종류 prose·heading·caption·table·quote. 코드(펜스·들여쓰기)·$$ 수식은
    싣지 않는다. 들여쓰기 코드는 빈 줄 뒤 4칸 들여쓴 줄이되 목록·상자(`!!!`) 안 이어지는 줄은 글로 본다."""
    out: list[tuple[int, str, str]] = []
    fence: str | None = None
    math = False
    container = False  # 목록·상자 안 — 들여쓴 줄이 코드가 아니라 이어지는 글
    prev_blank = True
    in_code = False
    for n, ln in enumerate(text.split("\n"), 1):
        if fence is not None:
            m = _FENCE.match(ln)
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence):
                fence = None
            continue
        m = _FENCE.match(ln)
        if m:
            fence = m.group(1)
            continue
        if math:
            if "$$" in ln:
                math = False
            continue
        if ln.strip().startswith("$$"):
            math = ln.strip().count("$$") == 1
            continue
        if not ln.strip():
            prev_blank = True
            continue
        indented = bool(_INDENT.match(ln))
        if in_code:
            if indented:
                continue
            in_code = False
        if indented and prev_blank and not container:
            in_code = True
            prev_blank = False
            continue
        prev_blank = False
        if not indented:
            container = bool(_LIST.match(ln) or _BOX.match(ln))
        if _HEAD.match(ln):
            out.append((n, "heading", _HEAD.sub("", ln)))
        elif _BOX.match(ln):
            out.append((n, "heading", ln))
        elif _TABLE.match(ln):
            out.append((n, "table", ln))
        elif _QUOTE.match(ln):
            out.append((n, "quote", ln))
        elif is_caption_line(ln):
            out.append((n, "caption", ln))
        else:
            out.append((n, "prose", ln))
    return out


_HTML_BLOCK_DROP = re.compile(r"<(pre|blockquote|svg|math|script|style)\b.*?</\1\s*>", re.S | re.I)
# 본문이 아닌 블록(탐색·쪽 안 목차·남의 글)은 출력 어댑터의 drop_nonbody가 들어낸다(깨진 HTML 경고도 거기서)
_HTML_ADMON = re.compile(r"<p\b[^>]*\bclass\s*=\s*[\"'][^\"']*(?<![\w-])admonition-title(?![\w-])[^\"']*[\"']"
                         r"[^>]*>(.*?)</p\s*>", re.S | re.I)
_CITE_ANCHOR = re.compile(r"<a\b[^>]*\bclass\s*=\s*[\"'][^\"']*(?<![\w-])(?:ref|cite|cite-entry)"
                          r"(?![\w-])[^\"']*[\"'][^>]*>.*?</a\s*>", re.S | re.I)
_HTML_BOLD = re.compile(r"<(strong|b)\b[^>]*>(.*?)</\1\s*>", re.S | re.I)
_HTML_TABLE = re.compile(r"<table\b.*?</table\s*>", re.S | re.I)
_HTML_TR = re.compile(r"<tr\b[^>]*>(.*?)</tr\s*>", re.S | re.I)
_HTML_CELL = re.compile(r"<t[hd]\b[^>]*>(.*?)</t[hd]\s*>", re.S | re.I)
_HTML_INLINE_DROP = re.compile(r"<(code|kbd|samp)\b.*?</\1\s*>", re.S | re.I)


def _table_rows(m: re.Match) -> str:
    rows = []
    for tr in _HTML_TR.finditer(m.group(0)):
        cells = [_flat(c) for c in _HTML_CELL.findall(tr.group(1))]
        rows.append(f"\n{_T_MARK}| " + " | ".join(cells) + " |\n")
    return "".join(rows) or "\n"


_HTML_HEAD = re.compile(r"<h[1-6]\b[^>]*>(.*?)</h[1-6]\s*>", re.S | re.I)
_HTML_CAP = re.compile(r"<figcaption\b[^>]*>(.*?)</figcaption\s*>"
                       r"|<p\b[^>]*\bclass\s*=\s*[\"'][^\"']*\bcaption\b[^\"']*[\"'][^>]*>(.*?)</p\s*>",
                       re.S | re.I)
_HTML_LI = re.compile(r"<li\b[^>]*>", re.I)
_H_MARK, _C_MARK, _T_MARK = "\x01H", "\x01C", "\x01T"
# 표제 모음(목차)·참고문헌 쪽은 원고 글이 아니다 — 표제는 각 쪽에서, 참고문헌은 문헌 제목·발췌(남의 글).
# 다른 이름의 참고문헌 쪽(편 웹북 `참고문헌/index.html` 등)은 목록 블록(ref-list·references)째 빠진다
SKIP_PAGES = ("contents.html", "references.html")


def _flat(fragment: str) -> str:
    return re.sub(r"\s+", " ", html_to_text(fragment))


def html_lines(main_html: str) -> list[tuple[int, str, str]]:
    """웹북 `<main>` → [(줄 번호, 종류, 줄)] — 종류 prose·heading·caption·table. 코드·인용·도표·수식과
    본문 밖 블록(탐색·쪽 안 목차·인용 목록·참고문헌 목록·발췌)은 뺀다. 표는 행마다 table 줄(V93만 본다).
    인용 링크는 가리고, 굵게는 `**`로 남겨 이름 가리기에 쓴다. 목록 항목은 「- 」를 앞에 붙여 md와 같은
    판정(명사형 종결의 개조식 허용)을 받게 한다."""
    s = drop_nonbody(main_html)
    s = _HTML_BLOCK_DROP.sub("\n", s)
    s = _HTML_INLINE_DROP.sub(MASK, s)
    s = _CITE_ANCHOR.sub(MASK, s)
    s = _HTML_BOLD.sub(lambda m: f"**{m.group(2)}**", s)
    s = _HTML_TABLE.sub(_table_rows, s)
    s = _HTML_HEAD.sub(lambda m: f"\n{_H_MARK}{_flat(m.group(1))}\n", s)
    s = _HTML_ADMON.sub(lambda m: f"\n{_H_MARK}{_flat(m.group(1))}\n", s)  # 상자 제목 = 표제
    s = _HTML_CAP.sub(lambda m: f"\n{_C_MARK}{_flat(m.group(1) or m.group(2) or '')}\n", s)
    s = _HTML_LI.sub("\n- ", s)
    out: list[tuple[int, str, str]] = []
    for n, ln in enumerate(html_to_text(s).split("\n"), 1):
        ln = ln.strip()
        if not ln:
            continue
        if ln.startswith(_H_MARK):
            out.append((n, "heading", ln[len(_H_MARK):]))
        elif ln.startswith(_C_MARK):
            out.append((n, "caption", ln[len(_C_MARK):]))
        elif ln.startswith(_T_MARK):
            out.append((n, "table", ln[len(_T_MARK):]))
        elif is_caption_line(ln):  # 「**표 N.** …」 문단 — 원고 층과 같은 캡션 판정
            out.append((n, "caption", ln))
        else:
            out.append((n, "prose", ln))
    return out


_COVER_PROSE = ("tagline", "subtitle")


def _terms_rx(model: DocModel) -> re.Pattern | None:
    book = model.termbook
    # 독자 용어 목록(layer "reader", v1.14)은 가리지 않는다 — 문체 금지 꼴(V94)을 면제하는 길이 되면 안 된다
    names = sorted({t for t, row in (getattr(book, "terms", {}) or {}).items()
                    if getattr(row, "layer", "") != "reader"}, key=len, reverse=True)
    names = [t for t in names if len(t) > 1 or not re.match(r"[가-힣]", t)]  # 한 글자 핵심어는 가리지 않음
    return re.compile("|".join(re.escape(t) for t in names)) if names else None


def _names_rx(model: DocModel) -> re.Pattern | None:
    """참고문헌 제목(한글이 든 4자 이상) — 본문에 제목을 그대로 옮겨 쓴 자리는 고유 이름으로 본다."""
    titles = {str(r.get("title") or "").strip() for r in model.references or [] if isinstance(r, dict)}
    titles = sorted((t for t in titles if len(t) >= 4 and re.search(r"[가-힣]", t)), key=len, reverse=True)
    return re.compile("|".join(re.escape(t) for t in titles)) if titles else None


def sources(model: DocModel, *, keep_tables: bool) -> list[Source]:
    """층마다 글 덩이 — 원고(카드 또는 산문 파일) → 웹북 → 표지 → 추가."""
    trx, nrx = _terms_rx(model), _names_rx(model)
    kinds = ("prose", "heading", "caption") + (("table",) if keep_tables else ())
    out: list[Source] = []

    def mk(loc: str, kind: str, raw: str) -> Line:
        text, named = _clean(raw, trx, nrx)
        return Line(loc, kind, text, named)

    def md_source(layer: str, base_loc, raw: str, title: str | None = None) -> Source:
        lines = []
        if title:
            lines.append(mk(base_loc("표제"), "heading", title))
        lines += [mk(base_loc(n), k, t) for n, k, t in md_lines(raw) if k in kinds]
        return Source(layer, lines, raw, base_loc)

    if model.cards:
        for cid, key, title, body in model.card_items():
            out.append(md_source("원고", lambda n, c=cid, k=key: f"{c}|{k}:{n} (원고)", body, title))
    else:
        for tf in model.prose():
            if tf.rel.endswith("INDEX.md"):
                continue
            out.append(md_source("원고", lambda n, r=tf.rel: f"{r}:{n} (원고)", tf.text))
    om = model.output
    if om is not None:
        for page in om.pages:
            if page.url.rsplit("/", 1)[-1] in SKIP_PAGES:
                continue
            lines = [mk(f"웹북:{page.url}:{n}", k, t)
                     for n, k, t in html_lines(page.main_html) if k in kinds]
            out.append(Source("웹북", lines))
        if om.cover_texts:
            lines = [mk(f"표지:{om.cover_name}:{f}",
                        "prose" if f.split("[")[0] in _COVER_PROSE else "heading", t)
                     for f, t in om.cover_texts]
            out.append(Source("표지", lines))
        for tf in om.extra_texts:
            out.append(md_source("추가", lambda n, r=tf.rel: f"추가:{r}:{n}", tf.text))
        if om.deck is not None:  # 덱 화면 글(v1.12-h4, E23-1) — 발표자 노트·출처 줄은 빼고
            from techdoc_core.deck.checks import text_lines

            for sl in om.deck.slides:
                sid = str(sl.get("id", ""))
                lines = [mk(f"덱:{sid}:{field}", k, t) for field, k, t in text_lines(sl) if k in kinds]
                out.append(Source("덱", lines))
    return out


_KEEP = re.compile(r"[^가-힣A-Za-z0-9]+")


def _key(s: str) -> str:
    return _KEEP.sub("", s)


def _ctx(line: str, m: re.Match, width: int = 6) -> tuple[str, str]:
    """찾은 자리 앞뒤 글자(한글·영숫자만 세어 width자) — 인용 표기·문장부호·빈칸 차이를 넘어 같은 자리를 잇는다."""
    return _key(line[:m.start()])[-width:], _key(line[m.end():])[:width]


class _Dedup:
    """원고 지적은 모두 남기고 그 글을 기억, 출력 층 지적은 원고·앞 출력에 같은 글이 있으면 뺀다(F111)."""

    def __init__(self):
        self.seen: set = set()

    def keep(self, layer: str, key: tuple) -> bool:
        if layer == "원고":
            self.seen.add(key)
            return True
        if key in self.seen:
            return False
        self.seen.add(key)
        return True


# ── V93 용어 대장 대조 ──

_PARTICLES = ("은|는|이|가|을|를|의|에|에서|에게|에는|에도|에서는|에서도|에서의|에의|으로|로|으로는|로는|으로의|로의|"
              "로서|로써|와|과|와의|과의|도|만|까지|부터|처럼|보다|이다|이며|이고|이나|나|이란|란|이라는|라는|"
              "이라고|라고|들|들이|들을|들의|들은|들과|마다|별|인|입니다|이었다|였다|다|이므로|이면|면")


def _word_rx(words) -> re.Pattern | None:
    words = sorted(set(words), key=len, reverse=True)
    if not words:
        return None
    alt = "|".join(re.escape(w) for w in words)
    return re.compile(rf"(?<![가-힣A-Za-z0-9])({alt})(?=(?:{_PARTICLES})?(?![가-힣A-Za-z0-9]))")


def _unit_rx(units) -> tuple[re.Pattern | None, dict[str, str]]:
    canon = {v: u.canonical for u in units for v in u.variants if v and v != u.canonical}
    if not canon:
        return None, {}
    alt = "|".join(re.escape(v) for v in sorted(canon, key=len, reverse=True))
    return re.compile(rf"(?<=\d)\s?({alt})(?=(?:{_PARTICLES})?(?![A-Za-z가-힣0-9²³]))"), canon


def _ledger_skip_words(model: DocModel) -> set[str]:
    """standard 모드 외래어 변형 사전의 낱말 — PLG-CQ-terminology_inconsistencies가 센다(F111)."""
    if model.standard is None:
        return set()
    from techdoc_core.qc.legacy.doc_metrics import _KNOWN_VARIANTS

    return {v for vs in _KNOWN_VARIANTS.values() for v in vs}


def _v93_sample_book():
    from techdoc_core.terms import Rejected, Term, TermBook, Unit

    return TermBook(terms={"절": Term(term="절", meaning="장 아래 번호 단위",
                                     rejected=[Rejected(word="섹션")])},
                    units=[Unit(canonical="°C", variants=["도씨"])])


def _v93_sample(body: str) -> DocModel:
    m = sample_model(cards={"1.1": {"sections": {"s": {"body": body}}}})
    m.termbook = _v93_sample_book()
    return m


@gate("V93", samples=[
    Sample(_v93_sample("이 섹션에서는 기온 25도씨를 다룬다."), 2),
    Sample(_v93_sample("이 절에서는 기온 25°C와 섹션화 작업을 다룬다."), 0),
])
def v93_terms_ledger(model: DocModel) -> GateOutput:
    """용어 대장 대조 — 버린 동의어(뜻 한정은 기록만)·code 핵심어의 다른 뜻 정의·단위 변이 꼴."""
    errs = [e for e in model.terms_errors if e.startswith("용어 대장")]
    if errs:
        return GateOutput(1, [Finding("terms.yaml", e) for e in errs])
    book = model.termbook
    if book is None or not (book.terms or book.units):
        return GateOutput(0, [])
    std_skip = _ledger_skip_words(model)
    plain = {r.word: (t, r) for t in book.terms.values() for r in t.rejected
             if r.word not in std_skip}
    word_rx = _word_rx(plain)
    # 독자 용어 목록의 섞여 쓰이는 말(v1.14) — 판정에 넣지 않고 확인 목록으로만. 대장 버린 말과 겹치면 버린 말이 먼저
    variant_of = {v: t for t, vs in book.reader_variants.items() for v in vs
                  if v not in plain and v not in std_skip}
    variant_rx = _word_rx(variant_of)
    unit_rx, canon = _unit_rx(book.units)
    codes = {t.term: t for t in book.terms.values() if t.kind == "code"}
    code_tok = (re.compile(rf"(?<![A-Za-z0-9])(?:{'|'.join(re.escape(c) for c in codes)})(?![A-Za-z0-9])")
                if codes else None)
    dd = _Dedup()
    items: list[Finding] = []
    srcs = sources(model, keep_tables=True)
    for src in srcs:
        for ln in src.lines:
            for m in (word_rx.finditer(ln.text) if word_rx else ()):
                word = m.group(1)
                term, rej = plain[word]
                if not dd.keep(src.layer, ("w", word, _ctx(ln.text, m))):
                    continue
                if rej.only_in_sense:
                    items.append(Finding(ln.loc, f"뜻 한정 버린 말 「{word}」 — 「{rej.only_in_sense}」 뜻이면 "
                                                 f"「{term.term}」로 쓴다(확인 목록, PD-06)", RECORD_KIND))
                else:
                    mean = term_meaning(term)
                    items.append(Finding(ln.loc, f"버린 말 「{word}」 — 대장 핵심어 「{term.term}」로 쓴다"
                                                 + (f"(뜻: {mean})" if mean else "")))
            for m in (variant_rx.finditer(ln.text) if variant_rx else ()):
                word = m.group(1)
                if dd.keep(src.layer, ("rv", word, _ctx(ln.text, m))):
                    items.append(Finding(ln.loc, f"독자 용어 「{variant_of[word]}」와 섞여 쓰이는 말 「{word}」 — "
                                                 "같은 뜻이면 하나로 쓴다(확인 목록)", RECORD_KIND))
            for m in (unit_rx.finditer(ln.text) if unit_rx else ()):
                if dd.keep(src.layer, ("u", m.group(1), _ctx(ln.text, m))):
                    items.append(Finding(ln.loc, f"단위 「{m.group(1)}」 — 정본 꼴 「{canon[m.group(1)]}」로 쓴다"))
        if code_tok is not None and src.raw is not None:
            for line_no, token, defn in definitions(src.raw, code_tok):
                term = codes[token]
                if not term_meaning(term) or _same(code_norm(defn), code_norm(term.meaning)):
                    continue  # 뜻이 빈 기획서 행은 정의 대조를 하지 않는다(리뷰 I1)
                if dd.keep(src.layer, ("c", token, code_norm(defn))):
                    items.append(Finding(src.loc_of(line_no),
                                         f"코드 {token} — 대장의 뜻 「{term.meaning[:30]}」과 다른 정의 "
                                         f"「{defn[:30]}」"))
    return GateOutput(len(srcs), items)


# ── V109 용어 첫 풀이 (v1.13 Task 4, 검증 V-47) ──
# 용어 대장(기획서 8절 용어표 파생 — V-76, 없으면 terms.yaml 층) 핵심어가 장 안 첫 등장 문장에 풀이 없이 쓰이면
# 지적한다. 대장이 없으면 대상 없음 — 범용 추측은 하지 않는다(영문 대문자 약어는 V64 범용 규칙이 맡아 여기서
# 빼고, `kind: code` 핵심어는 V93 ③·V90 몫). 장 = 카드 id 첫 마디(카드가 없으면 렌더 트리 경로 2단, V64와 같은 묶음).
# 본문 문장만 본다(표제·표·캡션·인용·코드 밖). 풀이로 치는 것: 용어 뒤 괄호 풀이, 풀이 뒤 괄호 속 용어,
# 「~(이)란」·「~(이)라고 (한다|부른다)」, 「~은 …을 (말한다|뜻한다|가리킨다|일컫는다)」, 풀이 줄표·쌍점
# (「**용어** — 풀이」), 대장 뜻 낱말의 60% 이상이 그 문장에 있음(뜻을 풀어 쓴 정의 문장).

_V109_AFTER_PAREN = re.compile(r"^(?:\*\*|__)?\s*\((?!\s*REF)[^)]{2,}\)")
_V109_BEFORE_PAREN = re.compile(r"[가-힣A-Za-z][^()\n]{1,60}\(\s*$")
_V109_DEF = re.compile(r"^(?:\*\*|__)?(?:이란|란|(?:이)?라(?:\s?함은|고\s?(?:한다|부른다|하는|부르는))"
                       r"|(?:은|는)\s[^.!?\n]{2,120}?\s?(?:말한다|뜻한다|가리킨다|일컫는다|이른다)"
                       r"|\s*[—–:]\s)")  # noqa: RUF001 — 줄표(em·en)·쌍점
_V109_SENT = re.compile(r"(?<=[.!?])\s+")
_V109_TOKEN = re.compile(r"[가-힣A-Za-z0-9]{2,}")


def _v109_glossed(line: str, a: int, b: int, meaning: str) -> bool:
    before, after = line[:a], line[b:]
    if _V109_AFTER_PAREN.match(after) or _V109_DEF.match(after):
        return True
    if _V109_BEFORE_PAREN.search(before.rstrip("*_")) and re.match(r"\s*(?:\*\*|__)?\s*[),]", after):
        return True
    start = 0
    for m in _V109_SENT.finditer(line):  # 첫 등장이 든 문장
        if m.start() >= a:
            break
        start = m.end()
    end = next((m.start() for m in _V109_SENT.finditer(line) if m.start() >= b), len(line))
    sent = line[start:end]
    toks = [t for t in _V109_TOKEN.findall(meaning) if t not in line[a:b]]
    if len(toks) < 2:
        return False
    hit = sum(t in sent or (len(t) > 2 and t[:-1] in sent) for t in toks)
    return hit / len(toks) >= 0.6


def _v109_groups(model: DocModel) -> list[list[tuple[str, str]]]:
    """장마다 [(위치 머리, 글)] — 카드가 있으면 카드 id 첫 마디, 없으면 렌더 트리 경로(V64 범용 규칙과 같다)."""
    from techdoc_core.qc.card_text import card_texts
    from techdoc_core.qc.gates.notation import _abbr_chapter, _card_chapter, _nat

    style = (model.numbering or {}).get("section") or "arabic"
    if model.cards:
        by: dict[str, list[tuple[str, str]]] = {}
        for cid in sorted(model.cards, key=lambda c: _nat(str(c), style)):
            # 핵심요약은 본문을 줄인 상자 — 풀이는 본문 첫 등장에 둔다(요약 상자의 첫 등장은 세지 않는다)
            by.setdefault(_card_chapter(str(cid)), []).extend(
                (f"{cid}|{key}", body) for key, _t, body in card_texts(model.cards[cid])
                if key != "quick_summary")
        return [g for g in by.values() if g]
    texts = {tf.rel: tf.text for tf in model.prose() if not tf.rel.endswith("INDEX.md")}
    chapters: dict[str, list[str]] = {}
    for k in texts:
        chapters.setdefault(_abbr_chapter(k), []).append(k)
    return [[(k, texts[k]) for k in sorted(keys, key=lambda k: _nat(k, style))] for keys in chapters.values()]


def _v109_sample(body: str) -> DocModel:
    from techdoc_core.terms import Term, TermBook

    m = sample_model(cards={"1.1": {"sections": {"s": {"body": body}}}})
    m.termbook = TermBook(terms={"절": Term(term="절", meaning="장 아래 번호 단위"),
                                 "응답 시간": Term(term="응답 시간", meaning="요청을 보낸 뒤 첫 답이 올 때까지 걸린 시간")})
    return m


@gate("V109", samples=[
    Sample(_v109_sample("응답 시간이 길면 사용자가 떠난다."), 1),
    Sample(_v109_sample("응답 시간(요청을 보낸 뒤 첫 답이 올 때까지 걸린 시간)이 길면 사용자가 떠난다. "
                        "응답 시간을 잰다."), 0),
])
def v109_term_first_gloss(model: DocModel) -> GateOutput:
    """용어 첫 풀이 — 대장 용어가 장 안 첫 등장 문장에 풀이(괄호·「~(이)란」·정의 문장) 없이 쓰임(경고)."""
    if any(e.startswith("용어 대장") for e in model.terms_errors):
        return GateOutput(0, [])  # 대장을 읽지 못한 까닭은 V93이 알린다
    book = model.termbook
    if book is None or not book.terms:
        return GateOutput(0, [])
    from techdoc_core.qc.dicts import layers_key
    from techdoc_core.qc.gates.notation import ABBR_TOKEN, _generic_is_abbr

    is_abbr = _generic_is_abbr(layers_key(model))
    terms = {t.term: t for t in book.terms.values()
             if t.kind == "word" and len(t.term) > 1
             and not (ABBR_TOKEN.fullmatch(t.term) and is_abbr(t.term))}  # 약어는 V64(F111)
    rx = _word_rx(terms)
    if rx is None:
        return GateOutput(0, [])
    groups = _v109_groups(model)
    items: list[Finding] = []
    for units in groups:
        seen: set[str] = set()
        for head, text in units:
            for n, kind, raw in md_lines(text):
                if kind != "prose":
                    continue
                line = mask_inline(raw)
                for m in rx.finditer(line):
                    word = m.group(1)
                    if word in seen:
                        continue
                    seen.add(word)
                    mean = term_meaning(terms[word])
                    if _v109_glossed(line, m.start(1), m.end(1), mean):
                        continue
                    items.append(Finding(f"{head}:{n}", f"용어 「{word}」 장 첫 등장에 풀이 없음 — 처음 나오는 "
                                                        f"문장에 괄호 풀이나 「~(이)란」 정의를 붙인다"
                                                        + (f"(대장 뜻: {mean[:30]})" if mean else "")))
    return GateOutput(sum(len(g) for g in groups), items)


# ── V94 문체 금지 목록 ──


@lru_cache(maxsize=1)
def _core_style() -> tuple:
    from techdoc_core.bundles.loader import core_bundle_dir
    from techdoc_core.terms import STYLE_FILE, read_style_file

    return tuple(r for r in read_style_file(core_bundle_dir() / STYLE_FILE, "core")
                 if "서술형" not in r.off_in_narration)


def _v94_sample(body: str) -> DocModel:
    return sample_model(cards={"1.1": {"sections": {"s": {"body": body}}}})


@gate("V94", samples=[
    Sample(_v94_sample("설계에 있어서 중요한 점은 안전이다.\n\n시스템의 구조의 변화의 원인을 찾는다."), 2),
    Sample(_v94_sample("설계에서 중요한 점은 안전이다.\n\n| 설계에 있어서 |\n\n> 설계에 있어서"), 0),
])
def v94_style_prohibitions(model: DocModel) -> GateOutput:
    """문체 금지 목록(style.yaml) 대조 — 번역투·명사 나열·외래어·표기. 지적에 규칙 id·묶음·고쳐 쓰기."""
    errs = [e for e in model.terms_errors if e.startswith("문체")]
    if errs:
        return GateOutput(1, [Finding("style.yaml", e) for e in errs])
    rules = list(model.style_rules) if model.style_rules is not None else list(_core_style())
    owned = _ledger_skip_words(model)  # standard 모드 — PLG-CQ가 센다
    if model.termbook is not None:  # 대장이 버린 말로 적은 낱말 — V93이 센다
        owned |= set(model.termbook.rejected_index())
    rules = [r for r in rules if r.regex or r.pattern not in owned]
    # 규칙별 수준 — 문서 종류·설정 `extra.style.levels`가 규칙 level을 덮는다. 시범·기록만 규칙의 지적은
    # 확인 목록(엔진 records, 합계 밖)으로, 경고·막음 규칙의 지적은 게이트 수준으로 센다
    levels = ((model.extra or {}).get("style") or {}).get("levels") or {}
    side = {"시범": PILOT_KIND, "기록만": RECORD_KIND}
    kinds = {r.id: side.get(str(levels.get(r.id, r.level)), "") for r in rules}
    dd = _Dedup()
    items: list[Finding] = []
    srcs = sources(model, keep_tables=False)
    for src in srcs:
        for ln in src.lines:
            for r in rules:
                if ln.kind in r.skip_blocks:
                    continue
                for hit in r.find(ln.named if r.mask_names else ln.text):
                    if dd.keep(src.layer, (r.id, _key(hit))):
                        items.append(Finding(ln.loc, f"{r.id} {r.name} [{r.group}] 「{hit.strip()[:40]}」"
                                                     f" — {r.replace_hint}", kinds[r.id]))
    return GateOutput(len(srcs), items)
