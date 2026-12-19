from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path
import subprocess
import sys

import pytest

from core_v1.evaluation_patch import (FinalReviewSet, capture, digest, reproduce,
                                      snapshot, validate, proven_verifier_tests)
from core_v1.events import utc_now
from core_v1.resumption import ArtifactRevisionConflict, HumanDecisionStore, write_resumption_status
from core_v1.run import RunWorkspace
from core_v1.storage import append_jsonl, read_jsonl, sha256_bytes


def git(repo: Path, *args: str) -> str:
    result = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=True)
    return result.stdout.strip()


def setup_candidate(tmp_path: Path, *, with_test: bool = False, split: bool = False):
    root = tmp_path / "framework"
    root.mkdir()
    git(root, "init", "-q")
    (root / "marker").write_text("framework\n")
    git(root, "add", "marker")
    git(root, "-c", "user.name=Test", "-c", "user.email=t@example.com", "commit", "-qm", "framework")
    target = tmp_path / "target"
    target.mkdir()
    git(target, "init", "-q")
    (target / "original.py").write_text("old\n")
    (target / "removed.txt").write_text("remove\n")
    git(target, "add", ".")
    git(target, "-c", "user.name=Test", "-c", "user.email=t@example.com", "commit", "-qm", "base")
    base = git(target, "rev-parse", "HEAD")
    (target / "original.py").write_text("new\n")
    (target / "removed.txt").unlink()
    (target / "added.py").write_text("created\n")
    if with_test:
        (target / "tests").mkdir()
        (target / "tests" / "test_added.py").write_text("def test_ok(): assert True\n")
    workspace = RunWorkspace(root, "CASE05-TEST")
    workspace.initialize({
        "run_id": "CASE05-TEST", "repository": "local/synthetic", "base_sha": base,
        "target_repo_path": str(target), "task_sha256": digest(b"task"),
        "framework_head": git(root, "rev-parse", "HEAD"), "instance_id": "X",
    })
    refs = []
    for kind, filename, role in (("ChangeSet", "changeset.md", "implementer"),
                                 ("ExecutionTrace", "trace.md", "verifier"),
                                 ("SecurityReport", "security.md", "security_auditor")):
        artifact = workspace.run_dir / "artifacts" / filename
        artifact.parent.mkdir(parents=True, exist_ok=True)
        artifact.write_text(f"# {kind}\ninvalid diff in ChangeSet\n", encoding="utf-8")
        record = workspace.artifacts.publish(
            artifact_id=f"A:{kind}:X", artifact_type=kind,
            ref=artifact.relative_to(root).as_posix(), digest=sha256_bytes(artifact.read_bytes()),
            logical_producer_agent_id=f"A:{role}", logical_producer_role=role,
        )
        refs.append(record.as_ref().to_dict())
    for gate_id in (("S07", "S08") if split else ("S07/S08",)):
        workspace.events.append("GATE_REQUESTED", layer="semantic", gate={
            "gate_id": gate_id, "purpose": "Review exact final candidate", "status": "PENDING",
            "requested_by": {"agent_id": "A:CASE05-TEST:OR", "role": "orchestrator"},
            "reviewed_artifact_refs": refs,
        })
    store = HumanDecisionStore(workspace)
    review = (tuple(store.pending_gate(gate_id) for gate_id in ("S07", "S08"))
              if split else store.pending_gate("S07/S08"))
    return workspace, target, store, review


def approve_split(workspace: RunWorkspace, store: HumanDecisionStore, reviews,
                  *, complete: bool = True, duplicate_completion: bool = False) -> None:
    last_decision = None
    for review in reviews:
        last_decision = store.record(review, human_actor_id="INVESTIGADOR", outcome="APPROVED")
        workspace.events.append("GATE_DECIDED", layer="semantic", gate={
            "gate_id": review.gate["gate_id"], "status": "APPROVED",
            "decided_by_human_actor_id": "INVESTIGADOR",
            "reviewed_artifact_refs": review.gate["reviewed_artifact_refs"],
        })
    if complete:
        completed_at = (datetime.fromisoformat(last_decision.timestamp.replace("Z", "+00:00"))
                        + timedelta(microseconds=1)).isoformat().replace("+00:00", "Z")
        workspace.events.append("RUN_COMPLETED", layer="semantic", timestamp=completed_at)
        if duplicate_completion:
            workspace.events.append("RUN_COMPLETED", layer="semantic", timestamp=completed_at)
    write_resumption_status(workspace, terminal_status="RUN_COMPLETED_OBSERVED" if complete else "INTERRUPTED",
                            process_state="STOPPED", root_thread_id="root-split",
                            observations=[{"turn_id": "turn-split"}])
    captured_at = ((datetime.fromisoformat(last_decision.timestamp.replace("Z", "+00:00"))
                    + timedelta(microseconds=2)).isoformat().replace("+00:00", "Z")
                   if complete else utc_now())
    append_jsonl(workspace.raw_events_path, {"captured_at": captured_at,
                                             "direction": "server_to_client", "payload": {
        "method": "turn/completed", "params": {"threadId": "root-split",
                                                 "turn": {"id": "turn-split", "status": "completed"}}}})


def approve(workspace: RunWorkspace, store: HumanDecisionStore, review) -> None:
    decision = store.record(review, human_actor_id="INVESTIGADOR", outcome="APPROVED")
    workspace.events.append("GATE_DECIDED", layer="semantic", gate={
        "gate_id": "S07/S08", "status": "APPROVED",
        "decided_by_human_actor_id": "INVESTIGADOR",
        "reviewed_artifact_refs": review.gate["reviewed_artifact_refs"],
    })
    completed_at = (datetime.fromisoformat(decision.timestamp.replace("Z", "+00:00"))
                    + timedelta(microseconds=1)).isoformat().replace("+00:00", "Z")
    workspace.events.append("RUN_COMPLETED", layer="semantic", timestamp=completed_at)


def verified(workspace: RunWorkspace, target: Path):
    return validate(workspace, target, task_sha256=digest(b"task"), instance_id="X")


def test_capture_invalid_markdown_and_replay_added_modified_deleted(tmp_path: Path) -> None:
    workspace, target, store, review = setup_candidate(tmp_path)
    original_index = (target / ".git" / "index").read_bytes()
    manifest_path = capture(workspace, target, review)
    assert (target / ".git" / "index").read_bytes() == original_index
    approve(workspace, store, review)
    result = verified(workspace, target)
    assert result["patch_sha256"] != result["change_set"]["digest"]
    assert set(result["changed_paths"]) == {"original.py", "removed.txt", "added.py"}
    assert b"diff --git a/added.py b/added.py" in result["patch_bytes"]
    assert result["replay"]["exact_candidate"]
    assert manifest_path.is_file()


def test_conflicting_changeset_revision_blocks_capture_and_export(tmp_path: Path) -> None:
    workspace, target, store, review = setup_candidate(tmp_path)
    record = next(row for row in read_jsonl(workspace.artifacts_path)
                  if row["artifact_type"] == "ChangeSet")
    conflicting = dict(record, digest=sha256_bytes(b"second ChangeSet r1"))
    append_jsonl(workspace.artifacts_path, conflicting)
    registry_before = workspace.artifacts_path.read_bytes()
    events_before = workspace.framework_events_path.read_bytes()

    with pytest.raises(ArtifactRevisionConflict, match="2 publications: A:ChangeSet"):
        capture(workspace, target, review)
    with pytest.raises(ArtifactRevisionConflict, match="2 publications: A:ChangeSet"):
        store.record(review, human_actor_id="INVESTIGADOR", outcome="APPROVED")
    with pytest.raises(ValueError, match="capture is missing"):
        verified(workspace, target)
    assert not (workspace.observer_dir / "evaluation-patch-index.jsonl").exists()
    assert not workspace.human_decisions_path.exists()
    assert workspace.artifacts_path.read_bytes() == registry_before
    assert workspace.framework_events_path.read_bytes() == events_before


def test_observed_conflict_can_finish_and_export_final_checkout(
    tmp_path: Path, monkeypatch,
) -> None:
    workspace, target, store, original_review = setup_candidate(tmp_path)
    record = next(row for row in read_jsonl(workspace.artifacts_path)
                  if row["artifact_type"] == "ChangeSet")
    conflicting = dict(record, digest=sha256_bytes(b"rewritten ChangeSet r1"))
    Path(workspace.root / record["ref"]).write_bytes(b"rewritten ChangeSet r1")
    append_jsonl(workspace.artifacts_path, conflicting)
    registry_before = workspace.artifacts_path.read_bytes()

    with pytest.raises(ArtifactRevisionConflict):
        store.pending_gate("S07/S08")
    review = store.pending_gate("S07/S08", observe_inconsistent=True)
    assert review.artifacts[0]["anomaly"]["reason"] == "ARTIFACT_REVISION_CONFLICT"
    assert Path(review.artifacts[0]["snapshot_path"]).read_bytes() == b"rewritten ChangeSet r1"
    decision = store.record(review, human_actor_id="INVESTIGADOR", outcome="APPROVED")
    assert decision.source_of_confirmation == "interactive_terminal_observational"
    assert decision.artifact_anomalies
    assert not any(event["event"] == "GATE_DECIDED" for event in workspace.events.read())

    # Final code is captured after the actual run conclusion, not at Gate display.
    (target / "original.py").write_text("final correction\n", encoding="utf-8")
    completed_at = (datetime.fromisoformat(decision.timestamp.replace("Z", "+00:00"))
                    + timedelta(microseconds=1)).isoformat().replace("+00:00", "Z")
    workspace.events.append("RUN_COMPLETED", layer="semantic", timestamp=completed_at)
    path = capture(workspace, target, review, after_completion=True)
    result = verified(workspace, target)
    assert path.is_file()
    assert result["capture_phase"] == "AFTER_RUN_COMPLETED"
    assert result["change_set"]["anomaly"]["reason"] == "ARTIFACT_REVISION_CONFLICT"
    assert b"final correction" in result["patch_bytes"]
    assert result["replay"]["exact_candidate"]
    assert workspace.artifacts_path.read_bytes() == registry_before
    scripts = Path(__file__).resolve().parents[1] / "scripts"
    sys.path.insert(0, str(scripts))
    import export_featurebench_prediction as exporter

    descriptor = tmp_path / "task.json"
    descriptor.write_text(json.dumps({
        "label": "fixture", "instance_id": "X", "repository": "local/synthetic",
        "base_sha": workspace.manifest()["base_sha"], "problem_statement": "fixture only",
    }), encoding="utf-8")
    output = tmp_path / "prediction.jsonl"
    monkeypatch.setattr(exporter, "ROOT", workspace.root)
    monkeypatch.setattr(sys, "argv", ["export_featurebench_prediction.py",
        "--run-id", workspace.run_id, "--task", str(descriptor),
        "--target-repo", str(target), "--output", str(output)])
    assert exporter.main() == 0
    prediction = json.loads(output.read_text(encoding="utf-8"))
    assert prediction["model_patch"].encode("utf-8") == result["patch_bytes"]


def test_split_final_gates_export_final_patch_without_relabeling_gate(
    tmp_path: Path, monkeypatch,
) -> None:
    workspace, target, store, reviews = setup_candidate(tmp_path, with_test=True, split=True)
    approve_split(workspace, store, reviews, duplicate_completion=True)
    original_events = workspace.framework_events_path.read_bytes()
    closure = FinalReviewSet(reviews)
    manifest_path = capture(workspace, target, closure, after_completion=True)
    write_resumption_status(workspace, capture_status="EVALUATION_PATCH_CAPTURED",
                            evaluation_patch_capture_ref=str(manifest_path))
    result = verified(workspace, target)
    assert result["closure_mode"] == "SPLIT_NONCANONICAL"
    assert result["gate_ids"] == ["S07", "S08"]
    assert result["gate_id"] is None
    assert len(result["human_final_decisions"]) == 2
    assert result["capture_phase"] == "AFTER_RUN_COMPLETED"
    assert result["test_paths"] == ["tests/test_added.py"]
    assert b"tests/test_added.py" not in result["patch_bytes"]
    assert result["replay"]["exact_candidate"]
    assert manifest_path.is_file()
    assert workspace.framework_events_path.read_bytes() == original_events
    assert [row["event"] for row in read_jsonl(workspace.framework_events_path)].count("RUN_COMPLETED") == 2

    scripts = Path(__file__).resolve().parents[1] / "scripts"
    sys.path.insert(0, str(scripts))
    import export_featurebench_prediction as exporter
    descriptor = tmp_path / "task.json"
    descriptor.write_text(json.dumps({
        "label": "fixture", "instance_id": "X", "repository": "local/synthetic",
        "base_sha": workspace.manifest()["base_sha"], "problem_statement": "fixture only",
    }), encoding="utf-8")
    output = tmp_path / "split-prediction.jsonl"
    monkeypatch.setattr(exporter, "ROOT", workspace.root)
    monkeypatch.setattr(sys, "argv", ["export_featurebench_prediction.py",
        "--run-id", workspace.run_id, "--task", str(descriptor),
        "--target-repo", str(target), "--output", str(output)])
    assert exporter.main() == 0
    assert json.loads(output.read_text(encoding="utf-8"))["model_patch"].encode("utf-8") == result["patch_bytes"]


def test_split_final_gates_require_both_approvals_and_completion(tmp_path: Path) -> None:
    workspace, target, store, reviews = setup_candidate(tmp_path, split=True)
    store.record(reviews[0], human_actor_id="INVESTIGADOR", outcome="APPROVED")
    workspace.events.append("GATE_DECIDED", layer="semantic", gate={
        "gate_id": "S07", "status": "APPROVED",
        "decided_by_human_actor_id": "INVESTIGADOR",
        "reviewed_artifact_refs": reviews[0].gate["reviewed_artifact_refs"],
    })
    workspace.events.append("RUN_COMPLETED", layer="semantic")
    with pytest.raises(ValueError, match="pending Gate|approval"):
        capture(workspace, target, FinalReviewSet(reviews), after_completion=True)
    assert not (workspace.observer_dir / "evaluation-patch-index.jsonl").exists()

    # Both human approvals without a native completion are also insufficient.
    (tmp_path / "second").mkdir()
    workspace2, target2, store2, reviews2 = setup_candidate(tmp_path / "second", split=True)
    approve_split(workspace2, store2, reviews2, complete=False)
    with pytest.raises(ValueError, match="RUN_COMPLETED"):
        capture(workspace2, target2, FinalReviewSet(reviews2), after_completion=True)


def test_split_final_gate_review_update_keeps_exact_lifecycle(tmp_path: Path) -> None:
    workspace, target, store, reviews = setup_candidate(tmp_path, split=True)
    workspace.events.append("GATE_REVIEW_UPDATED", layer="semantic", gate_id="S07",
                            status="PENDING", reviewed_artifact_refs=reviews[0].gate["reviewed_artifact_refs"])
    current = (store.pending_gate("S07"), reviews[1])
    approve_split(workspace, store, current)
    manifest = capture(workspace, target, FinalReviewSet(current), after_completion=True)
    write_resumption_status(workspace, capture_status="EVALUATION_PATCH_CAPTURED",
                            evaluation_patch_capture_ref=str(manifest))
    assert verified(workspace, target)["gate_lifecycle_ids"] == [review.lifecycle_id for review in current]


def test_split_final_review_rejects_changed_artifact_or_checkout(tmp_path: Path) -> None:
    workspace, target, store, reviews = setup_candidate(tmp_path, split=True)
    approve_split(workspace, store, reviews)
    artifact = workspace.run_dir / "artifacts" / "changeset.md"
    original = artifact.read_bytes()
    artifact.write_bytes(b"tampered after review")
    with pytest.raises(ValueError, match="Artifact bytes changed"):
        capture(workspace, target, FinalReviewSet(reviews), after_completion=True)
    artifact.write_bytes(original)
    manifest_path = capture(workspace, target, FinalReviewSet(reviews), after_completion=True)
    write_resumption_status(workspace, capture_status="EVALUATION_PATCH_CAPTURED",
                            evaluation_patch_capture_ref=str(manifest_path))
    code_before = (target / "original.py").read_bytes()
    (target / "original.py").write_text("tampered candidate\n", encoding="utf-8")
    with pytest.raises(ValueError, match="candidate changed"):
        verified(workspace, target)
    (target / "original.py").write_bytes(code_before)
    patch = manifest_path.with_name("evaluation.patch")
    patch_before = patch.read_bytes()
    patch.write_bytes(patch_before + b"tampered")
    with pytest.raises(ValueError, match="patch digest"):
        verified(workspace, target)
    patch.write_bytes(patch_before)
    write_resumption_status(workspace, terminal_status="TURN_COMPLETED_WITHOUT_RUN_COMPLETED")
    with pytest.raises(ValueError, match="native terminal turn"):
        verified(workspace, target)


def test_no_final_capture_before_run_completion(tmp_path: Path) -> None:
    workspace, target, _store, review = setup_candidate(tmp_path)
    with pytest.raises(ValueError, match="RUN_COMPLETED"):
        capture(workspace, target, review, after_completion=True)
    assert not (workspace.observer_dir / "evaluation-patch-index.jsonl").exists()


def test_final_patch_excludes_test_paths_but_tracks_full_checkout(tmp_path: Path) -> None:
    workspace, target, store, review = setup_candidate(tmp_path, with_test=True)
    (target / "__pycache__").mkdir()
    (target / "__pycache__" / "module.pyc").write_bytes(b"generated")
    approve(workspace, store, review)
    capture(workspace, target, review, after_completion=True)
    result = verified(workspace, target)
    assert result["test_paths"] == ["tests/test_added.py"]
    assert result["provenance_status"] == "TEST_PATHS_EXCLUDED"
    assert b"tests/test_added.py" not in result["patch_bytes"]
    assert b"added.py" in result["patch_bytes"]
    assert result["full_checkout_tree"] != result["candidate_tree"]
    assert result["excluded_generated_paths"] == ["__pycache__/module.pyc"]
    assert b"module.pyc" not in result["patch_bytes"]
    (target / "tests" / "test_added.py").write_text("changed\n", encoding="utf-8")
    with pytest.raises(ValueError, match="candidate changed"):
        verified(workspace, target)


def test_observed_review_rejects_changed_anomaly_before_confirmation(tmp_path: Path) -> None:
    workspace, _target, store, _original_review = setup_candidate(tmp_path)
    record = next(row for row in read_jsonl(workspace.artifacts_path)
                  if row["artifact_type"] == "ChangeSet")
    append_jsonl(workspace.artifacts_path, dict(record, digest=sha256_bytes(b"other")))
    review = store.pending_gate("S07/S08", observe_inconsistent=True)
    append_jsonl(workspace.artifacts_path, dict(record, digest=sha256_bytes(b"third")))
    with pytest.raises(ValueError, match="anomalies changed"):
        store.record(review, human_actor_id="INVESTIGADOR", outcome="APPROVED")
    assert not workspace.human_decisions_path.exists()


def test_export_rejects_missing_approval_or_later_mutation(tmp_path: Path) -> None:
    workspace, target, store, review = setup_candidate(tmp_path)
    capture(workspace, target, review)
    with pytest.raises(ValueError, match="approval"):
        verified(workspace, target)
    approve(workspace, store, review)
    (target / "added.py").write_text("altered\n")
    with pytest.raises(ValueError, match="candidate changed"):
        verified(workspace, target)


def test_tampered_patch_manifest_and_review_are_rejected(tmp_path: Path) -> None:
    workspace, target, store, review = setup_candidate(tmp_path)
    path = capture(workspace, target, review)
    approve(workspace, store, review)
    patch = path.with_name("evaluation.patch")
    original = patch.read_bytes()
    patch.write_bytes(original + b"# tampered\n")
    with pytest.raises(ValueError, match="patch digest"):
        verified(workspace, target)
    patch.write_bytes(original)
    original_manifest = path.read_bytes()
    path.write_bytes(original_manifest + b" ")
    with pytest.raises(ValueError, match="manifest digest"):
        verified(workspace, target)
    path.write_bytes(original_manifest)
    artifact = workspace.run_dir / "artifacts" / "changeset.md"
    artifact.write_text("changed", encoding="utf-8")
    with pytest.raises(ValueError, match="Artifact physical digest"):
        verified(workspace, target)


def test_tampered_human_review_digest_is_rejected(tmp_path: Path) -> None:
    workspace, target, store, review = setup_candidate(tmp_path)
    capture(workspace, target, review)
    approve(workspace, store, review)
    decisions = workspace.human_decisions_path
    row = json.loads(decisions.read_text(encoding="utf-8"))
    row["reviewed_artifact_digests"][0]["digest"] = "sha256:" + "0" * 64
    decisions.write_text(json.dumps(row) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="reviewed different Artifact"):
        verified(workspace, target)


def test_incomplete_patch_replay_rejects_different_tree(tmp_path: Path) -> None:
    workspace, target, _store, _review = setup_candidate(tmp_path)
    full = snapshot(target, workspace.manifest()["base_sha"])
    incomplete = full["patch"].split(b"diff --git a/added.py b/added.py")[0]
    with pytest.raises((ValueError, RuntimeError)):
        reproduce(target, workspace.manifest()["base_sha"], incomplete,
                  full["tree"], full["files"])


def test_unresolved_test_provenance_blocks_formal_export(tmp_path: Path) -> None:
    workspace, target, store, review = setup_candidate(tmp_path, with_test=True)
    path = capture(workspace, target, review)
    approve(workspace, store, review)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["test_paths"] == ["tests/test_added.py"]
    assert data["provenance_status"] == "UNRESOLVED"
    assert b"tests/test_added.py" in path.with_name("evaluation.patch").read_bytes()
    with pytest.raises(ValueError, match="provenance unresolved"):
        verified(workspace, target)


def test_feedback_revision_uses_only_approved_capture(tmp_path: Path) -> None:
    workspace, target, store, first = setup_candidate(tmp_path)
    first_path = capture(workspace, target, first)
    store.record(first, human_actor_id="INVESTIGADOR", outcome="FEEDBACK", feedback="Revise")
    workspace.events.append("GATE_REVIEW_UPDATED", layer="semantic", gate_id="S07/S08",
                            status="PENDING", review_update_kind="ARTIFACT_REFRESH",
                            reviewed_artifact_refs=first.gate["reviewed_artifact_refs"])
    second = store.pending_gate("S07/S08")
    second_path = capture(workspace, target, second)
    approve(workspace, store, second)
    assert first_path != second_path
    assert verified(workspace, target)["manifest_ref"] == str(second_path)


def test_sanitized_descriptor_exports_captured_patch_not_markdown(
    tmp_path: Path, monkeypatch,
) -> None:
    workspace, target, store, review = setup_candidate(tmp_path)
    capture(workspace, target, review)
    approve(workspace, store, review)
    scripts = Path(__file__).resolve().parents[1] / "scripts"
    sys.path.insert(0, str(scripts))
    import export_featurebench_prediction as exporter

    descriptor = tmp_path / "task.json"
    descriptor.write_text(json.dumps({
        "label": "fixture", "instance_id": "X", "repository": "local/synthetic",
        "base_sha": workspace.manifest()["base_sha"], "problem_statement": "fixture only",
    }), encoding="utf-8")
    output = tmp_path / "prediction.jsonl"
    monkeypatch.setattr(exporter, "ROOT", workspace.root)
    monkeypatch.setattr(sys, "argv", ["export_featurebench_prediction.py",
        "--run-id", workspace.run_id, "--task", str(descriptor),
        "--target-repo", str(target), "--output", str(output)])
    assert exporter.main() == 0
    prediction = json.loads(output.read_text(encoding="utf-8"))
    assert prediction["instance_id"] == "X"
    assert prediction["model_patch"].startswith("diff --git ")
    assert digest(prediction["model_patch"].encode("utf-8")) == verified(workspace, target)["patch_sha256"]
    assert "invalid diff in ChangeSet" not in prediction["model_patch"]


def test_enriched_human_and_gate_refs_validate_without_rewriting(tmp_path: Path) -> None:
    workspace, target, store, review = setup_candidate(tmp_path)
    capture(workspace, target, review)
    approve(workspace, store, review)
    records = {row["artifact_id"]: row for row in read_jsonl(workspace.artifacts_path)}
    decision = read_jsonl(workspace.human_decisions_path)[0]
    events = read_jsonl(workspace.framework_events_path)
    for ref in decision["reviewed_artifact_refs"]:
        ref.update({key: records[ref["artifact_id"]][key] for key in ("ref", "digest")})
    for event in events:
        if event["event"] in {"GATE_REQUESTED", "GATE_DECIDED"}:
            event["gate"]["reviewed_artifact_refs"] = [dict(ref) for ref in decision["reviewed_artifact_refs"]]
    workspace.human_decisions_path.write_text(json.dumps(decision) + "\n", encoding="utf-8")
    workspace.framework_events_path.write_text(
        "\n".join(json.dumps(row) for row in events) + "\n", encoding="utf-8")
    before = (workspace.human_decisions_path.read_bytes(), workspace.framework_events_path.read_bytes())
    assert verified(workspace, target)["replay"]["exact_candidate"]
    assert (workspace.human_decisions_path.read_bytes(), workspace.framework_events_path.read_bytes()) == before
    assert set(decision["reviewed_artifact_refs"][0]) - {"artifact_id", "artifact_type", "revision"}


@pytest.mark.parametrize("field,value", [
    ("artifact_id", "A:Other:X"), ("artifact_type", "TestSuite"),
    ("revision", 99), ("ref", "wrong/path"), ("digest", "sha256:" + "0" * 64),
])
def test_contradictory_enriched_human_ref_blocks_export(tmp_path: Path, field: str, value: object) -> None:
    workspace, target, store, review = setup_candidate(tmp_path)
    capture(workspace, target, review)
    approve(workspace, store, review)
    decision = read_jsonl(workspace.human_decisions_path)[0]
    decision["reviewed_artifact_refs"][0][field] = value
    workspace.human_decisions_path.write_text(json.dumps(decision) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="reviewed different Artifact"):
        verified(workspace, target)


def test_duplicate_and_ambiguous_enriched_refs_block_export(tmp_path: Path) -> None:
    workspace, target, store, review = setup_candidate(tmp_path)
    capture(workspace, target, review)
    approve(workspace, store, review)
    decision = read_jsonl(workspace.human_decisions_path)[0]
    decision["reviewed_artifact_refs"][1] = decision["reviewed_artifact_refs"][0]
    workspace.human_decisions_path.write_text(json.dumps(decision) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="reviewed different Artifact"):
        verified(workspace, target)
    decision["reviewed_artifact_refs"] = review.gate["reviewed_artifact_refs"]
    workspace.human_decisions_path.write_text(json.dumps(decision) + "\n", encoding="utf-8")
    record = next(row for row in read_jsonl(workspace.artifacts_path)
                  if row["artifact_type"] == "ChangeSet")
    append_jsonl(workspace.artifacts_path, record)
    with pytest.raises(ValueError, match="registry identity mismatch|reviewed different Artifact"):
        verified(workspace, target)


def test_enriched_gate_decision_mismatch_blocks_export(tmp_path: Path) -> None:
    workspace, target, store, review = setup_candidate(tmp_path)
    capture(workspace, target, review)
    approve(workspace, store, review)
    events = read_jsonl(workspace.framework_events_path)
    decided = next(row for row in events if row["event"] == "GATE_DECIDED")
    decided["gate"]["reviewed_artifact_refs"][0]["digest"] = "sha256:" + "0" * 64
    workspace.framework_events_path.write_text(
        "\n".join(json.dumps(row) for row in events) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="final Gate approval"):
        verified(workspace, target)


def test_historical_head_requires_explicit_matching_identity(tmp_path: Path) -> None:
    workspace, target, store, review = setup_candidate(tmp_path)
    capture(workspace, target, review)
    approve(workspace, store, review)
    original = workspace.manifest()["framework_head"]
    (workspace.root / "marker").write_text("new instrumentation\n", encoding="utf-8")
    git(workspace.root, "add", "marker")
    git(workspace.root, "-c", "user.name=Test", "-c", "user.email=t@example.com", "commit", "-qm", "new")
    with pytest.raises(ValueError, match="framework HEAD changed"):
        verified(workspace, target)
    assert validate(workspace, target, task_sha256=digest(b"task"), instance_id="X",
                    historical_framework_head=original)["replay"]["exact_candidate"]
    with pytest.raises(ValueError, match="historical framework identity"):
        validate(workspace, target, task_sha256=digest(b"task"), instance_id="X",
                 historical_framework_head="0" * 40)


def test_native_verifier_provenance_and_derived_patch(tmp_path: Path) -> None:
    from historical_p0_postprocess import derive
    workspace, target, _store, _review = setup_candidate(tmp_path)
    (target / "removed.txt").write_text("remove\n", encoding="utf-8")
    (target / "added.py").unlink()
    test = target / "verifier_tests_stub_generator.py"
    test.write_text("assert True\n", encoding="utf-8")
    suite = workspace.run_dir / "artifacts" / "testsuite-r2.md"
    suite.write_text("# TestSuite r2\n- Verifier-owned test file: `verifier_tests_stub_generator.py`\n"
                     f"- Digest: `{digest(test.read_bytes())}`\n", encoding="utf-8")
    workspace.artifacts.publish(artifact_id="A:TestSuite:X", artifact_type="TestSuite",
                                ref=suite.relative_to(workspace.root).as_posix(),
                                digest=digest(suite.read_bytes()),
                                logical_producer_agent_id="T:VERIFIER", logical_producer_role="verifier")
    changed = snapshot(target, workspace.manifest()["base_sha"])
    assert proven_verifier_tests(workspace, target, changed["changed_paths"]) == {}
    append_jsonl(workspace.raw_events_path, {"evidence_ref": "raw:test:1", "payload": {
        "method": "turn/diff/updated", "params": {"threadId": "T:VERIFIER",
        "diff": "diff --git a/verifier_tests_stub_generator.py b/verifier_tests_stub_generator.py\n"
                "new file mode 100644\n"}}})
    proof = proven_verifier_tests(workspace, target, changed["changed_paths"])
    assert list(proof) == ["verifier_tests_stub_generator.py"]
    captured = {"base_sha": workspace.manifest()["base_sha"], "patch_bytes": changed["patch"],
                "changed_paths": changed["changed_paths"]}
    patch, tree, replay = derive(target, captured, "original.py", "verifier_tests_stub_generator.py")
    assert replay["tree"] == tree and replay["exact_candidate"]
    assert b"verifier_tests_stub_generator.py" not in patch
    assert b"original.py" in patch
    with pytest.raises(ValueError, match="unaccounted changed paths"):
        derive(target, captured, "wrong.py", "verifier_tests_stub_generator.py")


@pytest.mark.parametrize("technical_error", [False, True])
def test_wrapper_separates_patch_application_from_evaluator_error(
    tmp_path: Path, monkeypatch, technical_error: bool,
) -> None:
    from types import SimpleNamespace
    workspace, target, store, review = setup_candidate(tmp_path)
    capture(workspace, target, review)
    approve(workspace, store, review)
    captured = verified(workspace, target)
    prediction = tmp_path / "prediction.jsonl"
    prediction.write_text(json.dumps({"instance_id": "X",
        "model_patch": captured["patch_bytes"].decode("utf-8"),
        "model_name_or_path": "core-v1/fixture"}) + "\n", encoding="utf-8")
    scripts = Path(__file__).resolve().parents[1] / "scripts"
    sys.path.insert(0, str(scripts))
    import run_featurebench_eval as wrapper
    monkeypatch.setattr(wrapper, "ROOT", workspace.root)
    monkeypatch.setattr(wrapper, "validate", lambda *_args, **_kwargs: captured)
    monkeypatch.setattr(wrapper.shutil, "which", lambda _: "fixture-fb")

    def fake_run(_cmd, **_kwargs):
        if not technical_error:
            report = workspace.run_dir / "oracle" / "eval_outputs" / "X" / "attempt-1" / "report.json"
            report.parent.mkdir(parents=True, exist_ok=True)
            report.write_text(json.dumps({"X": {
                "featurebench_eval_completed": True, "n_attempt": 1, "resolved": False,
                "patch_successfully_applied": False, "pass_rate": 0,
                "tests_status": {"FAIL_TO_PASS": {"success": [], "failure": []},
                                 "PASS_TO_PASS": {"success": [], "failure": []}},
            }}), encoding="utf-8")
        return SimpleNamespace(returncode=1 if technical_error else 0, stdout="", stderr="")

    monkeypatch.setattr(wrapper.subprocess, "run", fake_run)
    monkeypatch.setattr(sys, "argv", ["run_featurebench_eval.py", "--run-id", workspace.run_id,
                                       "--predictions", str(prediction)])
    assert wrapper.main() == (1 if technical_error else 0)
    metadata = json.loads((workspace.root / "evaluation" / "featurebench" /
                           "case05-test-eval-invocation.json").read_text(encoding="utf-8"))
    assert metadata["evaluation_status"] == (
        "EVALUATOR_TECHNICAL_ERROR" if technical_error else "PATCH_APPLICATION_ERROR")
