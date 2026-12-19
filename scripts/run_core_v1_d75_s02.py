from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from core_v1.events import utc_now
from core_v1.models import ArtifactRef, ParticipantRef
from core_v1.protocol import GateRecorder
from core_v1.provenance import framework_provenance
from core_v1.run import RunWorkspace
from core_v1.runtime import CoreV1Runtime
from core_v1.storage import append_jsonl, read_jsonl, write_json
from core_v1.trace_collector import AppServerClient, RawTraceCollector

ROOT = Path(__file__).resolve().parents[1]
SOURCE_RUN = "H1-D7.4-S02-20261117-02"
RUN_ID = "H1-D7.5-S02-20261117-01"
HUMAN_ACTOR_ID = "TEAM-CORE-V1"


def main() -> int:
    source = RunWorkspace(ROOT, SOURCE_RUN)
    workspace = RunWorkspace(ROOT, RUN_ID)
    if not source.run_dir.exists() or workspace.run_dir.exists():
        raise RuntimeError("source run missing or derived run already exists")
    source_manifest = source.manifest()
    manifest = deepcopy(source_manifest)
    manifest.update({
        "run_id": RUN_ID, "instance_id": RUN_ID, "started_at": utc_now(),
        "finished_at": None, "parent_run_id": SOURCE_RUN,
        "continuation_kind": "D75_S02_REVIEW_SET_CORRECTION",
        "configuration_variant": "D7.5-FORMAL-S02-REVIEW-SET",
        "human_actor_id": HUMAN_ACTOR_ID,
        "framework_base_commit": source_manifest.get("framework_head"),
        "framework_provenance": framework_provenance(
            ROOT, base_commit=source_manifest.get("framework_head"),
            configuration_variant="D7.5-FORMAL-S02-REVIEW-SET",
        ),
    })
    workspace.initialize(manifest)
    records = {row["artifact_type"]: row for row in read_jsonl(source.artifacts_path)}
    for kind in ("Specification", "TaskList", "TechnicalPlan"):
        append_jsonl(workspace.artifacts_path, records[kind])
        workspace.events.append("ARTIFACT_REUSED_FROM_PARENT", layer="semantic", source_run_id=SOURCE_RUN, artifact=records[kind])
    workspace.events.append("RUN_CONTINUED_FROM", layer="semantic", source_run_id=SOURCE_RUN, source_gate_id="S02", continuation_kind="D75_S02_REVIEW_SET_CORRECTION")
    source_s01_refs = next(
        (event.get("gate", {}).get("reviewed_artifact_refs", [])
         for event in read_jsonl(source.framework_events_path)
         if event.get("event") == "GATE_DECIDED"
         and event.get("gate", {}).get("gate_id") == "S01"),
        [],
    )
    workspace.events.append("GATE_CONTEXT_INHERITED", layer="semantic", source_run_id=SOURCE_RUN, gate_id="S01", human_actor_id=HUMAN_ACTOR_ID, reviewed_artifact_refs=source_s01_refs, decision_statement="S01 approval inherited from D7.4; no new human decision asserted.")

    spec_ref = ArtifactRef(records["Specification"]["artifact_id"], "Specification", 1)
    task_ref = ArtifactRef(records["TaskList"]["artifact_id"], "TaskList", 1)
    plan_ref = ArtifactRef(records["TechnicalPlan"]["artifact_id"], "TechnicalPlan", 1)
    collector = RawTraceCollector(workspace.raw_events_path)
    client = AppServerClient(collector, executable="codex.cmd", strict_config=True, cwd=ROOT, stderr_path=workspace.run_dir / "app-server.stderr.log")
    runtime = CoreV1Runtime(workspace=workspace, client=client)
    exit_code = None
    try:
        client.start(); client.initialize()
        root = runtime.start_root(agent_id=f"A:{RUN_ID}:OR", role_profile_id="orchestrator")
        payload_schema = {"type": "object", "additionalProperties": False, "required": ["s02_request"], "properties": {"s02_request": {"type": "object", "additionalProperties": False, "required": ["gate_id", "status", "purpose", "artifact_refs"], "properties": {"gate_id": {"type": "string"}, "status": {"type": "string"}, "purpose": {"type": "string", "minLength": 1}, "artifact_refs": {"type": "array", "minItems": 2, "maxItems": 2, "items": {"type": "object", "additionalProperties": False, "required": ["artifact_id", "artifact_type", "revision"], "properties": {"artifact_id": {"type": "string"}, "artifact_type": {"type": "string"}, "revision": {"type": "integer", "minimum": 1}}}}}}}}
        prompt = f"""
Act as Core-V1 Orchestrator continuing from the already completed D7.4 process.
Do not spawn any specialist and do not create or modify Artifacts. Reuse these
existing persisted references exactly:
- Specification: {spec_ref.artifact_id}, revision 1
- TechnicalPlan: {plan_ref.artifact_id}, revision 1
- TaskList: {task_ref.artifact_id}, revision 1 (context only)

Request Gate S02 explicitly with status PENDING. The formal reviewed_artifact_refs
must contain EXACTLY Specification revision 1 and TechnicalPlan revision 1. Do
not include TaskList in the formal S02 review set; it is available only as
additional inherited context. There was no Explorer and no SystemMap. Do not
approve or reject S02. Return exactly JSON with s02_request containing gate_id,
status, purpose, and the two exact formal artifact references.
""".strip()
        turn = client.request("turn/start", {"threadId": root.thread_id, "input": [{"type": "text", "text": prompt}], "outputSchema": payload_schema})
        turn_id = turn["turn"]["id"]
        completed = client.wait_for(lambda msg: msg.get("method") == "turn/completed" and msg.get("params", {}).get("threadId") == root.thread_id and msg.get("params", {}).get("turn", {}).get("id") == turn_id, timeout=900.0)
        root_text = runtime._final_agent_text(completed)
        value = json.loads(root_text)
        request = value.get("s02_request")
        actual = {(x.get("artifact_id"), x.get("artifact_type"), x.get("revision")) for x in request.get("artifact_refs", [])} if isinstance(request, dict) else set()
        expected = {(spec_ref.artifact_id, "Specification", 1), (plan_ref.artifact_id, "TechnicalPlan", 1)}
        if not isinstance(request, dict) or request.get("gate_id") != "S02" or request.get("status") != "PENDING" or not request.get("purpose") or actual != expected:
            raise RuntimeError("Orchestrator did not preserve formal S02 review set")
        response_ref = next(
            (row.get("evidence_ref") for row in reversed(read_jsonl(workspace.raw_events_path))
             if row.get("direction") == "server_to_client"
             and isinstance(row.get("payload"), dict)
             and row["payload"].get("method") == "item/completed"
             and row["payload"].get("params", {}).get("item", {}).get("type") == "agentMessage"
             and row["payload"].get("params", {}).get("item", {}).get("phase") == "final_answer"),
            None,
        )
        GateRecorder(workspace.events).request(gate_id="S02", purpose=request["purpose"], requested_by=ParticipantRef(f"A:{RUN_ID}:OR", "orchestrator"), reviewed_artifact_refs=[spec_ref, plan_ref])
        workspace.events.append("S02_REQUEST_OBSERVED_IN_NATIVE_RESULT", layer="audit", evidence_ref=response_ref, gate_id="S02", status="PENDING", artifact_refs=[spec_ref.to_dict(), plan_ref.to_dict()], context_artifact_refs=[task_ref.to_dict()])
    finally:
        exit_code = client.stop(); runtime.append_normalized_runtime_events()
    workspace.events.append("RUN_PAUSED_AT_GATE", layer="semantic", gate_id="S02", status="PENDING", app_server_exit_code=exit_code)
    result = {"run_id": RUN_ID, "parent_run_id": SOURCE_RUN, "s02": "PENDING", "formal_review_refs": [spec_ref.to_dict(), plan_ref.to_dict()], "context_refs": [task_ref.to_dict()], "app_server_exit_code": exit_code}
    write_json(workspace.run_dir / "d75-result.json", result)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
