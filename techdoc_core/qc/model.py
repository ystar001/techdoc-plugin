"""qc 문서 모델 — 어댑터가 채우고 게이트가 읽는다 (v1.11)."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class TreeFile:
    rel: str  # 렌더 트리 기준 POSIX 상대 경로
    text: str


@dataclass(frozen=True)
class OutputPage:
    """웹북 HTML 한 쪽 — `<main>`(없으면 `<body>`)만. 게이트는 본문 밖(사이드바·머리)을 보지 않는다."""
    url: str  # 웹북 폴더 기준 POSIX 상대 경로
    title: str
    main_html: str
    main_text: str  # 태그를 걷고 엔티티를 푼 글
    ids: frozenset = frozenset()  # 쪽 전체의 id·name — 앵커 대상 검사용


@dataclass(frozen=True)
class DeckOutput:
    """덱 출력(v1.12-h4, E23-1 — V96·V97·V98, V93~V95 덱 층). 슬라이드는 덱 IR(`techdoc-deck/1`) dict 그대로.

    장 글·시사점(takeaway)·발표자 노트(notes)는 dict 칸으로 갈린다 — 게이트는 `techdoc_core.deck.checks`의
    화면 글 함수로 읽고 노트는 화면 글에서 뺀다."""
    path: str  # 덱 IR 위치 표시(프로젝트·출력 폴더 기준 상대 경로 또는 「deck.yaml」)
    slides: tuple = ()
    source_text: str | None = None  # 수치 대조 원고 글(이어 붙임). None = 원고를 못 찾음
    source_files: tuple = ()  # 읽은 원고 파일(표시용 상대 경로)
    source_kind: str = ""  # 「IR md」(TechDoc 덱 — 그 판의 책 IR md) · 「sources」(설정 원고 글롭)
    skip_types: tuple = ()  # 설정 numcheck_skip_types
    overflow: dict | None = None  # 넘침 보고(overflow_report.json) — 없으면 None, 깨졌으면 {"_error"}
    ir_digest: str = ""  # 지금 덱 IR의 지문 — 넘침 보고가 낡았는지 가른다
    errors: tuple = ()  # 읽지 못한 것(덱 IR·원고 파일)


@dataclass(frozen=True)
class OutputModel:
    pages: tuple = ()
    files: frozenset = frozenset()  # 웹북 폴더의 모든 파일 상대 경로 — 링크 대상 검사용
    # 웹 그림 글자 실측 보고(`render --webbook --measure`의 figure_report.json, v1.12-c5 F91) —
    # 없으면 None(게이트 PLG-FIG-web_min_text 대상 없음), 읽지 못하면 {"_error": 까닭}
    figure_report: dict | None = None
    # 웹북 밖 출력 글(v1.12-e3, F94 — V93·V94): 표지 설계 `cover.json`의 글 [(필드, 글)]과
    # 추가 출력 글(`extra.terms.extra_texts` 글롭 — 텍스트로 내보낸 덱 글 등) [TreeFile]
    cover_texts: tuple = ()
    cover_name: str = "cover.json"
    extra_texts: tuple = ()
    # 덱 출력(`DeckOutput`, v1.12-h4) — None이면 덱 없음(V96·V97·V98 대상 없음)
    deck: DeckOutput | None = None


@dataclass
class DocModel:
    root: Path
    kind: str = "tech_report"
    cards: dict[str, dict] = field(default_factory=dict)
    tree: list[TreeFile] = field(default_factory=list)
    draft: list[TreeFile] = field(default_factory=list)
    references: list[dict] = field(default_factory=list)
    reference_md: list[TreeFile] = field(default_factory=list)
    outline: dict = field(default_factory=dict)  # final_outline.json — 별첨 선언(V2)
    numbering: dict = field(default_factory=dict)
    exempt: dict[str, dict] = field(default_factory=dict)  # "<cid>|<sec>" → {gates, why}
    image_license: str | None = None  # 이미지 라이선스 대장 글(V7) — 파일이 없으면 None
    extra: dict = field(default_factory=dict)
    load_errors: list[str] = field(default_factory=list)
    # 묶음 층 [(층 이름, 디렉토리)] — 게이트 사전(`dicts/`)을 이 순서로 겹쳐 읽는다(config.layer_dirs)
    layers: list[tuple[str, Path | None]] = field(default_factory=list)
    # standard 모드 원본 {doc, reference_list, glossary} — PLG-CQ 게이트(check_quality 지표)가 읽는다.
    # None이면 self-model 카드(또는 카드 없음) — PLG-FG·PLG-CQ self-model·VC 게이트가 카드를 본다
    standard: dict | None = None
    # 웹북 산출물(렌더 결함 스캔 V91) — None이면 웹북 없음(대상 0)
    output: OutputModel | None = None
    # 용어 대장(`techdoc_core.terms.TermBook`, V93)·문체 규칙 목록(V94) — 어댑터가 설정 층으로 읽는다.
    # termbook None = 대장 없음(V93 대상 없음). style_rules None = 본체 style.yaml(표본·시험용 모델)
    termbook: object | None = None
    style_rules: list | None = None
    terms_errors: list[str] = field(default_factory=list)  # 대장·문체 목록을 읽지 못한 까닭
    terms_notes: list[str] = field(default_factory=list)  # 독자 용어 목록 알림(v1.14) — 게이트를 끄지 않고 「알림」으로만
    # 설정 `render.fields` — 프로젝트 렌더러가 기본(`RENDERED_CARD_FIELDS`) 밖에 더 싣는 카드 칸(F117)
    render_fields: tuple[str, ...] = ()
    # 기획서(`<out>/plan/기획서.md` → `techdoc_core.plan.PlanDoc`, v1.12-p2 V101~V103). None = 기획서 없음
    # (대상 없음). 파일은 있는데 읽지 못하면 plan None·plan_error에 까닭 — V101이 막는다
    plan: object | None = None
    plan_error: str | None = None
    # 사후 대조 입력(`techdoc_core.plan.trace.TraceInputs` — 책 IR·덱 IR·판 manifest, v1.12-p7 V104).
    # 기획서가 있을 때만 어댑터가 싣는다. None = 대조 대상 없음
    plan_trace: object | None = None
    # 단계 규칙 묶음 compile 기록·전달 영수증(`techdoc_core.rules.compile.BriefInputs`, v1.13 k11 PLG-brief).
    # None = 출력 폴더 `.techdoc/`에 compile 기록·영수증이 없음(옛 프로젝트 — 대상 없음). 카드 스키마가 아니다(곁 파일)
    briefs: object | None = None
    # 편집 검토 곁 파일(`techdoc_core.qc.gates.edit.EditGateInputs`, v1.14 PLG-edit). None = 입력 없음(대상 없음)
    edit: object | None = None
    # 근거 대조 입력 {REF id: `techdoc_core.qc.gates.evidence.KeyRefView`} — 출력 폴더 `KeyRef/`(없으면 참고문헌
    # 목록 refs)의 발췌·key_numbers (v1.13 k9 V107·V108). None = KeyRef 없음(대상 없음)
    keyrefs: dict | None = None

    def has_manuscript(self) -> bool:
        """원고(카드·렌더 트리·md 원고)가 있나 — 없고 기획서만 있으면 S0 기획 단계."""
        return bool(self.cards or self.tree or self.draft)

    def field_rendered(self, name: str) -> bool:
        """카드 칸 `name`(하위 칸은 `quick_summary.summary` 꼴)이 렌더 산출물에 실리는가 (F117).

        렌더러 상수 `RENDERED_CARD_FIELDS`와 설정 `render.fields`를 합쳐 본다. 칸 자체나 그 윗 칸이
        실리면 실린다(`quick_summary`가 실리면 `quick_summary.one_sentence`도). 실리는 하위 칸이 있는
        칸도 실린다(`quick_summary.summary`가 실리면 `quick_summary` — 「핵심요약 없음」 판정용)."""
        from techdoc_core.renderers.markdown_tree import RENDERED_CARD_FIELDS

        fields = {*RENDERED_CARD_FIELDS, *self.render_fields}
        parts = str(name).split(".")
        if any(".".join(parts[:i]) in fields for i in range(1, len(parts) + 1)):
            return True
        return any(f.startswith(f"{name}.") for f in fields)

    def is_empty(self) -> bool:
        return not self.has_manuscript() and self.plan is None and not self.plan_error

    def card_items(self):
        """(카드id, 섹션키, 표제, 본문) — 원본 check_v2.texts 순서(카드 수준 필드 → 섹션)."""
        from techdoc_core.qc.card_text import card_texts

        for cid, card in self.cards.items():
            for key, title, body in card_texts(card):
                yield cid, key, title, body

    def prose(self) -> list[TreeFile]:
        """산문 게이트 입력 — draft가 있으면 draft(`_`로 시작하는 파일 제외), 없으면 렌더 트리."""
        if self.draft:
            return [t for t in self.draft if not t.rel.rsplit("/", 1)[-1].startswith("_")]
        return list(self.tree)
