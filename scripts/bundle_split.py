"""규칙 대장 → 층별 묶음 (v1.11-a, 설계 D2). LLM 호출 0회.

시리즈 규칙 대장(rules.yaml, 평면 리스트)을 layer로 나눠 core·kind·domain·series 묶음을 만들고,
규칙↔게이트 연결을 점검한 보고서를 낸다.
- 정본 연결은 규칙 쪽 `enforce[].gate` 하나다(게이트 쪽 rule_ref는 옛 번호라 쓰지 않음).
- `status: 대체됨` 규칙은 묶음에서 빼고 목록으로만 남긴다.
- 본체 규칙 본문에 분야 낱말이 남았는지 찾는다(본체는 분야를 가정하지 않는다 — E12).
- 본체 규칙 가운데 수치·관례가 든 것(숫자+단위·개수 범위·특정 표식)을 목록으로 낸다(E18 9).
- 판정 매핑(`--public-map`)을 주면 본체 규칙을 판정대로 아래 층으로 옮기고(비공개 묶음), 공개판 판정
  보고를 낸다(E15).

산출 위치는 호출자가 정한다. 묶음(`--out`)은 private 쪽이다.

**본체 공개판 생성(`--public-out`)은 거부한다**(v1.12-k5, 설계 A.3·A.4, 결정 E28). 본체 규칙의 정본은
플러그인 `bundles/core/rules/<영역>.yaml`(손 정본, 규칙 기록 꼴 techdoc-rule/2)이고, 시리즈 대장에서 다시
만들면 손으로 고친 정본이 되돌아간다(`ea7ef16`, 원장 VL-0001). 시리즈 결정이 본체 규칙을 바꿔야 하면
규칙 변경 제안(RC, 설계 H.6)을 연다.

사용법:
    python -m scripts.bundle_split <rules.yaml> --gates <gates.yaml> --out <dir> \
        [--domain-words <txt> ...] [--public-map <map.yaml> --design-map <map.yaml>]
    python -m scripts.bundle_split <rules.yaml> --out <dir> --public-map <map.yaml> --fill-hashes
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import re
import sys
from pathlib import Path

import yaml

from techdoc_core.bundles.review import public_review_entries, review_entries
from techdoc_core.qc.fixers import public_tool_entries, rule_fixers, tool_kind

LAYER_KEY = {"본체": "core", "문서종류": "kind", "분야": "domain", "시리즈": "series"}
SUPERSEDED = "대체됨"
_RANGE = re.compile(r"^([A-Z]+)(\d+)~[A-Z]*(\d+)$")


def _live(rules: list[dict]) -> list[dict]:
    return [r for r in rules if r.get("status") != SUPERSEDED]


def split_rules(rules: list[dict]) -> dict[str, list]:
    out: dict[str, list] = {k: [] for k in LAYER_KEY.values()}
    out["superseded"] = sorted(r["id"] for r in rules if r.get("status") == SUPERSEDED)
    for r in _live(rules):
        key = LAYER_KEY.get(r.get("layer", ""))
        if key:
            out[key].append(r)
    return out


def _expand(gate: str) -> list[str]:
    m = _RANGE.match(gate.strip())
    if not m:
        return [gate.strip()]
    prefix, a, b = m.group(1), int(m.group(2)), int(m.group(3))
    return [f"{prefix}{i}" for i in range(a, b + 1)]


def gate_rule_index(rules: list[dict]) -> dict[str, list[str]]:
    """게이트 id → 그 게이트로 집행되는 규칙 id 목록(대체된 규칙 제외)."""
    idx: dict[str, list[str]] = {}
    for r in _live(rules):
        for e in r.get("enforce") or []:
            if isinstance(e, dict) and e.get("gate"):
                for g in _expand(str(e["gate"])):
                    idx.setdefault(g, [])
                    if r["id"] not in idx[g]:
                        idx[g].append(r["id"])
    return idx


def split_report(rules: list[dict], gate_ids: set[str]) -> dict:
    live = _live(rules)
    idx = gate_rule_index(rules)
    parts = split_rules(rules)
    blocking_wo_gate = sorted(
        r["id"] for r in live
        if any(isinstance(e, dict) and e.get("level") == "막음" for e in r.get("enforce") or [])
        and not any(isinstance(e, dict) and e.get("gate") for e in r.get("enforce") or []))
    return {
        "unreferenced_gates": sorted(g for g in gate_ids if g not in idx),
        "unknown_gates_in_rules": sorted(g for g in idx if gate_ids and g not in gate_ids),
        "blocking_rules_without_gate": blocking_wo_gate,
        "no_enforce": sorted(r["id"] for r in live if not r.get("enforce")),
        "counts": {k: len(v) for k, v in parts.items()},
    }


def _word_found(word: str, text: str) -> bool:
    """낱말이 글에 있나 — `re:` 접두는 정규식(「재배」는 잡되 「재배치」는 빼는 식)."""
    if word.startswith("re:"):
        return re.search(word[3:], text) is not None
    return word in text


def domain_word_hits(rules: list[dict], words: list[str]) -> list[tuple[str, str]]:
    """본체 규칙의 제목·본문에 든 분야 낱말 (id, 낱말). 낱말 앞에 `re:`를 붙이면 정규식."""
    hits: list[tuple[str, str]] = []
    for r in _live(rules):
        if r.get("layer") != "본체":
            continue
        text = f"{r.get('title', '')}\n{r.get('rule', '')}"
        hits += [(r["id"], w) for w in words if w and _word_found(w, text)]
    return hits


# 「수치·관례가 든 본체 규칙」 표식 (E18 9). 규칙 id·게이트 id·단계 이름(Q4-026·V71·S2·R²) 속
# 숫자는 앞 글자 검사로 뺀다. 표식이 든 규칙은 본체인지 문서 종류·분야·시리즈 관례인지 사람이 가른다.
_NUM = r"(?<![A-Za-z\d.\-_²])\d+(?:[.,]\d+)?"
CONVENTION_PATTERNS: dict[str, re.Pattern] = {
    # 숫자 + 단위 — 「36자」「3개」「2쪽」「10%」 (자료·분석·장점처럼 낱말 머리인 경우는 뺀다)
    "num_unit": re.compile(
        _NUM + r"\s*(?:글자|자(?![료리동체연])|줄|쪽|개(?![념발선요])|장(?![점기])|건(?![강물])|"
        r"문장|문단|단어|칸|행(?![정동])|열(?![람])|가지|단계|번째|회(?![의사])|번(?![역호])|배(?![포경치])|"
        r"초(?![안기과])|분(?![석야류량포리])|시간|개월|년|주(?![의제석요])|일(?![반관부치])|"
        r"편(?![집지])|권(?![한장리])|%|\N{FULLWIDTH PERCENT SIGN}|px|pt|mm|cm|dpi|KB|MB)"),
    # 고유어 수 + 단위 — 「일곱 가지」「두 벌」「세 줄」 (「한 ~」은 너무 흔해 뺀다)
    "num_word": re.compile(
        r"(?<![가-힣])(?:두|세|네|다섯|여섯|일곱|여덟|아홉|열)\s?"
        r"(?:가지|개|줄|문장|문단|단계|쪽|칸|번|벌|장|갈래|단|층)"
        r"(?:(?![가-힣])|(?=[은는이가을를의에로와과도만씩]))"),
    # 개수 범위·한계 — 「3~5」「40자 이하」「120 안팎」
    "range": re.compile(
        _NUM + r"\s*[~\N{TILDE OPERATOR}]\s*\d+|" + _NUM +
        r"\s*[가-힣%]{0,2}\s*(?:이상|이하|안팎|미만|초과|내외|남짓|넘지|넘게|까지)"),
    # 특정 표식 — 시리즈 설계 토큰(tok.*)·파일·스크립트 이름·고정 기호
    "marker": re.compile(
        r"\btok\.[A-Za-z_][\w.]*|[\w-]+\.(?:py|ya?ml|json|md|css|js)\b|[※★☆■□▶◆●○◎①-⑳]"),
}


def convention_hits(rules: list[dict]) -> list[dict]:
    """본체 규칙의 제목·본문에서 수치·관례 표식을 찾는다 → [{"id", "kinds", "matches"}].

    kinds는 CONVENTION_PATTERNS 키(num_unit·num_word·range·marker) 가운데 걸린 것,
    matches는 걸린 글자 그대로(중복 제거, 나온 순서). 판정은 하지 않는다 — 목록만 낸다.
    """
    out: list[dict] = []
    for r in _live(rules):
        if r.get("layer") != "본체":
            continue
        texts = (str(r.get("title", "")), str(r.get("rule", "")))  # 제목·본문을 잇지 않는다(줄 넘어 걸림 방지)
        kinds: list[str] = []
        matches: list[str] = []
        for kind, pat in CONVENTION_PATTERNS.items():
            found = [m.group(0).strip() for t in texts for m in pat.finditer(t)]
            if found:
                kinds.append(kind)
                matches += [f for f in found if f not in matches]
        if kinds:
            out.append({"id": r["id"], "kinds": kinds, "matches": matches})
    return out


# ── 본체 규칙 공개판 (v1.11-c, E15·E18 9) ────────────────────────────────────────
# 판정 매핑(비공개, `<판정 매핑>.yaml` — `--public-map`)을 대장 본체 규칙에 적용해
# 공개판 판정을 점검하고 아래 층으로 옮길 행을 가른다. 대장 원문은 바꾸지 않는다. 공개판 파일을 쓰던 길
# (`--public-out` → 옛 `bundles/core/rules.yaml`)은 v1.12-k5에서 닫았다 — `core_public_map.yaml`은 이전 때
# 한 번 읽혀 정본 문구가 되었고 그 뒤로는 읽기 전용 기록이다(설계 A.3).
#   keep    — 그대로 공개(수치가 예시·토큰 참조·외부 표준 이름일 뿐인 경우)
#   reword  — 플러그인 판 문구로 공개(`rule`, 필요하면 `title`·`enforce`) — 분야 낱말·시리즈 흔적만 걷음
#   kind / domain / series — 아래 층으로 옮김(공개하지 않음, private 묶음에 붙음)
MAP_SCHEMA = "techdoc-core-public-map/1"
# 본체 공개판 생성 거부(v1.12-k5, 설계 A.3·A.4) — 정본 방향 전환(원장 VL-0001 시정 조치)
PUBLIC_OUT_REFUSED = (
    "--public-out 거부: 본체 규칙의 정본은 플러그인 bundles/core/rules/<영역>.yaml(손 정본, "
    "techdoc-rule/2)이다. 시리즈 대장에서 다시 만들면 손으로 고친 정본이 되돌아간다(VL-0001). "
    "본체 규칙을 바꾸려면 규칙 변경 제안(RC, 설계 H.6)을 연다.")
MOVE_LAYER = {"kind": "문서종류", "domain": "분야", "series": "시리즈"}
ACTIONS = {"keep", "reword", *MOVE_LAYER}
# 공개판에 싣는 필드 — 별칭·출처·결정자·메모·예외·관계(옛 번호)는 시리즈 대장 내부 기록이라 뺀다
PUBLIC_FIELDS = ("id", "title", "rule", "core", "area", "layer", "status", "enforce")


class PublicMapError(ValueError):
    """공개 매핑이 대장과 맞지 않음(판정 누락·원문 바뀜·모르는 id·모르는 action)."""


def wording_hash(rule: dict) -> str:
    """원문 지문 — 제목·본문 sha256 앞 16자. 대장 원문이 바뀌면 판정을 다시 해야 한다."""
    text = f"{rule.get('title', '')}\n{rule.get('rule', '')}"
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def public_rule(rule: dict) -> dict:
    """대장 행 → 공개 행. status 괄호 메모를 떼고, enforce는 게이트 연결({gate, level}),
    사람 검토 연결({review, level, perspective} — 관점마다 하나, v1.12-f8 F104 ③),
    도구 집행 종류({tool: 교정기·검사기·생성기, level[, pending]})와 본체 교정기 연결({fixer})
    (v1.12-f2-2 F104 ④)만 남긴다. 세부 도구·검토자 이름은 비공개 대장에 남는다."""
    out = {k: rule[k] for k in PUBLIC_FIELDS if k in rule}
    out["status"] = str(rule.get("status", "")).split("(")[0].strip()
    out["enforce"] = [{"gate": e["gate"], "level": e.get("level", "")}
                      for e in rule.get("enforce") or [] if isinstance(e, dict) and e.get("gate")]
    out["enforce"] += public_review_entries(rule)
    out["enforce"] += public_tool_entries(rule)
    return out


def tool_rule_index(rules: list[dict]) -> list[dict]:
    """도구 집행 규칙 전부(층 무관) — 규칙 id·층·도구·종류·수준·본체 교정기 (F104 ④, private 보고)."""
    return [{"id": r["id"], "layer": r.get("layer", ""), "tool": str(e["tool"]),
             "kind": tool_kind(str(e["tool"])), "level": e.get("level", ""),
             "fixers": rule_fixers(r["id"])}
            for r in _live(rules) for e in r.get("enforce") or []
            if isinstance(e, dict) and e.get("tool")]


def read_public_map(path: Path) -> dict:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if data.get("schema") != MAP_SCHEMA:
        raise PublicMapError(f"{path}: schema는 {MAP_SCHEMA!r}여야 함")
    return data


def fill_map_hashes(mapping: dict, rules: list[dict]) -> int:
    """hash가 빈 매핑 항목에 지금 원문 지문을 채운다 → 채운 수. 이미 있는 hash는 건드리지 않는다."""
    by_id = {r["id"]: r for r in rules}
    n = 0
    for rid, entry in (mapping.get("rules") or {}).items():
        if rid in by_id and not entry.get("hash"):
            entry["hash"] = wording_hash(by_id[rid])
            n += 1
    return n


def _valid_enforce(v) -> bool:
    return isinstance(v, list) and all(isinstance(x, dict) and x.get("gate") for x in v)


def apply_public_map(core: list[dict], mapping: dict, must_judge: set[str]) -> dict:
    """본체 규칙 + 판정 매핑 → {"public", "moved": {kind·domain·series: [행]}, "reworded", "kept"}.

    must_judge(수치·관례 표식·분야 낱말이 걸린 id)는 모두 판정이 있어야 한다. 매핑의 hash가
    지금 원문과 다르면 판정이 낡은 것이라 멈춘다. 옮긴 행은 layer를 바꾸고 `moved_from: 본체`를 단다.
    """
    entries = mapping.get("rules") or {}
    by_id = {r["id"]: r for r in core}
    errors: list[str] = []
    errors += [f"{rid}: 판정 없음" for rid in sorted(must_judge - set(entries)) if rid in by_id]
    errors += [f"{rid}: 본체 규칙에 없음" for rid in sorted(set(entries) - set(by_id))]
    for rid, e in sorted(entries.items()):
        if rid not in by_id:
            continue
        if e.get("action") not in ACTIONS:
            errors.append(f"{rid}: 모르는 action {e.get('action')!r}")
        elif e.get("hash") != wording_hash(by_id[rid]):
            errors.append(f"{rid}: 원문이 바뀜(hash {e.get('hash')} ≠ {wording_hash(by_id[rid])})"
                          " — 다시 판정")
        elif e["action"] == "reword" and not e.get("rule"):
            errors.append(f"{rid}: reword에는 rule(플러그인 판 문구)이 필요")
        elif "enforce" in e and not _valid_enforce(e["enforce"]):
            errors.append(f"{rid}: enforce는 {{gate, level}} 목록(빈 목록이면 게이트 연결을 걷음)")
        elif not e.get("reason"):
            errors.append(f"{rid}: reason 없음")
    if errors:
        raise PublicMapError("공개 매핑 오류:\n  " + "\n  ".join(errors))
    out: dict = {"public": [], "moved": {k: [] for k in MOVE_LAYER}, "reworded": [], "kept": []}
    for r in core:
        e = entries.get(r["id"]) or {"action": "keep"}
        act = e["action"]
        if act in MOVE_LAYER:
            moved = {**r, "layer": MOVE_LAYER[act], "moved_from": "본체", "move_reason": e["reason"]}
            if e.get("to"):
                moved["moved_kind"] = e["to"]
            out["moved"][act].append(moved)
            continue
        row = public_rule(r)
        if act == "reword":
            row["title"] = e.get("title") or row["title"]
            row["rule"] = e["rule"]
            if "enforce" in e:  # 플러그인 동작이 시리즈 게이트·수준과 다를 때(대장 원문은 그대로)
                row["enforce"] = ([{"gate": x["gate"], "level": x.get("level", "")}
                                   for x in e["enforce"]]
                                  + [x for x in row["enforce"] if "gate" not in x])  # 검토·도구 연결은 유지
            row["edition"] = "플러그인 판 문구"  # 시리즈 대장 원문과 다름 — 차이는 매핑 파일에
            out["reworded"].append(r["id"])
        elif r["id"] in entries:
            out["kept"].append(r["id"])
        out["public"].append(row)
    return out


def gate_rules_not_public(gates: list[dict], public_ids: set[str]) -> dict[str, list[str]]:
    """게이트 `rules:`에 있으나 공개 본체 규칙에 없는 id — 아래 층 규칙은 `lower_rules:`로 옮겨야 한다."""
    out: dict[str, list[str]] = {}
    for g in gates:
        bad = [rid for rid in g.get("rules") or [] if rid not in public_ids]
        if bad:
            out[str(g["id"])] = bad
    return out


# ── Q8·Q9 출력·디자인 규칙 층 재점검 (v1.12-a1, E18 7·8) ─────────────────────────────
# 출력(Q8)·디자인(Q9) 규칙을 값의 성격으로 넷으로 가르고 어느 층이 맞는지 제안한다. 판정은 낱말 표식으로
# 먼저 하고 사람이 `--design-map`(id → {class, why})으로 덮는다. 옮기는 일은 공개 매핑(`--public-map`)이 한다.
#   readability — 글자·줄 간격·여백·최소 글자·대비 값 → 본체 품질 규칙(근거 한 줄 필수)
#   identity    — 색·CI·편 색·로고 → 시리즈 층
#   kind_layout — 책 조판 관례(장 홀수 시작·간지·분권·반표제지) → 책 꼴 문서 종류(methodology)
#   function    — 전문 검색·경로·참고문헌·「이 페이지」·그림 실측 → 본체 기능
DESIGN_AREAS = ("Q8", "Q9")
DESIGN_PROPOSED = {"readability": "core", "identity": "series",
                   "kind_layout": "kind:methodology", "function": "core"}
_DESIGN_MARKERS: tuple[tuple[str, re.Pattern, str], ...] = (
    ("kind_layout", re.compile(r"홀수\s?쪽|간지|분권|반표제지|표제지|장 시작|절 끝 묶음"),
     "책 조판 관례 표식 — 책 꼴 문서에만 맞음"),
    ("identity", re.compile(r"편 색|시리즈 색|로고|CI|브랜드|정체성|기관 색"),
     "편·시리즈 정체성 표식 — 시리즈 층 값"),
    ("function", re.compile(r"전문 검색|검색 색인|이 페이지|경로|참고문헌|실측"),
     "기능 표식 — 렌더·검증 동작"),
    ("readability", re.compile(r"글자 크기|글자 단계|줄 간격|행간|여백|최소 글자|대비|글꼴|기울"),
     "가독성 값 표식 — 읽기 쉬움의 근거"),
)


def design_report(rules: list[dict], overrides: dict | None = None) -> list[dict]:
    """Q8·Q9 규칙(대체됨 제외) → [{rule_id, area, class, current_layer, proposed_layer, why}].

    overrides: id → {"class", "why"} — 사람이 정한 판정이 낱말 표식보다 앞선다.
    표식이 없으면 function(본체 유지)으로 두고 why에 그 사실을 적는다.
    """
    overrides = overrides or {}
    out: list[dict] = []
    for r in _live(rules):
        area = str(r.get("area") or str(r.get("id", ""))[:2])
        if area not in DESIGN_AREAS:
            continue
        text = f"{r.get('title', '')}\n{r.get('rule', '')}"
        ov =overrides.get(r["id"])
        if ov:
            cls, why = ov["class"], ov.get("why") or "사람 판정"
        else:
            cls, why = "function", "표식 없음 — 본체 기능으로 둠(사람이 확인)"
            for kind, pat, reason in _DESIGN_MARKERS:
                if pat.search(text):
                    cls, why = kind, reason
                    break
        if cls not in DESIGN_PROPOSED:
            raise ValueError(f"{r['id']}: 모르는 class {cls!r}")
        out.append({"rule_id": r["id"], "area": area, "class": cls,
                    "current_layer": r.get("layer", ""),
                    "proposed_layer": DESIGN_PROPOSED[cls], "why": why})
    return out


def annotate_design(public: list[dict], judgments: dict) -> list[dict]:
    """공개 Q8·Q9 규칙마다 사람 판정(`design_class`)과 근거 한 줄(`basis`)을 붙인다.

    판정이 없거나 근거가 비었거나 class가 readability·function이 아니면(정체성·책 조판은 공개 본체에
    남을 수 없다) PublicMapError. 표식이 없다는 이유로 조용히 본체에 남는 규칙을 막는다.
    """
    errors: list[str] = []
    out: list[dict] = []
    for r in public:
        area = str(r.get("area") or str(r.get("id", ""))[:2])
        if area not in DESIGN_AREAS:
            out.append(r)
            continue
        j = judgments.get(r["id"])
        if not j:
            errors.append(f"{r['id']}: 판정 없음(design_map)")
        elif j.get("class") not in ("readability", "function"):
            errors.append(f"{r['id']}: 공개 본체에는 readability·function만 — {j.get('class')!r}"
                          " (identity는 시리즈, kind_layout은 문서 종류로 옮길 것)")
        elif not str(j.get("why", "")).strip():
            errors.append(f"{r['id']}: 근거 한 줄(why) 없음")
        else:
            out.append({**r, "design_class": j["class"], "basis": str(j["why"]).strip()})
    if errors:
        raise PublicMapError("출력·디자인 규칙 판정 오류:\n  " + "\n  ".join(errors))
    return out


def _read_words(path: Path | None) -> list[str]:
    if not path or not path.is_file():
        return []
    return [ln.strip() for ln in path.read_text(encoding="utf-8").splitlines()
            if ln.strip() and not ln.lstrip().startswith("#")]


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        with contextlib.suppress(Exception):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="규칙 대장 → 층별 묶음")
    ap.add_argument("rules")
    ap.add_argument("--gates", help="게이트 정의 yaml(id 목록만 씀)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--domain-words", action="append", default=[],
                    help="분야 낱말 목록(여러 번 줄 수 있음, `re:` 접두는 정규식)")
    ap.add_argument("--public-map", help="본체 공개 판정 매핑 yaml(private)")
    ap.add_argument("--public-out", help="(거부 — v1.12-k5) 본체 공개판 생성은 하지 않는다. 정본은 "
                    "플러그인 bundles/core/rules/<영역>.yaml, 바꾸려면 규칙 변경 제안(RC)")
    ap.add_argument("--core-gates", help="플러그인 본체 gates.yaml — rules: id가 공개판에 있는지 대조")
    ap.add_argument("--design-report", action="store_true",
                    help="Q8·Q9 출력·디자인 규칙 층 점검 → <out>/design_rules_report.json")
    ap.add_argument("--design-map", help="Q8·Q9 사람 판정 yaml: rules: {id: {class, why}} — "
                    "--design-report의 덮어쓰기이자 --public-out의 공개 Q8·Q9 규칙 판정(필수)")
    ap.add_argument("--fill-hashes", action="store_true",
                    help="매핑에서 hash가 빈 항목을 지금 원문 지문으로 채워 저장하고 끝냄")
    args = ap.parse_args()
    if args.public_out:
        print(PUBLIC_OUT_REFUSED, file=sys.stderr)
        return 2

    rules = yaml.safe_load(Path(args.rules).read_text(encoding="utf-8")) or []
    gates: list[dict] = []
    if args.gates:
        gates = [g for g in yaml.safe_load(Path(args.gates).read_text(encoding="utf-8")) or []
                 if isinstance(g, dict)]
    gate_ids = {str(g["id"]) for g in gates}
    if args.fill_hashes:
        if not args.public_map:
            ap.error("--fill-hashes에는 --public-map이 필요")
        mp = Path(args.public_map)
        mapping = read_public_map(mp)
        n = fill_map_hashes(mapping, rules)
        mp.write_text(yaml.safe_dump(mapping, allow_unicode=True, sort_keys=False, width=1000),
                      encoding="utf-8")
        print(f"hash {n}건 채움 → {mp}")
        return 0
    out = Path(args.out)
    if args.design_report:
        ov = {}
        if args.design_map:
            ov = (yaml.safe_load(Path(args.design_map).read_text(encoding="utf-8")) or {}
                  ).get("rules") or {}
        rows = design_report(rules, ov)
        out.mkdir(parents=True, exist_ok=True)
        (out / "design_rules_report.json").write_text(
            json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
        moves = [r for r in rows if r["current_layer"] == "본체" and r["proposed_layer"] != "core"]
        print(f"OK: Q8·Q9 {len(rows)}건 — 본체에서 옮길 것 {len(moves)}건 → {out}")
        return 0
    parts = split_rules(rules)
    words: list[str] = []
    for w in args.domain_words:
        words += _read_words(Path(w))
    report = split_report(rules, gate_ids)
    report["domain_word_hits"] = [list(h) for h in domain_word_hits(rules, words)]
    report["convention_rules"] = convention_hits(rules)
    report["gate_rule_index"] = gate_rule_index(rules)
    report["tool_rules"] = tool_rule_index(rules)
    if args.public_map:
        must = {h[0] for h in report["domain_word_hits"]} | \
            {h["id"] for h in report["convention_rules"]}
        try:
            pub = apply_public_map(parts["core"], read_public_map(Path(args.public_map)), must)
        except PublicMapError as e:
            print(e, file=sys.stderr)
            return 1
        core_gates = [g for g in yaml.safe_load(Path(args.core_gates).read_text(
            encoding="utf-8")) or [] if isinstance(g, dict)] if args.core_gates else []
        moved_ids = {r["id"] for rows in pub["moved"].values() for r in rows}
        parts["core"] = [r for r in parts["core"] if r["id"] not in moved_ids]
        for key, rows in pub["moved"].items():
            parts[key] = parts[key] + rows
        report["public"] = {
            "public": len(pub["public"]), "reworded": pub["reworded"],
            "kept_after_review": pub["kept"],
            "moved": {k: [r["id"] for r in v] for k, v in pub["moved"].items()},
            "gate_rules_not_public": gate_rules_not_public(
                core_gates, {r["id"] for r in pub["public"]}),
            # 공개판에 관점 없이 빠진 사람 검토 연결(검토자 이름으로 가르지 못함 — 사용자 확인 등)
            "review_unclassified": sorted(
                f"{r['id']}: {e['review']}" for r in parts["core"]
                for e in review_entries(r) if not e["perspective"])}
        if args.design_map:
            # 판정 점검만 — 공개판은 만들지 않는다(v1.12-k5, PUBLIC_OUT_REFUSED)
            judgments = (yaml.safe_load(Path(args.design_map).read_text(encoding="utf-8"))
                         or {}).get("rules") or {}
            try:
                annotate_design(pub["public"], judgments)
            except PublicMapError as e:
                print(e, file=sys.stderr)
                return 1
    for key in LAYER_KEY.values():
        (out / key).mkdir(parents=True, exist_ok=True)
        (out / key / "rules.yaml").write_text(
            yaml.safe_dump(parts[key], allow_unicode=True, sort_keys=False), encoding="utf-8")
    (out / "split_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"OK: {out} — {report['counts']}")
    print(f"  규칙이 부르지 않는 게이트 {len(report['unreferenced_gates'])} · "
          f"막음인데 게이트 없는 규칙 {len(report['blocking_rules_without_gate'])} · "
          f"집행 없음 {len(report['no_enforce'])} · 본체 분야 낱말 {len(report['domain_word_hits'])} · "
          f"수치·관례 표식 {len(report['convention_rules'])}")
    if "public" in report:
        p = report["public"]
        print(f"  공개 본체 {p['public']} · 문구 바꿈 {len(p['reworded'])} · 옮김 "
              + " · ".join(f"{k} {len(v)}" for k, v in p["moved"].items())
              + f" · 게이트 rules 중 공개판 밖 {sum(map(len, p['gate_rules_not_public'].values()))}"
              + f" · 관점 미분류 검토 연결 {len(p['review_unclassified'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
