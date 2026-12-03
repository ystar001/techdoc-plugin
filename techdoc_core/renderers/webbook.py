"""웹북(Web Book) 렌더러 — 카드 JSON·편집된 md → IR → file:// 정적 다중 페이지 HTML (LLM 0회).

자식 프로젝트마다 복붙되던 `build_webbook.py`를 plugin으로 승격 (F52, 워크스트림 A).
v1.12-b6부터 두 입력 모두 중간 표현 IR(`techdoc_core.render.ir` — 순서·장 md·절)을 만든 뒤
`_write_book_from_ir`로 쓴다(F93 부분 대응). 장 md는 `markdown_tree.render_group_md`(F13·F22·F32),
md→html은 `webbook_md2html`(수식 F38·mermaid F48 보호·상자 5종 범용 class).

본문 쪽: 왼쪽 트리 사이드바 · 머리 막대 전문 검색(쪽 전문 색인, 쪽 경계 조각 지연 적재) ·
경로(부 - 장 - 절) · 오른쪽 「이 페이지」 레일(h2·h3) · 글자 단계(본문 > 표 = 캡션 = 그림).
mermaid·MathJax는 플러그인 동봉본(`assets/vendor/`, D-3)을 그 쪽에 필요할 때만 싣는다 — CDN 없음.

디자인: 테마 선택식(`--theme`) — 구조(사이드바·표지·지면 시트·검색·pager)는 공유,
색 팔레트만 테마로 교체. light(정갈 라이트, 기본)·green(그린 리포트, 옛 classic)·
premium(다크 에디토리얼)·slate(다크) 4종. 디자인 값(색·치수·선·그림자)은 이 파일에 두지 않고
토큰(`bundles/core/tokens*.yaml`·`themes/`, 설정 층 겹침)에서만 읽는다 (v1.12-a3, F92 —
`scripts.check_design_literals`가 리터럴을 막는다).

출력: output_dir/
  ├── index.html                (책 표지만 — 본문·목차·사이드바 없음, v1.12 `webbook_cover`)
  ├── contents.html             (목차 + 분량 통계)
  ├── assets/{webbook.css, webbook-reader.css, webbook.js, search.js}
  ├── assets/search/{manifest.js, NN.js}   (전문 색인 — 검색창을 처음 쓸 때 불러온다)
  ├── assets/vendor/{mermaid,mathjax}/      (쓰는 쪽이 있을 때만, LICENSE 포함)
  ├── assets/vendor/pretendard/             (동봉 본문 글꼴 woff2 + LICENSE — 토큰 첫 글꼴일 때, V-90)
  └── <Part-dir>/<card_id>.html  (Part별 카드/병합 페이지)

단일 파일 render(`scripts.render`)와 독립 — opt-in 경로.
"""
from __future__ import annotations

import html as _html
import json
import posixpath
import re
import shutil
from pathlib import Path

from techdoc_core.design.fonts import FONT_DIR, body_font_face_css, bundled_body_fonts
from techdoc_core.design.fonts import LICENSE_FILE as FONT_LICENSE
from techdoc_core.design.tokens import THEME_ALIASES as TOKEN_THEME_ALIASES
from techdoc_core.design.tokens import Tokens, load_tokens, themes_dir
from techdoc_core.localize import localize_terms
from techdoc_core.render.ir import IRBook, assemble_ir_from_cards, assemble_ir_from_md
from techdoc_core.render.variant import ExcludeConfig, apply_variant
from techdoc_core.renderers.cite import (
    DEFAULT_CITATION,
    REFERENCES_PAGE,
    CiteIndex,
    anchor,
    cited_ids,
)
from techdoc_core.renderers.markdown_tree import (
    RENDERED_CARD_FIELDS,  # noqa: F401 — 웹북 장 md는 트리 렌더러가 만든다: 실리는 카드 칸이 같다(F117)
    MarkdownTreeExporter,
    card_id_of,
    load_card,
    safe_dirname,
    series_key_of,
)
from techdoc_core.renderers.webbook_cover import (
    COVER_CSS,
    cover_labels,
    load_cover_spec,
    render_cover_page,
    resolve_cover,
)
from techdoc_core.renderers.webbook_md2html import (
    anchor_captions,
    has_math,
    link_figure_refs,
    md_to_html,
)
from techdoc_core.routing_config import DEFAULT_ROUTING, chapter_label

# ── 테마(색 팔레트) — 값은 토큰 테마 파일(bundles/core/themes/)에서만 (v1.12-a3, F92) ──
# 구조는 _STRUCT 공유, 테마 :root 변수(--ink 등)는 토큰 `color.theme.<변수>`에서 만든다.
_DEFAULT_THEME = "light"  # 중립 기본 — 한 기관의 색을 모든 문서의 기본으로 두지 않음(E18 6)
# 옛 이름 → 지금 이름 (하위 호환). classic은 v1.10.1~v1.10.2의 기본 그린 테마였다.
THEME_ALIASES: dict[str, str] = dict(TOKEN_THEME_ALIASES)
THEME_NAMES: tuple[str, ...] = tuple(sorted(p.stem for p in themes_dir().glob("*.yaml")))
_THEME_PREFIX = "color.theme."


def resolve_theme(theme: str) -> str:
    """테마 이름 → 실제 테마(별칭 풀기, 모르는 이름은 기본 테마)."""
    name = THEME_ALIASES.get(theme, theme)
    return name if name in THEME_NAMES else _DEFAULT_THEME


# 구조·컴포넌트 CSS (색은 테마 var(), 치수·선·그림자는 토큰 var(--tok-*)) — 모든 테마 공유.
# `$tok(이름)`은 var()를 쓸 수 없는 자리(@media 조건)라 빌드 때 토큰 값으로 바꿔 넣는다.
_STRUCT = """\
:root{--sb:var(--tok-web-layout-sidebar-w);--radius:var(--tok-web-radius-sheet);
  --mono:ui-monospace,SFMono-Regular,"JetBrains Mono",Menlo,Consolas,monospace;
  --sans:-apple-system,BlinkMacSystemFont,"Segoe UI","Pretendard","Malgun Gothic","Apple SD Gothic Neo",sans-serif;
  --serif:"Iowan Old Style","Apple Garamond",Georgia,"Nanum Myeongjo","Batang",serif;}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;background:var(--page);color:var(--fg);
  font:var(--tok-web-size-body)/1.75 var(--sans);-webkit-font-smoothing:antialiased;text-rendering:optimizeLegibility}
a{color:var(--accent);text-decoration:none}
a:hover{text-decoration:underline}

.layout{display:grid;grid-template-columns:var(--sb) 1fr;min-height:100vh}
.sidebar{position:sticky;top:0;height:100vh;overflow-y:auto;background:var(--ink);
  color:var(--ink-fg);border-right:var(--tok-web-line-hair) solid var(--ink-line)}
.sidebar::-webkit-scrollbar{width:var(--tok-web-layout-scrollbar-w)}.sidebar::-webkit-scrollbar-thumb{background:var(--ink-line);border-radius:var(--tok-web-radius-scroll)}
.content{min-width:0;display:flex;flex-direction:column;background:var(--page)}
.topbar{position:sticky;top:0;z-index:5;display:flex;align-items:center;gap:1rem;
  padding:.85rem 2rem;background:color-mix(in srgb,var(--page) 86%,transparent);
  backdrop-filter:blur(var(--tok-web-blur-topbar));border-bottom:var(--tok-web-line-hair) solid var(--line)}
.topbar .doc-title{font-weight:700;font-size:.9rem;color:var(--mut);
  white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.topbar .search{flex:1;max-width:var(--tok-web-layout-search-max-w);margin-left:auto;position:relative}
.topbar .search::before{content:"⌕";position:absolute;left:.7rem;top:50%;transform:translateY(-50%);
  color:var(--mut);font-size:1.05rem}
.topbar input{width:100%;padding:.55rem .9rem .55rem 2rem;border-radius:var(--tok-web-radius-input);border:var(--tok-web-line-hair) solid var(--line);
  background:var(--soft);color:var(--fg);font:inherit;font-size:.9rem}
.topbar input:focus{outline:none;border-color:var(--accent);box-shadow:0 0 0 var(--tok-web-line-focus) var(--accent-soft)}

main.article{max-width:var(--tok-web-layout-content-max-w);width:calc(100% - 3rem);margin:2.4rem auto 5rem;background:var(--sheet);
  border:var(--tok-web-line-hair) solid var(--line);border-radius:var(--radius);padding:3.4rem 3.6rem 4rem;
  box-shadow:var(--tok-web-shadow-sheet)}

.brand{display:flex;align-items:center;gap:.7rem;padding:1.4rem 1.4rem;
  border-bottom:var(--tok-web-line-hair) solid var(--ink-line);color:var(--ink-fg);font-weight:750;letter-spacing:-.01em}
.brand .mark{width:var(--tok-web-layout-brand-mark);height:var(--tok-web-layout-brand-mark);border-radius:var(--tok-web-radius-nav);flex:none;
  background:linear-gradient(135deg,var(--accent-2),var(--accent));display:grid;place-items:center;
  color:var(--tok-color-on-accent-dark);font-weight:900;font-size:.95rem}
.brand small{display:block;font-weight:500;font-size:.7rem;color:var(--ink-mut);
  letter-spacing:.12em;text-transform:uppercase;margin-top:.15rem}
.nav{padding:1rem .7rem 3rem}
.nav .part{margin:.2rem 0 .6rem}
.nav .part>.plabel{display:flex;align-items:center;gap:.45rem;width:100%;padding:.5rem .7rem;
  background:none;border:0;color:var(--gold);font:inherit;font-weight:700;font-size:.68rem;
  letter-spacing:.13em;text-transform:uppercase;cursor:pointer}
.nav .part>.plabel .chev{transition:transform .15s;font-size:.62rem;color:var(--ink-mut)}
.nav .part.collapsed .chev{transform:rotate(-90deg)}
.nav .part.collapsed ul{display:none}
.nav ul{list-style:none;margin:.15rem 0 .4rem;padding:0}
.nav li a{display:block;padding:.46rem .8rem;border-radius:var(--tok-web-radius-nav);color:var(--ink-mut);
  font-size:.9rem;line-height:1.45;border-left:var(--tok-web-line-nav-active) solid transparent}
.nav li a:hover{background:var(--ink-2);color:var(--ink-fg);text-decoration:none}
.nav li a.active{background:linear-gradient(90deg,var(--accent-soft),transparent);
  border-left-color:var(--accent-2);color:var(--nav-active-fg);font-weight:600}

.article h1{font-family:var(--serif);font-size:2.35rem;line-height:1.16;letter-spacing:-.01em;
  margin:0 0 .3rem;font-weight:800;color:var(--heading)}
.article h1+p,.article h1+h2{margin-top:1.3rem}
.article>h1::after{content:"";display:block;width:var(--tok-web-rule-h1-w);height:var(--tok-web-rule-h1-h);margin:1.1rem 0 0;
  border-radius:var(--tok-web-radius-bar);background:linear-gradient(90deg,var(--gold),transparent)}
.article h2{font-size:1.42rem;margin:2.6rem 0 .9rem;font-weight:750;letter-spacing:-.01em;
  padding-left:.9rem;border-left:var(--tok-web-line-heading) solid var(--accent);color:var(--heading)}
.article h3{font-size:1.13rem;margin:1.9rem 0 .5rem;font-weight:700;color:var(--fg)}
.article p{margin:.9rem 0}
.article ul,.article ol{margin:.8rem 0;padding-left:1.35rem}
.article li{margin:.32rem 0}
.article li::marker{color:var(--accent)}
.article strong{color:var(--heading);font-weight:700}
.article blockquote{margin:1.4rem 0;padding:.9rem 1.2rem;background:var(--soft);
  border-left:var(--tok-web-line-quote) solid var(--gold);border-radius:0 var(--tok-web-radius-quote) var(--tok-web-radius-quote) 0;color:var(--mut)}
.ref{font-size:.78em;color:var(--accent);font-weight:600;vertical-align:.18em;
  padding:0 .1em;text-decoration:none}

.table-wrap{overflow-x:auto;margin:1.6rem 0;border:var(--tok-web-line-hair) solid var(--line);border-radius:var(--tok-web-radius-box);
  box-shadow:var(--tok-web-shadow-subtle)}
table{border-collapse:collapse;width:100%;font-size:.9rem}
th,td{padding:.68rem .95rem;text-align:left;border-bottom:var(--tok-web-line-hair) solid var(--line)}
thead th{background:var(--th-bg);color:var(--th-fg);font-weight:650;letter-spacing:.01em;
  border-bottom:0;white-space:nowrap}
tbody tr:nth-child(even){background:var(--soft)}
tbody tr:hover{background:var(--accent-soft)}
tbody tr:last-child td{border-bottom:0}

pre{background:var(--pre-bg);color:var(--pre-fg);border-radius:var(--tok-web-radius-box);padding:1.1rem 1.3rem;
  overflow-x:auto;font:.85rem/1.6 var(--mono);margin:1.4rem 0}
:not(pre)>code{background:var(--soft);border:var(--tok-web-line-hair) solid var(--line);border-radius:var(--tok-web-radius-code);
  padding:.08em .42em;font:.85em var(--mono);color:var(--code-fg)}
pre.mermaid{background:var(--soft);color:inherit;text-align:center;padding:1.6rem;border:var(--tok-web-line-hair) solid var(--line)}

.pager{display:flex;gap:1rem;margin-top:3.6rem;padding-top:1.8rem;border-top:var(--tok-web-line-hair) solid var(--line)}
.pager a{flex:1;display:block;padding:1rem 1.2rem;border:var(--tok-web-line-hair) solid var(--line);border-radius:var(--tok-web-radius-box);
  background:var(--sheet);transition:.16s}
.pager a:hover{border-color:var(--accent);box-shadow:var(--tok-web-shadow-lift) var(--accent-soft);
  transform:translateY(var(--tok-web-motion-lift));text-decoration:none}
.pager a.next{text-align:right}
.pager .dir{display:block;font-size:.7rem;color:var(--mut);text-transform:uppercase;letter-spacing:.09em}
.pager .lbl{display:block;font-weight:700;margin-top:.25rem;color:var(--fg)}

.cover{background:var(--ink);color:var(--ink-fg);min-height:100vh}
.hero{position:relative;overflow:hidden;padding:9vh 8vw 7vh;background:var(--hero-bg)}
.hero::after{content:"";position:absolute;inset:0;pointer-events:none;
  background-image:linear-gradient(color-mix(in srgb,var(--ink-fg) 6%,transparent) var(--tok-web-line-hair),transparent var(--tok-web-line-hair)),
    linear-gradient(90deg,color-mix(in srgb,var(--ink-fg) 6%,transparent) var(--tok-web-line-hair),transparent var(--tok-web-line-hair));
  background-size:var(--tok-web-layout-hero-grid) var(--tok-web-layout-hero-grid);mask-image:radial-gradient(80% 60% at 60% 20%,var(--tok-web-mask-solid),transparent)}
.hero>*{position:relative}
.eyebrow{font-size:.78rem;font-weight:800;letter-spacing:.24em;text-transform:uppercase;color:var(--gold)}
.hero h1{font-family:var(--serif);font-size:clamp(2.6rem,7vw,5rem);line-height:1.02;
  letter-spacing:-.02em;margin:1rem 0 .2rem;font-weight:850;color:var(--hero-fg);max-width:16ch}
.hero .rule{width:var(--tok-web-rule-hero-w);height:var(--tok-web-rule-hero-h);margin:1.6rem 0 1.3rem;
  background:linear-gradient(90deg,var(--gold),transparent)}
.cover-logo{height:var(--tok-web-logo-hero-h);width:auto;margin-bottom:1.8rem;display:block}
.hero .subtitle{font-size:1.15rem;color:var(--ink-fg);opacity:.86;font-weight:500;
  margin:.1rem 0 0;max-width:42ch;line-height:1.4}
.insts{display:flex;gap:.6rem;flex-wrap:wrap;margin-top:1.3rem}
.inst{display:inline-flex;align-items:center;padding:.34rem .95rem;border-radius:var(--tok-web-radius-pill);
  font-size:.8rem;font-weight:600;color:var(--ink-fg);
  border:var(--tok-web-line-hair) solid color-mix(in srgb,var(--ink-fg) 34%,transparent)}
.badges{display:flex;gap:.6rem;flex-wrap:wrap;margin-top:.4rem}
.badge{display:inline-flex;align-items:center;padding:.36rem .95rem;border-radius:var(--tok-web-radius-pill);font-size:.78rem;
  font-weight:650;border:var(--tok-web-line-hair) solid var(--ink-line);color:var(--ink-fg)}
.badge.edition{background:linear-gradient(135deg,var(--accent),var(--accent-2));border-color:transparent;color:var(--tok-color-on-accent-dark)}
.badge.version{color:var(--ink-mut)}
.cover .meta{color:var(--ink-mut);font-size:.92rem;margin-top:1.4rem;letter-spacing:.01em}
.stat-row{display:flex;flex-wrap:wrap;gap:.9rem;margin:2.2rem 0 .3rem}
.stat-chip{flex:1;min-width:var(--tok-web-layout-stat-min-w);background:color-mix(in srgb,var(--ink-fg) 7%,transparent);
  border:var(--tok-web-line-hair) solid var(--ink-line);border-radius:var(--tok-web-radius-box);padding:1rem 1.2rem}
.stat-chip .num{font-family:var(--serif);font-size:1.85rem;font-weight:800;color:var(--gold);line-height:1}
.stat-chip .lbl{font-size:.75rem;color:var(--ink-mut);margin-top:.45rem;letter-spacing:.05em}
.btn-primary{display:inline-flex;align-items:center;gap:.5rem;margin-top:1.8rem;padding:.72rem 1.5rem;
  border-radius:var(--tok-web-radius-pill);background:linear-gradient(135deg,var(--accent),var(--accent-2));color:var(--tok-color-on-accent-light);
  font-weight:750;font-size:.95rem;box-shadow:var(--tok-web-shadow-lift) var(--accent-soft)}
.btn-primary:hover{text-decoration:none;filter:brightness(1.08)}
.toc{padding:4vh 8vw 8vh}
.toc-h{font-size:.8rem;font-weight:800;letter-spacing:.2em;text-transform:uppercase;
  color:var(--ink-mut);margin-bottom:1.6rem}
.part-row{display:grid;grid-template-columns:var(--tok-web-layout-part-num-col) 1fr;gap:1.4rem;padding:1.8rem 0;
  border-top:var(--tok-web-line-hair) solid var(--ink-line)}
.part-row .num{font-family:var(--serif);font-size:2.6rem;font-weight:800;line-height:1;
  color:transparent;-webkit-text-stroke:var(--tok-web-line-stroke) color-mix(in srgb,var(--gold) 65%,transparent)}
.part-row .plabel{font-size:1.15rem;font-weight:750;color:var(--hero-fg);margin:.2rem 0 1rem}
.part-row ul{list-style:none;margin:0;padding:0;columns:2;column-gap:2.2rem}
.part-row li{break-inside:avoid;margin:.15rem 0}
.part-row li a{display:block;padding:.4rem .1rem;color:var(--ink-mut);font-size:.94rem;
  border-bottom:var(--tok-web-line-hair) solid var(--ink-line)}
.part-row li a:hover{color:var(--accent-2)}

.menu-btn{display:none;background:var(--soft);border:var(--tok-web-line-hair) solid var(--line);border-radius:var(--tok-web-radius-nav);
  color:var(--fg);font-size:1.1rem;padding:.3rem .6rem;cursor:pointer}
@media (max-width:$tok(web.layout.breakpoint)){
  .layout{grid-template-columns:1fr}
  .sidebar{position:fixed;left:0;top:0;width:var(--sb);z-index:20;transform:translateX(-100%);
    transition:transform .2s;box-shadow:var(--tok-web-shadow-drawer)}
  .sidebar.open{transform:none}
  .menu-btn{display:inline-block}
  main.article{padding:2rem 1.4rem 3rem;width:calc(100% - 1.6rem)}
  .part-row{grid-template-columns:1fr}.part-row ul{columns:1}
}
"""


_TOK_FILL = re.compile(r"\$tok\(([a-z0-9_.-]+)\)")


def _theme_root(t: Tokens) -> str:
    """테마 토큰 `color.theme.<변수>` → `:root{--<변수>:값;…}` (이름순, 결정론)."""
    names = sorted(n for n in t.names() if n.startswith(_THEME_PREFIX))
    return ":root{" + "".join(f"--{n[len(_THEME_PREFIX):]}:{t.get(n)};" for n in names) + "}"


def _css(t: Tokens) -> str:
    """webbook.css — 테마 변수 + 토큰 변수(--tok-*) + 구조·표지 CSS. 값은 모두 토큰에서."""
    struct = _TOK_FILL.sub(lambda m: t.css(m.group(1)), _STRUCT + COVER_CSS)
    return _theme_root(t) + "\n:root{\n" + t.css_vars() + "}\n" + struct


def _tokens_for(theme: str, tokens: Tokens | None) -> Tokens:
    """주어진 토큰(설정 층 반영)이 있으면 그것, 없으면 본체 + 테마(모르는 이름은 기본 테마)."""
    return tokens if tokens is not None else load_tokens(theme=resolve_theme(theme))


# ── 정적 자산 (v1.12-b6) — 읽기 층 CSS·쪽 동작 JS·검색 JS는 파일로, 값은 토큰 var()만 ──
ASSETS_DIR = Path(__file__).resolve().parent / "assets"
VENDOR_DIR = ASSETS_DIR / "vendor"
_READER_CSS = "webbook-reader.css"  # 본문 쪽 전용 읽기 층 — 원본·출력 이름 같음, 기본 층 뒤에 싣는다
IR_FIGS = "figs"  # IR 그림 폴더 이름(`render/ir/figs/`) — 웹북은 `assets/figs/`로 옮겨 싣는다
# 검색 색인 조각 하나의 대략 글자 수 — 쪽 경계에서만 나눈다(쪽 하나를 둘로 쪼개지 않음, 글을 자르지 않음)
_SEARCH_CHUNK_CHARS = 400_000

# 표지·목차 머리 — 스크립트 없음(수식·도표가 없는 쪽, 오프라인)
_STATIC_HEAD = """\
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="stylesheet" href="{p}assets/webbook.css">"""

# 수식 쪽만 싣는다 — 동봉 MathJax `tex-svg-full`(모든 TeX 확장·글꼴을 품은 한 파일, b6 리뷰 1차:
# autoload 확장 파일 없이 \boldsymbol·\cancel·\ce 등이 오프라인에서 그려진다). 표기는 이전과 같다.
# 메뉴·탐색기·보조 MathML을 꺼서 SRE(음성 규칙)를 jsdelivr에서 부르는 경로를 막는다 — 네트워크 0.
_MATHJAX_FILE = "tex-svg-full.js"
_MATHJAX_CONFIG = ('<script>window.MathJax={tex:{inlineMath:[["$","$"]],displayMath:[["$$","$$"]]},'
                   'svg:{fontCache:"global"},options:{enableMenu:false,'
                   'menuOptions:{settings:{explorer:false,assistiveMml:false}}}};</script>')


def _esc(s: str) -> str:
    return _html.escape(s or "")


def _plain(html_str: str) -> str:
    """검색 색인용 평문 (태그 제거·공백 정리). 글자 상한 없음 — 쪽 전문(E18·F93)."""
    txt = re.sub(r"<[^>]+>", " ", html_str or "")
    return _html.unescape(re.sub(r"\s+", " ", txt)).strip()


def _write(path: Path, text: str) -> None:
    """UTF-8·`\\n` 줄끝으로 쓴다 — 운영체제와 무관하게 같은 바이트(G13)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


def mermaid_config_js() -> str:
    """mermaid 초기화 공용 함수 `window.tdMermaidConfig`(assets/mermaid-config.js) — 웹북·책 PDF가 함께 쓴다(F91)."""
    return (ASSETS_DIR / "mermaid-config.js").read_bytes().decode("utf-8").replace("\r\n", "\n")


def _asset_text(name: str, t: Tokens) -> str:
    """assets/<name> 원본 → `$tok(이름)`(@media 조건처럼 var()를 못 쓰는 자리)을 토큰 값으로."""
    src = (ASSETS_DIR / name).read_bytes().decode("utf-8").replace("\r\n", "\n")
    return _TOK_FILL.sub(lambda m: t.css(m.group(1)), src)


# ── 쪽 본문 후처리·추출 ──
_HEADING = re.compile(r'<h([23]) id="([^"]+)">(.*?)</h\1>', re.S)
# 그림·표 바로 옆의 기울임 한 줄 단락 = 캡션 (렌더러가 `*캡션*` 줄로 싣는다)
_CAPTION_AFTER = re.compile(
    r'(</table></div>|</pre>|<img\b[^>]*>\s*</p>)(\s*)<p><em>((?:(?!</p>).)*?)</em></p>', re.S)
_CAPTION_BEFORE = re.compile(
    r'<p><em>((?:(?!</p>).)*?)</em></p>(\s*)(<div class="table-wrap">)', re.S)


def _mark_captions(body: str) -> str:
    body = _CAPTION_AFTER.sub(r'\1\2<p class="caption"><em>\3</em></p>', body)
    return _CAPTION_BEFORE.sub(r'<p class="caption"><em>\1</em></p>\2\3', body)


def _rel(src_url: str, dst_url: str) -> str:
    """웹북 쪽 `src_url`에서 `dst_url`로 가는 상대 주소(둘 다 웹북 폴더 기준 POSIX 경로)."""
    return posixpath.relpath(dst_url, posixpath.dirname(src_url) or ".")


def _link_figures(records: list[dict]) -> None:
    """쪽마다 캡션에 앵커를 달고(쪽 안 같은 번호는 첫 것만, 책 안 같은 번호는 먼저 나온 쪽), 본문의
    「그림 N-N」「표 N-N」을 그 앵커로 잇는다(검증 V-79). 캡션 번호가 없는 참조는 글 그대로."""
    where: dict[str, str] = {}
    for r in records:
        r["body"], keys = anchor_captions(r["body"])
        for k in keys:
            where.setdefault(k, r["url"])
    for r in records:
        targets = {k: (f"#{k}" if u == r["url"] else f"{_rel(r['url'], u)}#{k}") for k, u in where.items()}
        r["body"] = link_figure_refs(r["body"], targets)


_CITE_A = re.compile(r'<a class="ref cite" data-ref="([^"]+)"')


def _is_reference_list_page(url: str) -> bool:
    """참고문헌 목록 쪽인가 — 이 렌더러의 참고문헌 쪽이거나, 원고 트리의 참고문헌 md에서 온 쪽(파일 이름에
    「참고문헌」, qc 어댑터 `_load_tree`의 reference_md 판정과 같은 규칙)."""
    return url == REFERENCES_PAGE or "참고문헌" in posixpath.basename(url)


def _mark_first_cites(records: list[dict]) -> dict[str, str]:
    """문헌마다 책에서 처음 인용한 링크에 앵커 `cite-<문헌 앵커>`를 달고 {문헌 id: 참고문헌 쪽에서 그 자리로
    가는 주소}를 돌려준다(검증 V-79 「본문으로」). 참고문헌 쪽은 웹북 맨 위 폴더에 있다.
    참고문헌 목록 쪽(원고 트리의 참고문헌 md)은 건너뛰고 본문 쪽에서만 찾는다 — 본문에 인용이 없는 문헌은
    링크를 달지 않는다(v1.12.1 M3 회귀)."""
    back: dict[str, str] = {}
    for r in records:
        if _is_reference_list_page(r["url"]):
            continue
        def repl(m: re.Match, url=r["url"]) -> str:
            rid = m.group(1)
            if rid in back:
                return m.group(0)
            back[rid] = f"{_rel(REFERENCES_PAGE, url)}#cite-{anchor(rid)}"
            return f'<a class="ref cite" data-ref="{rid}" id="cite-{anchor(rid)}"'  # class를 앞에 둔 꼴 그대로

        r["body"] = _CITE_A.sub(repl, r["body"])
    return back


def _headings(body: str) -> list[tuple[int, str, str]]:
    """본문 h2·h3 → [(단계, id, 평문 제목)] (본문 순서)."""
    return [(int(lv), hid, _plain(inner)) for lv, hid, inner in _HEADING.findall(body)]


def _needs(md: str, body: str) -> tuple[bool, bool]:
    """(mermaid 필요, 수식 필요) — 쪽 내용에서만 정한다(결정론). 수식은 md 수식 보호 결과로
    판정한다 — 통화 `$`·mermaid 안 `$`만 있는 쪽은 MathJax를 싣지 않는다(b6 리뷰 1차)."""
    return 'class="mermaid"' in body, has_math(md)


# 장 층 라벨 머리글 행 — 구조 CSS(바이트 고정)를 건드리지 않도록 인라인
_CHAP_STYLE = "padding:.5rem .8rem .15rem;font-size:.78rem;font-weight:700;opacity:.75"


def _sidebar(doc_title: str, nav: list, current_url: str, prefix: str) -> str:
    """좌측 트리 사이드바 HTML (current_url 강조)."""
    parts_html = []
    for part_label, pages in nav:
        lis = "\n".join(
            (f'<li><a data-url="{_esc(url)}" href="{prefix}{_esc(url)}"'
             f'{" class=active" if url == current_url else ""}>{_esc(label)}</a></li>')
            if url else f'<li class="chap" style="{_CHAP_STYLE}">{_esc(label)}</li>'  # 장 층 라벨(F62④)
            for url, label in pages
        )
        parts_html.append(
            '<div class="part">'
            f'<button class="plabel"><span class="chev">▾</span>{_esc(part_label)}</button>'
            f"<ul>{lis}</ul></div>"
        )
    mark = _esc(doc_title[:1]) if doc_title else "T"
    return (
        f'<aside class="sidebar">'
        f'<a class="brand" href="{prefix}index.html"><span class="mark">{mark}</span>'
        f"<span>{_esc(doc_title)}<small>TechDoc 웹북</small></span></a>"
        f'<nav class="nav"><a class="contents-link" href="{prefix}contents.html">목차</a>'
        f'{"".join(parts_html)}</nav></aside>'
    )


def _pager(prev: dict | None, nxt: dict | None, prefix: str) -> str:
    if not prev and not nxt:
        return ""
    left = (
        f'<a class="prev" href="{prefix}{_esc(prev["url"])}">'
        f'<span class="dir">← 이전</span><span class="lbl">{_esc(prev["title"])}</span></a>'
        if prev else "<span></span>"
    )
    right = (
        f'<a class="next" href="{prefix}{_esc(nxt["url"])}">'
        f'<span class="dir">다음 →</span><span class="lbl">{_esc(nxt["title"])}</span></a>'
        if nxt else "<span></span>"
    )
    return f'<nav class="pager">{left}{right}</nav>'


_CRUMB_SEP = chr(0x203A)  # 경로 구분자 (SINGLE RIGHT-POINTING ANGLE QUOTATION MARK)


def _breadcrumb(rec: dict, prefix: str) -> str:
    """경로 막대 — 부·장·절을 `›`(U+203A)로 잇는다 (장 층은 config `chapters` 라벨이 있을 때만). `<main>` 밖."""  # noqa: RUF002
    sep = f'<span class="sep" aria-hidden="true">{_CRUMB_SEP}</span>'
    items = [f'<a href="{prefix}contents.html#{rec["part_anchor"]}">{_esc(rec["part_label"])}</a>']
    if rec.get("chapter_label"):
        items.append(f'<span>{_esc(rec["chapter_label"])}</span>')
    items.append(f'<span aria-current="page">{_esc(rec["title"])}</span>')
    return f'<nav class="breadcrumb" aria-label="경로">{sep.join(items)}</nav>'


def _toc_rail(heads: list[tuple[int, str, str]]) -> str:
    """오른쪽 「이 페이지」 레일 — 본문 h2·h3. 제목이 없으면 레일도 없다. `<main>` 밖."""
    if not heads:
        return ""
    links = "".join(f'<a class="lv{lv}" href="#{_esc(hid)}">{_esc(text)}</a>'
                    for lv, hid, text in heads)
    return (
        '<aside class="toc-rail" aria-label="이 페이지"><div class="toc-sticky">'
        f'<div class="toc-head">이 페이지</div><nav>{links}</nav>'
        '<button class="rail-print" type="button">인쇄 · PDF로 저장</button>'
        "</div></aside>"
    )


def _page_head(prefix: str, mermaid: bool, math: bool) -> str:
    """본문 쪽 머리 — 기본 CSS + 읽기 층 CSS, 동봉 라이브러리는 그 쪽에 필요할 때만(D-3)."""
    out = [_STATIC_HEAD.format(p=prefix),
           f'<link rel="stylesheet" href="{prefix}assets/{_READER_CSS}">']
    if math:
        out += [_MATHJAX_CONFIG,
                f'<script defer src="{prefix}assets/vendor/mathjax/{_MATHJAX_FILE}"></script>']
    if mermaid:
        out.append(f'<script defer src="{prefix}assets/vendor/mermaid/mermaid.min.js"></script>')
    out += [f'<script defer src="{prefix}assets/webbook.js"></script>',
            f'<script defer src="{prefix}assets/search.js"></script>']
    return "\n".join(out)


def _page_html(doc_title: str, rec: dict, nav: list, prev: dict | None, nxt: dict | None) -> str:
    prefix = "../" * rec["url"].count("/")
    mermaid, math = rec["needs"]
    return (
        f'<!doctype html>\n<html lang="ko">\n<head>\n{_page_head(prefix, mermaid, math)}\n'
        f"<title>{_esc(rec['title'])} · {_esc(doc_title)}</title>\n</head>\n"
        f'<body class="wb-page">\n'
        f'<div class="layout">\n{_sidebar(doc_title, nav, rec["url"], prefix)}\n'
        f'<div class="content">'
        f'<div class="topbar"><button class="menu-btn" type="button" aria-label="목차 열기">☰</button>'
        f'<span class="doc-title">{_esc(doc_title)}</span>'
        f'<div class="search" role="search"><input type="search" placeholder="본문 전체 검색…  /"'
        f' aria-label="본문 전체 검색" autocomplete="off">'
        f'<div class="search-panel" hidden></div></div></div>\n'
        f'<div class="reader"><div class="reader-main">\n{_breadcrumb(rec, prefix)}\n'
        f'<main class="article" id="main">\n{rec["body"]}\n{_pager(prev, nxt, prefix)}\n</main>'
        f'</div>{_toc_rail(rec["heads"])}</div>'
        f"</div>\n</div>\n</body>\n</html>\n"
    )


def _search_files(records: list[dict]) -> tuple[list[str], list[str]]:
    """검색 색인 `{u,t,h,x}`(x = 쪽 전문, 상한 없음) → (조각 파일 이름, 조각 JS 글).

    쪽 경계에서만 나눈다 — 한 조각이 `_SEARCH_CHUNK_CHARS`를 넘으면 다음 쪽부터 새 조각.
    """
    chunks: list[list[dict]] = [[]]
    size = 0
    for r in records:
        entry = {"u": r["url"], "t": r["title"], "h": [h for _lv, _id, h in r["heads"]],
                 "x": _plain(r["body"])}
        n = len(entry["x"]) + len(entry["t"]) + sum(len(h) for h in entry["h"])
        if chunks[-1] and size + n > _SEARCH_CHUNK_CHARS:
            chunks.append([])
            size = 0
        chunks[-1].append(entry)
        size += n
    width = max(2, len(str(len(chunks))))
    names = [f"{i:0{width}d}.js" for i in range(1, len(chunks) + 1)]
    bodies = ["(window.TD_SEARCH=window.TD_SEARCH||[]).push("
              + json.dumps(c, ensure_ascii=False) + ");\n" for c in chunks]
    return names, bodies


def _part_anchor(i: int) -> str:
    """목차의 부 줄 앵커 (1부터) — 본문 쪽 경로 막대가 여기로 간다."""
    return f"part-{i:02d}"


def _contents_html(doc_title: str, nav: list) -> str:
    """목차 페이지 (v1.12 — 표지에서 분리). 분량 통계·Part별 페이지 목록."""
    total_pages = sum(1 for _label, pages in nav for url, _l in pages if url)
    first_url = next((u for _l, pages in nav for u, _x in pages if u), "")
    stat_html = (
        '<div class="stat-row">'
        f'<div class="stat-chip"><div class="num">{total_pages}</div><div class="lbl">문서</div></div>'
        f'<div class="stat-chip"><div class="num">{len(nav)}</div><div class="lbl">구성 Part</div></div>'
        "</div>"
    )
    cta = f'<a class="btn-primary" href="{_esc(first_url)}">처음부터 읽기 →</a>' if first_url else ""
    rows = []
    for i, (part_label, pages) in enumerate(nav, 1):
        lis = "\n".join(
            f'<li><a href="{_esc(url)}">{_esc(label)}</a></li>' if url
            else f'<li class="chap" style="{_CHAP_STYLE}">{_esc(label)}</li>'
            for url, label in pages
        )
        rows.append(
            f'<div class="part-row" id="{_part_anchor(i)}"><div class="num">{i:02d}</div>'
            f'<div><div class="plabel">{_esc(part_label)}</div><ul>{lis}</ul></div></div>'
        )
    return (
        f'<!doctype html>\n<html lang="ko">\n<head>\n{_STATIC_HEAD.format(p="")}\n'
        f"<title>목차 · {_esc(doc_title)}</title>\n</head>\n<body>\n"
        f'<div class="cover contents-page"><header class="hero">'
        f'<a class="back" href="index.html">← 표지</a>'
        f'<div class="eyebrow">Contents · 목차</div>'
        f'<h1>{_esc(doc_title)}</h1><div class="rule"></div>{stat_html}{cta}'
        f'</header><section class="toc">{"".join(rows)}</section></div>\n</body>\n</html>\n'
    )


def _first_heading(md: str) -> str:
    """md 첫 `# ` 헤딩 텍스트 (페이지 제목용). 없으면 빈 문자열."""
    for line in md.splitlines():
        s = line.strip()
        if s.startswith("# "):
            return s[2:].strip()
    return ""


class WebbookExporter:
    """카드 JSON 디렉토리 → Part 트리 HTML 웹북 (테마 선택식 디자인)."""

    def __init__(self, routing_config: dict = DEFAULT_ROUTING) -> None:
        self.config = routing_config
        self._tree = MarkdownTreeExporter(routing_config)  # config 접근자·part 순서 재사용
        self.last_book: IRBook | None = None  # 마지막 렌더의 IR (책 조판 PDF가 읽음, v1.12-d1)
        self.last_page_urls: list[str] = []  # 그 IR 장 순서의 쪽 주소

    def _md_part(self, dirname: str) -> tuple[str, str]:
        """md 트리 첫 폴더 이름 → (부 키, 라벨). config `dir`에 맞으면 그 규칙 키·`label`(F83③).

        맞는 규칙이 없으면 키는 `Part-` 뺀 이름(IR과 같음), 라벨은 폴더 이름 그대로.
        최상위 md(폴더 없음)는 `body` — 라벨은 body 규칙 label 또는 「본문」.
        """
        if not dirname:
            return "body", self._tree._rule_for("body").get("label") or "본문"
        for rule in self.config.get("parts", []):
            if self._tree._part_dir_name(rule["key"]) == dirname:
                return rule["key"], rule.get("label") or dirname
        return (dirname[len("Part-"):] if dirname.startswith("Part-") else dirname), dirname

    def _write_book(self, output_dir: Path, title: str, nav: list, records: list,
                    version: str, edition: str, theme: str,
                    logo: str = "", subtitle: str = "", institutions: list | None = None,
                    cover: dict | str | Path | None = None, tokens: Tokens | None = None,
                    badge: dict | None = None) -> dict:
        """nav(사이드바) + records(페이지) → 자산·페이지·목차·표지 기록.

        cover: 표지 설계(dict 또는 JSON·YAML 경로). 없으면 제목·목차 낱말로 제안(v1.12).
        tokens: 겹친 디자인 토큰(`load_tokens(config)`). 주면 theme 대신 그 테마·층 값을 쓴다.
        badge: 판본 배지 `{label, color_token}`(F62). 명령줄 edition이 없을 때 label이 판본 배지가 되고
            color_token의 값이 배지 바탕색이 된다. 없는 토큰이면 ValueError.
        """
        t = _tokens_for(theme, tokens)
        badge_color = ""
        if badge:
            edition = edition or badge.get("label", "")
            token = badge.get("color_token") or ""
            if token:
                try:
                    badge_color = t.css(token)
                except (KeyError, TypeError) as e:
                    raise ValueError(f"판본 배지 color_token {token!r}를 토큰에서 못 찾음: {e}") from e
        assets = output_dir / "assets"
        assets.mkdir(parents=True, exist_ok=True)
        # 동봉 본문 글꼴 면(V-90 — local() 뒤 assets/vendor/pretendard/, 파일 머리) + 기본 층(표지·목차·본문
        # 공통 — 이전과 같다)
        _write(assets / "webbook.css", self._copy_fonts(assets, t) + _css(t))
        _write(assets / _READER_CSS, _asset_text(_READER_CSS, t))  # 본문 쪽 읽기 층
        _write(assets / "webbook.js", mermaid_config_js() + _asset_text("webbook.js", t))
        _write(assets / "search.js", _asset_text("search.js", t))
        self._write_search(assets, records)
        self._copy_vendor(assets, records)
        # 로고 이미지 복사 (모든 테마 표지 공통)
        logo_src = ""
        if logo and Path(logo).exists():
            dest_name = "logo" + Path(logo).suffix
            shutil.copy(Path(logo), output_dir / "assets" / dest_name)
            logo_src = f"assets/{dest_name}"
        contents_rec = {"url": "contents.html", "title": "목차"}
        for i, rec in enumerate(records):
            prev = records[i - 1] if i > 0 else contents_rec
            nxt = records[i + 1] if i < len(records) - 1 else None
            _write(output_dir / rec["url"], _page_html(title, rec, nav, prev, nxt))
        _write(output_dir / "contents.html", _contents_html(title, nav))
        spec_in = load_cover_spec(cover) if isinstance(cover, (str, Path)) else dict(cover or {})
        brand = {"subtitle": subtitle, "institutions": institutions or [], "edition": edition,
                 "version": version}
        for k, v in brand.items():  # 명령줄 값이 설계 파일보다 앞선다
            if v:
                spec_in[k] = v
        spec = resolve_cover(spec_in, title, cover_labels(nav), tokens=t)
        if badge_color:
            spec["edition_color"] = badge_color
        image_src = ""
        if spec.get("image") and Path(spec["image"]).is_file():
            dest_name = "cover" + Path(spec["image"]).suffix
            shutil.copy(Path(spec["image"]), output_dir / "assets" / dest_name)
            image_src = f"assets/{dest_name}"
        first_url = records[0]["url"] if records else ""
        _write(output_dir / "index.html",
               render_cover_page(spec, title=title, head=_STATIC_HEAD.format(p=""),
                                 first_url=first_url, logo_src=logo_src, image_src=image_src))
        return {"parts": len(nav), "pages": len(records), "theme": t.theme,
                "cover": {"motif": spec["motif"], "layout": spec["layout"]}}

    @staticmethod
    def _write_search(assets: Path, records: list[dict]) -> None:
        """전문 검색 색인 — `assets/search/manifest.js` + 쪽 경계 조각 `NN.js` (지연 적재)."""
        stale = assets / "search-index.js"  # v1.12-a 이전의 한 덩어리 색인(1,500자 잘림)
        if stale.is_file():
            stale.unlink()
        sdir = assets / "search"
        if sdir.is_dir():
            shutil.rmtree(sdir)  # 이 렌더러가 만든 폴더 — 묵은 조각을 남기지 않는다
        names, bodies = _search_files(records)
        for name, body in zip(names, bodies, strict=True):
            _write(sdir / name, body)
        manifest = {"files": names, "pages": len(records)}
        _write(sdir / "manifest.js",
               "window.TD_SEARCH_MANIFEST=" + json.dumps(manifest, ensure_ascii=False) + ";\n")

    @staticmethod
    def _copy_fonts(assets: Path, t: Tokens) -> str:
        """동봉 본문 글꼴(V-90)을 `assets/vendor/pretendard/`로 복사(바이트 그대로, 공식 `LICENSE` 포함)하고
        webbook.css에 덧붙일 웹 면(@font-face, local() 뒤 상대 url())을 돌려준다.

        토큰 `font.body` 첫 이름이 동봉 가족이 아니면 복사하지 않고 빈 문자열. 다시 렌더하면 이 폴더는
        지우고 다시 쓴다(묵은 파일 없음)."""
        fams = t.get("font.body") or []
        css = body_font_face_css("web", f"vendor/{FONT_DIR.name}/", family=fams[0] if fams else "")
        dest = assets / "vendor" / FONT_DIR.name
        if dest.is_dir():
            shutil.rmtree(dest)
        if not css:
            return ""
        dest.mkdir(parents=True)
        for f in [*(b.path for b in bundled_body_fonts()), FONT_DIR / FONT_LICENSE]:
            if f.is_file():
                shutil.copyfile(f, dest / f.name)
        return css

    @staticmethod
    def _copy_vendor(assets: Path, records: list[dict]) -> None:
        """동봉 mermaid·MathJax(D-3)를 쓰는 쪽이 있을 때만 `assets/vendor/<lib>/`로 복사(바이트 그대로).

        같은 출력 폴더에 다시 렌더해도 묵은 판·쓰지 않는 라이브러리가 남지 않게, 이 렌더러가 만드는
        `assets/vendor/mermaid`·`assets/vendor/mathjax` 폴더는 지우고 다시 쓴다. 그 밖의 파일은 건드리지 않는다.
        """
        vendor_out = assets / "vendor"
        need = {"mermaid": any(r["needs"][0] for r in records),
                "mathjax": any(r["needs"][1] for r in records)}
        for lib, needed in need.items():
            dest = vendor_out / lib
            if dest.is_dir():
                shutil.rmtree(dest)
            if not needed:
                continue
            dest.mkdir(parents=True)
            for src in sorted((VENDOR_DIR / lib).iterdir(), key=lambda p: p.name):
                if src.is_file():
                    shutil.copyfile(src, dest / src.name)
        if vendor_out.is_dir() and not any(vendor_out.iterdir()):
            vendor_out.rmdir()

    def _write_book_from_ir(self, output_dir: Path, book: IRBook, *, title: str,
                            term_map: dict | None, attr_list: bool, md_path: bool,
                            refs: Path | str | CiteIndex | None = None,
                            citation: str = DEFAULT_CITATION, **book_kw) -> dict:
        """IR(`techdoc_core.render.ir`) → 사이드바 nav·쪽 기록 → `_write_book` (v1.12-b6, F93 부분 대응).

        md_path: 편집된 md에서 온 IR이면 쪽 주소·제목·부 라벨을 원래 트리대로(F51·F83③),
            카드에서 온 IR이면 `<부 폴더>/<장 id>.html`·`<장 id> <제목>`(이전과 같음).
        refs: `reference_list.json`. 주면 인용을 독자 표기로 바꾸고 참고문헌 쪽(`references.html`)을
            맨 끝에 싣는다(v1.12-c1, F89·F83④). 원고·IR의 `[REF-xxx]`는 바꾸지 않는다.
        citation: author_year(기본) | ref_number (설정 `render.citation`).
        """
        mds = {id(ch): (localize_terms(ch.md, term_map) if term_map else ch.md)  # F29
               for ch in book.chapters()}
        cite: CiteIndex | None = None
        cite_stats: dict | None = None
        if refs is not None:
            full = (refs if isinstance(refs, CiteIndex)
                    else CiteIndex.from_reference_list(refs, style=citation))
            citation = full.style
            used = list(dict.fromkeys(i for md in mds.values() for i in cited_ids(md, full)))
            cite = full.subset(i for i in used if i in full)  # a·b 꼬리는 실린 문헌끼리
            cite_stats = {"style": citation, "cited": sum(1 for i in used if i in full),
                          "missing": sorted({i for i in used if i not in full})}
        chart_tokens = _tokens_for(book_kw.get("theme") or "light", book_kw.get("tokens"))
        chart_errors: list[str] = []
        chart_errors_by_page: list[str] = []  # 그리지 못한 차트(상자·캡션은 본문에 남음) — 보고
        nav: list = []
        records: list = []
        for part_no, part in enumerate(book.parts, start=1):
            if md_path:
                first = part.chapters[0].source if part.chapters else ""
                part_label = self._md_part(first.split("/")[0] if "/" in first else "")[1]
            else:
                part_label = part.label
            pages_meta: list = []
            last_chapter = None
            for ch in part.chapters:
                md = mds[id(ch)]
                if md_path:
                    url = Path(ch.source).with_suffix(".html").as_posix()
                    page_title = _first_heading(md) or Path(ch.source).stem
                else:
                    label = localize_terms(ch.label, term_map) if term_map else ch.label
                    url = f"{self._tree._part_dir_name(part.id)}/{safe_dirname(ch.id)}.html"
                    page_title = f"{ch.id} {label}".strip()
                refs_href = ("../" * url.count("/") + REFERENCES_PAGE) if cite is not None else ""
                body_html, _toc = md_to_html(md, refs_href=refs_href, attr_list=attr_list,
                                             cite=cite, chart_tokens=chart_tokens,
                                             chart_errors=chart_errors)
                chart_errors_by_page.extend(f"{url}: {e}" for e in chart_errors)
                chart_errors.clear()
                body_html = _mark_captions(body_html)
                if book.assets:  # IR 그림(`figs/<이름>`) → 웹북 `assets/figs/` (v1.12-d4 리뷰 1차)
                    body_html = body_html.replace(
                        'src="figs/', f'src="{"../" * url.count("/")}assets/{IR_FIGS}/')
                if cite is not None and "REF-" in page_title:  # 쪽 제목의 원고 표기도 독자 표기로
                    page_title = _plain(md_to_html(page_title, cite=cite)[0])
                chapter = series_key_of(ch.id, 1)
                chap_label = chapter_label(self.config, chapter)
                if chapter != last_chapter:  # 장 층 라벨(F62④) — 라벨이 있는 장만 머리글 행
                    last_chapter = chapter
                    if chap_label:
                        pages_meta.append(("", chap_label))
                records.append({
                    "url": url, "title": page_title, "body": body_html,
                    "heads": _headings(body_html), "needs": _needs(md, body_html),
                    "part_label": part_label,
                    "part_anchor": _part_anchor(part_no), "chapter_label": chap_label,
                })
                pages_meta.append((url, page_title))
            nav.append((part_label, pages_meta))
        # 책 조판 PDF(v1.12-d1 `pdf_book`)가 같은 IR·쪽 주소로 웹북 쪽을 잇는다 — 출력은 바꾸지 않음
        self.last_book = book
        self.last_page_urls = [r["url"] for r in records]
        _link_figures(records)  # 본문 「그림·표 N-N」 → 그 캡션(같은 쪽·다른 쪽, 검증 V-79)
        back = _mark_first_cites(records)  # 문헌마다 첫 인용 자리 앵커 → 참고문헌 「본문으로」(V-79)
        if cite is not None and cite.by_id:
            # 참고문헌 쪽 — 쓰인 문헌만, APA 순서, 앵커 `#ref-<번호>`(F89). 사이드바·검색에도 실린다
            body = cite.references_html(cite.by_id, back=back)
            records.append({
                "url": REFERENCES_PAGE, "title": "참고문헌", "body": body,
                "heads": _headings(body), "needs": (False, False),
                "part_label": "참고문헌", "part_anchor": _part_anchor(len(nav) + 1),
                "chapter_label": "",
            })
            nav.append(("참고문헌", [(REFERENCES_PAGE, "참고문헌")]))
        stats = self._write_book(output_dir, title, nav, records, **book_kw)
        figs_out = output_dir / "assets" / IR_FIGS
        if figs_out.is_dir():
            shutil.rmtree(figs_out)  # 이 렌더러가 만든 폴더 — 묵은 그림을 남기지 않는다
        for name in sorted(book.assets):
            figs_out.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(book.assets[name], figs_out / name)
        if chart_errors_by_page:
            stats["chart_errors"] = chart_errors_by_page
        stale = output_dir / REFERENCES_PAGE
        if (cite is None or not cite.by_id) and stale.is_file():
            stale.unlink()  # 같은 폴더에 다시 렌더 — 이 렌더러가 만든 묵은 참고문헌 쪽을 남기지 않는다
        if cite_stats is not None and cite is not None:
            # 목록에 없는 번호는 본문(첫 훑기)과 렌더 중 발췌·제목에서 만난 것을 모두 — 조용히 감추지 않는다
            cite_stats["missing"] = sorted(set(cite_stats["missing"]) | set(cite.missing))
            cite_stats["in_math"] = sorted(cite.in_math)  # 수식 속 번호 — 바꾸지 않고 보고만
            # 모호한 줄인 번호 목록 — 적힌 그대로로 읽었고 다른 후보도 목록에 있다(c7 리뷰 I2)
            cite_stats["ambiguous"] = sorted(set(full.ambiguous) | set(cite.ambiguous))
            stats["citations"] = cite_stats
        return stats

    def export_ir(self, book: IRBook, output_dir: Path | str, *, title: str = "기술보고서",
                  theme: str = _DEFAULT_THEME, tokens: Tokens | None = None,
                  attr_list: bool = False, refs: Path | str | CiteIndex | None = None,
                  citation: str = DEFAULT_CITATION) -> dict:
        """이미 만든 IR → 웹북 (v1.12-d4 — 단일파일 기본 경로의 책 PDF가 인쇄할 웹북).

        카드 경로와 같은 쪽 주소(`<부 폴더>/<장 id>.html`)·같은 렌더. `last_book`·`last_page_urls`를 둔다.
        """
        return self._write_book_from_ir(
            Path(output_dir), book, title=title, term_map=None, attr_list=attr_list,
            md_path=False, version="", edition="", theme=theme, tokens=tokens, refs=refs,
            citation=citation)

    def export(self, cards_dir: Path | str, output_dir: Path | str,
               title: str = "기술보고서", variant: str = "full",
               version: str = "", edition: str = "", term_map: dict | None = None,
               theme: str = _DEFAULT_THEME, logo: str = "", subtitle: str = "",
               institutions: list | None = None, cover: dict | str | Path | None = None,
               tokens: Tokens | None = None, attr_list: bool = False,
               exclude_config: ExcludeConfig | None = None, *,
               refs: Path | str | CiteIndex | None = None,
               citation: str = DEFAULT_CITATION) -> dict:
        """cards_dir의 `*_card.json` → output_dir 웹북. 통계 dict 반환.

        variant: "full"(전체) | "general"(일반용 — formal_section 카드 제외, F36·F43).
        version·edition: 표지 버전·판본 배지 (F43).
        theme: light(기본, 중립)·green·premium·slate. 옛 이름 classic은 green 별칭.
        logo·subtitle·institutions: 표지 브랜딩(로고 이미지·영문 부제·기관 배지) — 전 테마 공통.
        cover: 책 표지 설계(모티프·배치·팔레트·문구 — `webbook_cover`). 없으면 내용 낱말로 제안.
        tokens: 디자인 토큰(설정 층 겹침 결과, F92). 없으면 본체 + theme 토큰.
        attr_list: md2html attr_list 확장 opt-in(설정 render.markdown.attr_list, F68). 기본 꺼짐.
        exclude_config: 판본 제외 규칙(`load_exclude_config`, F62). variant="general"에서만 적용
            — 카드·절·별첨 글자 제외와 문장 패치, 배지. 뺀 것·고친 것·경고는 통계 `variant`에 담긴다.
        refs: `reference_list.json` 경로 또는 만들어 둔 `CiteIndex`(설정의 단체 지은이 칸 등을 반영,
            그 표기 꼴이 citation보다 앞선다)(v1.12-c1, F89). 주면 본문 인용을 `(지은이, 연도)` 링크로,
            쓰인 문헌만 참고문헌 쪽 `references.html`에 싣는다. 통계 `citations`(cited·missing).
        citation: 독자 인용 표기 author_year(기본) | ref_number(설정 `render.citation`).
        """
        cards_dir = Path(cards_dir)
        output_dir = Path(output_dir)

        # F36·F43·F62: 판본 제외·문장 패치는 IR을 만들기 **전에** 카드에 적용한다 — 뺀 카드는 쪽·
        # 사이드바·검색 색인 어디에도 없다. full 판에 규칙을 주면 적용하지 않고 경고만(이전과 같음).
        override: dict[str, dict] | None = None
        report = None
        if variant == "general" or exclude_config is not None:
            files = sorted(cards_dir.glob("*_card.json"))
            loaded = [{**load_card(f), "card_id": card_id_of(f)} for f in files]
            kept, report = apply_variant(loaded, exclude_config, variant)
            if variant == "general":
                override = {c["card_id"]: c for c in kept}
        # 도표·그림(F83①)·정형 블록(F32)은 IR 장 md(render_group_md)에 이미 같은 자리로 실린다
        book = assemble_ir_from_cards(cards_dir, routing_config=self.config, cards=override)

        badge = (exclude_config.badge if exclude_config and variant == "general" else None)
        stats = self._write_book_from_ir(
            output_dir, book, title=title, term_map=term_map, attr_list=attr_list, md_path=False,
            version=version, edition=edition, theme=theme, logo=logo, subtitle=subtitle,
            institutions=institutions, cover=cover, tokens=tokens, badge=badge,
            refs=refs, citation=citation)
        if report is not None:
            stats["variant"] = report.to_dict()
        return stats

    def export_md_dir(self, md_dir: Path | str, output_dir: Path | str,
                      title: str = "기술보고서", version: str = "", edition: str = "",
                      term_map: dict | None = None, theme: str = _DEFAULT_THEME,
                      logo: str = "", subtitle: str = "", institutions: list | None = None,
                      cover: dict | str | Path | None = None,
                      tokens: Tokens | None = None, attr_list: bool = False, *,
                      refs: Path | str | CiteIndex | None = None,
                      citation: str = DEFAULT_CITATION) -> dict:
        """편집된 md 디렉토리(--tree 중간물) → 웹북 재렌더 (md 왕복 편집, F51).

        md_dir 하위 `*.md`(INDEX.md 제외)를 트리 구조 그대로 병렬 `.html` 페이지로 변환.
        순서와 부 라벨은 IR(`techdoc_core.render.ir`)과 같다(F83③): 부는 routing config 순서 →
        그 밖은 자연 정렬, 부 안의 장은 장 id 자연 정렬(`1.2 < 1.10`, 로마 숫자 값은 rule
        `numbering: "roman"`일 때만). 부 라벨은 config `label`, 없으면 폴더 이름.
        v1.12-b6부터 IR(`assemble_ir_from_md`)을 거친다 — 같은 부에 같은 장 id의 md가 둘이면
        내용을 버리지 않고 ValueError로 멈춘다(IR 규칙).
        refs·citation: `export`와 같다 — md 왕복에도 참고문헌 쪽과 인용 링크(F83④).
        """
        book = assemble_ir_from_md(Path(md_dir), routing_config=self.config)
        return self._write_book_from_ir(
            Path(output_dir), book, title=title, term_map=term_map, attr_list=attr_list,
            md_path=True, version=version, edition=edition, theme=theme, logo=logo,
            subtitle=subtitle, institutions=institutions, cover=cover, tokens=tokens,
            refs=refs, citation=citation)
