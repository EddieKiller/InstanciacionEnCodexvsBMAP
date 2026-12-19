from __future__ import annotations

from pathlib import Path
import json
import sys

import pytest

from core_v1.observational_runner import external_task_request, read_external_task
from core_v1.resumption import GateRequestError
from core_v1.run import RunWorkspace

sys.path.insert(0, str(Path("scripts").resolve()))
from run_pre_p0_appserver import (evaluation_capture_status, record_gate_request_block,
                                  record_instrumental_exception,
                                  validate_preflight_report)  # noqa: E402


def test_external_task_preserves_exact_bytes_and_digest(tmp_path: Path) -> None:
    task = tmp_path / "task.md"
    task.write_bytes("  normalize\r\nusernames  \n".encode("utf-8"))

    content, digest = read_external_task(task)

    assert content == "  normalize\r\nusernames  \n"
    assert digest.startswith("sha256:")
    assert len(digest) == len("sha256:") + 64


def test_external_task_rejects_empty_input(tmp_path: Path) -> None:
    task = tmp_path / "task.md"
    task.write_bytes(b" \n\t")

    with pytest.raises(ValueError, match="must not be empty"):
        read_external_task(task)


def test_external_task_envelope_does_not_add_coordination_instructions() -> None:
    request = external_task_request(
        task="Normalize usernames and add focused tests.",
        target_repo=Path("C:/target"),
        repository="local/target",
        base_sha="a" * 40,
    )

    assert "Normalize usernames and add focused tests." in request
    assert "Target checkout: C:" in request
    assert "Frozen base SHA: " + "a" * 40 in request
    assert "Delegate" not in request
    assert "SecurityReport" not in request
    assert "RUN_COMPLETED" not in request


def test_d30_runner_does_not_materialize_run_completed() -> None:
    source = Path("scripts/run_pre_p0_appserver.py").read_text(encoding="utf-8")

    assert 'append("RUN_COMPLETED"' not in source
    assert "continue_after_decisions" in source
    assert "S07" in source and "S08" in source


def test_session_close_does_not_claim_missing_evaluation_patch() -> None:
    assert evaluation_capture_status({}, observations=True, artifact_identity_blocked=False) == (
        "EVALUATION_PATCH_NOT_CAPTURED")
    assert evaluation_capture_status({"evaluation_patch_capture_error": "git failed"},
                                     observations=True, artifact_identity_blocked=False) == (
                                         "EVALUATION_PATCH_FAILED")
    assert evaluation_capture_status({"evaluation_patch_capture_ref": "manifest.json"},
                                     observations=True, artifact_identity_blocked=False) == (
                                         "EVALUATION_PATCH_CAPTURED")


def test_gate_request_failure_persists_explicit_observer_status(tmp_path: Path) -> None:
    workspace = RunWorkspace(tmp_path, "DIAGNOSTIC")
    workspace.initialize({"run_id": "DIAGNOSTIC", "repository": "local/x", "base_sha": "a" * 40})
    error = GateRequestError("DUPLICATE_GATE_REQUEST", "S01", [2, 4], [2])
    events_before = workspace.framework_events_path.read_bytes() if workspace.framework_events_path.exists() else b""

    record_gate_request_block(workspace, error, [])
    status = json.loads(workspace.status_path.read_text(encoding="utf-8"))

    assert status["terminal_status"] == "BLOCKED_GATE_REQUEST"
    assert status["gate_status"] == "PENDING"
    assert status["gate_request_error"] == {
        "type": "GateRequestError", "code": "DUPLICATE_GATE_REQUEST",
        "gate_id": "S01", "message": str(error), "request_indices": [2, 4],
        "invalid_requester_indices": [2],
    }
    assert evaluation_capture_status(status, observations=True,
                                     artifact_identity_blocked=False) == "BLOCKED_GATE_REQUEST"
    assert (workspace.framework_events_path.read_bytes() if workspace.framework_events_path.exists() else b"") == events_before
    assert not workspace.human_decisions_path.exists()


def test_unexpected_exception_persists_instrumental_failure(tmp_path: Path) -> None:
    workspace = RunWorkspace(tmp_path, "DIAGNOSTIC")
    workspace.initialize({"run_id": "DIAGNOSTIC", "repository": "local/x", "base_sha": "a" * 40})

    record_instrumental_exception(workspace, RuntimeError("transport failed"), [])
    status = json.loads(workspace.status_path.read_text(encoding="utf-8"))

    assert status["terminal_status"] == "INSTRUMENTAL_EXCEPTION"
    assert status["instrumental_error"] == {"type": "RuntimeError", "message": "transport failed"}
    assert evaluation_capture_status(status, observations=True,
                                     artifact_identity_blocked=False) == "INSTRUMENTAL_EXCEPTION"


def test_d30_runner_requires_preflight_before_run_creation() -> None:
    source = Path("scripts/run_pre_p0_appserver.py").read_text(encoding="utf-8")

    assert 'parser.add_argument("--preflight-report", required=True' in source
    assert source.index("validate_preflight_report(") < source.index("provision_codex_home(")


def test_d30_preflight_report_must_be_current_and_critical_controls_pass(tmp_path: Path) -> None:
    import subprocess

    target = tmp_path / "target"
    target.mkdir()
    base = "a" * 40
    required = {
        "framework_git", "framework_worktree", "task_input", "target_checkout",
        "new_run_id", "runtime_config", "canonical_references", "role_profiles",
        "skills_physical", "credential_handling", "platform", "live_protocol",
        "live_d27_isolation", "live_effective_config", "instructions_loaded",
        "skills_accessible", "protected_observer_write_denial",
    }
    report = {
        "instrument": "D30_PRE_P0_NATIVE_APPSERVER",
        "run_id": "D30-TEST-VALID",
        "framework_root": str(Path.cwd().resolve()),
        "framework_head": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        "task_sha256": "sha256:" + "b" * 64,
        "target_repo": str(target.resolve()), "base_sha": base, "target_head": base,
        "critical_failure": False,
        "checks": [{"name": name, "status": "PASS"} for name in required],
    }
    path = tmp_path / "preflight.json"
    path.write_text(json.dumps(report), encoding="utf-8")

    assert validate_preflight_report(path, run_id=report["run_id"],
                                     task_digest=report["task_sha256"],
                                     target=target, base_sha=base)["run_id"] == report["run_id"]

    stale = dict(report, framework_head="stale-head")
    path.write_text(json.dumps(stale), encoding="utf-8")
    with pytest.raises(ValueError, match="stale"):
        validate_preflight_report(path, run_id=report["run_id"],
                                  task_digest=report["task_sha256"], target=target, base_sha=base)

    invalid = dict(report, critical_failure=True)
    path.write_text(json.dumps(invalid), encoding="utf-8")
    with pytest.raises(ValueError, match="critical_failure"):
        validate_preflight_report(path, run_id=report["run_id"],
                                  task_digest=report["task_sha256"], target=target, base_sha=base)
