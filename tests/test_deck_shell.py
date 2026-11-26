"""발표 스킬 껍데기 — 플러그인을 부르는 래퍼·설치(백업·되돌리기)·공개 경계 (v1.12-h6, 결정 E23-1).

- 껍데기 원본 `shell/message-deck/`: `SKILL.md` 틀 + 얇은 래퍼(`build_deck`·`numcheck`·`render_check`·
  `contact_sheet`·`setup_check`·`svg2shapes`). 래퍼는 플러그인(`TECHDOC_PLUGIN_DIR` > 설치 목록 installPath)을
  찾아 `scripts.deck_shell.run(도구, 인자 그대로)`를 부른다. 못 찾으면 한 줄 안내 + 종료 2(옛 코드로 돌지 않음).
- `scripts.install_deck_shell`: 기본 dry-run, `--apply`에서 `.bak_<날짜>` 백업 뒤 교체, `--restore <날짜>`로 원래
  바이트 그대로 되돌린다. 테마·틀 폴더와 껍데기 틀에 없는 SKILL.md 절(사적 관례)은 스킬 쪽에 남는다.
"""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

PLUGIN = Path(__file__).resolve().parents[1]
REPO = PLUGIN.parent
SHELL = PLUGIN / "shell" / "message-deck"
FIX = PLUGIN / "tests" / "fixtures" / "deck_compat"
GOLDEN = FIX / "golden_fingerprint.json"
BOUNDARY_WORDS = REPO / ".boundary_words.txt"
WRAPPERS = ("build_deck", "numcheck", "render_check", "contact_sheet", "setup_check", "svg2shapes")
DATE = "2026-01-02"


def _env(**extra: str) -> dict:
    env = {k: v for k, v in os.environ.items()
           if k not in ("TECHDOC_PLUGIN_DIR", "TECHDOC_INSTALLED_PLUGINS")}
    env["PYTHONIOENCODING"] = "utf-8"
    env.update(extra)
    return env


def _run(script: Path, args: list[str], env: dict, cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(script), *args], cwd=cwd, env=env, capture_output=True,
                          text=True, encoding="utf-8", timeout=300)


def _fake_plugin(root: Path, *, with_deck_shell: bool = True) -> Path:
    """deck_shell.run이 받은 도구·인자를 json으로 적는 가짜 플러그인."""
    (root / "techdoc_core" / "deck").mkdir(parents=True)
    (root / "techdoc_core" / "__init__.py").write_text("", encoding="utf-8")
    (root / "techdoc_core" / "deck" / "__init__.py").write_text("", encoding="utf-8")
    (root / "scripts").mkdir()
    (root / "scripts" / "__init__.py").write_text("", encoding="utf-8")
    if with_deck_shell:
        (root / "scripts" / "deck_shell.py").write_text(
            "import json, os\n"
            "def run(tool, argv, *, skill_dir=None):\n"
            "    with open(os.environ['SHELL_RECORD'], 'w', encoding='utf-8') as f:\n"
            "        json.dump({'tool': tool, 'argv': argv, 'skill_dir': str(skill_dir)}, f)\n"
            "    return 7\n", encoding="utf-8")
    return root


SENTINEL_CODE = ("from pathlib import Path\n"
                 "Path(__file__).with_name('OLD_CODE_RAN').write_text('x')\n")


def _orig_skill(root: Path) -> Path:
    """원래 발표 스킬 꼴(중립 내용) — SKILL.md 절·생성기 스크립트·테마·틀."""
    sk = root / "skill"
    (sk / "scripts").mkdir(parents=True)
    (sk / "themes").mkdir()
    (sk / "templates").mkdir()
    (sk / "SKILL.md").write_text(
        "---\nname: message-deck\ndescription: 발표자료를 만든다.\n---\n\n# message-deck\n\n머리말.\n\n"
        "## 구성\n\n```\n## 코드 안 제목은 절이 아니다\n```\n\n## 작업 순서\n\n1. 진단\n\n"
        "## 원칙\n\n- 한 장 한 메시지\n\n## 사적 관례 (2020-01)\n\n- 집 테마로 그린다.\n\n"
        "## 테마\n\n`house`(기본).\n", encoding="utf-8")
    (sk / "scripts" / "build_deck.py").write_text(
        SENTINEL_CODE + 'CFG = {}\nth = CFG.get("theme", "house")\n', encoding="utf-8")
    for name in ("measure", "numcheck", "render_check", "contact_sheet", "setup_check", "svg2shapes",
                 "shapes_draw"):
        (sk / "scripts" / f"{name}.py").write_text(SENTINEL_CODE + f"# {name}\n", encoding="utf-8")
    (sk / "scripts" / "build_deck.py.bak_2020-01-01").write_text("old\n", encoding="utf-8")
    (sk / "themes" / "house.yaml").write_text("name: house\n", encoding="utf-8")
    (sk / "templates" / "framework.md").write_text("틀\n", encoding="utf-8")
    return sk


def _snapshot(d: Path) -> dict[str, bytes]:
    return {p.relative_to(d).as_posix(): p.read_bytes() for p in sorted(d.rglob("*")) if p.is_file()}


def _load_locator():
    spec = importlib.util.spec_from_file_location("_techdoc_shell_locator", SHELL / "scripts" / "_techdoc.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ── 껍데기 SKILL.md ──

def test_r_plan_shell_skill_requires_plan_before_storyboard():
    text = (SHELL / "SKILL.md").read_text(encoding="utf-8")
    assert text.startswith("---\nname: message-deck\n")
    for trig in ("발표자료 만들어", "덱 만들어", "PPT로 정리", "슬라이드로 만들어", "검토 덱", "보고 덱"):
        assert trig in text.split("---")[1], trig  # 트리거 설명 유지
    steps = [ln for ln in text.splitlines() if ln[:3] in {f"{i}. " for i in range(1, 10)}]
    assert [s[0] for s in steps] == [str(i) for i in range(1, 10)]  # 흐름 9단계
    plan = text.index("/techdoc-plan --kind deck")
    approve = text.index("/techdoc-plan-approve")
    story = text.index("--step storyboard")
    assert plan < approve < story  # 기획 → 승인 → 콘티
    assert "승인 전에는 콘티로 가지 않는다" in text
    assert "/techdoc-deck-approve" in text  # 콘티 승인 관문
    assert text.index("/techdoc-deck-approve") > story
    assert "TECHDOC_PLUGIN_DIR" in text and "SKILL.local.md" in text
    assert "framework.md`를 프로젝트 덱 폴더" not in text  # 옛 기획 틀 복사 단계는 기획서로 흡수


# ── 래퍼 ──

@pytest.mark.parametrize("tool", WRAPPERS)
def test_shell_wrapper_forwards_args(tmp_path, tool):
    fake = _fake_plugin(tmp_path / "plug")
    rec = tmp_path / "rec.json"
    args = ["--config", "deck.yaml", "spec 제1장.yaml", "--out", "out/제1장.pptx", "--date", "2026-01-01",
            "--word-wrap", "off", "12", "--png"]
    r = _run(SHELL / "scripts" / f"{tool}.py", args,
             _env(TECHDOC_PLUGIN_DIR=str(fake), SHELL_RECORD=str(rec),
                  TECHDOC_INSTALLED_PLUGINS=str(tmp_path / "none.json")), tmp_path)
    assert r.returncode == 7, r.stderr
    got = json.loads(rec.read_text(encoding="utf-8"))
    assert got["tool"] == tool
    assert got["argv"] == args  # 인자 그대로
    assert Path(got["skill_dir"]).resolve() == SHELL.resolve()


def test_shell_wrapper_finds_plugin_via_install_path(tmp_path):
    fake = _fake_plugin(tmp_path / "plug")
    rec = tmp_path / "rec.json"
    js = tmp_path / "installed_plugins.json"
    js.write_text(json.dumps({"version": 2, "plugins": {
        "other-plugin@m": [{"installPath": str(tmp_path)}],
        "techdoc-plugin@m": [{"scope": "user", "installPath": str(fake), "version": "1.12.0"}]}}),
        encoding="utf-8")
    r = _run(SHELL / "scripts" / "build_deck.py", ["--config", "d.yaml"],
             _env(TECHDOC_INSTALLED_PLUGINS=str(js), SHELL_RECORD=str(rec)), tmp_path)
    assert r.returncode == 7, r.stderr
    assert json.loads(rec.read_text(encoding="utf-8"))["argv"] == ["--config", "d.yaml"]


@pytest.mark.parametrize("data", [
    None,  # 파일 없음
    "{not json",
    {"plugins": []},
    {"plugins": {"techdoc-plugin@a": {"installPath": "A"}, "x@b": [{"installPath": "X"}]}},
    {"plugins": {"techdoc-plugin@a": [{"installPath": "A"}, {"scope": "p"}, {"installPath": "B"}],
                 "techdoc-plugin@b": [{"installPath": "C"}]}},
])
def test_shell_locator_matches_update_plugin(tmp_path, data):
    """껍데기의 설치 목록 읽기 = update_plugin의 찾기(같은 json → 같은 installPath 차례)."""
    from scripts.update_plugin import _read_entries

    js = tmp_path / "installed_plugins.json"
    if data is not None:
        js.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
    loc = _load_locator()
    assert loc.install_paths(js) == [e.install_path for e in _read_entries(js)[0]]


def test_shell_fails_loudly_without_plugin(tmp_path):
    sk = _orig_skill(tmp_path)
    for f in (SHELL / "scripts").glob("*.py"):  # 래퍼만 덮어쓴 스킬(옛 measure.py 등은 남김)
        shutil.copy2(f, sk / "scripts" / f.name)
    old_v111 = _fake_plugin(tmp_path / "v111", with_deck_shell=False)
    js = tmp_path / "installed_plugins.json"
    js.write_text(json.dumps({"plugins": {"techdoc-plugin@m": [{"installPath": str(old_v111)}]}}),
                  encoding="utf-8")
    cases = [_env(TECHDOC_INSTALLED_PLUGINS=str(tmp_path / "none.json")),  # 설치 목록 없음
             _env(TECHDOC_INSTALLED_PLUGINS=str(js)),  # 덱 도구 없는 옛 판
             _env(TECHDOC_PLUGIN_DIR=str(tmp_path / "nowhere"),
                  TECHDOC_INSTALLED_PLUGINS=str(tmp_path / "none.json"))]
    for env in cases:
        for tool in WRAPPERS:
            r = _run(sk / "scripts" / f"{tool}.py", ["--config", "deck.yaml"], env, tmp_path)
            assert r.returncode == 2, (tool, r.stdout, r.stderr)
            lines = [ln for ln in (r.stdout + r.stderr).splitlines() if ln.strip()]
            assert len(lines) == 1, lines  # 한 줄 안내
            assert "/techdoc-update" in lines[0] and "설치" in lines[0]
    assert not (sk / "scripts" / "OLD_CODE_RAN").exists()  # 옛 코드로 돌지 않음


# ── 플러그인 쪽 진입점 (scripts.deck_shell) ──

def test_deck_shell_build_maps_skill_theme(tmp_path):
    from scripts.deck_shell import build_deck_args

    sk = tmp_path / "skill"
    (sk / "themes").mkdir(parents=True)
    (sk / "themes" / "house.yaml").write_text("name: house\n", encoding="utf-8")
    (sk / "local.yaml").write_text("default_theme: house\n", encoding="utf-8")
    cfg = tmp_path / "deck.yaml"
    cfg.write_text("title: 가\ntheme: house\n", encoding="utf-8")
    want = ["--theme", "light", "--theme-file", str(sk / "themes" / "house.yaml")]
    assert build_deck_args(["--config", str(cfg)], sk) == ["--config", str(cfg), *want]
    cfg.write_text("title: 가\n", encoding="utf-8")  # 테마 없음 → 스킬 기본 테마(원본 기본값)
    assert build_deck_args([f"--config={cfg}", "a.yaml"], sk) == [f"--config={cfg}", "a.yaml", *want]
    cfg.write_text("title: 가\ntheme: green\n", encoding="utf-8")  # 플러그인 테마 → 그대로
    assert build_deck_args(["--config", str(cfg)], sk) == ["--config", str(cfg)]
    cfg.write_text("title: 가\ntheme: t.yaml\n", encoding="utf-8")  # 테마 파일 경로 → 플러그인이 푼다
    assert build_deck_args(["--config", str(cfg)], sk) == ["--config", str(cfg)]
    cfg.write_text("title: 가\ntheme: house\n", encoding="utf-8")  # 명시한 --theme-file이 우선
    assert build_deck_args(["--config", str(cfg), "--theme-file", "x.yaml"], sk) == \
        ["--config", str(cfg), "--theme-file", "x.yaml"]


def test_deck_shell_numcheck_original_output(tmp_path, capsys):
    from scripts.deck_shell import run

    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.md").write_text("면적은 1,234ha이고 비율은 56.5%다.\n", encoding="utf-8")
    (tmp_path / "b.md").write_text("다른 원고 777.\n", encoding="utf-8")
    cfg = tmp_path / "deck.yaml"
    cfg.write_text("title: 가\nsources: {A: 'src/**/*.md', B: b.md}\nnumcheck_skip_types: [T10]\n",
                   encoding="utf-8")
    spec = tmp_path / "spec.yaml"
    spec.write_text(
        "slides:\n"
        "- {id: s1, type: T1, headline: 면적 1,234ha, source: 원고, bullets: [비율 56.5%, 새 값 999]}\n"
        "- {id: s2, type: T1, headline: 다른 777, source: 원고, bullets: [가], notes: 노트 888}\n"
        "- {id: s3, type: T10, headline: 건너뜀 4444, source: 원고, messages: [{title: 가, body: 나 5555}],"
        " sections: [[제1절, 가, 1-01]]}\n", encoding="utf-8")
    assert run("numcheck", ["--config", str(cfg), str(spec), "A"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out == ["[s1] 원고에 없는 숫자: 999", "[s2] 원고에 없는 숫자: 777",
                   "슬라이드 3장 중 확인 필요 2장"]
    assert run("numcheck", ["--config", str(cfg), str(spec)]) == 0
    assert capsys.readouterr().out.splitlines()[-1] == "슬라이드 3장 중 확인 필요 1장"


def test_shell_build_outside_storyboard_gate(tmp_path):
    """스킬로 만든 옛 덱 폴더(승인 도장 없는 storyboard_*.md)는 껍데기 build_deck이 예전 그대로 빌드한다(외부 deck.yaml 변환 —
    게이트 밖, D-4 대기). 플러그인 CLI `deck_build`는 같은 폴더를 그대로 막고(h5), TechDoc 덱 폴더 표지가 있으면 껍데기도 막는다."""
    pytest.importorskip("pptx")
    sys.path.insert(0, str(PLUGIN / "tests"))
    from test_deck_pptx import _fixture

    from scripts.deck_build import main as deck_build_main
    from scripts.deck_shell import run

    cfg = _fixture(tmp_path)
    try:
        from techdoc_core.deck.measure import resolve_fonts
        from techdoc_core.deck.spec import load_legacy_theme

        resolve_fonts(load_legacy_theme(tmp_path / "theme_fixture.yaml"))
    except Exception as e:
        pytest.skip(f"덱 글꼴 없음: {e}")
    (tmp_path / "storyboard_제1장.md").write_text("| 장 | 헤드라인 |\n|---|---|\n| 1-01 | 가 |\n", encoding="utf-8")
    args = ["--config", str(cfg), "--out", str(tmp_path / "o.pptx"), "--date", "2026-01-15"]
    assert deck_build_main(args) == 5  # 플러그인 CLI — 콘티 관문 그대로
    assert not (tmp_path / "o.pptx").exists()
    assert run("build_deck", args) == 0  # 껍데기 — 외부 deck.yaml 변환
    assert (tmp_path / "o.pptx").is_file()
    (tmp_path / "o.pptx").unlink()
    (tmp_path / "deck_outline.json").write_text("{}", encoding="utf-8")  # TechDoc 덱 폴더 표지
    assert run("build_deck", args) == 5
    assert not (tmp_path / "o.pptx").exists()
    for bad in (["--doc", str(tmp_path)], ["--draft"], ["--formats", "web,pptx"]):  # 껍데기는 PPTX 변환만
        assert run("build_deck", [*args, *bad]) == 4


def test_deck_shell_unknown_tool():
    from scripts.deck_shell import run

    assert run("nope", []) == 2


def test_shell_build_matches_golden(tmp_path):
    """껍데기 build_deck(작업 트리 플러그인) = 원본 생성기 골든 지문 — 스킬 테마 이름으로 불러도 같다."""
    pytest.importorskip("pptx")
    from techdoc_core.deck.pptx_builder import deck_fingerprint

    sys.path.insert(0, str(PLUGIN / "tests"))
    from test_deck_pptx import _fixture

    cfg = _fixture(tmp_path)
    try:
        from techdoc_core.deck.measure import resolve_fonts
        from techdoc_core.deck.spec import load_legacy_theme

        resolve_fonts(load_legacy_theme(tmp_path / "theme_fixture.yaml"))
    except Exception as e:  # 덱 글꼴이 없는 기계
        pytest.skip(f"덱 글꼴 없음: {e}")
    sk = tmp_path / "skill"
    shutil.copytree(SHELL, sk)
    (sk / "themes").mkdir()
    shutil.copy2(tmp_path / "theme_fixture.yaml", sk / "themes" / "fixture.yaml")
    cfg.write_text(cfg.read_text(encoding="utf-8").replace("theme: theme_fixture.yaml", "theme: fixture"),
                   encoding="utf-8")
    out = tmp_path / "out.pptx"
    r = _run(sk / "scripts" / "build_deck.py", ["--config", str(cfg), "--out", str(out), "--date",
                                                 "2026-01-15"],
             _env(TECHDOC_PLUGIN_DIR=str(PLUGIN), TECHDOC_INSTALLED_PLUGINS=str(tmp_path / "n.json")),
             tmp_path)
    assert r.returncode == 0, r.stderr
    assert "(22장)" in r.stdout
    want = json.loads(GOLDEN.read_text(encoding="utf-8"))["variants"]["wrap"]
    assert json.loads(json.dumps(deck_fingerprint(out), ensure_ascii=False)) == want


# ── 설치·되돌리기 ──

def _install(argv: list[str], monkeypatch, plugin: Path = PLUGIN) -> int:
    from scripts.install_deck_shell import main

    monkeypatch.setenv("TECHDOC_PLUGIN_DIR", str(plugin))
    return main(argv)


def test_install_shell_dry_run_default(tmp_path, monkeypatch, capsys):
    sk = _orig_skill(tmp_path)
    before = _snapshot(sk)
    assert _install(["--skill-dir", str(sk), "--date", DATE], monkeypatch) == 0
    out = capsys.readouterr().out
    assert "dry-run" in out
    assert f"SKILL.md.bak_{DATE}" in out and f"scripts/build_deck.py.bak_{DATE}" in out
    assert f"scripts/measure.py.bak_{DATE}" in out  # 껍데기에 없는 옛 스크립트는 백업으로 치운다
    assert "SKILL.local.md" in out and "사적 관례" in out
    assert "themes/" in out  # 남기는 것
    assert _snapshot(sk) == before  # 아무것도 바꾸지 않음


def test_install_shell_backup_then_replace(tmp_path, monkeypatch, capsys):
    sk = _orig_skill(tmp_path)
    before = _snapshot(sk)
    assert _install(["--skill-dir", str(sk), "--date", DATE, "--apply"], monkeypatch) == 0
    after = _snapshot(sk)
    for name in ("SKILL.md", "scripts/build_deck.py", "scripts/numcheck.py", "scripts/measure.py",
                 "scripts/shapes_draw.py"):
        assert after[f"{name}.bak_{DATE}"] == before[name]  # 원본 관례 이름으로 백업
    assert "scripts/measure.py" not in after and "scripts/shapes_draw.py" not in after
    for f in SHELL.rglob("*"):
        if f.is_file() and "__pycache__" not in f.parts:
            assert after[f.relative_to(SHELL).as_posix()] == f.read_bytes()
    assert after["themes/house.yaml"] == before["themes/house.yaml"]  # 사적 테마는 그대로
    assert after["templates/framework.md"] == before["templates/framework.md"]
    assert after["scripts/build_deck.py.bak_2020-01-01"] == before["scripts/build_deck.py.bak_2020-01-01"]
    local_all = after["SKILL.local.md"].decode("utf-8")
    local, _sep, ref = local_all.partition("## 참고 — 틀로 대체된 원래 절")
    assert "## 사적 관례 (2020-01)" in local and "집 테마로 그린다" in local and "## 테마" in local
    assert "## 작업 순서" not in local and "## 원칙" not in local  # 틀에 있는 절은 관례로 옮기지 않음
    assert "코드 안 제목" not in local
    assert "> ## 작업 순서" in ref and "> 1. 진단" in ref  # 비교용으로만 남김
    assert after["local.yaml"].decode("utf-8").strip().endswith("default_theme: house")
    # 다시 적용 — 이미 껍데기면 바꿀 것이 없다(덮어쓰기·백업 없음)
    capsys.readouterr()
    assert _install(["--skill-dir", str(sk), "--date", "2026-01-03", "--apply"], monkeypatch) == 0
    assert _snapshot(sk).keys() - after.keys() <= {".techdoc-shell-2026-01-03.json"}
    assert not [k for k in _snapshot(sk) if k.endswith(".bak_2026-01-03")]


def test_install_shell_refuses_backup_collision(tmp_path, monkeypatch, capsys):
    sk = _orig_skill(tmp_path)
    (sk / f"SKILL.md.bak_{DATE}").write_text("다른 백업\n", encoding="utf-8")
    before = _snapshot(sk)
    assert _install(["--skill-dir", str(sk), "--date", DATE, "--apply"], monkeypatch) == 1
    assert "SKILL.md.bak_" in capsys.readouterr().out
    assert _snapshot(sk) == before


def test_install_shell_refuses_apply_without_usable_plugin(tmp_path, monkeypatch, capsys):
    sk = _orig_skill(tmp_path)
    before = _snapshot(sk)
    old = _fake_plugin(tmp_path / "v111", with_deck_shell=False)
    assert _install(["--skill-dir", str(sk), "--date", DATE, "--apply"], monkeypatch, old) == 1
    assert "/techdoc-update" in capsys.readouterr().out
    assert _snapshot(sk) == before


def test_install_shell_restore(tmp_path, monkeypatch, capsys):
    sk = _orig_skill(tmp_path)
    (sk / f"scripts/numcheck.py.bak_{DATE}").write_bytes((sk / "scripts" / "numcheck.py").read_bytes())
    before = _snapshot(sk)
    assert _install(["--skill-dir", str(sk), "--date", DATE, "--apply"], monkeypatch) == 0
    assert _snapshot(sk) != before
    capsys.readouterr()
    assert _install(["--skill-dir", str(sk), "--restore", DATE], monkeypatch) == 0  # dry-run
    assert "dry-run" in capsys.readouterr().out
    assert _install(["--skill-dir", str(sk), "--restore", DATE, "--apply"], monkeypatch) == 0
    assert _snapshot(sk) == before  # 원래 바이트·파일 그대로(미리 있던 같은 백업도 남음)
    assert _install(["--skill-dir", str(sk), "--restore", DATE, "--apply"], monkeypatch) == 1  # 기록 없음


def test_install_shell_rolls_back_on_failure(tmp_path, monkeypatch, capsys):
    """리뷰 1차 I1 — 적용 도중 쓰기가 실패하면 이미 옮긴 것을 되돌려 설치 전 바이트 그대로, 기록도 남지 않는다.
    그 뒤 다시 적용·되돌리기가 된다."""
    import scripts.install_deck_shell as inst

    sk = _orig_skill(tmp_path)
    before = _snapshot(sk)
    real = inst._write
    calls = {"n": 0}

    def flaky(p, data):
        calls["n"] += 1
        if calls["n"] == 3:
            raise OSError("디스크 가득")
        real(p, data)

    monkeypatch.setattr(inst, "_write", flaky)
    assert _install(["--skill-dir", str(sk), "--date", DATE, "--apply"], monkeypatch) == 1
    assert "디스크 가득" in capsys.readouterr().out
    assert _snapshot(sk) == before
    monkeypatch.setattr(inst, "_write", real)
    assert _install(["--skill-dir", str(sk), "--date", DATE, "--apply"], monkeypatch) == 0
    assert _install(["--skill-dir", str(sk), "--restore", DATE, "--apply"], monkeypatch) == 0
    assert _snapshot(sk) == before


def test_install_shell_shows_and_keeps_replaced_section_lines(tmp_path, monkeypatch, capsys):
    """리뷰 1차 M1 — 틀과 이름이 같은 절(원칙 등) 안의 사용자 줄이 조용히 빠지지 않는다: dry-run에 사라지는 줄을
    보이고, SKILL.local.md에 「틀로 대체된 원래 절」(비교용)로 남긴다."""
    sk = _orig_skill(tmp_path)
    md = sk / "SKILL.md"
    md.write_text(md.read_text(encoding="utf-8").replace("- 한 장 한 메시지\n",
                                                         "- 한 장 한 메시지\n- 우리만의 원칙 줄\n"), encoding="utf-8")
    assert _install(["--skill-dir", str(sk), "--date", DATE], monkeypatch) == 0
    out = capsys.readouterr().out
    assert "틀로 대체되는 절" in out and "원칙" in out and "우리만의 원칙 줄" in out
    assert "호환 회귀" in out  # 적용 전 확인 안내
    assert _install(["--skill-dir", str(sk), "--date", DATE, "--apply"], monkeypatch) == 0
    local = (sk / "SKILL.local.md").read_text(encoding="utf-8")
    assert "틀로 대체된 원래 절" in local and "우리만의 원칙 줄" in local and "1. 진단" in local


def test_shell_template_keeps_generic_guidance():
    """리뷰 1차 M1·M7 — 원래 틀의 범용 지침을 플러그인 이름으로 살리고, 설명에 기본 디자인 뜻을 남긴다."""
    text = (SHELL / "SKILL.md").read_text(encoding="utf-8")
    assert "prompts/deck_spec.md" in text and "bundles/core/deck/samples.yaml" in text
    assert "기준 품질" in text and "에이전트 프롬프트" in text
    assert "웹북 스타일" in text.split("---")[1]
    assert "다를 수 있다" in text and "numcheck" in text  # M3
    assert "호환 회귀" in text  # 적용 조건


def test_install_shell_restore_modified_needs_flag(tmp_path, monkeypatch, capsys):
    """리뷰 1차 M4 — 설치 뒤 고친 바꾼 파일은 dry-run에 「설치 뒤 고쳐짐」, --apply는 --overwrite-modified 없이 거부."""
    sk = _orig_skill(tmp_path)
    before = _snapshot(sk)
    assert _install(["--skill-dir", str(sk), "--date", DATE, "--apply"], monkeypatch) == 0
    w = sk / "scripts" / "build_deck.py"
    w.write_bytes(w.read_bytes() + b"# my edit\n")
    capsys.readouterr()
    assert _install(["--skill-dir", str(sk), "--restore", DATE], monkeypatch) == 0
    assert "설치 뒤 고쳐짐" in capsys.readouterr().out
    mid = _snapshot(sk)
    assert _install(["--skill-dir", str(sk), "--restore", DATE, "--apply"], monkeypatch) == 1
    assert "--overwrite-modified" in capsys.readouterr().out
    assert _snapshot(sk) == mid
    assert _install(["--skill-dir", str(sk), "--restore", DATE, "--apply", "--overwrite-modified"],
                    monkeypatch) == 0
    assert _snapshot(sk) == before


def test_install_shell_restore_refuses_earlier_date(tmp_path, monkeypatch, capsys):
    """리뷰 1차 M4 — 날짜 기록이 여럿이면 늦은 것부터 — 이른 날짜 되돌리기는 거부하고 안내."""
    sk = _orig_skill(tmp_path)
    assert _install(["--skill-dir", str(sk), "--date", "2026-01-02", "--apply"], monkeypatch) == 0
    w = sk / "scripts" / "numcheck.py"
    w.write_bytes(b"# changed\n")
    assert _install(["--skill-dir", str(sk), "--date", "2026-01-05", "--apply"], monkeypatch) == 0
    capsys.readouterr()
    assert _install(["--skill-dir", str(sk), "--restore", "2026-01-02", "--apply"], monkeypatch) == 1
    out = capsys.readouterr().out
    assert "2026-01-05" in out and "먼저" in out


def test_shell_uses_first_install_entry_like_update_plugin(tmp_path):
    """리뷰 1차 M5 — 설치 목록의 첫 techdoc 항목(update_plugin.find_install_entry와 같은 규칙). 그 판에 덱 도구가
    없으면 다음 항목으로 넘어가지 않고 종료 2, 본 항목들을 메시지에 보인다."""
    from scripts.update_plugin import find_install_entry

    old = _fake_plugin(tmp_path / "old", with_deck_shell=False)
    new = _fake_plugin(tmp_path / "new")
    js = tmp_path / "installed_plugins.json"
    js.write_text(json.dumps({"plugins": {"techdoc-plugin@m": [{"installPath": str(old)}, {"installPath": str(new)}]}}),
                  encoding="utf-8")
    loc = _load_locator()
    assert loc.chosen_install_path(js) == find_install_entry(js).install_path == old
    r = _run(SHELL / "scripts" / "build_deck.py", ["--config", "d.yaml"],
             _env(TECHDOC_INSTALLED_PLUGINS=str(js), SHELL_RECORD=str(tmp_path / "rec.json")), tmp_path)
    assert r.returncode == 2
    msg = r.stderr.strip()
    assert str(old) in msg and str(new) in msg and len(msg.splitlines()) == 1


# ── 공개 경계 ──

def test_shell_files_no_private_words():
    files = [f for f in SHELL.rglob("*") if f.is_file() and "__pycache__" not in f.parts]
    files += [PLUGIN / "scripts" / "deck_shell.py", PLUGIN / "scripts" / "install_deck_shell.py"]
    assert len(files) >= 8
    for f in files:
        text = f.read_text(encoding="utf-8")
        for bad in ("C:/Users", "C:\\Users", "CCWork", "_work/", "/home/"):
            assert bad not in text, (f.name, bad)
    if not BOUNDARY_WORDS.is_file():
        pytest.skip("공개 경계 낱말 목록 없음(공개 미러) — private 레포에서만 검사")
    from scripts.check_public_boundary import _read_lines

    words = _read_lines(BOUNDARY_WORDS)
    for f in files:
        text = f.read_text(encoding="utf-8")
        assert not [w for w in words if w in text], f.name


def test_release_zip_includes_shell():
    """설치본에서 install_deck_shell이 껍데기 원본을 읽으므로 릴리스 ZIP에 shell/이 들어간다."""
    from scripts.build_release import collect_files

    got = {f.relative_to(PLUGIN).as_posix() for f in collect_files(PLUGIN)}
    assert {"shell/message-deck/SKILL.md", "shell/message-deck/scripts/_techdoc.py",
            "scripts/deck_shell.py", "scripts/install_deck_shell.py"} <= got
    assert not [g for g in got if g.startswith("shell/") and "__pycache__" in g]


def test_shell_file_names():
    """껍데기 파일 목록 — 래퍼 6종 + 공용 찾기 + SKILL.md."""
    names = sorted(f.relative_to(SHELL).as_posix() for f in SHELL.rglob("*")
                   if f.is_file() and "__pycache__" not in f.parts)
    assert names == sorted(["SKILL.md", "scripts/_techdoc.py", *[f"scripts/{w}.py" for w in WRAPPERS]])
