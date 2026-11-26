"""디자인 토큰 로더 — `techdoc-tokens/1` (v1.12-a2, F92 첫 단계).

겹침 순서: 본체(`bundles/core/tokens.yaml`) → 테마(`bundles/core/themes/<theme>.yaml`) →
문서 종류 → 분야 → 시리즈(각 `<층 폴더>/tokens.yaml`) → 프로젝트(설정 `design.tokens` 경로).

아래 층이 이미 있는 토큰의 값을 바꾸려면 항목에 `override: true`가 있어야 한다. 가독성 값을 낮추는
경우(수 값이 작아짐)도 같다 — 플래그 없이 바꾸거나 낮추면 `TokenLayerError`. 가독성 값을 올리는 것은
플래그 없이 허용한다. 정체성 값(테마 팔레트·편 색)은 본체에 없고 테마·시리즈 층에서만 온다.

덱 매체(`media="deck"`, v1.12-h1)는 본체 뒤에 `tokens_deck.yaml`, 테마 뒤에 `themes/deck/<테마>.yaml`을
더 겹친다. 덱 색은 웹북 테마의 의미색을 `{color.theme.…}` 참조로 받아 같은 테마 이름을 쓴다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import yaml

SCHEMA = "techdoc-tokens/1"
CLASSES = ("readability", "identity", "kind_layout")
THEME_ALIASES = {"classic": "green"}
TOKENS_FILE = "tokens.yaml"
# 본체 층 파일 — 가독성 정본(tokens.yaml) 뒤에 테마와 무관한 기본값 묶음을 차례로 겹친다.
# tokens_cover: 표지 모티프 팔레트·표지 구조 값(v1.12-a3), tokens_legacy: 옛 단일파일 HTML·DOCX·PDF 값.
CORE_FILES = (TOKENS_FILE, "tokens_cover.yaml", "tokens_legacy.yaml")
_KEYS = {"name", "value", "unit", "class", "why", "override"}
_CSS_UNSAFE = re.compile(r"[;{}\n\r]")
_PT_PER_MM = 72 / 25.4
_PT_PER_PX = 0.75
_PT_PER_IN = 72.0
MEDIA = ("web", "print", "deck")
# 덱 매체에서만 겹치는 층 — 본체 덱 토큰(슬라이드 기하·글자 크기)과 테마별 덱 색(웹북 테마와 같은 이름)
DECK_CORE_FILE = "tokens_deck.yaml"
DECK_THEMES_SUBDIR = "deck"
DECK_PREFIX = "deck."
# 값 참조 `{토큰 이름}` — 겹침이 끝난 뒤 푼다(아래 층이 바꾼 웹북 의미색을 덱 색이 따라가게)
_REF = re.compile(r"^\{([A-Za-z0-9_.\-]+)\}$")
_HEX = re.compile(r"^#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")


class TokenLayerError(ValueError):
    """토큰 파일의 형식·층 겹침 오류."""


@dataclass(frozen=True)
class Token:
    name: str
    value: Any
    unit: str
    cls: str
    why: str
    layer: str


class Tokens:
    """겹친 결과 — 이름 → Token."""

    def __init__(self, entries: dict[str, Token], theme: str = "light") -> None:
        self._e = dict(entries)
        self.theme = theme

    def names(self) -> set[str]:
        return set(self._e)

    def token(self, name: str) -> Token:
        try:
            return self._e[name]
        except KeyError:
            raise KeyError(f"토큰 없음: {name}") from None

    def get(self, name: str) -> Any:
        return self.token(name).value

    def unit(self, name: str) -> str:
        return self.token(name).unit

    def why(self, name: str) -> str:
        return self.token(name).why

    def layer(self, name: str) -> str:
        return self.token(name).layer

    def _pt(self, name: str) -> float:
        t = self.token(name)
        v = t.value
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise TypeError(f"{name}: 수 토큰이 아님 ({v!r})")
        if t.unit == "pt":
            return float(v)
        if t.unit == "mm":
            return v * _PT_PER_MM
        if t.unit == "px":
            return v * _PT_PER_PX
        if t.unit == "in":
            return v * _PT_PER_IN
        raise TypeError(f"{name}: 길이 단위가 아님 ({t.unit})")

    def _as(self, name: str, unit: str, per: float) -> float:
        t = self.token(name)
        if t.unit == unit and _is_num(t.value):
            return float(t.value)  # 같은 단위면 환산 없이 그대로(부동소수 오차 없음)
        return self._pt(name) / per

    def pt(self, name: str) -> float:
        return self._pt(name)

    def mm(self, name: str) -> float:
        return self._as(name, "mm", _PT_PER_MM)

    def px(self, name: str) -> float:
        return self._as(name, "px", _PT_PER_PX)

    def inch(self, name: str) -> float:
        """인치 값 — 덱 슬라이드 기하(`deck.slide.*`·`deck.body_area.*`)용."""
        return self._as(name, "in", _PT_PER_IN)

    def css(self, name: str) -> str:
        """토큰 한 개의 CSS 값 글 (`16px`·`#fff`·그림자 글 그대로). CSS로 못 쓰는 값이면 TypeError."""
        text = _css_value(self.token(name))
        if text is None:
            raise TypeError(f"{name}: CSS 값으로 쓸 수 없는 토큰")
        return text

    def css_vars(self, prefix: str = "--tok-") -> str:
        """`--tok-<이름>: 값;` 줄들 — 이름순 정렬, 같은 입력이면 같은 문자열."""
        lines = []
        for name in sorted(self._e):
            text = _css_value(self._e[name])
            if text is None:
                continue
            if _CSS_UNSAFE.search(text):
                raise TokenLayerError(
                    f"{name}: CSS 변수 값에 `;`·`{{`·`}}`·줄바꿈을 쓸 수 없음 ({text!r})")
            lines.append(f"{prefix}{re.sub(r'[^a-zA-Z0-9]+', '-', name)}: {text};")
        return "\n".join(lines) + ("\n" if lines else "")


def _num(v: float) -> str:
    return str(int(v)) if float(v).is_integer() else repr(float(v))


def _css_value(t: Token) -> str | None:
    v = t.value
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return _num(v) + (t.unit if t.unit in ("px", "pt", "mm", "in") else "")
    if isinstance(v, str):
        return v
    if isinstance(v, list) and t.unit == "font":
        return ", ".join(f'"{x}"' if " " in x else x for x in v)
    return None


def core_tokens_path() -> Path:
    return Path(__file__).resolve().parents[2] / "bundles" / "core" / TOKENS_FILE


def themes_dir() -> Path:
    return core_tokens_path().parent / "themes"


def _read_layer(layer: str, path: Path) -> list[dict]:
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError) as e:
        raise TokenLayerError(f"{layer} 토큰 파일을 읽지 못함: {path} — {e}") from e
    if not isinstance(raw, dict) or raw.get("schema") != SCHEMA:
        raise TokenLayerError(f"{layer} {path.name}: schema는 {SCHEMA}여야 함 "
                              f"(받은 값: {raw.get('schema') if isinstance(raw, dict) else raw!r})")
    rows = raw.get("tokens")
    if not isinstance(rows, list):
        raise TokenLayerError(f"{layer} {path.name}: tokens는 목록이어야 함")
    for i, e in enumerate(rows):
        if not isinstance(e, dict):
            raise TokenLayerError(f"{layer} {path.name}[{i}]: 항목은 표여야 함")
        name = e.get("name", f"#{i}")
        for key in ("name", "value", "unit", "class", "why"):
            if key not in e or (key in ("name", "why", "class") and not str(e[key]).strip()):
                raise TokenLayerError(f"{layer} {path.name}: {name}: {key} 필요 (why는 읽기 근거)")
        if e["class"] not in CLASSES:
            raise TokenLayerError(f"{layer} {path.name}: {name}: class는 {CLASSES} 중 하나")
        extra = set(e) - _KEYS
        if extra:
            raise TokenLayerError(f"{layer} {path.name}: {name}: 모르는 키 {sorted(extra)}")
    return rows


def _is_num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _apply(entries: dict[str, Token], layer: str, rows: list[dict], where: Path) -> None:
    for e in rows:
        name = e["name"]
        old = entries.get(name)
        if old is not None and e["value"] != old.value and not e.get("override"):
            raised = (old.cls == "readability" and _is_num(old.value) and _is_num(e["value"])
                      and e["value"] > old.value)
            if not raised:
                lowering = _is_num(old.value) and _is_num(e["value"]) and e["value"] < old.value
                what = "가독성 값을 낮추려면" if lowering and old.cls == "readability" \
                    else "이미 있는 토큰의 값을 바꾸려면"
                raise TokenLayerError(
                    f"{where.name}: {layer} 층의 {name} — {what} `override: true` 필요 "
                    f"(본체·위 층 값 {old.value!r} → {e['value']!r})")
        entries[name] = Token(name, e["value"], str(e["unit"]), e["class"],
                              str(e["why"]).strip(), layer)


def _norm_hex(v: str) -> str:
    """`#fff`·`#FFFFFF` → `#ffffff` (덱 색은 6자리 소문자 hex로 통일)."""
    h = v[1:].lower()
    return "#" + ("".join(c * 2 for c in h) if len(h) == 3 else h)


def _resolve_refs(entries: dict[str, Token]) -> None:
    """값이 `{이름}` 하나뿐인 토큰을 그 토큰의 값으로 바꾼다. 색 참조(단위 hex)는 6자리 hex여야 한다."""
    for name in sorted(entries):
        t = entries[name]
        seen = [name]
        value = t.value
        while isinstance(value, str) and _REF.match(value):
            target = _REF.match(value).group(1)
            if target in seen:
                raise TokenLayerError(f"{name}: 참조가 돌고 돈다 ({' → '.join([*seen, target])})")
            if target not in entries:
                raise TokenLayerError(f"{name}: 참조한 토큰이 없음 — {target}")
            seen.append(target)
            value = entries[target].value
        if value is t.value:
            continue
        if t.unit == "hex":
            if not isinstance(value, str) or not _HEX.match(value):
                raise TokenLayerError(f"{name}: 참조 값이 hex 색이 아님 ({seen[-1]} = {value!r})")
            value = _norm_hex(value)
        entries[name] = Token(name, value, t.unit, t.cls, t.why, t.layer)


def load_tokens(config=None, theme: str | None = None,
                media: Literal["web", "print", "deck"] = "web") -> Tokens:
    """토큰 겹쳐 읽기 — 설정이 없으면 본체(CORE_FILES) + 테마만.

    테마 우선순위: 인자 theme → 설정 `design.theme` → "light".
    옛 이름 `classic`은 `green`의 별칭. 모르는 테마는 `TokenLayerError`.

    `media`(`web`·`print`·`deck`): `deck`이면 본체 뒤에 `tokens_deck.yaml`, 테마 뒤에
    `themes/deck/<테마>.yaml`을 더 겹친다(v1.12-h1, E23-1). 그 밖의 매체에는 `deck.*` 토큰이 없다
    (설정 층에 있어도 거른다) — `web`·`print`의 결과는 이 인자가 생기기 전과 같다.
    값 참조 `{이름}`은 모든 층을 겹친 뒤 푼다.
    """
    # 지연 import — qc.config가 이 모듈을 import 하지 않으므로 순환은 없지만 가볍게 유지
    from techdoc_core.qc.config import kind_dir

    if media not in MEDIA:
        raise ValueError(f"모르는 매체: {media!r} — {', '.join(MEDIA)} 중 하나")
    deck = media == "deck"
    if theme is None:
        theme = config.design_theme if config is not None and config.design_theme else "light"
    theme = THEME_ALIASES.get(theme, theme)
    entries: dict[str, Token] = {}
    core_files = (*CORE_FILES, DECK_CORE_FILE) if deck else CORE_FILES
    for fname in core_files:
        core = core_tokens_path().parent / fname
        _apply(entries, "core", _read_layer("core", core), core)
    tfile = themes_dir() / f"{theme}.yaml"
    if not tfile.is_file():
        known = sorted(p.stem for p in themes_dir().glob("*.yaml"))
        raise TokenLayerError(f"모르는 테마: {theme} (있는 것: {', '.join(known)})")
    _apply(entries, "theme", _read_layer("theme", tfile), tfile)
    if deck:
        dfile = themes_dir() / DECK_THEMES_SUBDIR / f"{theme}.yaml"
        if not dfile.is_file():
            raise TokenLayerError(f"덱 테마 층 없음: {theme} ({dfile})")
        _apply(entries, "theme", _read_layer("theme", dfile), dfile)
    if config is not None:
        kdir = kind_dir(config)
        layers: list[tuple[str, Path | None]] = [
            ("kind", kdir / TOKENS_FILE if kdir.is_dir() else None),
            ("domain", config.domain / TOKENS_FILE if config.domain else None),
            ("series", config.series / TOKENS_FILE if config.series else None),
            ("project", config.design_tokens),
        ]
        for layer, path in layers:
            if path is not None and path.is_file():
                rows = _read_layer(layer, path)
                if not deck:
                    rows = [e for e in rows if not str(e["name"]).startswith(DECK_PREFIX)]
                _apply(entries, layer, rows, path)
    _resolve_refs(entries)
    return Tokens(entries, theme=theme)
