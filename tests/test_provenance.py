from core_v1.provenance import framework_provenance


def test_framework_provenance_records_effective_head_and_dirty_diff(tmp_path):
    import subprocess

    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.invalid"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=tmp_path, check=True)
    (tmp_path / "AGENTS.md").write_text("baseline", encoding="utf-8")
    subprocess.run(["git", "add", "AGENTS.md"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-qm", "base"], cwd=tmp_path, check=True)
    (tmp_path / "AGENTS.md").write_text("changed", encoding="utf-8")

    result = framework_provenance(tmp_path, base_commit="declared-base", configuration_variant="test")

    assert result["framework_base_commit"] == "declared-base"
    assert result["framework_effective_head"]
    assert result["working_tree_clean_at_start"] is False
    assert result["working_tree_diff_sha256"].startswith("sha256:")
    assert result["configuration_variant"] == "test"
    assert "AGENTS.md" in result["instruction_file_digests"]
