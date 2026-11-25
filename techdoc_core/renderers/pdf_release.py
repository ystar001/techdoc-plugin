"""원본·배포본 두 벌 (v1.12-d2, F90 — 정식판 규칙).

원본은 책 조판 PDF(d1) 그대로 보관용으로 복사한다. 배포본은 같은 내용(쪽 수·책갈피·링크)에
권한 암호(pypdf AES-256)를 걸어 편집·글 복사·주석·양식·쪽 조립을 막고, 인쇄(고품질 포함)와
접근성 추출은 허용한다. 열기 암호는 없다. 필요하면 배포본에만 기관 이름 워터마크(PyMuPDF)를 넣는다.
분권이면 권마다 두 벌을 만들고, 전부 성공해야만 두 폴더에 내놓는다(작업 폴더에서 만든 뒤 옮김).

보안 규칙 (Review Focus 4):
- 권한 암호는 환경 변수 `TECHDOC_PDF_OWNER_PW`에서만 받는다. 없거나 12자 미만이면 배포본을 만들지 않는다.
- 암호 값은 오류 메시지·보고 JSON·로그·표준 출력 어디에도 쓰지 않는다(길이도 적지 않는다).
- 네트워크를 쓰지 않는다. LLM 호출 0회.

결정성: 원본은 입력 바이트 그대로다. 배포본은 AES가 난수(IV·salt)를 쓰므로 바이트가 매번 다르다 —
암호화의 안전을 약하게 하지 않으려고 시드를 고정하지 않는다. 대신 점검 보고(쪽·책갈피·링크·권한)는
결정론적이며 `check_release`가 같음을 확인한다.
"""
from __future__ import annotations

import io
import json
import os
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from pypdf import PdfReader, PdfWriter
from pypdf.constants import UserAccessPermissions as P

ENV = "TECHDOC_PDF_OWNER_PW"
MIN_PW_LEN = 12
DEFAULT_DIRS = ("원본", "배포본")
# ISO 32000-1 Table 22: /P의 7-8번·13-32번 비트는 예약 — 반드시 1
RESERVED_BITS = 0xFFFFF0C0
ALLOW = P(int(P.PRINT | P.PRINT_TO_REPRESENTATION | P.EXTRACT_TEXT_AND_GRAPHICS) | RESERVED_BITS)

# (이름, 플래그, 허용 여부) — check_release 가 권한 표 그대로인지 본다
PERMISSION_TABLE = (
    ("인쇄", P.PRINT, True),
    ("고품질 인쇄", P.PRINT_TO_REPRESENTATION, True),
    ("접근성 추출", P.EXTRACT_TEXT_AND_GRAPHICS, True),
    ("편집", P.MODIFY, False),
    ("글 복사", P.EXTRACT, False),
    ("주석", P.ADD_OR_MODIFY, False),
    ("양식", P.FILL_FORM_FIELDS, False),
    ("쪽 조립", P.ASSEMBLE_DOC, False),
)

_VOL_RE = re.compile(r"_\d+권$")


class OwnerPasswordError(RuntimeError):
    """권한 암호가 없거나 짧다. 메시지에 값을 싣지 않는다."""


class StampUnavailableError(RuntimeError):
    """워터마크에 필요한 PyMuPDF가 없다."""


class CryptoUnavailableError(RuntimeError):
    """AES-256을 쓸 암호 공급자(cryptography)가 없다."""


class ReleaseInputError(RuntimeError):
    """이번 빌드의 PDF 산출물이 없다 — 낡은 파일로 대신하지 않는다."""


def owner_password() -> str:
    pw = os.environ.get(ENV, "")
    if len(pw) < MIN_PW_LEN:
        raise OwnerPasswordError(
            f"환경 변수 {ENV}가 없거나 짧습니다({MIN_PW_LEN}자 이상 필요) — "
            "배포본의 권한 암호는 파일·원고·기록에 적지 않고 환경 변수로만 받습니다")
    return pw


def crypto_provider() -> str:
    """pypdf가 고른 암호 공급자 이름(cryptography | pycryptodome | local_crypt_fallback)."""
    from pypdf._crypt_providers import crypt_provider

    return crypt_provider[0]


def require_crypto() -> None:
    if crypto_provider() not in ("cryptography", "pycryptodome"):
        raise CryptoUnavailableError(
            "AES-256 암호화에 필요한 암호 라이브러리(cryptography)가 없습니다 — "
            '`pip install "pypdf[crypto]"`(또는 `pip install techdoc-plugin[pdf]`) 후 다시 실행하세요')


def require_pymupdf():
    try:
        import pymupdf as mod
    except ImportError:
        try:
            import fitz as mod
        except ImportError as e:
            raise StampUnavailableError(
                "--stamp-org(워터마크)에는 PyMuPDF가 필요합니다 — "
                "`pip install pymupdf` 후 다시 실행하세요(core 의존이라 보통 설치돼 있습니다)") from e
    return mod


def _outline_count(items) -> int:
    return sum(_outline_count(it) if isinstance(it, list) else 1 for it in items)


def _link_count(reader: PdfReader) -> int:
    n = 0
    for pg in reader.pages:
        for a in pg.get("/Annots") or []:
            if a.get_object().get("/Subtype") == "/Link":
                n += 1
    return n


def _measure(reader: PdfReader) -> tuple[int, int, int]:
    return len(reader.pages), _outline_count(reader.outline), _link_count(reader)


def _stamp_bytes(src: Path, org: str) -> bytes:
    """배포본에만 넣는 기관 워터마크 — 쪽마다 바닥글 한 줄 + 옅은 대각선 글자. 결정론적.

    위치는 글자 폭 실측(get_text_length)으로 가운데에 맞추고, 대각선 글자는 쪽 폭에 안 들어가면 줄인다.
    """
    mod = require_pymupdf()
    doc = mod.open(str(src))
    try:
        for page in doc:
            w, h = page.rect.width, page.rect.height
            foot = mod.get_text_length(org, fontname="korea", fontsize=9)
            page.insert_text((max(4.0, (w - foot) / 2), h - 18), org, fontname="korea", fontsize=9,
                             color=(0.4, 0.4, 0.4), fill_opacity=0.7)
            size = 48.0
            big = mod.get_text_length(org, fontname="korea", fontsize=size)
            if (big + size) * 0.7071 > w - 16:  # 글줄 높이까지 더한 대각 폭이 쪽 안에 들게
                size = size * (w - 16) / ((big + size) * 0.7071)
                big = mod.get_text_length(org, fontname="korea", fontsize=size)
            half = big * 0.7071 / 2  # 45도 — 가운데 기준 가로세로 반씩
            pivot = mod.Point(w / 2 - half + size * 0.25, h / 2 + half)
            page.insert_text(pivot, org, fontname="korea", fontsize=size, color=(0.6, 0.6, 0.6),
                             fill_opacity=0.12, morph=(pivot, mod.Matrix(45)))
        return doc.tobytes(garbage=0, deflate=True)
    finally:
        doc.close()


def protect(src: Path, dst: Path, *, stamp_org: str = "") -> None:
    """원본 → 배포본. 권한 암호는 환경 변수에서만 읽는다. 임시 파일에 써서 옮기므로 실패해도 깨진 파일이 없다."""
    pw = owner_password()
    require_crypto()
    if stamp_org:
        writer = PdfWriter(clone_from=io.BytesIO(_stamp_bytes(Path(src), stamp_org)))
    else:
        writer = PdfWriter(clone_from=str(src))
    writer.encrypt(user_password="", owner_password=pw, permissions_flag=ALLOW, algorithm="AES-256")
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.name + ".tmp")
    try:
        with open(tmp, "wb") as f:
            writer.write(f)
        os.replace(tmp, dst)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def encryption_info(path: Path) -> dict:
    """암호 사전의 /V·/R — AES-256은 V 5·R 6."""
    enc = PdfReader(str(path)).trailer.get("/Encrypt")
    enc = enc.get_object() if enc is not None else {}
    return {"V": int(enc.get("/V", 0)), "R": int(enc.get("/R", 0))}


def check_release(src: Path, dst: Path) -> list[str]:
    """배포본이 원본과 같은 내용(쪽 수·책갈피·링크)이고 권한·암호 방식이 표 그대로인지. 빈 목록이면 통과."""
    b = PdfReader(str(dst))
    if not b.is_encrypted:
        return ["암호 없음"]
    bad: list[str] = []
    if b.decrypt("") == 0:
        return ["열기 암호가 걸림"]
    a = PdfReader(str(src))
    (pa, oa, la), (pb, ob, lb) = _measure(a), _measure(b)
    if pa != pb:
        bad.append(f"쪽 수 {pa}≠{pb}")
    if oa != ob:
        bad.append(f"책갈피 {oa}≠{ob}")
    if la != lb:
        bad.append(f"링크 {la}≠{lb}")
    perm = b.user_access_permissions
    for name, flag, want in PERMISSION_TABLE:
        if bool(perm & flag) != want:
            bad.append(f"{name} {'막힘' if want else '열림'}")
    enc = encryption_info(dst)
    if enc != {"V": 5, "R": 6}:
        bad.append(f"암호 방식 V{enc['V']}·R{enc['R']} (AES-256은 V5·R6)")
    return bad


@dataclass
class ReleaseReport:
    original: Path
    distribution: Path
    pages: int = 0
    bookmarks: int = 0
    links: int = 0
    stamp_org: str = ""
    encryption: dict = field(default_factory=dict)
    problems: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"original": str(self.original), "distribution": str(self.distribution),
                "pages": self.pages, "bookmarks": self.bookmarks, "links": self.links,
                "stamp_org": self.stamp_org, "algorithm": "AES-256",
                "encryption": dict(self.encryption),
                "permissions": {n: ("허용" if w else "막음") for n, _f, w in PERMISSION_TABLE},
                "problems": list(self.problems)}

    def lines(self) -> list[str]:
        out = [f"  원본:   {self.original}", f"  배포본: {self.distribution} "
               f"(쪽 {self.pages} · 책갈피 {self.bookmarks} · 링크 {self.links}"
               f"{' · 워터마크 ' + self.stamp_org if self.stamp_org else ''})"]
        out += [f"  지적: {p}" for p in self.problems]
        return out


@dataclass
class ReleaseSet:
    """권마다 한 벌씩 — 분권이 아니면 한 개."""
    editions: list[ReleaseReport] = field(default_factory=list)

    @property
    def problems(self) -> list[str]:
        return [f"{e.distribution.name}: {p}" for e in self.editions for p in e.problems]

    def to_dict(self) -> dict:
        return {"editions": [e.to_dict() for e in self.editions],
                "pages": sum(e.pages for e in self.editions), "problems": self.problems}

    def lines(self) -> list[str]:
        return [ln for e in self.editions for ln in e.lines()]


def make_releases(pdfs: list[Path], out_dir: Path, *, dirs: tuple[str, str] = DEFAULT_DIRS,
                  stamp_org: str = "") -> ReleaseSet:
    """이번 빌드의 PDF 목록으로만 `<out_dir>/<원본>/`·`<배포본>/`에 두 벌씩 만든다(분권이면 권마다).

    암호·암호 라이브러리·PyMuPDF·입력 파일을 먼저 확인하고, 작업 폴더에서 전부 만든 뒤에야 옮긴다 —
    하나라도 실패하면 아무것도 내놓지 않는다. 같은 책의 목록 밖 옛 파일(이전 빌드의 권)은 치운다.
    """
    out_dir = Path(out_dir)
    pdfs = [Path(p) for p in pdfs]
    if not pdfs:
        raise ReleaseInputError("이번 빌드의 PDF 산출물이 없습니다")
    owner_password()
    require_crypto()
    if stamp_org:
        require_pymupdf()
    missing = [p.name for p in pdfs if not p.is_file()]
    if missing:
        raise ReleaseInputError(
            f"이번 빌드의 PDF가 없습니다(낡은 파일로 대신하지 않음): {', '.join(missing)}")
    created_out = not out_dir.exists()
    stage = out_dir / ".release_stage"
    pre_existing = {d: (out_dir / d).exists() for d in dirs}
    try:
        stage.mkdir(parents=True, exist_ok=True)
        staged: list[tuple[Path, Path, ReleaseReport]] = []
        for pdf in pdfs:
            so, sd = stage / "o" / pdf.name, stage / "d" / pdf.name
            so.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(pdf, so)
            protect(so, sd, stamp_org=stamp_org)
            pages, bookmarks, links = _measure(PdfReader(str(so)))
            rep = ReleaseReport(out_dir / dirs[0] / pdf.name, out_dir / dirs[1] / pdf.name, pages,
                                bookmarks, links, stamp_org, encryption_info(sd), check_release(so, sd))
            staged.append((so, sd, rep))
        keep = {p.name for p in pdfs}
        books = {_VOL_RE.sub("", p.stem) for p in pdfs}
        for idx, d in enumerate(dirs):
            (out_dir / d).mkdir(parents=True, exist_ok=True)
            for old in (out_dir / d).glob("*.pdf"):
                if old.name not in keep and _VOL_RE.sub("", old.stem) in books:
                    old.unlink()
            for st in staged:
                os.replace(st[idx], out_dir / d / st[idx].name)
        return ReleaseSet([rep for _o, _d, rep in staged])
    finally:
        shutil.rmtree(stage, ignore_errors=True)
        for d in dirs:  # 실패해 만들다 만 빈 폴더는 남기지 않는다
            path = out_dir / d
            if not pre_existing[d] and path.is_dir() and not any(path.iterdir()):
                path.rmdir()
        if created_out and out_dir.is_dir() and not any(out_dir.iterdir()):
            out_dir.rmdir()


def make_release(pdf: Path, out_dir: Path, *, dirs: tuple[str, str] = DEFAULT_DIRS,
                 stamp_org: str = "") -> ReleaseReport:
    """PDF 하나의 두 벌 — `make_releases`의 단일 꼴."""
    return make_releases([pdf], out_dir, dirs=dirs, stamp_org=stamp_org).editions[0]


def write_report(rep: ReleaseReport | ReleaseSet, out_dir: Path) -> Path:
    path = Path(out_dir) / "release_report.json"
    path.write_text(json.dumps(rep.to_dict(), ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8")
    return path


__all__ = ["DEFAULT_DIRS", "ENV", "CryptoUnavailableError", "OwnerPasswordError", "ReleaseInputError",
           "ReleaseReport", "ReleaseSet", "StampUnavailableError", "check_release", "crypto_provider",
           "encryption_info", "make_release", "make_releases", "owner_password", "protect",
           "require_crypto", "require_pymupdf", "write_report"]
