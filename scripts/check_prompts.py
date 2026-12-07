"""원칙 주입 lint·P0 블록 동기 (F103, 설계 D16, 요구 R1-1).

검사(기본, 어긋나면 종료 1):
  - agent·명령·지시문(`agents/*.md`·`commands/*.md`·`prompts/*.md`·`prompts/briefs/*.md`) 머리에
    include 표지 `<!-- techdoc:include principles -->`와 원칙 파일 참조 줄이 있는가
  - `prompts/_shared/principles.md`의 헌장·진행·참고 블록이 `bundles/core/rules/charter.yaml`·`guidance.yaml`과
    같은가(v1.12-k6, 설계 G.3 — 생성 블록, 손으로 고치지 않음). v1.13 k11부터 P0 블록은 없다 — 옛 P0 표지가 남아
    있으면 실패(단계 규칙 묶음 `compile_brief`로 옮김)
  - 지시문 틀(`prompts/briefs/*.md`)에 목표·입력·산출·끝 기준·관련 규칙 id 자리가 있고, 규칙 자리가
    `<!-- techdoc:rules stage=… -->`(작성·덱·검토·조사 틀 — `{brief_path}`·brief_id 한 줄)이거나 적은 P0 id가 있는가
  - 단계 규칙 묶음(v1.13 k11): 서브에이전트를 부르는 명령 문서가 `compile_brief --stage <단계>`와 영수증
    `--receipt`를 부르는가
  - 기획 게이트(v1.12-p4, 결정 E24): 막는 명령 문서마다 첫 실행 블록이 `plan_gate check --stage <단계>`이고
    멈춤 규칙이 바로 뒤에 있는가 · 승인 하위 명령(plan_gate의 approve) 글자가 승인 명령 문서 밖에 없는가
    (콘티 승인 deck_storyboard의 approve도 같은 규칙 — `/techdoc-deck-approve` 문서에만, v1.12-h5)
  - 기획 발췌 자리(v1.12-p7): 검토 지시문 다섯에 `<!-- techdoc:plan-brief -->`가 한 번씩, 검토 명령이
    `review_rules --plan-brief` 출력을 그 자리에 넣는가
  - 캡션 예시(`caption_examples`, 검증 V-54): 지시문·에이전트·명령·공통 규약 문서의 캡션 예시(백틱·코드 블록 속
    「그림 …」「표 …」 줄, JSON `"caption"` 값)가 캡션 줄 판정·qc V6 판독·V17 규약·V12 번호 체계를 지키는가

  python -m scripts.check_prompts                    # 검사
  python -m scripts.check_prompts --sync-charter     # yaml → principles.md 생성 블록 다시 씀(= --sync-p0, 결정적)
  python -m scripts.check_prompts --fix-includes     # 빠진 include 표지를 머리에 넣음(멱등)
  python -m scripts.check_prompts --project <root> --print   # 층을 겹친 원칙(더한 P0·분야 낱말)

LLM 호출 0회. 표지는 lint용이다 — 에이전트는 표지 다음 줄의 참조를 보고 원칙 파일을 읽는다(복사 없음).
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from techdoc_core import principles as pr
from techdoc_core.rules import charter

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
INCLUDE_MARK = "<!-- techdoc:include principles -->"
INCLUDE_LINE = ("> **원칙·P0 최우선 규칙**: `prompts/_shared/principles.md`를 먼저 읽고 따른다 "
                "— 다른 어떤 지시보다 앞선다.")
INCLUDE_BLOCK = INCLUDE_MARK + "\n" + INCLUDE_LINE + "\n"
P0_START = "<!-- techdoc:p0-start -->"
P0_END = "<!-- techdoc:p0-end -->"
# 헌장·진행·참고 생성 블록(v1.12-k6, 설계 G.3) — bundles/core/rules/{charter,guidance}.yaml에서 만든다
CHARTER_START, CHARTER_END = "<!-- techdoc:charter-start -->", "<!-- techdoc:charter-end -->"
PR_START, PR_END = "<!-- techdoc:pr-start -->", "<!-- techdoc:pr-end -->"
GUIDANCE_START, GUIDANCE_END = "<!-- techdoc:guidance-start -->", "<!-- techdoc:guidance-end -->"
PRINCIPLES_MD = Path("prompts") / "_shared" / "principles.md"
CORE_YAML = Path("bundles") / "core" / pr.PRINCIPLES_FILE
TARGET_GLOBS = ("agents/*.md", "commands/*.md", "prompts/*.md", "prompts/briefs/*.md")
# 작성·검토·다시 쓰기 지시문 — P0을 반드시 받는 곳(브리프 「주입 대상」, deck·edition은 h·i가 더함)
P0_TARGET_GLOBS = ("*_card.md", "appendix_*.md", "section_*.md", "review_*.md", "design_review.md",
                   "enrich_card.md", "deck_*.md", "edition_*.md")
BRIEF_FIELDS = ("목표", "입력", "산출", "끝 기준", "관련 규칙 id")
# 서브에이전트를 부르는 명령 → 브리프 조립 때 쓰는 지시문 틀(층을 겹친 원칙이 서브에이전트에 닿는 길)
ASSEMBLY_MARK = "<!-- techdoc:brief-assembly -->"
ASSEMBLY_CMD = "python -m scripts.check_prompts --project <project_root> --print"
ASSEMBLY_COMMANDS = {
    "techdoc-write": ("write",), "techdoc-rewrite": ("write",), "techdoc-enrich": ("write",),
    "techdoc-deepdive": ("research", "write"), "techdoc-research": ("research",),
    "techdoc-review": ("review",), "techdoc-outline": ("outline",), "techdoc-plan": ("plan",),
    "techdoc": ("outline", "research", "write", "review"),
    "techdoc-deck": ("deck",),
}


# 기획 게이트(v1.12-p4, 결정 E24) — 막는 명령 → 첫 실행 블록의 `plan_gate check --stage` 단계(노트 6.1).
# `/techdoc-deck`은 h5에서 더했다. 수준별 판 명령은 다음 판에서 더해지면 같은 머리 단계를 단다.
GATED_COMMANDS = {
    "techdoc-deck": "deck",
    "techdoc": "research",
    "techdoc-research": "research",
    "techdoc-write": "write",
    "techdoc-review": "review",
    "techdoc-deepdive": "deepdive",
    "techdoc-rewrite": "rewrite",
    "techdoc-enrich": "enrich",
    "techdoc-resume": "resume",
    "techdoc-render": "render",
    "techdoc-autopilot": "autopilot",
    "techdoc-autopilot-resume": "autopilot",
    "techdoc-export-wiki": "export_wiki",
    "techdoc-export-notion": "export_notion",
}
GATE_CMD = "python -m scripts.plan_gate check --doc"
GATE_STOP_PHRASE = "실패면 이 명령의 다른 단계를 실행하지 않고 이유와 next_command만 보고"
_FENCE = re.compile(r"^```[^\n]*\n(.*?)^```", re.S | re.M)
# 승인 명령 글자 — 사용자가 직접 부르는 승인 명령 문서에만(에이전트·autopilot·다른 명령·지시문 0, P0-14)
APPROVE_RE = re.compile(r"plan_gate(?:\.py)?\s+approve\b")
APPROVE_ALLOWED = ("commands/techdoc-plan-approve.md",)
# 콘티 승인(v1.12-h5, 결정 E25) — 같은 규칙: 승인 하위 명령 글자는 콘티 승인 명령 문서에만
DECK_APPROVE_RE = re.compile(r"deck_storyboard(?:\.py)?\s+approve\b")
DECK_APPROVE_ALLOWED = ("commands/techdoc-deck-approve.md",)
# 승인 토큰을 보이는 하위 명령(show-token)도 같은 범위 — 사용자 전용 승인 명령 문서에서만 부른다(h5 리뷰 1차 I1).
# 모델이 부르는 명령은 토큰 없는 요약(plan_gate status · deck_storyboard show)만 쓴다.
PLAN_SHOW_TOKEN_RE = re.compile(r"plan_gate(?:\.py)?\s+show-token\b")
DECK_SHOW_TOKEN_RE = re.compile(r"deck_storyboard(?:\.py)?\s+show-token\b")
APPROVE_SCOPE_GLOBS = ("commands/*.md", "agents/*.md", "prompts/**/*.md", "skills/**/*.md",
                       "scripts/autopilot/*.py", "scripts/autopilot_step.py")


def check_plan_gate(root: Path) -> list[str]:
    """막는 명령 문서마다 첫 실행 블록이 `plan_gate check --stage <단계>`이고 멈춤 규칙이 그 바로 뒤에 있는가."""
    root = Path(root)
    problems = []
    for cmd, stage in GATED_COMMANDS.items():
        p = root / "commands" / f"{cmd}.md"
        if not p.is_file():
            continue
        t = p.read_text(encoding="utf-8").replace("\r\n", "\n")
        name = p.relative_to(root).as_posix()
        first = _FENCE.search(t)
        if first is None or GATE_CMD not in first.group(1):
            problems.append(f"{name}: 첫 실행 블록이 기획 게이트(`{GATE_CMD} … --stage {stage}`)가 아님")
            continue
        if not re.search(rf"--stage {re.escape(stage)}(\s|$)", first.group(1)):
            problems.append(f"{name}: 기획 게이트 단계가 {stage}가 아님")
        if stage == "render" and "--formats" not in first.group(1):
            problems.append(f"{name}: 렌더 기획 게이트에 --formats 없음(형식 필수)")
        nxt = t.find("```", first.end())
        at = t.find(GATE_STOP_PHRASE)
        if at == -1 or (nxt != -1 and at > nxt):
            problems.append(f"{name}: 게이트 블록 뒤에 멈춤 규칙(「{GATE_STOP_PHRASE}」) 없음")
    return problems


def check_approve_scope(root: Path) -> list[str]:
    """승인 하위 명령(plan_gate의 approve) 글자가 승인 명령 문서 밖(다른 명령·에이전트·지시문·autopilot 코드)에 있으면 지적."""
    root = Path(root)
    files = sorted({p for g in APPROVE_SCOPE_GLOBS for p in root.glob(g) if p.is_file()},
                   key=lambda p: p.relative_to(root).as_posix())
    out = []
    for p in files:
        name = p.relative_to(root).as_posix()
        text = p.read_text(encoding="utf-8", errors="replace")
        if name not in APPROVE_ALLOWED and APPROVE_RE.search(text):
            out.append(f"{name}: 승인 하위 명령(plan_gate의 approve) 글자는 {APPROVE_ALLOWED[0]}에만 — "
                       "에이전트·autopilot·다른 명령은 승인을 부르지 않는다(P0-14)")
        if name not in DECK_APPROVE_ALLOWED and DECK_APPROVE_RE.search(text):
            out.append(f"{name}: 콘티 승인 하위 명령(deck_storyboard의 approve) 글자는 "
                       f"{DECK_APPROVE_ALLOWED[0]}에만 — 에이전트·autopilot·다른 명령은 승인을 부르지 않는다(P0-14)")
        for rx, allowed, what in ((PLAN_SHOW_TOKEN_RE, APPROVE_ALLOWED, "plan_gate"),
                                  (DECK_SHOW_TOKEN_RE, DECK_APPROVE_ALLOWED, "deck_storyboard")):
            if name not in allowed and rx.search(text):
                out.append(f"{name}: 승인 토큰을 보이는 {what} show-token은 {allowed[0]}에만 — 모델이 부르는 "
                           "명령·지시문·에이전트는 토큰 없는 요약만 쓴다(P0-14)")
    return out


def target_files(root: Path) -> list[Path]:
    root = Path(root)
    return sorted({p for g in TARGET_GLOBS for p in root.glob(g) if p.is_file()},
                  key=lambda p: p.relative_to(root).as_posix())


def p0_targets(root: Path) -> list[Path]:
    prompts = Path(root) / "prompts"
    return sorted({p for g in P0_TARGET_GLOBS for p in prompts.glob(g) if p.is_file()})


def _split_front(text: str) -> tuple[str, str]:
    """앞머리(YAML frontmatter)와 나머지. 앞머리가 없으면 ("", text)."""
    if text.startswith("---\n"):
        end = text.find("\n---\n", 4)
        if end != -1:
            return text[: end + 5], text[end + 5:]
    return "", text


def has_include(text: str) -> bool:
    """앞머리 다음 첫 글줄이 표지이고 바로 다음 줄이 원칙 파일을 가리키는가."""
    _, body = _split_front(text.replace("\r\n", "\n"))
    lines = body.lstrip("\n").split("\n")
    return (len(lines) >= 2 and lines[0].strip() == INCLUDE_MARK
            and "_shared/principles.md" in lines[1])


def missing_include(root: Path) -> list[Path]:
    return [p for p in target_files(root) if not has_include(p.read_text(encoding="utf-8"))]


def _with_include(text: str) -> str:
    front, body = _split_front(text.replace("\r\n", "\n"))
    # 머리가 아닌 자리의 표지·참조 줄은 걷어 내고 머리에 다시 둔다
    lines = body.split("\n")
    out, skip_next = [], False
    for ln in lines:
        if ln.strip() == INCLUDE_MARK:
            skip_next = True
            continue
        if skip_next and "_shared/principles.md" in ln and ln.lstrip().startswith(">"):
            skip_next = False
            continue
        skip_next = False
        out.append(ln)
    rest = "\n".join(out).lstrip("\n")
    return front + INCLUDE_BLOCK + "\n" + rest


def fix_includes(root: Path) -> list[Path]:
    changed = []
    for p in missing_include(root):
        raw = p.read_bytes().decode("utf-8")
        new = _with_include(raw)
        if "\r\n" in raw:  # 작업 사본의 줄바꿈(CRLF)을 그대로 둔다
            new = new.replace("\n", "\r\n")
        p.write_bytes(new.encode("utf-8"))
        changed.append(p)
    return changed


def _core(root: Path) -> pr.Principles:
    return pr.merge_layers([("core", Path(root) / CORE_YAML)])


def _core_dir(root: Path) -> Path:
    return Path(root) / CORE_YAML.parent


def _places(root: Path) -> dict[str, list[str]]:
    """옛 P0 id → 새 규칙 id(부록 1) — 본체 규칙 기록의 alias. 규칙 폴더가 없으면 빈 표."""
    from techdoc_core.rules.legacy_view import read_records

    return charter.p0_places(read_records(_core_dir(root)))


def _p0_rendered(root: Path) -> tuple[str, str]:
    """(지금 글, 생성 블록을 다시 쓴 글) — 헌장·진행 블록(charter.yaml) · 참고 블록(guidance.yaml). 원천 파일이
    없는 블록은 그대로 둔다(일부만 둔 시험 폴더). 옛 꼴(P0 표지가 남은 글)이면 P0 블록도 다시 쓴다 — 새 꼴에는
    P0 블록을 되살리지 않는다(v1.13 k11, `check`가 옛 표지를 지적)."""
    md_path = Path(root) / PRINCIPLES_MD
    md = md_path.read_text(encoding="utf-8").replace("\r\n", "\n")
    new = md
    if P0_START in md and P0_END in md and (Path(root) / CORE_YAML).is_file():
        new = pr.replace_block(md, P0_START, P0_END,
                               "\n" + pr.render_p0_block(_core(root).items, _places(root)))
    rules = _core_dir(root) / "rules"
    if (rules / charter.CHARTER_FILE).is_file():
        recs = charter.charter_records(_core_dir(root))
        new = pr.replace_block(new, CHARTER_START, CHARTER_END, charter.render_charter_block(recs))
        new = pr.replace_block(new, PR_START, PR_END, charter.render_pr_block(recs))
    if (rules / charter.GUIDANCE_FILE).is_file():
        new = pr.replace_block(new, GUIDANCE_START, GUIDANCE_END,
                               charter.render_guidance_block(charter.guidance_records(_core_dir(root))))
    return md, new


def p0_in_sync(root: Path) -> bool:
    md, new = _p0_rendered(root)
    return md == new


def sync_p0(root: Path) -> bool:
    """P0 블록을 다시 쓴다. 바뀌었으면 True."""
    md, new = _p0_rendered(root)
    if md != new:
        (Path(root) / PRINCIPLES_MD).write_text(new, encoding="utf-8", newline="\n")
    return md != new


def check_briefs(root: Path) -> list[str]:
    root = Path(root)
    known: set[str] = set()
    if (root / CORE_YAML).is_file():
        known = {i.id for i in _core(root).items}
    problems = []
    for p in sorted((root / "prompts" / "briefs").glob("*.md")):
        t = p.read_text(encoding="utf-8")
        name = p.relative_to(root).as_posix()
        for f in BRIEF_FIELDS:
            if not re.search(rf"^## {re.escape(f)}\s*$", t, re.M):
                problems.append(f"{name}: 「## {f}」 자리 없음")
        if "## 관련 규칙 id" in t:
            sec = t.split("## 관련 규칙 id", 1)[1]
            ids = set(re.findall(r"P0-\d{2,}", sec))
            if not ids and RULES_SLOT not in sec:
                problems.append(f"{name}: 관련 규칙 id에 규칙 자리({RULES_SLOT} …)도 P0 id도 없음")
            unknown = sorted(ids - known) if known else []
            if unknown:
                problems.append(f"{name}: 없는 P0 id {unknown}")
    return problems


# ═══ 단계 규칙 묶음(v1.13 k11, 설계 G.3) — 틀의 규칙 자리 · 명령의 compile·영수증 ═══

RULES_SLOT = "<!-- techdoc:rules stage="
_RULES_SLOT_RE = re.compile(r"<!-- techdoc:rules stage=([a-z_,]+) -->")
BRIEF_PATH_MARK = "{brief_path}"
# 틀 → 그 틀의 규칙 자리가 받아야 하는 단계(서식 소급은 작성 틀을 같이 쓴다)
RULES_SLOT_BRIEFS = {"write": ("write", "enrich"), "deck": ("deck_storyboard", "deck_spec"),
                     "review": ("review",), "research": ("research",)}
COMPILE_CMD = "python -m scripts.compile_brief"
# 서브에이전트를 부르는 명령 → 부르기 전에 compile하는 단계(끝 보고를 받으면 --receipt)
COMPILE_COMMANDS = {
    "techdoc": ("research", "write", "review"),
    "techdoc-research": ("research",),
    "techdoc-write": ("write",),
    "techdoc-rewrite": ("write",),
    "techdoc-enrich": ("enrich",),
    "techdoc-deepdive": ("research", "write"),
    "techdoc-resume": ("research", "write", "review"),
    "techdoc-review": ("review",),
    "techdoc-deck": ("deck_storyboard", "deck_spec"),
}


def check_rules_slots(root: Path) -> list[str]:
    """작성·덱·검토·조사 틀의 「관련 규칙 id」 절에 규칙 자리가 단계마다 있고 `{brief_path}`·brief_id 한 줄이 있는가."""
    from techdoc_core.rules.compile import STAGES

    root = Path(root)
    problems = []
    for name, stages in RULES_SLOT_BRIEFS.items():
        p = root / "prompts" / "briefs" / f"{name}.md"
        if not p.is_file():
            continue
        t = p.read_text(encoding="utf-8")
        rel = p.relative_to(root).as_posix()
        sec = t.split("## 관련 규칙 id", 1)[1] if "## 관련 규칙 id" in t else ""
        got = {s for m in _RULES_SLOT_RE.finditer(sec) for s in m.group(1).split(",") if s}
        missing = [s for s in stages if s not in got]
        if missing:
            problems.append(f"{rel}: 규칙 자리 {RULES_SLOT}{','.join(missing)} --> 없음(관련 규칙 id 절)")
        unknown = sorted(got - set(STAGES))
        if unknown:
            problems.append(f"{rel}: 규칙 자리의 모르는 단계 {unknown}")
        if BRIEF_PATH_MARK not in sec or "brief_id" not in sec:
            problems.append(f"{rel}: 규칙 자리에 「`{BRIEF_PATH_MARK}`를 읽고, 끝 보고에 brief_id를 적는다」 줄 없음")
    return problems


def check_compile_commands(root: Path) -> list[str]:
    """서브에이전트를 부르는 명령 문서가 단계마다 `compile_brief --stage <단계>`를 부르고 영수증(--receipt)을 남기는가."""
    root = Path(root)
    problems = []
    for cmd, stages in COMPILE_COMMANDS.items():
        p = root / "commands" / f"{cmd}.md"
        if not p.is_file():
            continue
        t = p.read_text(encoding="utf-8")
        name = p.relative_to(root).as_posix()
        if COMPILE_CMD not in t:
            problems.append(f"{name}: 단계 규칙 묶음 compile(`{COMPILE_CMD}`) 없음")
            continue
        problems += [f"{name}: `{COMPILE_CMD} … --stage {st}` 없음" for st in stages
                     if not re.search(rf"--stage {st}\b", t)]
        if "--receipt" not in t:
            problems.append(f"{name}: 끝 보고의 brief_id를 받는 영수증(`{COMPILE_CMD} --receipt`) 없음")
    return problems


def check(root: Path) -> list[str]:
    root = Path(root)
    problems = [f"{p.relative_to(root).as_posix()}: 머리에 include 표지 없음({INCLUDE_MARK})"
                for p in missing_include(root)]
    if (root / PRINCIPLES_MD).is_file():
        md = (root / PRINCIPLES_MD).read_text(encoding="utf-8")
        if P0_START in md or P0_END in md:
            problems.append(f"{PRINCIPLES_MD.as_posix()}: 옛 P0 블록 표지({P0_START})가 남음 — v1.13 k11부터 P0은 "
                            "단계 규칙 묶음(compile_brief)으로 받는다. 블록과 표지를 지운다")
        if not p0_in_sync(root):
            problems.append(f"{PRINCIPLES_MD.as_posix()}: 생성 블록(헌장·진행·참고)이 원천"
                            "(bundles/core/rules/charter.yaml·guidance.yaml)과 다름 "
                            "— python -m scripts.check_prompts --sync-charter")
    problems += check_briefs(root)
    problems += check_rules_slots(root)
    problems += check_compile_commands(root)
    problems += check_assembly(root)
    problems += check_plan_gate(root)
    problems += check_approve_scope(root)
    problems += check_plan_brief_slots(root)
    problems += check_caption_examples(root)
    return problems


# ═══ 캡션 예시 (검증 V-54) — 지시문 예시대로 쓴 캡션을 qc가 읽어야 한다 ═══

CAPTION_EXAMPLES = "caption_examples"
CAPTION_GLOBS = (*TARGET_GLOBS, "prompts/_shared/*.md")
CAPTION_CANON = "`**표 1.1-1.** 제목`(JSON `\"caption\": \"그림 1.1-1. 제목\"`)"
_CAP_KIND = r"(?:그림|표|차트|사진|다이어그램)"
# 종류 + 번호 + (닫는 강조) + 빈칸 + 제목 — 「표 1.1-1에서」(조사)·「표 1.1-1」(제목 없음)은 본문 참조라 예시가 아니다.
# 정본 밖 꼴(「[그림 1.2] 제목」·「<표 1> 제목」·「그림 1.1-1: 제목」)도 예시로 잡아 「캡션 줄이 아님」으로 지적한다
_CAP_EXAMPLE = re.compile(r"^\s*(?:\*\*|\*|_|\[|<|\()?" + _CAP_KIND + r"\s?[\dA-Za-z][0-9A-Za-z.\-]*"
                          r"(?:\*\*|\*|_|\]|>|\)|:)?\s+\S")
_INLINE_CODE = re.compile(r"`([^`\n]+)`")
_FENCE_BLOCK = re.compile(r"^```[^\n]*\n(.*?)^```", re.S | re.M)
_JSON_CAPTION = re.compile(r'"caption"\s*:\s*"([^"\n]*)"')
# V12 번호 체계 — `<카드 id>-<카드 안 순번>`(카드 id는 장.카드, 별첨 `A.1`·로마 숫자 `II.8`도)
_CAP_NUMBER = re.compile(r"^(?:\d+|[IVXLC]+|[A-Z]{1,2}\d*)(?:\.\d+)+-[1-9]\d*$")


def caption_example_files(root: Path) -> list[Path]:
    root = Path(root)
    return sorted({p for g in CAPTION_GLOBS for p in root.glob(g) if p.is_file()},
                  key=lambda p: p.relative_to(root).as_posix())


def caption_examples(text: str) -> list[tuple[int, str, str]]:
    """문서 안 캡션 예시 [(줄 번호, 예시, 꼴 md|json)] — 백틱·코드 블록 속 「그림 …」「표 …」 줄과 JSON `"caption"` 값."""
    text = text.replace("\r\n", "\n")

    def line_of(pos: int) -> int:
        return text.count("\n", 0, pos) + 1

    found: dict[tuple[int, str], str] = {}
    for m in _INLINE_CODE.finditer(text):
        s = m.group(1).strip().strip("\"'「」")
        if _CAP_EXAMPLE.match(s):
            found[(line_of(m.start()), s)] = "md"
    for m in _FENCE_BLOCK.finditer(text):
        pos = m.start(1)
        for ln in m.group(1).split("\n"):
            s = ln.strip()
            if _CAP_EXAMPLE.match(s):
                found[(line_of(pos), s)] = "md"
            pos += len(ln) + 1
    for m in _JSON_CAPTION.finditer(text):
        v = m.group(1).strip()
        if re.match(r"(?:\*\*)?" + _CAP_KIND + r"\s?[\dA-Za-z]", v):
            found[(line_of(m.start()), v)] = "json"
    return sorted((n, s, k) for (n, s), k in found.items())


def caption_example_defects(example: str, origin: str) -> list[str]:
    """캡션 예시 하나 → 어긋남 — 캡션 줄 판정(렌더러·V95)·V6 판독·V17 규약·V12 번호 체계."""
    from techdoc_core.qc.gates.captions import caption_line_defects
    from techdoc_core.qc.gates.structure import CAP_DEF_CHART, cap_defs
    from techdoc_core.text.caption import caption_head

    head = caption_head(example)
    if head is None:
        return ["캡션 줄이 아님(번호 뒤 마침표·빈칸·제목 — 렌더러가 캡션으로 태깅하지 못함)"]
    out = []
    if origin == "json":
        if not CAP_DEF_CHART.search(f'"caption": "{example}"'):
            out.append("qc가 캡션으로 읽지 못함(번호 뒤 마침표 없음 — V6 캡션 결손)")
    elif not cap_defs(example):
        out.append("qc가 캡션으로 읽지 못함(번호 뒤 마침표가 굵게 안에 없음 — V6 캡션 결손)")
    out += [d for d in caption_line_defects(example) if d not in out]
    if not _CAP_NUMBER.match(head[1].rstrip(".")):
        out.append(f"번호 「{head[1].rstrip('.')}」가 V12 체계(<카드 id>-<카드 안 순번>, 카드마다 1부터)가 아님")
    return out


def check_caption_examples(root: Path) -> list[str]:
    """지시문·에이전트·명령 문서의 캡션 예시가 qc가 읽는 꼴인가 (검증 V-54). 파일 안 번호 차례도 V12로 본다."""
    from techdoc_core.qc.gates.captions import split_group_issues
    from techdoc_core.text.caption import caption_head

    root = Path(root)
    problems = []
    for p in caption_example_files(root):
        name = p.relative_to(root).as_posix()
        seq = []
        for line_no, ex, origin in caption_examples(p.read_text(encoding="utf-8")):
            defects = caption_example_defects(ex, origin)
            if defects:
                problems.append(f"{name}:{line_no}: {CAPTION_EXAMPLES} — 캡션 예시 「{ex}」: "
                                f"{'; '.join(defects)} — 정본 꼴 {CAPTION_CANON}, "
                                "prompts/_shared/card_layout_conventions.md 「정본 캡션 꼴」")
            head = caption_head(ex)
            if head and _CAP_NUMBER.match(head[1].rstrip(".")):
                seq.append((head[0], head[1].rstrip(".")))
        problems += [f"{name}: {CAPTION_EXAMPLES} — {msg}" for _, msg in split_group_issues(seq, "예시")]
    return problems


PLAN_BRIEF_CMD = "scripts.review_rules --plan-brief"
REVIEW_COMMAND = Path("commands") / "techdoc-review.md"


def check_plan_brief_slots(root: Path) -> list[str]:
    """검토 지시문마다 기획 발췌 자리가 한 번, 검토 명령이 그 자리를 채우는가 (v1.12-p7, 결정 E24 ⑧)."""
    from techdoc_core.plan.trace import PLAN_BRIEF_MARK, PLAN_BRIEF_PROMPTS

    root = Path(root)
    problems = []
    for name in PLAN_BRIEF_PROMPTS:
        p = root / "prompts" / name
        if not p.is_file():  # 다른 검사처럼 없는 파일은 넘긴다(일부만 둔 시험 폴더)
            continue
        n = p.read_text(encoding="utf-8").count(PLAN_BRIEF_MARK)
        if n != 1:
            problems.append(f"prompts/{name}: 기획 발췌 자리 {PLAN_BRIEF_MARK} {n}개(1개여야 함)")
    cmd = root / REVIEW_COMMAND
    if cmd.is_file():
        t = cmd.read_text(encoding="utf-8")
        if PLAN_BRIEF_CMD not in t or PLAN_BRIEF_MARK not in t:
            problems.append(f"{REVIEW_COMMAND.as_posix()}: 기획 발췌(`{PLAN_BRIEF_CMD}`)를 "
                            f"{PLAN_BRIEF_MARK} 자리에 넣는 단계 없음")
    return problems


def check_assembly(root: Path) -> list[str]:
    """서브에이전트를 부르는 명령에 브리프 조립 절(표지·원칙 출력 명령·맞는 지시문 틀)이 있는가."""
    root = Path(root)
    problems = []
    for cmd, stages in ASSEMBLY_COMMANDS.items():
        p = root / "commands" / f"{cmd}.md"
        if not p.is_file():
            continue
        t = p.read_text(encoding="utf-8")
        name = p.relative_to(root).as_posix()
        if ASSEMBLY_MARK not in t:
            problems.append(f"{name}: 브리프 조립 절 없음({ASSEMBLY_MARK})")
            continue
        sec = t.split(ASSEMBLY_MARK, 1)[1]
        if ASSEMBLY_CMD not in sec:
            problems.append(f"{name}: 조립 절에 `{ASSEMBLY_CMD}` 없음")
        problems += [f"{name}: 조립 절에 prompts/briefs/{st}.md 없음" for st in stages
                     if f"prompts/briefs/{st}.md" not in sec]
    return problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="check_prompts", description=__doc__.splitlines()[0])
    ap.add_argument("--root", type=Path, default=PLUGIN_ROOT, help="플러그인 폴더(기본: 이 플러그인)")
    ap.add_argument("--sync-p0", "--sync-charter", dest="sync_p0", action="store_true",
                    help="principles.yaml·rules/charter.yaml·guidance.yaml → principles.md 생성 블록")
    ap.add_argument("--fix-includes", action="store_true", help="빠진 include 표지를 머리에 넣음")
    ap.add_argument("--project", type=Path, help="프로젝트 폴더 — 층(문서 종류·분야·시리즈·프로젝트) 겹침")
    ap.add_argument("--print", dest="print_", action="store_true",
                    help="--project와 함께: 층을 겹친 원칙 글을 표준 출력으로")
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    root = args.root

    try:
        if args.project is not None:
            from techdoc_core.qc.config import load_config

            merged = pr.load_principles(load_config(args.project), core_dir=root / CORE_YAML.parent)
            if args.print_:  # P0 블록이 없는 새 꼴이면 아래 층이 더한 항목만 끝 절로(render_principles)
                md = (root / PRINCIPLES_MD).read_text(encoding="utf-8").replace("\r\n", "\n")
                sys.stdout.write(pr.render_principles(md, merged, P0_START, P0_END, places=_places(root)))
            else:
                print(f"P0 {len(merged.items)}건 · 끈 항목 {len(merged.dropped)}건 · "
                      f"층 파일 {len(merged.sources)}개")
            return 0
        if args.fix_includes:
            for p in fix_includes(root):
                print(f"표지 넣음: {p.relative_to(root).as_posix()}")
        if args.sync_p0:
            print("P0 블록 다시 씀" if sync_p0(root) else "P0 블록 그대로")
        problems = check(root)
    except pr.PrinciplesError as e:
        print(f"원칙 파일 오류: {e}", file=sys.stderr)
        return 2
    for msg in problems:
        print(msg)
    if problems:
        print(f"원칙 주입 검사 실패: {len(problems)}건")
        return 1
    print(f"원칙 주입 검사 통과: 지시문 {len(target_files(root))}개")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
