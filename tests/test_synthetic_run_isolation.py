"""No Codex agent is started by these isolated synthetic-stage regression tests."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from smoke_core_v1_run_identity import (  # noqa: E402
    BASELINE_SHA_ENV,
    RUN_ID_ENV,
    assert_run_baseline,
    candidate_feature_id,
    configured_run_id,
    require_frozen_head,
    require_selected_run_id,
    reserve_new_run_dir,
    validate_run_id,
)
from core_v1.run import RunWorkspace  # noqa: E402


NEW_ID = "SMOKE-CORE-V1-SECURITY-20261114-01"
SHA = "a" * 40


def test_unique_run_id_propagates_to_feature_and_rejects_invalid_values(monkeypatch):
    monkeypatch.delenv(RUN_ID_ENV, raising=False)
    assert configured_run_id() == "SMOKE-CORE-V1-CANDIDATE"
    assert candidate_feature_id("SMOKE-CORE-V1-CANDIDATE") == "SYNTH-CANDIDATE"
    assert validate_run_id(NEW_ID) == NEW_ID
    assert candidate_feature_id(NEW_ID) == "SYNTH-CANDIDATE-20261114-01"

    monkeypatch.setenv(RUN_ID_ENV, NEW_ID)
    assert configured_run_id() == NEW_ID
    assert require_selected_run_id(NEW_ID) == NEW_ID
    with pytest.raises(RuntimeError, match="changed after module import"):
        require_selected_run_id("SMOKE-CORE-V1-SECURITY-20261114-02")

    for invalid in (
        "", "SMOKE-CORE-V1-CANDIDATE", "../old-run",
        "SMOKE-CORE-V1-SECURITY-20261114-01/../../old",
        "SMOKE-CORE-V1-SECURITY-20261314-01",
        "SMOKE-CORE-V1-SECURITY-20260230-01",
        "SMOKE-CORE-V1-SECURITY-20261114-1",
        "SMOKE-CORE-V1-SECURITY-20261114-01 ",
        "SMOKE-CORE-V1-SECURITY-20261114-01\\other",
    ):
        with pytest.raises(ValueError):
            validate_run_id(invalid)


def test_synthetic_stage_requires_explicit_run_id_and_frozen_sha(monkeypatch):
    monkeypatch.delenv(RUN_ID_ENV, raising=False)
    monkeypatch.delenv(BASELINE_SHA_ENV, raising=False)
    with pytest.raises(RuntimeError, match=RUN_ID_ENV):
        require_selected_run_id(NEW_ID)
    with pytest.raises(RuntimeError, match=BASELINE_SHA_ENV):
        require_frozen_head(SHA)
    monkeypatch.setenv(RUN_ID_ENV, NEW_ID)
    monkeypatch.setenv(BASELINE_SHA_ENV, SHA)
    assert require_frozen_head(SHA) == SHA
    with pytest.raises(RuntimeError, match="unfrozen or changed"):
        require_frozen_head("b" * 40)
    monkeypatch.setenv(BASELINE_SHA_ENV, "not-a-sha")
    with pytest.raises(RuntimeError):
        require_frozen_head(SHA)


def test_reservation_refuses_existing_or_historical_run_without_mutation(
    tmp_path, monkeypatch
):
    monkeypatch.setenv(RUN_ID_ENV, NEW_ID)
    root = tmp_path
    historical = root / ".framework" / "runs" / (
        "SMOKE-CORE-V1-CANDIDATE-correction-loop-pass-20261113-132430"
    )
    historical.mkdir(parents=True)
    sentinel = historical / "raw-appserver-events.jsonl"
    sentinel.write_bytes(b"preserved historical bytes")
    workspace = RunWorkspace(root, NEW_ID)
    assert reserve_new_run_dir(workspace) == workspace.run_dir
    checkpoint = workspace.run_dir / "evidence-sentinel"
    checkpoint.write_bytes(b"cannot overwrite")
    with pytest.raises(RuntimeError, match="refusing overwrite"):
        reserve_new_run_dir(workspace)
    assert checkpoint.read_bytes() == b"cannot overwrite"
    assert sentinel.read_bytes() == b"preserved historical bytes"


def test_duplicate_candidate_fails_before_rebuilding_target(tmp_path, monkeypatch):
    import smoke_core_v1_candidate as candidate

    monkeypatch.setenv(RUN_ID_ENV, NEW_ID)
    monkeypatch.setenv(BASELINE_SHA_ENV, SHA)
    monkeypatch.setattr(candidate, "RUN_ID", NEW_ID)
    monkeypatch.setattr(candidate, "ROOT", tmp_path)
    monkeypatch.setattr(
        candidate, "run_command",
        lambda args, *, cwd: SHA if args == ["git", "rev-parse", "HEAD"]
        else pytest.fail("unexpected Git write"),
    )
    historical = RunWorkspace(tmp_path, NEW_ID)
    historical.run_dir.mkdir(parents=True)
    preserved = historical.run_dir / "raw-appserver-events.jsonl"
    preserved.write_bytes(b"authentic raw evidence")

    def fail_setup(_target):
        pytest.fail("setup_target_repo must not be called for existing run")

    monkeypatch.setattr(candidate, "setup_target_repo", fail_setup)
    with pytest.raises(RuntimeError, match="refusing overwrite"):
        candidate.main(require_initial_failure=True)
    assert preserved.read_bytes() == b"authentic raw evidence"


def test_corrupted_or_cross_sha_predecessor_rejected_read_only(tmp_path, monkeypatch):
    monkeypatch.setenv(RUN_ID_ENV, NEW_ID)
    root = tmp_path
    workspace = RunWorkspace(root, NEW_ID)
    workspace.run_dir.mkdir(parents=True)
    marker = workspace.run_dir / "keep-me"
    marker.write_bytes(b"unaltered")
    manifest = {
        "run_id": NEW_ID,
        "benchmark": "synthetic",
        "instance_id": candidate_feature_id(NEW_ID),
        "max_verifications": 3,
        "instrumentation_version": SHA,
        "normalizer_version": SHA,
        "analyzer_version": SHA,
        "target_repo_path": str((workspace.run_dir / "target-repo").resolve()),
    }
    workspace.manifest_path.parent.mkdir(parents=True, exist_ok=True)
    workspace.manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(RuntimeError, match="provenance"):
        assert_run_baseline(
            workspace, framework_head=SHA,
            feature_id=candidate_feature_id(NEW_ID),
        )  # missing target repo
    (workspace.run_dir / "target-repo").mkdir()
    assert_run_baseline(
        workspace, framework_head=SHA,
        feature_id=candidate_feature_id(NEW_ID),
    )
    with pytest.raises(RuntimeError, match="provenance"):
        assert_run_baseline(
            workspace, framework_head="b" * 40,
            feature_id=candidate_feature_id(NEW_ID),
        )
    with pytest.raises(RuntimeError, match="provenance"):
        assert_run_baseline(
            workspace, framework_head=SHA,
            feature_id="SYNTH-CANDIDATE-OTHER",
        )
    assert marker.read_bytes() == b"unaltered"


def test_correction_never_autoruns_candidate_on_missing_predecessor(
    tmp_path, monkeypatch
):
    import smoke_core_v1_correction_loop as correction
    import smoke_core_v1_candidate as candidate

    monkeypatch.setenv(RUN_ID_ENV, NEW_ID)
    monkeypatch.setenv(BASELINE_SHA_ENV, SHA)
    monkeypatch.setattr(correction, "RUN_ID", NEW_ID)
    monkeypatch.setattr(correction, "ROOT", tmp_path)
    monkeypatch.setattr(candidate, "run_command", lambda args, *, cwd: SHA)
    monkeypatch.setattr(correction, "_candidate_checkpoint_ready", lambda _: False)
    monkeypatch.setattr(
        candidate, "main",
        lambda **kwargs: pytest.fail("implicit candidate execution prohibited"),
    )
    workspace = RunWorkspace(tmp_path, NEW_ID)
    workspace.run_dir.mkdir(parents=True)
    sentinel = workspace.run_dir / "raw-appserver-events.jsonl"
    sentinel.write_bytes(b"original")
    with pytest.raises(RuntimeError, match="Refusing implicit|refusing implicit"):
        correction.main()
    assert sentinel.read_bytes() == b"original"


def test_launcher_refuses_execution_without_explicit_mode_or_sha():
    script = ROOT / "scripts" / "run_core_v1_synthetic_stage.py"
    cases = (
        ["--run-id", NEW_ID, "--stage", "candidate"],
        ["--run-id", NEW_ID, "--stage", "candidate", "--preflight"],
        ["--run-id", "SMOKE-CORE-V1-CANDIDATE", "--stage", "candidate",
         "--expected-sha", SHA, "--preflight"],
    )
    for args in cases:
        result = subprocess.run(
            [sys.executable, str(script), *args],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        assert result.returncode != 0
        assert "execution_started" not in result.stdout


def test_cross_process_identity_is_shared_by_all_three_runners(monkeypatch):
    env = os.environ.copy()
    env[RUN_ID_ENV] = NEW_ID
    env[BASELINE_SHA_ENV] = SHA
    snippet = """
import json, sys
sys.path.insert(0, 'scripts')
import smoke_core_v1_candidate as candidate
import smoke_core_v1_correction_loop as correction
import smoke_core_v1_security_checkpoint as security
print(json.dumps({
    "run_ids": [candidate.RUN_ID, correction.RUN_ID, security.RUN_ID],
    "feature_id": candidate.FEATURE_ID,
    "source": candidate.DECOMPOSER_AGENT_ID,
    "feedback": correction.IMPLEMENTER_AGENT_ID,
    "security": security.SECURITY_AGENT_ID,
    "change_set": candidate.CHANGESET_ID,
    "report": security.SECURITY_REPORT_ID,
}))
"""
    result = subprocess.run(
        [sys.executable, "-c", snippet], cwd=ROOT, env=env,
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0, result.stderr
    row = json.loads(result.stdout)
    assert row["run_ids"] == [NEW_ID] * 3
    assert row["feature_id"] == candidate_feature_id(NEW_ID)
    assert all(
        NEW_ID in row[key]
        for key in ("source", "feedback", "security")
    )
    assert row["change_set"] == "A:ChangeSet:" + candidate_feature_id(NEW_ID)
    assert row["report"] == "A:SecurityReport:" + candidate_feature_id(NEW_ID)


def test_stage_preflight_requires_empty_run_and_valid_same_sha_predecessor(
    tmp_path, monkeypatch
):
    from types import SimpleNamespace
    import run_core_v1_synthetic_stage as stage
    import smoke_core_v1_candidate as candidate
    import smoke_core_v1_correction_loop as correction
    import smoke_core_v1_iterative_correction as iterative
    import smoke_core_v1_security_checkpoint as security

    monkeypatch.setenv(RUN_ID_ENV, NEW_ID)
    monkeypatch.setenv(BASELINE_SHA_ENV, SHA)
    monkeypatch.setattr(stage, "ROOT", tmp_path)
    monkeypatch.setattr(candidate, "RUN_ID", NEW_ID)
    monkeypatch.setattr(candidate, "FEATURE_ID", candidate_feature_id(NEW_ID))
    monkeypatch.setattr(correction, "RUN_ID", NEW_ID)
    monkeypatch.setattr(iterative, "RUN_ID", NEW_ID)
    monkeypatch.setattr(security, "RUN_ID", NEW_ID)
    monkeypatch.setattr(stage, "_check_config", lambda: {"sandbox_mode": True})

    def fake_git(*args):
        if args == ("rev-parse", "HEAD"):
            return SHA
        if args == ("branch", "--show-current"):
            return "build/core-v1-runtime"
        if args == ("status", "--porcelain"):
            return ""
        raise AssertionError(args)

    monkeypatch.setattr(stage, "_git", fake_git)
    monkeypatch.setattr(stage.shutil, "which", lambda name: "codex.cmd")
    monkeypatch.setattr(
        stage.subprocess, "run",
        lambda *a, **kw: SimpleNamespace(
            returncode=0, stdout="codex-cli 0.166.0", stderr=""
        ),
    )

    workspace = RunWorkspace(tmp_path, NEW_ID)
    report = stage._preflight("candidate", NEW_ID, SHA)
    assert report["status"] == "PASS"
    assert report["execution_started"] is False
    assert report["framework_head"] == SHA
    assert not workspace.run_dir.exists()

    workspace.run_dir.mkdir(parents=True)
    sentinel = workspace.run_dir / "evidence.bin"
    sentinel.write_bytes(b"unchanged")
    with pytest.raises(RuntimeError, match="refusing overwrite"):
        stage._preflight("candidate", NEW_ID, SHA)

    target = workspace.run_dir / "target-repo"
    target.mkdir()
    manifest = {
        "run_id": NEW_ID,
        "instance_id": candidate_feature_id(NEW_ID),
        "max_verifications": 3,
        "benchmark": "synthetic",
        "instrumentation_version": SHA,
        "normalizer_version": SHA,
        "analyzer_version": SHA,
        "target_repo_path": str(target.resolve()),
        "base_sha": "some-base-sha", "repository": "synthetic://test",
    }
    workspace.manifest_path.parent.mkdir(parents=True, exist_ok=True)
    workspace.manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    monkeypatch.setattr(correction, "_candidate_checkpoint_ready", lambda _: True)
    monkeypatch.setattr(iterative, "predecessor_ready", lambda _, rev: rev in (2, 3))
    monkeypatch.setattr(security, "_checkpoint_ready", lambda _: True)
    assert stage._preflight("correction", NEW_ID, SHA)["status"] == "PASS"
    assert stage._preflight("correction-r3", NEW_ID, SHA)["status"] == "PASS"
    assert stage._preflight("security", NEW_ID, SHA)["status"] == "PASS"
    assert sentinel.read_bytes() == b"unchanged"

    manifest["instrumentation_version"] = "b" * 40
    workspace.manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(RuntimeError, match="provenance"):
        stage._preflight("security", NEW_ID, SHA)
    assert sentinel.read_bytes() == b"unchanged"
