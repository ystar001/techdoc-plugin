"""qc 종료 코드 — 설정 오류는 4 (v1.12-f1, v1.11-c 리뷰)."""
import pytest

from scripts.qc import main as qc_main
from techdoc_core.qc.config import ConfigError, load_config


def _bad(tmp_path, text="narration: 엉터리\n"):
    (tmp_path / "techdoc.project.yaml").write_text(text, encoding="utf-8")
    return tmp_path


def test_config_error_exit_4_not_1(tmp_path, capsys):
    assert qc_main([str(_bad(tmp_path))]) == 4
    assert not (tmp_path / "output" / "qc_report.json").exists()


def test_config_error_message_one_line(tmp_path, capsys):
    qc_main([str(_bad(tmp_path))])
    out = capsys.readouterr()
    text = (out.out + out.err).strip()
    assert "Traceback" not in text
    assert len(text.splitlines()) == 1
    assert "techdoc.project.yaml" in text and "narration" in text


def test_yaml_syntax_error_exit_4(tmp_path, capsys):
    assert qc_main([str(_bad(tmp_path, "kind: [열림\n"))]) == 4
    assert len((capsys.readouterr().out).strip().splitlines()) == 1


def test_top_level_not_mapping_exit_4(tmp_path):
    assert qc_main([str(_bad(tmp_path, "- 목록\n- 이다\n"))]) == 4


def test_config_error_is_value_error(tmp_path):
    _bad(tmp_path)
    with pytest.raises(ValueError):  # 기존 호출자(render의 ValueError 처리)와 호환
        load_config(tmp_path)
    with pytest.raises(ConfigError):
        load_config(tmp_path)


def test_other_codes_unchanged(tmp_path):
    assert qc_main(["--selftest", str(tmp_path)]) == 0
