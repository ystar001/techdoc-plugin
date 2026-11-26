"""덱 호환 시험용 사용자 장 유형 모듈 — 합성 중립 내용(v1.12-h6).

원본 발표 생성기와 플러그인 생성기가 deck.yaml `slide_types:`로 불러 `register(B)`를 부른다. B의 주요 이름
(box·rbox·tx·picture·table·text_h·rgb·K·CV·W·H·ML·CW·TOP·BOT·MSO_SHAPE·MSO_ANCHOR·PP_ALIGN·THEME·SPEC_DIR·WARN·TYPES)과
덱 d(new·base·n·chap_start·label·version)를 쓴다. 새 유형 BANNER 하나, 공식 유형 DIV를 바꾸는 것 하나.
"""
from __future__ import annotations

B = None


def BANNER(d, sp):  # noqa: N802 - 원본 유형 이름 꼴
    sl = d.new(B.CV["bg"])
    B.box(sl, 0, 0, B.W, B.H * 0.3, B.CV["bg2"])
    B.box(sl, B.W - 2.0, -0.5, 2.5, 2.5, B.CV["card"], shape=B.MSO_SHAPE.OVAL)
    B.rbox(sl, B.ML, 0.6, 2.2, 0.42, None, B.rgb("ffffff"), lw=1.1, radius=0.12)
    B.tx(sl, B.ML, 0.6, 2.2, 0.42, sp.get("kicker", "가상 시리즈"), 13, B.rgb("ffffff"), bold=True,
         align=B.PP_ALIGN.CENTER, anchor=B.MSO_ANCHOR.MIDDLE, tracking=200)
    B.tx(sl, B.ML, 2.4, B.CW, 1.0, sp.get("title", "가상 정원 이야기"), 36, B.CV["text"], bold=True,
         anchor=B.MSO_ANCHOR.MIDDLE)
    lines = sp.get("lines") or ["첫째 줄", "둘째 줄"]
    B.tx(sl, B.ML, 3.6, B.CW, 1.2, lines, 15, B.CV["muted"], ls=1.35, space=4)
    name = (B.THEME or {}).get("name", "")
    B.tx(sl, B.ML, 6.6, 6.0, 0.3, f"{d.label} · {d.version} · {name}   {d.n}", 9, B.CV["muted"],
         anchor=B.MSO_ANCHOR.MIDDLE)
    if sp.get("image"):
        B.picture(sl, sp["image"], B.W - 4.5, 3.4, 3.6, 2.6, align="left")
    if len(lines) > 3:
        B.WARN.append(f"줄이 많다 [{sp.get('id')}] {len(lines)}줄")


def DIV(d, sp):  # noqa: N802
    no = sp.get("no")
    d.chap_start[no] = d.n + 1
    sl = d.new(B.CV["bg"])
    B.tx(sl, B.ML, 0.55, 10.0, 0.32, sp.get("part", ""), 11, B.CV["muted"])
    B.tx(sl, B.ML, 1.6, 10.8, 1.0, f"{no}. {sp['name']}", 38, B.CV["text"], bold=True, anchor=B.MSO_ANCHOR.MIDDLE)
    y = B.TOP + 1.0
    for row in sp.get("sections") or []:
        B.rbox(sl, B.ML, y, B.CW, 0.5, B.CV["card"], radius=0.1)
        B.tx(sl, B.ML + 0.2, y, B.CW - 0.4, 0.5, f"{row[0]}  {row[1]}", 14, B.CV["text"], anchor=B.MSO_ANCHOR.MIDDLE)
        y += 0.58


def NOTE(d, sp):  # noqa: N802 - 본문 장 골격(d.base) + 표 + 글 높이
    sl = d.base(sp)
    B.table(sl, B.ML, B.TOP + 0.05, B.CW, sp.get("head") or ["말", "뜻"], sp.get("rows") or [], size=14, hsize=13)
    h = B.text_h(sp.get("tip", ""), B.CW, 14)
    B.rbox(sl, B.ML, B.BOT - h - 0.1, B.CW, h, B.K["green_soft"], radius=0.05)
    B.tx(sl, B.ML + 0.1, B.BOT - h - 0.1, B.CW - 0.2, h, sp.get("tip", ""), 14, B.K["green"])


def register(b):
    global B
    B = b
    for k in ("MSO_SHAPE", "MSO_ANCHOR", "PP_ALIGN", "SPEC_DIR", "TYPES"):
        if not hasattr(B, k):
            raise RuntimeError(f"생성기에 {k} 가 없다")
    B.TYPES.update({"BANNER": BANNER, "DIV": DIV, "NOTE": NOTE})
