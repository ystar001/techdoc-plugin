"""반복 실수 후보 집계 — `qc --recurring` (v1.12-f2-3, 요구 R1-3 · R1-1 「반복 실수 포함」).

qc_report.json 여럿(문서 여럿 · 같은 문서의 판 여럿 · 회차 여럿)을 읽어, 같은 규칙(게이트 id ·
`PLG-*`)의 지적이 되풀이되면 「반복 실수 후보」로 모은다. 후보 조건(둘 중 하나):

- 서로 다른 문서 `min_docs`(기본 3) 이상에서 지적, 또는
- 한 문서의 서로 다른 판·회차 `min_editions`(기본 2) 이상에서 지적.

값은 설정 `extra.recurring.{min_docs, min_editions}`. 문서 = 보고의 `doc`(없으면 `root`의 끝 이름),
판 = 보고의 `edition`(qc `--edition`으로 적음 — expert·general·summary 꼴). 판 이름이 없으면 보고 파일
하나를 한 회차로 센다(같은 문서를 다시 돌린 결과도 되풀이다). 같은 파일은 한 번만 센다.

이미 P0인 규칙(`principles.yaml` 항목의 `source`에 게이트 id·규칙 id가 있음)은 「이미 P0 — 그래도
되풀이됨」으로 따로 묶는다 — 지시문 주입이 듣지 않는 규칙이므로 게이트 수준 올림 후보다.

**보고만 한다**: `principles.yaml`을 쓰지 않는다. 사람이 보고를 확인하고 항목을 더한 뒤
`check_prompts --sync-p0`를 돌린다(`PROMOTION_STEPS`). 결정적: 입력 순서와 무관하게 정렬한 출력,
시각·난수 없음. LLM 호출 0회.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from techdoc_core.ordering import natural_key
from techdoc_core.principles import ID_RE, SOURCE_RE, Principles, load_principles

SCHEMA = "techdoc-recurring/1"
DEFAULT_MIN_DOCS = 3
DEFAULT_MIN_EDITIONS = 2
SAMPLE_MAX = 5  # 보고의 보기 자리 수(지적 원문은 각 qc_report.json에 그대로 있다)
REPORT_GLOB = "qc_report*.json"
# V94 꼴 묶음 게이트의 지적 글 머리 규칙 id(「TR-01 번역투 …」) — 세부 규칙별 건수
_SUB_RULE = re.compile(r"^([A-Z]{2,3}-\d{2,})\b")
_FINDING_REF = re.compile(r"\bF\d{2,3}\b")
_AREA_BY_CORE = {"쉬운 말": "style", "일관성": "style", "품질": "content"}

PROMOTION_STEPS = (
    "1. recurring_report.md 를 읽고 후보마다 보기 자리를 확인한다 — 오탐·의도된 예외면 승격하지 않는다. "
    "「분량 게이트」 묶음(게이트 명세 measure: size)은 승격하지 않는다 — 분량을 맞추라는 P0은 P0-02 와 부딪힌다.",
    "2. 승격할 항목을 bundles/core/principles.yaml(분야·시리즈·프로젝트 층이면 그 층의 principles.yaml)에 "
    "더한다 — 보고의 P0 초안을 고쳐 쓰고, source 에 qc 규칙 id 와 findings 번호를 단다"
    "(why 에 보고 파일 이름).",
    "3. python -m scripts.check_prompts --sync-p0 으로 지시문 P0 블록을 맞추고 "
    "python -m scripts.check_prompts 로 검사한다.",
    "4. 해당 findings 카드(자식 프로젝트 plugin_findings.md)에 승격 사실을 기록한다.",
    "※ 「이미 P0 — 그래도 되풀이됨」 항목은 지시문 주입이 듣지 않는 규칙이다 — 게이트 수준 올림"
    "(techdoc.project.yaml gates.level)이나 교정기를 검토한다.",
)


@dataclass
class RecurringReport:
    thresholds: dict
    inputs: list[str]
    candidates: list[dict] = field(default_factory=list)
    already_p0: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    size_rules: list[dict] = field(default_factory=list)  # 분량 게이트 — P0 승격 대상 아님

    def to_dict(self) -> dict:
        return {"schema": SCHEMA, "thresholds": self.thresholds, "inputs": self.inputs,
                "warnings": self.warnings, "candidates": self.candidates,
                "size_rules": self.size_rules, "already_p0": self.already_p0,
                "promotion_steps": list(PROMOTION_STEPS)}

    def to_markdown(self) -> str:
        t = self.thresholds
        lines = ["# 반복 실수 후보 (qc --recurring)", "",
                 f"- 입력 보고 {len(self.inputs)}개 · 후보 조건: 서로 다른 문서 {t['min_docs']}개 이상 "
                 f"또는 한 문서의 판·회차 {t['min_editions']}개 이상 ({t['from']})",
                 "- 이 보고는 제안만 한다 — principles.yaml 은 사람이 고친다.", ""]
        lines += [f"- [WARN] {w}" for w in self.warnings]
        for title, rows in (("반복 실수 후보 — P0 승격 검토", self.candidates),
                            ("분량 게이트 — P0 승격 대상 아님 (보존 문구만 참고)", self.size_rules),
                            ("이미 P0 — 그래도 되풀이됨 (게이트 수준 올림 후보)", self.already_p0)):
            lines += ["", f"## {title} ({len(rows)})", ""]
            if not rows:
                lines.append("(없음)")
                continue
            lines += ["| 규칙 | 검사 | 문서 | 판·회차 | 보고 | 건수 | P0 | 교정기 |",
                      "|---|---|---:|---:|---:|---:|---|---|"]
            for r in rows:
                lines.append(f"| {r['rule_id']} | {_cell(r['title'])} | {r['docs']} | {r['editions']} "
                             f"| {r['runs']} | {r['hits']} | {', '.join(r['p0_ids']) or '—'} "
                             f"| {', '.join(r['fixers']) or '—'} |")
            for r in rows:
                lines += ["", f"### {r['rule_id']} — {r['title']}", ""]
                if r["sub_rules"]:
                    lines.append("- 세부 규칙: " + " · ".join(f"{k} {v}건" for k, v in r["sub_rules"].items()))
                if r["p0_sub_rules"]:
                    lines.append("- 세부 규칙 P0: " + " · ".join(
                        f"{k} → {', '.join(v)}" for k, v in r["p0_sub_rules"].items()))
                if r["findings_refs"]:
                    lines.append("- findings: " + ", ".join(r["findings_refs"]))
                lines.append("- 보기 자리:")
                lines += [f"  - {s}" for s in r["sample_locs"]]
                if r["p0_draft"]:
                    head = ("- 보존 문구 초안(승격하지 않는다 — 고칠 때 이렇게 다룬다):" if r["size_rule"]
                            else "- P0 초안 — 자리표시 — 작성자가 따를 행동 문장으로 고쳐 쓴다:")
                    lines += [head, "", "```yaml", *_draft_yaml(r["p0_draft"]), "```"]
        lines += ["", "## 승격 절차 (사람)", "", *PROMOTION_STEPS, ""]
        return "\n".join(lines)


def _cell(s: str) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ")


def _q(s: str) -> str:
    return json.dumps(str(s), ensure_ascii=False)


def _draft_yaml(d: dict) -> list[str]:
    return [f"  - id: {d['id']}", f"    kind: {d['kind']}", f"    area: {d['area']}",
            f"    text: {_q(d['text'])}", f"    why: {_q(d['why'])}",
            f"    source: [{', '.join(d['source'])}]", f"    since: {_q(d['since'])}"]


def _root_parts(rep: dict, path: Path) -> list[str]:
    root = str(rep.get("root") or "")
    parts = [p for p in re.split(r"[\\/]", root) if p]
    return parts or [p for p in re.split(r"[\\/]", Path(path).parent.as_posix()) if p]


def _doc_names(rows: list[tuple[str, dict, Path]], warnings: list[str]) -> dict[str, str]:
    """보고 키 → 문서 이름. 적은 `doc`이 이긴다. 없으면 루트 끝 이름 — 서로 다른 루트가 끝 이름이
    같으면(…/output) 가를 수 있을 만큼 경로 끝 마디를 늘리고 경고한다(리뷰 M4)."""
    names: dict[str, str] = {}
    unnamed: dict[str, list[str]] = {}
    for key, rep, path in rows:
        if rep.get("doc"):
            names[key] = str(rep["doc"])
        else:
            unnamed[key] = _root_parts(rep, path)
    by_base: dict[str, set[tuple[str, ...]]] = defaultdict(set)
    for parts in unnamed.values():
        by_base[parts[-1]].add(tuple(parts))
    for key, parts in unnamed.items():
        roots = by_base[parts[-1]]
        n = 1
        while n < len(parts) and len({r[-n:] for r in roots}) < len(roots):
            n += 1
        names[key] = "/".join(parts[-n:])
    for base in sorted(b for b, r in by_base.items() if len(r) > 1):
        warnings.append(f"문서 이름 겹침: 루트 끝 이름 「{base}」가 서로 다른 루트 {len(by_base[base])}곳 — "
                        "경로 끝 마디를 늘려 가른다(qc --doc으로 이름을 적을 수 있다)")
    return names


def _results_hash(rep: dict) -> str:
    payload = json.dumps(rep.get("results"), ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _read(paths: list[Path], warnings: list[str]) -> list[tuple[str, dict, Path]]:
    """(정렬 키, 보고, 경로) — 같은 파일은 한 번, 읽지 못한 파일은 경고."""
    seen: dict[str, tuple[str, dict, Path]] = {}
    for p in paths:
        p = Path(p)
        key = p.resolve().as_posix()
        if key in seen:
            continue
        try:
            rep = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            warnings.append(f"{p.as_posix()}: 읽지 못함 — {type(e).__name__}")
            continue
        if not isinstance(rep, dict) or not isinstance(rep.get("results"), list):
            warnings.append(f"{p.as_posix()}: qc 보고(results)가 아님")
            continue
        seen[key] = (key, rep, p)
    return [seen[k] for k in sorted(seen)]


def _p0_index(principles: Principles) -> dict[str, list[str]]:
    """출처 id(게이트·규칙 id) → 그 출처를 단 P0 id 목록."""
    idx: dict[str, list[str]] = defaultdict(list)
    for it in principles.items:
        for s in it.source:
            idx[s].append(it.id)
    return idx


def _next_ids(principles: Principles, n: int) -> list[str]:
    nums = [int(m.group(2)) for it in principles.items
            if (m := ID_RE.fullmatch(it.id)) and not m.group(1)]
    start = max(nums, default=0) + 1
    return [f"P0-{i:02d}" for i in range(start, start + n)]


def core_size_gates() -> set[str]:
    """본체 게이트 명세에서 `measure: size`(분량 게이트) id."""
    from techdoc_core.bundles.loader import core_bundle_dir, load_gate_specs

    return {g for g, s in load_gate_specs([("core", core_bundle_dir())]).items() if s.measure == "size"}


def aggregate(reports: list[Path], *, min_docs: int = DEFAULT_MIN_DOCS,
              min_editions: int = DEFAULT_MIN_EDITIONS, principles: Principles | None = None,
              threshold_from: str = "기본값", size_gates: set[str] | None = None) -> RecurringReport:
    """qc_report.json 여럿 → 반복 실수 후보. principles가 없으면 본체 principles.yaml,
    size_gates(분량 게이트 id)가 없으면 본체 게이트 명세의 `measure: size`."""
    warnings: list[str] = []
    rows = _read(list(reports), warnings)
    if principles is None:
        principles = load_principles()
    if size_gates is None:
        size_gates = core_size_gates()
    p0_by_src = _p0_index(principles)
    p0_findings = {it.id: [s.removeprefix("findings ") for s in it.source if s.startswith("findings ")]
                   for it in principles.items}
    names = _doc_names(rows, warnings)
    # 같은 문서·같은 판·같은 결과의 보고는 한 번만 — 다른 파일이어도 건수가 겹치지 않게(리뷰 I1)
    seen: set[tuple[str, str, str]] = set()
    kept = []
    for key, rep, path in rows:
        ident = (names[key], str(rep.get("edition") or ""), _results_hash(rep))
        if ident in seen:
            warnings.append(f"{path.as_posix()}: 같은 문서·판·결과의 보고가 이미 있어 한 번만 셈")
            continue
        seen.add(ident)
        kept.append((key, rep, path))

    # 규칙 id → 모은 값
    acc: dict[str, dict] = {}
    for key, rep, _path in kept:
        doc = names[key]
        # 판 = 적은 판 이름만(qc --edition). 이름 없는 보고는 문서마다 한 판으로 접는다 — 같은 문서를
        # 다시 돌린 회차는 판이 아니다(보고 수 runs로만 보인다, 리뷰 I1)
        edition = str(rep.get("edition") or "")
        for r in rep["results"]:
            if not isinstance(r, dict) or r.get("verdict") != "fail":
                continue
            gid = str(r.get("gate") or "")
            if not gid:
                continue
            a = acc.setdefault(gid, {"title": "", "rules": set(), "core": set(), "levels": set(),
                                     "docs": defaultdict(set), "runs": set(), "hits": 0,
                                     "locs": [], "sub": Counter()})
            a["title"] = min(filter(None, (a["title"], str(r.get("title") or ""))), default="")
            a["rules"] |= {str(x) for x in r.get("rules") or []}
            a["core"] |= {str(x) for x in r.get("core") or []}
            if r.get("level"):
                a["levels"].add(str(r["level"]))
            a["docs"][doc].add(edition)
            a["runs"].add(key)
            items = [it for it in r.get("items") or [] if isinstance(it, dict)]
            a["hits"] += int(r.get("count") or len(items))
            if not items:  # 「있어야 할 대상이 없음」 꼴 — 자리 대신 까닭
                a["locs"].append((doc, edition, "(문서)", str(r.get("reason") or "")))
            for it in items:
                msg = str(it.get("msg") or "")
                a["locs"].append((doc, edition, str(it.get("loc") or ""), msg))
                if m := _SUB_RULE.match(msg):
                    a["sub"][m.group(1)] += 1

    picked: list[tuple[str, dict]] = []
    for gid in sorted(acc, key=natural_key):
        a = acc[gid]
        docs = len(a["docs"])
        editions = max(len(v) for v in a["docs"].values())
        if docs >= min_docs or editions >= min_editions:
            picked.append((gid, a))

    candidates, sized, already = [], [], []
    since = _latest_since(principles)
    for gid, a in picked:
        rules = sorted(a["rules"], key=natural_key)
        sub = dict(sorted(a["sub"].items(), key=lambda kv: natural_key(kv[0])))
        # P0 출처는 규칙 id 단위(리뷰 M5): 게이트·게이트 규칙을 단 P0이면 게이트 전체가 이미 P0.
        # 세부 규칙(TR-01)만 단 P0은 그 세부 규칙만 덮는다 — 덮이지 않은 세부 규칙이 남으면 후보
        gate_p0 = {p for s in (gid, *rules) for p in p0_by_src.get(s, [])}
        sub_p0 = {s: sorted(p0_by_src[s], key=natural_key) for s in sub if p0_by_src.get(s)}
        is_p0 = bool(gate_p0) or (bool(sub) and len(sub_p0) == len(sub))
        p0_ids = sorted(gate_p0 | {p for v in sub_p0.values() for p in v}, key=natural_key)
        refs = set(_FINDING_REF.findall(a["title"]))
        for p in p0_ids:
            refs |= set(p0_findings.get(p, []))
        refs_sorted = sorted(refs, key=natural_key)
        docs = len(a["docs"])
        editions = max(len(v) for v in a["docs"].values())
        is_size = gid in size_gates
        row = {"rule_id": gid, "title": a["title"], "rules": rules,
               "levels": sorted(a["levels"]), "docs": docs, "editions": editions,
               "runs": len(a["runs"]), "hits": a["hits"], "sub_rules": sub,
               "doc_names": sorted(a["docs"], key=natural_key),
               "sample_locs": _samples(a["locs"]), "size_rule": is_size, "already_p0": is_p0,
               "p0_ids": p0_ids, "p0_sub_rules": sub_p0,
               "findings_refs": refs_sorted, "fixers": _fixers(gid, rules)}
        uncovered = {k: v for k, v in sub.items() if k not in sub_p0}
        if is_size:
            row["p0_draft"] = _size_draft(gid, a, docs, editions, since)
            sized.append(row)
        elif is_p0:
            row["p0_draft"] = None
            already.append(row)
        else:
            row["p0_draft"] = _draft("", gid, a, rules, uncovered, refs_sorted, docs, editions, since)
            candidates.append(row)
    # 넓게 되풀이된 것부터(문서 수 → 판 수 → 건수), 같으면 규칙 id 순
    for group in (candidates, sized, already):
        group.sort(key=_order)
    # 초안 id는 본체 다음 번호부터 보고 순서대로(승격하지 않은 번호는 사람이 당겨 쓴다)
    drafted = candidates + sized
    for row, pid in zip(drafted, _next_ids(principles, len(drafted)), strict=True):
        row["p0_draft"]["id"] = pid
    thresholds = {"min_docs": min_docs, "min_editions": min_editions, "from": threshold_from}
    inputs = [k for k, _, _ in rows]
    return RecurringReport(thresholds, inputs, candidates, already, warnings, sized)


def _order(r: dict) -> tuple:
    return (-r["docs"], -r["editions"], -r["hits"], natural_key(r["rule_id"]))


def _samples(locs: list[tuple[str, str, str, str]]) -> list[str]:
    """보기 자리 ≤5 — 문서마다 돌아가며 하나씩(한 문서가 보기를 다 차지하지 않게), 정렬 순."""
    by_doc: dict[str, list] = defaultdict(list)
    for d, e, loc, msg in sorted(set(locs), key=lambda x: (natural_key(x[0]), x[1], natural_key(x[2]), x[3])):
        by_doc[d].append((e, loc, msg))
    out: list[str] = []
    queues = [by_doc[d] for d in sorted(by_doc, key=natural_key)]
    i = 0
    while len(out) < SAMPLE_MAX and any(i < len(q) for q in queues):
        for d, q in zip(sorted(by_doc, key=natural_key), queues, strict=True):
            if i < len(q) and len(out) < SAMPLE_MAX:
                _, loc, msg = q[i]
                out.append(f"{d} · {loc} — {msg}" if msg else f"{d} · {loc}")
        i += 1
    return out


def _fixers(gid: str, rules: list[str]) -> list[str]:
    from techdoc_core.qc.fixers import suggest_fixers

    sug = suggest_fixers({"results": [{"gate": gid, "rules": rules, "verdict": "fail"}]})
    return sorted({f for s in sug for f in s["fixers"]}, key=natural_key)


def _latest_since(principles: Principles) -> str:
    """P0 초안의 since — 지금 P0 목록의 가장 늦은 판(없으면 플러그인 판)."""
    def ver(s: str) -> tuple:
        return tuple(int(x) if x.isdigit() else 0 for x in str(s).split("."))

    vals = [it.since for it in principles.items if it.since]
    return max(vals, key=ver) if vals else ""


def _draft(pid: str, gid: str, a: dict, rules: list[str], sub: dict, refs: list[str],
           docs: int, editions: int, since: str = "") -> dict:
    """P0 초안 — principles.yaml 형식 검사(`_check_full`)를 통과하는 꼴. 문구는 사람이 고친다."""
    from techdoc_core import __version__

    core = sorted(a["core"])
    area = next((_AREA_BY_CORE[c] for c in core if c in _AREA_BY_CORE), "content")
    title = " ".join(a["title"].split()) or gid
    top = next(iter(sorted(sub.items(), key=lambda kv: (-kv[1], natural_key(kv[0])))), None)
    focus = f" (가장 잦은 세부 규칙 {top[0]})" if top else ""
    # 출처 꼴(SOURCE_RE)에 맞는 것만 — 게이트 id는 모두 맞는다(test_r1_3_every_gate_id_is_valid_p0_source)
    source = [s for s in dict.fromkeys([gid, *rules, *(top[:1] if top else ()),
                                        *(f"findings {r}" for r in refs)])
              if SOURCE_RE.fullmatch(s)]
    return {"id": pid, "kind": "must_not", "area": area,
            "text": f"「{title}」 지적을 되풀이하지 않는다{focus}.",
            "why": f"qc {gid}가 문서 {docs}개·한 문서 판 {editions}개에서 되풀이해 지적했다"
                   "(recurring_report).",
            "source": source, "since": since or __version__}


SIZE_TEXT = ("모자라면 근거·설명을 보강하고, 넘치면 별첨으로 옮기거나 시각화로 나눈다 — "
             "자르거나 메우지 않는다(P0-02)")


def _size_draft(gid: str, a: dict, docs: int, editions: int, since: str = "") -> dict:
    """분량 게이트 초안 — 승격 대상이 아니므로 보존 문구(P0-02)만 보여 준다."""
    from techdoc_core import __version__

    title = " ".join(a["title"].split()) or gid
    return {"id": "", "kind": "must", "area": "content",
            "text": f"분량 게이트 「{title}」 지적은 {SIZE_TEXT}.",
            "why": f"qc {gid}가 문서 {docs}개·한 문서 판 {editions}개에서 되풀이해 지적했다 — 분량을 맞추라는 "
                   "규칙은 품질 우선(결정 E18)과 부딪힌다(recurring_report).",
            "source": [gid, "결정 E18"], "since": since or __version__}


def write_report(report: RecurringReport, out_dir: Path, name: str = "recurring_report"
                 ) -> tuple[Path, Path]:
    """`<out_dir>/<name>.json` + 사람용 표 `<name>.md`."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    js = out_dir / f"{name}.json"
    md = out_dir / f"{name}.md"
    js.write_text(json.dumps(report.to_dict(), ensure_ascii=False, indent=2) + "\n",
                  encoding="utf-8", newline="\n")
    md.write_text(report.to_markdown(), encoding="utf-8", newline="\n")
    return js, md


def find_reports(root: Path) -> list[Path]:
    """root 아래 qc_report*.json — 정렬(rglob 순서에 기대지 않는다)."""
    return sorted(Path(root).rglob(REPORT_GLOB), key=lambda p: p.as_posix())


def thresholds_from_config(cfg) -> tuple[int, int, str]:
    rec = ((getattr(cfg, "extra", None) or {}).get("recurring") or {})
    md = rec.get("min_docs")
    me = rec.get("min_editions")
    src = "설정 extra.recurring" if (md is not None or me is not None) else "기본값"
    return (int(md) if md is not None else DEFAULT_MIN_DOCS,
            int(me) if me is not None else DEFAULT_MIN_EDITIONS, src)
