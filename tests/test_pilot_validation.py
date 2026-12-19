from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

from core_v1.pilot_validation import EXPECTED_OBLIGATIONS, validate_pilot_evidence


ROOT = Path(__file__).resolve().parents[1]
STAMP = "2026-11-11T10:00:00Z"


def sample():
    codebase = {
        "artifact_id": "A:Codebase:P0", "artifact_type": "Codebase",
        "revision": 1, "ref": "git:owner/repo@base",
        "digest": "sha256:abc",
        "logical_producer_agent_id": None, "logical_producer_role": None,
    }
    change = {
        "artifact_id": "A:ChangeSet:P0", "artifact_type": "ChangeSet",
        "revision": 1, "ref": "candidate.patch",
        "digest": "sha256:def",
        "logical_producer_agent_id": "IM-1",
        "logical_producer_role": "implementer",
    }
    def bind(thread, agent, role, parent=None):
        return {
            "thread_id": thread, "session_id": "session-1",
            "agent_id": agent, "role_profile_id": role,
            "parent_thread_id": parent, "spawn_call_id": None,
            "bound_at": STAMP, "closed_at": None,
            "evidence_ref": "raw:1",
        }
    bindings = [
        bind("ROOT", "OR", "orchestrator"),
        bind("IM", "IM-1", "implementer", "ROOT"),
    ]
    raw = [
        {"captured_at": STAMP, "direction": "client_to_server",
         "evidence_ref": "raw:1", "payload": {"method": "turn/start"}},
        {"captured_at": STAMP, "direction": "server_to_client",
         "evidence_ref": "raw:2", "payload": {"method": "turn/started"}},
    ]
    events = [
        {"event": "RUN_STARTED", "layer": "semantic", "timestamp": STAMP},
        *[
            {"event": "AGENT_BOUND", "layer": "semantic",
             "timestamp": STAMP, "binding": row}
            for row in bindings
        ],
        {"event": "RUNTIME_TURN_STARTED", "layer": "runtime",
         "timestamp": STAMP, "evidence_ref": "raw:1", "thread_id": "ROOT"},
        {"event": "RUNTIME_TURN_COMPLETED", "layer": "runtime",
         "timestamp": STAMP, "evidence_ref": "raw:2", "thread_id": "ROOT"},
        {"event": "HANDOFF_CREATED", "layer": "semantic", "timestamp": STAMP,
         "handoff": {
             "handoff_id": "H1", "source": {"agent_id": "OR", "role": "orchestrator"},
             "target": {"agent_id": "IM-1", "role": "implementer"},
             "intent": "DELEGATE_TASK", "purpose": "Implement changes",
             "status": "PENDING", "artifact_refs": [{
                 "artifact_id": change["artifact_id"],
                 "artifact_type": "ChangeSet", "revision": 1,
             }]
         }},
    ]
    for gate_id in ("S01", "S02", "S07/S08"):
        events.append({
            "event": "GATE_REQUESTED", "layer": "semantic",
            "timestamp": STAMP,
            "gate": {
                "gate_id": gate_id, "status": "PENDING",
                "purpose": "Human review",
                "requested_by": {"agent_id": "OR", "role": "orchestrator"},
                "reviewed_artifact_refs": [{
                    "artifact_id": change["artifact_id"],
                    "artifact_type": "ChangeSet", "revision": 1,
                }],
            },
        })
    dimensions = {}
    for name, obligations in EXPECTED_OBLIGATIONS.items():
        obligations = sorted(obligations)
        dimensions[name] = {
            "dimension": name,
            "obligations": [
                {"obligation_id": oid, "state": "SATISFIED"}
                for oid in obligations
            ],
            "counts": {
                "satisfied": len(obligations), "violated": 0,
                "not_observable": 0, "not_applicable": 0,
            },
            "C_d": 1.0, "E_d": 1.0,
        }
    conformance = {
        "dimensions": dimensions,
        "critical_coverage": {
            "implemented": [f"CV{i:02}" for i in range(1, 7)],
            "status": {f"CV{i:02}": "SATISFIED" for i in range(1, 7)},
        },
        "critical_violations": [],
    }
    manifest = {
        "run_id": "P0-FEATUREBENCH", "run_kind": "pilot",
        "framework_version": "core-v1/0.1.0",
        "pim_domain_version": "Core-V1-v5",
        "pim_sequence_version": "Core-V1-v5",
        "obligations_version": "Core-V1-v8",
        "repository": "owner/repo", "base_sha": "1234567",
        "benchmark": "FeatureBench", "model": "gpt-test",
        "reasoning_effort": "medium", "sandbox_mode": "workspace-write",
        "instrumentation_version": "sha", "normalizer_version": "sha",
        "analyzer_version": "sha",
    }
    return {
        "raw": raw, "bindings": bindings, "events": events,
        "artifacts": [codebase, change],
        "manifest": manifest, "conformance": conformance,
        "schema_dir": ROOT / ".framework" / "schemas",
    }


def test_pilot_evidence_criteria_accept_schema_and_coherent_counts():
    data = sample()
    checks = validate_pilot_evidence(**data)
    assert all(checks.values()), checks


def test_pilot_evidence_rejects_malformed_raw_trace_and_unbound_threads():
    data = sample()
    data["raw"][1]["evidence_ref"] = "raw:1"
    checks = validate_pilot_evidence(**data)
    assert not checks["C1_raw_trace_persistible"]

    data = sample()
    data["bindings"][1] = {
        **data["bindings"][1], "role_profile_id": "explorer"
    }
    checks = validate_pilot_evidence(**data)
    assert not checks["C2_thread_bindings_present"]


def test_pilot_evidence_rejects_unresolved_handoff_and_bad_gate_schema():
    data = sample()
    data["events"][-1]["gate"]["reviewed_artifact_refs"][0]["revision"] = 99
    checks = validate_pilot_evidence(**data)
    assert not checks["C3_structured_handoff_artifact_gate"]

    data = sample()
    data["events"][-1]["gate"]["status"] = "APPROVED"
    checks = validate_pilot_evidence(**data)
    assert not checks["C3_structured_handoff_artifact_gate"]


def test_pilot_evidence_requires_all_obligations_and_recomputed_metrics():
    data = sample()
    data["conformance"]["dimensions"]["stage"]["obligations"].pop()
    checks = validate_pilot_evidence(**data)
    assert not checks["C5_all_dimensions_classified"]

    data = sample()
    data["conformance"]["dimensions"]["stage"]["C_d"] = 0.3
    checks = validate_pilot_evidence(**data)
    assert not checks["C7_metrics_and_critical_coverage_present"]

    data = sample()
    stage = data["conformance"]["dimensions"]["stage"]
    stage["obligations"][0]["state"] = "NOT_OBSERVABLE"
    stage["counts"]["satisfied"] -= 1
    stage["counts"]["not_observable"] += 1
    stage["C_d"] = 1.0
    stage["E_d"] = (len(stage["obligations"]) - 1) / len(stage["obligations"])
    checks = validate_pilot_evidence(**data)
    assert not checks["C6_no_applicable_not_observable"]
    assert checks["C7_metrics_and_critical_coverage_present"]


def test_pilot_evidence_rejects_missing_native_runtime_evidence():
    data = sample()
    for event in data["events"]:
        if event.get("event") == "RUNTIME_TURN_COMPLETED":
            event["evidence_ref"] = "raw:unknown"
    checks = validate_pilot_evidence(**data)
    assert not checks["C4_normalized_framework_events_present"]
