from __future__ import annotations

from typing import Any

from .storage import read_jsonl


def audit_provenance(workspace) -> dict[str, Any]:
    events = workspace.events.read()
    artifacts = workspace.artifacts.all()
    raw = read_jsonl(workspace.raw_events_path)
    native_refs = {
        row.get("evidence_ref")
        for row in raw
        if row.get("evidence_ref")
    }
    status = __import__("json").loads(workspace.status_path.read_text(encoding="utf-8"))
    child_ids = {c.get("thread_id") for c in status.get("observed_children", [])}
    child_marker_refs = [
        row.get("evidence_ref") for row in raw
        if row.get("payload", {}).get("method") == "item/completed"
        and row.get("payload", {}).get("params", {}).get("threadId") in child_ids
        and "[CORE_V1_SPECIFICATION_BEGIN]" in row.get("payload", {}).get("params", {}).get("item", {}).get("text", "")
    ]
    matrix: list[dict[str, Any]] = []
    for artifact in artifacts:
        if artifact.artifact_type not in {"Specification", "TaskList"}:
            continue
        matrix.append({
            "element": artifact.artifact_type,
            "origin": "native agent result marker",
            "producer": artifact.logical_producer_role,
            "native_evidence": child_marker_refs,
            "python_transformation": "exact marker extraction, file write, digest and registry serialization",
            "classification": "AGENT_DECLARED + DETERMINISTIC_SERIALIZATION",
            "normative_status": "content supported; publication performed by framework adapter",
        })
    for handoff in [e for e in events if e.get("event") == "HANDOFF_CREATED"]:
        h = handoff.get("handoff") or {}
        matrix.append({
            "element": h.get("handoff_id"),
            "origin": "native spawn/wait mapped to Core-V1 semantic shape",
            "producer": (h.get("source") or {}).get("role"),
            "native_evidence": [handoff.get("evidence_ref")],
            "python_transformation": "constructed participants, intent, purpose, status and runtime correlation",
            "classification": "POSTHOC_INFERRED",
            "normative_status": "runtime transport supported; formal Handoff declaration not independently observed",
        })
    gate = next((e for e in events if e.get("event") == "GATE_REQUESTED"), None)
    if gate:
        matrix.append({
            "element": "S01",
            "origin": "Orchestrator native text explicitly states S01 PENDING",
            "producer": ((gate.get("gate") or {}).get("requested_by") or {}).get("role"),
            "native_evidence": [
                e.get("evidence_ref") for e in events
                if e.get("event") == "SEMANTIC_PROVENANCE_CLASSIFIED"
                and e.get("subject_kind") == "GATE"
            ],
            "python_transformation": "serialized declaration through GateRecorder",
            "classification": "AGENT_DECLARED_TEXT_SERIALIZED",
            "normative_status": "PENDING is explicit and no decision is fabricated; native Gate API declaration unavailable",
        })
    return {
        "run_id": workspace.run_id,
        "matrix": matrix,
        "formal_events_are_not_independent_native_proof": True,
        "native_evidence_refs_resolvable": all(
            isinstance(ref, str) and ref in native_refs
            for row in matrix for ref in row.get("native_evidence", [])
        ),
    }
