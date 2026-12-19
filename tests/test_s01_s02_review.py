"""Regression tests for PIM Sequence v5 optional S01/S02 review branches."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from core_v1.conformance import ConformanceAnalyzer
from core_v1.models import ArtifactRef, ParticipantRef
from core_v1.native_declarations import (
    declared_exploration_choice, declared_plan,
    gate_review_update_key, gate_review_update_schema,
    validate_gate_review_update,
)
from core_v1.protocol import GateRecorder
from core_v1.run import RunWorkspace
from scripts import record_gate_decision, record_gate_feedback
from scripts import remediate_core_v1_review as review
from scripts import run_core_v1_case as runner


def _workspace(tmp_path: Path) -> RunWorkspace:
    ws = RunWorkspace(tmp_path, "E1-FEATUREBENCH")
    ws.initialize({"run_id": ws.run_id, "repository": "test/project",
                   "base_sha": "a" * 40})
    return ws


def _init_gate(ws: RunWorkspace, gate_id: str):
    refs = {
        "S01": [
            ArtifactRef("A:Specification:E1", "Specification", 1),
            ArtifactRef("A:TaskList:E1", "TaskList", 1),
        ],
        "S02": [
            ArtifactRef("A:Specification:E1", "Specification", 1),
            ArtifactRef("ArchitectChosen", "TechnicalPlan", 1),
        ],
    }[gate_id]
    GateRecorder(ws.events).request(
        gate_id=gate_id, purpose="Review",
        requested_by=ParticipantRef("OR", "orchestrator"),
        reviewed_artifact_refs=refs,
    )
    return refs


def _feedback(ws: RunWorkspace, gate_id: str, refs: list[ArtifactRef]):
    GateRecorder(ws.events).update_review(
        gate_id=gate_id, update_kind="HUMAN_FEEDBACK",
        reviewed_artifact_refs=refs,
        feedback="Fix the documented ambiguity", human_actor_id="TEAM-E1",
        requires_implementation_change=False,
    )


@pytest.mark.parametrize("gate", ["S01", "S02"])
def test_pending_optional_review_requires_feedback_and_refresh(tmp_path: Path, gate: str):
    ws = _workspace(tmp_path)
    refs = _init_gate(ws, gate)
    with pytest.raises(RuntimeError, match="expected one pending"):
        review.pending_review_feedback(ws, gate)
    _feedback(ws, gate, refs)
    assert review.pending_review_feedback(ws, gate)["feedback"].startswith("Fix")
    GateRecorder(ws.events).update_review(
        gate_id=gate, update_kind="ARTIFACT_REFRESH",
        reviewed_artifact_refs=refs,
    )
    with pytest.raises(RuntimeError, match="already processed"):
        review.pending_review_feedback(ws, gate)


@pytest.mark.parametrize("gate", ["S01", "S02"])
def test_revised_native_gate_requires_exact_new_revisions(gate: str):
    before = [
        ArtifactRef("spec", "Specification", 1),
        ArtifactRef("task" if gate == "S01" else "plan",
                    "TaskList" if gate == "S01" else "TechnicalPlan", 1),
    ]
    after = [
        ArtifactRef(before[0].artifact_id, before[0].artifact_type, 2),
        ArtifactRef(before[1].artifact_id, before[1].artifact_type, 2),
    ]
    key = gate_review_update_key(gate)
    payload = {key: {"gate_id": gate, "status": "PENDING",
                     "artifact_refs": [r.to_dict() for r in after]}}
    assert gate_review_update_schema(gate, 2)["required"] == [key]
    validate_gate_review_update(json.dumps(payload), gate, after)
    with pytest.raises(RuntimeError, match="diverges"):
        validate_gate_review_update(json.dumps(payload), gate, before)
    payload[key]["status"] = "APPROVED"
    with pytest.raises(RuntimeError, match="PENDING"):
        validate_gate_review_update(json.dumps(payload), gate, after)


def test_technicalplan_feedback_preserves_native_identity_and_revision():
    child = json.dumps({
        "needs_explorer": False, "exploration_scope": None,
        "artifact_id": "native-plan-ID", "artifact_type": "TechnicalPlan",
        "revision": 2, "technical_plan_markdown": "Updated architecture",
    })
    assert declared_exploration_choice(
        child, expected_revision=2, expected_artifact_id="native-plan-ID"
    ) == (False, None)
    assert declared_plan(
        child, expected_revision=2, expected_artifact_id="native-plan-ID"
    ) == ("native-plan-ID", 2, "Updated architecture")
    with pytest.raises(RuntimeError, match="artifact_id"):
        declared_plan(child, expected_revision=2, expected_artifact_id="synthetic")
    with pytest.raises(RuntimeError, match="revision 3"):
        declared_plan(child, expected_revision=3, expected_artifact_id="native-plan-ID")


def test_republication_keeps_original_physical_bytes_and_id(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
):
    ws = _workspace(tmp_path)
    monkeypatch.setattr(runner, "ROOT", tmp_path)
    monkeypatch.setattr(review.core, "ROOT", tmp_path)
    original = runner._publish_text(
        ws, artifact_id="A:Specification:E1", artifact_type="Specification",
        filename="specification.md", text="Initial", agent_id="DC",
        role="decomposer",
    )
    revised = review.publish_revision(
        ws, original, text="Changed", stem="specification",
        agent_id="DC-FB", role="decomposer",
    )
    assert revised.artifact_id == original.artifact_id
    assert revised.revision == 2
    assert (tmp_path / original.ref).read_text() == "Initial\n"
    assert (tmp_path / revised.ref).read_text() == "Changed\n"
    unchanged = review.publish_revision(
        ws, revised, text="Changed", stem="specification",
        agent_id="DC-FB", role="decomposer",
    )
    assert unchanged == revised
    assert len(ws.artifacts.revisions(original.artifact_id)) == 2


@pytest.mark.parametrize("gate", ["S01", "S02"])
def test_human_cannot_approve_unprocessed_feedback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, gate: str,
):
    ws = _workspace(tmp_path)
    refs = _init_gate(ws, gate)
    _feedback(ws, gate, refs)
    monkeypatch.setattr(record_gate_decision, "ROOT", tmp_path)
    monkeypatch.setattr(sys, "argv", ["record_gate_decision.py",
        "--run-id", ws.run_id, "--gate", gate, "--decision", "APPROVED",
        "--human-actor-id", "TEAM-E1"])
    with pytest.raises(RuntimeError, match="without Artifact refresh"):
        record_gate_decision.main()
    assert not any(e["event"] == "GATE_DECIDED" for e in ws.events.read())


def test_feedback_command_rejects_second_optional_round(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
):
    ws = _workspace(tmp_path)
    refs = _init_gate(ws, "S01")
    _feedback(ws, "S01", refs)
    monkeypatch.setattr(record_gate_feedback, "ROOT", tmp_path)
    monkeypatch.setattr(sys, "argv", ["record_gate_feedback.py",
        "--run-id", ws.run_id, "--gate", "S01", "--feedback", "Try again",
        "--human-actor-id", "TEAM-E1"])
    with pytest.raises(RuntimeError, match="one optional review round"):
        record_gate_feedback.main()


def test_human_approves_only_current_review_revisions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
):
    ws = _workspace(tmp_path)
    refs = _init_gate(ws, "S01")
    _feedback(ws, "S01", refs)
    monkeypatch.setattr(runner, "ROOT", tmp_path)
    monkeypatch.setattr(review.core, "ROOT", tmp_path)
    published = [
        runner._publish_text(
            ws, artifact_id=ref.artifact_id, artifact_type=ref.artifact_type,
            filename=ref.artifact_type.lower() + ".md",
            text="old", agent_id="DC", role="decomposer",
        ) for ref in refs
    ]
    refreshed = [
        review.publish_revision(
            ws, art, text="new", stem=art.artifact_type.lower(),
            agent_id="DC-FB", role="decomposer",
        ) for art in published
    ]
    GateRecorder(ws.events).update_review(
        gate_id="S01", update_kind="ARTIFACT_REFRESH",
        reviewed_artifact_refs=[a.as_ref() for a in refreshed],
    )
    monkeypatch.setattr(record_gate_decision, "ROOT", tmp_path)
    monkeypatch.setattr(sys, "argv", ["record_gate_decision.py",
        "--run-id", ws.run_id, "--gate", "S01", "--decision", "APPROVED",
        "--human-actor-id", "TEAM-E1"])
    assert record_gate_decision.main() == 0
    assert ws.events.read()[-1]["event"] == "GATE_DECIDED"


@pytest.mark.parametrize("gate,types", [
    ("S01", ("Specification", "TaskList")),
    ("S02", ("Specification", "TechnicalPlan")),
])
def test_conformance_uses_refreshed_gate_refs(
    tmp_path: Path, gate: str, types: tuple[str, str],
):
    ws = _workspace(tmp_path)
    initial = [
        ArtifactRef("A:" + t, t, 1) for t in types
    ]
    GateRecorder(ws.events).request(
        gate_id=gate, purpose="Review",
        requested_by=ParticipantRef("OR", "orchestrator"),
        reviewed_artifact_refs=initial,
    )
    artifacts = [
        {"artifact_id": r.artifact_id, "artifact_type": r.artifact_type,
         "revision": version, "ref": f"path/r{version}", "digest": f"d-{version}"}
        for r in initial for version in (1, 2)
    ]
    revised = [
        ArtifactRef(r.artifact_id, r.artifact_type, 2) for r in initial
    ]
    GateRecorder(ws.events).update_review(
        gate_id=gate, update_kind="ARTIFACT_REFRESH",
        reviewed_artifact_refs=revised,
    )
    analyzer = ConformanceAnalyzer(ws.events.read(), artifacts, ws.manifest())
    obligations = {r.obligation_id: r.state
                   for r in analyzer.gate_dimension().obligations}
    assert obligations["CG01" if gate == "S01" else "CG02"] == "SATISFIED"
    # A refresh claiming an obsolete revision is correctly not conformant.
    GateRecorder(ws.events).update_review(
        gate_id=gate, update_kind="ARTIFACT_REFRESH",
        reviewed_artifact_refs=initial,
    )
    analyzer = ConformanceAnalyzer(ws.events.read(), artifacts, ws.manifest())
    obligations = {r.obligation_id: r.state
                   for r in analyzer.gate_dimension().obligations}
    assert obligations["CG01" if gate == "S01" else "CG02"] == "VIOLATED"


class _NativeReviewClient:
    def __init__(self, workspace: RunWorkspace, gate_id: str, refs: list[ArtifactRef],
                 *, evidence: bool = True):
        self.workspace, self.gate_id, self.refs = workspace, gate_id, refs
        self.evidence = evidence

    def request(self, method: str, payload: dict, *, timeout: float) -> dict:
        assert method == "turn/start"
        assert "outputSchema" in payload
        return {"turn": {"id": "root-review-turn"}}

    def wait_for(self, predicate, *, timeout: float) -> dict:
        text = json.dumps({
            gate_review_update_key(self.gate_id): {
                "gate_id": self.gate_id, "status": "PENDING",
                "artifact_refs": [r.to_dict() for r in self.refs],
            }
        })
        response = {
            "method": "turn/completed",
            "params": {
                "threadId": "root", "turn": {
                    "id": "root-review-turn",
                    "items": [{"type": "agentMessage", "phase": "final_answer",
                               "text": text}],
                },
            },
        }
        assert predicate(response)
        if self.evidence:
            from core_v1.storage import append_jsonl
            append_jsonl(self.workspace.raw_events_path, {
                "direction": "server_to_client", "evidence_ref": "raw:review",
                "payload": response,
            })
        return response


class _ReviewRuntime:
    @staticmethod
    def _final_agent_text(completed: dict) -> str:
        return completed["params"]["turn"]["items"][0]["text"]


def test_native_gate_refresh_requires_raw_root_evidence(tmp_path: Path):
    ws = _workspace(tmp_path)
    initial = _init_gate(ws, "S01")
    revised = [ArtifactRef(r.artifact_id, r.artifact_type, 2) for r in initial]
    with pytest.raises(RuntimeError, match="raw evidence"):
        review._native_review_refresh(
            ws, _NativeReviewClient(ws, "S01", revised, evidence=False),
            _ReviewRuntime(), "root", "S01", revised,
        )
    assert not any(
        row["event"] == "GATE_REVIEW_UPDATED" for row in ws.events.read()
    )
    assert any(
        row["event"] == "NATIVE_GATE_REVIEW_REFRESH_REJECTED"
        for row in ws.events.read()
    )


def test_native_gate_refresh_publishes_only_exact_revision_set(tmp_path: Path):
    ws = _workspace(tmp_path)
    initial = _init_gate(ws, "S02")
    revised = [ArtifactRef(r.artifact_id, r.artifact_type, 2) for r in initial]
    review._native_review_refresh(
        ws, _NativeReviewClient(ws, "S02", revised),
        _ReviewRuntime(), "root", "S02", revised,
    )
    updates = [row for row in ws.events.read()
               if row["event"] == "GATE_REVIEW_UPDATED"]
    assert len(updates) == 1
    assert updates[0]["status"] == "PENDING"
    assert updates[0]["reviewed_artifact_refs"] == [r.to_dict() for r in revised]
    assert not any(row["event"] == "GATE_DECIDED" for row in ws.events.read())
