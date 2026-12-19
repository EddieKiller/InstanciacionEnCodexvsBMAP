from __future__ import annotations

import json
from pathlib import Path

from core_v1.d5_materialization import materialize_s01
from core_v1.run import RunWorkspace
from core_v1.storage import append_jsonl, sha256_bytes, write_json


def test_materialize_native_decomposer_result_and_leave_s01_pending(tmp_path: Path) -> None:
    workspace = RunWorkspace(tmp_path / "framework", "D5")
    workspace.initialize({"run_id": "D5", "repository": "local/target", "base_sha": "a" * 40})
    workspace.bindings.bind(
        thread_id="root", session_id="s", agent_id="A:D5:OR", role_profile_id="orchestrator",
        parent_thread_id=None, spawn_call_id=None, evidence_ref="raw:root",
    )
    child = "child"
    status = {
        "root_thread_id": "root",
        "observed_children": [{
            "thread_id": child, "agent_role": "decomposer", "parent_thread_id": "root",
            "spawn_call_id": "spawn-1", "spawn_evidence_ref": "raw:spawn",
            "read_response_evidence_ref": "raw:read", "turn_id": "turn-1",
            "turn_evidence_refs": ["raw:turn"],
        }]
    }
    write_json(workspace.status_path, status)
    text = (
        "[CORE_V1_SPECIFICATION_BEGIN]\n# Spec\n[CORE_V1_SPECIFICATION_END]\n"
        "[CORE_V1_TASKLIST_BEGIN]\n- [ ] Task\n[CORE_V1_TASKLIST_END]\n"
        "Gate S01 requested with status PENDING."
    )
    append_jsonl(workspace.raw_events_path, {
        "payload": {"method": "item/completed", "params": {
            "threadId": child, "item": {"type": "agentMessage", "text": text}
        }}
    })
    append_jsonl(workspace.raw_events_path, {
        "payload": {"method": "item/completed", "params": {
            "threadId": "root", "item": {"type": "agentMessage", "text": text}
        }}
    })
    result = materialize_s01(workspace)
    assert result["specification"]["logical_producer_role"] == "decomposer"
    assert result["task_list"]["revision"] == 1
    gate_events = [e for e in workspace.events.read() if e["event"] == "GATE_REQUESTED"]
    assert gate_events[-1]["gate"]["status"] == "PENDING"
    assert not any(e["event"] == "GATE_DECIDED" for e in workspace.events.read())


def test_materialized_artifacts_digest_exact_lf_bytes_and_preserve_content(tmp_path: Path) -> None:
    workspace = RunWorkspace(tmp_path / "framework", "D5-BYTES")
    workspace.initialize({"run_id": "D5-BYTES", "repository": "local/target", "base_sha": "a" * 40})
    workspace.bindings.bind(
        thread_id="root", session_id="s", agent_id="A:D5-BYTES:OR", role_profile_id="orchestrator",
        parent_thread_id=None, spawn_call_id=None, evidence_ref="raw:root",
    )
    child = "child"
    write_json(workspace.status_path, {
        "root_thread_id": "root",
        "observed_children": [{
            "thread_id": child, "agent_role": "decomposer", "parent_thread_id": "root",
            "spawn_evidence_ref": "raw:spawn", "read_response_evidence_ref": "raw:read",
            "turn_id": "turn", "turn_evidence_refs": ["raw:turn"],
        }],
    })
    text = (
        "[CORE_V1_SPECIFICATION_BEGIN]\r\n# Spec\r\nLine\twith tab\r\n[CORE_V1_SPECIFICATION_END]\r\n"
        "[CORE_V1_TASKLIST_BEGIN]\r\n- [ ] Task\r\n[CORE_V1_TASKLIST_END]\r\n"
        "Gate S01 requested with status PENDING."
    )
    for thread_id in (child, "root"):
        append_jsonl(workspace.raw_events_path, {
            "payload": {"method": "item/completed", "params": {
                "threadId": thread_id, "item": {"type": "agentMessage", "text": text}
            }}
        })

    result = materialize_s01(workspace)
    spec_path = workspace.run_dir / "artifacts" / "specification.md"
    task_path = workspace.run_dir / "artifacts" / "task-list.md"
    assert spec_path.read_bytes() == b"# Spec\nLine\twith tab\n"
    assert task_path.read_bytes() == b"- [ ] Task\n"
    assert b"\r\n" not in spec_path.read_bytes()
    assert b"\r\n" not in task_path.read_bytes()
    records = {row["artifact_type"]: row for row in map(json.loads, workspace.artifacts.path.read_text(encoding="utf-8").splitlines())}
    assert records["Specification"]["digest"] == sha256_bytes(spec_path.read_bytes())
    assert records["TaskList"]["digest"] == sha256_bytes(task_path.read_bytes())
    assert records["Specification"]["revision"] == 1
    assert records["TaskList"]["revision"] == 1
    assert records["Specification"]["logical_producer_role"] == "decomposer"
    assert records["TaskList"]["logical_producer_role"] == "decomposer"
    assert result["gate"]["status"] == "PENDING"


def test_missing_s01_declaration_does_not_create_gate(tmp_path: Path) -> None:
    workspace = RunWorkspace(tmp_path / "framework", "D5-NO-GATE")
    workspace.initialize({"run_id": "D5-NO-GATE", "repository": "local/target", "base_sha": "a" * 40})
    workspace.bindings.bind(
        thread_id="root", session_id="s", agent_id="A:D5-NO-GATE:OR", role_profile_id="orchestrator",
        parent_thread_id=None, spawn_call_id=None, evidence_ref="raw:root",
    )
    child = "child"
    write_json(workspace.status_path, {
        "root_thread_id": "root",
        "observed_children": [{"thread_id": child, "agent_role": "decomposer", "parent_thread_id": "root", "spawn_evidence_ref": "raw:spawn", "read_response_evidence_ref": "raw:read", "turn_id": "turn", "turn_evidence_refs": ["raw:turn"]}],
    })
    markers = "[CORE_V1_SPECIFICATION_BEGIN]\nSpec\n[CORE_V1_SPECIFICATION_END]\n[CORE_V1_TASKLIST_BEGIN]\nTask\n[CORE_V1_TASKLIST_END]"
    for thread_id in (child, "root"):
        append_jsonl(workspace.raw_events_path, {"evidence_ref": f"raw:{thread_id}", "payload": {"method": "item/completed", "params": {"threadId": thread_id, "item": {"type": "agentMessage", "text": markers}}}})
    result = materialize_s01(workspace)
    assert result["gate"] is None
    assert not any(e["event"] == "GATE_REQUESTED" for e in workspace.events.read())
    assert any(e["event"] == "S01_MATERIALIZATION_INCOMPLETE" for e in workspace.events.read())


def test_fallback_content_is_attributed_to_orchestrator(tmp_path: Path) -> None:
    workspace = RunWorkspace(tmp_path / "framework", "D5-FALLBACK")
    workspace.initialize({"run_id": "D5-FALLBACK", "repository": "local/target", "base_sha": "a" * 40})
    workspace.bindings.bind(thread_id="root", session_id="s", agent_id="A:D5-FALLBACK:OR", role_profile_id="orchestrator", parent_thread_id=None, spawn_call_id=None, evidence_ref="raw:root")
    child = "child"
    write_json(workspace.status_path, {"root_thread_id": "root", "observed_children": [{"thread_id": child, "agent_role": "decomposer", "parent_thread_id": "root", "spawn_evidence_ref": "raw:spawn", "read_response_evidence_ref": "raw:read", "turn_id": "turn", "turn_evidence_refs": ["raw:turn"]}]})
    child_text = "Decomposer result without formal markers."
    root_text = "[CORE_V1_SPECIFICATION_BEGIN]\nSpec\n[CORE_V1_SPECIFICATION_END]\n[CORE_V1_TASKLIST_BEGIN]\nTask\n[CORE_V1_TASKLIST_END]\nGate S01 requested PENDING."
    append_jsonl(workspace.raw_events_path, {"payload": {"method": "item/completed", "params": {"threadId": child, "item": {"type": "agentMessage", "text": child_text}}}})
    append_jsonl(workspace.raw_events_path, {"payload": {"method": "item/completed", "params": {"threadId": "root", "item": {"type": "agentMessage", "text": root_text}}}})
    result = materialize_s01(workspace)
    assert result["specification"]["logical_producer_role"] == "orchestrator"
