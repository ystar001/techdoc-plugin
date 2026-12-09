"""집필 흔적 게이트 — V87 (v1.11-b 신규, F87).

원리(E17): **독자가 읽는 글에 집필 도구·작업 과정의 흔적이 새는 것.** 원본 시리즈 게이트가 없는
신규 게이트라, 꼴은 특정 문서의 건수가 아니라 플러그인이 스스로 만드는 산출물의 흔적에서 정한다.

- `call_id` — 카드 호출 번호: 분할 표지(`L2`·`XL3`)가 붙은 카드 ID(`3.2.L2`·`A-1.XL3`·`II.6.L2`).
  후보 토큰을 `card_id.parse_card_id_parts`(번호 꼴 설정)로 다시 읽어 분할 표지가 있고 종류를
  알아본 것만 센다. 분할 표지 없는 「3.2」는 정상적인 절 번호라 세지 않는다.
- `filename` — 작업 파일 이름: 플러그인 파이프라인이 쓰는 파일(`*_card.json`·`writer_state.json`·
  `reference_list.json`·`research_round_*.json`·`KeyRef/` 등) + 설정 `extra.leak.file_patterns`
  (글롭 목록 — `allow`와 같은 `fnmatch` 꼴 `*.py`·`params_?.txt`. 정규식이 필요하면 `re:` 접두).
- `split` — writer 분할 안내 「다음 분할」·「이전 분할」.
- `this_card` — 카드 지칭 「이 카드」.
- `card_word` (v1.12.1, 검증 V-57) — 「카드」가 수식어·차례 말과 붙은 꼴(「각 카드」「첫 카드는」), 「카드마다·
  카드별·카드들」, 카드 id와 붙은 꼴(「카드 C1.1」「C2.2 카드」). 합성어(카드뉴스·신용카드)·기기 이름(「SD 카드」)은
  아니다. 알림 지적(새 검출은 경고로 시작).
- `id_title` (v1.12.1, 검증 V-57) — 내부 id를 이름으로 쓴 제목 「C1 종합 분석」(렌더러가 붙이는 「<id> — 」 머리는
  걷고 본다). 알림 지적.

자기 서술 「이 절은/장은」은 V24(META)가 맡으므로 세지 않는다(중복 집계 방지).

읽는 곳은 독자에게 보이는 글뿐이다 — 코드 펜스·인라인 코드·HTML 주석·태그·표제 앵커 `{#…}`·
링크 주소 `](…)`는 지운 뒤 본다. 문서가 파일을 정당하게 다루는 경우를 위해 허용 목록
`extra.leak.allow`(맞은 글자 그대로 또는 `fnmatch` 꼴)에 든 것은 세지 않는다.

원천(v1.11-c, F109) — **독자 글이 있으면 독자 글 하나만** 본다(`model.prose()`: draft 또는 렌더 트리).
카드 수준 필드는 렌더러가 싣지 않으면 독자에게 보이지 않고, 싣는다면 이미 렌더 트리에 있어 다시 읽으면
두 번 센다. 독자 글이 없을 때(카드만 있는 산출물 — v1.12.1부터 카드 본문 절·렌더되는 카드 칸·카드와 절 제목도
읽는다, 검증 V-57)만 카드 필드 `extra.leak.card_fields`(기본
`scope_note`·`split_continuation_note` — 작성기가 분할 사이에 남기는 메모 칸)를 읽는다. 그 칸이
렌더러가 싣는 칸(`markdown_tree.RENDERED_CARD_FIELDS` + 설정 `render.fields`, V21과 같은 판정 — F117)이
아니면 흔적은 기록만(확인 목록)이다.

- `plan_doc` — 계획 문서 인용(F115): 설정 `extra.leak.plan_docs`(이름 목록)의 이름마다 그 문서의 절·요구
  번호 인용 「PRD §1.2」·「PRD REQ-003」과, 확장자가 있는 이름이면 파일 이름 그대로를, `/`로 끝나면 그
  폴더 경로를 센다. 본체 기본은 없음(「PRD」 일반어 오탐을 피함) — 문서 종류 묶음(`tech_report`·
  `methodology`)이 TechDoc 표준 계획 문서(`PRD.md`·`progress.md`·`writing_plan.md`·`toc/toc.md`·
  `checkpoints/`)를 기본으로 싣는다(v1.12-f14). 프로젝트 고유 계획 문서는 `extra.leak.file_patterns`로.

같은 줄에서 같은 흔적이 두 번 나오면 글에 「(그 줄 n번째)」를 붙여 지적이 (위치, 글)로 고유하다(F111).
"""
from __future__ import annotations

import re
from fnmatch import fnmatchcase

from techdoc_core.card_id import parse_card_id_parts
from techdoc_core.qc.card_text import card_level_fields, sections_of
from techdoc_core.qc.model import DocModel
from techdoc_core.qc.registry import (
    ADVISORY_KIND,
    RECORD_KIND,
    Finding,
    GateOutput,
    Sample,
    gate,
    sample_model,
)
from techdoc_core.renderers.cite import citation_tokens

FENCE = re.compile(r"^\s*(?:```|~~~)")
HTML_COMMENT = re.compile(r"<!--.*?-->", re.S)
INLINE_CODE = re.compile(r"(`+)(?!`).+?(?<!`)\1(?!`)")
HEAD_ANCHOR = re.compile(r"\{#[^}\n]*\}")
HTML_TAG = re.compile(r"</?[A-Za-z][^<>\n]*>")
LINK_TARGET = re.compile(r"\]\([^)\n]*\)")

# 분할 표지가 붙은 카드 ID 후보 — 판정은 parse_card_id_parts가 한다(번호 꼴 설정을 따름)
# 앞뒤 경계는 ASCII로만 본다 — 한글 조사(「3.2.L2와」)가 바로 붙기 때문
CALL_ID = re.compile(r"(?<![0-9A-Za-z_.\-/])([0-9A-Za-z][0-9A-Za-z\-]*(?:\.[0-9A-Za-z\-]+)*\.X?L\d+)"
                     r"(?![0-9A-Za-z_\-]|\.[0-9A-Za-z])")

# 플러그인 파이프라인이 쓰는 작업 파일 (scripts·agents가 만드는 이름)
PLUGIN_WORK_FILES = (
    r"[\w.\-]+_card\.json",
    r"writer_state\.json",
    r"reference_list\.json",
    r"research_round_[\w\-]*\.json",
    r"merged_research\.json",
    r"(?:draft|final)_outline\.json",
    r"document_(?:draft|final)\.json",
    r"autopilot_state\.json",
    r"notion_state\.json",
    r"(?:quality|qc)_report\.json",
    r"KeyRef[/\\]",
)
SPLIT_NOTE = re.compile(r"(?:다음|이전)\s*분할")
THIS_CARD = re.compile(r"(?<![가-힣])이\s+카드")

# 「카드」 낱말 전반(검증 V-57) — 수식어·차례 말과 붙은 꼴(「각 카드」「첫 카드는」), 「카드마다·카드별·카드들」,
# 카드 id와 붙은 꼴(「카드 C1.1」「C2.2 카드」). 「카드」 뒤가 조사만일 때만 낱말로 본다 — 합성어(카드뉴스·카드사)와
# 앞에 한글·영문이 붙은 말(신용카드·교통카드)은 아니다. 앞말이 영문 낱말(「SD 카드」「SIM 카드」)이면 기기 이름이다.
CARD_TOKEN = re.compile(r"(?<![가-힣A-Za-z])카드([가-힣]*)")
_CARD_TAIL = re.compile(r"(?:들|마다|별)?(?:에서|에게|으로|로|와|과|의|에|도|만|은|는|이|가|을|를|까지|부터|보다|"
                        r"처럼|이다|이며|이고|입니다)*")
CARD_DETERMINERS = frozenset((
    "각", "두", "세", "네", "다섯", "여러", "모든", "몇", "첫", "둘째", "셋째", "넷째", "다섯째", "마지막",
    "다음", "앞", "뒤", "앞의", "뒤의", "위", "아래", "위의", "아래의", "해당", "같은", "다른", "이전",
    "이후", "이번", "본", "어느", "어떤", "나머지"))
_CARD_ID = re.compile(r"[A-Z]+\d+(?:\.\d+)*|\d+(?:\.\d+)+")
# 내부 id 제목(검증 V-57) — 「C1 종합 분석」처럼 카드 id를 이름으로 쓴 제목. 렌더러가 붙이는 「<id> — 」 머리는 뺀다
# 머리가 영문 대문자인 id만(「C1」「A2.3」) — 숫자만인 「3.4 종합 분석」은 독자에게 보이는 정상 절 번호인 문서가 많다
# (리뷰 1차 M2, 브리프 꼴 `[A-Z]?`에서 좁힘)
ID_TITLE = re.compile(r"^[A-Z]+\d+(?:\.\d+)*\s+종합\s*분석$")
_RENDER_HEAD_PREFIX = re.compile(r"^\S+\s+—\s+")


def card_words(line: str) -> list[str]:
    """한 줄의 「카드」 낱말(「이 카드」는 this_card가 센다) — 찾은 말 목록."""
    out: list[str] = []
    for m in CARD_TOKEN.finditer(line):
        tail = m.group(1)
        if not _CARD_TAIL.fullmatch(tail):
            continue  # 합성어 — 카드뉴스·카드사
        prev = re.search(r"(\S+)\s+$", line[:m.start()])
        prevw = prev.group(1).strip("([「『\"'") if prev else ""
        if prevw == "이" or re.fullmatch(r"[A-Za-z]+", prevw):
            continue
        with_prev = prevw in CARD_DETERMINERS or bool(_CARD_ID.fullmatch(prevw))
        after_id = not tail and re.match(rf"\s+(?:{_CARD_ID.pattern})(?![0-9A-Za-z])", line[m.end():])
        if with_prev:
            out.append(f"{prevw} 카드{tail}")
        elif tail.startswith(("마다", "별", "들")) or after_id:
            out.append(f"카드{tail}{after_id.group(0) if after_id else ''}")
    return out


def id_title(title: str) -> str | None:
    """제목이 내부 id 꼴(「C1 종합 분석」)이면 그 제목 — 렌더러 머리 「<id> — 」는 걷고 본다."""
    t = _RENDER_HEAD_PREFIX.sub("", re.sub(r"^#+\s*", "", title.strip())).strip()
    return t if ID_TITLE.match(t) else None

CARD_FIELDS = ("scope_note", "split_continuation_note")


def _cfg(model: DocModel) -> dict:
    return (model.extra or {}).get("leak") or {}


def _plan_doc_re(model: DocModel) -> re.Pattern | None:
    """계획 문서 인용 — 이름마다 「<이름> §n」·「<이름> REQ-n」, 확장자가 있으면 파일 이름도.

    경로가 든 이름(`toc/toc.md`)은 파일 이름 그대로만, `/`로 끝나는 이름(`checkpoints/`)은 폴더 —
    그 글자로 시작하는 경로(`checkpoints/0001.json`)도 잡는다(v1.12-f14, F115)."""
    alts, dirs = [], []
    for name in (str(n).strip() for n in _cfg(model).get("plan_docs") or []):
        if not name:
            continue
        if name.endswith("/"):
            dirs.append(re.escape(name))
            continue
        if "/" not in name:
            stem = name.rsplit(".", 1)[0] if "." in name else name
            alts.append(re.escape(stem) + r"\s*(?:§\s*\d+(?:\.\d+)*|REQ-[0-9A-Za-z\-]*\d)")
        if "." in name:
            alts.append(re.escape(name))
    parts = []
    if alts:
        parts.append(r"(?:" + "|".join(alts) + r")(?![0-9A-Za-z_])")
    if dirs:
        parts.append(r"(?:" + "|".join(dirs) + r")" + _GLOB_CHAR + "*")
    if not parts:
        return None
    return re.compile(r"(?<![0-9A-Za-z_.\-])(?:" + "|".join(parts) + ")")


def number_repeats(msgs: list[str], where: str = "그 줄") -> list[str]:
    """한 자리에서 같은 글이 되풀이되면 두 번째부터 「(그 줄 n번째)」를 붙인다(F111)."""
    seen: dict[str, int] = {}
    out = []
    for m in msgs:
        seen[m] = seen.get(m, 0) + 1
        out.append(m if seen[m] == 1 else f"{m} ({where} {seen[m]}번째)")
    return out


# 파일 이름 한 글자(ASCII) — 글롭 `*`·`?`가 공백·경로 구분자·한글 조사를 넘지 않게
_GLOB_CHAR = r"[0-9A-Za-z_.\-]"


def glob_fragment(pat: str) -> str:
    """설정 파일 꼴 → 정규식 조각(앞뒤 고정 없음). `re:`로 시작하면 정규식 조각 그대로.

    글롭은 `fnmatch`와 같은 기호(`*`·`?`·`[...]`)를 받되, 본문에서 찾는 것이라 `*`·`?`는 ASCII 파일
    이름 글자만 먹는다 — `allow`(fnmatch)와 같은 꼴로 적을 수 있게(v1.11-c).
    """
    if pat.startswith("re:"):
        return pat[3:]
    out, i = [], 0
    while i < len(pat):
        c = pat[i]
        if c == "*":
            out.append(_GLOB_CHAR + "*")
        elif c == "?":
            out.append(_GLOB_CHAR)
        elif c == "[" and (j := pat.find("]", i + 2)) != -1:
            body = pat[i + 1:j]
            out.append("[" + ("^" + body[1:] if body.startswith("!") else body) + "]")
            i = j
        else:
            out.append(re.escape(c))
        i += 1
    return "".join(out)


def _file_re(model: DocModel) -> re.Pattern:
    pats = list(PLUGIN_WORK_FILES) + [glob_fragment(str(p))
                                      for p in _cfg(model).get("file_patterns") or [] if str(p)]
    return re.compile(r"(?<![0-9A-Za-z_.\-])(?:" + "|".join(f"(?:{p})" for p in pats) + ")")


def _allowed(model: DocModel):
    allow = [str(a) for a in _cfg(model).get("allow") or [] if str(a)]
    return lambda tok: any(tok == a or fnmatchcase(tok, a) for a in allow)


def _visible(line: str) -> str:
    """독자에게 보이지 않는 부분(인라인 코드·앵커·태그·링크 주소)을 지운 줄."""
    for rx in (INLINE_CODE, HEAD_ANCHOR, HTML_TAG, LINK_TARGET):
        line = rx.sub(" ", line)
    return line


def visible_lines(text: str):
    """(줄번호, 보이는 글) — 코드 펜스 안과 HTML 주석은 뺀다(줄 수는 그대로)."""
    text = HTML_COMMENT.sub(lambda m: "\n" * m.group(0).count("\n"), text)
    infence = False
    for i, ln in enumerate(text.split("\n"), 1):
        if FENCE.match(ln):
            infence = not infence
            continue
        if infence or not ln.strip():
            continue
        yield i, _visible(ln)


def scan(line: str, model: DocModel) -> list[str]:
    """한 줄에서 찾은 흔적 — 「종류: 설명」 문자열 목록."""
    allowed = _allowed(model)
    out: list[str] = []
    for m in CALL_ID.finditer(line):
        tok = m.group(1)
        cid = parse_card_id_parts(tok, model.numbering)
        if cid.split and cid.kind != "unknown" and not allowed(tok):
            out.append(f"call_id: 카드 호출 번호 {tok} — 독자에게는 절·별첨 이름으로")
    for m in _file_re(model).finditer(line):
        tok = m.group(0)
        if not allowed(tok):
            out.append(f"filename: 작업 파일 이름 {tok} — 집필 도구의 파일")
    plan = _plan_doc_re(model)
    for m in plan.finditer(line) if plan else ():
        if not allowed(m.group(0)):
            out.append(f"plan_doc: 계획 문서 인용 「{m.group(0)}」 — 집필 과정의 문서")
    for m in SPLIT_NOTE.finditer(line):
        if not allowed(m.group(0)):
            out.append(f"split: 분할 안내 「{m.group(0)}」 — 원고 분할은 독자에게 보이지 않음")
    for m in THIS_CARD.finditer(line):
        if not allowed(m.group(0)):
            out.append(f"this_card: 카드 지칭 「{m.group(0)}」 — 독자에게는 절·항")
    for w in card_words(line):
        if not allowed(w):
            out.append(f"card_word: 제작 도구 낱말 「{w}」 — 독자에게는 절·항·방법 이름으로")
    if line.lstrip().startswith("#"):
        t = id_title(line)
        if t and not allowed(t):
            out.append(f"id_title: 내부 id 제목 「{t}」 — 독자에게는 절 이름으로")
    for w in prod_words(line):
        if not allowed(w):
            out.append(f"prod_word: 제작 과정 말 「{w}」 — 독자는 문서가 어떻게 만들어졌는지 모른다. "
                       "장은 제목으로, 자료·조사는 이름으로 부른다")
    for tok in bare_refs(line):
        if not allowed(tok):
            out.append(f"bare_ref: 원고 인용 문법 밖 근거 번호 「{tok}」 — 근거는 문장 끝 [REF-xxx] 꼴로(서술형 주어 "
                       "「REF-xxx은」·출처 설명 「REF-xxx(…)」도 인용 꼴), 셈한 값은 「(두 값에서 셈함) [REF-xxx].」")
    return out


# 제작 과정 말(v1.14 Task 6) — 문서를 만든 과정을 아는 사람만 알아듣는 낱말. 기관·사업 이름(…기획원·…기획단·기획재정…)은
# 제외한다 — 이 낱말들은 뒤에 조사만 허용하므로(`_PROD_JOSA`) 「기획원」·「기획재정부」·「자료집」·「본조사업」·
# 「A1장비」는 저절로 걸리지 않는다. 「정책 기획에서」처럼 앞에 한글 낱말이 한 칸 띄어 붙은 일반 뜻도 뺀다.
_PROD_JOSA = r"(?:(?:에서|에|과|와|은|는|이|의|을|를|으로|로|부터|까지|도|만)(?:는|도|만)?)?(?![가-힣])"
_PROD_WORDS = re.compile(
    r"(?<![가-힣])(?:이번\s*자료|본조사|섹션\s*요약)" + _PROD_JOSA
    + r"|(?<![가-힣A-Za-z0-9])[A-Z]\d{1,2}장" + _PROD_JOSA
    + r"|(?<![가-힣])(?<![가-힣] )기획(?:에서|\s*때)" + _PROD_JOSA)


def prod_words(line: str) -> list[str]:
    """한 줄의 제작 과정 말 — 이번 자료·본조사·섹션 요약·영문 머리 장 id(`C2장`)·「기획에서/기획 때」."""
    return [re.sub(r"\s+", " ", m.group(0)) for m in _PROD_WORDS.finditer(line)]


def bare_refs(line: str) -> list[str]:
    """원고 인용 문법(citation_rules 「APA 본문 인용」) 밖의 맨 근거 번호 — 번호 노출이 아니라 문법 검사다.

    author_year 렌더러는 맨 번호도 지은이·연도로 바꾸므로 독자 글에 번호가 남지는 않는다(리뷰 M-3). 판정은 렌더러
    `cite._scan`의 갈래 그대로(리뷰 M-1 — 두 규칙이 갈라지지 않게): 대괄호(paren)·괄호 안(inner, 목록·쪽 위치 포함)·
    출처 설명(label)·괄호 붙은 서술형·조사 붙은 서술형 주어는 인용 꼴이고, 조사도 괄호도 없는 서술형 갈래 — 유도 표기
    낱글 「(REF-003 값에서 계산)」·「REF-012에서 환산」 — 만 잡는다. 알려진 미검출(리뷰 M-2): 조사가 붙은 유도 표기
    「REF-012로 환산했다」·「(REF-003으로 계산)」은 서술형 주어와 꼴로 가르지 못해 놓친다 — 셈 표지가 없으면 V107이
    「근거에 없는 값」으로 받친다.

    표 줄은 칸마다 본다 — 칸 전체가 근거 번호(목록 포함)뿐인 「근거」 열 칸(`| REF-570·REF-1572 |`)은 렌더러가
    지은이·연도로 바꾸는 칸 인용이다(v1.13 판 끝 회귀 — 다른 편 표 근거 열 오탐)."""
    s = line.strip()
    cells = s.strip("|").split("|") if s.startswith("|") and s.endswith("|") else [line]
    out: list[str] = []
    for cell in cells:
        toks = [t for t in citation_tokens(cell) if t.kind == "narr" and not t.par and not t.particle]
        if len(cells) > 1 and len(toks) == 1 and cell.strip() == toks[0].raw.strip():
            continue
        out += [t.raw for t in toks]
    return out


_NEW_KINDS = ("card_word:", "id_title:", "bare_ref:", "prod_word:")


def _kind(msg: str) -> str:
    """v1.12.1에 넓힌 꼴(「카드」 낱말·내부 id 제목, 검증 V-57)과 v1.13 k11의 인용 꼴 밖 근거 번호(`bare_ref`)는
    알림 지적 — 층이 V87을 막음으로 올려도
    이 꼴만 있는 행은 경고로 남는다(새 검출은 경고로 시작)."""
    return ADVISORY_KIND if msg.startswith(_NEW_KINDS) else ""


def _card_title_traces(card: dict, model: DocModel) -> list[str]:
    """카드만 있는 산출물 — 카드·절 제목의 내부 id 꼴(렌더하면 표제가 된다)."""
    allowed = _allowed(model)
    titles = [str(card.get("title") or "")] + [t for _k, t, _b in sections_of(card)]
    return [f"id_title: 내부 id 제목 「{t}」 — 독자에게는 절 이름으로"
            for t in (id_title(x) for x in titles if x) if t and not allowed(t)]


@gate("V87", samples=[
    Sample(sample_model(tree={"a.md": "자세한 계산은 3.2.L2에서 이어진다.\n"}), expect=1),
    Sample(sample_model(tree={"a.md": "자세한 계산은 3.2절에서 이어진다.\n"}), expect=0),
    Sample(sample_model(tree={"a.md": "값은 writer_state.json에 남긴다.\n"}), expect=1),
    Sample(sample_model(tree={"a.md": "다음 분할에서 사례를 본다. 이 카드는 원리를 다룬다.\n"}), expect=2),
    Sample(sample_model(tree={"a.md": "```\nwriter_state.json 3.2.L2\n```\n`A-1.XL3`\n"}), expect=0),
    Sample(sample_model(tree={"a.md": "## C1 종합 분석\n\n각 카드는 한 방법을 본다.\n"}), expect=2),
    Sample(sample_model(tree={"a.md": "## 종합 분석\n\n카드뉴스와 SD 카드.\n"}), expect=0),
    Sample(sample_model(tree={"a.md": "값은 7분의 1이다(REF-003 값에서 계산).\n"}), expect=1),
    Sample(sample_model(tree={"a.md": "값은 7분의 1이다(두 값에서 셈함) [REF-003]. 같다 [REF-001, REF-002].\n"}),
           expect=0),
])
def v87_writing_trace(model: DocModel) -> GateOutput:
    """집필 흔적 — 카드 호출 번호·작업 파일 이름·분할 안내·「카드」 낱말·내부 id 제목이 독자 글에 샘."""
    texts = model.prose()
    out: list[Finding] = []
    for tf in texts:
        for i, line in visible_lines(tf.text):
            out += [Finding(f"{tf.rel}:{i}", msg, _kind(msg))
                    for msg in number_repeats(scan(line, model))]
    if texts:  # 독자 글이 있으면 그것만 — 카드 필드는 렌더되지 않거나 이미 렌더 트리에 있다(F109)
        return GateOutput(len(texts), out)
    fields = _cfg(model).get("card_fields")
    fields = [str(k) for k in (CARD_FIELDS if fields is None else fields) if str(k)]
    n_fields = 0
    for cid, card in model.cards.items():
        # 카드 꼴 원고(검증 V-57) — 렌더 트리가 없으면 독자에게 실리는 카드 글(본문 절·핵심요약)과 제목을 읽는다
        # 카드 수준 칸은 렌더러가 싣는 칸(F117 판정)만, 메모 칸(`fields`)은 아래에서 따로
        body_units = [(k, b) for k, _t, b in card_level_fields(card)
                      if k not in fields and model.field_rendered(k) and b.strip()]
        body_units += [(k, b) for k, _t, b in sections_of(card) if b.strip()]
        n_fields += len(body_units)
        # 카드 본문·제목은 v1.12.1에 처음 읽는 자리 — 꼴과 무관하게 알림 지적(넓힌 검출은 경고로 시작, 리뷰 1차 M1)
        out += [Finding(f"{cid}|-: 카드 제목", msg, ADVISORY_KIND)
                for msg in number_repeats(_card_title_traces(card, model), "그 카드")]
        for key, body in body_units:
            for i, line in visible_lines(body):
                out += [Finding(f"{cid}|{key}:{i}", msg, ADVISORY_KIND)
                        for msg in number_repeats(scan(line, model))]
        for key in fields:
            val = card.get(key)
            if not isinstance(val, str) or not val.strip():
                continue
            n_fields += 1
            msgs = [msg for _i, line in visible_lines(val) for msg in scan(line, model)]
            # 렌더러가 싣지 않는 칸(기본 메모 칸 둘 다)의 흔적은 독자에게 안 보인다 — 기록만(F117·F109)
            if model.field_rendered(key):
                out += [Finding(f"{cid}|{key}: 카드 필드", msg, _kind(msg))
                        for msg in number_repeats(msgs)]
            else:
                out += [Finding(f"{cid}|{key}: 카드 필드", f"{msg} — 렌더되지 않는 칸(기록만)",
                                RECORD_KIND) for msg in number_repeats(msgs)]
    return GateOutput(n_fields, out)
