from core_v1.gitops import staged_patch, stage_changeset, tree_snapshot


def test_tree_snapshot_ignores_python_cache(tmp_path):
    (tmp_path / "a.txt").write_text("x", encoding="utf-8")
    cache = tmp_path / "__pycache__"
    cache.mkdir()
    (cache / "x.pyc").write_bytes(b"x")
    snapshot = tree_snapshot(tmp_path)
    assert "a.txt" in snapshot
    assert not any("__pycache__" in name for name in snapshot)


def test_changeset_reconstruction_preserves_added_deleted_and_binary_files(tmp_path):
    import subprocess

    from core_v1.gitops import validate_changeset_reconstructibility
    from core_v1.storage import sha256_text

    repo = tmp_path / "candidate"
    repo.mkdir()

    def git(*args):
        return subprocess.check_output(
            ["git", *args], cwd=repo, text=True
        ).strip()

    git("init")
    git("config", "user.email", "ci@example.invalid")
    git("config", "user.name", "CI")
    (repo / "deleted.txt").write_text("remove me\\n", encoding="utf-8")
    (repo / "modified.txt").write_text("before\\n", encoding="utf-8")
    git("add", "-A")
    git("commit", "-m", "base")
    base_sha = git("rev-parse", "HEAD")

    (repo / "deleted.txt").unlink()
    (repo / "modified.txt").write_text("after\\n", encoding="utf-8")
    (repo / "added.txt").write_text("new file\\n", encoding="utf-8")
    (repo / "binary.bin").write_bytes(bytes([0, 255, 10, 129, 0]))
    stage_changeset(repo)
    patch = staged_patch(repo, base_sha=base_sha)
    assert "added.txt" in patch and "binary.bin" in patch
    patch_file = tmp_path / "candidate.patch"
    patch_file.write_text(patch, encoding="utf-8")

    digest = validate_changeset_reconstructibility(
        candidate_repo=repo,
        reconstruction_workspace=tmp_path / "reconstruction",
        patch_path=patch_file,
        base_sha=base_sha,
        expected_digest=sha256_text(patch),
    )
    assert digest == sha256_text(patch)



def test_changeset_reconstruction_accepts_windows_crlf_patch(tmp_path):
    """Windows Path.write_text converts Git LF diffs to CRLF by default.

    This also exercises binary changes and files with no final newline.
    """
    import subprocess

    from core_v1.gitops import validate_changeset_reconstructibility
    from core_v1.storage import sha256_text

    repo = tmp_path / "candidate"
    repo.mkdir()

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=repo, text=True).strip()

    git("init")
    git("config", "user.email", "ci@example.invalid")
    git("config", "user.name", "CI")
    (repo / "before.txt").write_text("old", encoding="utf-8")
    git("add", "-A")
    git("commit", "-m", "base")
    base_sha = git("rev-parse", "HEAD")

    (repo / "before.txt").write_text("new", encoding="utf-8")
    (repo / "added.txt").write_text("added", encoding="utf-8")
    (repo / "binary.bin").write_bytes(bytes([0, 255, 10, 129, 0]))
    stage_changeset(repo)
    patch = staged_patch(repo, base_sha=base_sha)

    patch_file = tmp_path / "windows.patch"
    # Match the exact CRLF conversion responsible for the reported
    # "git diff header lacks filename information" on Windows.
    patch_file.write_bytes(patch.replace("\n", "\r\n").encode("utf-8"))
    digest = validate_changeset_reconstructibility(
        candidate_repo=repo,
        reconstruction_workspace=tmp_path / "reconstruction",
        patch_path=patch_file,
        base_sha=base_sha,
        expected_digest=sha256_text(patch),
    )
    assert digest == sha256_text(patch)
