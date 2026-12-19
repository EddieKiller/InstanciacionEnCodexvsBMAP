from __future__ import annotations

import json
import shutil
from copy import deepcopy
from pathlib import Path

from core_v1.events import utc_now
from core_v1.models import ArtifactRef, ParticipantRef
from core_v1.protocol import GateRecorder, HandoffRecorder
from core_v1.run import RunWorkspace
from core_v1.runtime import CoreV1Runtime
from core_v1.storage import append_jsonl, read_jsonl, sha256_bytes, write_json
from core_v1.trace_collector import AppServerClient, RawTraceCollector


ROOT = Path(__file__).resolve().parents[1]
SOURCE_RUN = "H1-D5-S01-20261117-02"
RUN_ID = "H1-D7.4-S02-20261117-02"
SOURCE_TARGET = Path(r"C:\Users\EQUIPO\Documents\proyecto_de_titulo\Repositorios\core-v1-h1-d5-target-20261117-02")
TARGET = Path(r"C:\Users\EQUIPO\Documents\proyecto_de_titulo\Repositorios\core-v1-h1-d74-target-20261117-02")
HUMAN_ACTOR_ID = "TEAM-CORE-V1"


def publish_bytes(text: str) -> bytes:
    return text.replace("\r\n", "\n").replace("\r", "\n").encode("utf-8")


def parse_object(text: str, label: str) -> dict:
    try:
        value = json.loads(text)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"{label} did not return JSON") from exc
    if not isinstance(value, dict):
        raise RuntimeError(f"{label} JSON must be an object")
    return value


def declared_plan(child_text: str) -> tuple[str, int, str]:
    value = parse_object(child_text, "Architect child result")
    artifact_id = value.get("artifact_id")
    artifact_type = value.get("artifact_type")
    revision = value.get("revision")
    content = value.get("technical_plan_markdown")
    if not isinstance(artifact_id, str) or not artifact_id.strip():
        raise RuntimeError("Architect did not declare a non-empty artifact_id")
    if artifact_type != "TechnicalPlan":
        raise RuntimeError("Architect artifact_type is not TechnicalPlan")
    if not isinstance(revision, int) or revision < 1:
        raise RuntimeError("Architect declared an invalid revision")
    if not isinstance(content, str) or not content.strip():
        raise RuntimeError("Architect did not declare TechnicalPlan content")
    return artifact_id, revision, content.strip() + "\n"


def main() -> int:
    source = RunWorkspace(ROOT, SOURCE_RUN)
    workspace = RunWorkspace(ROOT, RUN_ID)
    if not source.run_dir.exists() or workspace.run_dir.exists() or TARGET.exists():
        raise RuntimeError("source/derived run or target already exists")

    shutil.copytree(SOURCE_TARGET, TARGET)
    manifest = deepcopy(source.manifest())
    manifest.update({
        "run_id": RUN_ID,
        "instance_id": RUN_ID,
        "started_at": utc_now(),
        "finished_at": None,
        "parent_run_id": SOURCE_RUN,
        "continuation_kind": "D74_AGENT_DECLARED_ARTIFACT_IDENTITY",
        "configuration_variant": "D7.4-AGENT-DECLARED-ID",
        "human_actor_id": HUMAN_ACTOR_ID,
        "target_repo_path": str(TARGET.resolve()),
    })
    workspace.initialize(manifest)
    source_events = read_jsonl(source.framework_events_path)
    source_gate = next(e for e in source_events if e.get("event") == "GATE_REQUESTED")
    source_records = {
        row["artifact_type"]: row
        for row in read_jsonl(source.artifacts_path)
        if row.get("artifact_type") in {"Specification", "TaskList"}
    }
    workspace.events.append("RUN_CONTINUED_FROM", layer="semantic", source_run_id=SOURCE_RUN, source_gate_id="S01", continuation_kind="D74_AGENT_DECLARED_ARTIFACT_IDENTITY")
    workspace.events.append("GATE_CONTEXT_INHERITED", layer="semantic", source_run_id=SOURCE_RUN, gate_id="S01", human_actor_id=HUMAN_ACTOR_ID, reviewed_artifact_refs=source_gate["gate"]["reviewed_artifact_refs"], source_gate_timestamp=source_gate.get("timestamp"), decision_statement="S01 approved by TEAM-CORE-V1 for exact revision 1 artifacts.")
    for record in source_records.values():
        append_jsonl(workspace.artifacts_path, record)
        workspace.events.append("ARTIFACT_REUSED_FROM_PARENT", layer="semantic", source_run_id=SOURCE_RUN, artifact=record, physical_digest_known_mismatch=True)
    GateRecorder(workspace.events).decide(gate_id="S01", decision="APPROVED", human_actor_id=HUMAN_ACTOR_ID, feedback="Approved exact Specification and TaskList revision 1.")

    collector = RawTraceCollector(workspace.raw_events_path)
    client = AppServerClient(collector, executable="codex.cmd", strict_config=True, cwd=ROOT, stderr_path=workspace.run_dir / "app-server.stderr.log")
    runtime = CoreV1Runtime(workspace=workspace, client=client)
    architect = None
    exit_code = None
    try:
        client.start()
        client.initialize()
        root = runtime.start_root(agent_id=f"A:{RUN_ID}:OR", role_profile_id="orchestrator")
        handoffs = HandoffRecorder(workspace.events)
        spec_ref = ArtifactRef(source_records["Specification"]["artifact_id"], "Specification", 1)
        task_ref = ArtifactRef(source_records["TaskList"]["artifact_id"], "TaskList", 1)
        h3 = handoffs.create(handoff_id=f"H:{RUN_ID}:CHI03", source=ParticipantRef(f"A:{RUN_ID}:OR", "orchestrator"), target=ParticipantRef(None, "architect"), intent="DELEGATE_TASK", purpose="Produce TechnicalPlan from approved S01 artifacts", artifact_refs=[spec_ref, task_ref], runtime_correlation={"sender_thread_id": root.thread_id})
        prompt = f"""
Act as the Core-V1 root Orchestrator after S01 approval by HumanActor {HUMAN_ACTOR_ID}.
Use the exact approved Specification and TaskList at these persisted references:
- {source_records['Specification']['ref']}
- {source_records['TaskList']['ref']}

Delegate exactly one native Architect specialist and wait for its result. Do not
activate Explorer for this small fixture. The Architect must produce only a
TechnicalPlan and must explicitly declare its logical identity in its own final
child response. The child response must be JSON with exactly these conceptual
fields: artifact_id (non-empty logical string chosen by Architect),
artifact_type=TechnicalPlan, revision=1, and technical_plan_markdown. Do not
derive the ID from the run_id and do not let the root invent or rewrite it.
Do not produce a SystemMap, implementation, verification result, or S02 approval.

After consuming the child result, explicitly request Gate S02 with status PENDING,
purpose, and EXACTLY these three artifact references, preserving every id/type/revision:
1. Specification: {source_records['Specification']['artifact_id']}, type Specification, revision 1.
2. TaskList: {source_records['TaskList']['artifact_id']}, type TaskList, revision 1.
3. TechnicalPlan: the same artifact_id and revision declared by Architect.
Do not omit Specification or TaskList and do not approve or reject S02.

Return exactly JSON with no fences:
{{"technical_plan_markdown":"...", "s02_request": {{"gate_id":"S02", "status":"PENDING", "purpose":"...", "artifact_refs":[{{"artifact_id":"...", "artifact_type":"...", "revision":1}}]}}}}
""".strip()
        schema = {
            "type": "object", "additionalProperties": False,
            "required": ["technical_plan_markdown", "s02_request"],
            "properties": {
                "technical_plan_markdown": {"type": "string", "minLength": 1},
                "s02_request": {
                    "type": "object", "additionalProperties": False,
                    "required": ["gate_id", "status", "purpose", "artifact_refs"],
                    "properties": {
                        "gate_id": {"type": "string"}, "status": {"type": "string"},
                        "purpose": {"type": "string", "minLength": 1},
                        "artifact_refs": {"type": "array", "minItems": 3, "maxItems": 3, "items": {
                            "type": "object", "additionalProperties": False,
                            "required": ["artifact_id", "artifact_type", "revision"],
                            "properties": {"artifact_id": {"type": "string"}, "artifact_type": {"type": "string"}, "revision": {"type": "integer", "minimum": 1}},
                        }},
                    },
                },
            },
        }
        architect = runtime.dispatch_specialist(root_thread_id=root.thread_id, role_profile_id="architect", agent_id=f"A:{RUN_ID}:ARCHITECT", prompt=prompt, output_schema=schema, cwd=TARGET, timeout=900.0)
        handoffs.correlate(h3["handoff_id"], call_id=architect.spawn_call_id, sender_thread_id=root.thread_id, receiver_thread_id=architect.child_thread_id, evidence_ref=architect.spawn_evidence_ref)
        handoffs.transition(h3["handoff_id"], from_status="PENDING", to_status="ACCEPTED", evidence_ref=architect.child_started_evidence_ref, timestamp=architect.child_started_timestamp)
        handoffs.transition(h3["handoff_id"], from_status="ACCEPTED", to_status="COMPLETED", evidence_ref=architect.child_completed_evidence_ref, timestamp=architect.child_completed_timestamp)

        if architect.child_final_text is None:
            raise RuntimeError("Architect identity is not observable in native child history")
        declared_id, declared_revision, plan_text = declared_plan(architect.child_final_text)
        root_payload = parse_object(architect.root_final_text, "Orchestrator result")
        request = root_payload.get("s02_request")
        if not isinstance(request, dict):
            raise RuntimeError("Orchestrator did not declare s02_request")

        plan_path = workspace.run_dir / "artifacts" / "technical-plan.md"
        plan_path.parent.mkdir(parents=True, exist_ok=True)
        plan_bytes = publish_bytes(plan_text)
        plan_path.write_bytes(plan_bytes)
        plan = workspace.artifacts.publish(artifact_id=declared_id, artifact_type="TechnicalPlan", ref=str(plan_path), digest=sha256_bytes(plan_bytes), logical_producer_agent_id=f"A:{RUN_ID}:ARCHITECT", logical_producer_role="architect")
        plan_ref = plan.as_ref()
        h6 = handoffs.create(handoff_id=f"H:{RUN_ID}:CHI06", source=ParticipantRef(f"A:{RUN_ID}:ARCHITECT", "architect"), target=ParticipantRef(f"A:{RUN_ID}:OR", "orchestrator"), intent="PROVIDE_RESULT", purpose="Return TechnicalPlan from Architect", artifact_refs=[plan_ref], runtime_correlation={"child_thread_id": architect.child_thread_id, "turn_id": architect.child_turn_id}, evidence_ref=architect.child_completed_evidence_ref)
        handoffs.correlate(h6["handoff_id"], call_id=None, sender_thread_id=architect.child_thread_id, receiver_thread_id=root.thread_id, evidence_ref=architect.child_completed_evidence_ref)
        handoffs.transition(h6["handoff_id"], from_status="PENDING", to_status="ACCEPTED", evidence_ref=architect.child_completed_evidence_ref, timestamp=architect.child_completed_timestamp)
        handoffs.transition(h6["handoff_id"], from_status="ACCEPTED", to_status="COMPLETED", evidence_ref=architect.root_completed_evidence_ref, timestamp=architect.root_completed_timestamp)
        refs = request.get("artifact_refs")
        expected = {(spec_ref.artifact_id, spec_ref.artifact_type, spec_ref.revision), (task_ref.artifact_id, task_ref.artifact_type, task_ref.revision), (plan_ref.artifact_id, plan_ref.artifact_type, plan_ref.revision)}
        actual = {(r.get("artifact_id"), r.get("artifact_type"), r.get("revision")) for r in refs if isinstance(r, dict)} if isinstance(refs, list) else set()
        if request.get("gate_id") != "S02" or request.get("status") != "PENDING" or not request.get("purpose") or actual != expected:
            raise RuntimeError("native Orchestrator S02 request does not preserve declared TechnicalPlan identity")
        GateRecorder(workspace.events).request(gate_id="S02", purpose=request["purpose"], requested_by=ParticipantRef(f"A:{RUN_ID}:OR", "orchestrator"), reviewed_artifact_refs=[spec_ref, task_ref, plan_ref])
        workspace.events.append("S02_REQUEST_OBSERVED_IN_NATIVE_RESULT", layer="audit", evidence_ref=architect.root_completed_evidence_ref, gate_id="S02", status="PENDING", artifact_refs=[spec_ref.to_dict(), task_ref.to_dict(), plan_ref.to_dict()])
    except Exception as exc:
        workspace.events.append("D74_MATERIALIZATION_FAILED", layer="audit", failure_type=type(exc).__name__, failure=str(exc), evidence_ref=getattr(architect, "root_completed_evidence_ref", None) if architect else None)
        raise
    finally:
        exit_code = client.stop()
        runtime.append_normalized_runtime_events()
    workspace.events.append("RUN_PAUSED_AT_GATE", layer="semantic", gate_id="S02", status="PENDING", app_server_exit_code=exit_code)
    result = {"run_id": RUN_ID, "parent_run_id": SOURCE_RUN, "configuration_variant": "D7.4-AGENT-DECLARED-ID", "s01": "APPROVED", "s02": "PENDING", "architect_thread_id": architect.child_thread_id, "declared_artifact_id": declared_id, "declared_revision": declared_revision, "technical_plan_published": True, "explorer_used": False, "app_server_exit_code": exit_code}
    write_json(workspace.run_dir / "d74-result.json", result)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
