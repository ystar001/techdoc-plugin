"""규칙 층 로더 — 본체 → 문서 종류 → 분야 → 시리즈 → 프로젝트 (v1.12-k4, 설계 D.1·D.4·E).

층마다 읽는 것(층 폴더 = `qc.config.layer_dirs`가 주는 폴더):
- **새 꼴** `rules/*.yaml` — 머리 `schema: techdoc-rule/2`(+ `owner`·`changes`) 아래 `rules:` 목록.
  등급 I(참고)는 `rules/guidance.yaml`에만 둔다(B.1).
- **옛 꼴** `rules.yaml`(RuleSpec, `bundles.loader.load_rule_specs`)·`principles.yaml`(P0,
  `techdoc_core.principles.merge_layers`) — 그대로 읽고 「옛 꼴」 경고를 단다. 옛 꼴의 등급은 만들지 않는다
  (집행 수준에서 등급을 옮기지 않는다 — D.6, 이전은 k5). P0 id의 등급은 그 id를 alias로 가진 새 규칙
  기록에서 받는다(k6 부록 1, `rules.charter.p0_levels`) — 대응이 없으면 M0.
- `tokens*.yaml`의 토큰 메타(`class`·`direction`·`rule`) — 읽고 꼴만 본다.
- `exceptions.yaml`(예외 기록), 산출물 폴더 `.techdoc/`의 오탐 판정·정정 대장 — `rules.exceptions`.

**덮기**(D.4): 아래 층은 더하기만 한다. 새 id는 층 머리글자(T-·D-·S-·X-). 위 층 규칙을 바꾸려면 같은 id를
`override: true` + `why`로 다시 적는다(바꾼 칸만). M0은 엄격하게 하는 것(문턱 올리기·검사 더하기·동작
올리기) 말고는 바꾸지 못한다(로더 오류). M1의 문턱·범위·동작 낮추기는 적용 중인 예외 기록(`exception: DV-…`)이
있어야 하고, 등급은 내리지 못한다. S는 `why`로 낮추고 기록(`notes` — qc 보고 「낮춘 것」)을 남긴다.

게이트 동작은 바꾸지 않는다 — 이 로더는 읽어서 돌려줄 뿐이다.
"""
from __future__ import annotations

import copy
import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import yaml
from pydantic import ValidationError

from techdoc_core.bundles.loader import (
    BundleError,
    is_stale_core_rules,
    load_rule_specs,
    stale_core_rules_message,
)
from techdoc_core.bundles.schema import RuleSpec
from techdoc_core.principles import PRINCIPLES_FILE, Principles, PrinciplesError, merge_layers
from techdoc_core.rules.charter import p0_levels
from techdoc_core.rules.exceptions import (
    CORRECTIONS_FILE,
    DISMISSALS_FILE,
    EXCEPTIONS_FILE,
    SIDE_DIR,
    RuleLoadError,
    SideRecords,
    read_corrections,
    read_dismissals,
    read_exceptions,
)
from techdoc_core.rules.schema import (
    ACTION_RANK,
    LAYER_ID_FAMILY,
    RULE_SCHEMA,
    Means,
    RuleRecord,
    TokenMeta,
    id_family,
)

__all__ = ["OverrideNote", "RuleLoadError", "RuleSet", "load_rule_set", "plugin_version"]

RULES_DIR = "rules"
GUIDANCE_FILE = "guidance.yaml"
LEGACY_RULES_FILE = "rules.yaml"
TOKENS_GLOB = "tokens*.yaml"
_FILE_KEYS = {"schema", "owner", "changes", "rules"}
_OVERRIDE_KEYS = {"id", "override", "why", "exception"}
# 덮기 허용 목록(D.4). 목록 밖 칸을 바꾸면 M0·M1은 로더 오류, S·MAY는 「낮춘 것」 기록이다.
# M0 — 엄격하게 하는 쪽만(D.4 표 「올리기 자유」). achieve는 더하기만(빼면 오류).
_M0_FREE = {"threshold", "check", "achieve"}
# 정보 칸 — 규범이 아니다(B.2 「statement만 규범이며 rationale·examples·주석은 규범이 아니다」,
# history는 변경 기록 W-303). 바꿔도 낮춤이 아니다.
_INFO_FIELDS = {"rationale", "examples", "history"}
# M1 — D.4 표의 행(threshold·scope·check.action, allowed_when은 범위 밖 정의라 scope와 같이 셈) +
# 정보 칸 + achieve 더하기. 낮추는 쪽은 적용 중인 예외 기록이 있어야 한다(「예외 적용」).
# lifecycle·applies·effective·enforcement(decided 포함)·level·statement 따위는 목록 밖 — 로더 오류.
_M1_FREE = {"threshold", "check", "scope", "exceptions", "achieve", *_INFO_FIELDS}


def plugin_version() -> str:
    """플러그인 판 — `.claude-plugin/plugin.json`의 version."""
    path = Path(__file__).resolve().parents[2] / ".claude-plugin" / "plugin.json"
    return str(json.loads(path.read_text(encoding="utf-8"))["version"])


@dataclass
class OverrideNote:
    """아래 층 덮기 기록 — qc 보고 「낮춘 것」·「예외 적용」·원장 입력(k12)."""

    rule_id: str
    layer: str
    kind: str        # 낮춘 것 | 예외 적용 | 엄격 | 등급 S↔MAY
    detail: str
    why: str
    exception: str | None = None


@dataclass
class RuleSet:
    records: dict[str, RuleRecord] = field(default_factory=dict)
    layer_of: dict[str, str] = field(default_factory=dict)
    legacy_rules: dict[str, RuleSpec] = field(default_factory=dict)
    legacy_principles: Principles | None = None
    tokens: dict[str, TokenMeta] = field(default_factory=dict)
    notes: list[OverrideNote] = field(default_factory=list)
    declared_status: dict[str, str] = field(default_factory=dict)
    side: SideRecords = field(default_factory=SideRecords)
    warnings: list[str] = field(default_factory=list)
    sources: list[Path] = field(default_factory=list)

    def levels(self) -> dict[str, str]:
        return {rid: r.level for rid, r in self.records.items()}


# ── 파일 읽기 ──

def read_rule_file(path: Path) -> list[dict]:
    """새 꼴 규칙 파일 → 행(dict) 목록. 머리 schema가 techdoc-rule/2가 아니면 오류."""
    try:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as e:
        raise RuleLoadError(f"{path}: YAML 오류 — {e}") from e
    if not isinstance(data, dict) or data.get("schema") != RULE_SCHEMA:
        raise RuleLoadError(f"{path}: 머리 schema는 {RULE_SCHEMA}여야 함")
    unknown = sorted(set(map(str, data)) - _FILE_KEYS)
    if unknown:
        raise RuleLoadError(f"{path}: 모르는 머리 키 {unknown} (받는 키: {sorted(_FILE_KEYS)})")
    rows = data.get("rules") or []
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        raise RuleLoadError(f"{path}: rules는 표(dict)의 목록이어야 함")
    owner = data.get("owner")
    return [({"owner": owner, **r} if owner and not r.get("override") and "owner" not in r else r)
            for r in rows]


def read_token_meta(path: Path) -> dict[str, TokenMeta]:
    """토큰 파일의 `class`·`direction`·`rule`만 읽는다(값 겹침은 `design.tokens`의 몫)."""
    try:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as e:
        raise RuleLoadError(f"{path}: YAML 오류 — {e}") from e
    rows = data.get("tokens") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        return {}
    out: dict[str, TokenMeta] = {}
    for i, row in enumerate(rows):
        if not isinstance(row, dict):
            raise RuleLoadError(f"{path}[{i}]: 토큰 항목은 표여야 함")
        try:
            meta = TokenMeta(**row)
        except ValidationError as e:
            raise RuleLoadError(f"{path}[{i}] {row.get('name', '?')}: 토큰 class·direction·rule — {e}") from e
        out[meta.name] = meta
    return out


# ── 덮기 판정(D.4) ──

def _scope_narrowed(upper: RuleRecord, merged: RuleRecord) -> list[str]:
    """좁아진 범위 칸 이름. 빈 목록 = 모두이므로, 빈 것에서 목록이 생기거나 항목이 빠지면 좁힘."""
    out = []
    for key in ("deliverables", "areas", "stages", "kinds"):
        old, new = getattr(upper.scope, key), getattr(merged.scope, key)
        if (not old and new) or (old and new and not set(old) <= set(new)):
            out.append(f"scope.{key}")
    old_aw = upper.exceptions.allowed_when if upper.exceptions else ""
    new_aw = merged.exceptions.allowed_when if merged.exceptions else ""
    if old_aw != new_aw:
        out.append("exceptions.allowed_when")  # 범위 밖을 넓히면 적용이 좁아진다(G-01 낮춤)
    return out


def _num(v) -> bool:
    return isinstance(v, int | float) and not isinstance(v, bool)


def _threshold_changes(upper: dict, merged: dict, directions: Mapping[str, str]) -> tuple[list, list]:
    """(낮춘 키, 올린 키). 방향을 모르는 바뀜은 낮춤으로 센다(보수적)."""
    lowered, raised = [], []
    for key, old in upper.items():
        if key not in merged:
            lowered.append(key)
            continue
        new = merged[key]
        if new == old:
            continue
        name = old[1:-1] if isinstance(old, str) and old.startswith("{") and old.endswith("}") else key
        d = directions.get(key) or directions.get(name)
        if _num(old) and _num(new) and d in ("higher_is_stricter", "lower_is_stricter"):
            stricter = new > old if d == "higher_is_stricter" else new < old
            (raised if stricter else lowered).append(key)
        else:
            lowered.append(key)
    raised += [k for k in merged if k not in upper]
    return lowered, raised


def _check_key(m: Means) -> tuple[str, str]:
    return (m.means, m.ref)


def _check_changes(upper: list[Means], merged: list[Means]) -> tuple[list, list]:
    """(내린 검사, 올린 검사) — (수단, ref)로 짝짓는다. 빠진 검사·약해진 동작·막음 검토 풀기는 내림."""
    new = {_check_key(m): m for m in merged}
    lowered, raised = [], []
    for m in upper:
        key = _check_key(m)
        n = new.get(key)
        label = f"{m.means}:{m.ref}"
        if n is None:
            lowered.append(f"{label} 뺌")
            continue
        old_r, new_r = ACTION_RANK.get(m.action or "", -1), ACTION_RANK.get(n.action or "", -1)
        if new_r < old_r:
            lowered.append(f"{label} {m.action}→{n.action or '없음'}")
        elif new_r > old_r:
            raised.append(f"{label} {m.action or '없음'}→{n.action}")
        if m.blocking and not n.blocking:
            lowered.append(f"{label} 막음 검토 풀기")
    old_keys = {_check_key(m) for m in upper}
    raised += [f"{m.means}:{m.ref} 더함" for m in merged if _check_key(m) not in old_keys]
    return lowered, raised


def _changed_fields(upper: RuleRecord, merged: RuleRecord) -> set[str]:
    a = upper.model_dump(exclude=_OVERRIDE_KEYS)
    b = merged.model_dump(exclude=_OVERRIDE_KEYS)
    return {k for k in a if a[k] != b[k]}


def _merge_row(upper: RuleRecord, row: dict) -> dict:
    """위 층 기록 위에 덮는 행을 겹친다 — 표는 키마다, 목록·값은 통째로."""
    base = upper.model_dump(exclude_none=True, exclude={"override", "why", "exception"})

    def deep(a: dict, b: Mapping) -> dict:
        out = copy.deepcopy(a)
        for k, v in b.items():
            out[k] = deep(out[k], v) if isinstance(v, Mapping) and isinstance(out.get(k), dict) \
                else copy.deepcopy(v)
        return out

    return deep(base, row)


@dataclass
class _Pending:
    rule_id: str
    layer: str
    exception: str | None
    what: list[str]


def _apply_override(rs: RuleSet, layer: str, row: dict, where: str, directions: Mapping[str, str],
                    pending: list[_Pending]) -> None:
    rid = row["id"]
    upper = rs.records.get(rid)
    if upper is None:
        hint = " (옛 꼴 규칙은 덮지 못한다 — k5 이전 뒤)" if rid in rs.legacy_rules else ""
        raise RuleLoadError(f"{where}: override할 위 층 규칙 {rid}가 없음{hint}")
    why = str(row.get("why") or "").strip()
    if not why:
        raise RuleLoadError(f"{where}: {rid} override에는 why(까닭)가 있어야 함")
    try:
        merged = RuleRecord(**_merge_row(upper, row))
    except (ValidationError, TypeError) as e:
        raise RuleLoadError(f"{where}: {rid} 덮은 결과가 기록 꼴이 아님 — {e}") from e
    lv = upper.level
    changed = _changed_fields(upper, merged)
    narrowed = _scope_narrowed(upper, merged)
    th_low, th_up = _threshold_changes(upper.threshold, merged.threshold, directions)
    ck_low, ck_up = _check_changes(upper.check, merged.check)
    lowered = [*narrowed, *(f"threshold.{k}" for k in th_low), *(f"check {c}" for c in ck_low)]
    raised = [*(f"threshold.{k}" for k in th_up), *(f"check {c}" for c in ck_up)]

    kept = [a.model_dump() for a in merged.achieve]
    dropped = [f"achieve {a.means}:{a.ref or a.stage} 뺌" for a in upper.achieve
               if a.model_dump() not in kept]
    if lv == "M0":
        bad = sorted(changed - _M0_FREE) + lowered + dropped
        if bad:
            raise RuleLoadError(f"{where}: {rid}은 M0 — 어떤 층도 바꾸거나 끄지 못한다"
                                f"(엄격하게 하는 것만 됨). 바꾼 것: {', '.join(bad)}")
    elif merged.level != lv:
        if lv == "M1":
            raise RuleLoadError(f"{where}: {rid} M1 등급 내리기·바꾸기 불가 — 벗어나려면 예외 기록(B.4)")
        if merged.level in ("M0", "I"):
            raise RuleLoadError(f"{where}: {rid}를 {merged.level}로 바꾸지 못한다(M0은 헌장, I는 guidance.yaml)")
        rs.notes.append(OverrideNote(rid, layer, "엄격" if merged.level == "M1" else "등급 S↔MAY",
                                     f"level {lv}→{merged.level}", why))
    outside = sorted(changed - _M1_FREE - {"level"})
    if lv == "M1":
        bad = outside + dropped
        if bad:
            raise RuleLoadError(f"{where}: {rid}은 M1 — 아래 층이 바꿀 수 없는 칸: {', '.join(bad)} "
                                "(바꿀 수 있는 것: 문턱·검사·범위·allowed_when·정보 칸, 낮추려면 예외 기록. "
                                "문구는 RC)")
        if lowered:
            pending.append(_Pending(rid, layer, row.get("exception"), lowered))
    elif lv in ("S", "MAY"):
        # M1로 올릴 때 새로 채워야 하는 칸(tests·review_by)은 낮춤이 아니다
        raising = {"tests", "review_by"} if merged.level == "M1" else set()
        lowered += [f"{k} 바꿈" for k in outside if k not in raising] + dropped
        if lowered:
            rs.notes.append(OverrideNote(rid, layer, "낮춘 것", ", ".join(lowered), why))
    if raised:
        rs.notes.append(OverrideNote(rid, layer, "엄격", ", ".join(raised), why))
    merged = merged.model_copy(update={"override": True, "why": why,
                                       "exception": row.get("exception")})
    rs.records[rid] = merged
    rs.layer_of[rid] = layer


def _add_new(rs: RuleSet, layer: str, row: dict, where: str, guidance: bool) -> None:
    rid = str(row.get("id", "?"))
    if rid in rs.records or rid in rs.legacy_rules:
        at = rs.layer_of.get(rid, "옛 꼴 rules.yaml")
        raise RuleLoadError(f"{where}: {rid}는 {at} 층에 이미 있음 — 바꾸려면 override: true + why"
                            "(한 규칙은 한 곳에만)")
    try:
        rec = RuleRecord(**row)
    except (ValidationError, TypeError) as e:
        raise RuleLoadError(f"{where}: {rid} 기록 꼴 — {e}") from e
    if rec.scope.layer != layer:
        raise RuleLoadError(f"{where}: {rid} scope.layer {rec.scope.layer} ≠ 읽은 층 {layer}")
    if layer != "core":
        if rec.level == "M0":
            raise RuleLoadError(f"{where}: {rid} — 아래 층은 M0을 만들지 못한다(M0은 본체 헌장뿐)")
        want = LAYER_ID_FAMILY[layer]
        if id_family(rid) != want:
            raise RuleLoadError(f"{where}: {layer} 층의 새 id는 층 머리글자 꼴이어야 함"
                                f"({want} — T-·D-·S-·X-): {rid}")
    if guidance != (rec.level == "I"):
        raise RuleLoadError(f"{where}: {rid} — 등급 I는 {GUIDANCE_FILE}에만, {GUIDANCE_FILE}에는 I만 둔다")
    if rec.enforcement.status is not None:
        rs.declared_status[rid] = rec.enforcement.status
        rs.warnings.append(f"{where}: {rid} 선언한 집행 상태 「{rec.enforcement.status}」는 믿지 않는다"
                           " — 계산값을 쓴다(B.3)")
    rs.records[rid] = rec
    rs.layer_of[rid] = layer


def _read_new_form(rs: RuleSet, layer: str, directory: Path, directions: Mapping[str, str],
                   pending: list[_Pending]) -> None:
    rdir = directory / RULES_DIR
    if not rdir.is_dir():
        return
    for path in sorted(rdir.glob("*.yaml")):
        rs.sources.append(path)
        guidance = path.name == GUIDANCE_FILE
        for i, row in enumerate(read_rule_file(path)):
            where = f"{path}[{i}]"
            if row.get("override"):
                _apply_override(rs, layer, row, where, directions, pending)
            else:
                _add_new(rs, layer, row, where, guidance)


def load_rule_set(layers: list[tuple[str, Path | None]], *, output_dir: Path | None = None,
                  version: str | None = None, today: date | None = None, doc_final: bool = False,
                  token_directions: Mapping[str, str] | None = None) -> RuleSet:
    """[(층 이름, 폴더)] → RuleSet. 층 이름은 core·kind·domain·series·project.

    `version`은 예외 만료·경과 판정의 현재 판(없으면 플러그인 판). `output_dir`가 있으면 그 아래
    `.techdoc/`의 오탐 판정·정정 대장을 읽는다. `token_directions`는 토큰 파일에 없는 문턱 방향을 더한다.
    """
    version = version or plugin_version()
    today = today or date.today()
    rs = RuleSet()
    present = [(layer, Path(d)) for layer, d in layers if d is not None and Path(d).is_dir()]

    # 옛 꼴 — 읽고 경고(이전은 k5)
    try:
        rs.legacy_rules = load_rule_specs(present, new_form=False)
    except BundleError as e:
        raise RuleLoadError(str(e)) from e
    p0_layers = []
    for layer, d in present:
        if is_stale_core_rules(d):  # 제자리 갱신이 남긴 본체 옛 파일 — 읽지 않았다(v1.12 최종 리뷰)
            rs.warnings.append(stale_core_rules_message(d))
        elif (d / LEGACY_RULES_FILE).is_file():
            rs.warnings.append(f"옛 꼴 {d / LEGACY_RULES_FILE} — 규칙 기록 꼴 {RULE_SCHEMA}로 옮길 것(k5)")
            rs.sources.append(d / LEGACY_RULES_FILE)
        if (d / PRINCIPLES_FILE).is_file():
            p0_layers.append((layer, d / PRINCIPLES_FILE))
            rs.warnings.append(f"옛 꼴 {d / PRINCIPLES_FILE} — P0 id는 새 규칙의 alias로 대응했다(k6 부록 1). "
                               "P0 목록·층 덮기는 지시문 주입이 규칙 기록으로 옮겨 가는 k11까지 옛 꼴로 읽는다")
            rs.sources.append(d / PRINCIPLES_FILE)
    if p0_layers:
        try:
            rs.legacy_principles = merge_layers(p0_layers)
        except PrinciplesError as e:
            raise RuleLoadError(str(e)) from e

    # 토큰 메타 → 문턱 방향
    for _layer, d in present:
        for path in sorted(d.glob(TOKENS_GLOB)):
            rs.tokens.update(read_token_meta(path))
    directions = {name: t.direction for name, t in rs.tokens.items() if t.direction}
    directions.update({f"tok.{k}": v for k, v in list(directions.items())})
    directions.update(token_directions or {})

    # 새 꼴 — 층 순서대로
    pending: list[_Pending] = []
    for layer, d in present:
        _read_new_form(rs, layer, d, directions, pending)

    # 곁 파일 — 예외(층마다)·오탐 판정·정정 대장(산출물)
    levels = rs.levels()
    # 옛 꼴 P0 id(principles.yaml)는 k6에서 새 규칙의 alias가 됐다(부록 1). 예외·오탐 판정이 P0 id를 가리키면
    # 그 alias를 가진 기록 가운데 가장 엄한 등급으로 판정한다(P0-01 → K-01 M0 · P0-11 → QF-007 M1 등).
    # 대응 기록이 없는 P0(아래 층이 더한 P0-K01 따위, 또는 규칙 폴더 없는 층)은 k4대로 가장 엄한 M0으로 본다.
    for p0, lv in p0_levels(rs.records.values()).items():
        levels.setdefault(p0, lv)
    if rs.legacy_principles is not None:
        for item in rs.legacy_principles.items:
            levels.setdefault(item.id, "M0")
    for _layer, d in present:
        entries, warns = read_exceptions(d / EXCEPTIONS_FILE, levels, version=version, today=today,
                                         doc_final=doc_final)
        rs.side.exceptions += entries
        rs.warnings += warns
    if output_dir is not None:
        side = Path(output_dir) / SIDE_DIR
        rs.side.dismissals, warns = read_dismissals(side / DISMISSALS_FILE, levels)
        rs.warnings += warns
        rs.side.corrections = read_corrections(side / CORRECTIONS_FILE)

    # M1 낮춤 — 적용 중인 예외 기록이 있어야 한다(D.4 「예외 기록과 같은 절차」)
    for p in pending:
        entry = rs.side.find_exception(p.exception) if p.exception else None
        if entry is None or entry.state != "적용" or entry.record.rule != p.rule_id:
            why = ("예외 id가 없음" if not p.exception else
                   f"{p.exception}이 없거나 적용 중이 아님" if entry is None or entry.state != "적용"
                   else f"{p.exception}의 대상이 {entry.record.rule}")
            raise RuleLoadError(f"{p.layer} 층 M1 규칙 {p.rule_id} 낮춤({', '.join(p.what)}) — "
                                f"적용 중인 예외 기록(사용자 승인·만료)이 필요: {why}")
        rs.notes.append(OverrideNote(p.rule_id, p.layer, "예외 적용", ", ".join(p.what),
                                     rs.records[p.rule_id].why, p.exception))
    return rs
