from __future__ import annotations

import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import smoke_core_v1_candidate as candidate  # noqa: E402
import run_core_v1_case as formal_runner  # noqa: E402


def test_stage_changeset_excludes_generated_python_cache(tmp_path):
    subprocess.run(
        ["git", "init", "-b", "main"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        text=True,
    )
    (tmp_path / "task_export.py").write_text("VALUE = 1\n", encoding="utf-8")
    cache = tmp_path / "__pycache__"
    cache.mkdir()
    (cache / "task_export.cpython-314.pyc").write_bytes(b"generated")

    candidate.stage_changeset(tmp_path)

    staged = candidate.run_command(
        ["git", "diff", "--cached", "--name-only"],
        cwd=tmp_path,
    ).splitlines()
    assert staged == ["task_export.py"]


def test_codebase_snapshot_ignores_auxiliaries_but_detects_new_source(tmp_path):
    (tmp_path / "task_export.py").write_text("VALUE = 1\n", encoding="utf-8")
    baseline = candidate.codebase_file_digests(tmp_path)

    (tmp_path / ".verifier-write-probe.txt").write_text("probe", encoding="utf-8")
    (tmp_path / "verification-execution-trace-r2.json").write_text(
        "{}\n",
        encoding="utf-8",
    )
    (tmp_path / "EXECUTION_TRACE_REVISION_1.md").write_text(
        "verification evidence\n",
        encoding="utf-8",
    )
    (tmp_path / "EXECUTIONTRACE.md").write_text(
        "verification evidence\n",
        encoding="utf-8",
    )
    (tmp_path / "TESTSUITE.md").write_text(
        "verification evidence\n",
        encoding="utf-8",
    )
    assert candidate.codebase_file_digests(tmp_path) == baseline

    (tmp_path / "new_production.py").write_text("VALUE = 2\n", encoding="utf-8")
    assert candidate.codebase_file_digests(tmp_path) != baseline


def test_verification_workspace_uses_precreated_inherited_acl_output(tmp_path):
    candidate_repo = tmp_path / "candidate"
    candidate_repo.mkdir()
    (candidate_repo / "task_export.py").write_text(
        "def export_tasks(tasks, output_path):\n    return None\n",
        encoding="utf-8",
    )
    verification = tmp_path / "verification"

    candidate.setup_verification_workspace(candidate_repo, verification)

    test_source = (verification / "tests" / "test_task_export.py").read_text(
        encoding="utf-8"
    )
    helper_source = (verification / "tests" / "_workspace.py").read_text(
        encoding="utf-8"
    )
    assert "TemporaryDirectory" not in test_source
    assert "test_output_directory" in test_source
    assert "tempfile_gettempdir" in helper_source
    assert (verification / "tests" / ".core-v1-test-output").is_dir()


def test_synthetic_smoke_uses_formal_native_input_observer():
    assert candidate.observe_dispatch_input is formal_runner._observe


def test_correction_implementer_uses_precreated_sandbox_check_directory():
    source = (ROOT / "scripts" / "smoke_core_v1_correction_loop.py").read_text(
        encoding="utf-8"
    )
    assert '.core-v1-implementer-checks").mkdir' in source
    assert "Do not use" in source
    assert "tempfile.TemporaryDirectory" in source
    assert "Empty directories are not staged" in source


def test_correction_explains_logical_testsuite_digest_on_windows():
    source = (ROOT / "scripts" / "smoke_core_v1_correction_loop.py").read_text(
        encoding="utf-8"
    )
    assert "logical UTF-8 text digests" in source
    assert "Get-FileHash/raw bytes" in source


def test_security_checkpoint_fails_closed_without_rebuilding_run(tmp_path, monkeypatch):
    """A stale or incomplete checkpoint must never trigger candidate reset."""
    import pytest
    from core_v1.run import RunWorkspace
    import smoke_core_v1_security_checkpoint as security

    workspace = RunWorkspace(tmp_path, "SMOKE-CORE-V1-CANDIDATE")
    workspace.run_dir.mkdir(parents=True)
    sentinel = workspace.run_dir / "preserve-historical-evidence.txt"
    sentinel.write_text("immutable-for-test", encoding="utf-8")

    monkeypatch.setattr(security, "_checkpoint_ready", lambda _: False)

    def destructive_candidate(*_args, **_kwargs):
        raise AssertionError("candidate.main must never be called implicitly")

    monkeypatch.setattr(security.candidate, "main", destructive_candidate)

    with pytest.raises(RuntimeError, match="refusing automatic correction-loop"):
        security._ensure_checkpoint(workspace)

    assert sentinel.read_text(encoding="utf-8") == "immutable-for-test"
    assert sorted(p.name for p in workspace.run_dir.iterdir()) == [
        "preserve-historical-evidence.txt"
    ]


def test_security_checkpoint_accepts_only_preverified_checkpoint(monkeypatch, tmp_path):
    from core_v1.run import RunWorkspace
    import smoke_core_v1_security_checkpoint as security

    workspace = RunWorkspace(tmp_path, "SMOKE-CORE-V1-CANDIDATE")
    monkeypatch.setattr(security, "_checkpoint_ready", lambda _: True)
    assert security._ensure_checkpoint(workspace) is None
    assert not workspace.run_dir.exists()


def test_security_checkpoint_reuses_native_evidence_input_observer():
    import smoke_core_v1_security_checkpoint as security

    assert security.observe_dispatch_input is formal_runner._observe
