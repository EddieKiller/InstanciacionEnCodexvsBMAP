from __future__ import annotations

from pathlib import Path
import sys

import pytest

from core_v1.resumption import HumanDecisionStore
from core_v1.run import RunWorkspace
from core_v1.storage import sha256_bytes

sys.path.insert(0, str(Path("scripts").resolve()))
from run_observational_d29 import interactive_decision  # noqa: E402


def _pending_review(tmp_path: Path, gate_id: str):
    workspace = RunWorkspace(tmp_path, "CASE03-TEST")
    workspace.initialize({"run_id": "CASE03-TEST", "repository": "local/test", "base_sha": "a" * 40})
    artifact = workspace.run_dir / "artifacts" / "specification-r1.md"
    artifact.parent.mkdir(parents=True, exist_ok=True)
    artifact.write_text("# exact specification\n", encoding="utf-8")
    record = workspace.artifacts.publish(
        artifact_id="A:Specification:CASE03-TEST", artifact_type="Specification",
        ref=str(artifact), digest=sha256_bytes(artifact.read_bytes()),
        logical_producer_agent_id="A:CASE03-TEST:D", logical_producer_role="decomposer",
    )
    workspace.events.append("GATE_REQUESTED", layer="semantic", gate={
        "gate_id": gate_id, "purpose": "Review exact artifact", "status": "PENDING",
        "requested_by": {"agent_id": "A:CASE03-TEST:OR", "role": "orchestrator"},
        "reviewed_artifact_refs": [record.as_ref().to_dict()],
    })
    store = HumanDecisionStore(workspace)
    return workspace, store, store.pending_gate(gate_id)


def _inputs(monkeypatch, entries: list[str]) -> None:
    values = iter(entries)
    monkeypatch.setattr("builtins.input", lambda _prompt: next(values))


@pytest.mark.parametrize("gate_id", ["S01", "S02", "S07/S08"])
def test_invalid_choices_then_confirmed_approval_preserves_exact_review(
    tmp_path: Path, monkeypatch, capsys, gate_id: str,
) -> None:
    workspace, store, review = _pending_review(tmp_path, gate_id)
    _inputs(monkeypatch, ["", "INVESTIGADOR2", "approval", "other", "approve", "APPROVE"])

    decision = interactive_decision(store, review)

    assert decision.outcome == "APPROVED"
    assert decision.human_actor_id == "INVESTIGADOR2"
    assert decision.gate_id == gate_id
    assert decision.reviewed_artifact_refs == tuple(item["artifact_ref"] for item in review.artifacts)
    assert decision.reviewed_artifact_digests == tuple(
        {"ref": item["ref"], "digest": item["digest"]} for item in review.artifacts
    )
    assert decision.gate_lifecycle_id == review.lifecycle_id
    assert len(workspace.human_decisions_path.read_text(encoding="utf-8").splitlines()) == 1
    assert [event["event"] for event in workspace.events.read()].count("GATE_REQUESTED") == 1
    assert not any(event["event"] == "GATE_DECIDED" for event in workspace.events.read())
    assert capsys.readouterr().out.count("Invalid decision.") == 2


def test_wrong_confirmation_and_blank_feedback_are_recoverable(tmp_path: Path, monkeypatch) -> None:
    workspace, store, review = _pending_review(tmp_path, "S07/S08")
    _inputs(monkeypatch, ["INVESTIGADOR", "approve", "no", "feedback", "", "feedback",
                          "Please revise the risk assessment.", "FEEDBACK"])

    decision = interactive_decision(store, review)

    assert decision.outcome == "FEEDBACK"
    assert decision.feedback == "Please revise the risk assessment."
    assert len(workspace.human_decisions_path.read_text(encoding="utf-8").splitlines()) == 1


def test_exit_keeps_gate_pending_without_decision(tmp_path: Path, monkeypatch) -> None:
    workspace, store, review = _pending_review(tmp_path, "S02")
    _inputs(monkeypatch, ["INVESTIGADOR", "exit", "EXIT"])

    assert interactive_decision(store, review) is None
    assert not workspace.human_decisions_path.exists()
    assert store.pending_gate("S02") == review


def test_unconfirmed_exit_can_be_corrected(tmp_path: Path, monkeypatch) -> None:
    workspace, store, review = _pending_review(tmp_path, "S01")
    _inputs(monkeypatch, ["INVESTIGADOR", "exit", "no", "reject", "REJECT"])

    assert interactive_decision(store, review).outcome == "REJECTED"
    assert len(workspace.human_decisions_path.read_text(encoding="utf-8").splitlines()) == 1


def test_persistence_failure_propagates(tmp_path: Path, monkeypatch) -> None:
    workspace, store, review = _pending_review(tmp_path, "S01")
    _inputs(monkeypatch, ["INVESTIGADOR", "approve", "APPROVE"])
    monkeypatch.setattr(store, "record", lambda *_args, **_kwargs: (_ for _ in ()).throw(OSError("disk error")))

    with pytest.raises(OSError, match="disk error"):
        interactive_decision(store, review)
    assert not workspace.human_decisions_path.exists()


def test_artifact_integrity_failure_propagates(tmp_path: Path, monkeypatch) -> None:
    workspace, store, review = _pending_review(tmp_path, "S01")
    _inputs(monkeypatch, ["INVESTIGADOR", "approve", "APPROVE"])
    (workspace.run_dir / "artifacts" / "specification-r1.md").write_text("changed\n", encoding="utf-8")

    with pytest.raises(ValueError, match="digest mismatch"):
        interactive_decision(store, review)
    assert not workspace.human_decisions_path.exists()


def test_terminal_eof_does_not_record_approval(tmp_path: Path, monkeypatch) -> None:
    workspace, store, review = _pending_review(tmp_path, "S01")
    values = iter(["INVESTIGADOR", "approve"])

    def interrupted_input(_prompt: str) -> str:
        try:
            return next(values)
        except StopIteration:
            raise EOFError from None

    monkeypatch.setattr("builtins.input", interrupted_input)

    with pytest.raises(EOFError):
        interactive_decision(store, review)
    assert not workspace.human_decisions_path.exists()
