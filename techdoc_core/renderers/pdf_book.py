"""책 조판 PDF — 웹북 HTML을 IR 순서로 이어 책 한 벌로 찍는다 (v1.12-d1, F90 · F84② · 설계 D5.4·G5).

방식은 웹북 인쇄다 — 화면판과 인쇄판이 같은 글이다.

1. 쪽 잇기: 웹북 쪽마다 `<main class="article">`만 떼어(경로 막대·이전/다음 제외) IR 순서로 잇는다.
   쪽 안 id는 `p<쪽 번호>-` 접두로 겹치지 않게 하고, 다른 쪽으로 가는 링크는 그 쪽 앵커로, 그림 같은
   자원은 절대 URI로 바꾼다(인쇄용 HTML은 따로 둔다).
2. 쪽 구성: 문서 종류 프로필(`bundles/kinds/<kind>/pdf_profile.yaml`)이 장 시작 면(any|odd)·부 간지·
   책 꼴 빈 쪽·분권을 정한다. 기본 tech_report는 빈 쪽·간지가 없다(E18 8). 판면·글자 크기·여백은 토큰
   (`print.*`)에서만 — 머리글·쪽번호는 CSS `@page` 여백 상자(Chromium 131+)가 찍는다.
3. 두 번 인쇄: 1회차에서 단위(표제지·차례·간지·장)가 떨어진 쪽을 PDF 이름 목적지로 재고, 홀수 시작이
   필요한 단위 앞에 빈 쪽을 넣고 차례 쪽번호를 채워 2회차를 찍는다. 분권 지점도 1회차 쪽 수로 정한다
   (부 경계 → 작은 쪽이 30% 미만이면 장 경계). 상한으로 글을 자르지 않고 나눌 자리만 정한다.
4. 후처리(pypdf): 책갈피 3단(부·장·절) · PageLabels(앞붙이 로마 숫자) · `/PageLayout /TwoPageRight` ·
   제목·지은이·날짜 메타(입력에서 온 값만 — 없으면 칸을 두지 않음, V-13). 차례 링크는 Chromium이 낸다.
5. 조립 뒤 실측(`PdfReport`): 본문 글자 크기 최빈값·비율, Type3 글꼴, 제목 메타, 책갈피·링크 수,
   장 시작 면 위반, 빈 쪽, 합성 기울임(P21), 잘린 글자(P01 — 인쇄 전 넘침 상자 실측), 판면 채움 미만 쪽.
6. 그림 실측 배치(v1.12-d3, F91): 1회차에서 그림(mermaid·차트)마다 인쇄된 최소 글자 pt를 재서
   흐름, 아니면 한 쪽·90° 돌림 가운데 하한(`print.size.min`)을 지키는 자리(둘 다 되면 바로 선 한 쪽)에
   둔다(`measure.place_figures`, 어디서도 못 지키면 글자가 가장 크게 나오는 자리 — v1.14 V-96). `print.size.small` 미만 그림은 목록(`figures_below_small`, 측정).
   그래도 미달이면 줄이지 않고 그대로 둔 채 `figures_below_min` 실패(렌더 종료 1). 쪼개기 없음.
7. 넓은 표(검증 V-01): 1회차에서 판면보다 넓은 표를 재서 그 표만 캡션과 함께 90° 돌린 한 쪽에, 돌려도
   안 들어가면 그 표만 칸 안 끊기(경고). 돌림은 도표를 다 그린 뒤에 붙인다(V-02). 책 전체를 줄이지 않는다.
8. 지적 등급(검증 V-03): `PdfReport.blocking()`(배포 막음) · `failures()`(Q8-064 실패) · `warnings()`.

LLM 호출 0회·결정론적(같은 입력 → 같은 메타·같은 쪽 구성). 원본·배포본 두 벌은 d2(`pdf_release`).
"""
from __future__ import annotations

import hashlib
import html as _html
import json
import math
import posixpath
import re
import shutil
from collections import Counter
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timezone
from itertools import pairwise
from pathlib import Path
from urllib.parse import unquote

import yaml

from techdoc_core.design.fonts import FONT_DIR, body_font_face_css
from techdoc_core.design.tokens import Tokens
from techdoc_core.render.docmeta import DocMeta, parse_date_parts, source_date_epoch
from techdoc_core.render.ir import IRBook
from techdoc_core.render.measure import (
    FIG_PAGE_FILL,
    below_min,
    below_small,
    place_figures,
    place_tables,
)
from techdoc_core.renderers.markdown_tree import safe_dirname, series_key_of
from techdoc_core.renderers.webbook import (
    _MATHJAX_CONFIG,
    _MATHJAX_FILE,
    ASSETS_DIR,
    VENDOR_DIR,
    _asset_text,
    _css,
    _plain,
    mermaid_config_js,
)
from techdoc_core.renderers.webbook_md2html import has_math

PROFILE_SCHEMA = "techdoc-pdf-profile/1"
PROFILE_FILE = "pdf_profile.yaml"
DEFAULT_KIND = "tech_report"
REPORT_NAME = "pdf_report.json"
PRINT_CSS = "print.css"
REFERENCES_URL = "references.html"
MIN_CHROMIUM = 131  # CSS @page 여백 상자(머리글·쪽번호) 지원 판
MIN_SHARE = 0.30  # 분권 — 부 경계로 나눴을 때 작은 쪽이 이보다 작으면 장 경계
_PT_PER_PX = 0.75
_MAX_PASSES = 3
_FRONT_PAGE = "tdf"  # 앞붙이(로마 숫자 쪽번호)
_FRONT_BARE = "tdfb"  # 앞붙이 맨 쪽(반표제지·표제지·빈 쪽 — 쪽번호·머리글 없음)
_BODY_BARE = "tdb"  # 본문 맨 쪽(간지·빈 쪽 — 쪽수는 세되 찍지 않음)
_BACK_PAGE = "tdr"  # 뒷붙이(참고문헌)
_PROFILE_KEYS = {"schema", "chapter_start", "dividers", "volume_max_pages", "blank_pages",
                 "layout_rules", "fill_min", "recto_level", "even_total_pages"}
RECTO_LEVELS = ("part", "chapter", "none")


class PdfBookError(RuntimeError):
    """책 조판 PDF를 만들 수 없다(입력·판 오류) — 조용히 다른 길로 가지 않는다."""


class PdfUnavailableError(PdfBookError):
    """Playwright·chromium이 없어 인쇄할 수 없다."""


# ── 문서 종류 프로필 ─────────────────────────────────────────────
@dataclass(frozen=True)
class PdfProfile:
    kind: str = DEFAULT_KIND
    chapter_start: str = "any"  # any | odd — 홀수(오른쪽) 시작을 쓰는가
    # 홀수 시작을 거는 단위: part(간지·부 첫 장) | chapter(독자가 보는 장 — routing `chapters` 층
    # 라벨이 있으면 그 첫 쪽, 없으면 부) | none. IR 장(카드 묶음)마다 걸면 빈 쪽이 절반 가까이 된다.
    recto_level: str = "none"
    dividers: bool = False
    volume_max_pages: int | None = None
    blank_pages: bool = False
    layout_rules: tuple[str, ...] = ()
    fill_min: float | None = None
    # 총 쪽 수를 짝수로 — 인쇄 접지 단위. 모자라면 끝에 빈 쪽 1장(PdfReport.even_pad에 기록)
    even_total_pages: bool = False


def read_pdf_profile(path: Path | str) -> dict:
    """프로필 파일 한 개 → 검증된 dict(적힌 키만). 형식이 틀리면 ValueError."""
    path = Path(path)
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError) as e:
        raise ValueError(f"PDF 프로필을 읽지 못함: {path} — {e}") from e
    if not isinstance(raw, dict) or raw.get("schema") != PROFILE_SCHEMA:
        raise ValueError(f"{path.name}: schema는 {PROFILE_SCHEMA}여야 함")
    extra = set(raw) - _PROFILE_KEYS
    if extra:
        raise ValueError(f"{path.name}: 모르는 키 {sorted(extra)}")
    out = {k: v for k, v in raw.items() if k != "schema"}
    if "chapter_start" in out and out["chapter_start"] not in ("any", "odd"):
        raise ValueError(f"{path.name}: chapter_start는 any 또는 odd ({out['chapter_start']!r})")
    if "recto_level" in out and out["recto_level"] not in RECTO_LEVELS:
        raise ValueError(f"{path.name}: recto_level은 {'·'.join(RECTO_LEVELS)} 중 하나 "
                         f"({out['recto_level']!r})")
    for key in ("dividers", "blank_pages", "even_total_pages"):
        if key in out and not isinstance(out[key], bool):
            raise ValueError(f"{path.name}: {key}는 true/false")
    vmax = out.get("volume_max_pages")
    if vmax is not None and (isinstance(vmax, bool) or not isinstance(vmax, int) or vmax < 1):
        raise ValueError(f"{path.name}: volume_max_pages는 1 이상 정수 또는 null")
    rules = out.get("layout_rules")
    if rules is not None:
        if not isinstance(rules, list) or not all(isinstance(r, str) for r in rules):
            raise ValueError(f"{path.name}: layout_rules는 규칙 번호 목록")
        out["layout_rules"] = tuple(rules)
    fill = out.get("fill_min")
    if fill is not None and (isinstance(fill, bool) or not isinstance(fill, (int, float))
                             or not 0 < fill < 1):
        raise ValueError(f"{path.name}: fill_min은 0과 1 사이 수 또는 null")
    return out


def _kinds_dir() -> Path:
    return Path(__file__).resolve().parents[2] / "bundles" / "kinds"


def load_pdf_profile(kind: str | None = None, *, config=None) -> PdfProfile:
    """문서 종류 프로필 겹쳐 읽기 — 문서 종류 → 분야 → 시리즈(각 층 폴더의 `pdf_profile.yaml`).

    kind가 없으면 설정 `kind`, 그것도 없으면 tech_report. 그 종류에 프로필 파일이 없으면 tech_report 것.
    """
    layers: list[Path] = []
    if config is not None:
        from techdoc_core.qc.config import kind_dir

        kind = kind or config.kind
        kdir = kind_dir(config) if kind == config.kind else _kinds_dir() / kind
        layers.append(kdir / PROFILE_FILE)
        layers += [d / PROFILE_FILE for d in (config.domain, config.series) if d]
    else:
        kind = kind or DEFAULT_KIND
        layers.append(_kinds_dir() / kind / PROFILE_FILE)
    if not layers[0].is_file():
        layers[0] = _kinds_dir() / DEFAULT_KIND / PROFILE_FILE
    merged: dict = {}
    for p in layers:
        if p.is_file():
            merged.update(read_pdf_profile(p))
    return PdfProfile(kind=kind, **merged)


# ── 쪽 잇기 ──────────────────────────────────────────────────────
@dataclass
class PageBody:
    url: str
    idx: int
    body: str
    title: str
    sections: list[tuple[str, str]] = field(default_factory=list)
    # PDF에서 뗀 로컬 파일 링크(웹북 기준 상대 경로) — 글은 남긴다(검증 V-05)
    dropped_links: list[str] = field(default_factory=list)


_MAIN_RE = re.compile(r'<main class="article" id="main">\n?(.*?)\n?</main>', re.S)
_PAGER_RE = re.compile(r'\n?<nav class="pager">.*?</nav>', re.S)
_ID_RE = re.compile(r'(\sid=")([^"]+)(")')
_URL_RE = re.compile(r'(\s(?:src|href|xlink:href)=")([^"]*)(")')
_CSS_URL_RE = re.compile(r"url\(#([^)\s]+)\)")
_ARIA_RE = re.compile(r'(\saria-(?:labelledby|describedby)=")([^"]+)(")')
_H1_RE = re.compile(r"<h1\b[^>]*>(.*?)</h1>", re.S)
_H2_RE = re.compile(r'<h2 id="([^"]+)"[^>]*>(.*?)</h2>', re.S)
_EXTERNAL = ("http:", "https:", "data:", "mailto:", "javascript:", "file:")


def page_urls_for(webbook_dir: Path, ir: IRBook) -> list[str]:
    """IR 장 순서 → 웹북 쪽 주소. 편집된 md에서 온 장은 원래 트리 경로, 카드 장은 `<부 폴더>/<장 id>.html`."""
    urls = []
    for ch in ir.chapters():
        if ch.source:
            urls.append(Path(ch.source).with_suffix(".html").as_posix())
            continue
        found = sorted(p.relative_to(webbook_dir).as_posix()
                       for p in webbook_dir.glob(f"*/{safe_dirname(ch.id)}.html"))
        if len(found) != 1:
            raise PdfBookError(f"장 {ch.id}의 웹북 쪽을 하나로 찾지 못함: {found or '없음'} "
                               f"(page_urls를 넘기거나 웹북을 다시 만들 것)")
        urls.append(found[0])
    return urls


def collect_pages(webbook_dir: Path | str, urls: list[str]) -> list[PageBody]:
    """웹북 쪽들 → 인쇄용 본문 조각(쪽 접두 id·쪽 앵커 링크·절대 URI 자원)."""
    root = Path(webbook_dir)
    index = {u: i for i, u in enumerate(urls)}
    out = []
    for i, url in enumerate(urls):
        path = root / url
        if not path.is_file():
            raise PdfBookError(f"웹북 쪽이 없음: {path}")
        m = _MAIN_RE.search(path.read_bytes().decode("utf-8"))
        if not m:
            raise PdfBookError(f"본문 경계(<main class=\"article\">)를 찾지 못함: {url}")
        body = _PAGER_RE.sub("", m.group(1))
        dropped: list[str] = []
        body = _rewrite(body, i, url, index, root, dropped)
        h1 = _H1_RE.search(body)
        title = _plain(h1.group(1)) if h1 else Path(url).stem
        sections = [(hid, _plain(inner)) for hid, inner in _H2_RE.findall(body)]
        out.append(PageBody(url, i, body, title, sections, dropped))
    return out


def _tag_of(text: str, pos: int) -> str:
    """`pos`(속성 자리)를 품은 태그 이름(소문자). 못 찾으면 빈 글."""
    lt = text.rfind("<", 0, pos)
    m = re.match(r"<([A-Za-z][\w:-]*)", text[lt:lt + 40]) if lt >= 0 else None
    return m.group(1).lower() if m else ""


def _rewrite(body: str, idx: int, url: str, index: dict[str, int], root: Path,
             dropped: list[str] | None = None) -> str:
    """쪽 본문 → 인쇄용. 자원(`src`·`<image>`)은 절대 URI로 불러오게 하고, 독자가 누르는 링크(`<a>`)가
    로컬 파일(HTML 쪽 밖)을 가리키면 링크를 떼고 글만 남긴다 — PDF 링크로 굳으면 만든 사람의 폴더
    경로(`file:///C:/Users/<계정>/…`)가 배포물에 박힌다(검증 V-05). 뗀 것은 `dropped`(웹북 기준 상대 경로)."""
    ids = {m[1] for m in _ID_RE.findall(body)}
    pre = f"p{idx}-"
    body = _ID_RE.sub(lambda m: f"{m.group(1)}{pre}{m.group(2)}{m.group(3)}", body)
    body = _CSS_URL_RE.sub(lambda m: f"url(#{pre}{m.group(1)})" if m.group(1) in ids
                           else m.group(0), body)
    body = _ARIA_RE.sub(lambda m: m.group(1) + " ".join(pre + t if t in ids else t
                                                        for t in m.group(2).split()) + m.group(3),
                        body)
    base = posixpath.dirname(url)

    def fix(m: re.Match) -> str:
        attr, target = m.group(1), m.group(2)
        is_anchor = _tag_of(m.string, m.start()) == "a"
        if is_anchor and target.lower().startswith("file:"):  # 원고에 박힌 절대 파일 주소 — 경로는 적지 않는다
            if dropped is not None:
                dropped.append("file:" + posixpath.basename(unquote(target).rstrip("/")))
            return ""
        if not target or target.lower().startswith(_EXTERNAL):
            return m.group(0)
        if target.startswith("#"):
            frag = target[1:]
            return f'{attr}#{pre}{frag}"' if frag in ids else m.group(0)
        path, _, frag = target.partition("#")
        rel = posixpath.normpath(posixpath.join(base, unquote(path)))
        if rel.endswith(".html"):
            if rel not in index:
                return ""  # 책 밖 쪽(표지·목차) — 링크를 떼고 글은 둔다
            j = index[rel]
            return f'{attr}#p{j}-{frag}"' if frag else f'{attr}#pg-{j}"'
        if is_anchor:  # 로컬 파일 링크(첨부 내려받기 등) — 있든 없든 PDF에는 싣지 않는다(V-05)
            if dropped is not None:
                dropped.append(rel)
            return ""
        return f'{attr}{(root / rel).resolve().as_uri()}"'

    return _URL_RE.sub(fix, body)


# ── 쪽 구성 단위 ─────────────────────────────────────────────────
@dataclass
class Unit:
    key: str  # HTML id = PDF 이름 목적지
    kind: str  # halftitle | title | toc | part | chap | back
    title: str
    recto: bool
    front: bool
    page: int | None = None  # 쪽 본문 번호(chap·back)
    part: int | None = None


def plan_units(ir: IRBook, pages: list[PageBody], profile: PdfProfile, title: str,
               *, back: PageBody | None = None) -> list[Unit]:
    """IR(부·장 순서)·프로필 → 쪽 구성 단위 목록. 간지·반표제지는 프로필이 켤 때만.

    홀수 시작(`chapter_start: odd`)은 `recto_level` 단위에만 건다 — part: 간지(없으면 부 첫 장)·뒷붙이,
    chapter: 그것에 더해 독자가 보는 장(routing `chapters` 층 라벨, IR `front_matter.chapter_labels`)의
    첫 쪽. IR 장(카드 묶음)은 쪽 단위일 뿐 장이 아니므로 그 자체로는 홀수 시작을 걸지 않는다.
    """
    odd = profile.chapter_start == "odd"
    level = profile.recto_level if odd else "none"
    on_part = level in ("part", "chapter")
    labels = (ir.front_matter or {}).get("chapter_labels") or {}
    units = []
    if profile.blank_pages:
        units.append(Unit("u-halftitle", "halftitle", title, True, True))
    units.append(Unit("u-title", "title", title, profile.blank_pages, True))
    units.append(Unit("u-toc", "toc", "차례", profile.blank_pages, True))
    n = 0
    for pi, part in enumerate(ir.parts):
        if profile.dividers:
            units.append(Unit(f"u-part-{pi + 1}", "part", part.label or part.id, on_part, False,
                              part=pi))
        last_chapter = None
        for ci, ch in enumerate(part.chapters):
            pg = pages[n]
            key = series_key_of(ch.id, 1)
            chapter_start = level == "chapter" and key in labels and key != last_chapter
            part_start = on_part and ci == 0 and not profile.dividers
            last_chapter = key
            units.append(Unit(f"pg-{pg.idx}", "chap", pg.title, chapter_start or part_start, False,
                              page=pg.idx, part=pi))
            n += 1
    if back is not None:
        units.append(Unit(f"pg-{back.idx}", "back", back.title or "참고문헌", on_part, False,
                          page=back.idx))
    return units


def place_blanks(units, first: dict[str, int]) -> tuple[list[str], dict[str, int]]:
    """(단위 키, 오른쪽 시작 여부) 차례 · 1회차 시작 쪽(0부터) → (앞에 빈 쪽을 둘 키, 최종 시작 쪽).

    PDF 홀수 쪽(1부터) = 오른쪽. 빈 쪽 하나는 그 뒤 단위를 모두 한 쪽씩 민다.
    """
    blanks: list[str] = []
    final: dict[str, int] = {}
    shift = 0
    for key, recto in units:
        p = first[key] + shift
        if recto and p % 2 == 1:
            blanks.append(key)
            shift += 1
            p += 1
        final[key] = p
    return blanks, final


def split_volumes(chapters: list[tuple[str, str, int]], *, total_pages: int,
                  max_pages: int | None, min_share: float = MIN_SHARE) -> tuple[list[int], str]:
    """분권 지점 — chapters: [(부 키, 장 키, 시작 쪽)] 차례. → (나눌 장 위치 목록, 경계 종류 「부」·「장」).

    권 수 = ceil(쪽 수 / 상한). 두 권이면 반에 가장 가까운 부 경계, 그 작은 쪽이 min_share 미만이면 장 경계.
    세 권 이상이면 k/n 지점에 가장 가까운 장 경계. 상한이 없거나 넘지 않으면 나누지 않는다.
    """
    if not max_pages or total_pages <= max_pages or len(chapters) < 2:
        return [], ""
    n = math.ceil(total_pages / max_pages)
    starts = [c[2] for c in chapters]

    def nearest(cands: list[int], target: float, after: int = 0) -> int | None:
        pool = [i for i in cands if i > after]
        return min(pool, key=lambda i: (abs(starts[i] - target), i)) if pool else None

    part_cuts = [i for i in range(1, len(chapters)) if chapters[i][0] != chapters[i - 1][0]]
    chap_cuts = list(range(1, len(chapters)))
    if n == 2:
        c = nearest(part_cuts, total_pages / 2)
        if c is not None and min(starts[c], total_pages - starts[c]) / total_pages >= min_share:
            return [c], "부"
        c = nearest(chap_cuts, total_pages / 2)
        return ([c], "장") if c is not None else ([], "")
    cuts: list[int] = []
    last = 0
    for k in range(1, n):
        c = nearest(chap_cuts, total_pages * k / n, last)
        if c is None:
            break
        cuts.append(c)
        last = c
    return cuts, "장"


# ── 인쇄용 HTML ──────────────────────────────────────────────────
def _css_str(s: str) -> str:
    return '"' + re.sub(r"\s+", " ", s).replace("\\", "\\\\").replace('"', '\\"') + '"'


def _boxes_none() -> str:
    return "".join(f"@{b}{{content:none}}" for b in
                   ("top-left", "top-center", "top-right", "bottom-left", "bottom-center",
                    "bottom-right"))


def page_css(t: Tokens, units: list[Unit], title: str) -> str:
    """@page 판면 — 크기·거울 여백·머리글·쪽번호(여백 상자). 값은 토큰에서만."""
    w, h = t.css("print.page.width"), t.css("print.page.height")
    top, bottom = t.css("print.page.margin.top"), t.css("print.page.margin.bottom")
    inner, outer = t.css("print.page.margin.inner"), t.css("print.page.margin.outer")
    mirror = bool(t.get("print.page.mirror"))
    left_l, left_r = (outer, inner) if mirror else (inner, outer)
    font = f"font-family:{t.css('font.body')};color:{t.css('color.print.grey')}"
    folio = f"{font};font-size:{t.css('print.size.folio')}"
    head = f"{font};font-size:{t.css('print.size.running_head')}"
    fl, fr = ("bottom-left", "bottom-right") if mirror else ("bottom-center", "bottom-center")
    rules = [
        f"@page{{size:{w} {h};margin:{top} {outer} {bottom} {inner}}}",
        f"@page :left{{margin-left:{left_l};margin-right:{left_r};"
        f"@{fl}{{content:counter(page);{folio}}}"
        f"@top-left{{content:{_css_str(title)};{head}}}}}",
        f"@page :right{{margin-left:{inner};margin-right:{outer};"
        f"@{fr}{{content:counter(page);{folio}}}}}",
        f"@page {_FRONT_PAGE}{{counter-increment:page 0 fpage 1}}",
        f"@page {_FRONT_PAGE}:left{{@top-left{{content:none}}"
        f"@{fl}{{content:counter(fpage,lower-roman);{folio}}}}}",
        f"@page {_FRONT_PAGE}:right{{@{fr}{{content:counter(fpage,lower-roman);{folio}}}}}",
        f"@page {_FRONT_BARE}{{counter-increment:page 0 fpage 1;{_boxes_none()}}}",
        f"@page {_BODY_BARE}{{{_boxes_none()}}}",
        f"@page {_BACK_PAGE}:right{{@top-right{{content:{_css_str('참고문헌')};{head}}}}}",
        f".pn-{_FRONT_PAGE}{{page:{_FRONT_PAGE}}}",
        f".pn-{_FRONT_BARE}{{page:{_FRONT_BARE}}}",
        f".pn-{_BODY_BARE}{{page:{_BODY_BARE}}}",
        f".pn-{_BACK_PAGE}{{page:{_BACK_PAGE}}}",
    ]
    for u in units:
        if u.kind == "chap":
            name = f"c{u.page}"
            rules.append(f"@page {name}:right{{@top-right{{content:{_css_str(u.title)};{head}}}}}")
            rules.append(f".pn-{name}{{page:{name}}}")
    if units:
        # 문서 뿌리의 쪽 이름이 마지막 단위와 다르면 Chromium이 끝에 빈 쪽을 하나 더 만든다
        rules.append(f"body{{page:{_page_name(units[-1])}}}")
    return "\n".join(rules) + "\n"


def _page_name(u: Unit) -> str:
    return {"halftitle": _FRONT_BARE, "title": _FRONT_BARE, "toc": _FRONT_PAGE,
            "part": _BODY_BARE, "back": _BACK_PAGE}.get(u.kind, f"c{u.page}")


_BOOT = "<script>\n" + mermaid_config_js() + """\
window.__tdDone = false;
// mermaid는 기본(startOnLoad)으로 load 때 스스로 자기 기본 글꼴·크기로 그린다 — 먼저 끄고 아래에서
// 토큰 글꼴·크기로 그린다(F91: 그림 글자는 본문 글꼴 토큰)
if (window.mermaid) { window.mermaid.initialize({startOnLoad: false}); }
window.addEventListener('load', async function () {
  document.querySelectorAll('details').forEach(function (d) { d.open = true; });
  try {
    if (window.mermaid && document.querySelector('pre.mermaid')) {
      var cs = getComputedStyle(document.documentElement);
      var small = parseFloat(cs.getPropertyValue('--tok-print-size-small'));
      var min = parseFloat(cs.getPropertyValue('--tok-print-size-min'));
      var size = isFinite(small) ? (Math.max(small, isFinite(min) ? min : small) * 4 / 3) + 'px' : '';
      // 웹북과 같은 공용 설정(assets/mermaid-config.js) — 도표 종류별(간트·시퀀스·파이·여정 등) 글꼴·크기 키까지
      window.mermaid.initialize(window.tdMermaidConfig(
        cs.getPropertyValue('--tok-font-body').trim(), size, 'neutral'));
      await window.mermaid.run({querySelector: 'pre.mermaid', suppressErrors: true});
    }
  } catch (e) { window.__tdFigMsg = String((e && e.message) || e).split('\\n')[0]; }
  // 못 그린 도표 — 원문이 그대로 찍히므로 조용히 넘기지 않고 자리를 남긴다(PdfReport.figure_errors)
  window.__tdFigErrors = [];
  document.querySelectorAll('pre.mermaid').forEach(function (pre, i) {
    var svg = pre.querySelector('svg');
    var bad = !svg || svg.getAttribute('aria-roledescription') === 'error' ||
              /Syntax error/i.test(pre.textContent || '');
    if (!bad) return;
    var pg = pre.closest('[id^="pg-"]');
    window.__tdFigErrors.push({page: pg ? pg.id : '', index: i + 1, kind: 'mermaid',
                               message: window.__tdFigMsg || '도표를 그리지 못함',
                               source: (pre.textContent || '').trim().split('\\n')[0].slice(0, 60)});
  });
  try { if (window.MathJax && MathJax.startup) { await MathJax.startup.promise; } } catch (e) {}
  if (document.fonts && document.fonts.ready) { await document.fonts.ready; }
  // 돌림은 그린 뒤에(검증 V-02) — mermaid는 HTML 마디 글 상자를 화면 좌표로 재므로, 처음부터 돌린 상자
  // 안에서 그리면 폭·높이가 뒤바뀌어 foreignObject가 한 줄 높이 폭이 되고 글이 잘린다
  document.querySelectorAll('[data-td-rot]').forEach(function (e) {
    e.classList.add(e.getAttribute('data-td-rot'));
  });
  window.__tdDone = true;
});
</script>"""

# P01 — ① 인쇄 매체에서 넘침을 숨기는 상자(overflow가 visible이 아님) 안 글이 상자보다 크면 잘린 글자(clip).
# ② 판면(뷰포트 = 판면 폭)보다 오른끝이 넘는 요소 가운데 가장 바깥 것(wide) — 하나라도 있으면 Chromium이
# 문서 전체를 같은 배율로 줄여 찍고(최대 1.5배) 넘는 몫은 쪽 밖으로 잘린다(검증 V-01). 넘침을 숨기는 상자 안
# 요소는 문서 폭을 키우지 않으므로 ①에 맡긴다. ③ 문서 폭 자체가 넘으면 축소 요약 한 줄(page).
_OVERFLOW_JS = """(tol) => {
  const out = [];
  const d = document.documentElement;
  const W = d.clientWidth;
  const sel = e => e.tagName.toLowerCase() +
    (e.classList && e.classList.length ? '.' + Array.from(e.classList).join('.') : '');
  const pageOf = e => { const pg = e.closest('[id^="pg-"]'); return pg ? pg.id : ''; };
  const wide = new Map();
  // 문서 폭이 판면 안이면 넓은 요소는 없다 — 줄 바꾼 인라인(인용·주소)의 경계 상자가 줄 끝까지 닿는 것을
  // 넘침으로 잘못 보지 않게, 인라인은 줄 조각(getClientRects)마다 오른끝을 본다
  const docWide = d.scrollWidth > W + tol;
  document.querySelectorAll('.unit *').forEach(e => {
    if (e.closest('.td-dests')) return;
    if (docWide && !(e instanceof SVGElement && !(e instanceof SVGSVGElement))) {
      const r = e.getBoundingClientRect();
      const right = Math.max(0, ...Array.from(e.getClientRects(), q => q.right));
      if (r.width > 0 && right > W + Math.max(tol, 1)) wide.set(e, r);
    }
    if (!(e instanceof HTMLElement)) return;
    const cs = getComputedStyle(e);
    const cx = cs.overflowX !== 'visible', cy = cs.overflowY !== 'visible';
    if (!cx && !cy) return;
    const over = (cx && e.scrollWidth > e.clientWidth + tol) || (cy && e.scrollHeight > e.clientHeight + tol);
    if (!over || !(e.textContent || '').trim()) return;
    out.push({kind: 'clip', selector: sel(e), page: pageOf(e), text: e.textContent.trim().slice(0, 40),
              scroll_w: e.scrollWidth, client_w: e.clientWidth});
  });
  wide.forEach((r, e) => {
    if (e.parentElement && wide.has(e.parentElement)) return;  // 가장 바깥 넘친 요소만
    for (let a = e.parentElement; a && a !== d; a = a.parentElement) {  // 넘침을 숨기는 상자 안이면 ①
      if (a instanceof HTMLElement && getComputedStyle(a).overflowX !== 'visible') return;
    }
    out.push({kind: 'wide', selector: sel(e), page: pageOf(e),
              text: (e.textContent || '').trim().replace(/\\s+/g, ' ').slice(0, 40),
              width: Math.round(r.width), right: Math.round(r.right),
              scroll_w: Math.round(r.right), client_w: W});
  });
  if (d.scrollWidth > W + tol)
    out.push({kind: 'page', selector: 'html', page: '', text: '쪽 폭 초과', scroll_w: d.scrollWidth, client_w: W});
  return out;
}"""

# 표 실측(검증 V-01) — 판면보다 넓은 표마다 폭, 그리고 판면을 눕힌 상자(폭 box)에 넣었을 때의 폭·높이
# (캡션·여백 포함). 상자 폭은 잠깐 바꿨다가 되돌린다. 1회차(흐름)에서만 잰다.
_TABLE_JS = """([W, box, tol]) => {
  const out = [];
  const outer = e => { const r = e.getBoundingClientRect(), cs = getComputedStyle(e);
    return r.height + parseFloat(cs.marginTop) + parseFloat(cs.marginBottom); };
  document.querySelectorAll('[data-td-tbl]').forEach(w => {
    const t = w.querySelector('table');
    if (!t) return;
    const r = t.getBoundingClientRect();
    if (!(r.right > W + tol || t.scrollWidth > w.clientWidth + tol)) return;
    const pg = w.closest('[id^="pg-"]');
    // 제 캡션만(wrap_tables와 같은 규칙) — 앞 캡션, 없으면 다음 표의 앞 캡션이 아닌 뒤 캡션
    const isCap = c => c && c.classList.contains('caption');
    const isTbl = c => c && c.classList.contains('table-wrap');
    const prev = w.previousElementSibling, next = w.nextElementSibling;
    let cap = 0;
    if (isCap(prev)) cap = outer(prev);
    else if (isCap(next) && !isTbl(next.nextElementSibling)) cap = outer(next);
    const old = w.style.cssText;
    w.style.width = box + 'px';
    const rr = t.getBoundingClientRect();
    const rot_w = Math.max(rr.width, t.scrollWidth), rot_h = outer(w) + cap;
    w.style.cssText = old;
    out.push({table: w.getAttribute('data-td-tbl'), unit: pg ? pg.id : '',
              width: Math.round(Math.max(r.width, t.scrollWidth)), rot_w: Math.round(rot_w * 10) / 10,
              rot_h: Math.round(rot_h * 10) / 10, text: (t.textContent || '').trim().replace(/\\s+/g, ' ').slice(0, 40)});
  });
  return out;
}"""


# 그림 실측(F91) — 감싼 그림마다 인쇄된 최소 글자(pt, 돌림·배율 포함 CTM), 내용 크기(viewBox x 배율),
# 캡션 등 나머지 높이, 글자에 실제로 걸린 글꼴 목록. 1회차(흐름)와 마지막 인쇄 모두 잰다.
_FIG_JS = """() => {
  const pt = (px) => Math.round(px * 75) / 100;
  const out = [];
  document.querySelectorAll('[data-td-fig]').forEach(w => {
    const r = {fig: w.getAttribute('data-td-fig'), min_pt: null, w_pt: 0, h_pt: 0, cap_h_pt: 0,
               fonts: [], text_pt: [], clipped: []};
    const pg = w.closest('[id^="pg-"]');
    r.unit = pg ? pg.id : '';
    const svg = w.querySelector('svg');
    if (!svg || svg.getAttribute('aria-roledescription') === 'error') { out.push(r); return; }
    // 잘린 그림 글(검증 V-02) — foreignObject 안 첫 글 상자가 foreignObject 크기(속성, 사용자 단위)보다 크면
    // 넘친 몫은 찍히지 않는다. 변형(돌림·배율)과 무관한 레이아웃 크기끼리 비교한다.
    svg.querySelectorAll('foreignObject').forEach(fo => {
      const inner = fo.firstElementChild;
      const fw = parseFloat(fo.getAttribute('width')), fh = parseFloat(fo.getAttribute('height'));
      if (!inner || !(inner.textContent || '').trim() || !isFinite(fw) || !isFinite(fh)) return;
      if (inner.scrollWidth > fw + 1 || inner.scrollHeight > fh + 1)
        r.clipped.push({text: inner.textContent.trim().replace(/\\s+/g, ' ').slice(0, 20),
                        need_w: inner.scrollWidth, box_w: Math.round(fw)});
    });
    let min = null;
    const fonts = new Set();
    const sizes = new Set();  // 글자 CSS 크기(배율 전) — 한 크기인지
    const scaleOf = (m) => Math.sqrt(Math.abs(m.a * m.d - m.b * m.c));
    const take = (el, ctmEl) => {
      const m = ctmEl.getScreenCTM();
      if (!m) return;
      const cs = getComputedStyle(el);
      const px = parseFloat(cs.fontSize) * scaleOf(m);
      fonts.add(cs.fontFamily);
      sizes.add(pt(parseFloat(cs.fontSize)));
      if (isFinite(px) && px > 0 && (min === null || px < min)) min = px;
    };
    svg.querySelectorAll('text, tspan').forEach(el => {
      const own = Array.from(el.childNodes).some(n => n.nodeType === 3 && n.nodeValue.trim());
      if (own) take(el, el.closest('text') || el);
    });
    svg.querySelectorAll('foreignObject').forEach(fo => {
      const tw = document.createTreeWalker(fo, NodeFilter.SHOW_TEXT);
      let n;
      while ((n = tw.nextNode())) {
        if ((n.nodeValue || '').trim() && n.parentElement) take(n.parentElement, fo);
      }
    });
    const m = svg.getScreenCTM();
    const vb = svg.viewBox && svg.viewBox.baseVal;
    const sb = svg.getBoundingClientRect();
    let cw = sb.width, ch = sb.height;
    if (m && vb && vb.width > 0 && vb.height > 0) { cw = vb.width * scaleOf(m); ch = vb.height * scaleOf(m); }
    // 캡션 자리 = 캡션 요소 높이 + 위아래 여백(한 쪽·돌림 상자에서 그림과 나눠 쓰는 높이)
    let cap = 0;
    w.querySelectorAll('.caption, figcaption').forEach(c => {
      const cs = getComputedStyle(c);
      cap += c.getBoundingClientRect().height + parseFloat(cs.marginTop) + parseFloat(cs.marginBottom);
    });
    r.min_pt = min === null ? null : pt(min);
    r.w_pt = pt(cw);
    r.h_pt = pt(ch);
    r.cap_h_pt = pt(cap);
    r.fonts = Array.from(fonts).sort();
    r.text_pt = Array.from(sizes).sort((a, b) => a - b);
    out.push(r);
  });
  return out;
}"""

# 그림 덩어리 — mermaid(뒤 캡션 단락 포함)·차트(figcaption 안에). 쪽 본문 순서대로 번호를 단다.
_FIG_RE = re.compile(
    r'<pre class="mermaid"[^>]*>.*?</pre>(?:\s*<p class="caption">(?:(?!</p>).)*</p>)?'
    r'|<figure class="chart-fig(?:\s[^"]*)?"[^>]*>.*?</figure>', re.S)
# 돌림(rotate90)은 클래스로 박지 않고 `data-td-rot`로 남겨 부트가 그림을 다 그린 뒤에 붙인다(검증 V-02)
_FIG_CLASS = {"flow": "", "rotate90": "", "own_page": " td-fig-own"}
_FIG_ROT = {"rotate90": ' data-td-rot="td-fig-rot"'}
# 표 덩어리 — 제 캡션 단락 하나까지(돌린 표는 캡션과 함께 한 쪽에 둔다). 캡션 자리 규칙(리뷰 I-1):
# 앞 캡션이 있으면 그 표의 것이고 뒤 캡션은 보지 않는다. 앞 캡션이 없을 때만 뒤 캡션을 갖되, 그 캡션
# 바로 뒤에 다음 표가 오면 그것은 다음 표의 앞 캡션이다(「캡션1 표1 캡션2 표2」에서 표1이 캡션2를 가져가지 않음).
_CAP = r'<p class="caption">(?:(?!</p>).)*</p>'
_TBL_RE = re.compile(
    rf'(?P<pre>{_CAP}\s*)<div class="table-wrap">(?P<tbl>.*?</table></div>)'
    rf'|<div class="table-wrap">(?P<tbl2>.*?</table></div>)'
    rf'(?P<post>\s*{_CAP}(?!\s*<div class="table-wrap">))?', re.S)


# 하한 미달 그림을 원고에서 고치는 길 — 보고 줄·render stderr가 함께 쓴다
FIGURE_FIX_HINT = ("가로로 긴 도표는 방향 바꾸기(graph LR ↔ graph TD), 한 그림에 너무 많은 단계·칸은 "
                   "원고에서 두 그림으로 나누기, 마디·칸 글을 줄여 짧게 쓰기, 차트는 항목 수를 줄이거나 표로 옮기기 "
                   "— 그림을 축소해 맞추지 않는다")
# Type3로 박힌 글자를 고치는 길(검증 V-60) — 보고 줄·release_report가 함께 쓴다
TYPE3_FIX_HINT = ("처방: 그 글자가 든 글꼴을 설치하거나 토큰 print.font.symbol(기호 글꼴 차례)에 더하고, "
                  "그럴 수 없으면 원고에서 같은 뜻의 글로 쓴다(㎡ → m², ㎏ → kg, ≡ → =)")


def fig_id(page_idx: int, n: int) -> str:
    """그림 id — 쪽 본문 번호·쪽 안 순번(1부터). 쪽 접두(`p<n>-`) id와 겹치지 않는 이름."""
    return f"tdfig-{page_idx}-{n}"


def wrap_figures(body: str, page_idx: int, placements: dict[str, str] | None = None
                 ) -> tuple[str, list[str]]:
    """쪽 본문의 그림을 `div.td-fig`로 감싼다(쪼개지 않음·배치 클래스·끝 표지). → (본문, 그림 id 목록)."""
    ids: list[str] = []

    def sub(m: re.Match) -> str:
        fid = fig_id(page_idx, len(ids) + 1)
        ids.append(fid)
        place = (placements or {}).get(fid, "flow")
        cls, rot = _FIG_CLASS[place], _FIG_ROT.get(place, "")
        return (f'<div class="td-fig{cls}" id="{fid}" data-td-fig="{fid}"{rot}>'
                f'<div class="td-fig-in">{m.group(0)}</div>'
                f'<span class="td-fig-end" id="{fid}-end"></span></div>')

    return _FIG_RE.sub(sub, body), ids


def table_id(page_idx: int, n: int) -> str:
    """표 id — 쪽 본문 번호·쪽 안 순번(1부터)."""
    return f"tdtbl-{page_idx}-{n}"


def wrap_tables(body: str, page_idx: int, tables: dict[str, str] | None = None
                ) -> tuple[str, list[str]]:
    """쪽 본문의 표에 id(`tdtbl-<쪽>-<n>`)를 단다. 넓은 표 배치(검증 V-01): rotate90 → 캡션과 함께 돌림
    상자(그린 뒤 돌림, `data-td-rot`), wrap → 그 표만 칸 안 끊기 허용(`td-tbl-wrap`). → (본문, 표 id 목록)."""
    ids: list[str] = []

    def sub(m: re.Match) -> str:
        tid = table_id(page_idx, len(ids) + 1)
        ids.append(tid)
        place = (tables or {}).get(tid, "flow")
        cls = " td-tbl-wrap" if place == "wrap" else ""
        pre, post = m.group("pre") or "", m.group("post") or ""
        inner = m.group("tbl") if m.group("tbl") is not None else m.group("tbl2")
        if place != "rotate90":
            return f'{pre}<div class="table-wrap{cls}" id="{tid}" data-td-tbl="{tid}">{inner}{post}'
        # 돌린 표는 바깥 상자가 id를 갖는다 — 쪽 찾기 목적지는 변환 전 자리라 돌린 상자 안쪽 id는 앞 쪽을 가리킨다
        return (f'<div class="td-tbl" id="{tid}" data-td-rot="td-tbl-rot"><div class="td-fig-in">{pre}'
                f'<div class="table-wrap" data-td-tbl="{tid}">{inner}{post}</div></div>')

    return _TBL_RE.sub(sub, body), ids


def figure_css() -> str:
    """그림 배치 CSS — 흐름은 통째로(쪼개지 않음), 한 쪽·돌림은 판면 상자에 맞춰 넣는다(값은 토큰 변수)."""
    box = f"calc(var(--tok-print-page-text-height) * {FIG_PAGE_FILL})"
    fill = ("flex:1 1 0;min-height:0;width:100%!important;max-width:none!important;"
            "max-height:none!important")
    return (
        ".article .td-fig{break-inside:avoid;margin:0}\n"
        ".article .td-fig-end{display:block;height:0}\n"
        f".article .td-fig-own,.article .td-fig-rot,.article .td-tbl-rot{{break-before:page;"
        f"break-after:page;position:relative;height:{box}}}\n"
        ".article .td-fig-own>.td-fig-in{height:100%;display:flex;flex-direction:column;"
        "justify-content:center}\n"
        # 넓은 표(검증 V-01) — 돌린 상자 안에서는 표 폭 = 판면 높이, 여백은 상자가 맡는다
        ".article .td-tbl-rot .table-wrap{margin:0}\n"
        ".article .td-tbl-rot .caption{flex:none}\n"
        # 돌리기 전 상자도 판면 안에 둔다 — Chromium은 쪽 나눔을 변환 전 자리로 정해서, 상자가 쪽 아래로
        # 나가 있으면(translate 가운데 맞춤) 그 부분(캡션)이 다음 쪽에 찍힌다
        f".article .td-fig-rot>.td-fig-in,.article .td-tbl-rot>.td-fig-in{{position:absolute;width:{box};"
        "height:var(--tok-print-page-text-width);"
        f"left:calc((var(--tok-print-page-text-width) - {box}) / 2);"
        f"top:calc(({box} - var(--tok-print-page-text-width)) / 2);transform:rotate(-90deg);"
        "display:flex;flex-direction:column;justify-content:center}\n"
        ".article .td-fig-own pre.mermaid,.article .td-fig-own figure.chart-fig,"
        ".article .td-fig-rot pre.mermaid,.article .td-fig-rot figure.chart-fig"
        "{flex:1 1 0;min-height:0;display:flex;flex-direction:column;justify-content:center;"
        "align-items:center;margin:0;padding:0}\n"
        f".article .td-fig-own svg,.article .td-fig-rot svg{{{fill}}}\n"
        ".article .td-fig-own .caption,.article .td-fig-own figcaption,"
        ".article .td-fig-rot .caption,.article .td-fig-rot figcaption{flex:none}\n")


def norm_family(family: str) -> str:
    """글꼴 목록 글을 비교용으로 — 따옴표·공백·대소문자를 걷고, 인쇄가 앞에 붙인 기호 글꼴 면
    (`td-sym-<n>`, 기호 글자 범위에만 걸림)은 뺀다."""
    parts = (p.strip().strip("'\"").lower() for p in (family or "").split(","))
    return ",".join(p for p in parts if not p.startswith(SYMBOL_FAMILY))


# 기호 글꼴 면(검증 V-60·Type3) — 본문 글꼴이 Type3로 박거나 대체 글꼴의 굵기를 흉내 내는 기호 범위:
# 화살표·수학 기호·기술 기호(2190~23FF) · 원 숫자·괘선·블록·도형·기타 기호·딩뱃(2460~27BF) ·
# 원 한글·CJK 단위(3200~33FF, ㎡·㎏·㏊) · 한자(부수 2E80~2FDF·확장 A 3400~4DBF·통합 4E00~9FFF·호환 F900~FAFF —
# 본문 글꼴에 한자가 없으면 대체 글꼴이 Type3로 박는다). 토큰 `print.font.symbol`의 글꼴마다 면 하나 — 설치된
# 것만 걸리고, 그 글꼴에 없는 글자는 다음 글꼴로 넘어간다. 인쇄에만 건다 — 웹북은 본문 글꼴 그대로라 이 범위의
# 글자(화살표·괘선 등)는 웹북과 PDF의 꼴이 조금 다를 수 있다(글자는 같다). 범위를 Type3가 난 글자로만 좁히지
# 않는 것은 글꼴마다 Type3로 박히는 글자가 달라(실측: Pretendard ≡·ⓟ·└·㎡, Noto Sans KR 전부) 목록을 정할 수 없어서다.
SYMBOL_FAMILY = "td-sym-"
_SYMBOL_RANGES = ("U+2190-23FF,U+2460-27BF,U+2E80-2FDF,U+3200-33FF,U+3400-4DBF,U+4E00-9FFF,"
                  "U+F900-FAFF")


def symbol_local_names(entry: str) -> tuple[list[str], list[str]]:
    """토큰 항목 「가족 이름|PostScript 이름|…」 → (보통 꼴 local() 이름들, 굵은 꼴 local() 이름들).

    CSS local()은 가족 이름이 아니라 전체 이름(full name)·PostScript 이름으로 찾는다(리뷰 I-3) — Windows는
    가족 이름 = 전체 이름이라 맞지만 macOS·Linux 글꼴은 「<가족> Regular」·`<PS>-Regular` 꼴이 많다. 그래서
    보통 꼴은 가족 이름·「<가족> Regular」·적힌 PS 이름을, 굵은 꼴은 「<가족> Bold」·PS 이름의 굵은 꼴
    (`-Regular` → `-Bold`, 아니면 `<PS>-Bold`·`<PS>Bold`)을 적는다. 같은 이름은 한 번만."""
    parts = [p.strip() for p in entry.split("|") if p.strip()]
    if not parts:
        return [], []
    family, ps = parts[0], parts[1:]
    reg = [family, f"{family} Regular", *ps]
    bold = [f"{family} Bold"]
    for p in ps:
        bold += ([p.replace("-Regular", "-Bold")] if p.endswith("-Regular")
                 else [f"{p}-Bold", f"{p}Bold"])
    return list(dict.fromkeys(reg)), list(dict.fromkeys(bold))


def symbol_font_css(t: Tokens) -> str:
    """기호 글꼴 면(@font-face, local() 글꼴·글자 범위)과 그 면을 본문 글꼴 앞에 붙인 `--tok-font-body`.

    굵기 범위를 면에 적어 두므로 굵은 글 속 기호도 흉내 굵기(→ Type3) 없이 그 글꼴의 꼴로 찍힌다
    (굵은 꼴 `<이름> Bold`가 있으면 그것). 토큰이 비면 아무것도 더하지 않는다."""
    try:
        names = [n for n in (t.get("print.font.symbol") or []) if isinstance(n, str) and n.strip()]
    except KeyError:
        names = []
    if not names:
        return ""
    rules, fams = [], []
    for i, name in enumerate(names, 1):
        fam = f"{SYMBOL_FAMILY}{i}"
        fams.append(fam)
        reg, bold = symbol_local_names(name)
        src_reg = ",".join(f"local({_css_str(n)})" for n in reg)
        src_bold = ",".join(f"local({_css_str(n)})" for n in bold + reg)
        rules.append(f"@font-face{{font-family:{fam};src:{src_reg};font-weight:100 549;"
                     f"unicode-range:{_SYMBOL_RANGES}}}")
        rules.append(f"@font-face{{font-family:{fam};src:{src_bold};"
                     f"font-weight:550 900;unicode-range:{_SYMBOL_RANGES}}}")
    rules.append(f":root{{--tok-font-body:{', '.join(fams)}, {t.css('font.body')}}}")
    return "\n".join(rules) + "\n"


def body_font_css(t: Tokens) -> str:
    """동봉 본문 글꼴 면(검증 V-90) — 절대 `file:` URI의 `url()`만, 시스템 글꼴을 먼저 찾지 않는다.

    가족 이름은 토큰 `font.body` 첫 이름과 같을 때만 건다 — `--tok-font-body`의 첫 이름이 시스템에 깔린
    가변 글꼴 대신 이 정적 파일로 풀려 본문이 내장 글꼴(Type3 아님)로 찍힌다. 기호 면은 그 앞에 그대로."""
    fams = t.get("font.body") or []
    return body_font_face_css("print", FONT_DIR.as_uri() + "/", family=fams[0] if fams else "")


def _esc(s: str) -> str:
    return _html.escape(s or "")


# ── 표제지 (검증 V-09) ─────────────────────────────────────────────
EDITION_ORIGINAL = "원본"
EDITION_RELEASE = "배포본"


@dataclass(frozen=True)
class TitlePage:
    """책 PDF 표제지 — 글자 꼴 표제지(책 관례). 빈 칸은 찍지 않는다(가짜 값 금지)."""

    title: str
    subtitle: str = ""
    institutions: list[str] = field(default_factory=list)
    year: str = ""
    edition: str = ""  # 표지 설계 판 이름 · 원본/배포본
    version: str = ""


def _text(value) -> str:
    return str(value).strip() if isinstance(value, (str, int, float)) and not isinstance(value, bool) else ""


def _name_list(value) -> list[str]:
    if isinstance(value, str):
        value = value.split(",")
    return [s for s in (_text(v) for v in value) if s] if isinstance(value, list) else []


def title_page_info(cover: dict | None, meta: DocMeta | None, *, title: str, subtitle: str = "",
                    release: bool = False) -> TitlePage:
    """표지 설계(`--cover`, 명령줄 값을 얹은 dict)·문서 메타 → 표제지 값. 입력에 있는 값만 쓴다.

    부제: 표지 설계 `subtitle` → 인자 `subtitle`(명령줄). 기관: 표지 `institutions`. 해: 표지 `date`의 해
    → 기획 승인 기록의 해(`meta.date_source == "plan"`). `SOURCE_DATE_EPOCH`는 빌드 재현 값이라 발행 해로
    쓰지 않는다. 판: 표지 `edition`에 「원본」(release면 「배포본」)을 잇고, 판 번호는 표지 `version`.
    """
    cover = cover or {}
    year = ""
    got = parse_date_parts(cover.get("date"))
    if got is not None:
        year = str(got[0].year)
    elif meta is not None and meta.date is not None and meta.date_source in ("cover", "plan"):
        year = str(meta.date.year)
    mark = EDITION_RELEASE if release else EDITION_ORIGINAL
    edition = " · ".join(s for s in (_text(cover.get("edition")), mark) if s)
    return TitlePage(title=_text(title), subtitle=_text(cover.get("subtitle")) or _text(subtitle),
                     institutions=_name_list(cover.get("institutions")), year=year,
                     edition=edition, version=_text(cover.get("version")))


def _title_page_html(tp: TitlePage) -> str:
    """표제지 마크업 — 위(제목·부제)와 아래(기관 → 해·판·판 번호). 빈 칸은 요소째 뺀다."""
    head = f'<div class="tp-title">{_esc(tp.title)}</div>'
    if tp.subtitle:
        head += f'<div class="tp-sub">{_esc(tp.subtitle)}</div>'
    foot = ""
    if tp.institutions:
        foot += ('<div class="tp-inst">' + "".join(f"<span>{_esc(s)}</span>" for s in tp.institutions)
                 + "</div>")
    meta = [f'<span class="tp-{cls}">{_esc(v)}</span>'
            for cls, v in (("year", tp.year), ("edition", tp.edition), ("version", tp.version)) if v]
    if meta:
        foot += f'<div class="tp-meta">{" · ".join(meta)}</div>'
    tail = f'<div class="tp-foot">{foot}</div>' if foot else ""
    return f'<div class="title-page"><div class="tp-head">{head}</div>{tail}</div>'


def _toc_html(units: list[Unit], ir_parts: list[tuple[str, str]], numbers: dict[str, str] | None
              ) -> str:
    """차례 — 부·장(·뒷붙이) 줄. 쪽번호는 2회차에 채운다(1회차는 같은 폭 자리표시)."""
    rows = []
    seen_part: set[int] = set()
    for u in units:
        if u.kind in ("chap", "part") and u.part is not None and u.part not in seen_part:
            seen_part.add(u.part)
            _pkey, plabel = ir_parts[u.part]
            if len(ir_parts) > 1 or u.kind == "part":
                rows.append(_toc_row("toc-part", u.key, plabel, numbers))
            if u.kind == "part":
                continue
        if u.kind == "chap":
            rows.append(_toc_row("toc-chap", u.key, u.title, numbers))
        elif u.kind == "back":
            rows.append(_toc_row("toc-back", u.key, u.title, numbers))
    return ('<div class="toc-print"><h1>차례</h1><ol>' + "".join(rows) + "</ol></div>")


def _toc_row(cls: str, key: str, text: str, numbers: dict[str, str] | None) -> str:
    n = (numbers or {}).get(key, "000")
    return (f'<li class="{cls}"><a href="#{key}"><span class="t">{_esc(text)}</span>'
            f'<span class="lead"></span><span class="n">{_esc(n)}</span></a></li>')


def assemble_html(units: list[Unit], pages: dict[int, PageBody], *, tokens: Tokens, title: str,
                  ir_parts: list[tuple[str, str]], blanks: list[str],
                  numbers: dict[str, str] | None, math: bool, subtitle: str = "",
                  placements: dict[str, str] | None = None,
                  tables: dict[str, str] | None = None,
                  title_page: TitlePage | None = None) -> str:
    """단위 목록 → 인쇄용 HTML 한 벌(CSS는 토큰으로 채워 안에 싣는다, 자원은 절대 URI).

    placements: 그림 id → flow | rotate90 | own_page (F91 실측 배치, 없으면 모두 흐름).
    tables: 넓은 표 id → rotate90 | wrap (검증 V-01 실측 배치, 없으면 모두 흐름).
    title_page: 표제지 값(검증 V-09, `title_page_info`). 없으면 옛 표제지(제목 + subtitle 한 줄).
    """
    t = tokens
    print_css = _asset_text(PRINT_CSS, t)
    css = (_css(t) + _asset_text("webbook-reader.css", t) + print_css + body_font_css(t)
           + symbol_font_css(t) + figure_css() + page_css(t, units, title))
    first_body = next((u.key for u in units if not u.front), None)
    blank_set = set(blanks)
    parts_html = []
    dest_keys: list[str] = []
    mermaid = False
    for u in units:
        if u.key in blank_set:
            name = _FRONT_BARE if (u.front or u.key == first_body) else _BODY_BARE
            parts_html.append(f'<div class="td-blank pn-{name}"></div>')
        cls = f"unit u-{u.kind} pn-{_page_name(u)}"
        dest_keys.append(u.key)
        if u.kind == "halftitle":
            inner = f'<div class="half-title"><div class="ht-title">{_esc(title)}</div></div>'
        elif u.kind == "title" and title_page is not None:
            inner = _title_page_html(title_page)
        elif u.kind == "title":
            sub = f'<div class="tp-sub">{_esc(subtitle)}</div>' if subtitle else ""
            inner = f'<div class="title-page"><div class="tp-title">{_esc(title)}</div>{sub}</div>'
        elif u.kind == "toc":
            inner = _toc_html(units, ir_parts, numbers)
        elif u.kind == "part":
            inner = (f'<div class="part-page"><div class="part-no">{u.part + 1}</div>'
                     f'<h1 class="part-title">{_esc(u.title)}</h1></div>')
        else:
            pg = pages[u.page]
            mermaid = mermaid or 'class="mermaid"' in pg.body
            dest_keys += [hid for hid, _t in pg.sections]
            body, figs = wrap_figures(pg.body, pg.idx, placements)
            for fid in figs:  # 그림 시작·끝 쪽(쪼개짐 점검·보고 쪽 번호)
                dest_keys += [fid, f"{fid}-end"]
            body, tbls = wrap_tables(body, pg.idx, tables)
            dest_keys += [tid for tid in tbls if (tables or {}).get(tid, "flow") != "flow"]
            parts_html.append(f'<section class="{cls} article" id="{u.key}">\n{body}\n</section>')
            continue
        parts_html.append(f'<div class="{cls}" id="{u.key}">{inner}</div>')
    # 책갈피·쪽 찾기용 목적지 — Chromium은 링크가 가리키는 id에만 PDF 이름 목적지를 만든다
    # 표제지 안에 둔다 — 문서 끝에 두면 이름 붙은 쪽이 바뀌어 끝에 빈 쪽이 하나 더 생긴다
    dests = "".join(f'<a href="#{_esc(k)}"></a>' for k in dest_keys)
    nav = f'<nav class="td-dests" aria-hidden="true">{dests}</nav>'
    at = next(i for i, h in enumerate(parts_html) if 'id="u-title"' in h)
    parts_html[at] = parts_html[at][:-len("</div>")] + nav + "</div>"
    head = [f'<meta charset="utf-8"><title>{_esc(title)}</title>', f"<style>\n{css}</style>"]
    if math:
        head += [_MATHJAX_CONFIG,
                 f'<script src="{(VENDOR_DIR / "mathjax" / _MATHJAX_FILE).as_uri()}"></script>']
    if mermaid:
        head.append(f'<script src="{(VENDOR_DIR / "mermaid" / "mermaid.min.js").as_uri()}"></script>')
    head.append(_BOOT)  # 본문 끝에 두면 이름 붙은 쪽이 바뀌어 끝에 빈 쪽이 생긴다 — 머리에
    return ('<!doctype html>\n<html lang="ko">\n<head>\n' + "\n".join(head) + "\n</head>\n<body>"
            + "\n".join(parts_html) + "</body>\n</html>\n")


# ── 인쇄 (Playwright) ────────────────────────────────────────────
def _print(html_path: Path, pdf_path: Path, *, channel: str, width_px: float, tol: float,
           measure: bool, table_box_px: float | None = None
           ) -> tuple[list[dict], str, list[dict], list[dict], list[dict]]:
    """인쇄용 HTML → PDF. measure면 인쇄 매체 넘침(P01)과 판면보다 넓은 표(`table_box_px` = 돌린 상자
    폭이 주어질 때, 검증 V-01)를 잰다.

    → (넘침, 브라우저 판, 못 그린 도표, 그림 실측 — F91 `_FIG_JS`·잘린 그림 글, 넓은 표 실측)."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as e:
        raise PdfUnavailableError("playwright가 설치되어 있지 않다 (pip install techdoc-plugin[pdf])"
                                  ) from e
    pw = sync_playwright().start()
    try:
        try:
            browser = pw.chromium.launch(channel=None if channel == "chromium" else channel)
        except Exception as e:
            raise PdfUnavailableError(f"브라우저({channel})를 띄우지 못했다 — {e} "
                                      f"(playwright install chromium)") from e
        try:
            version = browser.version
            major = int(re.match(r"\d+", version).group(0)) if re.match(r"\d+", version) else 0
            if major < MIN_CHROMIUM:
                raise PdfBookError(
                    f"{channel} {version}은 CSS @page 여백 상자(머리글·쪽번호)를 지원하지 않는다 — "
                    f"Chromium {MIN_CHROMIUM}+ 필요 (playwright install chromium 으로 갱신; "
                    f"/techdoc-doctor가 미리 알린다)")
            page = browser.new_page(viewport={"width": math.ceil(width_px), "height": 1200})
            page.goto(html_path.as_uri(), wait_until="load", timeout=600_000)
            page.wait_for_function("window.__tdDone === true", timeout=600_000, polling=200)
            page.emulate_media(media="print")
            overflow = page.evaluate(_OVERFLOW_JS, tol) if measure else []
            figs = page.evaluate("() => window.__tdFigErrors || []")
            fig_measures = page.evaluate(_FIG_JS)
            tables = (page.evaluate(_TABLE_JS, [math.ceil(width_px), table_box_px, tol])
                      if measure and table_box_px else [])
            page.pdf(path=str(pdf_path), prefer_css_page_size=True, print_background=True)
        finally:
            browser.close()
    finally:
        pw.stop()
    return overflow, version, figs, fig_measures, tables


def print_title_page(tokens: Tokens, title_page: TitlePage, out: Path | str, *,
                     channel: str = "chromium") -> Path:
    """표제지 한 쪽만 같은 토큰·CSS로 인쇄한다 — 배포본에 「배포본」 표제지를 끼울 때(리뷰 C1).

    책 인쇄의 표제지 단위와 같은 쪽 이름(앞붙이 맨 쪽)·판면이라, 바꿔 끼워도 쪽 꼴이 같다. 한 쪽이 아니면
    PdfBookError."""
    from pypdf import PdfReader

    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    units = [Unit("u-title", "title", title_page.title, False, True)]
    html = assemble_html(units, {}, tokens=tokens, title=title_page.title, ir_parts=[], blanks=[],
                         numbers=None, math=False, title_page=title_page)
    src = out.with_suffix(".html")
    src.write_bytes(html.encode("utf-8"))
    try:
        _print(src, out, channel=channel, width_px=tokens.px("print.page.text_width"),
               tol=tokens.px("print.check.width_tolerance"), measure=False)
    finally:
        src.unlink(missing_ok=True)
    n = len(PdfReader(out).pages)
    if n != 1:
        raise PdfBookError(f"표제지가 한 쪽이 아니다({n}쪽) — 표제지 글이 너무 길다")
    return out


def swap_title_page(src: Path | str | bytes, title_pdf: Path | str) -> bytes:
    """책 PDF의 표제지 쪽(이름 목적지 `u-title`) 내용만 `title_pdf` 1쪽으로 바꾼 바이트(리뷰 C1).

    쪽 객체는 그대로 두고 내용·자원만 바꾼다 — 쪽 수·책갈피·이름 목적지·링크가 그대로라 배포본 점검
    (`check_release`)과 맞는다. 판 크기가 다르거나 표제지 목적지가 없으면 PdfBookError."""
    import io

    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import NameObject

    data = src if isinstance(src, bytes) else Path(src).read_bytes()
    reader = PdfReader(io.BytesIO(data))
    dest = reader.named_destinations.get("u-title") or reader.named_destinations.get("/u-title")
    if dest is None:
        raise PdfBookError("책 PDF에 표제지 목적지(u-title)가 없다")
    idx = reader.get_destination_page_number(dest)
    new = PdfReader(str(title_pdf)).pages[0]
    if [round(float(v), 1) for v in new.mediabox] != [round(float(v), 1)
                                                       for v in reader.pages[idx].mediabox]:
        raise PdfBookError("표제지 판 크기가 책과 다르다")
    w = PdfWriter(clone_from=io.BytesIO(data))
    added = w.add_page(new)
    page = w.pages[idx]
    for key in ("/Contents", "/Resources"):  # 간접 참조 그대로 — 내용 스트림은 직접 객체로 둘 수 없다
        page[NameObject(key)] = added.raw_get(key)
    w.remove_page(len(w.pages) - 1)
    buf = io.BytesIO()
    w.write(buf)
    return buf.getvalue()


def _dest_pages(pdf: Path) -> dict[str, tuple[int, float | None]]:
    """PDF 이름 목적지 → {이름: (쪽 0부터, 위 좌표)}."""
    from pypdf import PdfReader

    r = PdfReader(pdf)
    out = {}
    for name, d in r.named_destinations.items():
        try:
            n = r.get_destination_page_number(d)
        except Exception:
            continue
        top = d.get("/Top")
        out[str(name).lstrip("/")] = (n, float(top) if top is not None else None)
    return out


# ── 후처리 (pypdf) ───────────────────────────────────────────────
@dataclass(frozen=True)
class OutlineItem:
    title: str
    level: int  # 1 부 · 2 장 · 3 절
    page: int  # 0부터
    top: float | None = None


def pdf_date(when: datetime, precision: str = "time") -> str:
    """시각 → PDF 날짜 꼴(UTC). 입력 정밀도가 해·달·날이면 뒤를 줄인다(`D:2026`·`D:202611`, PDF 규격 허용)."""
    when = when.astimezone(timezone.utc)
    short = {"year": "D:%Y", "month": "D:%Y%m", "day": "D:%Y%m%d"}
    return when.strftime(short.get(precision, "D:%Y%m%d%H%M%S+00'00'"))


def finalize_pdf(src: Path | str, dst: Path | str, *, title: str, outline: list[OutlineItem],
                 front_pages: int, source_hash: str, lang: str = "ko",
                 no_head_pages: set[int] | None = None, head_min_y: float | None = None,
                 even_total_pages: bool = False, author: str = "",
                 date: datetime | None = None, date_precision: str = "time") -> bool:
    """Chromium PDF → 책갈피 3단·PageLabels·TwoPageRight·제목 메타·고정 파일 식별자.

    no_head_pages·head_min_y: 그 쪽들(0부터)에서 위 여백 띠(PDF 좌표 y > head_min_y)의 글을 걷는다 — 장 첫 쪽
    머리글. Chromium은 이름 붙은 쪽의 `:first`(쪽 묶음 첫 쪽)를 지원하지 않아 CSS로는 못 뺀다.
    even_total_pages: 총 쪽 수가 홀수면 끝에 빈 쪽 한 장을 붙인다(인쇄 접지). 붙였으면 True.
    author·date: 문서 정보 지은이·날짜(`render.docmeta.resolve_doc_meta` — 입력에서 온 값만, 검증 V-13).
    date가 없으면 `SOURCE_DATE_EPOCH`, 그것도 없으면 날짜 칸을 두지 않는다(가짜 고정값 금지, 결정성 G13).
    date_precision: 입력에 적힌 정밀도(year·month·day·time) — 그만큼만 적는다.
    """
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import (
        ArrayObject,
        BooleanObject,
        ByteStringObject,
        DictionaryObject,
        Fit,
        NameObject,
        TextStringObject,
    )

    writer = PdfWriter(clone_from=PdfReader(src))
    for page in writer.pages:  # 목적지 찾기용 0 크기 링크는 걷는다
        annots = page.get("/Annots")
        if not annots:
            continue
        keep = [a for a in annots if not _zero_link(a.get_object())]
        if len(keep) != len(annots):
            if keep:
                page[NameObject("/Annots")] = ArrayObject(keep)
            else:
                del page["/Annots"]
    if no_head_pages and head_min_y is not None:
        for i in sorted(no_head_pages):
            if 0 <= i < len(writer.pages):
                _strip_text_above(writer, writer.pages[i], head_min_y)
    parents: dict[int, object] = {}
    prev = 0
    for it in outline:
        level = max(1, min(it.level, prev + 1))
        fit = Fit.xyz(top=it.top) if it.top is not None else Fit.fit()
        node = writer.add_outline_item(it.title, it.page, parent=parents.get(level - 1), fit=fit)
        parents[level] = node
        for deeper in [k for k in parents if k > level]:
            del parents[deeper]
        prev = level
    padded = False
    if even_total_pages and len(writer.pages) % 2 == 1:
        last = writer.pages[-1]
        writer.add_blank_page(width=float(last.mediabox.width), height=float(last.mediabox.height))
        padded = True
    n = len(writer.pages)
    front = max(0, min(front_pages, n))
    if front:
        writer.set_page_label(0, front - 1, style="/r", start=1)
    if front < n:
        writer.set_page_label(front, n - 1, style="/D", start=1)
    writer.page_layout = "/TwoPageRight"
    root = writer._root_object
    root[NameObject("/ViewerPreferences")] = DictionaryObject(
        {NameObject("/DisplayDocTitle"): BooleanObject(True)})
    root[NameObject("/Lang")] = TextStringObject(lang)
    meta = {"/Title": title, "/Creator": "TechDoc", "/Producer": "TechDoc pdf_book"}
    if author.strip():
        meta["/Author"] = author.strip()
    when = date if date is not None else source_date_epoch()
    if when is not None:
        meta["/CreationDate"] = meta["/ModDate"] = pdf_date(
            when, date_precision if date is not None else "time")
    writer.metadata = meta
    ident = hashlib.sha256(f"{source_hash}\n{title}\n{n}".encode()).digest()[:16]
    writer._ID = ArrayObject([ByteStringObject(ident), ByteStringObject(ident)])
    with open(dst, "wb") as f:
        writer.write(f)
    return padded


def _mul(m: list[float], n: list[float]) -> list[float]:
    """PDF 행렬 곱 m·n(m 다음 n) ([a b c d e f])."""
    return [m[0] * n[0] + m[1] * n[2], m[0] * n[1] + m[1] * n[3],
            m[2] * n[0] + m[3] * n[2], m[2] * n[1] + m[3] * n[3],
            m[4] * n[0] + m[5] * n[2] + n[4], m[4] * n[1] + m[5] * n[3] + n[5]]


_SHOW_OPS = {b"Tj", b"TJ", b"'", b'"'}


def _strip_text_above(writer, page, min_y: float) -> None:
    """쪽 내용에서 글 묶음(BT…ET) 가운데 글자 자리가 모두 y > min_y(위 여백 띠)인 것만 걷는다."""
    from pypdf.generic import ContentStream

    cs = ContentStream(page.get_contents(), writer)
    out: list = []
    ctm = [1.0, 0.0, 0.0, 1.0, 0.0, 0.0]
    stack: list[list[float]] = []
    block: list | None = None
    ys: list[float] = []
    tlm = [1.0, 0.0, 0.0, 1.0, 0.0, 0.0]
    changed = False
    for operands, op in cs.operations:
        if block is not None:
            block.append((operands, op))
            if op == b"Tm":
                tlm = [float(x) for x in operands]
            elif op in (b"Td", b"TD"):
                tx, ty = float(operands[0]), float(operands[1])
                tlm = _mul([1.0, 0.0, 0.0, 1.0, tx, ty], tlm)
            elif op in _SHOW_OPS:
                ys.append(_mul(tlm, ctm)[5])
            elif op == b"ET":
                if ys and min(ys) > min_y:
                    changed = True
                else:
                    out.extend(block)
                block = None
            continue
        if op == b"BT":
            block, ys, tlm = [(operands, op)], [], [1.0, 0.0, 0.0, 1.0, 0.0, 0.0]
            continue
        if op == b"q":
            stack.append(list(ctm))
        elif op == b"Q" and stack:
            ctm = stack.pop()
        elif op == b"cm":
            ctm = _mul([float(x) for x in operands], ctm)
        out.append((operands, op))
    if block is not None:
        out.extend(block)
    if changed:
        cs.operations = out
        page.replace_contents(cs)


def is_skewed(cm, tm) -> bool:
    """글자 행렬(tm)과 그래픽 행렬(cm)을 합친 행렬의 두 축이 직교하지 않으면 기울인(합성 기울임) 글자다.
    돌림·뒤집기·확대는 기울임이 아니다(P21)."""
    a = tm[0] * cm[0] + tm[1] * cm[2]
    b = tm[0] * cm[1] + tm[1] * cm[3]
    c = tm[2] * cm[0] + tm[3] * cm[2]
    d = tm[2] * cm[1] + tm[3] * cm[3]
    scale = math.hypot(a, b) * math.hypot(c, d)
    return scale > 0 and abs(a * c + b * d) > 1e-3 * scale


def _zero_link(a) -> bool:
    if a.get("/Subtype") != "/Link":
        return False
    rect = [float(x) for x in a.get("/Rect", [0, 0, 0, 0])]
    return abs(rect[2] - rect[0]) < 0.01 or abs(rect[3] - rect[1]) < 0.01


# ── 조립 뒤 실측 ─────────────────────────────────────────────────
def _fonts(resources, seen: set) -> list:
    out = []
    if not resources:
        return out
    resources = resources.get_object()
    for f in (resources.get("/Font") or {}).values():
        fo = f.get_object()
        if id(fo) not in seen:
            seen.add(id(fo))
            out.append(fo)
    for x in (resources.get("/XObject") or {}).values():
        xo = x.get_object()
        if xo.get("/Subtype") == "/Form" and id(xo) not in seen:
            seen.add(id(xo))
            out += _fonts(xo.get("/Resources"), seen)
    return out


def _local_action(action) -> bool:
    """링크 동작이 로컬 파일을 여는가 — Launch·GoToR, 또는 `file:` URI."""
    act = action.get_object() if hasattr(action, "get_object") else action
    s = act.get("/S")
    if s in ("/Launch", "/GoToR"):
        return True
    return s == "/URI" and str(act.get("/URI") or "").strip().lower().startswith("file:")


def inspect_pdf(path: Path | str, *, expected_title: str | None = None,
                text_box: tuple[float, float] | None = None, fill_min: float | None = None,
                skip_fill: set[int] | None = None) -> dict:
    """조립을 마친 PDF를 다시 잰다 — 글자 크기 최빈값·Type3·제목·책갈피·링크·빈 쪽·합성 기울임·채움.

    text_box: 판면 세로 범위(아래, 위 — pt, PDF 좌표). 주면 판면 밖 글자(머리글·쪽번호)를 크기 집계에서 빼고
    판면 채움(fill_min 미만 쪽 — 보고는 인쇄 쪽 번호 1부터)을 잰다. skip_fill: 채움을 재지 않는 쪽(0부터,
    단위 첫 쪽 등).
    """
    from pypdf import PdfReader

    r = PdfReader(path)
    sizes: Counter = Counter()
    italic = 0
    type3 = 0
    blank = 0
    links = 0
    local = 0  # 로컬 파일 링크(file: URI·Launch·GoToR) — 만든 사람의 폴더 경로가 배포물에 남는다(V-05)
    under: list[int] = []
    seen: set = set()
    t3_chars: list[dict] = []  # Type3로 박힌 글자 — 쪽(1부터)·글자·유니코드 값(검증 V-60)
    for i, page in enumerate(r.pages):
        for fo in _fonts(page.get("/Resources"), seen):
            if fo.get("/Subtype") == "/Type3":
                type3 += 1
        ys: list[float] = []
        chars = [0]
        t3: dict[str, None] = {}

        def visit(text, cm, tm, fd, fs, ys=ys, chars=chars, t3=t3):
            nonlocal italic
            n = len(text.strip())
            if not n:
                return
            try:
                is_t3 = fd is not None and fd.get_object().get("/Subtype") == "/Type3"
            except Exception:
                is_t3 = False
            if is_t3:
                for ch in text:
                    if not ch.isspace():
                        t3.setdefault(ch)
            a = tm[0] * cm[0] + tm[1] * cm[2]
            b = tm[0] * cm[1] + tm[1] * cm[3]
            y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
            chars[0] += n
            if is_skewed(cm, tm):
                italic += n
            if text_box and not (text_box[0] <= y <= text_box[1]):
                return
            ys.append(y)
            sizes[round(fs * math.hypot(a, b), 1)] += n

        page.extract_text(visitor_text=visit)
        if t3:
            t3_chars.append({"page": i + 1, "chars": "".join(t3),
                             "codes": [f"U+{ord(c):04X}" for c in t3]})
        if not chars[0]:
            blank += 1
        elif (fill_min and text_box and ys and i not in (skip_fill or set())
              and (max(ys) - min(ys)) / (text_box[1] - text_box[0]) < fill_min):
            under.append(i + 1)  # 보고는 인쇄 쪽 번호(1부터)
        for a in page.get("/Annots") or []:
            o = a.get_object()
            if o.get("/Subtype") == "/Link" and not _zero_link(o) and \
                    ("/Dest" in o or (o.get("/A") or {}).get("/S") == "/GoTo"):
                links += 1
            if o.get("/Subtype") == "/Link" and _local_action(o.get("/A") or {}):
                local += 1
    total = sum(sizes.values())
    mode, count = (sizes.most_common(1)[0] if sizes else (0.0, 0))
    meta_title = (r.metadata.title if r.metadata else None) or ""
    title_ok = bool(meta_title.strip()) and (expected_title is None or meta_title == expected_title)

    def count_outline(items) -> int:
        return sum(count_outline(x) if isinstance(x, list) else 1 for x in items)

    return {"pages": len(r.pages), "body_pt_mode": float(mode),
            "body_share": round(count / total, 4) if total else 0.0, "type3_fonts": type3,
            "type3_chars": t3_chars,
            "title_meta": title_ok, "outline_count": count_outline(r.outline),
            "link_count": links, "local_links": local, "synthetic_italic": italic,
            "blank_pages": blank,
            "underfilled_pages": under,
            "size_chars": {k: sizes[k] for k in sorted(sizes)}}  # 판면 안 글자 크기(pt) → 글자 수


# ── 보고 ─────────────────────────────────────────────────────────
@dataclass
class PdfReport:
    path: str
    kind: str
    pages: int
    body_pt_mode: float
    body_share: float
    type3_fonts: int
    title_meta: bool
    outline_count: int
    link_count: int
    chapter_start_wrong: list[str]
    overflow: list[dict]
    blank_pages: int = 0
    dividers: int = 0
    synthetic_italic: int = 0
    # 쪽 번호는 모두 인쇄(PDF) 쪽 번호 1부터 — underfilled_pages·chapter_starts·recto_starts·toc_page
    underfilled_pages: list[int] = field(default_factory=list)
    layout_rules: list[str] = field(default_factory=list)
    chapter_starts: list[int] = field(default_factory=list)  # 장(IR 장) 시작 쪽
    recto_starts: list[int] = field(default_factory=list)  # 홀수 시작을 건 단위의 시작 쪽
    toc_page: int = 0  # 차례 첫 쪽
    front_pages: int = 0
    blank_ratio: float = 0.0  # 빈 쪽 / 전체 쪽
    even_pad: int = 0  # 총 쪽 수를 짝수로 맞추려 끝에 붙인 빈 쪽(0|1, 분권이면 권 합)
    figure_errors: list[dict] = field(default_factory=list)  # 못 그린 도표(원문이 찍힘) — 자리·까닭
    browser: str = ""
    volumes: list[dict] = field(default_factory=list)  # 분권이면 권마다 점검 값
    # 그림 실측 배치(F91) — 그림마다 {fig, unit, page, end_page, placement, min_pt, flow_min_pt, fonts}
    figures: list[dict] = field(default_factory=list)
    figures_below_min: list[dict] = field(default_factory=list)  # 어디에 두어도 하한 미달 — 실패
    figures_split: list[str] = field(default_factory=list)  # 두 쪽에 걸친 그림(있으면 안 됨)
    figure_fonts_off: list[dict] = field(default_factory=list)  # 본문 글꼴 토큰이 아닌 그림 글꼴
    allow_small_figures: bool = False  # --allow-small-figures — 하한 미달을 경고로 강등
    figures_below_small: list[str] = field(default_factory=list)  # print.size.small 미만 그림(측정 목록)
    # 검증 V-05 — PDF에서 뗀 로컬 파일 링크(웹북 기준 상대 경로, 알림)·완성 PDF에 남은 로컬 파일 링크 수(실패)
    dropped_links: list[str] = field(default_factory=list)
    local_links: int = 0
    # 검증 F2 — 잘린 그림 글(마지막 인쇄 foreignObject 넘침, V-02) · 넓은 표 배치(V-01: 돌림 한 쪽 / 칸 안 끊기
    # 경고) · Type3로 박힌 글자 쪽·글자(V-60)
    figures_clipped: list[dict] = field(default_factory=list)
    tables_rotated: list[dict] = field(default_factory=list)
    tables_wrapped: list[dict] = field(default_factory=list)
    type3_chars: list[dict] = field(default_factory=list)

    # 지적 등급(검증 V-03) — 배포 막음: 독자 사본의 내용이 틀리거나 빠지거나 새어 나감(배포본을 만들지 않음).
    # 실패: 공개 규칙 Q8-064 그림 글자 하한 미달(허용 옵션 없이) — 빌드는 종료 1이지만 독자 사본이 틀린 것은
    # 아니라 배포본은 만든다. 경고: 모양·접근성 품질 — 배포본과 함께 기록하고 종료 0.
    def blocking(self) -> list[str]:
        """배포를 막는 지적 — 줄마다 「무엇 · 어디 — 고칠 길」."""
        out = []
        for o in self.overflow:
            kind = o.get("kind", "clip")
            if kind == "page":
                ratio = o["scroll_w"] / o["client_w"] if o.get("client_w") else 1.0
                out.append(f"쪽 폭 초과: 문서 폭 {o['scroll_w']}px > 판면 {o['client_w']}px — 책 전체가 "
                           f"{ratio:.2f}배 줄어 찍힘(1.5배를 넘으면 쪽 밖 글이 잘림). 아래 넓은 요소를 고칠 것")
            elif kind == "wide":
                out.append(f"판면보다 넓은 요소: {o.get('page') or '-'} {o['selector']} 「{o['text']}」 "
                           f"폭 {o.get('width', o['scroll_w'])}px > 판면 {o['client_w']}px — 원고에서 표 열을 "
                           f"나누거나 긴 낱말·주소·고정 폭을 줄일 것(렌더러는 줄여 맞추지 않는다)")
            else:
                out.append(f"잘린 글자(P01): {o.get('page') or '-'} {o['selector']} 「{o['text']}」 "
                           f"({o['scroll_w']}>{o['client_w']}) — 넘침을 숨기는 상자의 글을 줄이거나 상자를 넓힐 것")
        for f in self.figures_clipped:
            out.append(f"잘린 그림 글: {f['fig']} {f.get('page') or '-'}쪽 「{f.get('text', '')}」 — 도표 마디 "
                       f"글이 상자 밖으로 넘쳐 찍히지 않음. 렌더러 결함이면 알리고, 원고에서 마디 글을 줄일 것")
        for f in self.figure_errors:
            out.append(f"못 그린 도표: {f.get('page') or '-'} {f.get('kind', '')} {f.get('index', '')}번째 "
                       f"「{f.get('source', '')}」 — 원문 코드가 그대로 찍힘. 도표 문법을 고칠 것 "
                       f"({f.get('message', '')})")
        for fid in self.figures_split:
            out.append(f"두 쪽에 걸친 그림: {fid} — 그림이 쪼개져 찍힘. 그림을 줄이지 말고 원고에서 나눌 것")
        if self.local_links:
            out.append(f"로컬 파일 링크 {self.local_links}개가 PDF에 남음 — 만든 사람의 폴더 경로가 배포물에 "
                       f"실린다. 원고의 file: 링크를 웹 주소로 바꾸거나 뗄 것")
        return out

    def failures(self) -> list[str]:
        """빌드 실패(종료 1)지만 배포를 막지 않는 지적 — 공개 규칙 Q8-064 그림 글자 하한 미달."""
        if self.allow_small_figures or not self.figures_below_min:
            return []
        return [f"그림 글자 하한 미달 {len(self.figures_below_min)}건(Q8-064 실패) — "
                f"{', '.join(f['fig'] for f in self.figures_below_min[:10])}"
                f"{' …' if len(self.figures_below_min) > 10 else ''}. 원고에서 고치는 길: {FIGURE_FIX_HINT}"
                f" (알고 있으면 --allow-small-figures로 경고로 낮춤)"]

    def warnings(self) -> list[str]:
        """배포본과 함께 기록하는 경고 — 모양·접근성 품질(내용은 온전)."""
        out = []
        if self.type3_fonts:
            where = "; ".join(f"{x['page']}쪽 {x['chars']}({' '.join(x['codes'])})"
                              for x in self.type3_chars[:10]) or "글자 미상"
            out.append(f"Type3 글꼴 {self.type3_fonts}개(글 추출·접근성 저하) — {where}"
                       f"{' …' if len(self.type3_chars) > 10 else ''}. {TYPE3_FIX_HINT}")
        if self.synthetic_italic:
            out.append(f"합성 기울임 글자(P21) {self.synthetic_italic} — 기울임 꼴이 없는 글꼴(한글)을 기울여 찍음. "
                       f"강조는 굵기·색(토큰 quote.*)으로")
        if self.figures_below_min and self.allow_small_figures:
            out.append(f"그림 글자 하한 미달 {len(self.figures_below_min)}건(--allow-small-figures로 경고) — "
                       f"원고에서 고치는 길: {FIGURE_FIX_HINT}")
        for t in self.tables_wrapped:
            out.append(f"넓은 표 칸 안 끊기: {t['table']} {t.get('page') or '-'}쪽 「{t.get('text', '')}」 폭 "
                       f"{t.get('width', 0)}px — 돌려도 한 쪽에 안 들어가 그 표만 칸 안에서 낱말을 끊었다. "
                       f"원고에서 열을 나누거나 표를 둘로")
        for f in self.figure_fonts_off:
            out.append(f"그림 글꼴이 본문 글꼴 토큰과 다름: {f['fig']} {f['fonts']}")
        if self.chapter_start_wrong:
            out.append(f"장 시작 면 위반 {len(self.chapter_start_wrong)}: "
                       + ", ".join(self.chapter_start_wrong))
        if not self.title_meta:
            out.append("제목 메타 없음 — PDF 문서 정보 제목이 비었거나 책 제목과 다름")
        return out

    def problems(self) -> bool:
        """render 종료 1인가 — 배포 막음이나 실패가 있을 때. 경고만이면 종료 0(qc 「경고」와 같은 뜻)."""
        return bool(self.blocking() or self.failures())

    def to_dict(self) -> dict:
        return asdict(self)

    def write(self, out_dir: Path) -> Path:
        path = Path(out_dir) / REPORT_NAME
        path.write_bytes((json.dumps(self.to_dict(), ensure_ascii=False, indent=2, sort_keys=True)
                          + "\n").encode("utf-8"))
        return path

    def lines(self) -> list[str]:
        ok = ("점검 필요(배포 막음)" if self.blocking() else "점검 필요" if self.failures()
              else "경고" if self.warnings() else "통과")
        out = [f"PDF 점검: {ok} — {self.pages}쪽 · 본문 {self.body_pt_mode:g}pt({self.body_share:.0%}) · "
               f"Type3 {self.type3_fonts} · 제목 메타 {'있음' if self.title_meta else '없음'} · "
               f"책갈피 {self.outline_count} · 링크 {self.link_count} · "
               f"빈 쪽 {self.blank_pages}({self.blank_ratio:.0%}) · 간지 {self.dividers}"
               + (f" · 짝수 쪽 맞춤 끝 빈 쪽 {self.even_pad}" if self.even_pad else "")]
        for f in self.figure_errors:
            out.append(f"  못 그린 도표: {f.get('page') or '-'} {f.get('kind', '')} {f.get('index', '')}번째 "
                       f"— {f.get('message', '')} 「{f.get('source', '')}」(원문이 그대로 찍힘)")
        moved = [f for f in self.figures if f.get("placement") != "flow"]
        if moved:
            names = {"rotate90": "90° 돌림", "own_page": "한 쪽"}
            out.append(f"  그림 실측 배치: {len(self.figures)}개 중 {len(moved)}개 옮김 — "
                       + ", ".join(f"{f['fig']}({names[f['placement']]}·{f['page']}쪽·"
                                   f"{f['min_pt']:g}pt)" for f in moved))
        level = "경고" if self.allow_small_figures else "실패"
        for f in self.figures_below_min:
            out.append(f"  그림 글자 하한 미달({level}): {f['fig']} {f.get('page') or '-'}쪽 — "
                       f"가장 작은 글자 {f['min_pt']:g}pt < 하한 {f['floor_pt']:g}pt "
                       f"(돌림·한 쪽에 두어도 최대 {f['best_pt']:g}pt — 줄여 맞추지 않고 그대로 둠)")
        if self.figures_below_min:
            out.append(f"    원고에서 고치는 길: {FIGURE_FIX_HINT}")
        if self.figures_below_small:
            out.append(f"  그림 글자가 표·그림 단계보다 작은 그림(측정) {len(self.figures_below_small)}: "
                       + ", ".join(self.figures_below_small))
        if self.figures_split:
            out.append(f"  두 쪽에 걸친 그림 {len(self.figures_split)}: "
                       + ", ".join(self.figures_split))
        for f in self.figure_fonts_off:
            out.append(f"  그림 글꼴이 본문 글꼴 토큰과 다름: {f['fig']} {f['fonts']}")
        if self.chapter_start_wrong:
            out.append(f"  장 시작 면 위반 {len(self.chapter_start_wrong)}: "
                       + ", ".join(self.chapter_start_wrong))
        for o in self.overflow:
            kind = o.get("kind", "clip")
            if kind == "page":
                ratio = o["scroll_w"] / o["client_w"] if o.get("client_w") else 1.0
                out.append(f"  쪽 폭 초과(P01): 문서 폭 {o['scroll_w']}px > 판면 {o['client_w']}px — 책 전체가 "
                           f"{ratio:.2f}배 줄어 찍힘(1.5배를 넘으면 쪽 밖 글이 잘림)")
            elif kind == "wide":
                out.append(f"  판면보다 넓은 요소(P01): {o.get('page') or '-'} {o['selector']} 「{o['text']}」 "
                           f"폭 {o.get('width', o['scroll_w'])}px")
            else:
                out.append(f"  잘린 글자(P01): {o.get('page') or '-'} {o['selector']} 「{o['text']}」 "
                           f"({o['scroll_w']}>{o['client_w']})")
        for f in self.figures_clipped:
            out.append(f"  잘린 그림 글: {f['fig']} {f.get('page') or '-'}쪽 「{f.get('text', '')}」")
        if self.tables_rotated:
            out.append(f"  넓은 표 90° 돌림 {len(self.tables_rotated)}: "
                       + ", ".join(f"{t['table']}({t.get('page') or '-'}쪽·{t.get('width', 0)}px)"
                                   for t in self.tables_rotated))
        for t in self.tables_wrapped:
            out.append(f"  넓은 표 칸 안 끊기(경고): {t['table']} {t.get('page') or '-'}쪽 폭 {t.get('width', 0)}px "
                       f"— 원고에서 열을 나누거나 표를 둘로")
        for x in self.type3_chars:
            out.append(f"  Type3 글자: {x['page']}쪽 {x['chars']} ({' '.join(x['codes'])})")
        if self.type3_fonts:
            out.append(f"    {TYPE3_FIX_HINT}")
        if self.synthetic_italic:
            out.append(f"  합성 기울임 글자(P21) {self.synthetic_italic}")
        if self.dropped_links:
            shown = ", ".join(self.dropped_links[:5]) + (" …" if len(self.dropped_links) > 5 else "")
            out.append(f"  PDF에서 뗀 로컬 파일 링크 {len(self.dropped_links)} — 글은 남기고 링크만 뗌"
                       f"(첨부 파일은 PDF에 담기지 않는다, 웹북에서 내려받기): {shown}")
        if self.local_links:
            out.append(f"  로컬 파일 링크가 PDF에 남음 {self.local_links} — file:·Launch 링크는 만든 사람의 "
                       f"폴더 경로를 싣는다(배포 막음)")
        if self.underfilled_pages:
            out.append(f"  판면 채움 미만 쪽({', '.join(self.layout_rules) or '측정'}) "
                       f"{len(self.underfilled_pages)} — 쪽 번호(1부터) {self.underfilled_pages}")
        for v in self.volumes:
            out.append(f"  분권: {v['path']} — {v['pages']}쪽 · 본문 {v['body_pt_mode']:g}pt · "
                       f"빈 쪽 {v['blank_pages']} · 장 시작 면 위반 {len(v['chapter_start_wrong'])} · "
                       f"못 그린 도표 {len(v['figure_errors'])} · "
                       f"그림 하한 미달 {len(v['figures_below_min'])}")
        return out


# ── 내보내기 ─────────────────────────────────────────────────────
class PdfBookExporter:
    """웹북 폴더 + IR → 책 조판 PDF (토큰·문서 종류 프로필)."""

    def __init__(self, tokens: Tokens, profile: PdfProfile | None = None) -> None:
        self.t = tokens
        self.profile = profile or load_pdf_profile()

    def export(self, webbook_dir: Path | str, ir: IRBook, out: Path | str, *,
               channel: str = "chromium", page_urls: list[str] | None = None,
               subtitle: str = "", allow_small_figures: bool = False,
               meta: DocMeta | None = None, title_page: TitlePage | None = None) -> PdfReport:
        """웹북 → `out` PDF(분권이면 `<이름>_<n>권.pdf`)와 같은 폴더의 `pdf_report.json`.

        allow_small_figures: 그림 글자 하한 미달(`figures_below_min`)을 실패가 아닌 경고로(F91).
        meta: 문서 정보 지은이·날짜(`render.docmeta.resolve_doc_meta`, 검증 V-13). 없으면 둘 다 비움
        (`SOURCE_DATE_EPOCH`만 따름).
        title_page: 표제지 값(검증 V-09). 제목은 책(분권이면 권) 제목으로 바꿔 쓴다. 없으면 옛 표제지.
        """
        webbook_dir = Path(webbook_dir)
        out = Path(out)
        out.parent.mkdir(parents=True, exist_ok=True)
        urls = list(page_urls) if page_urls is not None else page_urls_for(webbook_dir, ir)
        if len(urls) != len(ir.chapters()):
            raise PdfBookError(f"쪽 주소 {len(urls)}개와 IR 장 {len(ir.chapters())}개가 다르다")
        has_back = (webbook_dir / REFERENCES_URL).is_file()
        pages = collect_pages(webbook_dir, urls + ([REFERENCES_URL] if has_back else []))
        title = ir.title or (pages[0].title if pages else "") or "TechDoc"
        back = pages[-1] if has_back else None
        if back is not None and not back.title:
            back.title = "참고문헌"
        units = plan_units(ir, pages, self.profile, title, back=back)
        math_needed = any(has_math(c.md) for c in ir.chapters())
        ctx = {"pages": {p.idx: p for p in pages}, "math": math_needed, "subtitle": subtitle,
               "ir_parts": [(p.id, p.label or p.id) for p in ir.parts], "channel": channel,
               "source_hash": ir.source_hash, "ir": ir, "placements": {}, "fig_pass1": {},
               "tables": {}, "table_pass1": {}, "meta": meta or DocMeta(), "title_page": title_page}
        work = out.parent / f".{out.stem}.print"
        if work.exists():
            shutil.rmtree(work)
        work.mkdir(parents=True)
        try:
            first, total, overflow, version, figm, tblm = self._pass1(work, units, title, ctx)
            # 그림 실측 배치(F91) — 흐름에서 잰 최소 글자로 자리를 정하고, 옮긴 그림이 있으면 다시 잰다
            ctx["fig_pass1"] = {f["fig"]: f for f in figm}
            ctx["placements"] = place_figures(figm, self.t)
            # 넓은 표 배치(검증 V-01) — 그 표만 돌리거나 칸 안 끊기. 책 전체를 줄이지 않는다
            ctx["table_pass1"] = {m["table"]: m for m in tblm}
            ctx["tables"] = place_tables(tblm, self.t)
            if any(v != "flow" for v in ctx["placements"].values()) or ctx["tables"]:
                first, total, overflow, version, _f, _t = self._pass1(work, units, title, ctx)
            vol = self._volumes(units, first, total)
            if not vol:
                rep = self._typeset(work, units, title, out, ctx, first)
                rep.overflow, rep.browser = overflow, version
            else:
                rep = None
                for n, sub in enumerate(vol, 1):
                    vtitle = f"{title} {n}권"
                    vunits = self._front(sub, vtitle)
                    vout = out.with_name(f"{out.stem}_{n}권{out.suffix}")
                    vfirst, _t, _o, _v, _f, _tb = self._pass1(work, vunits, vtitle, ctx)
                    r = self._typeset(work, vunits, vtitle, vout, ctx, vfirst)
                    per = {k: v for k, v in r.to_dict().items() if k != "volumes"}
                    per["title"] = vtitle
                    if rep is None:
                        rep = r
                        rep.volumes = []
                    else:  # 합계는 권을 더한 값, 쪽 번호 목록은 권마다(volumes)에만
                        rep.pages += r.pages
                        rep.type3_fonts += r.type3_fonts
                        rep.outline_count += r.outline_count
                        rep.link_count += r.link_count
                        rep.blank_pages += r.blank_pages
                        rep.dividers += r.dividers
                        rep.synthetic_italic += r.synthetic_italic
                        rep.chapter_start_wrong += r.chapter_start_wrong
                        rep.figure_errors += r.figure_errors
                        rep.even_pad += r.even_pad
                        rep.title_meta = rep.title_meta and r.title_meta
                        rep.figures += r.figures
                        rep.figures_below_min += r.figures_below_min
                        rep.figures_split += r.figures_split
                        rep.figure_fonts_off += r.figure_fonts_off
                        rep.figures_below_small += r.figures_below_small
                        rep.local_links += r.local_links
                        rep.figures_clipped += r.figures_clipped
                        rep.tables_rotated += r.tables_rotated
                        rep.tables_wrapped += r.tables_wrapped
                        rep.type3_chars += r.type3_chars
                    rep.volumes.append(per)
                rep.path = out.name
                rep.blank_ratio = round(rep.blank_pages / rep.pages, 4) if rep.pages else 0.0
                rep.underfilled_pages, rep.chapter_starts, rep.recto_starts = [], [], []
                rep.overflow, rep.browser = overflow, version
        finally:
            shutil.rmtree(work, ignore_errors=True)
        rep.allow_small_figures = allow_small_figures
        rep.dropped_links = [d for p in pages for d in p.dropped_links]
        rep.write(out.parent)
        return rep

    # ── 내부 ──
    def _front(self, body_units: list[Unit], title: str) -> list[Unit]:
        """권 하나의 단위 — 앞붙이(반표제지·표제지·차례)를 권 제목으로 다시 붙인다."""
        p = self.profile
        front = []
        if p.blank_pages:
            front.append(Unit("u-halftitle", "halftitle", title, True, True))
        front += [Unit("u-title", "title", title, p.blank_pages, True),
                  Unit("u-toc", "toc", "차례", p.blank_pages, True)]
        return front + body_units

    def _volumes(self, units: list[Unit], first: dict[str, int], total: int) -> list[list[Unit]]:
        body = [u for u in units if not u.front]
        chaps = [(str(u.part), u.key, first[u.key]) for u in body if u.kind in ("chap", "back")]
        blanks, _final = place_blanks([(u.key, u.recto) for u in units], first)
        cuts, _kind = split_volumes(chaps, total_pages=total + len(blanks),
                                    max_pages=self.profile.volume_max_pages)
        if not cuts:
            return []
        keys = [c[1] for c in chaps]
        starts = [body.index(next(u for u in body if u.key == keys[c])) for c in cuts]
        # 간지가 있으면 그 부의 간지부터 다음 권으로
        starts = [s - 1 if s > 0 and body[s - 1].kind == "part" else s for s in starts]
        edges = [0, *starts, len(body)]
        return [body[a:b] for a, b in pairwise(edges) if b > a]

    def _html(self, units, title, ctx, blanks, numbers) -> str:
        tp = ctx.get("title_page")
        return assemble_html(units, ctx["pages"], tokens=self.t, title=title,
                             ir_parts=ctx["ir_parts"], blanks=blanks, numbers=numbers,
                             math=ctx["math"], subtitle=ctx["subtitle"],
                             placements=ctx.get("placements"), tables=ctx.get("tables"),
                             title_page=replace(tp, title=title) if tp is not None else None)

    def _print_html(self, work: Path, name: str, text: str, *, channel: str, measure: bool
                    ) -> tuple[Path, list[dict], str, list[dict], list[dict], list[dict]]:
        src = work / f"{name}.html"
        src.write_bytes(text.encode("utf-8"))
        pdf = work / f"{name}.pdf"
        overflow, version, figs, figm, tblm = _print(
            src, pdf, channel=channel, width_px=self.t.px("print.page.text_width"),
            tol=self.t.px("print.check.width_tolerance"), measure=measure,
            table_box_px=self.t.px("print.page.text_height") * FIG_PAGE_FILL)
        return pdf, overflow, version, figs, figm, tblm

    def _unit_pages(self, pdf: Path, units: list[Unit]) -> tuple[dict[str, int], dict]:
        dests = _dest_pages(pdf)
        missing = [u.key for u in units if u.key not in dests]
        if missing:
            raise PdfBookError(f"인쇄된 PDF에서 단위 자리를 찾지 못함: {missing[:5]}")
        return {u.key: dests[u.key][0] for u in units}, dests

    def _pass1(self, work, units, title, ctx):
        pdf, overflow, version, _figs, figm, tblm = self._print_html(
            work, "pass1", self._html(units, title, ctx, [], None),
            channel=ctx["channel"], measure=True)
        first, _d = self._unit_pages(pdf, units)
        from pypdf import PdfReader

        return first, len(PdfReader(pdf).pages), overflow, version, figm, tblm

    def _typeset(self, work, units, title, out, ctx, first) -> PdfReport:
        order = [(u.key, u.recto) for u in units]
        pdf = None
        for attempt in range(_MAX_PASSES):
            blanks, final = place_blanks(order, first)
            front = next((final[u.key] for u in units if not u.front), None)
            numbers = {u.key: (str(final[u.key] - front + 1) if not u.front and front is not None
                               else _roman(final[u.key] + 1)) for u in units}
            pdf, _o, _v, figs, figm, _tb = self._print_html(
                work, f"pass2_{attempt}", self._html(units, title, ctx, blanks, numbers),
                channel=ctx["channel"], measure=False)
            got, dests = self._unit_pages(pdf, units)
            if got == final:
                break
            # 차례 쪽번호 폭이 바뀌어 쪽이 밀렸다 — 실제 자리에서 빈 쪽을 빼고 다시 맞춘다
            done = 0
            for key, _r in order:
                done += key in blanks
                first[key] = got[key] - done
        total_pages = _page_count(pdf)
        front_pages = front if front is not None else total_pages
        outline = self._outline(units, ctx, dests)
        box = self._text_box()
        # 장 첫 쪽(장·뒷붙이 단위가 시작하는 쪽)은 머리글을 걷는다 — 본문 제목과 겹쳐 보인다
        opening = {got[u.key] for u in units if u.kind in ("chap", "back")}
        padded = finalize_pdf(pdf, out, title=title, outline=outline, front_pages=front_pages,
                     source_hash=ctx["source_hash"] + ("" if title == ctx["ir"].title else title),
                     no_head_pages=opening, head_min_y=box[1],
                     even_total_pages=self.profile.even_total_pages,
                     author=ctx["meta"].author, date=ctx["meta"].date,
                     date_precision=ctx["meta"].precision)
        firsts = {final[u.key] for u in units}
        figures, split, fonts_off, clipped = self._figure_rows(figm, dests, ctx)
        rotated, wrapped = self._table_rows(dests, ctx)
        fig_pages = {f["page"] - 1 for f in figures if f["placement"] != "flow"}
        m = inspect_pdf(out, expected_title=title, text_box=box, fill_min=self.profile.fill_min,
                        skip_fill=firsts | {final[k] - 1 for k in blanks} | fig_pages)
        wrong = [u.title for u in units if u.recto and got[u.key] % 2 == 1]
        return PdfReport(
            path=out.name, kind=self.profile.kind, pages=m["pages"],
            body_pt_mode=m["body_pt_mode"], body_share=m["body_share"],
            type3_fonts=m["type3_fonts"], title_meta=m["title_meta"],
            outline_count=m["outline_count"], link_count=m["link_count"],
            local_links=m["local_links"],
            chapter_start_wrong=wrong, overflow=[], blank_pages=m["blank_pages"],
            dividers=sum(1 for u in units if u.kind == "part"),
            synthetic_italic=m["synthetic_italic"], underfilled_pages=m["underfilled_pages"],
            layout_rules=list(self.profile.layout_rules),
            chapter_starts=[got[u.key] + 1 for u in units if u.kind == "chap"],
            recto_starts=[got[u.key] + 1 for u in units if u.recto],
            toc_page=got["u-toc"] + 1, front_pages=front_pages,
            blank_ratio=round(m["blank_pages"] / m["pages"], 4) if m["pages"] else 0.0,
            figure_errors=list(figs), even_pad=int(padded), figures=figures,
            figures_below_min=below_min(figures, ctx["fig_pass1"], ctx["placements"], self.t),
            figures_split=split, figure_fonts_off=fonts_off,
            figures_below_small=below_small(figures, self.t), figures_clipped=clipped,
            tables_rotated=rotated, tables_wrapped=wrapped, type3_chars=m["type3_chars"])

    def _table_rows(self, dests: dict, ctx: dict) -> tuple[list[dict], list[dict]]:
        """넓은 표 배치 → (돌린 표, 칸 안 끊기 표) 행 — 표 id·PDF 쪽(1부터)·1회차 폭(px)·글 앞부분."""
        rows: dict[str, list[dict]] = {"rotate90": [], "wrap": []}
        for tid, place in sorted(ctx.get("tables", {}).items(), key=lambda kv: _id_key(kv[0])):
            m = ctx.get("table_pass1", {}).get(tid, {})
            start = dests.get(tid, (None,))[0]
            rows[place].append({"table": tid, "unit": m.get("unit", ""),
                                "page": start + 1 if start is not None else None,
                                "width": m.get("width", 0), "text": m.get("text", "")})
        return rows["rotate90"], rows["wrap"]

    def _figure_rows(self, figm: list[dict], dests: dict, ctx: dict
                     ) -> tuple[list[dict], list[str], list[dict], list[dict]]:
        """마지막 인쇄 실측 → 그림 행(PDF 쪽 1부터)·두 쪽에 걸친 그림·본문 글꼴이 아닌 그림·잘린 그림 글."""
        body = norm_family(self.t.css("font.body"))
        rows, split, off, clipped = [], [], [], []
        for f in figm:
            fid = f["fig"]
            start = dests.get(fid, (None,))[0]
            end = dests.get(f"{fid}-end", (start,))[0]
            p1 = ctx["fig_pass1"].get(fid, {})
            row = {"fig": fid, "unit": f.get("unit", ""),
                   "page": start + 1 if start is not None else None,
                   "end_page": end + 1 if end is not None else None,
                   "placement": ctx["placements"].get(fid, "flow"), "min_pt": f["min_pt"],
                   "flow_min_pt": p1.get("min_pt", f["min_pt"]), "fonts": list(f["fonts"]),
                   "text_pt": list(f.get("text_pt") or [])}
            rows.append(row)
            if start is not None and end is not None and end != start \
                    and not self._at_page_top(end, start, dests.get(f"{fid}-end")):
                split.append(fid)
            bad = [x for x in f["fonts"] if norm_family(x) != body]
            if bad:
                off.append({"fig": fid, "page": row["page"], "fonts": bad})
            for c in f.get("clipped") or []:
                clipped.append({"fig": fid, "page": row["page"], "text": c.get("text", ""),
                                "need_w": c.get("need_w"), "box_w": c.get("box_w")})
        return rows, split, off, clipped

    def _at_page_top(self, end: int, start: int, dest) -> bool:
        """그림 끝 표지(높이 0)가 바로 다음 쪽 판면 맨 위에 있는가 — 그림이 한 쪽을 꽉 채우면 표지만 다음
        쪽으로 밀린다. 그 쪽에는 그림의 어떤 부분도 없으니 쪼개짐이 아니다(검증 F2 재렌더에서 확인).
        한계: 판면 맨 위에서 본문 한 줄(`print.size.body`) 안에 끝나는 꼬리(글 없는 그림 아래 여백 등)는
        쪼개짐으로 잡지 않는다. 캡션 한 줄(작은 글자 x 줄 간격 + 여백)은 그보다 길어 잡힌다."""
        if end != start + 1 or not dest or dest[1] is None:
            return False
        return dest[1] >= self._text_box()[1] - self.t.pt("print.size.body")

    def _outline(self, units: list[Unit], ctx: dict, dests: dict) -> list[OutlineItem]:
        """책갈피 3단 — 부(1) · 장(2) · 절(3), 앞붙이 차례·뒷붙이는 1단. 순서·이름은 IR에서."""
        items = [OutlineItem("차례", 1, *dests["u-toc"])]
        parts = ctx["ir_parts"]
        seen: set[int] = set()
        pages = ctx["pages"]
        for u in units:
            if u.part is not None and u.part not in seen and u.kind in ("part", "chap"):
                seen.add(u.part)
                items.append(OutlineItem(parts[u.part][1], 1, *dests[u.key]))
            if u.kind == "chap":
                items.append(OutlineItem(u.title, 2, *dests[u.key]))
                for hid, text in pages[u.page].sections:
                    if hid in dests:
                        items.append(OutlineItem(text, 3, *dests[hid]))
            elif u.kind == "back":
                items.append(OutlineItem(u.title, 1, *dests[u.key]))
        return items

    def _text_box(self) -> tuple[float, float]:
        t = self.t
        bottom = t.pt("print.page.margin.bottom")
        return bottom, bottom + t.pt("print.page.text_height")


def _id_key(tid: str) -> tuple:
    """`tdtbl-<쪽>-<n>` → (쪽, n) 정렬 열쇠 — 글자 순(10이 2 앞)이 아닌 쪽 순."""
    return tuple(int(x) if x.isdigit() else x for x in tid.split("-"))


def _page_count(pdf: Path) -> int:
    from pypdf import PdfReader

    return len(PdfReader(pdf).pages)


def _roman(n: int) -> str:
    vals = ((1000, "m"), (900, "cm"), (500, "d"), (400, "cd"), (100, "c"), (90, "xc"),
            (50, "l"), (40, "xl"), (10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i"))
    out = ""
    for v, s in vals:
        while n >= v:
            out += s
            n -= v
    return out


__all__ = ["ASSETS_DIR", "OutlineItem", "PdfBookError", "PdfBookExporter", "PdfProfile",
           "PdfReport", "PdfUnavailableError", "assemble_html", "collect_pages", "finalize_pdf",
           "inspect_pdf", "load_pdf_profile", "page_css", "page_urls_for", "pdf_date",
           "place_blanks", "plan_units", "read_pdf_profile", "split_volumes"]
