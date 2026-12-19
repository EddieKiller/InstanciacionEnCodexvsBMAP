from __future__ import annotations

from .events import FrameworkEventStore
from .models import ArtifactRef, GateStatus, HandoffIntent, HandoffStatus, ParticipantRef


VALID_HANDOFF_TRANSITIONS = {
    "PENDING": {"ACCEPTED", "REJECTED", "FAILED"},
    "ACCEPTED": {"COMPLETED", "FAILED"},
    "REJECTED": set(),
    "COMPLETED": set(),
    "FAILED": set(),
}

GATE_REQUIRED = {
    "S01": {"Specification", "TaskList"},
    "S02": {"Specification", "TechnicalPlan"},
    "S07/S08": {"SecurityReport", "ChangeSet", "ExecutionTrace"},
}


def is_expected_handoff_transition(from_status: str, to_status: str) -> bool:
    """Return whether a lifecycle transition conforms to Core-V1.

    This function is observational: callers may use the result during analysis,
    but recording a non-conforming transition is intentionally not blocked.
    """
    HandoffStatus(from_status)
    HandoffStatus(to_status)
    return to_status in VALID_HANDOFF_TRANSITIONS[from_status]


def is_expected_gate_review_set(gate_id: str, refs: list[ArtifactRef]) -> bool:
    """Return whether the reviewed Artifact types match the Core-V1 expectation.

    Gate identity remains structurally validated, while a semantically incorrect
    review set is preserved as observable evidence instead of being rejected.
    """
    if gate_id not in GATE_REQUIRED:
        raise ValueError(f"unknown Core-V1 gate_id: {gate_id}")
    types = {x.artifact_type for x in refs}
    if gate_id == "S02":
        # TaskList may remain available as inherited/context input from S01,
        # but the formal S02 review set is Specification + TechnicalPlan,
        # plus SystemMap only when Explorer produced it.
        return GATE_REQUIRED[gate_id].issubset(types) and types.issubset(
            GATE_REQUIRED[gate_id] | {"SystemMap", "TaskList"}
        )
    return types == GATE_REQUIRED[gate_id]


def make_context(
    *,
    context_id: str,
    summary: str,
    source_refs: list[dict] | None = None,
) -> dict:
    if not context_id:
        raise ValueError("context_id is required")
    if not summary or not summary.strip():
        raise ValueError("context summary is required")
    refs = source_refs or []
    for ref in refs:
        if not isinstance(ref, dict):
            raise ValueError("context source_refs must be objects")
        if ref.get("source_kind") not in {
            "Artifact",
            "SemanticMemory",
            "EpisodicMemory",
        }:
            raise ValueError("unsupported ContextSource kind")
        if not ref.get("source_id"):
            raise ValueError("ContextSource source_id is required")
        if (
            ref.get("source_kind") == "Artifact"
            and (
                not isinstance(ref.get("revision"), int)
                or ref["revision"] < 1
            )
        ):
            raise ValueError("Artifact ContextSource requires revision >= 1")
    return {
        "context_id": context_id,
        "summary": summary.strip(),
        "source_refs": refs,
    }


class HandoffRecorder:
    def __init__(self, events: FrameworkEventStore) -> None:
        self.events = events

    def create(
        self,
        *,
        handoff_id: str,
        source: ParticipantRef,
        target: ParticipantRef,
        intent: str,
        purpose: str,
        artifact_refs: list[ArtifactRef] | None = None,
        context: dict | None = None,
        runtime_correlation: dict | None = None,
        evidence_ref: str | None = None,
        timestamp: str | None = None,
    ) -> dict:
        HandoffIntent(intent)
        if not purpose:
            raise ValueError("purpose is required")
        record = {
            "handoff_id": handoff_id,
            "source": source.to_dict(),
            "target": target.to_dict(),
            "intent": intent,
            "purpose": purpose,
            "status": "PENDING",
            "artifact_refs": [x.to_dict() for x in (artifact_refs or [])],
            "context": context,
            "runtime_correlation": runtime_correlation,
        }
        self.events.append(
            "HANDOFF_CREATED",
            layer="semantic",
            timestamp=timestamp,
            evidence_ref=evidence_ref,
            handoff=record,
        )
        return record

    def correlate(
        self,
        handoff_id: str,
        *,
        call_id: str | None,
        sender_thread_id: str | None,
        receiver_thread_id: str | None,
        evidence_ref: str | None = None,
    ) -> None:
        self.events.append(
            "HANDOFF_RUNTIME_CORRELATED",
            layer="semantic",
            evidence_ref=evidence_ref,
            handoff_id=handoff_id,
            runtime_correlation={
                "call_id": call_id,
                "sender_thread_id": sender_thread_id,
                "receiver_thread_id": receiver_thread_id,
            },
        )

    def transition(
        self,
        handoff_id: str,
        *,
        from_status: str,
        to_status: str,
        evidence_ref: str | None = None,
        timestamp: str | None = None,
    ) -> None:
        HandoffStatus(from_status)
        HandoffStatus(to_status)
        self.events.append(
            "HANDOFF_STATUS_CHANGED",
            layer="semantic",
            timestamp=timestamp,
            evidence_ref=evidence_ref,
            handoff_id=handoff_id,
            from_status=from_status,
            to_status=to_status,
        )


class GateRecorder:
    def __init__(self, events: FrameworkEventStore) -> None:
        self.events = events

    def request(
        self,
        *,
        gate_id: str,
        purpose: str,
        requested_by: ParticipantRef,
        reviewed_artifact_refs: list[ArtifactRef],
    ) -> dict:
        if gate_id not in GATE_REQUIRED:
            raise ValueError(f"unknown Core-V1 gate_id: {gate_id}")
        if not purpose:
            raise ValueError("purpose is required")
        gate = {
            "gate_id": gate_id,
            "purpose": purpose,
            "status": "PENDING",
            "feedback": None,
            "requested_by": requested_by.to_dict(),
            "decided_by_human_actor_id": None,
            "reviewed_artifact_refs": [x.to_dict() for x in reviewed_artifact_refs],
        }
        self.events.append("GATE_REQUESTED", layer="semantic", gate=gate)
        return gate

    def update_review(
        self,
        *,
        gate_id: str,
        reviewed_artifact_refs: list[ArtifactRef],
        update_kind: str,
        feedback: str | None = None,
        human_actor_id: str | None = None,
        requires_implementation_change: bool | None = None,
    ) -> None:
        if gate_id not in GATE_REQUIRED:
            raise ValueError(f"unknown Core-V1 gate_id: {gate_id}")
        if update_kind not in {"HUMAN_FEEDBACK", "ARTIFACT_REFRESH"}:
            raise ValueError("unsupported gate review update kind")
        if update_kind == "HUMAN_FEEDBACK":
            if not human_actor_id:
                raise ValueError("human_actor_id is required for feedback")
            if not feedback or not feedback.strip():
                raise ValueError("feedback is required")
            if requires_implementation_change is None:
                raise ValueError(
                    "requires_implementation_change is required for feedback"
                )
        else:
            if feedback is not None or requires_implementation_change is not None:
                raise ValueError(
                    "ARTIFACT_REFRESH must not encode human feedback"
                )

        self.events.append(
            "GATE_REVIEW_UPDATED",
            layer="semantic",
            gate_id=gate_id,
            status="PENDING",
            review_update_kind=update_kind,
            feedback=feedback,
            human_actor_id=human_actor_id,
            requires_implementation_change=requires_implementation_change,
            reviewed_artifact_refs=[
                ref.to_dict() for ref in reviewed_artifact_refs
            ],
        )

    def decide(
        self,
        *,
        gate_id: str,
        decision: str,
        human_actor_id: str,
        feedback: str | None = None,
    ) -> None:
        if gate_id not in GATE_REQUIRED:
            raise ValueError(f"unknown Core-V1 gate_id: {gate_id}")
        if decision not in {GateStatus.APPROVED.value, GateStatus.REJECTED.value}:
            raise ValueError("Gate decision must be APPROVED or REJECTED")
        if not human_actor_id:
            raise ValueError("human_actor_id is required")
        self.events.append(
            "GATE_DECIDED",
            layer="semantic",
            gate_id=gate_id,
            status=decision,
            feedback=feedback,
            decided_by_human_actor_id=human_actor_id,
        )
