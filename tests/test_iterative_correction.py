"""Offline rN state and security-preflight regressions; no native Codex use."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import smoke_core_v1_candidate as candidate  # noqa: E402
import smoke_core_v1_iterative_correction as iterative  # noqa: E402
import smoke_core_v1_security_checkpoint as security  # noqa: E402
from smoke_core_v1_run_identity import RUN_ID_ENV  # noqa: E402
from core_v1.models import ParticipantRef  # noqa: E402
from core_v1.protocol import HandoffRecorder  # noqa: E402
from core_v1.run import RunWorkspace  # noqa: E402
from core_v1.storage import sha256_text  # noqa: E402


SHA = "a" * 40
RUN_ID = "SMOKE-CORE-V1-SECURITY-20261114-04"
FEATURE = "SYNTH-CANDIDATE-20261114-04"


def _artifact(workspace, type_name, artifact_id, name, text, producer):
    target = workspace.run_dir / "artifacts" / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    return workspace.artifacts.publish(
        artifact_id=artifact_id, artifact_type=type_name,
        ref=target.relative_to(workspace.root).as_posix(),
        digest=sha256_text(text),
        logical_producer_agent_id=producer,
        logical_producer_role="verifier" if type_name in {
            "ExecutionTrace", "TestSuite"
        } else "implementer" if type_name == "ChangeSet" else "decomposer",
    )


def _fixture(tmp_path, monkeypatch, last_revision=2, last_status="FAIL"):
    """Publish a real logical artifact/event registry with mock Git state."""
    monkeypatch.setenv(RUN_ID_ENV, RUN_ID)
    for mod in (iterative, security, candidate):
        monkeypatch.setattr(mod, "ROOT", tmp_path)
        monkeypatch.setattr(mod, "RUN_ID", RUN_ID)
    monkeypatch.setattr(candidate, "FEATURE_ID", FEATURE)
    monkeypatch.setattr(candidate, "CHANGESET_ID", f"A:ChangeSet:{FEATURE}")
    monkeypatch.setattr(candidate, "TESTSUITE_ID", f"A:TestSuite:{FEATURE}")
    monkeypatch.setattr(candidate, "TRACE_ID", f"A:ExecutionTrace:{FEATURE}")
    monkeypatch.setattr(candidate, "SPEC_ID", f"A:Specification:{FEATURE}")
    monkeypatch.setattr(candidate, "run_command", lambda cmd, *, cwd: SHA)
    monkeypatch.setattr(
        candidate, "staged_patch", lambda *args, **kwargs: f"patch-r{last_revision}",
    )
    monkeypatch.setattr(security, "_framework_head", lambda: SHA)
    workspace = RunWorkspace(tmp_path, RUN_ID)
    target = workspace.run_dir / "target-repo"
    target.mkdir(parents=True)
    (target / "task_export.py").write_text("VALUE = 1\n", encoding="utf-8")
    workspace.initialize({
        "run_id": RUN_ID,
        "benchmark": "synthetic",
        "instance_id": FEATURE,
        "max_verifications": 3,
        "repository": "synthetic://test",
        "base_sha": "base12345",
        "instrumentation_version": SHA,
        "normalizer_version": SHA,
        "analyzer_version": SHA,
        "target_repo_path": str(target.resolve()),
    })
    spec = _artifact(
        workspace, "Specification", candidate.SPEC_ID, "spec.md", "spec\n", "DC",
    )
    suite = _artifact(
        workspace, "TestSuite", candidate.TESTSUITE_ID, "suite-r1.json",
        '{"entries":[]}\n', "VR",
    )
    handoffs = HandoffRecorder(workspace.events)
    previous_trace = None
    changes = []
    traces = []
    for rev in range(1, last_revision + 1):
        if rev > 1:
            handoffs.create(
                handoff_id=f"H:{RUN_ID}:09:{rev-1}",
                source=ParticipantRef(f"A:{RUN_ID}:VR:{rev-1:02d}", "verifier"),
                target=ParticipantRef(None, "implementer"),
                intent="PROVIDE_FEEDBACK",
                purpose="Address observed verifier failure.",
                artifact_refs=[previous_trace.as_ref()],
            )
        change = _artifact(
            workspace, "ChangeSet", candidate.CHANGESET_ID,
            f"patch-r{rev}.txt", f"patch-r{rev}", f"IM:{rev}",
        )
        changes.append(change)
        if rev > 1:
            handoffs.create(
                handoff_id=f"H:{RUN_ID}:10:{rev}",
                source=ParticipantRef(f"A:{RUN_ID}:IM:{rev:02d}", "implementer"),
                target=ParticipantRef(None, "verifier"),
                intent="PROVIDE_RESULT", purpose="Verify revised candidate.",
                artifact_refs=[spec.as_ref(), change.as_ref()],
            )
        trace = _artifact(
            workspace, "ExecutionTrace", candidate.TRACE_ID,
            f"trace-r{rev}.json", f'{{"revision":{rev}}}\n', f"VR:{rev}",
        )
        traces.append(trace)
        status = last_status if rev == last_revision else "FAIL"
        workspace.events.append(
            "VERIFICATION_RECORDED", layer="semantic",
            status=status, expected_status_from_command=status,
            candidate={
                "change_set": change.as_ref().to_dict(),
                "test_suite": suite.as_ref().to_dict(),
                "execution_trace": trace.as_ref().to_dict(),
                "base_sha": "base12345",
            },
        )
        previous_trace = trace
    return workspace, changes, traces, suite


@pytest.mark.parametrize("revision", [2, 3])
def test_predecessor_requires_real_latest_failed_candidate(
    tmp_path, monkeypatch, revision
):
    workspace, changes, traces, suite = _fixture(
        tmp_path, monkeypatch, last_revision=revision - 1,
        last_status="FAIL",
    )
    # The real predecessor's cumulative staged patch is the latest one.
    monkeypatch.setattr(
        candidate, "staged_patch",
        lambda *args, **kwargs: f"patch-r{revision-1}",
    )
    assert iterative.predecessor_ready(workspace, revision)
    assert not iterative.predecessor_ready(workspace, revision + 1)

    # A PASS is not a legitimate predecessor to another correction.
    rows = workspace.framework_events_path.read_text(encoding="utf-8").splitlines()
    event = json.loads(rows[-1])
    assert event["event"] == "VERIFICATION_RECORDED"
    event["status"] = "PASS"
    event["expected_status_from_command"] = "PASS"
    rows[-1] = json.dumps(event)
    workspace.framework_events_path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    assert not iterative.predecessor_ready(workspace, revision)


def test_predecessor_rejects_forged_artifact_revision_and_digest(tmp_path, monkeypatch):
    workspace, changes, traces, suite = _fixture(
        tmp_path, monkeypatch, last_revision=1,
    )
    monkeypatch.setattr(candidate, "staged_patch", lambda *a, **kw: "patch-r1")
    assert iterative.predecessor_ready(workspace, 2)
    p = workspace.run_dir / "artifacts" / "patch-r1.txt"
    p.write_text("tampered patch", encoding="utf-8")
    assert not iterative.predecessor_ready(workspace, 2)


def test_predecessor_rejects_wrong_revision_count_or_candidate(tmp_path, monkeypatch):
    workspace, changes, traces, suite = _fixture(
        tmp_path, monkeypatch, last_revision=1,
    )
    monkeypatch.setattr(candidate, "staged_patch", lambda *a, **kw: "patch-r1")
    assert iterative.predecessor_ready(workspace, 2)
    rows = workspace.framework_events_path.read_text(encoding="utf-8").splitlines()
    event = json.loads(rows[-1])
    event["candidate"]["change_set"]["revision"] = 900
    rows[-1] = json.dumps(event)
    workspace.framework_events_path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    assert not iterative.predecessor_ready(workspace, 2)


@pytest.mark.parametrize("revision", [2, 3])
def test_security_checkpoint_accepts_latest_exact_pass(tmp_path, monkeypatch, revision):
    workspace, changes, traces, suite = _fixture(
        tmp_path, monkeypatch, last_revision=revision, last_status="PASS",
    )
    assert security._checkpoint_ready(workspace)
    # Refuse an incorrect test suite revision even when the status is PASS.
    events = workspace.framework_events_path.read_text(encoding="utf-8").splitlines()
    last = json.loads(events[-1])
    last["candidate"]["test_suite"]["revision"] += 1
    events[-1] = json.dumps(last)
    workspace.framework_events_path.write_text(
        "\n".join(events) + "\n", encoding="utf-8",
    )
    assert not security._checkpoint_ready(workspace)


def test_security_checkpoint_rejects_latest_fail(tmp_path, monkeypatch):
    workspace, *_ = _fixture(
        tmp_path, monkeypatch, last_revision=3, last_status="FAIL",
    )
    assert not security._checkpoint_ready(workspace)


def test_frozen_verification_budget_and_identity():
    assert iterative.MAX_VERIFICATIONS == 3
    assert not iterative.predecessor_ready.__doc__ is None
    assert iterative._cycle_states is not None


def _fake_conformance(revision: int, status: str):
    units = {
        f"ChangeSet:r{n}": "SATISFIED" for n in range(1, revision)
    }
    if status == "FAIL":
        units[f"ChangeSet:r{revision}"] = "NOT_OBSERVABLE"
    def rows(obligation, dictionary):
        return [
            {"obligation_id": obligation, "unit": unit, "state": state}
            for unit, state in dictionary.items()
        ]
    artifact_rows = [
        {"obligation_id": key, "state": "SATISFIED"}
        for key in ("CA06", "CA07", "CA12", "CA15")
    ]
    artifact_rows += rows(
        "CA08", {f"ChangeSet:r{n}": "SATISFIED"
                 for n in range(1, revision+1)},
    )
    return {
        "dimensions": {
            "stage": {"obligations": [
                {"obligation_id": "ST05", "state": "SATISFIED"},
                *rows("ST06", units),
            ]},
            "handoff": {"obligations": [
                *rows("CHI09", units),
                *rows("CHI10", units),
            ]},
            "artifact": {"obligations": artifact_rows},
        },
        "critical_violations": [],
    }


@pytest.mark.parametrize("revision,status", [(2, "PASS"), (2, "FAIL"), (3, "PASS"), (3, "FAIL")])
def test_process_conformance_does_not_forge_functional_closure(revision, status):
    result = _fake_conformance(revision, status)
    assert iterative._cycle_states(result, revision, status)
    if status == "FAIL":
        # A valid process with an open correction obligation is NOT closed.
        assert result["dimensions"]["stage"]["obligations"][-1]["state"] == "NOT_OBSERVABLE"
    result["critical_violations"] = ["CA15"]
    assert not iterative._cycle_states(result, revision, status)


def test_predecessor_rejects_unfrozen_verification_budget(tmp_path, monkeypatch):
    workspace, *_ = _fixture(tmp_path, monkeypatch, last_revision=1)
    monkeypatch.setattr(candidate, "staged_patch", lambda *args, **kwargs: "patch-r1")
    assert iterative.predecessor_ready(workspace, 2)
    manifest = workspace.manifest()
    manifest["max_verifications"] = 99
    workspace.manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    assert not iterative.predecessor_ready(workspace, 2)


def test_iterative_stage_is_fail_closed_before_native_dispatch(tmp_path, monkeypatch):
    from smoke_core_v1_run_identity import BASELINE_SHA_ENV

    monkeypatch.setenv(RUN_ID_ENV, RUN_ID)
    monkeypatch.setenv(BASELINE_SHA_ENV, SHA)
    monkeypatch.setattr(candidate, "ROOT", tmp_path)
    monkeypatch.setattr(iterative, "ROOT", tmp_path)
    monkeypatch.setattr(iterative, "RUN_ID", RUN_ID)
    monkeypatch.setattr(candidate, "run_command", lambda args, *, cwd: SHA)
    monkeypatch.setattr(iterative, "predecessor_ready", lambda _, revision: False)

    workspace = RunWorkspace(tmp_path, RUN_ID)
    workspace.run_dir.mkdir(parents=True)
    marker = workspace.run_dir / "sentinel.jsonl"
    marker.write_bytes(b"unmodified original evidence")

    with pytest.raises(RuntimeError, match="predecessor FAIL"):
        iterative.run_iteration(2)
    assert marker.read_bytes() == b"unmodified original evidence"

    with pytest.raises(RuntimeError, match="outside frozen verification budget"):
        iterative.run_iteration(4)
    assert marker.read_bytes() == b"unmodified original evidence"


def test_new_iterative_prompt_does_not_encode_known_directory_bug():
    source = (
        ROOT / "scripts" / "smoke_core_v1_iterative_correction.py"
    ).read_text(encoding="utf-8")
    assert "PermissionError for inaccessible output paths" not in source
    assert "directory_path_reports_failure" not in source
    assert "Get-Content -Raw" in source
    assert "FUNCTIONAL_CLOSED=" in source
    assert "BUDGET_EXHAUSTED=" in source
