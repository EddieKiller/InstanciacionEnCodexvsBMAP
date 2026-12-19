from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from .models import ArtifactRef, ParticipantRef
from .protocol import GateRecorder, HandoffRecorder, make_context
from .run import RunWorkspace
from .storage import read_jsonl, sha256_bytes


MARKERS = {
    "Specification": ("[CORE_V1_SPECIFICATION_BEGIN]", "[CORE_V1_SPECIFICATION_END]"),
    "TaskList": ("[CORE_V1_TASKLIST_BEGIN]", "[CORE_V1_TASKLIST_END]"),
}


def _extract(text: str, artifact_type: str) -> str:
    begin, end = MARKERS[artifact_type]
    match = re.search(re.escape(begin) + r"\s*\n(.*?)\n\s*" + re.escape(end), text, re.S)
    if not match or not match.group(1).strip():
        raise ValueError(f"native result is missing {artifact_type} markers")
    return match.group(1).strip() + "\n"


def _published_bytes(text: str) -> bytes:
    """Encode the published artifact with platform-independent LF endings."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    return normalized.encode("utf-8")


def _explicit_s01_request(text: str) -> bool:
    normalized = " ".join(text.upper().split())
    return (
        "S01" in normalized
        and "PENDING" in normalized
        and any(token in normalized for token in ("REQUEST", "SOLICIT", "SOLICITADO", "GATE"))
    )


def _native_child_result(workspace: RunWorkspace) -> tuple[dict[str, Any], str, str, str | None]:
    status_path = workspace.status_path
    status = __import__("json").loads(status_path.read_text(encoding="utf-8"))
    children = status.get("observed_children") or []
    if len(children) != 1:
        raise ValueError("exactly one observed Decomposer child is required")
    child = children[0]
    child_id = child.get("thread_id")
    if not isinstance(child_id, str) or child.get("agent_role") != "decomposer":
        raise ValueError("observed child is not a native Decomposer")
    child_messages: list[tuple[str, str]] = []
    root_messages: list[tuple[str, str]] = []
    root_id = status.get("root_thread_id")
    for row in read_jsonl(workspace.raw_events_path):
        payload = row.get("payload") or {}
        if payload.get("method") != "item/completed":
            continue
        params = payload.get("params") or {}
        item = params.get("item") or {}
        if item.get("type") == "agentMessage" and isinstance(item.get("text"), str):
            if params.get("threadId") == child_id:
                child_messages.append((row.get("evidence_ref"), item["text"]))
            elif params.get("threadId") == root_id:
                root_messages.append((row.get("evidence_ref"), item["text"]))
    if not child_messages:
        raise ValueError("no native Decomposer result message was observed")
    if not root_messages:
        raise ValueError("no native Orchestrator result message was observed")
    return child, child_messages[-1][1], root_messages[-1][1], root_messages[-1][0]


def materialize_s01(workspace: RunWorkspace) -> dict[str, Any]:
    child, child_text, root_text, root_evidence_ref = _native_child_result(workspace)
    try:
        _extract(child_text, "Specification")
        _extract(child_text, "TaskList")
        source_text = child_text
        source_evidence_ref = child.get("turn_evidence_refs", [None])[-1]
        source_kind = "NATIVE_DECOMPOSER_RESULT"
    except ValueError:
        source_text = root_text
        source_evidence_ref = root_evidence_ref
        source_kind = "ORCHESTRATOR_RELAY_OF_NATIVE_RESULT"
    spec_text = _extract(source_text, "Specification")
    task_text = _extract(source_text, "TaskList")
    artifacts_dir = workspace.run_dir / "artifacts"
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    spec_path = artifacts_dir / "specification.md"
    task_path = artifacts_dir / "task-list.md"
    spec_bytes = _published_bytes(spec_text)
    task_bytes = _published_bytes(task_text)
    spec_path.write_bytes(spec_bytes)
    task_path.write_bytes(task_bytes)

    child_id = child["thread_id"]
    direct_decomposer_result = source_kind == "NATIVE_DECOMPOSER_RESULT"
    producer_id = (
        f"A:{workspace.run_id}:DECOMPOSER"
        if direct_decomposer_result
        else f"A:{workspace.run_id}:OR"
    )
    producer_role = "decomposer" if direct_decomposer_result else "orchestrator"
    producer_ref = child.get("read_response_evidence_ref") or child.get("spawn_evidence_ref")
    binding = (
        workspace.bindings.bind(
            thread_id=child_id,
            session_id=None,
            agent_id=producer_id,
            role_profile_id=producer_role,
            parent_thread_id=child.get("parent_thread_id"),
            spawn_call_id=child.get("spawn_call_id"),
            evidence_ref=producer_ref,
        )
        if direct_decomposer_result
        else workspace.bindings.get(child.get("parent_thread_id"))
    )
    spec = workspace.artifacts.publish(
        artifact_id=f"A:Specification:{workspace.run_id}",
        artifact_type="Specification",
        ref=str(spec_path), digest=sha256_bytes(spec_bytes),
        logical_producer_agent_id=producer_id,
        logical_producer_role=producer_role,
    )
    task = workspace.artifacts.publish(
        artifact_id=f"A:TaskList:{workspace.run_id}",
        artifact_type="TaskList",
        ref=str(task_path), digest=sha256_bytes(task_bytes),
        logical_producer_agent_id=producer_id,
        logical_producer_role=producer_role,
    )
    handoffs = HandoffRecorder(workspace.events)
    root = workspace.bindings.get(child.get("parent_thread_id"))
    h1 = handoffs.create(
        handoff_id=f"H:{workspace.run_id}:CHI01",
        source=ParticipantRef(root.agent_id, root.role_profile_id),
        target=ParticipantRef(producer_id, producer_role),
        intent="DELEGATE_TASK", purpose="Decompose business intention",
        runtime_correlation={"child_thread_id": child_id, "spawn_call_id": child.get("spawn_call_id")},
        evidence_ref=child.get("spawn_evidence_ref"),
    )
    handoffs.correlate(h1["handoff_id"], call_id=child.get("spawn_call_id"),
                       sender_thread_id=root.thread_id, receiver_thread_id=child_id,
                       evidence_ref=child.get("spawn_evidence_ref"))
    context = make_context(
        context_id=f"CTX:{workspace.run_id}:S01",
        summary="Native Decomposer result materialized for S01 review",
        source_refs=[
            {"source_kind": "Artifact", "source_id": spec.artifact_id, "revision": spec.revision},
            {"source_kind": "Artifact", "source_id": task.artifact_id, "revision": task.revision},
        ],
    )
    h2 = handoffs.create(
        handoff_id=f"H:{workspace.run_id}:CHI02",
        source=ParticipantRef(producer_id, producer_role),
        target=ParticipantRef(root.agent_id, root.role_profile_id),
        intent="PROVIDE_RESULT", purpose="Return native decomposition result",
        artifact_refs=[spec.as_ref(), task.as_ref()], context=context,
        runtime_correlation={"child_thread_id": child_id, "turn_id": child.get("turn_id")},
        evidence_ref=child.get("turn_evidence_refs", [None])[-1],
    )
    handoffs.correlate(h2["handoff_id"], call_id=child.get("spawn_call_id"),
                       sender_thread_id=child_id, receiver_thread_id=root.thread_id,
                       evidence_ref=child.get("turn_evidence_refs", [None])[-1])
    gate = None
    if _explicit_s01_request(root_text):
        gate = GateRecorder(workspace.events).request(
            gate_id="S01", purpose="Review Specification and TaskList",
            requested_by=ParticipantRef(root.agent_id, root.role_profile_id),
            reviewed_artifact_refs=[spec.as_ref(), task.as_ref()],
        )
    else:
        workspace.events.append(
            "S01_MATERIALIZATION_INCOMPLETE",
            layer="audit",
            evidence_ref=root_evidence_ref,
            reason="Orchestrator result did not explicitly request S01 in PENDING state.",
            artifact_refs=[spec.as_ref().to_dict(), task.as_ref().to_dict()],
        )
    workspace.events.append(
        "SEMANTIC_PROVENANCE_CLASSIFIED",
        layer="audit",
        subject_ids=[h1["handoff_id"], h2["handoff_id"]],
        subject_kind="HANDOFF",
        classification="POSTHOC_INFERRED",
        reason="Native spawn/wait evidence exists, but no native formal Handoff declaration was emitted.",
        evidence_refs=[child.get("spawn_evidence_ref"), child.get("turn_evidence_refs", [None])[-1]],
    )
    workspace.events.append(
        "SEMANTIC_PROVENANCE_CLASSIFIED",
        layer="audit",
        subject_ids=["S01"],
        subject_kind="GATE",
        classification=("AGENT_DECLARED_TEXT_SERIALIZED" if gate else "UNSUPPORTED"),
        reason="Orchestrator explicitly declared S01 PENDING in its native result; no native Gate API event exists.",
        evidence_refs=[root_evidence_ref],
    )
    workspace.events.append(
        "ARTIFACTS_MATERIALIZED_FROM_NATIVE_RESULT",
        layer="semantic",
        evidence_ref=source_evidence_ref,
        producer_thread_id=child_id,
        producer_role=producer_role,
        orchestrator_result_evidence_ref=root_evidence_ref,
        source_kind=source_kind,
        native_decomposer_result_observed=bool(child_text.strip()),
        artifact_refs=[spec.as_ref().to_dict(), task.as_ref().to_dict()],
    )
    return {"specification": spec.to_dict(), "task_list": task.to_dict(),
            "handoffs": [h1, h2], "gate": gate, "binding": binding.to_dict()}
