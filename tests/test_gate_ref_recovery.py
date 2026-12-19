"""Bounded observational recovery of concatenated Gate review references."""
from __future__ import annotations

from pathlib import Path
import json

import pytest

from core_v1.conformance import ConformanceAnalyzer
from core_v1.resumption import (ArtifactRevisionConflict, HumanDecisionStore,
                                PhysicalArtifactDigestMismatch, write_resumption_status)
from core_v1.run import RunWorkspace
from core_v1.storage import append_jsonl, read_jsonl, sha256_bytes


def _run(tmp_path: Path, *, joined: bool = True) -> tuple[RunWorkspace, list[str]]:
    workspace = RunWorkspace(tmp_path, "RECOVERY")
    workspace.initialize({"run_id": "RECOVERY", "repository": "local/target",
                          "base_sha": "a" * 40})
    refs = []
    for kind, name in (("Specification", "specification"), ("TaskList", "tasklist")):
        path = workspace.run_dir / "artifacts" / f"{name}-r1.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"# {kind}\n", encoding="utf-8")
        record = workspace.artifacts.publish(
            artifact_id=f"A:{kind}:RECOVERY", artifact_type=kind,
            ref=str(path), digest=sha256_bytes(path.read_bytes()),
            logical_producer_agent_id="A:RECOVERY:D", logical_producer_role="decomposer")
        refs.append(f"{record.artifact_id}@r1")
    workspace.events.append("GATE_REQUESTED", layer="semantic", gate={
        "gate_id": "S01", "purpose": "Review decomposition", "status": "PENDING",
        "feedback": None,
        "requested_by": {"agent_id": "A:RECOVERY:OR", "role": "orchestrator"},
        "decided_by_human_actor_id": None,
        "reviewed_artifact_refs": [" ".join(refs)] if joined else refs,
    })
    return workspace, refs


def test_valid_refs_need_no_recovery(tmp_path: Path) -> None:
    workspace, refs = _run(tmp_path, joined=False)
    review = HumanDecisionStore(workspace).pending_gate()
    assert not review.review_anomalies
    assert [item["artifact_ref"]["source_ref"] for item in review.artifacts] == refs


def test_joined_refs_recover_without_rewriting_gate_and_remain_violated(tmp_path: Path) -> None:
    workspace, refs = _run(tmp_path)
    events_before = workspace.framework_events_path.read_bytes()
    registry_before = workspace.artifacts_path.read_bytes()
    store = HumanDecisionStore(workspace)
    review = store.pending_gate()
    anomaly, = review.review_anomalies
    assert review.gate["reviewed_artifact_refs"] == [" ".join(refs)]
    assert anomaly["original_ref"] == " ".join(refs)
    assert anomaly["recovered_refs"] == refs
    assert anomaly["formal_gate_state"] == "VIOLATED"
    assert len(anomaly["verified_artifacts"]) == 2
    assert all(item["digest"] == sha256_bytes(Path(item["physical_path"]).read_bytes())
               for item in anomaly["verified_artifacts"])
    assert workspace.framework_events_path.read_bytes() == events_before
    assert workspace.artifacts_path.read_bytes() == registry_before
    assert not workspace.human_decisions_path.exists()
    write_resumption_status(workspace, review_anomalies=list(review.review_anomalies))
    assert workspace.status_path.is_file()
    decision = store.record(review, human_actor_id="INVESTIGADOR", outcome="APPROVED")
    assert decision.review_anomalies == review.review_anomalies
    assert read_jsonl(workspace.human_decisions_path)[0]["review_anomalies"] == [anomaly]
    assert workspace.framework_events_path.read_bytes() == events_before
    report = ConformanceAnalyzer(read_jsonl(workspace.framework_events_path),
                                 read_jsonl(workspace.artifacts_path), {}).analyze()
    states = {item["obligation_id"]: item["state"]
              for item in report["dimensions"]["gate"]["obligations"]}
    assert states["CG01"] == "VIOLATED"


def test_joined_refs_with_duplicate_publication_are_ambiguous(tmp_path: Path) -> None:
    workspace, _ = _run(tmp_path)
    row = next(row for row in read_jsonl(workspace.artifacts_path)
               if row.get("artifact_type") == "TaskList")
    append_jsonl(workspace.artifacts_path, row)
    with pytest.raises(ArtifactRevisionConflict, match="2 publications"):
        HumanDecisionStore(workspace).pending_gate()
    assert not workspace.human_decisions_path.exists()


def test_joined_refs_with_missing_artifact_block(tmp_path: Path) -> None:
    workspace, _ = _run(tmp_path)
    workspace.artifacts_path.write_text("\n".join(
        json.dumps(row) for row in read_jsonl(workspace.artifacts_path)
        if row.get("artifact_type") != "TaskList") + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="reference is missing"):
        HumanDecisionStore(workspace).pending_gate()
    assert not workspace.human_decisions_path.exists()


def test_joined_refs_with_bad_digest_block(tmp_path: Path) -> None:
    workspace, _ = _run(tmp_path)
    row = next(row for row in read_jsonl(workspace.artifacts_path)
               if row.get("artifact_type") == "TaskList")
    Path(row["ref"]).write_text("changed\n", encoding="utf-8")
    with pytest.raises(PhysicalArtifactDigestMismatch, match="digest mismatch"):
        HumanDecisionStore(workspace).pending_gate()
    assert not workspace.human_decisions_path.exists()


def test_recovery_does_not_parse_arbitrary_text(tmp_path: Path) -> None:
    workspace, refs = _run(tmp_path)
    event = read_jsonl(workspace.framework_events_path)[-1]
    event["gate"]["reviewed_artifact_refs"] = [" ".join(refs) + " extra"]
    workspace.framework_events_path.write_text(json.dumps(event) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="reference is missing"):
        HumanDecisionStore(workspace).pending_gate()


def test_mixed_formal_and_malformed_refs_remain_violated(tmp_path: Path) -> None:
    workspace, refs = _run(tmp_path)
    event = read_jsonl(workspace.framework_events_path)[-1]
    records = [row for row in read_jsonl(workspace.artifacts_path)
               if row.get("artifact_type") in {"Specification", "TaskList"}]
    event["gate"]["reviewed_artifact_refs"] = [
        {"artifact_id": row["artifact_id"], "artifact_type": row["artifact_type"],
         "revision": row["revision"]} for row in records
    ] + [" ".join(refs)]
    workspace.framework_events_path.write_text(json.dumps(event) + "\n", encoding="utf-8")
    report = ConformanceAnalyzer(read_jsonl(workspace.framework_events_path),
                                 read_jsonl(workspace.artifacts_path), {}).analyze()
    states = {item["obligation_id"]: item["state"]
              for item in report["dimensions"]["gate"]["obligations"]}
    assert states["CG01"] == "VIOLATED"
