"""인용·서지 게이트 — V8·V13·V45·V68 (v1.11-a, 시리즈 check_v2·prose_gates에서 이식).

원본 로직을 그대로 옮기고 입력만 DocModel로 바꿨다. 시리즈 고유 값(내부 작업 파일 이름,
백과사전 면제 목록)은 `extra.citation`에서 받는다. 의도된 차이는 하나 — V68이 영문 단체
지은이 「… Team」을 자리표시로 잡는다(시리즈 다음판 3). 「R Core Team」처럼 정당한 단체 지은이는
`extra.citation.group_authors_ok`로 허용하고, V68 본체 수준은 경고다 — 막음은 시리즈·문서 종류
층이 올린다(E18 13).

「지은이 빈칸」은 `authors`가 비고 단체 지은이 칸(`extra.citation.group_author_fields`, 기본
`institution` — 플러그인 KeyRef 스키마)도 빌 때만이다(v1.11-c, F110). 원본 시리즈 check_v2는 `authors`만
보았으므로 시리즈 층 설정은 이 목록을 비워 원본 판정을 지킨다.
"""
from __future__ import annotations

import json
import re
from collections import defaultdict

from techdoc_core.qc.card_text import card_texts
from techdoc_core.qc.model import DocModel, TreeFile
from techdoc_core.qc.registry import ADVISORY_KIND, Finding, GateOutput, Sample, gate, sample_model

# ── 인용 추출 (check_v2.cited_refs) ──
# 인라인 코드 안 REF는 인용이 아니라 표기 대상. 「수확편:REF-162」꼴은 다른 문서의 번호.
_REF_TICK = re.compile(r"`[^`\n]*?(REF-\d{3,4})[^`\n]*?`")
_REF_ANY = re.compile(r"(?<!:)REF-\d{3,4}")
# 펜스는 여는 줄·닫는 줄 짝으로. mermaid 펜스는 그림 속 인용이라 내용을 남긴다.
_FENCE_ANY = re.compile(r"```([^\n]*)\n([\s\S]*?)```")


def _fence_sub(m: re.Match) -> str:
    return " " + m.group(2) + " " if m.group(1).strip().startswith("mermaid") else " "


def cited_refs(text: str) -> set[str]:
    """본문이 실제로 인용한 REF 번호. 백틱·코드 펜스 안은 세지 않는다(mermaid는 셈)."""
    text = text.replace("\\n", "\n")
    text = _FENCE_ANY.sub(_fence_sub, text).replace("```", "   ")
    return set(_REF_ANY.findall(_REF_TICK.sub(" ", text)))


def _walk_strings(v):
    if isinstance(v, str):
        yield v
    elif isinstance(v, dict):
        for x in v.values():
            yield from _walk_strings(x)
    elif isinstance(v, list):
        for x in v:
            yield from _walk_strings(x)


def _citation_cfg(model: DocModel) -> dict:
    return (model.extra or {}).get("citation") or {}


# ── V8 ──

@gate("V8", samples=[
    Sample(sample_model(cards={"1.1": {"sections": {"s": {"body": "[REF-001] [REF-002]"}}}},
                        references=[{"id": "REF-001"}]), expect=1),
    Sample(sample_model(cards={"1.1": {"sections": {"s": {"body": "[REF-001]"}}}},
                        references=[{"id": "REF-001"}]), expect=0),
])
def v8_ref_integrity(model: DocModel) -> GateOutput:
    """인용됐으나 목록에 없는 REF · 목록에 있으나 어디서도 안 부르는 고아 REF.

    원천은 카드(self_check 제외)와 md 직접 저작 원고(draft)다. 렌더 트리는 끝에 참고문헌
    목록이 통째로 붙어 모든 REF가 「쓰인 것」이 되므로 원천에서 뺀다(거짓 통과 방지).
    """
    if not model.references:
        return GateOutput(0, [])
    have = {str(r.get("id")) for r in model.references if r.get("id")}
    used: set[str] = set()
    where: dict[str, list[str]] = {}  # REF → 부른 자리(카드·원고 파일) — 지적 줄에 위치를 싣는다(검증 V-24)

    def note(refs: set[str], loc: str) -> None:
        for r in refs:
            if loc not in where.setdefault(r, []):
                where[r].append(loc)

    for cid, card in model.cards.items():
        probe = {k: v for k, v in card.items() if k != "self_check"}
        for s in _walk_strings(probe):
            hits = cited_refs(s)
            used |= hits
            note(hits, f"카드 {cid}")
    for tf in model.draft:
        hits = cited_refs(tf.text)
        used |= hits
        note(hits, f"원고 {tf.rel}")

    def at(r: str) -> str:
        locs = where.get(r, [])
        more = f" 외 {len(locs) - 3}곳" if len(locs) > 3 else ""
        return ", ".join(locs[:3]) + more

    # 위치 키(loc)는 REF id 그대로 — 면제 설정이 이 키를 쓴다. 자리·고칠 길은 글에
    out = [Finding(r, f"인용됐으나 목록에 없음: {r} ({at(r)}) — 고칠 길: KeyRef에 {r}를 더하거나"
                      " 본문 인용을 목록에 있는 번호로 고친다") for r in sorted(used - have)]
    out += [Finding(r, f"고아 REF(어디서도 인용 안 함): {r} — 고칠 길: 본문에서 인용하거나 참고문헌 목록에서 뺀다",
                    kind="orphan") for r in sorted(have - used)]
    return GateOutput(len(model.references), out)


# ── V13 ──

_NON_PRIMARY = re.compile(r"wikipedia\.org|bionity\.com|namu\.wiki|\bwikipedia\b", re.I)


def _card_ref_list_re(model: DocModel) -> re.Pattern | None:
    """카드 말미 「인용 목록」 꼴 — 문서(시리즈)의 작성 관례라 설정으로만 받는다.

    정규식의 둘째 묶음이 목록 본문이어야 한다. 예(시리즈 관례):
    `인용 참고문헌 \\((\\d+)건\\)\\.\\*\\*(.{0,1200})`
    """
    pat = _citation_cfg(model).get("card_ref_list_pattern")
    return re.compile(pat, re.S) if pat else None


@gate("V13", samples=[
    Sample(sample_model(cards={"1.1": {"sections": {"s": {"body": "x"}}}},
                        references=[{"id": "REF-001", "url": "https://a/x", "title": "T"},
                                    {"id": "REF-002", "url": "https://a/x/", "title": "T"}]),
           expect=1),
    Sample(sample_model(cards={"1.1": {"sections": {"s": {"body": "x"}}}},
                        references=[{"id": "REF-001", "url": "https://a/x", "title": "T"}]),
           expect=0),
])
def v13_ref_registry(model: DocModel) -> GateOutput:
    """같은 문헌 중복 등록 · 비원전(백과사전) 출처 · 카드 말미 「인용 참고문헌」 목록 정합."""
    out: list[Finding] = []
    by_url: dict[tuple[str, str], list[str]] = defaultdict(list)
    for r in model.references:
        u = str(r.get("url", "")).strip().rstrip("/")
        t = re.sub(r"\s+", "", str(r.get("title", "")))[:40]
        if u:
            by_url[(u, t)].append(str(r.get("id")))
    for (u, _t), ids in by_url.items():
        if len(ids) > 1:
            out.append(Finding("=".join(ids), f"동일 문헌 중복 등록: {'='.join(ids)}  {u[:60]}"))
    np_ok = _citation_cfg(model).get("nonprimary_ok") or {}
    cards_dump = json.dumps(model.cards, ensure_ascii=False)
    for r in model.references:
        rid = str(r.get("id"))
        if rid in np_ok or not _NON_PRIMARY.search(str(r.get("url", ""))):
            continue
        n = len(re.findall(re.escape(rid), cards_dump))
        out.append(Finding(rid, f"비원전 출처(백과사전 등): {rid} — 본문 인용 {n}회  "
                                f"{str(r.get('title', ''))[:40]}"))
    tail_re = _card_ref_list_re(model)
    if tail_re:
        # 목록·본문을 렌더 줄과 같은 인용 문법으로 센다(범위·줄여 쓴 목록 펼침, USER-REF — 검증 V-93 고침 1회차)
        from techdoc_core.renderers.markdown_tree import cited_ref_ids
    for cid, card in model.cards.items() if tail_re else ():
        whole = "\n".join(b for _, _, b in card_texts(card))
        m = tail_re.search(whole)
        if not m:
            continue
        listed = set(cited_ref_ids([m.group(2)]))
        used = set(cited_ref_ids([whole[:m.start()]]))
        for r in sorted(used - listed):
            out.append(Finding(f"{cid}:{r}", f"{cid} 말미 인용 목록에 없음: {r}"))
        for r in sorted(listed - used):
            out.append(Finding(f"{cid}:{r}", f"{cid} 말미 목록에만 있고 본문에 없음: {r}"))
    return GateOutput(len(model.references) + len(model.cards), out)


# ── V45 ──

# 인용 뒤 괄호 덧말이 붙어 마크다운 링크가 된 것. 주소 꼴(http·경로·.md/.html·앵커)은 제외.
_REF_PAREN_LINK = re.compile(
    r"\[(?:USER-)?REF-\d{3,4}\]\((?!https?:|mailto:|#|\.{0,2}/)"
    r"(?![^()\n]*\.(?:md|html?)(?:#[^()\n]*)?\))"
    r"(?:[^()\n]|\([^()\n]*\)){1,300}\)")
_REF_PAREN_OPEN = re.compile(r"\[(?:USER-)?REF-\d{3,4}\]\((?!https?:|mailto:|#|\.{0,2}/)[^()\n]*$")


@gate("V45", samples=[
    Sample(sample_model(tree={"a.md": "근거[REF-003](표 1-2)."}), expect=1),
    Sample(sample_model(tree={"a.md": "근거[REF-003] (표 1-2)."}), expect=0),
])
def v45_ref_paren_link(model: DocModel) -> GateOutput:
    """인용 바로 뒤 괄호가 링크 주소로 읽혀 웹북에서 죽은 링크가 되는 꼴."""
    files = model.prose()
    out: list[Finding] = []
    for tf in files:
        in_fence = False
        for i, line in enumerate(tf.text.split("\n")):
            if line.lstrip().startswith("```"):
                in_fence = not in_fence
                continue
            if in_fence:
                continue
            for m in [*_REF_PAREN_LINK.finditer(line), *_REF_PAREN_OPEN.finditer(line)]:
                out.append(Finding(f"{tf.rel}:{i + 1}",
                                   f"인용 뒤 괄호가 링크로 읽힘 — {m.group(0)[:40]} (사이에 한 칸)"))
    return GateOutput(len(files), out)


# ── V68 ──

_REF_INTERNAL_BUILTIN = r"\.\./|_card\.json"
_REF_PLACEHOLDER = re.compile(
    r"(?:\bet al\.|\bauthors\b|^Various\b|^Author\b|연구진|저자진|게재 저자|미상|연구팀|개발팀|저자팀"
    r"|공저자|다수 공저|\(인용\)|(?:^|\s)외(?=[\s.,)&]|$)|\(추정\)|& 다수|^다수\.?$"
    r"|(?:^|\s)Team\.?$)", re.I)  # 「… Team」 단체 지은이 — 시리즈 다음판 3에서 보완
# 인용 변환기(apa_cite.PLACEHOLDER)와 같은 기준의 지은이 자리표시
_AUTHOR_PLACEHOLDER = re.compile(
    r"^(?:|et al\.?|authors?|various|unknown|anonymous|n/?a|미상|저자 ?미상|연구진|저자진|게재 저자|"
    r"연구팀|개발팀|저자팀|공저자|다수|다수 공저|복수 ?저자|여러 ?저자|\(.*\)|「.*」 ?저자|[-—?])$", re.I)


def _internal_re(model: DocModel) -> re.Pattern:
    names = [re.escape(str(n)) for n in _citation_cfg(model).get("internal_files") or []]
    return re.compile("(?:" + "|".join([_REF_INTERNAL_BUILTIN, *names]) + ")")


def _author_key(s: str) -> str:
    return s.strip().rstrip(". ").casefold()


def ref_list_issues(text: str, internal: re.Pattern,
                    group_ok: frozenset[str] = frozenset()) -> list[str]:
    """참고문헌 md 한 벌의 문제 — 내부 파일·지은이 자리표시·국문/영문 묶음·정렬.

    group_ok: 정당한 단체 지은이(「R Core Team」 등, `_author_key`로 맞춤) — 자리표시로 안 잡는다.
    """
    out: list[str] = []
    sec, prev = "", None
    for ln in text.split("\n"):
        if ln.startswith("## "):
            sec, prev = ln, None
            continue
        if not ln.startswith("- "):
            continue
        e = ln[2:]
        m = re.search(r"\[(REF-\d+)\]\s*$", e)
        rid = m.group(1) if m else "?"
        lead = re.split(r"\s\(\d{4}[a-z]?\)|\s\(n\.d\.\)", e, maxsplit=1)[0].strip()
        if internal.search(e):
            out.append(f"내부 작업 파일 — {rid} {e[:40]}")
        if _REF_PLACEHOLDER.search(lead) and _author_key(lead) not in group_ok:
            out.append(f"지은이 자리표시 — {rid} {lead[:40]}")
        first = next((c for c in lead if c.isalpha()), "")
        if ("국문" in sec and not re.match(r"[가-힣]", first)) or \
                ("영문" in sec and re.match(r"[가-힣]", first)):
            out.append(f"묶음 어긋남 — {rid} {lead[:30]}")
        key = lead.split(",")[0].rstrip(". ").casefold()
        if prev is not None and key < prev:
            out.append(f"정렬 어긋남 — {rid} {lead[:30]}")
        prev = key
    return out


def _entries(tf: TreeFile) -> int:
    return sum(1 for ln in tf.text.split("\n") if ln.startswith("- "))


GROUP_AUTHOR_FIELDS = ("institution",)


@gate("V68", samples=[
    Sample(sample_model(reference_md={"참고문헌.md": "## 영문\n- et al. (2020). T. [REF-001]\n"}),
           expect=1),
    Sample(sample_model(reference_md={"참고문헌.md": "## 영문\n- Kim, H. (2020). T. [REF-001]\n"}),
           expect=0),
])
def v68_reference_list(model: DocModel) -> GateOutput:
    """참고문헌 목록: 독자가 볼 수 없는 내부 파일 · 지은이 자리표시·빈칸 · 묶음과 정렬."""
    internal = _internal_re(model)
    group_ok = frozenset(_author_key(str(a))
                         for a in _citation_cfg(model).get("group_authors_ok") or [])
    out: list[Finding] = []
    from techdoc_core.qc.gates.leak import number_repeats

    for tf in model.reference_md:
        # 같은 항목 글이 목록에 되풀이되면 건수는 그대로, 차례를 붙여 지적을 고유하게(F111)
        out += [Finding(tf.rel, msg)
                for msg in number_repeats(ref_list_issues(tf.text, internal, group_ok), "이 파일")]
    # 단체 지은이 칸(F110) — `authors`가 비어도 이 칸에 이름이 있으면 APA 단체 지은이로 지은이가 있다.
    # 플러그인 KeyRef 스키마의 `institution`이 기본. 지은이 칸만 보는 문서 규약은 []로 끈다
    gfields = _citation_cfg(model).get("group_author_fields")
    gfields = [str(f) for f in (GROUP_AUTHOR_FIELDS if gfields is None else gfields) if str(f)]
    for r in model.references:
        authors = [a for a in (r.get("authors") or []) if str(a).strip()]
        authors = [a for a in authors if not _AUTHOR_PLACEHOLDER.match(str(a).strip())]
        group = [g for f in gfields if isinstance(g := r.get(f), str) and g.strip()
                 and not _AUTHOR_PLACEHOLDER.match(g.strip())]
        if not authors and not group:
            out.append(Finding("reference_list.json",
                               f"지은이 빈칸 — {r.get('id')} {str(r.get('title') or '')[:30]}"))
    targets = sum(_entries(tf) for tf in model.reference_md) + len(model.references)
    return GateOutput(targets, out)


# ── V92 (v1.12-c2) ──

# 인용 바로 뒤 `(`는 주소가 없어도 마크다운 링크로 읽힌다(F80) — 원고층 한 줄 검사.
# V45(웹북 변환 전 가짜 링크)와 달리 http·경로 꼴도 가리지 않는다(인용 뒤에 주소를 붙일 일이 없다).
_REF_PAREN = re.compile(r"\[(?:USER-)?REF-\d{3,4}\]\(")
_FENCE_V92 = re.compile(r"^[ \t]*(`{3,}|~{3,})[^\n]*\n.*?^[ \t]*\1[`~]*[ \t]*$", re.M | re.S)


def _paren_hits(prose: str, *, skip_v45: bool) -> int:
    """`[REF-n](` 개수. skip_v45면 V45 정규식이 같은 자리에서 잡는 것은 센 것으로 치지 않는다."""
    if not skip_v45:
        return len(_REF_PAREN.findall(prose))
    n = 0
    for line in prose.split("\n"):
        covered = {m.start() for rx in (_REF_PAREN_LINK, _REF_PAREN_OPEN) for m in rx.finditer(line)}
        n += sum(1 for m in _REF_PAREN.finditer(line) if m.start() not in covered)
    return n


def _manuscript_units(model: DocModel):
    """(위치, 글) — 카드 본문(self_check 제외)·md 원고(draft). 렌더 트리는 참고문헌이 붙어 뺀다."""
    for cid, key, _title, body in model.card_items():
        if key != "self_check":
            yield f"{cid}:{key}", body
    for tf in model.draft:
        yield tf.rel, tf.text


@gate("V92", samples=[
    Sample(sample_model(cards={"1.1": {"sections": {"s": {"body": "합니다 [REF-001](16.5절)."}}}},
                        references=[{"id": "REF-001"}]), expect=1),
    Sample(sample_model(cards={"1.1": {"sections": {"s": {"body": "합니다 [REF-001] (16.5절)."}}}},
                        references=[{"id": "REF-001"}]), expect=0),
    Sample(sample_model(cards={"1.1": {"sections": {"s": {"body": "식 $a[REF-001]$ 다."}}}},
                        references=[{"id": "REF-001"}]), expect=1),
    Sample(sample_model(cards={"1.1": {"sections": {"s": {"body": "범위 [REF-001~003]."}}}},
                        references=[{"id": "REF-001"}, {"id": "REF-002"}]), expect=1),
])
def v92_render_citation(model: DocModel) -> GateOutput:
    """렌더가 독자 표기로 못 바꾸는 인용 — 렌더 앞 서지 게이트(F89)와 `[REF](` 검사(F80①).

    ① 인용 뒤 괄호 `[REF-n](…)` — 마크다운이 링크로 삼켜 죽은 링크가 된다.
    ② 수식 속 인용 번호 — 수식은 건드리지 않아 번호가 그대로 독자에게 보인다(수식 밖으로 옮길 것).
    ③ 목록에 없는 번호 — 렌더 뒤 번호 대신 「[출처 미확인]」이 된다. 본문·발췌·범위(`REF-205~208`)를
       모두 본다. 번호가 한 개로 적힌 본문 인용은 V8이 이미 잡으므로 그 밖(범위 속·발췌 속)만 센다.
    인용 읽는 규칙은 렌더러(`renderers.cite.scan_text`)와 같다. 참고문헌 목록이 없으면 ③은 성립하지 않는다.
    """
    from techdoc_core.renderers.cite import scan_text

    have = {str(r.get("id")) for r in model.references if r.get("id")}
    out: list[Finding] = []
    units = list(_manuscript_units(model))
    # V45가 실제로 읽는 원고만(prose 규칙: draft가 있으면 `_` 시작 파일 제외) — 나머지는 V92가 센다
    drafts = {tf.rel for tf in model.prose()} if model.draft else set()
    for loc, body in units:
        body = body.replace("\\n", "\n")  # JSON에서 두 번 이스케이프된 줄바꿈도 줄로 읽는다(V8과 같음)
        prose = _REF_TICK.sub(" ", _FENCE_V92.sub(" ", body))
        # V45(산문 md 층)가 같은 줄에서 이미 지적하는 꼴은 한 번만 세려고 뺀다 — 카드는 V45가 안 읽는다
        n = _paren_hits(prose, skip_v45=loc in drafts)
        if n:
            out.append(Finding(loc, f"인용 뒤 괄호가 링크로 읽힘 {n}곳 — `[REF-n] (…)`처럼 한 칸 띄우거나 "
                                    f"문장으로 풀 것 (F80)"))
        amb: list[str] = []
        outside, inside = scan_text(body, have, amb)
        if amb:  # 적힌 그대로·앞 자리 공유 둘 다 목록에 있음 — 렌더는 적힌 그대로로 읽는다(c7 리뷰 I2)
            out.append(Finding(loc, f"줄여 쓴 번호 목록이 모호함 — 적힌 그대로로 읽음, 번호를 다 적을 것: "
                                    f"{'; '.join(amb)}", kind=ADVISORY_KIND))
        if inside:
            out.append(Finding(loc, f"수식 속 인용 번호 — 렌더가 바꾸지 않아 독자에게 보임, 수식 밖으로: "
                                    f"{', '.join(inside)}"))
        if have:
            plain = cited_refs(body)
            missing = [r for r in outside if r not in have and r not in plain]
            if missing:
                out.append(Finding(loc, f"목록에 없는 인용(범위 속): {', '.join(missing)}"))
    if have:
        for r in model.references:
            rid = str(r.get("id") or "?")
            ex = str(r.get("excerpt") or "")
            if not ex:
                continue
            outside, inside = scan_text(ex, have)
            missing = [i for i in [*outside, *inside] if i not in have]
            if missing:
                out.append(Finding(rid, f"발췌 속 목록에 없는 인용: {', '.join(missing)}"))
    return GateOutput(len(units) + len(model.references), out)
