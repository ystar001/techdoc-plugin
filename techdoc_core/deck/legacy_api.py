"""사용자 장 유형 모듈 호환 — 설정 `slide_types:`의 `register(B)`를 원본 발표 생성기처럼 부른다 (v1.12-h6, E23-1).

원본 생성기는 deck.yaml `slide_types: [모듈.py, …]`(설정 파일 기준 상대 또는 절대 경로)를 importlib로 불러
`mod.register(B)`를 부른다(B = 생성기 모듈 자체). 모듈은 `B.TYPES`에 `유형 이름 → 함수(d, sp)`를 더하거나 바꾸고,
그리면서 `B`의 이름(도형·글·그림 함수, 색 표, 판 기하)과 덱 `d`(새 장·본문 장 골격·쪽 번호)를 쓴다.

이 모듈의 `LegacyAPI`가 그 `B`다 — 같은 이름을 같은 뜻으로 내되 실제 그리기는 `PptxDeckBuilder` 인스턴스에 묶는다:

- 도형·글: `box`·`rbox`(같은 함수) · `tx`·`table`·`text_h`·`n_lines`·`bullets` 등 생성기 메서드(나머지 이름도 생성기에
  같은 이름이 있으면 그대로 넘김) · `picture`(상대 경로는 원본처럼 **설계 파일 폴더** `SPEC_DIR[0]` 기준) · `rgb`.
- 색: `K`(원본 색 이름 `green`·`amber_bg`… + 덱 의미 이름) · `CV`(표지 색 — 원본 이름 `gold`… + 의미 이름).
- 판 기하: `W`·`H`·`ML`·`CW`·`TOP`·`BOT`. 열거: `MSO_SHAPE`·`MSO_ANCHOR`·`PP_ALIGN`·`MSO_LINE`.
- `THEME`(원본 꼴 테마 파일 내용 그대로 — 모듈 고유 블록 포함) · `SPEC_DIR` · `WARN`(모듈이 남긴 경고 → 생성기 경고
  `user_type`) · `TYPES`(공식 14종은 생성기 유형으로 미리 채움).
- 덱 `d`(`LegacyDeck`): `new(bg)`·`base(sp)`·`n`·`chap_start`·`label`·`version`·`date`·`prs`.

**신뢰 수준**: 사용자 코드는 설정이 `slide_types`로 **적은 모듈만** 실행한다 — 원본 생성기와 같은 신뢰(그 파이썬 코드를
그대로 실행한다). TechDoc 덱(`deck_build --doc`, LLM이 쓰는 설정)에서는 쓰지 않는다(`deck_build`가 막음). 모듈이 없거나
불러오기·`register`가 실패하면 모듈 이름과 함께 `SlideTypeError` — 조용히 건너뛰지 않는다. 그리기 실패는 생성기가
장 id와 함께 `DeckBuildError`로 알린다.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

import yaml
from pptx.enum.dml import MSO_LINE
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN

from techdoc_core.deck.spec import LEGACY_COLOR_MAP, LEGACY_COVER_MAP, SLIDE_TYPES, DeckSpecError

__all__ = ["LegacyAPI", "LegacyDeck", "SlideTypeError", "load_user_types", "read_theme"]


class SlideTypeError(DeckSpecError):
    """사용자 장 유형 모듈 없음·불러오기 실패·register 실패 — 모듈 이름을 담는다."""


class LegacyDeck:
    """원본 생성기의 덱 객체 `d` — 생성기 인스턴스에 묶는다."""

    def __init__(self, builder: Any) -> None:
        self._b = builder

    def new(self, bg=None):
        return self._b.new(bg)

    def base(self, sp):
        return self._b.base(sp)

    @property
    def n(self) -> int:
        return self._b.n

    @property
    def chap_start(self) -> dict:
        return self._b.chap_start

    @property
    def label(self) -> str:
        return self._b.label

    @property
    def version(self) -> str:
        return self._b.version

    @property
    def date(self) -> str:
        return self._b.date

    @property
    def prs(self):
        return self._b.prs


class LegacyAPI:
    """원본 생성기 모듈 `B`와 같은 이름 — `bind(builder)` 뒤에 그린다(register 때는 이름 등록만)."""

    MSO_SHAPE = MSO_SHAPE
    MSO_ANCHOR = MSO_ANCHOR
    PP_ALIGN = PP_ALIGN
    MSO_LINE = MSO_LINE

    def __init__(self) -> None:
        self.TYPES: dict[str, Any] = {name: self._builtin(name) for name in SLIDE_TYPES}
        self.THEME: dict = {}
        self.SPEC_DIR: list[Path] = [Path(".")]
        self.WARN: list[str] = []
        self.user: dict[str, str] = {}  # 사용자 유형 이름 → 모듈 이름(공식 유형을 바꾼 것 포함)
        self.modules: list[str] = []
        self._b: Any = None
        self.deck: LegacyDeck | None = None

    def _builtin(self, name: str):
        def fn(d, sp):
            return getattr(self._b, name)(sp)

        fn.__techdoc_builtin__ = name  # type: ignore[attr-defined]
        return fn

    def bind(self, builder: Any) -> LegacyAPI:
        self._b = builder
        self.deck = LegacyDeck(builder)
        return self

    # ── 같은 이름 ──

    @staticmethod
    def rgb(h: str):
        from techdoc_core.deck.pptx_builder import _rgb

        return _rgb(h)

    @staticmethod
    def box(*a, **kw):
        from techdoc_core.deck.pptx_builder import box

        return box(*a, **kw)

    @staticmethod
    def rbox(*a, **kw):
        from techdoc_core.deck.pptx_builder import rbox

        return rbox(*a, **kw)

    @staticmethod
    def I(v: float) -> int:  # noqa: E743, N802 - 원본 이름 그대로
        from techdoc_core.deck.pptx_builder import I

        return I(v)

    def picture(self, s, src, x, y, w, h, align="center"):
        p = Path(src)
        if not p.is_absolute():
            p = (self.SPEC_DIR[0] / p).resolve()
        return self._b.picture(s, p, x, y, w, h, align=align)

    @property
    def K(self) -> dict:  # noqa: N802 - 원본 이름 그대로
        b = self._need()
        return {**b.K, **{orig: b.K[sem] for orig, sem in LEGACY_COLOR_MAP.items() if sem in b.K}}

    @property
    def CV(self) -> dict:  # noqa: N802
        b = self._need()
        return {**b.CV, **{orig: b.CV[sem] for orig, sem in LEGACY_COVER_MAP.items() if sem in b.CV}}

    def _need(self):
        if self._b is None:
            raise AttributeError("생성기에 묶이기 전(register 단계)에는 그리기 이름을 쓸 수 없다")
        return self._b

    def __getattr__(self, name: str) -> Any:
        # W·H·ML·CW·TOP·BOT·FONT·tx·table·text_h·n_lines·bullets·takeaway·arrow·chart·draw_* … — 생성기에 같은 이름
        if name.startswith("_"):
            raise AttributeError(name)
        b = self.__dict__.get("_b")
        if b is None:
            raise AttributeError(name)
        return getattr(b, name)

    # ── 그리기 ──

    def is_user(self, type_name: str) -> bool:
        return type_name in self.user

    def draw(self, sp: dict) -> None:
        """사용자 유형 장 하나 — 원본처럼 `TYPES[type](d, sp)`."""
        self.TYPES[sp["type"]](self.deck, sp)


def read_theme(path: str | Path | None) -> dict:
    """원본 꼴 테마 파일 내용 그대로(`B.THEME`). 없으면 빈 표."""
    if not path:
        return {}
    try:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        return {}
    return data if isinstance(data, dict) else {}


def load_user_types(paths: list[str | Path], *, base_dir: str | Path = ".", theme: dict | None = None) -> LegacyAPI:
    """설정 `slide_types` 모듈을 차례로 불러 `register(B)` — 등록된 사용자 유형은 `api.user`.

    경로는 설정 폴더(`base_dir`) 기준 상대 또는 절대. 실패는 `SlideTypeError`(모듈 이름 포함)."""
    api = LegacyAPI()
    api.THEME = dict(theme or {})
    for mp in paths:
        p = Path(mp)
        if not p.is_absolute():
            p = (Path(base_dir) / p).resolve()
        if not p.is_file():
            raise SlideTypeError(f"slide_types 모듈이 없다: {mp} ({p})")
        before = dict(api.TYPES)
        try:
            spec = importlib.util.spec_from_file_location(f"deck_types_{p.stem}", p)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
        except Exception as e:
            raise SlideTypeError(f"slide_types 모듈 {p.name} 불러오기 실패 — {type(e).__name__}: {e}") from e
        reg = getattr(mod, "register", None)
        if not callable(reg):
            raise SlideTypeError(f"slide_types 모듈 {p.name}에 register(B)가 없다")
        try:
            reg(api)
        except Exception as e:
            raise SlideTypeError(f"slide_types 모듈 {p.name} register 실패 — {type(e).__name__}: {e}") from e
        for name, fn in api.TYPES.items():
            if before.get(name) is not fn:
                if not callable(fn):
                    raise SlideTypeError(f"slide_types 모듈 {p.name}: TYPES[{name!r}]가 함수가 아님")
                api.user[str(name)] = p.stem
        api.modules.append(p.stem)
    return api
