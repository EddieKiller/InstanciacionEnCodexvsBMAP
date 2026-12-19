from core_v1.events import FrameworkEventStore
from core_v1.models import ArtifactRef, ParticipantRef
from core_v1.protocol import (
    GateRecorder,
    HandoffRecorder,
    is_expected_gate_review_set,
    is_expected_handoff_transition,
)


def test_nonconforming_handoff_transition_is_recorded(tmp_path):
    store=FrameworkEventStore(tmp_path/"events.jsonl","R1")
    r=HandoffRecorder(store)
    r.create(handoff_id="H1",source=ParticipantRef("OR1","orchestrator"),
             target=ParticipantRef("D1","decomposer"),intent="DELEGATE_TASK",purpose="decompose")
    r.transition("H1",from_status="PENDING",to_status="ACCEPTED")
    r.transition("H1",from_status="ACCEPTED",to_status="COMPLETED")
    assert is_expected_handoff_transition("COMPLETED","ACCEPTED") is False
    r.transition("H1",from_status="COMPLETED",to_status="ACCEPTED")
    assert store.read()[-1]["to_status"]=="ACCEPTED"


def test_nonconforming_gate_review_set_is_recorded(tmp_path):
    store=FrameworkEventStore(tmp_path/"events.jsonl","R1")
    r=GateRecorder(store)
    good=[ArtifactRef("spec","Specification",1),ArtifactRef("tasks","TaskList",1)]
    bad=[ArtifactRef("report","SecurityReport",1)]
    assert is_expected_gate_review_set("S01",good) is True
    assert is_expected_gate_review_set("S07/S08",bad) is False
    r.request(gate_id="S07/S08",purpose="observe invalid review set",
              requested_by=ParticipantRef("OR1","orchestrator"),reviewed_artifact_refs=bad)
    assert store.read()[-1]["gate"]["reviewed_artifact_refs"][0]["artifact_type"]=="SecurityReport"


def test_s02_allows_tasklist_as_context_but_requires_specification_and_plan():
    refs = [
        ArtifactRef("spec", "Specification", 1),
        ArtifactRef("plan", "TechnicalPlan", 1),
        ArtifactRef("tasks", "TaskList", 1),
    ]
    assert is_expected_gate_review_set("S02", refs) is True
    assert is_expected_gate_review_set("S02", refs[:1]) is False


def test_handoff_runtime_correlation_is_append_only(tmp_path):
    store = FrameworkEventStore(tmp_path / "events.jsonl", "R1")
    recorder = HandoffRecorder(store)

    recorder.create(
        handoff_id="H2",
        source=ParticipantRef("OR1", "orchestrator"),
        target=ParticipantRef(None, "decomposer"),
        intent="DELEGATE_TASK",
        purpose="decompose",
    )

    recorder.correlate(
        "H2",
        call_id="call-1",
        sender_thread_id="T0",
        receiver_thread_id="T1",
        evidence_ref="raw:9",
    )

    event = store.read()[-1]

    assert event["event"] == "HANDOFF_RUNTIME_CORRELATED"
    assert event["handoff_id"] == "H2"
    assert event["evidence_ref"] == "raw:9"
    assert event["runtime_correlation"] == {
        "call_id": "call-1",
        "sender_thread_id": "T0",
        "receiver_thread_id": "T1",
    }

def test_handoff_can_preserve_structured_context(tmp_path):
    from core_v1.events import FrameworkEventStore
    from core_v1.models import ParticipantRef
    from core_v1.protocol import HandoffRecorder, make_context

    events = FrameworkEventStore(tmp_path / "events.jsonl", "R1")
    recorder = HandoffRecorder(events)
    context = make_context(
        context_id="CTX:H1",
        summary="Decompose the requested feature.",
        source_refs=[],
    )
    handoff = recorder.create(
        handoff_id="H1",
        source=ParticipantRef("OR1", "orchestrator"),
        target=ParticipantRef(None, "decomposer"),
        intent="DELEGATE_TASK",
        purpose="Create Specification and TaskList.",
        context=context,
    )
    assert handoff["context"] == context

def test_gate_review_updates_distinguish_feedback_and_artifact_refresh(tmp_path):
    from core_v1.events import FrameworkEventStore
    from core_v1.models import ArtifactRef
    from core_v1.protocol import GateRecorder

    events = FrameworkEventStore(tmp_path / "events.jsonl", "R1")
    gates = GateRecorder(events)
    change = ArtifactRef("CHANGE", "ChangeSet", 1)

    gates.update_review(
        gate_id="S07/S08",
        reviewed_artifact_refs=[change],
        update_kind="HUMAN_FEEDBACK",
        feedback="Mitigate the finding.",
        human_actor_id="TEAM",
        requires_implementation_change=True,
    )
    gates.update_review(
        gate_id="S07/S08",
        reviewed_artifact_refs=[
            ArtifactRef("CHANGE", "ChangeSet", 2)
        ],
        update_kind="ARTIFACT_REFRESH",
    )

    rows = events.read()
    assert rows[0]["review_update_kind"] == "HUMAN_FEEDBACK"
    assert rows[0]["status"] == "PENDING"
    assert rows[1]["review_update_kind"] == "ARTIFACT_REFRESH"
    assert rows[1]["requires_implementation_change"] is None

