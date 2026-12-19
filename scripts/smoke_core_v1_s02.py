from __future__ import annotations

import json
from pathlib import Path

import smoke_core_v1_s01 as s01

from core_v1.conformance import ConformanceAnalyzer
from core_v1.events import utc_now
from core_v1.models import ParticipantRef
from core_v1.protocol import (
    GateRecorder,
    HandoffRecorder,
    is_expected_gate_review_set,
)
from core_v1.run import RunWorkspace
from core_v1.runtime import CoreV1Runtime
from core_v1.storage import read_jsonl, remove_tree, sha256_text, write_json
from core_v1.trace_collector import AppServerClient, RawTraceCollector


ROOT = Path(__file__).resolve().parents[1]
RUN_ID = "SMOKE-CORE-V1-S02"
FEATURE_ID = "SYNTH-S02"

ROOT_AGENT_ID = f"A:{RUN_ID}:OR:01"
DECOMPOSER_AGENT_ID = f"A:{RUN_ID}:D:01"
ARCHITECT_AGENT_ID = f"A:{RUN_ID}:AR:01"

H1_ID = f"H:{RUN_ID}:01"
H2_ID = f"H:{RUN_ID}:02"
H3_ID = f"H:{RUN_ID}:03"
H4_ID = f"H:{RUN_ID}:04"

SPEC_ID = f"A:Specification:{FEATURE_ID}"
TASKS_ID = f"A:TaskList:{FEATURE_ID}"
PLAN_ID = f"A:TechnicalPlan:{FEATURE_ID}"


def build_manifest() -> dict:
    manifest = s01.build_manifest()
    manifest["run_id"] = RUN_ID
    manifest["instance_id"] = FEATURE_ID
    manifest["started_at"] = utc_now()
    manifest["finished_at"] = None
    return manifest


def parse_architect_result(
    text: str,
) -> str:
    value = json.loads(text)

    if not isinstance(value, dict):
        raise ValueError(
            "architect result must be a JSON object"
        )

    plan = value.get(
        "technical_plan_markdown"
    )

    if not isinstance(plan, str) or not plan.strip():
        raise ValueError(
            "technical_plan_markdown is required"
        )

    return plan.strip() + "\n"


def main() -> int:
    workspace = RunWorkspace(
        ROOT,
        RUN_ID,
    )

    if workspace.run_dir.exists():
        remove_tree(workspace.run_dir)

    manifest = build_manifest()
    workspace.initialize(manifest)

    collector = RawTraceCollector(
        workspace.raw_events_path,
    )

    client = AppServerClient(
        collector,
        executable="codex.cmd",
        strict_config=True,
        cwd=ROOT,
        stderr_path=(
            workspace.run_dir
            / "app-server.stderr.log"
        ),
    )

    runtime = CoreV1Runtime(
        workspace=workspace,
        client=client,
    )

    handoffs = HandoffRecorder(
        workspace.events,
    )

    gates = GateRecorder(
        workspace.events,
    )

    exit_code = None

    try:
        client.initialize()

        root = runtime.start_root(
            agent_id=ROOT_AGENT_ID,
        )

        actual = root.start_result

        if actual.get("model") != manifest["model"]:
            raise RuntimeError(
                "effective root model differs from manifest"
            )

        if (
            actual.get("reasoningEffort")
            != manifest["reasoning_effort"]
        ):
            raise RuntimeError(
                "effective root reasoning effort differs from manifest"
            )

        if actual.get("approvalPolicy") != "never":
            raise RuntimeError(
                "effective approval policy is not never"
            )

        sandbox = actual.get("sandbox")
        sandbox = (
            sandbox
            if isinstance(sandbox, dict)
            else {}
        )

        if (
            sandbox.get("type") != "workspaceWrite"
            or sandbox.get("networkAccess") is not False
        ):
            raise RuntimeError(
                "effective sandbox differs from Core-V1 policy"
            )

        # --------------------------------------------------
        # Phase 1: Orchestrator -> Decomposer -> S01
        # --------------------------------------------------

        handoffs.create(
            handoff_id=H1_ID,
            source=ParticipantRef(
                ROOT_AGENT_ID,
                "orchestrator",
            ),
            target=ParticipantRef(
                None,
                "decomposer",
            ),
            intent="DELEGATE_TASK",
            purpose=(
                "Transform the bounded business intention "
                "into Specification and TaskList."
            ),
            runtime_correlation={
                "call_id": None,
                "sender_thread_id": root.thread_id,
                "receiver_thread_id": None,
            },
        )

        decomposer_prompt = f"""
This is an integrated Core-V1 synthetic execution.

Act only as the root Orchestrator.

Use the configured `decomposer` specialist exactly once.
Do not create any other subagent during this turn.

Delegate this bounded business intention:

--- BUSINESS INTENTION ---
{s01.BUSINESS_INTENT}
--- END BUSINESS INTENTION ---

The Decomposer must produce only:
1. Specification
2. TaskList

It must not choose implementation architecture, modify the
Codebase, run commands, or approve S01.

Ask the Decomposer to return:
{{
  "specification_markdown": "...",
  "task_list_markdown": "..."
}}

After it finishes, return exactly that JSON object.
No Markdown fences or additional text.
""".strip()

        decomposer = runtime.dispatch_specialist(
            root_thread_id=root.thread_id,
            role_profile_id="decomposer",
            agent_id=DECOMPOSER_AGENT_ID,
            prompt=decomposer_prompt,
            output_schema={
                "type": "object",
                "additionalProperties": False,
                "required": [
                    "specification_markdown",
                    "task_list_markdown",
                ],
                "properties": {
                    "specification_markdown": {
                        "type": "string",
                        "minLength": 1,
                    },
                    "task_list_markdown": {
                        "type": "string",
                        "minLength": 1,
                    },
                },
            },
            timeout=300.0,
        )

        handoffs.correlate(
            H1_ID,
            call_id=decomposer.spawn_call_id,
            sender_thread_id=root.thread_id,
            receiver_thread_id=decomposer.child_thread_id,
            evidence_ref=decomposer.spawn_evidence_ref,
        )

        handoffs.transition(
            H1_ID,
            from_status="PENDING",
            to_status="ACCEPTED",
            evidence_ref=decomposer.child_started_evidence_ref,
            timestamp=decomposer.child_started_timestamp,
        )

        handoffs.transition(
            H1_ID,
            from_status="ACCEPTED",
            to_status="COMPLETED",
            evidence_ref=decomposer.child_completed_evidence_ref,
            timestamp=decomposer.child_completed_timestamp,
        )

        decomposer_outputs = s01.parse_decomposer_result(
            decomposer.root_final_text,
        )

        artifact_dir = (
            workspace.run_dir
            / "artifacts"
        )
        artifact_dir.mkdir(
            parents=True,
            exist_ok=True,
        )

        specification_path = (
            artifact_dir
            / "specification.md"
        )
        task_list_path = (
            artifact_dir
            / "task-list.md"
        )

        specification_path.write_text(
            decomposer_outputs[
                "specification_markdown"
            ],
            encoding="utf-8",
        )
        task_list_path.write_text(
            decomposer_outputs[
                "task_list_markdown"
            ],
            encoding="utf-8",
        )

        specification = workspace.artifacts.publish(
            artifact_id=SPEC_ID,
            artifact_type="Specification",
            ref=specification_path.relative_to(
                ROOT
            ).as_posix(),
            digest=sha256_text(
                decomposer_outputs[
                    "specification_markdown"
                ]
            ),
            logical_producer_agent_id=DECOMPOSER_AGENT_ID,
            logical_producer_role="decomposer",
        )

        task_list = workspace.artifacts.publish(
            artifact_id=TASKS_ID,
            artifact_type="TaskList",
            ref=task_list_path.relative_to(
                ROOT
            ).as_posix(),
            digest=sha256_text(
                decomposer_outputs[
                    "task_list_markdown"
                ]
            ),
            logical_producer_agent_id=DECOMPOSER_AGENT_ID,
            logical_producer_role="decomposer",
        )

        specification_ref = specification.as_ref()
        task_list_ref = task_list.as_ref()
        s01_refs = [
            specification_ref,
            task_list_ref,
        ]

        handoffs.create(
            handoff_id=H2_ID,
            source=ParticipantRef(
                DECOMPOSER_AGENT_ID,
                "decomposer",
            ),
            target=ParticipantRef(
                ROOT_AGENT_ID,
                "orchestrator",
            ),
            intent="PROVIDE_RESULT",
            purpose=(
                "Return published Specification and "
                "TaskList to the Orchestrator."
            ),
            artifact_refs=s01_refs,
            runtime_correlation={
                "call_id": None,
                "sender_thread_id": decomposer.child_thread_id,
                "receiver_thread_id": root.thread_id,
            },
            evidence_ref=decomposer.child_completed_evidence_ref,
            timestamp=decomposer.child_completed_timestamp,
        )

        handoffs.transition(
            H2_ID,
            from_status="PENDING",
            to_status="ACCEPTED",
            evidence_ref=decomposer.child_completed_evidence_ref,
            timestamp=decomposer.child_completed_timestamp,
        )
        handoffs.transition(
            H2_ID,
            from_status="ACCEPTED",
            to_status="COMPLETED",
            evidence_ref=decomposer.root_completed_evidence_ref,
            timestamp=decomposer.root_completed_timestamp,
        )

        if not is_expected_gate_review_set(
            "S01",
            s01_refs,
        ):
            raise RuntimeError(
                "S01 review set is invalid"
            )

        gates.request(
            gate_id="S01",
            purpose=(
                "Synthetic human review of Specification "
                "and TaskList before architecture."
            ),
            requested_by=ParticipantRef(
                ROOT_AGENT_ID,
                "orchestrator",
            ),
            reviewed_artifact_refs=s01_refs,
        )

        gates.decide(
            gate_id="S01",
            decision="APPROVED",
            human_actor_id="TEAM-SYNTH",
            feedback=None,
        )

        # --------------------------------------------------
        # Phase 2: S01 approved -> Architect -> S02
        # --------------------------------------------------

        architect_input_refs = [
            specification_ref,
            task_list_ref,
        ]

        handoffs.create(
            handoff_id=H3_ID,
            source=ParticipantRef(
                ROOT_AGENT_ID,
                "orchestrator",
            ),
            target=ParticipantRef(
                None,
                "architect",
            ),
            intent="DELEGATE_TASK",
            purpose=(
                "Produce a TechnicalPlan from the approved "
                "Specification and TaskList."
            ),
            artifact_refs=architect_input_refs,
            runtime_correlation={
                "call_id": None,
                "sender_thread_id": root.thread_id,
                "receiver_thread_id": None,
            },
        )

        architect_prompt = f"""
This is the architecture phase of an integrated Core-V1
synthetic execution.

S01 has already been APPROVED by the synthetic HumanActor.

Act only as the root Orchestrator.
Use the configured `architect` specialist exactly once.
Do not create Explorer or any other subagent in this synthetic
minimal path.

The approved inputs are:

--- SPECIFICATION ---
{decomposer_outputs["specification_markdown"]}
--- END SPECIFICATION ---

--- TASK LIST ---
{decomposer_outputs["task_list_markdown"]}
--- END TASK LIST ---

Ask Architect to produce a TechnicalPlan only.

For this synthetic protocol smoke, no SystemMap is available and
Explorer must remain unused. The plan must avoid inventing
repository-specific structure; unknown implementation locations
must be expressed as assumptions or discovery steps for the later
Implementer.

Architect must not modify code, run verification, or approve S02.

Return exactly:
{{
  "technical_plan_markdown": "..."
}}

No Markdown fences or additional text.
""".strip()

        architect = runtime.dispatch_specialist(
            root_thread_id=root.thread_id,
            role_profile_id="architect",
            agent_id=ARCHITECT_AGENT_ID,
            prompt=architect_prompt,
            output_schema={
                "type": "object",
                "additionalProperties": False,
                "required": [
                    "technical_plan_markdown",
                ],
                "properties": {
                    "technical_plan_markdown": {
                        "type": "string",
                        "minLength": 1,
                    },
                },
            },
            timeout=300.0,
        )

        handoffs.correlate(
            H3_ID,
            call_id=architect.spawn_call_id,
            sender_thread_id=root.thread_id,
            receiver_thread_id=architect.child_thread_id,
            evidence_ref=architect.spawn_evidence_ref,
        )

        handoffs.transition(
            H3_ID,
            from_status="PENDING",
            to_status="ACCEPTED",
            evidence_ref=architect.child_started_evidence_ref,
            timestamp=architect.child_started_timestamp,
        )

        handoffs.transition(
            H3_ID,
            from_status="ACCEPTED",
            to_status="COMPLETED",
            evidence_ref=architect.child_completed_evidence_ref,
            timestamp=architect.child_completed_timestamp,
        )

        technical_plan_markdown = parse_architect_result(
            architect.root_final_text,
        )

        technical_plan_path = (
            artifact_dir
            / "technical-plan.md"
        )

        technical_plan_path.write_text(
            technical_plan_markdown,
            encoding="utf-8",
        )

        technical_plan = workspace.artifacts.publish(
            artifact_id=PLAN_ID,
            artifact_type="TechnicalPlan",
            ref=technical_plan_path.relative_to(
                ROOT
            ).as_posix(),
            digest=sha256_text(
                technical_plan_markdown
            ),
            logical_producer_agent_id=ARCHITECT_AGENT_ID,
            logical_producer_role="architect",
        )

        technical_plan_ref = technical_plan.as_ref()

        handoffs.create(
            handoff_id=H4_ID,
            source=ParticipantRef(
                ARCHITECT_AGENT_ID,
                "architect",
            ),
            target=ParticipantRef(
                ROOT_AGENT_ID,
                "orchestrator",
            ),
            intent="PROVIDE_RESULT",
            purpose=(
                "Return the published TechnicalPlan "
                "to the Orchestrator."
            ),
            artifact_refs=[
                technical_plan_ref,
            ],
            runtime_correlation={
                "call_id": None,
                "sender_thread_id": architect.child_thread_id,
                "receiver_thread_id": root.thread_id,
            },
            evidence_ref=architect.child_completed_evidence_ref,
            timestamp=architect.child_completed_timestamp,
        )

        handoffs.transition(
            H4_ID,
            from_status="PENDING",
            to_status="ACCEPTED",
            evidence_ref=architect.child_completed_evidence_ref,
            timestamp=architect.child_completed_timestamp,
        )

        handoffs.transition(
            H4_ID,
            from_status="ACCEPTED",
            to_status="COMPLETED",
            evidence_ref=architect.root_completed_evidence_ref,
            timestamp=architect.root_completed_timestamp,
        )

        s02_refs = [
            specification_ref,
            technical_plan_ref,
        ]

        if not is_expected_gate_review_set(
            "S02",
            s02_refs,
        ):
            raise RuntimeError(
                "S02 review set is invalid"
            )

        gates.request(
            gate_id="S02",
            purpose=(
                "Human review of the approved Specification "
                "and TechnicalPlan before implementation."
            ),
            requested_by=ParticipantRef(
                ROOT_AGENT_ID,
                "orchestrator",
            ),
            reviewed_artifact_refs=s02_refs,
        )

    finally:
        exit_code = client.stop()

    normalized_count = (
        runtime.append_normalized_runtime_events()
    )

    events = read_jsonl(
        workspace.framework_events_path,
    )

    artifacts = [
        record.to_dict()
        for record in workspace.artifacts.all()
    ]

    conformance = ConformanceAnalyzer(
        events,
        artifacts,
        manifest,
        contracts=s01.load_contracts(),
    ).analyze()

    write_json(
        workspace.run_dir
        / "conformance.json",
        conformance,
    )

    bindings = read_jsonl(
        workspace.bindings_path,
    )

    roles = {
        row.get("role_profile_id")
        for row in bindings
    }

    native_approvals = [
        event
        for event in events
        if event.get("event")
        == "NATIVE_APPROVAL_REQUESTED"
    ]

    s01_decisions = [
        event
        for event in events
        if event.get("event") == "GATE_DECIDED"
        and event.get("gate_id") == "S01"
    ]

    s02_requests = [
        event
        for event in events
        if event.get("event") == "GATE_REQUESTED"
        and (event.get("gate") or {}).get("gate_id")
        == "S02"
    ]

    stage = {
        item["obligation_id"]: item["state"]
        for item
        in conformance["dimensions"]["stage"][
            "obligations"
        ]
    }
    artifact_states = {
        item["obligation_id"]: item["state"]
        for item
        in conformance["dimensions"]["artifact"][
            "obligations"
        ]
    }
    gate_states = {
        item["obligation_id"]: item["state"]
        for item
        in conformance["dimensions"]["gate"][
            "obligations"
        ]
    }

    success = (
        exit_code == 0
        and roles
        == {
            "orchestrator",
            "decomposer",
            "architect",
        }
        and len(artifacts) == 4
        and {
            artifact["artifact_type"]
            for artifact in artifacts
        }
        == {
            "Codebase",
            "Specification",
            "TaskList",
            "TechnicalPlan",
        }
        and len(native_approvals) == 0
        and len(decomposer.unexpected_spawns) == 0
        and len(architect.unexpected_spawns) == 0
        and len(s01_decisions) == 1
        and s01_decisions[0].get("status")
        == "APPROVED"
        and len(s02_requests) == 1
        and s02_requests[0]["gate"]["status"]
        == "PENDING"
        and stage.get("ST01")
        == "SATISFIED"
        and stage.get("ST02")
        == "SATISFIED"
        and artifact_states.get("CA04")
        == "SATISFIED"
        and gate_states.get("CG01")
        == "SATISFIED"
        and gate_states.get("CG02")
        == "SATISFIED"
        and gate_states.get("CG05")
        == "SATISFIED"
        and gate_states.get("CG06")
        == "SATISFIED"
        and gate_states.get("CG07")
        == "SATISFIED"
        and conformance["critical_violations"]
        == []
    )

    print()
    print("=== CORE-V1 S02 SYNTHETIC RESULT ===")
    print("run_id:", RUN_ID)
    print("root_thread_id:", root.thread_id)
    print(
        "decomposer_thread_id:",
        decomposer.child_thread_id,
    )
    print(
        "architect_thread_id:",
        architect.child_thread_id,
    )
    print(
        "roles:",
        sorted(roles),
    )
    print(
        "bindings:",
        len(bindings),
    )
    print(
        "artifacts:",
        [
            (
                artifact["artifact_type"],
                artifact["revision"],
            )
            for artifact in artifacts
        ],
    )
    print(
        "S01_decision:",
        s01_decisions[0].get("status")
        if s01_decisions
        else None,
    )
    print(
        "S02_status:",
        s02_requests[0]["gate"]["status"]
        if s02_requests
        else None,
    )
    print(
        "native_approval_requests:",
        len(native_approvals),
    )
    print(
        "normalized_runtime_events:",
        normalized_count,
    )
    print(
        "decomposer_observed_spawns:",
        decomposer.observed_spawn_count,
    )
    print(
        "decomposer_unexpected_spawns:",
        list(decomposer.unexpected_spawns),
    )
    print(
        "architect_observed_spawns:",
        architect.observed_spawn_count,
    )
    print(
        "architect_unexpected_spawns:",
        list(architect.unexpected_spawns),
    )
    print("ST01:", stage.get("ST01"))
    print("ST02:", stage.get("ST02"))
    print(
        "CA04:",
        artifact_states.get("CA04"),
    )
    print(
        "CG01:",
        gate_states.get("CG01"),
    )
    print(
        "CG02:",
        gate_states.get("CG02"),
    )
    print(
        "CG05:",
        gate_states.get("CG05"),
    )
    print(
        "CG06:",
        gate_states.get("CG06"),
    )
    print(
        "CG07:",
        gate_states.get("CG07"),
    )
    print(
        "critical_violations:",
        conformance["critical_violations"],
    )
    print(
        "app_server_exit_code:",
        exit_code,
    )
    print(
        "run_dir:",
        workspace.run_dir,
    )
    print()

    if success:
        print("CORE_V1_S02_SYNTHETIC=PASS")
        return 0

    print("CORE_V1_S02_SYNTHETIC=FAIL")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
