from __future__ import annotations

import json
from pathlib import Path

import pytest

from core_v1.models import ArtifactRef, ParticipantRef
from core_v1.native_declarations import (
    declared_decomposition, declared_exploration_choice, declared_plan,
    gate_request_key, gate_request_schema, validate_gate_declaration,
)
from core_v1.run import RunWorkspace
from core_v1.storage import append_jsonl, sha256_bytes
from scripts import run_core_v1_case as runner


def ref(artifact_type: str, artifact_id: str | None = None) -> ArtifactRef:
    return ArtifactRef(artifact_id or f"A:{artifact_type}:F001", artifact_type, 1)


def native_gate(gate_id: str, refs: list[ArtifactRef]) -> str:
    return json.dumps({gate_request_key(gate_id): {
        "gate_id": gate_id, "status": "PENDING", "purpose": "Human review",
        "artifact_refs": [r.to_dict() for r in refs],
    }})


def test_d74_preserves_declared_id_and_exact_physical_bytes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    child = json.dumps({"artifact_id": "custom-architect-plan", "artifact_type": "TechnicalPlan",
                        "revision": 1, "technical_plan_markdown": "# Plan\r\nEvidence"})
    ident, rev, text = declared_plan(child)
    assert (ident, rev) == ("custom-architect-plan", 1)
    monkeypatch.setattr(runner, "ROOT", tmp_path)
    ws = RunWorkspace(tmp_path, "NATIVE")
    ws.initialize({"run_id": "NATIVE", "repository": "example/repo", "base_sha": "a" * 40})
    record = runner._publish_text(ws, artifact_id=ident, artifact_type="TechnicalPlan",
                                  filename="technical-plan.md", text=text, agent_id="AR-1",
                                  role="architect")
    path = ws.root / record.ref
    assert record.artifact_id == ident
    assert path.read_bytes() == b"# Plan\nEvidence\n"
    assert record.digest == sha256_bytes(path.read_bytes())


@pytest.mark.parametrize("value", [
    {"artifact_id": "", "artifact_type": "TechnicalPlan", "revision": 1, "technical_plan_markdown": "x"},
    {"artifact_id": "plan", "artifact_type": "SystemMap", "revision": 1, "technical_plan_markdown": "x"},
    {"artifact_id": "plan", "artifact_type": "TechnicalPlan", "revision": 2, "technical_plan_markdown": "x"},
    {"artifact_id": "plan", "artifact_type": "TechnicalPlan", "revision": 1, "technical_plan_markdown": ""},
])
def test_d74_rejects_invalid_architect_declarations(value: dict) -> None:
    with pytest.raises(RuntimeError):
        declared_plan(json.dumps(value))


def test_specification_and_tasklist_use_child_content_not_root_relay() -> None:
    spec, tasks = declared_decomposition(json.dumps({
        "specification_markdown": "Native spec", "task_list_markdown": "Native tasks",
    }))
    assert (spec, tasks) == ("Native spec", "Native tasks")
    with pytest.raises(RuntimeError):
        declared_decomposition("Root said it exists")


def test_explorer_choice_comes_from_architect() -> None:
    assert declared_exploration_choice(json.dumps({
        "needs_explorer": True, "exploration_scope": "Inspect module", "artifact_id": None,
    })) == (True, "Inspect module")
    with pytest.raises(RuntimeError):
        declared_exploration_choice(json.dumps({"needs_explorer": False}))


@pytest.mark.parametrize("gate_id,types", [
    ("S01", ["Specification", "TaskList"]),
    ("S02", ["Specification", "TechnicalPlan"]),
    ("S02", ["Specification", "TechnicalPlan", "SystemMap"]),
    ("S07/S08", ["SecurityReport", "ChangeSet", "ExecutionTrace"]),
])
def test_d5_d75_native_gate_exact_refs(gate_id: str, types: list[str]) -> None:
    refs = [ref(t) for t in types]
    assert gate_request_schema(gate_id, len(refs))["required"] == [gate_request_key(gate_id)]
    assert validate_gate_declaration(native_gate(gate_id, refs), gate_id, refs) == "Human review"


@pytest.mark.parametrize("mutation", ["missing", "approved", "wrong_id", "extra", "duplicate"])
def test_native_gate_rejects_invented_or_different_review_set(mutation: str) -> None:
    refs = [ref("Specification"), ref("TechnicalPlan")]
    obj = json.loads(native_gate("S02", refs))
    req = obj["s02_request"]
    if mutation == "missing":
        obj = {"other_key": req}
    elif mutation == "approved":
        req["status"] = "APPROVED"
    elif mutation == "wrong_id":
        req["artifact_refs"][1]["artifact_id"] = "python-synthetic-plan"
    elif mutation == "extra":
        req["artifact_refs"].append(ref("TaskList").to_dict())
    elif mutation == "duplicate":
        req["artifact_refs"][1] = refs[0].to_dict()
    with pytest.raises(RuntimeError):
        validate_gate_declaration(json.dumps(obj), "S02", refs)


class _NativeClient:
    def __init__(self, ws: RunWorkspace, text: str, capture: bool = True):
        self.ws, self.text, self.capture = ws, text, capture

    def request(self, method: str, args: dict, *, timeout: float) -> dict:
        assert method == "turn/start"
        assert "outputSchema" in args
        return {"turn": {"id": "t-native"}}

    def wait_for(self, predicate, *, timeout: float) -> dict:
        result = {"method": "turn/completed", "params": {
            "threadId": "root", "turn": {"id": "t-native", "items": [
                {"type": "agentMessage", "phase": "final_answer", "text": self.text}
            ]},
        }}
        assert predicate(result)
        if self.capture:
            append_jsonl(self.ws.raw_events_path, {
                "direction": "server_to_client", "evidence_ref": "raw:native",
                "payload": result,
            })
        return result


class _NativeRuntime:
    @staticmethod
    def _final_agent_text(completed: dict) -> str:
        return completed["params"]["turn"]["items"][0]["text"]


@pytest.mark.parametrize("gate_id,types", [
    ("S01", ["Specification", "TaskList"]),
    ("S02", ["Specification", "TechnicalPlan"]),
    ("S07/S08", ["SecurityReport", "ChangeSet", "ExecutionTrace"]),
])
def test_gate_is_published_only_after_native_root_declaration(
    tmp_path: Path, gate_id: str, types: list[str],
) -> None:
    ws = RunWorkspace(tmp_path, "NATIVE-GATE")
    ws.initialize({"run_id": "NATIVE-GATE", "repository": "example/repo", "base_sha": "a" * 40})
    refs = [ref(t) for t in types]
    client = _NativeClient(ws, native_gate(gate_id, refs))
    runner._request_native_gate(ws, client, _NativeRuntime(), "root",
                                gate_id=gate_id, requested_by=ParticipantRef("OR", "orchestrator"),
                                reviewed_refs=refs, context_refs=[ref("TaskList")] if gate_id=="S02" else [])
    requests = [row for row in ws.events.read() if row["event"] == "GATE_REQUESTED"]
    assert len(requests) == 1
    assert requests[0]["gate"]["status"] == "PENDING"
    assert {x["artifact_type"] for x in requests[0]["gate"]["reviewed_artifact_refs"]} == set(types)
    assert not any(row["event"] == "GATE_DECIDED" for row in ws.events.read())


def test_missing_native_gate_evidence_does_not_invent_gate(tmp_path: Path) -> None:
    ws = RunWorkspace(tmp_path, "NO-EVIDENCE")
    ws.initialize({"run_id": "NO-EVIDENCE", "repository": "example/repo", "base_sha": "a" * 40})
    refs = [ref("Specification"), ref("TechnicalPlan")]
    with pytest.raises(RuntimeError, match="raw evidence"):
        runner._request_native_gate(
            ws, _NativeClient(ws, native_gate("S02", refs), capture=False),
            _NativeRuntime(), "root", gate_id="S02",
            requested_by=ParticipantRef("OR", "orchestrator"), reviewed_refs=refs,
        )
    assert not any(row["event"] == "GATE_REQUESTED" for row in ws.events.read())
    assert any(row["event"] == "NATIVE_GATE_DECLARATION_REJECTED" for row in ws.events.read())
