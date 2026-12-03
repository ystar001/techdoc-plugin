"""v1.12.1 Task 7 — `/techdoc-new`: 플러그인 규약대로 새 프로젝트 폴더 만들기 (사용자 요청 2026-12-03, 결정 E40).

시험은 임시 폴더에서만 만든다(실제 작업 폴더에는 만들지 않는다).
"""
from __future__ import annotations

import yaml

from scripts import new_project as np_cli
from techdoc_core.qc.config import PLUGIN_ROOT, find_output_dir, load_config


def _files(root):
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())


def test_new_project_creates_layout(tmp_path, capsys):
    proj = tmp_path / "분야" / "새문서"
    assert np_cli.main([str(proj), "--title", "노지 관수 기술 보고서"]) == 0
    assert _files(proj) == ["CLAUDE.md", "output/plan/기획서.md", "techdoc.project.yaml"]
    claude = (proj / "CLAUDE.md").read_text(encoding="utf-8")
    assert claude.startswith("# 노지 관수 기술 보고서")
    assert "## 프로젝트 고유 사항" in claude and "tech_report" in claude
    assert "<" not in claude and "$" not in claude  # 꺾쇠 자리표시·채우지 않은 틀 자리 없음
    cfg = yaml.safe_load((proj / "techdoc.project.yaml").read_text(encoding="utf-8"))
    assert cfg["schema"] == "techdoc-project/1" and cfg["kind"] == "tech_report"
    assert cfg["paths"]["cards"] == "output/cards"
    plan = (proj / "output" / "plan" / "기획서.md").read_text(encoding="utf-8")
    assert plan.splitlines()[0] == "# 노지 관수 기술 보고서"
    assert "- 기획서 형식: techdoc-plan/1" in plan and "## 1. 목적" in plan
    out = capsys.readouterr().out
    assert f'/techdoc-plan "노지 관수 기술 보고서" -o "{(proj / "output").resolve()}"' in out
    assert "새 Claude Code 세션" in out
    # 제목을 안 주면 폴더 이름
    other = tmp_path / "둘째"
    assert np_cli.main([str(other)]) == 0
    assert (other / "CLAUDE.md").read_text(encoding="utf-8").startswith("# 둘째")


def test_new_project_refuses_existing(tmp_path, capsys):
    proj = tmp_path / "있음"
    proj.mkdir()
    (proj / "메모.txt").write_text("사용자 메모", encoding="utf-8")
    before = _files(proj)
    capsys.readouterr()
    assert np_cli.main([str(proj)]) == 1
    assert _files(proj) == before  # 덮어쓰기·더하기 0
    assert (proj / "메모.txt").read_text(encoding="utf-8") == "사용자 메모"
    err = capsys.readouterr().err
    assert "이미 있음" in err and "메모.txt" in err


def test_new_project_dry_run_writes_nothing(tmp_path, capsys):
    proj = tmp_path / "미리보기"
    assert np_cli.main([str(proj), "--dry-run"]) == 0
    assert not proj.exists()
    out = capsys.readouterr().out
    for name in ("CLAUDE.md", "techdoc.project.yaml", "기획서.md"):
        assert name in out


def test_new_project_kind_defaults_from_bundle(tmp_path, capsys):
    proj = tmp_path / "방법론"
    assert np_cli.main([str(proj), "--kind", "methodology"]) == 0
    cfg = yaml.safe_load((proj / "techdoc.project.yaml").read_text(encoding="utf-8"))
    assert cfg["kind"] == "methodology"
    kind = yaml.safe_load((PLUGIN_ROOT / "bundles" / "kinds" / "methodology" / "kind.yaml")
                          .read_text(encoding="utf-8"))
    desc = " ".join(str(kind["description"]).split())
    assert desc[:20] in " ".join((proj / "CLAUDE.md").read_text(encoding="utf-8").split())
    assert load_config(proj).kind == "methodology"
    capsys.readouterr()
    bad = tmp_path / "모름"
    assert np_cli.main([str(bad), "--kind", "novel"]) == 4
    assert not bad.exists()
    err = capsys.readouterr().err
    assert "methodology" in err and "tech_report" in err


def test_new_project_refuses_plugin_dir(tmp_path, capsys):
    inside = PLUGIN_ROOT / "output" / "새문서"
    assert np_cli.main([str(inside)]) == 4
    assert not inside.exists()
    assert "플러그인 설치 폴더" in capsys.readouterr().err
    # 상대 경로는 받지 않는다(플러그인 폴더에서 돌므로 그리로 풀린다)
    assert np_cli.main(["상대/경로"]) == 4


def test_new_project_parent_claude_ref_relative(tmp_path):
    area = tmp_path / "작업"
    area.mkdir()
    (area / "CLAUDE.md").write_text("# 공통 규율\n", encoding="utf-8")
    (area / "plugin_findings.md").write_text("# findings\n", encoding="utf-8")
    proj = area / "분야" / "문서"
    assert np_cli.main([str(proj)]) == 0
    claude = (proj / "CLAUDE.md").read_text(encoding="utf-8")
    assert "`../../CLAUDE.md`" in claude
    assert claude.rstrip().endswith("(Claude Code가 native로 자동 로드).")
    # 상위에 CLAUDE.md가 없으면 참조 줄 없음(찾기를 tmp_path에서 멈춤)
    lone = tmp_path / "홀로" / "문서"
    assert np_cli.make_project(lone, title="홀로", kind="tech_report", stop_at=tmp_path).created
    assert "CLAUDE.md` 참조" not in (lone / "CLAUDE.md").read_text(encoding="utf-8")
    # 피드백 안내 — 상위 plugin_findings.md 경로
    res = np_cli.make_project(area / "셋째", title="셋째", kind="tech_report", stop_at=tmp_path)
    assert any("plugin_findings.md" in ln and str((area / "plugin_findings.md").resolve()) in ln
               for ln in res.next_lines)


def test_new_project_output_found_by_qc(tmp_path):
    proj = tmp_path / "찾기"
    assert np_cli.main([str(proj)]) == 0
    out, _tried, many = find_output_dir(proj)
    assert out == proj / "output" and not many
    cfg = load_config(proj)
    assert cfg.paths.cards == proj / "output" / "cards"
