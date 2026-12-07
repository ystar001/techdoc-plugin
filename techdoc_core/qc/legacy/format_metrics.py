"""서식 게이트 — self_model 카드 본문 markdown 형식 품질 측정 (LLM 0회·결정론적).

verify_rewrite.py(openfieldtech) 게이트 로직 이식. 스키마 무지: 추출된 텍스트만 받는다.
전부 WARNING 기본, ``strict`` 시 "렌더가 깨지는 구조 결함 + REF 회귀"만 FAIL로 승격.
``markdown`` 모듈은 optional(미설치 시 render_nesting만 생략).

v1.11-c: `scripts/format_gate.py`에서 옮김 — qc 게이트 PLG-FG-*와 CLI 래퍼가 같이 쓴다.
"""

from __future__ import annotations

import re

REF_RE = re.compile(r"REF-\d{3,4}")
NUM_RE = re.compile(r"\d[\d,.]*")
INLINE_ROMAN = re.compile(r"\((i|ii|iii|iv|v|vi|vii|viii|ix|x)\)")
INLINE_ALPHA = re.compile(r"\([a-z]-\d\)")
TOP_PLAIN = re.compile(r"(?:^|[\s.])\([a-h]\)\s")
LIST_LINE = re.compile(r"^( *)([-*]|\d+\.)\s")
NONBULLET_INDENT = re.compile(r"^ {2,3}(?![-*] |\d+\. )\S", re.M)
REDUNDANT_SUMMARY = re.compile(r"종합하면|정리하면|종합적으로")

# F40 — 본문에 저장되면 안 되는 제어문자 (BEL·BS·VT·FF·CR). 탭(9)·개행(10)은 정상이라 제외.
CONTROL_CHARS = frozenset({7, 8, 11, 12, 13})

# F39 린트 — mermaid 블록 + 라벨 미인용 특수문자
MERMAID_BLOCK = re.compile(r"```mermaid\s*\n(.*?)```", re.S)
_MERMAID_SPECIAL = ("·", "(", ")")

# --strict 에서 FAIL로 승격되는 "렌더가 깨지는 구조 결함 + REF 회귀"
STRICT_FAIL_METRICS = {
    "inline_hierarchy",
    "top_plain_label",
    "nonbullet_indent",
    "flatten_risk_indent",
    "control_chars",
    "ref_loss",
    "inline_enumeration",
}


def analyze_lists(text: str) -> tuple[int, int]:
    """리스트 줄 들여쓰기 분석 → (4배수 중첩 수, 4배수 아님=평탄화 위험 수)."""
    indent4 = bad = 0
    for line in text.split("\n"):
        m = LIST_LINE.match(line)
        if not m:
            continue
        n = len(m.group(1))
        if n == 0:
            continue
        if n % 4 == 0:
            indent4 += 1
        else:
            bad += 1
    return indent4, bad


def count_nonbullet_indent(text: str) -> int:
    """불릿 아닌 2·3칸 들여쓰기 텍스트 줄 수 (설명을 리스트에 욱여넣은 흔적)."""
    return len(NONBULLET_INDENT.findall(text))


def count_inline_hierarchy(text: str) -> int:
    """인라인 계층번호 (i)(ii)/(a-1) 등장 수."""
    return len(INLINE_ROMAN.findall(text)) + len(INLINE_ALPHA.findall(text))


def count_top_plain(text: str) -> int:
    """상위 평문 분류 라벨 (a)(b)(c) 등장 수 (줄머리/마침표 뒤)."""
    return len(TOP_PLAIN.findall(text))


def count_redundant_summary(text: str) -> int:
    """중복 요약 단락 신호어(종합하면/정리하면/종합적으로) 등장 수."""
    return len(REDUNDANT_SUMMARY.findall(text))


def count_control_chars(text: str) -> int:
    """본문 내 제어문자(BEL·BS·VT·FF·CR) 수 (F40 — 수식/렌더 파손 신호). 탭·개행 제외."""
    return sum(1 for c in text if ord(c) in CONTROL_CHARS)


def count_mermaid_label_risk(text: str) -> int:
    """mermaid 라벨 미인용 특수문자·리터럴 ``\\n`` 위험 수 (F39 린트).

    subgraph 제목·엣지 라벨 ``|…|``·xychart 축 라벨에 인용(``"…"``) 없이 공백·``·``·괄호가
    들어가면 parse 실패 위험. 리터럴 ``\\n``(mermaid 미해석)도 계수.
    """
    risk = 0
    for block in MERMAID_BLOCK.findall(text):
        risk += block.count("\\n")  # 리터럴 백슬래시+n (줄바꿈은 <br/> 이어야)
        for line in block.split("\n"):
            s = line.strip()
            m = re.match(r"subgraph\s+(.+)$", s)
            if m:
                title = m.group(1)
                if '"' not in title and (
                    " " in title or any(ch in title for ch in _MERMAID_SPECIAL)
                ):
                    risk += 1
            for lbl in re.findall(r"\|([^|]*)\|", s):
                if '"' not in lbl and any(ch in lbl for ch in _MERMAID_SPECIAL):
                    risk += 1
            xm = re.search(r"x-axis\s*\[([^\]]*)\]", s)
            if xm:
                for tok in xm.group(1).split(","):
                    t = tok.strip()
                    if t and t[0].isdigit() and '"' not in t:
                        risk += 1
    return risk


def count_inline_enumeration(text: str) -> int:
    """인라인 병렬 열거 문단 수 (F41 — 첫째·둘째를 한 문단에 산문으로 나열, 불릿 아님)."""
    n = 0
    for para in text.split("\n\n"):
        if "첫째" in para and "둘째" in para and not para.lstrip().startswith("- "):
            n += 1
    return n


def count_visual_elements(text: str) -> int:
    """본문의 시각 요소 수 = markdown 표 + mermaid 다이어그램 + 이미지 (F50).

    웹북/render가 md에서 렌더하는 것과 동일 기준으로 본문 텍스트에서 계수한다.
    """
    tables = len(re.findall(r"(?m)^\s*\|.+\|\s*$\n\s*\|[\s:|-]+\|\s*$", text))
    mermaid = len(re.findall(r"```mermaid", text))
    images = len(re.findall(r"!\[[^\]]*\]\([^)]+\)", text))
    return tables + mermaid + images


def visual_field_count(card: dict) -> int:
    """카드 `diagrams[]`·`figures[]` 칸의 그림 수(검증 V-92) — 렌더가 카드 끝에 그림으로 싣는 항목.

    절 글(`sections`)에 없어도 독자에게는 그림이다. 그릴 것(`mermaid`·`path`·`src`·`chart`)이 있는 항목만 센다."""
    n = 0
    for field in ("diagrams", "figures"):
        items = card.get(field) if isinstance(card, dict) else None
        for it in items if isinstance(items, list) else []:
            if isinstance(it, dict) and any(isinstance(it.get(k), (str, dict, list)) and it.get(k)
                                            for k in ("mermaid", "path", "src", "chart")):
                n += 1
    return n


# 카드 틀(`prompts/*_card.md`)이 목록으로 쓰라고 정한 블록 — 장단점(장점·단점 각 3~5개)·근거·인용 목록.
# 이 블록의 목록은 틀대로 쓴 것이라 목록 비율 셈에서 뺀다(검증 V-77). 절 제목에 이 낱말이 들면 해당.
LIST_REQUIRED_BLOCKS = ("장단점", "근거·인용", "근거 목록", "인용 목록")


def list_required_keys(card: dict) -> frozenset[str]:
    """카드 `sections`에서 틀이 목록을 요구하는 블록의 절 키."""
    secs = card.get("sections") if isinstance(card, dict) else None
    if not isinstance(secs, dict):
        return frozenset()
    return frozenset(k for k, v in secs.items()
                     if isinstance(v, dict) and any(w in str(v.get("title") or "") for w in LIST_REQUIRED_BLOCKS))


def list_ratio_by_section(sections: dict[str, str], exempt: frozenset[str] = frozenset()) -> dict[str, int]:
    """섹션별 불릿 줄 비율이 50% 초과인 섹션만 {키: 퍼센트(정수)}. `exempt` 키(틀이 목록을 요구한 블록)는 뺀다."""
    out: dict[str, int] = {}
    for k, v in sections.items():
        if k in exempt:
            continue
        lines = [ln for ln in v.split("\n") if ln.strip()]
        bullets = [ln for ln in lines if re.match(r"^ *[-*] ", ln)]
        if lines and len(bullets) / len(lines) > 0.5:
            out[k] = len(bullets) * 100 // len(lines)
    return out


def refs(text: str) -> set[str]:
    """본문 내 REF-xxx 식별자 집합."""
    return set(REF_RE.findall(text))


def nums(text: str) -> set[str]:
    """숫자 토큰 집합(콤마·소수점 포함). REF 번호는 제외."""
    return set(NUM_RE.findall(REF_RE.sub("", text)))


def render_nesting(sections: dict[str, str]) -> dict[str, int] | None:
    """python-markdown(sane_lists)로 섹션별 중첩 <ul> 수. markdown 미설치 시 None."""
    try:
        import markdown
    except ImportError:
        return None
    out: dict[str, int] = {}
    for k, v in sections.items():
        # F37 — fenced_code 없으면 ``` 코드블록이 리터럴 <p> 로 파싱돼 중첩 계수를 오염시킨다.
        html = markdown.markdown(v, extensions=["sane_lists", "tables", "fenced_code"])
        out[k] = len(re.findall(r"<li>(?:(?!</li>).)*?<ul>", html, re.S))
    return out


def measure_format(
    sections: dict[str, str],
    baseline: dict[str, str] | None = None,
    strict: bool = False,
    tolerance: float = 0.15,
    list_exempt: frozenset[str] = frozenset(),
    extra_visuals: int = 0,
) -> dict:
    """서식 지표 측정 + issue 목록 생성. 전부 WARNING 기본, strict 시 구조 결함 FAIL.
    `list_exempt`: 목록 비율 셈에서 뺄 섹션 키(`list_required_keys` — 틀이 목록을 요구한 블록, V-77).
    `extra_visuals`: 절 글 밖 시각 요소 수 — 카드 `figures`·`diagrams` 칸(`visual_field_count`, 검증 V-92)."""
    alltext = "\n".join(sections.values())
    metrics: dict = {}
    issues: list[dict] = []

    def sev(metric: str) -> str:
        return "FAIL" if (strict and metric in STRICT_FAIL_METRICS) else "WARNING"

    def emit(metric: str, msg: str) -> None:
        issues.append({"severity": sev(metric), "metric": metric, "msg": msg})

    inline = count_inline_hierarchy(alltext)
    metrics["inline_hierarchy"] = inline
    if inline:
        emit("inline_hierarchy", f"인라인 계층번호 (i)(ii)/(a-1) {inline}건 — 중첩 md 리스트로")

    top = count_top_plain(alltext)
    metrics["top_plain_label"] = top
    if top:
        emit("top_plain_label", f"상위 평문 라벨 (a)(b)(c) {top}건 — 리스트/표로")

    nb = count_nonbullet_indent(alltext)
    metrics["nonbullet_indent"] = nb
    if nb:
        emit("nonbullet_indent", f"비-불릿 2·3칸 들여쓰기 텍스트 {nb}건 — 논문형 서술로")

    _indent4, bad = analyze_lists(alltext)
    metrics["flatten_risk_indent"] = bad
    if bad:
        emit("flatten_risk_indent", f"4배수 아닌 들여쓰기(평탄화 위험) {bad}건 — 2·3칸→4칸")

    ratio = list_ratio_by_section(sections, list_exempt)
    metrics["high_list_ratio"] = ratio
    if ratio:
        emit(
            "high_list_ratio",
            "리스트 비율 과다: " + ", ".join(f"{k}={v}%" for k, v in ratio.items())
            + " (설명형이면 서술로)",
        )

    redundant = count_redundant_summary(alltext)
    metrics["redundant_summary"] = redundant
    if redundant:
        emit(
            "redundant_summary",
            f"중복 요약 단락(종합하면/정리하면) {redundant}건 — 위 설명 반복이면 삭제",
        )

    cc = count_control_chars(alltext)
    metrics["control_chars"] = cc
    if cc:
        emit("control_chars", f"본문 제어문자(BEL·BS·VT·FF·CR) {cc}건 — 수식/렌더 파손, 정규화 필요")

    mermaid_risk = count_mermaid_label_risk(alltext)
    metrics["mermaid_label_risk"] = mermaid_risk
    if mermaid_risk:
        emit(
            "mermaid_label_risk",
            f"mermaid 라벨 미인용 특수문자/리터럴 \\n {mermaid_risk}건 — "
            'subgraph id["…"]·-->|"…"|·<br/>',
        )

    enum = count_inline_enumeration(alltext)
    metrics["inline_enumeration"] = enum
    if enum:
        emit("inline_enumeration", f"인라인 병렬 열거(첫째/둘째) {enum}문단 — 불릿 리스트로")

    # 시각화 밀도 (F50) — 긴 본문에 표·그림·mermaid가 희소하면 WARNING (4000자당 1개 권장)
    visuals = count_visual_elements(alltext) + extra_visuals  # 카드 그림 칸도 센다(검증 V-92)
    metrics["visual_density"] = visuals
    if len(alltext) >= 3000 and visuals * 4000 < len(alltext):
        emit(
            "visual_density",
            f"본문 {len(alltext)}자에 시각 요소(표·그림·mermaid) {visuals}건 — "
            "밀도 부족(4000자당 1개 권장), 가독성 위해 표·그림·차트 추가",
        )

    metrics["render_nesting"] = render_nesting(sections)

    # baseline 회귀 (미제공 시 None)
    metrics["ref_loss"] = None
    metrics["num_token_loss"] = None
    metrics["length_delta"] = None
    if baseline is not None:
        basetext = "\n".join(baseline.values())
        lost = refs(basetext) - refs(alltext)
        metrics["ref_loss"] = len(lost)
        if lost:
            emit("ref_loss", f"REF 손실 {len(lost)}: {sorted(lost)}")
        num_lost = nums(basetext) - nums(alltext)
        metrics["num_token_loss"] = len(num_lost)
        if num_lost:
            emit("num_token_loss", f"수치 토큰 {len(num_lost)}개 baseline에만 존재(확인)")
        bl, cl = len(basetext), len(alltext)
        if bl:
            delta = (cl - bl) / bl
            metrics["length_delta"] = round(delta, 3)
            if abs(delta) > tolerance:
                emit(
                    "length_delta",
                    f"분량 {bl}->{cl} ({delta * 100:+.1f}% > ±{tolerance * 100:.0f}%)",
                )

    return {"metrics": metrics, "issues": issues}
