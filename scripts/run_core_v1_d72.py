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
RUN_ID = "H1-D7.2-S02-20261117-02"
SOURCE_TARGET = Path(r"C:\Users\EQUIPO\Documents\proyecto_de_titulo\Repositorios\core-v1-h1-d5-target-20261117-02")
TARGET = Path(r"C:\Users\EQUIPO\Documents\proyecto_de_titulo\Repositorios\core-v1-h1-d72-target-20261117-02")
HUMAN_ACTOR_ID = "TEAM-CORE-V1"


def publish_bytes(text: str) -> bytes:
    return text.replace("\r\n", "\n").replace("\r", "\n").encode("utf-8")


def main() -> int:
    source = RunWorkspace(ROOT, SOURCE_RUN)
    workspace = RunWorkspace(ROOT, RUN_ID)
    if not source.run_dir.exists() or workspace.run_dir.exists() or TARGET.exists():
        raise RuntimeError("source/derived run or target already exists")
    shutil.copytree(SOURCE_TARGET, TARGET)
    source_manifest = source.manifest()
    manifest = deepcopy(source_manifest)
    manifest.update({
        "run_id": RUN_ID,
        "instance_id": RUN_ID,
        "started_at": utc_now(),
        "finished_at": None,
        "parent_run_id": SOURCE_RUN,
        "continuation_kind": "D72_CORRECTIVE_INTERVENTION",
        "configuration_variant": "D7.2-PSM-CORRECTIVE",
        "human_actor_id": HUMAN_ACTOR_ID,
        "target_repo_path": str(TARGET.resolve()),
    })
    workspace.initialize(manifest)
    source_events = read_jsonl(source.framework_events_path)
    source_gate = next(e for e in source_events if e.get("event") == "GATE_REQUESTED")
    source_records = {r["artifact_type"]: r for r in read_jsonl(source.artifacts_path) if r.get("artifact_type") in {"Specification", "TaskList"}}
    workspace.events.append("RUN_CONTINUED_FROM", layer="semantic", source_run_id=SOURCE_RUN, source_gate_id="S01", continuation_kind="D72_CORRECTIVE_INTERVENTION")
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

Delegate exactly one native Architect specialist and wait for its result.
This fixture is small and has sufficient evidence; do not activate Explorer.
Architect must output only TechnicalPlan, never SystemMap, never implementation,
verification, or S02 approval. If descriptive structure is useful, keep it inside
TechnicalPlan and do not publish a SystemMap Artifact.

After consuming the Architect result, explicitly request Gate S02 in your final
response with status PENDING, purpose, and exact artifact IDs/revisions for
Specification, TaskList and TechnicalPlan. Do not approve or reject S02.

Return exactly JSON with no fences:
{{"technical_plan_markdown":"...", "s02_request": {{"gate_id":"S02", "status":"PENDING", "purpose":"...", "artifact_refs":[{{"artifact_id":"...", "artifact_type":"...", "revision":1}}]}}}}
""".strip()
        architect = runtime.dispatch_specialist(root_thread_id=root.thread_id, role_profile_id="architect", agent_id=f"A:{RUN_ID}:ARCHITECT", prompt=prompt, output_schema={"type":"object","additionalProperties":False,"required":["technical_plan_markdown","s02_request"],"properties":{"technical_plan_markdown":{"type":"string","minLength":1},"s02_request":{"type":"object","additionalProperties":False,"required":["gate_id","status","purpose","artifact_refs"],"properties":{"gate_id":{"type":"string"},"status":{"type":"string"},"purpose":{"type":"string","minLength":1},"artifact_refs":{"type":"array","items":{"type":"object","additionalProperties":False,"required":["artifact_id","artifact_type","revision"],"properties":{"artifact_id":{"type":"string"},"artifact_type":{"type":"string"},"revision":{"type":"integer","minimum":1}}}}}}}}, cwd=TARGET, timeout=900.0)
        handoffs.correlate(h3["handoff_id"], call_id=architect.spawn_call_id, sender_thread_id=root.thread_id, receiver_thread_id=architect.child_thread_id, evidence_ref=architect.spawn_evidence_ref)
        handoffs.transition(h3["handoff_id"], from_status="PENDING", to_status="ACCEPTED", evidence_ref=architect.child_started_evidence_ref, timestamp=architect.child_started_timestamp)
        handoffs.transition(h3["handoff_id"], from_status="ACCEPTED", to_status="COMPLETED", evidence_ref=architect.child_completed_evidence_ref, timestamp=architect.child_completed_timestamp)
        payload = json.loads(architect.root_final_text)
        plan_text = payload["technical_plan_markdown"].strip() + "\n"
        plan_bytes = publish_bytes(plan_text)
        plan_path = workspace.run_dir / "artifacts" / "technical-plan.md"
        plan_path.parent.mkdir(parents=True, exist_ok=True)
        plan_path.write_bytes(plan_bytes)
        plan = workspace.artifacts.publish(artifact_id=f"A:TechnicalPlan:{RUN_ID}", artifact_type="TechnicalPlan", ref=str(plan_path), digest=sha256_bytes(plan_bytes), logical_producer_agent_id=f"A:{RUN_ID}:ARCHITECT", logical_producer_role="architect")
        plan_ref = plan.as_ref()
        h6 = handoffs.create(handoff_id=f"H:{RUN_ID}:CHI06", source=ParticipantRef(f"A:{RUN_ID}:ARCHITECT", "architect"), target=ParticipantRef(f"A:{RUN_ID}:OR", "orchestrator"), intent="PROVIDE_RESULT", purpose="Return TechnicalPlan from Architect", artifact_refs=[plan_ref], runtime_correlation={"child_thread_id": architect.child_thread_id, "turn_id": architect.child_turn_id}, evidence_ref=architect.child_completed_evidence_ref)
        handoffs.correlate(h6["handoff_id"], call_id=None, sender_thread_id=architect.child_thread_id, receiver_thread_id=root.thread_id, evidence_ref=architect.child_completed_evidence_ref)
        handoffs.transition(h6["handoff_id"], from_status="PENDING", to_status="ACCEPTED", evidence_ref=architect.child_completed_evidence_ref, timestamp=architect.child_completed_timestamp)
        handoffs.transition(h6["handoff_id"], from_status="ACCEPTED", to_status="COMPLETED", evidence_ref=architect.root_completed_evidence_ref, timestamp=architect.root_completed_timestamp)
        request = payload["s02_request"]
        required = {"gate_id": "S02", "status": "PENDING"}
        refs = request.get("artifact_refs")
        expected = {spec_ref.artifact_id, task_ref.artifact_id, plan_ref.artifact_id}
        if request.get("gate_id") != required["gate_id"] or request.get("status") != required["status"] or not request.get("purpose") or {r.get("artifact_id") for r in refs if isinstance(r, dict)} != expected:
            raise RuntimeError("native Orchestrator S02 request is incomplete or mismatched")
        GateRecorder(workspace.events).request(gate_id="S02", purpose=request["purpose"], requested_by=ParticipantRef(f"A:{RUN_ID}:OR", "orchestrator"), reviewed_artifact_refs=[spec_ref, task_ref, plan_ref])
        workspace.events.append("S02_REQUEST_OBSERVED_IN_NATIVE_RESULT", layer="audit", evidence_ref=architect.root_completed_evidence_ref, gate_id="S02", status="PENDING", artifact_refs=[spec_ref.to_dict(), task_ref.to_dict(), plan_ref.to_dict()])
    finally:
        exit_code = client.stop()
        runtime.append_normalized_runtime_events()
    workspace.events.append("RUN_PAUSED_AT_GATE", layer="semantic", gate_id="S02", status="PENDING", app_server_exit_code=exit_code)
    result = {"run_id": RUN_ID, "parent_run_id": SOURCE_RUN, "configuration_variant": "D7.2-PSM-CORRECTIVE", "s01": "APPROVED", "s02": "PENDING", "architect_thread_id": architect.child_thread_id if architect else None, "explorer_used": False, "technical_plan_published": bool(architect), "app_server_exit_code": exit_code}
    write_json(workspace.run_dir / "d72-result.json", result)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
