"""v1.14 Task 7 — V-108 검토 파일 이름: 도메인마다 따로, 옛 이름도 읽는다."""
import json

from techdoc_core.review_paths import (
    REVISION_LOG,
    domain_review_path,
    find_domain_review,
    read_revision_log,
    revision_log_files,
)


def test_domain_review_path_per_domain(tmp_path):
    assert domain_review_path(tmp_path, "tech") == tmp_path / "domain_review_tech.json"
    assert domain_review_path(tmp_path, "market").name == "domain_review_market.json"


def test_find_review_prefers_new_then_legacy(tmp_path):
    assert find_domain_review(tmp_path, "tech") is None
    legacy = tmp_path / "domain_review.json"
    legacy.write_text("{}", encoding="utf-8")
    assert find_domain_review(tmp_path, "tech") == legacy
    new = tmp_path / "domain_review_tech.json"
    new.write_text("{}", encoding="utf-8")
    assert find_domain_review(tmp_path, "tech") == new
    # 다른 도메인은 새 이름이 없으니 옛 이름
    assert find_domain_review(tmp_path, "policy") == legacy


def test_revision_log_reads_legacy(tmp_path):
    assert REVISION_LOG == "revision_log.jsonl"
    assert revision_log_files(tmp_path) == []
    (tmp_path / "revision_log.json").write_text(
        json.dumps({"domain": "tech", "revisions": [1]}) + "\n"
        + json.dumps({"domain": "market", "revisions": []}) + "\n", encoding="utf-8")
    (tmp_path / REVISION_LOG).write_text(
        json.dumps({"domain": "policy", "revisions": [2]}) + "\n", encoding="utf-8")
    files = revision_log_files(tmp_path)
    assert [f.name for f in files] == ["revision_log.json", "revision_log.jsonl"]
    assert [e["domain"] for e in read_revision_log(tmp_path)] == ["tech", "market", "policy"]


def test_revision_log_legacy_json_list(tmp_path):
    (tmp_path / "revision_log.json").write_text(
        json.dumps([{"domain": "tech"}, {"domain": "market"}]), encoding="utf-8")
    assert [e["domain"] for e in read_revision_log(tmp_path)] == ["tech", "market"]
