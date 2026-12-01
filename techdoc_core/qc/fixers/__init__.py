"""본체 교정기 — 게이트가 찾고 교정기가 고친다 (v1.12-f2-2, F105 부분 대응 · F104 ④ · 설계 D18).

교정기 공통 규약(D18):
- 규칙 id를 단다(`Fixer.rules`). 모든 교정기는 W-077(공용 수정기는 기본 dry-run이라 그대로 검사기로
  쓴다)을 따른다.
- `--dry-run`이 기본이다. 바꾼 자리는 D9 지적 꼴(`source: fix`)로 낸다 — 적용하면 decision 「적용」,
  dry-run이면 「제안」, 기계로 고치지 않고 사람에게 넘기는 자리는 「보류」.
- 멱등: 같은 입력에 두 번 돌리면 두 번째 변경은 0이다.
- 내용을 지우지 않는다. 덧붙이는 교정기(`additive`)는 원문 글자가 모두 남는지 글자 다중집합으로
  확인하고, 바꿔 쓰는 교정기는 정해진 자리(대장 낱말·대장 행)만 바꾸며 값·출처·도표 번호를 지킨다.
  글을 줄이는 대장 행은 `delete: true`로 명시해야 한다.
- **근거 있는 것만 적용**(P0-01): 문서 자체(이미 있는 정의·캡션)나 확정된 대장(terms.yaml·치환 대장)으로
  뒷받침되는 바꿈만 `confirmed`이다. 그 밖(사전에만 있는 원어 등)은 `--apply`로도 쓰지 않고 「제안」으로
  남기며, 사람이 지적 id로 하나하나 승인(`accept`)한 것만 적용한다.
- 인용(`>`)·코드(울타리·들여쓰기·인라인)·수식·인용 표지(`[REF-…]`·저자-연도 괄호)·링크·굵게 쓴 이름·태그와
  대장의 다른 핵심어는 건드리지 않는다(`protected_spans` — V93이 가리는 자리와 같다).
- 적용은 원자 쓰기(임시 파일 → `os.replace`)이고, 바꾸기 전 파일을 `<이름>.bak`으로 남긴다. 여러 파일 중
  하나라도 실패하면 이미 바꾼 파일을 되돌린다.
- qc 결과의 규칙 id(규칙이 없는 게이트는 게이트 id)로 맞는 교정기를 **제안만** 한다(자동 실행 없음).

입력은 self-model 카드 파일(`cards/*_card.json`)이다. 카드 파일은 직렬화 왕복(같은 들여쓰기·같은
끝 줄바꿈)이 되는 것만 쓴다 — 손으로 맞춘 꼴의 카드는 보류로 남겨 원고 꼴을 지킨다.

공개 본체 규칙의 도구 집행 항목은 `public_tool_entries`로 종류(교정기·검사기·생성기)와 교정기 연결
(`{fixer: id}`)을 싣는다(`scripts.bundle_split` — v1.12-k5부터 정본 `bundles/core/rules/<영역>.yaml`의
check·achieve에 이전됨). LLM 호출 0회.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import re
from collections import Counter, defaultdict
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path

from techdoc_core.ordering import natural_key

FIX_SCHEMA = "techdoc-fix/1"
# 모든 교정기가 따르는 규약 규칙 — 제안 대조(qc 규칙 id)에는 쓰지 않는다
CONTRACT_RULES = ("W-077",)
PENDING = "본체 교정기 없음 — 아래 층 교정기 판정(사람) 대기"

# 카드에서 글이 아닌 칸(식별자·경로·메타·자기점검) — 교정기는 건드리지 않는다
SKIP_KEYS = frozenset({
    "card_id", "id", "parent_id", "path", "src", "url", "doi", "status", "importance", "card_type",
    "type", "self_check", "self_check_meta", "writing_meta", "meta", "meta_info", "refs", "ref_ids",
    "keyrefs", "sources", "mermaid", "spec", "schema_version",
})
BODY_KEYS = frozenset({"body", "content", "narrative", "text"})
# 렌더되지만 교정하지 않는 칸 — 참고문헌 목록(서지는 KeyRef가 정본)
NOT_FIXED_FIELDS = ("references_used", "refs_used")
_FENCE = re.compile(r"```.*?(?:```|\Z)", re.S)


# ── 교정기 틀 ──

@dataclass(frozen=True)
class FixContext:
    """교정기 입력 — 용어 대장(`TermBook`), 약어 원어 사전 {약어: 원어 | [{ko, origin}]}, 치환 대장
    행 목록, 설정 `render.fields`(기본 렌더러보다 더 싣는 카드 칸, F117)."""
    termbook: object | None = None
    abbr: Mapping | None = None
    ledger: list | None = None
    render_fields: tuple[str, ...] = ()
    # 약어표 자리 — 설정 `extra.terms.abbr_rule_sentence`(V64와 같은 정규식). 이 글이 든 카드는 약어를
    # 정의하는 자리라 FX-abbr_origin이 장 첫 풀이로 보지 않는다
    abbr_rule_sentence: str = ""


@dataclass
class Change:
    """글 칸(`path`) 안 `offset`의 `before`를 `after`로(덧붙임은 before 빈 글)."""
    cid: str
    path: tuple
    offset: int
    before: str
    after: str
    msg: str
    nature: str = ""  # 비면 교정기 nature
    # 문서 자체·확정 대장으로 뒷받침되는가 — 아니면 --apply로도 쓰지 않고 「제안」(항목별 accept만)
    confirmed: bool = True


@dataclass
class Hold:
    """기계로 고치지 않고 사람에게 넘기는 자리."""
    cid: str
    path: tuple
    offset: int
    msg: str
    suggestion: str = ""


class Fixer:
    id: str = ""
    title: str = ""
    rules: tuple[str, ...] = ()
    gates: tuple[str, ...] = ()  # 규칙이 없는 게이트(신규 게이트)와의 대응
    nature: str = "규칙"  # D9 nature
    additive: bool = False  # 덧붙이기만 — 원문 글자가 모두 남아야 한다

    def ready(self, ctx: FixContext) -> str | None:
        """돌릴 수 없으면 까닭(입력 없음 등), 돌릴 수 있으면 None."""
        return None

    def plan(self, cards: dict[str, dict], ctx: FixContext) -> list[Change | Hold]:
        raise NotImplementedError


FIXERS: dict[str, Fixer] = {}


def register(cls: type[Fixer]) -> type[Fixer]:
    inst = cls()
    if inst.id in FIXERS:
        raise ValueError(f"교정기 id 중복: {inst.id}")
    FIXERS[inst.id] = inst
    return cls


# ── 카드 글 칸 ──

def rendered(path: tuple, render_fields: tuple[str, ...] = ()) -> bool:
    """글 칸이 렌더 산출물에 실리는가 — 렌더러 상수 `RENDERED_CARD_FIELDS`(참고문헌 칸 제외)와
    설정 `render.fields`. 실리지 않는 칸(작성 메모·인용 목적 등)은 고쳐도 독자에게 닿지 않아 둔다."""
    from techdoc_core.renderers.markdown_tree import RENDERED_CARD_FIELDS

    names = [str(p) for p in path if not isinstance(p, int)]
    fields = {*RENDERED_CARD_FIELDS, *render_fields} - set(NOT_FIXED_FIELDS)
    return any(".".join(names[:i]) in fields for i in range(1, len(names) + 1))


def text_leaves(card, body_only: bool = False,
                render_fields: tuple[str, ...] = ()) -> Iterator[tuple[tuple, str]]:
    """카드에서 렌더되는 글 칸 (경로, 글) — 결정적 순서(카드 JSON 순서). 메타 칸(`SKIP_KEYS`)은 뺀다."""
    def walk(o, path):
        if isinstance(o, str):
            yield path, o
        elif isinstance(o, dict):
            for k, v in o.items():
                if k not in SKIP_KEYS:
                    yield from walk(v, (*path, k))
        elif isinstance(o, list):
            for i, v in enumerate(o):
                yield from walk(v, (*path, i))

    for path, s in walk(card, ()):
        if body_only and (not path or path[-1] not in BODY_KEYS):
            continue
        if not rendered(path, render_fields):
            continue
        yield path, s


def protected_spans(text: str, keep: re.Pattern | None = None) -> list[tuple[int, int]]:
    """교정기가 건드리지 않는 자리 — V93·V94와 같은 가림을 한 곳(`qc.gates.terms.protected_spans`,
    `INLINE_MASKS`를 `_clean`과 함께 씀)에서 가져온다: 코드·$$ 수식·인용(`>`) 줄 전체, 줄 안 인라인 코드·수식·
    인용 표지·저자-연도 괄호·그림, 교정기만 더 가리는 링크·태그·굵게 쓴 말, `keep`(대장 핵심어 등)."""
    from techdoc_core.qc.gates.terms import protected_spans as shared

    return shared(text, keep)


def overlaps(a: int, b: int, spans: list[tuple[int, int]]) -> bool:
    return any(a < y and x < b for x, y in spans)


def fence_spans(text: str) -> list[tuple[int, int]]:
    """코드 울타리(mermaid·chart 등) 자리 — 교정기는 그 안을 건드리지 않는다(W-088)."""
    return [m.span() for m in _FENCE.finditer(text)]


def in_spans(pos: int, spans: list[tuple[int, int]]) -> bool:
    return any(a <= pos < b for a, b in spans)


def path_str(path: tuple) -> str:
    return ".".join(str(p) for p in path)


def _get(card, path: tuple):
    for p in path:
        card = card[p]
    return card


def _set(card, path: tuple, value) -> None:
    for p in path[:-1]:
        card = card[p]
    card[path[-1]] = value


# ── 카드 파일 ──

@dataclass
class CardFile:
    path: Path
    raw: str
    data: dict
    fmt: tuple | None  # (indent, ensure_ascii, 끝 글) — 직렬화 왕복이 안 되면 None(쓰지 않음)


def _detect_format(raw: str, data) -> tuple | None:
    for indent in (2, 1, 4, None):
        for ascii_ in (False, True):
            s = json.dumps(data, ensure_ascii=ascii_, indent=indent)
            if raw.startswith(s) and raw[len(s):].strip() == "":
                return indent, ascii_, raw[len(s):]
    return None


def dump_card(data, fmt: tuple) -> str:
    indent, ascii_, tail = fmt
    return json.dumps(data, ensure_ascii=ascii_, indent=indent) + tail


def load_card_files(cards_dir: Path) -> tuple[dict[str, CardFile], list[str]]:
    """{카드 id: CardFile} (카드 id 자연 순서)와 읽지 못한 파일 목록."""
    files: dict[str, CardFile] = {}
    errors: list[str] = []
    if not cards_dir.is_dir():
        return files, errors
    for p in sorted(cards_dir.rglob("*_card.json"), key=lambda x: x.as_posix()):
        try:
            raw = p.read_text(encoding="utf-8")
            data = json.loads(raw)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
            errors.append(f"{p.name}: {type(e).__name__}")
            continue
        if not isinstance(data, dict):
            errors.append(f"{p.name}: 카드가 객체가 아님")
            continue
        cid = p.stem.removesuffix("_card")
        if cid in files:
            errors.append(f"{p.name}: 카드 id 중복 {cid}")
            continue
        files[cid] = CardFile(p, raw, data, _detect_format(raw, data))
    ordered = {cid: files[cid] for cid in sorted(files, key=natural_key)}
    return ordered, errors


# ── 실행 ──

def _snippet(text: str, off: int, before: str, after: str, width: int = 15) -> str:
    s = text[max(0, off - width):off] + after + text[off + len(before):off + len(before) + width]
    return s.replace("\n", "⏎")


def _apply_leaf(text: str, chs: list[Change]) -> tuple[str, list[tuple[Change, str]]]:
    """한 글 칸에 바꿈을 적용 — (새 글, [(보류할 바꿈, 까닭)]). 겹치거나 자리가 어긋나면 보류."""
    held: list[tuple[Change, str]] = []
    ok: list[Change] = []
    end = -1
    for ch in sorted(chs, key=lambda c: (c.offset, len(c.before))):
        if text[ch.offset:ch.offset + len(ch.before)] != ch.before:
            held.append((ch, "자리 글이 다름"))
        elif ch.offset < end:
            held.append((ch, "다른 바꿈과 겹침"))
        else:
            ok.append(ch)
            end = ch.offset + len(ch.before)
    new = text
    for ch in sorted(ok, key=lambda c: c.offset, reverse=True):
        new = new[:ch.offset] + ch.after + new[ch.offset + len(ch.before):]
    return new, held


def content_ids(fixer_id: str, items: list) -> dict[int, str]:
    """지적 id — `FIX-` + 교정기·카드·글 칸·바꿀 글·바꾼 글(보류는 글)의 sha1 앞 10자. 같은 열쇠가 한 계획에
    여럿이면(같은 칸 같은 낱말) 차례 번호를 열쇠에 더한다. 위치(글자 자리)는 넣지 않는다 — 앞 자리 적용으로
    밀려도 같은 제안이 같은 id다(N2)."""
    out: dict[int, str] = {}
    seen: dict[str, int] = {}
    for it in items:
        if isinstance(it, Change):
            base = "\x1f".join([fixer_id, it.cid, path_str(it.path), it.before, it.after])
        else:
            base = "\x1f".join([fixer_id, it.cid, path_str(it.path), "hold", it.msg])
        n = seen.get(base, 0)
        seen[base] = n + 1
        out[id(it)] = "FIX-" + hashlib.sha1(f"{base}\x1f{n}".encode()).hexdigest()[:10]
    return out


def run_fixers(cards_dir: Path, ids: list[str] | None, ctx: FixContext,
               apply: bool = False, accept: set[str] | frozenset = frozenset()) -> dict:
    """교정기를 차례로 돌린다 — 기본 dry-run(파일을 쓰지 않음). 앞 교정기의 바꿈은 메모리에서 이어 받는다.

    지적 id는 내용 주소(`content_ids` — 교정기·카드·글 칸·바꿀 글·바꾼 글)라 dry-run과 --apply, 다른 제안을
    적용한 뒤에도 같은 제안을 가리킨다. 근거 없는 바꿈(`confirmed=False`)은 `accept`에 그 id가 있을 때만 적용하고,
    지금 제안에 없는 id가 `accept`에 있으면 아무것도 쓰지 않고 ValueError(낡은 id로 다른 자리를 고치지 않게)."""
    accept = set(accept or ())
    offered: set[str] = set()
    confirmed_ids: set[str] = set()
    files, errors = load_card_files(Path(cards_dir))
    cards = {cid: copy.deepcopy(cf.data) for cid, cf in files.items()}
    wanted = list(ids) if ids else list(FIXERS)
    unknown = [f for f in wanted if f not in FIXERS]
    if unknown:
        raise ValueError(f"모르는 교정기 id: {', '.join(unknown)} (있는 것: {', '.join(FIXERS)})")
    report: dict = {"schema": FIX_SCHEMA, "mode": "apply" if apply else "dry-run",
                    "cards_dir": str(cards_dir), "cards": len(files), "load_errors": errors,
                    "fixers": [], "findings": [], "written": [], "backups": [], "summary": {}}

    def emit(fx: Fixer, fix_id: str, cid: str, path: tuple, offset: int, msg: str, suggestion: str,
             decision: str, nature: str = "") -> None:
        loc = f"{cid}|{path_str(path)}:{offset}" if path else cid
        report["findings"].append({
            "id": fix_id, "source": "fix", "fixer": fx.id, "rules": list(fx.rules),
            "layer": "본체", "severity": "권장", "nature": nature or fx.nature, "loc": loc, "msg": msg,
            "suggestion": suggestion, "decision": decision})

    for fid in wanted:
        fx = FIXERS[fid]
        why = fx.ready(ctx)
        row = {"id": fx.id, "title": fx.title, "rules": list(fx.rules),
               "status": "skip" if why else "run", "reason": why or ""}
        report["fixers"].append(row)
        if why:
            continue
        items = fx.plan(cards, ctx)
        fix_ids = content_ids(fx.id, items)
        offered |= {fix_ids[id(it)] for it in items
                    if isinstance(it, Change) and not it.confirmed}
        confirmed_ids |= {fix_ids[id(it)] for it in items if isinstance(it, Change) and it.confirmed}
        by_leaf: dict[tuple, list[Change]] = defaultdict(list)
        verdict: dict[int, tuple[str, str]] = {}  # id(Change) → (결정, 덧붙일 까닭)
        for it in items:
            if not isinstance(it, Change):
                continue
            if not (it.confirmed or fix_ids[id(it)] in accept):
                verdict[id(it)] = ("제안", f"확인 필요: 문서 안 근거 없음 — 맞으면 --accept {fix_ids[id(it)]}")
                continue
            by_leaf[(it.cid, it.path)].append(it)
        new_text: dict[tuple, str] = {}
        for (cid, path), chs in by_leaf.items():
            if files[cid].fmt is None:
                for ch in chs:
                    verdict[id(ch)] = ("보류", "카드 파일 꼴이 직렬화 왕복과 달라 쓰지 않음 — 손으로")
                continue
            old = _get(cards[cid], path)
            new, held = _apply_leaf(old, chs)
            for ch, why_h in held:
                verdict[id(ch)] = ("보류", why_h)
            if fx.additive and Counter(old) - Counter(new):
                for ch in chs:
                    verdict[id(ch)] = ("보류", "원문 글자가 사라짐 — 덧붙임 교정기 규약 위반")
                continue
            _set(cards[cid], path, new)
            new_text[(cid, path)] = old
        n_prop = n_hold = 0
        for it in items:
            if isinstance(it, Hold):
                emit(fx, fix_ids[id(it)], it.cid, it.path, it.offset, it.msg, it.suggestion, "보류")
                n_hold += 1
                continue
            dec, why_h = verdict.get(id(it), ("적용" if apply else "제안", ""))
            old = new_text.get((it.cid, it.path), _get(cards[it.cid], it.path))
            emit(fx, fix_ids[id(it)], it.cid, it.path, it.offset,
                 it.msg + (f" — {why_h}" if why_h else ""),
                 _snippet(old, it.offset, it.before, it.after), dec, it.nature)
            if dec == "보류":
                n_hold += 1
            else:
                n_prop += 1
        report["summary"][fx.id] = {"proposed": n_prop, "held": n_hold}

    bad = accept - offered
    if bad:
        sure = sorted(bad & confirmed_ids)
        stale = sorted(bad - confirmed_ids)
        parts = ([f"낡은 id(지금 제안에 없음): {', '.join(stale)}"] if stale else []) + \
                ([f"확정 제안 id(승인 없이 --apply가 씀): {', '.join(sure)}"] if sure else [])
        raise ValueError(" · ".join(parts) + " — 같은 입력으로 dry-run을 다시 돌려 「확인 필요」 제안 id를 "
                         "확인한다(아무것도 쓰지 않음)")
    changed = [cid for cid in cards if cards[cid] != files[cid].data]
    report["changed_cards"] = changed
    if apply and changed:
        write_atomic([(files[cid].path, files[cid].raw, dump_card(cards[cid], files[cid].fmt))
                      for cid in changed])
        report["written"] = [files[cid].path.name for cid in changed]
        report["backups"] = [f"{files[cid].path.name}.bak" for cid in changed]
    return report


def write_atomic(jobs: list[tuple[Path, str, str]]) -> None:
    """[(경로, 옛 글, 새 글)] — 임시 파일에 다 쓴 뒤 하나씩 `os.replace`. 바꾸기 전 글은 `<이름>.bak` —
    이미 있으면 덮지 않는다(가장 처음 원본을 지킴, 여러 번 적용해도 처음으로 돌아갈 수 있게).
    중간에 실패하면 이미 바꾼 파일을 옛 글로 되돌리고 임시 파일을 지운 뒤 오류를 다시 낸다."""
    tmps: list[Path] = []
    done: list[tuple[Path, str]] = []
    try:
        for path, _old, new in jobs:
            tmp = path.with_name(path.name + ".fixtmp")
            tmp.write_text(new, encoding="utf-8")
            tmps.append(tmp)
        for (path, old, _new), tmp in zip(jobs, tmps, strict=True):
            bak = path.with_name(path.name + ".bak")
            if not bak.exists():
                bak.write_text(old, encoding="utf-8")
            os.replace(tmp, path)
            done.append((path, old))
    except BaseException:
        for path, old in done:
            path.write_text(old, encoding="utf-8")
        for tmp in tmps:
            if tmp.exists():
                tmp.unlink()
        raise


def fix_exit_code(report: dict) -> int:
    """0 고칠 것 없음·적용함 · 1 dry-run에서 고칠 자리가 있음(검사기로 쓸 때 실패 — W-077)."""
    if report["mode"] == "apply":
        return 0
    return 1 if any(f["decision"] == "제안" for f in report["findings"]) else 0


# ── qc 결과 → 교정기 제안 ──

def suggest_fixers(qc_report: dict) -> list[dict]:
    """fail 게이트마다 맞는 교정기 — 게이트 규칙 id와 교정기 규칙 id(규약 규칙 W-077 제외)가 겹치거나,
    규칙이 없는 게이트면 교정기의 `gates`에 그 게이트가 있을 때. 제안만 한다(실행하지 않음)."""
    out: list[dict] = []
    for r in qc_report.get("results") or []:
        if r.get("verdict") != "fail":
            continue
        g_rules = set(r.get("rules") or [])
        hit: list[str] = []
        rules: set[str] = set()
        for fid, fx in FIXERS.items():
            common = (set(fx.rules) - set(CONTRACT_RULES)) & g_rules
            if common or r.get("gate") in fx.gates:
                hit.append(fid)
                rules |= common
        if hit:
            out.append({"gate": r["gate"], "fixers": hit, "rules": sorted(rules)})
    return out


# ── 규칙 묶음의 도구 집행 ↔ 교정기 대응(F104 ④) ──

_FIXER_TOOL = re.compile(r"fix_|교정기|수정기|dedup", re.I)
_BUILD_TOOL = re.compile(r"build|sync|palette\.py", re.I)


def tool_kind(name: str) -> str:
    """대장의 도구 이름 → 공개 종류: 원고를 고치는 「교정기」, 산출물을 만드는 「생성기」, 나머지 「검사기」."""
    s = str(name or "")
    if _FIXER_TOOL.search(s):
        return "교정기"
    if _BUILD_TOOL.search(s):
        return "생성기"
    return "검사기"


def rule_fixers(rule_id: str) -> list[str]:
    return [fid for fid, fx in FIXERS.items() if rule_id in fx.rules]


def public_tool_entries(rule: Mapping) -> list[dict]:
    """대장 행 → 공개판 항목: 도구 집행 `{tool: 종류, level}`(같은 종류·수준은 하나로, 세부 도구 이름은
    비공개) + 이 규칙을 고치는 본체 교정기 `{fixer: id}`. 교정기 종류인데 본체 교정기가 없으면 `pending`."""
    out: list[dict] = []
    seen: set[tuple] = set()
    for e in rule.get("enforce") or []:
        if not isinstance(e, Mapping) or not e.get("tool"):
            continue
        key = (tool_kind(str(e["tool"])), str(e.get("level") or ""))
        if key in seen:
            continue
        seen.add(key)
        out.append({"tool": key[0], "level": key[1]})
    fixers = rule_fixers(str(rule.get("id") or ""))
    for ent in out:
        if ent["tool"] == "교정기" and not fixers:
            ent["pending"] = PENDING
    out += [{"fixer": fid} for fid in fixers]
    return out


# 교정기 등록(모듈 끝 — 위 틀을 쓰므로). 실행 차례: 사람이 쓴 대장 → 용어 → 약어 원어 → 도표 호출
from techdoc_core.qc.fixers import abbr_origin, figure_call, ledger, terms  # noqa: E402, F401

ORDER = ("FX-ledger", "FX-terms", "FX-abbr_origin", "FX-figure_call")
_ordered = [(fid, FIXERS[fid]) for fid in (*ORDER, *(f for f in FIXERS if f not in ORDER))]
FIXERS.clear()
FIXERS.update(_ordered)
