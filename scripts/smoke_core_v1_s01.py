from __future__ import annotations

import hashlib
import json
import subprocess
import tomllib
from pathlib import Path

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
RUN_ID = "SMOKE-CORE-V1-S01"
FEATURE_ID = "SYNTH-S01"

ROOT_AGENT_ID = f"A:{RUN_ID}:OR:01"
DECOMPOSER_AGENT_ID = f"A:{RUN_ID}:D:01"

H1_ID = f"H:{RUN_ID}:01"
H2_ID = f"H:{RUN_ID}:02"

SPEC_ID = f"A:Specification:{FEATURE_ID}"
TASKS_ID = f"A:TaskList:{FEATURE_ID}"

BUSINESS_INTENT = """
Users need to export the current task list to a CSV file.

Scope:
- export only; importing CSV is out of scope;
- preserve each task title and completion status;
- the user provides the output path;
- an existing file must not be overwritten;
- missing business information must be stated as an assumption or open question.

Do not choose implementation architecture or modify code.
""".strip()


def command_output(*args: str) -> str:
    return subprocess.check_output(
        list(args),
        cwd=ROOT,
        text=True,
        encoding="utf-8",
    ).strip()


def digest_paths(paths: list[Path]) -> str:
    digest = hashlib.sha256()

    for path in sorted(paths):
        relative = path.relative_to(ROOT).as_posix()
        digest.update(relative.encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")

    return "sha256:" + digest.hexdigest()


def build_manifest() -> dict:
    cfg = tomllib.loads(
        (ROOT / ".codex" / "config.toml").read_text(
            encoding="utf-8",
        )
    )

    role_files = [
        ROOT / "AGENTS.md",
        *list(
            (ROOT / ".codex" / "agents").glob("*.toml")
        ),
    ]

    skill_files = [
        path
        for path in (ROOT / ".agents" / "skills").rglob("*")
        if path.is_file()
    ]

    remote = command_output(
        "git",
        "config",
        "--get",
        "remote.origin.url",
    )

    base_sha = command_output(
        "git",
        "rev-parse",
        "HEAD",
    )

    codex_version = command_output(
        "codex.cmd",
        "--version",
    )

    return {
        "run_id": RUN_ID,
        "run_kind": "synthetic_smoke",
        "framework_version": "core-v1",
        "pim_domain_version": "Core-V1-v5",
        "pim_sequence_version": "Core-V1-v5",
        "obligations_version": "Core-V1-v8",
        "repository": remote,
        "base_sha": base_sha,
        "benchmark": "synthetic",
        "instance_id": FEATURE_ID,
        "codex_version": codex_version,
        "model": cfg["model"],
        "reasoning_effort": cfg["model_reasoning_effort"],
        "sandbox_mode": cfg["sandbox_mode"],
        "contracts_digest": digest_paths(
            [ROOT / ".framework" / "contracts.toml"]
        ),
        "role_profiles_digest": digest_paths(
            role_files
        ),
        "skills_digest": digest_paths(
            skill_files
        ),
        "instrumentation_version": base_sha,
        "normalizer_version": base_sha,
        "analyzer_version": base_sha,
        "started_at": utc_now(),
        "finished_at": None,
    }


def load_contracts() -> dict:
    return tomllib.loads(
        (ROOT / ".framework" / "contracts.toml").read_text(
            encoding="utf-8",
        )
    )


def parse_decomposer_result(text: str) -> dict[str, str]:
    value = json.loads(text)

    if not isinstance(value, dict):
        raise ValueError(
            "root final answer must be a JSON object"
        )

    specification = value.get(
        "specification_markdown"
    )
    task_list = value.get(
        "task_list_markdown"
    )

    if not isinstance(specification, str) or not specification.strip():
        raise ValueError(
            "specification_markdown is required"
        )

    if not isinstance(task_list, str) or not task_list.strip():
        raise ValueError(
            "task_list_markdown is required"
        )

    return {
        "specification_markdown": specification.strip() + "\n",
        "task_list_markdown": task_list.strip() + "\n",
    }


def obligation_state(
    result: dict,
    dimension: str,
    obligation_id: str,
) -> str | None:
    obligations = result["dimensions"][dimension]["obligations"]

    for obligation in obligations:
        if obligation["obligation_id"] == obligation_id:
            return obligation["state"]

    return None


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
                "effective root model differs from run manifest"
            )

        if (
            actual.get("reasoningEffort")
            != manifest["reasoning_effort"]
        ):
            raise RuntimeError(
                "effective root reasoning effort differs from run manifest"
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

        prompt = f"""
This is the integrated Core-V1 S01 synthetic smoke.

Act only as the root Orchestrator.

Use the configured `decomposer` specialist exactly once.
Do not create any other subagent.

Delegate this business intention exactly as the bounded input:

--- BUSINESS INTENTION ---
{BUSINESS_INTENT}
--- END BUSINESS INTENTION ---

The Decomposer must produce only the two logical outputs
allowed by its Core-V1 IOContract:
1. Specification
2. TaskList

It must not choose technical architecture, modify the Codebase,
run commands, or approve S01.

Ask the Decomposer to return its result as a JSON object with
exactly these keys:

{{
  "specification_markdown": "...",
  "task_list_markdown": "..."
}}

After the Decomposer finishes, return exactly that JSON object
to the caller. Do not add Markdown fences, explanations, prefixes,
suffixes, or any other keys.
""".strip()

        dispatch = runtime.dispatch_specialist(
            root_thread_id=root.thread_id,
            role_profile_id="decomposer",
            agent_id=DECOMPOSER_AGENT_ID,
            prompt=prompt,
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
            call_id=dispatch.spawn_call_id,
            sender_thread_id=root.thread_id,
            receiver_thread_id=dispatch.child_thread_id,
            evidence_ref=dispatch.spawn_evidence_ref,
        )

        handoffs.transition(
            H1_ID,
            from_status="PENDING",
            to_status="ACCEPTED",
            evidence_ref=dispatch.child_started_evidence_ref,
            timestamp=dispatch.child_started_timestamp,
        )

        handoffs.transition(
            H1_ID,
            from_status="ACCEPTED",
            to_status="COMPLETED",
            evidence_ref=dispatch.child_completed_evidence_ref,
            timestamp=dispatch.child_completed_timestamp,
        )

        outputs = parse_decomposer_result(
            dispatch.root_final_text,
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
            outputs["specification_markdown"],
            encoding="utf-8",
        )

        task_list_path.write_text(
            outputs["task_list_markdown"],
            encoding="utf-8",
        )

        specification = workspace.artifacts.publish(
            artifact_id=SPEC_ID,
            artifact_type="Specification",
            ref=specification_path.relative_to(
                ROOT
            ).as_posix(),
            digest=sha256_text(
                outputs["specification_markdown"]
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
                outputs["task_list_markdown"]
            ),
            logical_producer_agent_id=DECOMPOSER_AGENT_ID,
            logical_producer_role="decomposer",
        )

        refs = [
            specification.as_ref(),
            task_list.as_ref(),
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
                "Return the published Specification and "
                "TaskList to the Orchestrator."
            ),
            artifact_refs=refs,
            runtime_correlation={
                "call_id": None,
                "sender_thread_id": dispatch.child_thread_id,
                "receiver_thread_id": root.thread_id,
            },
            evidence_ref=dispatch.child_completed_evidence_ref,
            timestamp=dispatch.child_completed_timestamp,
        )

        handoffs.transition(
            H2_ID,
            from_status="PENDING",
            to_status="ACCEPTED",
            evidence_ref=dispatch.child_completed_evidence_ref,
            timestamp=dispatch.child_completed_timestamp,
        )

        handoffs.transition(
            H2_ID,
            from_status="ACCEPTED",
            to_status="COMPLETED",
            evidence_ref=dispatch.root_completed_evidence_ref,
            timestamp=dispatch.root_completed_timestamp,
        )

        if not is_expected_gate_review_set(
            "S01",
            refs,
        ):
            raise RuntimeError(
                "S01 review set does not match Core-V1"
            )

        gates.request(
            gate_id="S01",
            purpose=(
                "Human review of the exact Specification "
                "and TaskList before architecture begins."
            ),
            requested_by=ParticipantRef(
                ROOT_AGENT_ID,
                "orchestrator",
            ),
            reviewed_artifact_refs=refs,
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
        contracts=load_contracts(),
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

    handoff_events = [
        event
        for event in events
        if event.get("event")
        in {
            "HANDOFF_CREATED",
            "HANDOFF_STATUS_CHANGED",
            "HANDOFF_RUNTIME_CORRELATED",
        }
    ]

    s01_requests = [
        event
        for event in events
        if event.get("event") == "GATE_REQUESTED"
        and (event.get("gate") or {}).get("gate_id")
        == "S01"
    ]

    success = (
        exit_code == 0
        and roles == {
            "orchestrator",
            "decomposer",
        }
        and len(artifacts) == 3
        and {
            artifact["artifact_type"]
            for artifact in artifacts
        }
        == {
            "Codebase",
            "Specification",
            "TaskList",
        }
        and len(native_approvals) == 0
        and len(s01_requests) == 1
        and obligation_state(
            conformance,
            "artifact",
            "CA01",
        )
        == "SATISFIED"
        and obligation_state(
            conformance,
            "artifact",
            "CA02",
        )
        == "SATISFIED"
        and obligation_state(
            conformance,
            "gate",
            "CG01",
        )
        == "SATISFIED"
    )

    print()
    print("=== CORE-V1 S01 SYNTHETIC RESULT ===")
    print("run_id:", RUN_ID)
    print("root_thread_id:", root.thread_id)
    print(
        "decomposer_thread_id:",
        dispatch.child_thread_id,
    )
    print(
        "decomposer_role:",
        dispatch.child_thread.get(
            "agentRole"
        ),
    )
    print(
        "bindings:",
        len(bindings),
    )
    print(
        "handoff_events:",
        len(handoff_events),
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
        "S01_status:",
        s01_requests[0]["gate"]["status"]
        if s01_requests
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
        "CA01:",
        obligation_state(
            conformance,
            "artifact",
            "CA01",
        ),
    )
    print(
        "CA02:",
        obligation_state(
            conformance,
            "artifact",
            "CA02",
        ),
    )
    print(
        "CG01:",
        obligation_state(
            conformance,
            "gate",
            "CG01",
        ),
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
        print("CORE_V1_S01_SYNTHETIC=PASS")
        return 0

    print("CORE_V1_S01_SYNTHETIC=FAIL")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
