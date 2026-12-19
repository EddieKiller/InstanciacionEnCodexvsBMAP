from __future__ import annotations

from pathlib import Path
import json

import pytest

from core_v1.resumption import (ArtifactRevisionConflict, GateRequestError, HumanDecisionStore,
                                NativeResumptionSession)
from core_v1.run import RunWorkspace
from core_v1.storage import append_jsonl, read_jsonl, sha256_bytes


def _workspace(tmp_path: Path) -> RunWorkspace:
    workspace = RunWorkspace(tmp_path, "D28")
    workspace.initialize({
        "run_id": "D28",
        "repository": "local/target",
        "base_sha": "a" * 40,
    })
    artifact = workspace.run_dir / "artifacts" / "specification-r1.md"
    artifact.parent.mkdir(parents=True, exist_ok=True)
    artifact.write_text("# exact specification\n", encoding="utf-8")
    record = workspace.artifacts.publish(
        artifact_id="A:Specification:D28",
        artifact_type="Specification",
        ref=str(artifact),
        digest=sha256_bytes(artifact.read_bytes()),
        logical_producer_agent_id="A:D28:D",
        logical_producer_role="decomposer",
    )
    workspace.events.append(
        "GATE_REQUESTED",
        layer="semantic",
        gate={
            "gate_id": "S01",
            "purpose": "Review exact Specification.",
            "status": "PENDING",
            "feedback": None,
            "requested_by": {"agent_id": "A:D28:OR", "role": "orchestrator"},
            "decided_by_human_actor_id": None,
            "reviewed_artifact_refs": [record.as_ref().to_dict()],
        },
    )
    return workspace


def test_human_decision_requires_exact_unchanged_review_set(tmp_path: Path) -> None:
    workspace = _workspace(tmp_path)
    store = HumanDecisionStore(workspace)
    review = store.pending_gate()
    artifact = workspace.run_dir / "artifacts" / "specification-r1.md"
    artifact.write_text("changed after display\n", encoding="utf-8")

    with pytest.raises(ValueError, match="digest mismatch"):
        store.record(review, human_actor_id="RESEARCHER", outcome="APPROVED")
    assert not workspace.human_decisions_path.exists()


@pytest.mark.parametrize("different_digest", [False, True])
def test_duplicate_artifact_revision_blocks_gate_without_mutating_run(
    tmp_path: Path, different_digest: bool,
) -> None:
    workspace = _workspace(tmp_path)
    original = next(row for row in read_jsonl(workspace.artifacts_path)
                    if row.get("artifact_type") == "Specification")
    review = HumanDecisionStore(workspace).pending_gate("S01")
    duplicate = dict(original)
    if different_digest:
        duplicate["digest"] = sha256_bytes(b"rewritten revision")
        Path(original["ref"]).write_bytes(b"rewritten revision")
    append_jsonl(workspace.artifacts_path, duplicate)
    registry_before = workspace.artifacts_path.read_bytes()
    events_before = workspace.framework_events_path.read_bytes()

    with pytest.raises(ArtifactRevisionConflict, match="2 publications"):
        HumanDecisionStore(workspace).pending_gate("S01")
    with pytest.raises(ArtifactRevisionConflict, match="2 publications"):
        HumanDecisionStore(workspace).record(
            review, human_actor_id="INVESTIGADOR", outcome="APPROVED"
        )
    assert workspace.artifacts_path.read_bytes() == registry_before
    assert workspace.framework_events_path.read_bytes() == events_before
    assert not workspace.human_decisions_path.exists()


def test_parent_relative_artifact_ref_is_readable_without_rewriting_evidence(tmp_path: Path) -> None:
    import json
    workspace = _workspace(tmp_path)
    original = json.loads(workspace.artifacts_path.read_text(encoding="utf-8").splitlines()[-1])
    original["ref"] = f"{tmp_path.name}/.framework/runs/D28/artifacts/specification-r1.md"
    lines = workspace.artifacts_path.read_text(encoding="utf-8").splitlines()
    lines[-1] = json.dumps(original)
    workspace.artifacts_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    before = workspace.artifacts_path.read_bytes()
    store = HumanDecisionStore(workspace)

    review = store.pending_gate("S01")

    assert review.artifacts[0]["ref"] == original["ref"]
    assert review.artifacts[0]["resolution_mode"] == "FRAMEWORK_PARENT_RELATIVE"
    assert Path(review.artifacts[0]["physical_path"]).read_text(encoding="utf-8") == "# exact specification\n"
    assert workspace.artifacts_path.read_bytes() == before
    decision = store.record(review, human_actor_id="INVESTIGADOR", outcome="APPROVED")
    assert decision.reviewed_artifact_digests[0]["ref"] == original["ref"]


def test_framework_directory_relative_ref_is_observed_without_rewriting(tmp_path: Path) -> None:
    workspace = _workspace(tmp_path)
    rows = read_jsonl(workspace.artifacts_path)
    rows[-1]["ref"] = "runs/D28/artifacts/specification-r1.md"
    workspace.artifacts_path.write_text("\n".join(json.dumps(row) for row in rows) + "\n",
                                        encoding="utf-8")
    before = workspace.artifacts_path.read_bytes()

    review = HumanDecisionStore(workspace).pending_gate("S01")

    assert review.artifacts[0]["ref"] == rows[-1]["ref"]
    assert review.artifacts[0]["resolution_mode"] == "FRAMEWORK_DIRECTORY_RELATIVE"
    assert review.artifacts[0]["digest"] == rows[-1]["digest"]
    assert workspace.artifacts_path.read_bytes() == before
    assert not workspace.human_decisions_path.exists()


def test_framework_directory_ref_rejects_ambiguous_physical_paths(tmp_path: Path) -> None:
    workspace = _workspace(tmp_path)
    rows = read_jsonl(workspace.artifacts_path)
    rows[-1]["ref"] = "runs/D28/artifacts/specification-r1.md"
    workspace.artifacts_path.write_text("\n".join(json.dumps(row) for row in rows) + "\n",
                                        encoding="utf-8")
    competing = tmp_path / rows[-1]["ref"]
    competing.parent.mkdir(parents=True)
    competing.write_text("different bytes", encoding="utf-8")

    with pytest.raises(ValueError, match="ambiguous reviewed Artifact ref resolution"):
        HumanDecisionStore(workspace).pending_gate("S01")
    assert not workspace.human_decisions_path.exists()


def test_framework_directory_ref_does_not_resolve_another_run(tmp_path: Path) -> None:
    workspace = _workspace(tmp_path)
    rows = read_jsonl(workspace.artifacts_path)
    rows[-1]["ref"] = "runs/OTHER/artifacts/specification-r1.md"
    workspace.artifacts_path.write_text("\n".join(json.dumps(row) for row in rows) + "\n",
                                        encoding="utf-8")

    with pytest.raises(ValueError, match="not scoped to this run"):
        HumanDecisionStore(workspace).pending_gate("S01")
    assert not workspace.human_decisions_path.exists()


@pytest.mark.parametrize("unsafe_ref", [
    "runs/D28/artifacts/../other.md",
    "runs/D28/artifacts/nested/../../other.md",
    "Runs/D28/artifacts/specification-r1.md",
    "runs/D28/other/specification-r1.md",
])
def test_framework_directory_ref_rejects_traversal_and_other_shapes(
    tmp_path: Path, unsafe_ref: str,
) -> None:
    workspace = _workspace(tmp_path)
    rows = read_jsonl(workspace.artifacts_path)
    rows[-1]["ref"] = unsafe_ref
    workspace.artifacts_path.write_text("\n".join(json.dumps(row) for row in rows) + "\n",
                                        encoding="utf-8")

    with pytest.raises(ValueError, match="path traversal|not scoped to this run"):
        HumanDecisionStore(workspace).pending_gate("S01")
    assert not workspace.human_decisions_path.exists()


def test_parent_relative_artifact_ref_rejects_ambiguous_physical_paths(tmp_path: Path) -> None:
    workspace = _workspace(tmp_path)
    store = HumanDecisionStore(workspace)
    ref = f"{tmp_path.name}/.framework/runs/D28/artifacts/specification-r1.md"
    nested = tmp_path / ref
    nested.parent.mkdir(parents=True, exist_ok=True)
    nested.write_text("other bytes", encoding="utf-8")
    with pytest.raises(ValueError, match="ambiguous"):
        store._artifact_path(ref)


def test_feedback_is_observer_evidence_and_does_not_approve_gate(tmp_path: Path) -> None:
    workspace = _workspace(tmp_path)
    decision = HumanDecisionStore(workspace).record(
        HumanDecisionStore(workspace).pending_gate(),
        human_actor_id="RESEARCHER",
        outcome="FEEDBACK",
        feedback="Clarify the boundary assumption.",
    )

    assert decision.outcome == "FEEDBACK"
    assert decision.gate_id == "S01"
    assert workspace.events.read()[-1]["event"] == "GATE_REQUESTED"
    assert workspace.human_decisions_path.is_file()


def test_gate_review_update_reconstructs_current_artifacts_and_history(tmp_path: Path) -> None:
    workspace = _workspace(tmp_path)
    artifact = workspace.run_dir / "artifacts" / "specification-r2.md"
    artifact.write_text("# revised specification\n", encoding="utf-8")
    record = workspace.artifacts.publish(
        artifact_id="A:Specification:D28",
        artifact_type="Specification",
        ref=str(artifact),
        digest=sha256_bytes(artifact.read_bytes()),
        logical_producer_agent_id="A:D28:D",
        logical_producer_role="decomposer",
    )
    workspace.events.append(
        "GATE_REVIEW_UPDATED", layer="semantic", gate_id="S01", status="PENDING",
        review_update_kind="ARTIFACT_REFRESH", feedback=None,
        reviewed_artifact_refs=[record.as_ref().to_dict()],
    )

    review = HumanDecisionStore(workspace).pending_gate("S01")

    assert review.gate["reviewed_artifact_refs"] == [record.as_ref().to_dict()]
    assert len(review.history) == 2
    assert review.gate["status"] == "PENDING"


def test_conflicting_pending_gate_requests_stop_resolution(tmp_path: Path) -> None:
    workspace = _workspace(tmp_path)
    original = next(item for item in workspace.artifacts.all()
                    if item.artifact_type == "Specification")
    workspace.events.append(
        "GATE_REQUESTED", layer="semantic", gate={
            "gate_id": "S01", "purpose": "Conflicting request", "status": "PENDING",
            "feedback": None, "requested_by": {"agent_id": "A:other", "role": "orchestrator"},
            "decided_by_human_actor_id": None,
            "reviewed_artifact_refs": [{**original.as_ref().to_dict(), "revision": 2}],
        },
    )

    with pytest.raises(GateRequestError, match="CONFLICTING_GATE_REQUESTS"):
        HumanDecisionStore(workspace).pending_gate("S01")


def test_identical_pending_requests_are_preserved_and_blocked(tmp_path: Path) -> None:
    workspace = _workspace(tmp_path)
    first = next(row for row in workspace.events.read() if row["event"] == "GATE_REQUESTED")
    workspace.events.append("GATE_REQUESTED", layer="semantic", gate=dict(first["gate"]))
    before = workspace.framework_events_path.read_bytes()

    with pytest.raises(GateRequestError) as caught:
        HumanDecisionStore(workspace).pending_gate("S01")

    assert caught.value.code == "DUPLICATE_GATE_REQUEST"
    assert caught.value.invalid_requester_positions == []
    assert len(caught.value.positions) == 2
    from scripts.run_observational_d29 import pending_gate_ids
    assert pending_gate_ids(workspace) == ["S01"]  # Candidate discovery is not review validation.
    assert workspace.framework_events_path.read_bytes() == before
    assert not workspace.human_decisions_path.exists()


def test_single_valid_s01_request_matches_bound_root(tmp_path: Path) -> None:
    workspace = _workspace(tmp_path)
    append_jsonl(workspace.bindings_path, {"agent_id": "A:D28:OR",
                                          "role_profile_id": "orchestrator",
                                          "parent_thread_id": None})

    review = HumanDecisionStore(workspace).pending_gate("S01")

    assert review.gate["requested_by"] == {"agent_id": "A:D28:OR", "role": "orchestrator"}
    assert len(review.artifacts) == 1


def test_different_requesters_do_not_select_the_last_request(tmp_path: Path) -> None:
    workspace = _workspace(tmp_path)
    first = next(row for row in workspace.events.read() if row["event"] == "GATE_REQUESTED")
    second = dict(first["gate"], requested_by={"agent_id": "A:OTHER:OR", "role": "orchestrator"})
    workspace.events.append("GATE_REQUESTED", layer="semantic", gate=second)
    before = workspace.framework_events_path.read_bytes()

    with pytest.raises(GateRequestError) as caught:
        HumanDecisionStore(workspace).pending_gate("S01")

    assert caught.value.code == "DUPLICATE_GATE_REQUEST"
    assert len(caught.value.positions) == 2
    assert workspace.framework_events_path.read_bytes() == before
    assert not workspace.human_decisions_path.exists()


@pytest.mark.parametrize("requester", ["A:", "A:D28:OR",
    {"agent_id": "A:", "role": "orchestrator"},
    {"agent_id": "A:D28:OR", "role": "implementer"},
    {"agent_id": "A:D28:OR"}])
def test_invalid_requester_identity_blocks_single_gate(tmp_path: Path, requester) -> None:
    workspace = _workspace(tmp_path)
    original = next(row for row in workspace.events.read() if row["event"] == "GATE_REQUESTED")
    original["gate"]["requested_by"] = requester
    lines = workspace.framework_events_path.read_text(encoding="utf-8").splitlines()
    lines[-1] = json.dumps(original)
    workspace.framework_events_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    with pytest.raises(GateRequestError) as caught:
        HumanDecisionStore(workspace).pending_gate("S01")

    assert caught.value.code == "INVALID_GATE_REQUESTER"
    assert caught.value.invalid_requester_positions == caught.value.positions
    assert not workspace.human_decisions_path.exists()


def test_same_review_set_with_invalid_first_requester_is_still_duplicate(tmp_path: Path) -> None:
    workspace = _workspace(tmp_path)
    first = next(row for row in workspace.events.read() if row["event"] == "GATE_REQUESTED")
    original = workspace.framework_events_path.read_text(encoding="utf-8")
    lines = original.splitlines()
    first["gate"]["requested_by"] = "A:"
    lines[-1] = json.dumps(first)
    workspace.framework_events_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    corrected = dict(first["gate"], requested_by={"agent_id": "A:D28:OR", "role": "orchestrator"})
    workspace.events.append("GATE_REQUESTED", layer="semantic", gate=corrected)
    before = workspace.framework_events_path.read_bytes()

    with pytest.raises(GateRequestError) as caught:
        HumanDecisionStore(workspace).pending_gate("S01")

    assert caught.value.code == "DUPLICATE_GATE_REQUEST"
    assert caught.value.invalid_requester_positions == caught.value.positions[:1]
    assert workspace.framework_events_path.read_bytes() == before


def test_requester_must_match_bound_root_agent(tmp_path: Path) -> None:
    workspace = _workspace(tmp_path)
    append_jsonl(workspace.bindings_path, {"agent_id": "A:D28:OR",
                                          "role_profile_id": "orchestrator",
                                          "parent_thread_id": None})
    first = next(row for row in workspace.events.read() if row["event"] == "GATE_REQUESTED")
    first["gate"]["requested_by"] = {"agent_id": "A:OTHER:OR", "role": "orchestrator"}
    lines = workspace.framework_events_path.read_text(encoding="utf-8").splitlines()
    lines[-1] = json.dumps(first)
    workspace.framework_events_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    with pytest.raises(GateRequestError, match="INVALID_GATE_REQUESTER"):
        HumanDecisionStore(workspace).pending_gate("S01")


def test_decided_gate_does_not_count_as_a_second_open_request(tmp_path: Path) -> None:
    workspace = _workspace(tmp_path)
    original = next(row for row in workspace.events.read() if row["event"] == "GATE_REQUESTED")
    workspace.events.append("GATE_DECIDED", layer="semantic",
                            gate={"gate_id": "S01", "status": "APPROVED"})
    workspace.events.append("GATE_REQUESTED", layer="semantic", gate=original["gate"])

    review = HumanDecisionStore(workspace).pending_gate("S01")

    assert review.gate["reviewed_artifact_refs"] == original["gate"]["reviewed_artifact_refs"]
    assert review.lifecycle_id.startswith(f"S01:request-index:{len(workspace.events.read()) - 1}:")


def test_canonical_security_gate_is_one_review_and_duplicate_decision_is_rejected(tmp_path: Path) -> None:
    workspace = _workspace(tmp_path)
    original = next(item for item in workspace.artifacts.all()
                    if item.artifact_type == "Specification")
    workspace.events.append(
        "GATE_REQUESTED", layer="semantic", gate={
            "gate_id": "S07/S08", "purpose": "Security review", "status": "PENDING",
            "feedback": None, "requested_by": {"agent_id": "A:D28:OR", "role": "orchestrator"},
            "decided_by_human_actor_id": None,
            "reviewed_artifact_refs": [original.as_ref().to_dict()],
        },
    )
    store = HumanDecisionStore(workspace)
    decision = store.record(store.pending_gate("S07/S08"), human_actor_id="INVESTIGADOR",
                            outcome="APPROVED")

    assert decision.gate_id == "S07/S08"
    with pytest.raises(ValueError, match="decision already exists"):
        store.record(store.pending_gate("S07/S08"), human_actor_id="INVESTIGADOR",
                     outcome="APPROVED")
    assert len(workspace.human_decisions_path.read_text(encoding="utf-8").splitlines()) == 1


def test_feedback_update_then_approval_requires_current_review_and_preserves_history(tmp_path: Path) -> None:
    workspace = _workspace(tmp_path)
    original = next(item for item in workspace.artifacts.all()
                    if item.artifact_type == "Specification")
    workspace.events.append(
        "GATE_REQUESTED", layer="semantic", gate={
            "gate_id": "S07/S08", "purpose": "Security review", "status": "PENDING",
            "feedback": None, "requested_by": {"agent_id": "A:D28:OR", "role": "orchestrator"},
            "decided_by_human_actor_id": None,
            "reviewed_artifact_refs": [original.as_ref().to_dict()],
        },
    )
    store = HumanDecisionStore(workspace)
    feedback = store.record(store.pending_gate("S07/S08"), human_actor_id="INVESTIGADOR",
                            outcome="FEEDBACK", feedback="Mitigate the finding.")
    workspace.events.append(
        "GATE_REVIEW_UPDATED", layer="semantic", gate_id="S07/S08", status="PENDING",
        review_update_kind="ARTIFACT_REFRESH", feedback=None,
        reviewed_artifact_refs=[original.as_ref().to_dict()],
    )
    approval = store.record(store.pending_gate("S07/S08"), human_actor_id="INVESTIGADOR",
                            outcome="APPROVED")

    assert feedback.outcome == "FEEDBACK"
    assert approval.outcome == "APPROVED"
    assert len(workspace.human_decisions_path.read_text(encoding="utf-8").splitlines()) == 2
    assert [event["event"] for event in workspace.events.read()].count("GATE_REVIEW_UPDATED") == 1


def test_stale_gate_review_revision_is_rejected_even_when_artifacts_are_unchanged(tmp_path: Path) -> None:
    workspace = _workspace(tmp_path)
    store = HumanDecisionStore(workspace)
    review = store.pending_gate("S01")
    workspace.events.append(
        "GATE_REVIEW_UPDATED", layer="semantic", gate_id="S01", status="PENDING",
        review_update_kind="ARTIFACT_REFRESH", feedback=None,
        reviewed_artifact_refs=review.gate["reviewed_artifact_refs"],
    )

    with pytest.raises(ValueError, match="lifecycle changed"):
        store.record(review, human_actor_id="RESEARCHER", outcome="APPROVED")


class FakeResumptionClient:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []
        self.request_id = 0
        self.response_evidence_refs: dict[int, str] = {}
        self.started = 0
        self.stopped = 0
        self.current_turn = 0

    def start(self) -> None:
        self.started += 1

    def initialize(self) -> dict:
        self.calls.append(("initialize", {}))
        return {}

    def request(self, method: str, params: dict, *, timeout: float) -> dict:
        self.calls.append((method, params))
        self.request_id += 1
        self.response_evidence_refs[self.request_id] = f"raw:response:{self.request_id}"
        if method == "thread/start":
            return {"thread": {"id": "root-1", "sessionId": "session-1"}}
        if method == "turn/start":
            self.current_turn += 1
            return {"turn": {"id": f"turn-{self.current_turn}"}}
        raise AssertionError(method)

    def wait_for(self, predicate, *, timeout: float) -> dict:
        message = {
            "method": "turn/completed",
            "params": {
                "threadId": "root-1",
                "turn": {"id": f"turn-{self.current_turn}", "status": "completed"},
            },
        }
        assert predicate(message)
        return message

    def read_thread_history_paginated(self, thread_id: str, *, timeout: float):
        class History:
            complete = True
            errors = ()

        return History()

    def stop(self) -> int:
        self.stopped += 1
        return 0


def test_resume_uses_same_process_and_root_thread(tmp_path: Path) -> None:
    workspace = _workspace(tmp_path)
    client = FakeResumptionClient()
    session = NativeResumptionSession(
        workspace=workspace,
        client=client,
        target_repo=tmp_path / "target",
    )
    (tmp_path / "target").mkdir()
    first = session.start("initial request", timeout=2)
    review = HumanDecisionStore(workspace).pending_gate()
    decision = HumanDecisionStore(workspace).record(
        review, human_actor_id="RESEARCHER", outcome="APPROVED",
    )
    second = session.continue_after_decision(decision, timeout=2)

    assert first.thread_id == second.thread_id == "root-1"
    assert session.initial_turn_id == "turn-1"
    assert session.continuation_turn_id == "turn-2"
    assert [method for method, _ in client.calls].count("thread/start") == 1
    assert [method for method, _ in client.calls].count("turn/start") == 2
    assert client.started == 1
    session.close()
    assert client.stopped == 1


def test_d29_resumes_s02_on_same_root_without_role_prescription(tmp_path: Path) -> None:
    workspace = _workspace(tmp_path)
    workspace.events.append(
        "GATE_REQUESTED",
        layer="semantic",
        gate={
            "gate_id": "S02",
            "purpose": "Review exact TechnicalPlan.",
            "status": "PENDING",
            "feedback": None,
            "requested_by": {"agent_id": "A:D28:OR", "role": "orchestrator"},
            "decided_by_human_actor_id": None,
            "reviewed_artifact_refs": [next(
                item for item in workspace.artifacts.all() if item.artifact_type == "Specification"
            ).as_ref().to_dict()],
        },
    )
    client = FakeResumptionClient()
    session = NativeResumptionSession(workspace=workspace, client=client, target_repo=tmp_path)
    session.start("initial request", timeout=2)
    store = HumanDecisionStore(workspace)
    first = store.record(store.pending_gate("S01"), human_actor_id="RESEARCHER", outcome="APPROVED")
    session.continue_after_decision(first, timeout=2)
    second = store.record(store.pending_gate("S02"), human_actor_id="RESEARCHER", outcome="APPROVED")
    session.continue_after_decision(second, timeout=2)

    assert len(session.continuation_turn_ids) == 2
    assert [method for method, _ in client.calls].count("thread/start") == 1
    assert [method for method, _ in client.calls].count("turn/start") == 3
    continuation_inputs = [params["input"][0]["text"] for method, params in client.calls
                           if method == "turn/start"][1:]
    assert all("Implementer" not in text and "Verifier" not in text for text in continuation_inputs)
