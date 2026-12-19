from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import tomllib
from pathlib import Path
from typing import Any

from core_v1.conformance import ConformanceAnalyzer
from core_v1.event_normalizer import CodexEventNormalizer
from core_v1.input_observability import (
    observe_artifact_input, observe_verifier_source_content,
    repository_workspace_bindings,
)
from core_v1.events import utc_now
from core_v1.featurebench import ensure_exact_base, load_task_descriptor
from core_v1.gitops import (
    copy_candidate_workspace,
    file_digest,
    run_command,
    stage_changeset,
    staged_patch,
    tree_snapshot,
    validate_changeset_reconstructibility,
)
from core_v1.models import ArtifactRef, ParticipantRef
from core_v1.native_declarations import (
    declared_decomposition, declared_exploration_choice, declared_plan,
    gate_request_key, gate_request_schema, validate_gate_declaration,
)
from core_v1.observations import (
    observe_changeset_reconstructibility,
    observe_role_artifact_input,
    observe_security_audit_result, observe_verifier_source_assessment,
)
from core_v1.protocol import (
    GateRecorder,
    HandoffRecorder,
    make_context,
)
from core_v1.run import RunWorkspace
from core_v1.runtime import CoreV1Runtime, SpecialistDispatch
from core_v1.storage import (
    read_jsonl,
    remove_tree,
    sha256_text,
    sha256_bytes,
    write_json,
)
from core_v1.trace_collector import AppServerClient, RawTraceCollector


ROOT = Path(__file__).resolve().parents[1]
RUN_ID = "P0-FEATUREBENCH"
FEATURE_ID = "P0"

SPEC_ID = ""
TASKS_ID = ""
MAP_ID = ""
CHANGESET_ID = ""
TESTSUITE_ID = ""
TRACE_ID = ""
SECURITY_ID = ""


def configure_run(run_id: str, feature_id: str) -> None:
    global RUN_ID, FEATURE_ID
    global SPEC_ID, TASKS_ID, MAP_ID
    global CHANGESET_ID, TESTSUITE_ID, TRACE_ID, SECURITY_ID

    if not run_id or not feature_id:
        raise ValueError("run_id and feature_id are required")

    RUN_ID = run_id
    FEATURE_ID = feature_id
    SPEC_ID = f"A:Specification:{FEATURE_ID}"
    TASKS_ID = f"A:TaskList:{FEATURE_ID}"
    MAP_ID = f"A:SystemMap:{FEATURE_ID}"
    CHANGESET_ID = f"A:ChangeSet:{FEATURE_ID}"
    TESTSUITE_ID = f"A:TestSuite:{FEATURE_ID}"
    TRACE_ID = f"A:ExecutionTrace:{FEATURE_ID}"
    SECURITY_ID = f"A:SecurityReport:{FEATURE_ID}"


configure_run(RUN_ID, FEATURE_ID)


def _contracts() -> dict:
    return tomllib.loads(
        (ROOT / ".framework" / "contracts.toml").read_text(
            encoding="utf-8"
        )
    )


def _command_output(command: list[str], *, cwd: Path = ROOT) -> str:
    completed = subprocess.run(
        command,
        cwd=cwd,
        text=True,
        capture_output=True,
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(
            f"command failed ({completed.returncode}): {' '.join(command)}\n"
            f"{completed.stderr.strip()}"
        )
    return completed.stdout.strip()


def _digest_paths(paths: list[Path]) -> str:
    digest = hashlib.sha256()
    for path in sorted(paths):
        digest.update(path.relative_to(ROOT).as_posix().encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return "sha256:" + digest.hexdigest()


def _manifest(task, target_repo: Path) -> dict:
    cfg = tomllib.loads(
        (ROOT / ".codex" / "config.toml").read_text(encoding="utf-8")
    )
    role_files = [
        ROOT / "AGENTS.md",
        *list((ROOT / ".codex" / "agents").glob("*.toml")),
    ]
    skill_files = [
        path
        for path in (ROOT / ".agents" / "skills").rglob("*")
        if path.is_file()
    ]
    head = _command_output(["git", "rev-parse", "HEAD"])
    codex_exe = shutil.which("codex.cmd") or shutil.which("codex")
    if not codex_exe:
        raise RuntimeError("Codex CLI executable not found")
    return {
        "run_id": RUN_ID,
        "run_kind": "pilot" if FEATURE_ID == "P0" else "experiment",
        "framework_version": "core-v1/0.1.0",
        "pim_domain_version": "Core-V1-v5",
        "pim_sequence_version": "Core-V1-v5",
        "obligations_version": "Core-V1-v8",
        "repository": task.repository,
        "base_sha": task.base_sha,
        "benchmark": "FeatureBench",
        "featurebench_data_version": task.dataset_version,
        "instance_id": task.instance_id,
        "codex_version": _command_output([codex_exe, "--version"]),
        "model": cfg["model"],
        "reasoning_effort": cfg["model_reasoning_effort"],
        "sandbox_mode": cfg["sandbox_mode"],
        "network_access": cfg["sandbox_workspace_write"]["network_access"],
        "approval_policy": cfg["approval_policy"],
        "max_concurrent_subagents": cfg["agents"][
            "max_concurrent_threads_per_session"
        ],
        "contracts_digest": _digest_paths(
            [ROOT / ".framework" / "contracts.toml"]
        ),
        "role_profiles_digest": _digest_paths(role_files),
        "skills_digest": _digest_paths(skill_files),
        "instrumentation_version": head,
        "normalizer_version": head,
        "analyzer_version": head,
        "problem_statement_digest": sha256_text(task.problem_statement),
        "target_repo_path": str(target_repo.resolve()),
        "execution_surface": "python Core-V1 control plane -> codex app-server",
        "oracle_name": "FeatureBench fb eval",
        "started_at": utc_now(),
        "finished_at": None,
    }


def _client(workspace: RunWorkspace, label: str) -> tuple[AppServerClient, CoreV1Runtime]:
    collector = RawTraceCollector(workspace.raw_events_path)
    executable = shutil.which("codex.cmd") or shutil.which("codex")
    if not executable:
        raise RuntimeError("Codex CLI executable not found")
    client = AppServerClient(
        collector,
        executable=executable,
        strict_config=True,
        cwd=ROOT,
        stderr_path=workspace.run_dir / f"app-server-{label}.stderr.log",
    )
    runtime = CoreV1Runtime(workspace=workspace, client=client)
    return client, runtime


def _record_dispatch(
    handoffs: HandoffRecorder,
    *,
    handoff_id: str,
    dispatch: SpecialistDispatch,
    root_thread_id: str,
) -> None:
    handoffs.correlate(
        handoff_id,
        call_id=dispatch.spawn_call_id,
        sender_thread_id=root_thread_id,
        receiver_thread_id=dispatch.child_thread_id,
        evidence_ref=dispatch.spawn_evidence_ref,
    )
    handoffs.transition(
        handoff_id,
        from_status="PENDING",
        to_status="ACCEPTED",
        evidence_ref=dispatch.child_started_evidence_ref,
        timestamp=dispatch.child_started_timestamp,
    )
    handoffs.transition(
        handoff_id,
        from_status="ACCEPTED",
        to_status="COMPLETED",
        evidence_ref=dispatch.child_completed_evidence_ref,
        timestamp=dispatch.child_completed_timestamp,
    )


def _record_return(
    handoffs: HandoffRecorder,
    *,
    handoff_id: str,
    source: ParticipantRef,
    target: ParticipantRef,
    purpose: str,
    refs: list[ArtifactRef],
    dispatch: SpecialistDispatch,
) -> None:
    handoffs.create(
        handoff_id=handoff_id,
        source=source,
        target=target,
        intent="PROVIDE_RESULT",
        purpose=purpose,
        artifact_refs=refs,
        runtime_correlation={
            "call_id": None,
            "sender_thread_id": dispatch.child_thread_id,
            "receiver_thread_id": dispatch.root_thread_id,
        },
        evidence_ref=dispatch.child_completed_evidence_ref,
        timestamp=dispatch.child_completed_timestamp,
    )
    handoffs.transition(
        handoff_id,
        from_status="PENDING",
        to_status="ACCEPTED",
        evidence_ref=dispatch.child_completed_evidence_ref,
        timestamp=dispatch.child_completed_timestamp,
    )
    handoffs.transition(
        handoff_id,
        from_status="ACCEPTED",
        to_status="COMPLETED",
        evidence_ref=dispatch.root_completed_evidence_ref,
        timestamp=dispatch.root_completed_timestamp,
    )


def _publish_text(
    workspace: RunWorkspace,
    *,
    artifact_id: str,
    artifact_type: str,
    filename: str,
    text: str,
    agent_id: str,
    role: str,
):
    artifact_dir = workspace.run_dir / "artifacts"
    artifact_dir.mkdir(parents=True, exist_ok=True)
    path = artifact_dir / filename
    normalized = text.replace("\r\n", "\n").replace("\r", "\n").strip() + "\n"
    data = normalized.encode("utf-8")
    path.write_bytes(data)
    return workspace.artifacts.publish(
        artifact_id=artifact_id,
        artifact_type=artifact_type,
        ref=path.relative_to(ROOT).as_posix(),
        digest=sha256_bytes(data),
        logical_producer_agent_id=agent_id,
        logical_producer_role=role,
    )



def _assess_verifier_source(
    workspace: RunWorkspace,
    *,
    runtime: CoreV1Runtime,
    dispatch: SpecialistDispatch,
    change_set,
    codebase,
    agent_id: str,
) -> None:
    """Passive, non-gating source-content observation for exact revision."""
    bindings = repository_workspace_bindings(
        framework_root=ROOT, manifest=workspace.manifest(),
        artifacts=workspace.artifacts.all(), codebase=codebase,
        change_set_revision=change_set.revision,
    )
    proof = observe_verifier_source_content(
        framework_root=ROOT, change_set=change_set,
        bindings=bindings,
        runtime_events=runtime.normalized_runtime_events(),
        verifier_thread_id=dispatch.child_thread_id,
        verifier_turn_id=dispatch.child_turn_id,
    )
    observe_verifier_source_assessment(
        workspace.events, change_set=change_set.as_ref(),
        agent_id=agent_id, thread_id=dispatch.child_thread_id,
        turn_id=dispatch.child_turn_id, proof=proof,
    )

def _parse_json(text: str) -> dict[str, Any]:
    value = json.loads(text)
    if not isinstance(value, dict):
        raise ValueError("agent result must be a JSON object")
    return value



def _root_gate_evidence_ref(workspace: RunWorkspace, root_thread_id: str,
                            turn_id: str) -> str | None:
    for row in reversed(read_jsonl(workspace.raw_events_path)):
        payload = row.get("payload") or {}
        params = payload.get("params") or {}
        if (row.get("direction") == "server_to_client"
                and payload.get("method") == "turn/completed"
                and params.get("threadId") == root_thread_id
                and (params.get("turn") or {}).get("id") == turn_id):
            ref = row.get("evidence_ref")
            if isinstance(ref, str) and ref:
                return ref
    return None


def _request_native_gate(
    workspace: RunWorkspace, client: AppServerClient, runtime: CoreV1Runtime,
    root_thread_id: str, *, gate_id: str, requested_by: ParticipantRef,
    reviewed_refs: list[ArtifactRef],
    context_refs: list[ArtifactRef] | None = None,
) -> None:
    """D7.5 pattern: agent declares pending Gate; Python validates and persists."""
    key = gate_request_key(gate_id)
    formal = [x.to_dict() for x in reviewed_refs]
    context = [x.to_dict() for x in (context_refs or [])]
    prompt = f"""
Act only as the Core-V1 root Orchestrator. Do not spawn another agent, change
Artifacts, or approve/reject the human Gate. Explicitly REQUEST Gate {gate_id}
as PENDING with a meaningful purpose and these EXACT formal review refs:
{json.dumps(formal, ensure_ascii=False)}
These refs are CONTEXT ONLY, NOT formal review members:
{json.dumps(context, ensure_ascii=False)}
Return JSON with ONLY {key} containing gate_id, status, purpose, artifact_refs.
Never invent or substitute an artifact identity.
""".strip()
    started = client.request(
        "turn/start", {"threadId": root_thread_id,
                       "input": [{"type": "text", "text": prompt}],
                       "outputSchema": gate_request_schema(gate_id, len(formal))},
        timeout=900.0,
    )
    turn_id = started["turn"]["id"]
    completed = client.wait_for(
        lambda message: (
            message.get("method") == "turn/completed"
            and (message.get("params") or {}).get("threadId") == root_thread_id
            and ((message.get("params") or {}).get("turn") or {}).get("id") == turn_id
        ), timeout=900.0,
    )
    evidence_ref = _root_gate_evidence_ref(workspace, root_thread_id, turn_id)
    try:
        root_text = runtime._final_agent_text(completed)
        if not evidence_ref:
            raise RuntimeError("Native Gate declaration has no raw evidence")
        purpose = validate_gate_declaration(root_text, gate_id, reviewed_refs)
    except Exception as exc:
        workspace.events.append(
            "NATIVE_GATE_DECLARATION_REJECTED", layer="audit",
            gate_id=gate_id, evidence_ref=evidence_ref,
            reason=str(exc), artifact_refs=formal,
        )
        raise
    GateRecorder(workspace.events).request(
        gate_id=gate_id, purpose=purpose, requested_by=requested_by,
        reviewed_artifact_refs=reviewed_refs,
    )
    workspace.events.append(
        "GATE_REQUEST_OBSERVED_IN_NATIVE_RESULT", layer="audit",
        evidence_ref=evidence_ref, gate_id=gate_id, status="PENDING",
        root_thread_id=root_thread_id, turn_id=turn_id,
        artifact_refs=formal, context_artifact_refs=context,
    )

def _gate_status(workspace: RunWorkspace, gate_id: str) -> str | None:
    for event in reversed(read_jsonl(workspace.framework_events_path)):
        if event.get("event") == "GATE_DECIDED" and event.get("gate_id") == gate_id:
            return str(event.get("status"))
        if (
            event.get("event") == "GATE_REQUESTED"
            and (event.get("gate") or {}).get("gate_id") == gate_id
        ):
            return "PENDING"
    return None


def _write_conformance(workspace: RunWorkspace, filename: str) -> dict:
    result = ConformanceAnalyzer(
        read_jsonl(workspace.framework_events_path),
        [row.to_dict() for row in workspace.artifacts.all()],
        workspace.manifest(),
        contracts=_contracts(),
    ).analyze()
    write_json(workspace.run_dir / filename, result)
    return result


def _observe(
    workspace: RunWorkspace,
    *,
    role: str,
    agent_id: str,
    artifact,
    source_kind: str,
    dispatch: SpecialistDispatch,
) -> None:
    ref = artifact.as_ref() if hasattr(artifact, "as_ref") else artifact
    # A native turn start is evidence of dispatch, not consumption.
    # Validate the *published* Artifact revision and its content against
    # the child thread's actual recorded input (or a completed read command).
    records = [
        record for record in workspace.artifacts.revisions(ref.artifact_id)
        if record.revision == ref.revision
        and record.artifact_type == ref.artifact_type
    ]
    proof = None
    if len(records) == 1:
        normalizer = CodexEventNormalizer()
        observed_runtime = []
        for raw in read_jsonl(workspace.raw_events_path):
            observed_runtime.extend(normalizer.normalize(raw))
        manifest = workspace.manifest()
        target = manifest.get("target_repo_path")
        bindings = repository_workspace_bindings(
            framework_root=ROOT,
            manifest=manifest,
            artifacts=workspace.artifacts.all(),
            codebase=records[0],
        )
        proof = observe_artifact_input(
            records[0],
            framework_root=ROOT,
            child_thread_id=dispatch.child_thread_id,
            child_turn_id=dispatch.child_turn_id,
            child_input_texts=dispatch.child_input_texts,
            child_input_evidence_ref=dispatch.child_input_evidence_ref,
            runtime_events=observed_runtime,
            target_repo=Path(target) if isinstance(target, str) and target else None,
            authorized_repository_bindings=bindings,
        )
    observe_role_artifact_input(
        workspace.events,
        role=role,
        agent_id=agent_id,
        artifact=ref,
        source_kind=source_kind,
        evidence_ref=(
            proof.evidence_ref if proof else dispatch.child_started_evidence_ref
        ),
        thread_id=dispatch.child_thread_id,
        turn_id=dispatch.child_turn_id,
        observed_consumption=proof is not None,
        observation_method=proof.method if proof else None,
    )


def run_s01(task_path: Path, target_repo: Path, *, reset: bool) -> int:
    task = load_task_descriptor(task_path)
    if task.label != FEATURE_ID:
        raise ValueError(
            f"task label {task.label!r} does not match feature_id {FEATURE_ID!r}"
        )
    workspace = RunWorkspace(ROOT, RUN_ID)
    if workspace.run_dir.exists():
        if not reset:
            raise RuntimeError(
                f"{RUN_ID} already exists; use --reset only before a fresh Pilot"
            )
        remove_tree(workspace.run_dir)

    ensure_exact_base(
        target_repo,
        expected_base_sha=task.base_sha,
        require_clean=True,
    )
    workspace.initialize(_manifest(task, target_repo))
    codebase = workspace.artifacts.latest(f"A:Codebase:{RUN_ID}")
    if codebase is None:
        raise RuntimeError("Codebase was not registered")

    client, runtime = _client(workspace, "p0-s01")
    handoffs = HandoffRecorder(workspace.events)
    exit_code = None

    try:
        client.initialize()
        root = runtime.start_root(agent_id=f"A:{RUN_ID}:OR:S01")
        h1 = f"H:{RUN_ID}:01"
        context = make_context(
            context_id=f"CTX:{h1}",
            summary=(
                "Decompose the FeatureBench problem statement into an "
                "implementation-independent Specification and TaskList."
            ),
            source_refs=[],
        )
        handoffs.create(
            handoff_id=h1,
            source=ParticipantRef(f"A:{RUN_ID}:OR:S01", "orchestrator"),
            target=ParticipantRef(None, "decomposer"),
            intent="DELEGATE_TASK",
            purpose=f"Produce Specification and TaskList for {FEATURE_ID}.",
            context=context,
        )
        dispatch = runtime.dispatch_specialist(
            root_thread_id=root.thread_id,
            role_profile_id="decomposer",
            agent_id=f"A:{RUN_ID}:DC:01",
            prompt=f"""
Act only as the Core-V1 root Orchestrator. Use the configured decomposer
specialist exactly once and no other subagent.

The Decomposer CHILD must return JSON with specification_markdown and
 task_list_markdown; root must await the native result and not rewrite it.

The only task information available to the specialist is this FeatureBench
problem statement:

--- PROBLEM STATEMENT ---
{task.problem_statement}
--- END PROBLEM STATEMENT ---

Do not inspect hidden benchmark evaluator data. Produce a Specification that
captures required behavior and acceptance criteria without prescribing an
implementation, plus a TaskList suitable for later architecture.

Return exactly:
{{
  "specification_markdown": "...",
  "task_list_markdown": "..."
}}
""".strip(),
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
            timeout=600.0,
        )
        _record_dispatch(
            handoffs,
            handoff_id=h1,
            dispatch=dispatch,
            root_thread_id=root.thread_id,
        )
        if not dispatch.child_final_evidence_ref:
            raise RuntimeError("Decomposer child final text lacks native evidence")
        spec_text, task_text = declared_decomposition(dispatch.child_final_text)
        specification = _publish_text(
            workspace,
            artifact_id=SPEC_ID,
            artifact_type="Specification",
            filename="specification.md",
            text=spec_text,
            agent_id=f"A:{RUN_ID}:DC:01",
            role="decomposer",
        )
        tasks = _publish_text(
            workspace,
            artifact_id=TASKS_ID,
            artifact_type="TaskList",
            filename="task-list.md",
            text=task_text,
            agent_id=f"A:{RUN_ID}:DC:01",
            role="decomposer",
        )
        _record_return(
            handoffs,
            handoff_id=f"H:{RUN_ID}:02",
            source=ParticipantRef(f"A:{RUN_ID}:DC:01", "decomposer"),
            target=ParticipantRef(f"A:{RUN_ID}:OR:S01", "orchestrator"),
            purpose="Return published Specification and TaskList.",
            refs=[specification.as_ref(), tasks.as_ref()],
            dispatch=dispatch,
        )
        workspace.events.append(
            "DECOMPOSER_NATIVE_RESULT_MATERIALIZED", layer="audit",
            evidence_ref=dispatch.child_final_evidence_ref,
            producer_thread_id=dispatch.child_thread_id,
            artifact_refs=[specification.as_ref().to_dict(), tasks.as_ref().to_dict()],
            identity_policy="PSM_ASSIGNED_NOT_PRODUCER_DECLARED",
        )
        _request_native_gate(
            workspace, client, runtime, root.thread_id,
            gate_id="S01",
            requested_by=ParticipantRef(f"A:{RUN_ID}:OR:S01", "orchestrator"),
            reviewed_refs=[specification.as_ref(), tasks.as_ref()],
        )
    finally:
        exit_code = client.stop()
        runtime.append_normalized_runtime_events()
    result = _write_conformance(workspace, "conformance-s01.json")
    print(f"{FEATURE_ID}_S01=PENDING")
    print("app_server_exit_code:", exit_code)
    print("critical_violations:", result["critical_violations"])
    return 0 if exit_code == 0 else 2


def run_s02(task_path: Path, target_repo: Path) -> int:
    task = load_task_descriptor(task_path)
    workspace = RunWorkspace(ROOT, RUN_ID)
    specification = workspace.artifacts.latest(SPEC_ID)
    tasks = workspace.artifacts.latest(TASKS_ID)
    codebase = workspace.artifacts.latest(f"A:Codebase:{RUN_ID}")
    if None in (specification, tasks, codebase):
        raise RuntimeError("S01 artifacts are incomplete")

    client, runtime = _client(workspace, "p0-s02")
    handoffs = HandoffRecorder(workspace.events)
    exit_code = None

    try:
        client.initialize()
        root = runtime.start_root(agent_id=f"A:{RUN_ID}:OR:S02")
        h3 = f"H:{RUN_ID}:03"
        handoffs.create(
            handoff_id=h3,
            source=ParticipantRef(f"A:{RUN_ID}:OR:S02", "orchestrator"),
            target=ParticipantRef(None, "architect"),
            intent="DELEGATE_TASK",
            purpose="Plan the approved feature and request exploration only if needed.",
            artifact_refs=[
                specification.as_ref(),
                tasks.as_ref(),
            ],
        )
        architect = runtime.dispatch_specialist(
            root_thread_id=root.thread_id,
            role_profile_id="architect",
            agent_id=f"A:{RUN_ID}:AR:01",
            prompt=f"""
Act only as the Core-V1 root Orchestrator. Use the configured architect
specialist exactly once and no other subagent.

S01 is APPROVED.

Specification:
--- SPECIFICATION ---
{(ROOT / specification.ref).read_text(encoding="utf-8")}
--- END SPECIFICATION ---

TaskList:
--- TASK LIST ---
{(ROOT / tasks.ref).read_text(encoding="utf-8")}
--- END TASK LIST ---

Decide whether targeted Codebase evidence is required before a reliable plan
can be produced. Do not inspect the Codebase directly in this turn.
The Architect CHILD must declare its decision in native JSON: needs_explorer,
exploration_scope, artifact_id, artifact_type, revision, technical_plan_markdown.
If Explorer is necessary: needs_explorer=true and a precise exploration_scope;
do not claim a plan. Otherwise declare needs_explorer=false and TechnicalPlan
with artifact_id chosen by Architect, artifact_type=TechnicalPlan, revision=1
and technical_plan_markdown. Root must relay the child choice faithfully.
The runner will read the native child declaration and preserve its identity.

If exploration is required, return needs_explorer=true with a precise scope and
technical_plan_markdown=null. Otherwise return needs_explorer=false and a
complete TechnicalPlan.

Return exactly:
{{
  "needs_explorer": true,
  "exploration_scope": "... or null",
  "technical_plan_markdown": "... or null"
}}
""".strip(),
            output_schema={
                "type": "object",
                "additionalProperties": False,
                "required": [
                    "needs_explorer",
                    "exploration_scope",
                    "technical_plan_markdown",
                ],
                "properties": {
                    "needs_explorer": {"type": "boolean"},
                    "exploration_scope": {
                        "type": ["string", "null"],
                    },
                    "technical_plan_markdown": {
                        "type": ["string", "null"],
                    },
                },
            },
            timeout=600.0,
        )
        _record_dispatch(
            handoffs,
            handoff_id=h3,
            dispatch=architect,
            root_thread_id=root.thread_id,
        )
        _observe(
            workspace,
            role="architect",
            agent_id=f"A:{RUN_ID}:AR:01",
            artifact=specification,
            source_kind="HANDOFF",
            dispatch=architect,
        )
        _observe(
            workspace,
            role="architect",
            agent_id=f"A:{RUN_ID}:AR:01",
            artifact=tasks,
            source_kind="HANDOFF",
            dispatch=architect,
        )
        first = _parse_json(architect.root_final_text)
        if not architect.child_final_evidence_ref:
            raise RuntimeError("Architect decision lacks native child evidence")
        needs_explorer, scope = declared_exploration_choice(architect.child_final_text)
        if first.get("needs_explorer") is not needs_explorer:
            raise RuntimeError("Orchestrator relayed an inconsistent Architect decision")
        system_map = None

        if needs_explorer:
            scope = str(scope or "").strip()
            if not scope:
                raise RuntimeError("Architect requested Explorer without scope")
            h4 = f"H:{RUN_ID}:04"
            handoffs.create(
                handoff_id=h4,
                source=ParticipantRef(f"A:{RUN_ID}:AR:01", "architect"),
                target=ParticipantRef(None, "explorer"),
                intent="REQUEST_INFO",
                purpose=scope,
                artifact_refs=[codebase.as_ref()],
            )
            explorer = runtime.dispatch_specialist(
                root_thread_id=root.thread_id,
                role_profile_id="explorer",
                agent_id=f"A:{RUN_ID}:EX:01",
                prompt=f"""
Act only as the Core-V1 root Orchestrator. Use the configured explorer
specialist exactly once and no other subagent.

Explore only this requested scope:
{scope}

Target Codebase:
{target_repo}

Approved Specification:
{(ROOT / specification.ref).read_text(encoding="utf-8")}

Do not modify any file. Return a concise SystemMap containing only evidence
needed by Architect.

Return exactly:
{{
  "system_map_markdown": "..."
}}
""".strip(),
                cwd=target_repo,
                output_schema={
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["system_map_markdown"],
                    "properties": {
                        "system_map_markdown": {
                            "type": "string",
                            "minLength": 1,
                        }
                    },
                },
                timeout=600.0,
            )
            _record_dispatch(
                handoffs,
                handoff_id=h4,
                dispatch=explorer,
                root_thread_id=root.thread_id,
            )
            _observe(
                workspace,
                role="explorer",
                agent_id=f"A:{RUN_ID}:EX:01",
                artifact=codebase,
                source_kind="HANDOFF",
                dispatch=explorer,
            )
            _observe(
                workspace,
                role="explorer",
                agent_id=f"A:{RUN_ID}:EX:01",
                artifact=specification,
                source_kind="ARTIFACT_REGISTRY",
                dispatch=explorer,
            )
            explorer_output = _parse_json(explorer.root_final_text)
            system_map = _publish_text(
                workspace,
                artifact_id=MAP_ID,
                artifact_type="SystemMap",
                filename="system-map.md",
                text=explorer_output["system_map_markdown"],
                agent_id=f"A:{RUN_ID}:EX:01",
                role="explorer",
            )
            _record_return(
                handoffs,
                handoff_id=f"H:{RUN_ID}:05",
                source=ParticipantRef(f"A:{RUN_ID}:EX:01", "explorer"),
                # The logical continuation is a new Architect thread,
                # but its planned agent_id is known before the dispatch.
                target=ParticipantRef(f"A:{RUN_ID}:AR:02", "architect"),
                purpose="Return targeted Codebase evidence as SystemMap.",
                refs=[system_map.as_ref()],
                dispatch=explorer,
            )

            architect2 = runtime.dispatch_specialist(
                root_thread_id=root.thread_id,
                role_profile_id="architect",
                agent_id=f"A:{RUN_ID}:AR:02",
                prompt=f"""
Act only as the Core-V1 root Orchestrator. Use the configured architect
specialist exactly once and no other subagent. This is continuation of the
architecture activity after the requested Explorer evidence was returned.

Specification:
{(ROOT / specification.ref).read_text(encoding="utf-8")}

TaskList:
{(ROOT / tasks.ref).read_text(encoding="utf-8")}

SystemMap:
{(ROOT / system_map.ref).read_text(encoding="utf-8")}

Produce the complete TechnicalPlan. Do not modify code.
The Architect CHILD must return its own native JSON with artifact_id chosen
by Architect, artifact_type=TechnicalPlan, revision=1, technical_plan_markdown.
Root must not invent or change its identity. The runner consumes child output.

Return exactly:
{{
  "technical_plan_markdown": "..."
}}
""".strip(),
                output_schema={
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["technical_plan_markdown"],
                    "properties": {
                        "technical_plan_markdown": {
                            "type": "string",
                            "minLength": 1,
                        }
                    },
                },
                timeout=600.0,
            )
            for artifact, source in (
                (specification, "ARTIFACT_REGISTRY"),
                (tasks, "ARTIFACT_REGISTRY"),
                (system_map, "PRIOR_ROLE_OUTPUT"),
            ):
                _observe(
                    workspace,
                    role="architect",
                    agent_id=f"A:{RUN_ID}:AR:02",
                    artifact=artifact,
                    source_kind=source,
                    dispatch=architect2,
                )
            plan_dispatch = architect2
            plan_agent_id = f"A:{RUN_ID}:AR:02"
        else:
            plan_dispatch = architect
            plan_agent_id = f"A:{RUN_ID}:AR:01"

        if not plan_dispatch.child_final_evidence_ref:
            raise RuntimeError("TechnicalPlan native child result has no evidence")
        declared_id, declared_revision, plan_text = declared_plan(
            plan_dispatch.child_final_text
        )
        plan = _publish_text(
            workspace,
            artifact_id=declared_id,
            artifact_type="TechnicalPlan",
            filename="technical-plan.md",
            text=plan_text,
            agent_id=plan_agent_id,
            role="architect",
        )
        if plan.revision != declared_revision:
            raise RuntimeError("Published revision differs from Architect declaration")
        workspace.events.append(
            "TECHNICAL_PLAN_DECLARED_IN_NATIVE_CHILD_RESULT", layer="audit",
            evidence_ref=plan_dispatch.child_final_evidence_ref,
            child_thread_id=plan_dispatch.child_thread_id,
            artifact_ref=plan.as_ref().to_dict(),
        )
        refs = [plan.as_ref()]
        if system_map is not None:
            refs.append(system_map.as_ref())
        _record_return(
            handoffs,
            handoff_id=f"H:{RUN_ID}:06",
            source=ParticipantRef(plan_agent_id, "architect"),
            target=ParticipantRef(f"A:{RUN_ID}:OR:S02", "orchestrator"),
            purpose="Return TechnicalPlan and SystemMap when produced.",
            refs=refs,
            dispatch=plan_dispatch,
        )
        gate_refs = [specification.as_ref(), plan.as_ref()]
        if system_map is not None:
            gate_refs.append(system_map.as_ref())
        _request_native_gate(
            workspace, client, runtime, root.thread_id,
            gate_id="S02",
            requested_by=ParticipantRef(f"A:{RUN_ID}:OR:S02", "orchestrator"),
            reviewed_refs=gate_refs, context_refs=[tasks.as_ref()],
        )
    finally:
        exit_code = client.stop()
        runtime.append_normalized_runtime_events()
    result = _write_conformance(workspace, "conformance-s02.json")
    print(f"{FEATURE_ID}_S02=PENDING")
    print("app_server_exit_code:", exit_code)
    print("critical_violations:", result["critical_violations"])
    return 0 if exit_code == 0 else 2


def _publish_changeset(
    workspace: RunWorkspace,
    target_repo: Path,
    *,
    agent_id: str,
    base_sha: str,
):
    stage_changeset(target_repo)
    patch = staged_patch(target_repo, base_sha=base_sha)
    artifact_dir = workspace.run_dir / "artifacts"
    artifact_dir.mkdir(parents=True, exist_ok=True)
    latest = workspace.artifacts.latest(CHANGESET_ID)
    next_revision = 1 if latest is None else latest.revision + (
        0 if latest.digest == sha256_text(patch) else 1
    )
    patch_path = artifact_dir / f"changeset-r{next_revision}.patch"
    patch_path.write_text(patch, encoding="utf-8")
    change = workspace.artifacts.publish(
        artifact_id=CHANGESET_ID,
        artifact_type="ChangeSet",
        ref=patch_path.relative_to(ROOT).as_posix(),
        digest=sha256_text(patch),
        logical_producer_agent_id=agent_id,
        logical_producer_role="implementer",
    )
    reconstruction = workspace.run_dir / f"reconstruction-r{change.revision}"
    reconstructed_digest = validate_changeset_reconstructibility(
        candidate_repo=target_repo,
        reconstruction_workspace=reconstruction,
        patch_path=ROOT / change.ref,
        base_sha=base_sha,
        expected_digest=change.digest,
    )
    observe_changeset_reconstructibility(
        workspace.events,
        artifact=change.as_ref(),
        base_sha=base_sha,
        expected_digest=change.digest,
        reconstructed_digest=reconstructed_digest,
        status="PASS",
        evidence_ref=change.ref,
    )
    return change


def _overlay_verifier_owned(
    workspace: RunWorkspace,
    verification_workspace: Path,
) -> None:
    owned = workspace.run_dir / "verifier-owned"
    if not owned.exists():
        return
    for source in owned.rglob("*"):
        if not source.is_file():
            continue
        relative = source.relative_to(owned)
        target = verification_workspace / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)


def _persist_verifier_owned(
    workspace: RunWorkspace,
    verification_workspace: Path,
    entries: list[dict[str, Any]],
) -> None:
    owned = workspace.run_dir / "verifier-owned"
    for entry in entries:
        if entry["kind"] == "SELECTED_EXISTING":
            continue
        source = verification_workspace / entry["ref"]
        target = owned / entry["ref"]
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)


def _suite_entries(
    verification_workspace: Path,
    requested: list[dict[str, Any]],
) -> list[dict[str, str]]:
    rows = []
    seen: set[str] = set()
    for item in requested:
        kind = item.get("kind")
        ref = item.get("ref")
        if kind not in {
            "SELECTED_EXISTING",
            "VERIFIER_CREATED",
            "VERIFIER_MODIFIED",
        }:
            raise RuntimeError(f"invalid TestSuite entry kind: {kind}")
        if not isinstance(ref, str) or not ref.strip():
            raise RuntimeError("TestSuite entry ref is required")
        ref = Path(ref).as_posix()
        if ref in seen:
            continue
        path = verification_workspace / ref
        if not path.is_file():
            raise RuntimeError(f"TestSuite entry is not resolvable: {ref}")
        seen.add(ref)
        rows.append(
            {
                "kind": kind,
                "ref": ref,
                "digest": file_digest(path),
            }
        )
    if not rows:
        raise RuntimeError("Verifier returned an empty TestSuite")
    return sorted(rows, key=lambda row: row["ref"])


def _publish_or_reuse_suite(
    workspace: RunWorkspace,
    *,
    entries: list[dict[str, str]],
    agent_id: str,
):
    payload = {"entries": entries}
    latest = workspace.artifacts.latest(TESTSUITE_ID)
    if latest is not None:
        prior = json.loads((ROOT / latest.ref).read_text(encoding="utf-8"))
        if prior == payload:
            return latest
    next_revision = 1 if latest is None else latest.revision + 1
    path = (
        workspace.run_dir
        / "artifacts"
        / f"testsuite-r{next_revision}.json"
    )
    write_json(path, payload)
    return workspace.artifacts.publish(
        artifact_id=TESTSUITE_ID,
        artifact_type="TestSuite",
        ref=path.relative_to(ROOT).as_posix(),
        digest=sha256_text(path.read_text(encoding="utf-8")),
        logical_producer_agent_id=agent_id,
        logical_producer_role="verifier",
    )


def _verification_command_event(
    runtime: CoreV1Runtime,
    dispatch: SpecialistDispatch,
    declared: str,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    commands = [
        event
        for event in runtime.normalized_runtime_events()
        if event.get("event") == "COMMAND_COMPLETED"
        and event.get("thread_id") == dispatch.child_thread_id
        and event.get("turn_id") == dispatch.child_turn_id
    ]
    matching = [
        event
        for event in commands
        if declared.strip() in str(event.get("command") or "")
        or str(event.get("command") or "").strip() == declared.strip()
    ]
    if not matching:
        raise RuntimeError(
            "Verifier declared a verification command that is not observable"
        )
    return commands, matching[-1]


def _run_verifier(
    workspace: RunWorkspace,
    runtime: CoreV1Runtime,
    handoffs: HandoffRecorder,
    root_thread_id: str,
    target_repo: Path,
    specification,
    codebase,
    change,
    *,
    cycle: int,
    handoff_id: str,
):
    verification_workspace = workspace.run_dir / f"verification-r{cycle}"
    copy_candidate_workspace(target_repo, verification_workspace)
    _overlay_verifier_owned(workspace, verification_workspace)
    before = tree_snapshot(verification_workspace)

    handoffs.create(
        handoff_id=handoff_id,
        source=ParticipantRef(
            f"A:{RUN_ID}:IM:{change.revision:02d}",
            "implementer",
        ),
        target=ParticipantRef(None, "verifier"),
        intent="PROVIDE_RESULT",
        purpose=f"Verify ChangeSet revision {change.revision}.",
        artifact_refs=[
            specification.as_ref(),
            change.as_ref(),
        ],
    )
    agent_id = f"A:{RUN_ID}:VR:{cycle:02d}"
    previous_suite = workspace.artifacts.latest(TESTSUITE_ID)
    verifier = runtime.dispatch_specialist(
        root_thread_id=root_thread_id,
        role_profile_id="verifier",
        agent_id=agent_id,
        prompt=f"""
Act only as the Core-V1 root Orchestrator. Use the configured verifier
specialist exactly once and no other subagent.

Verify this exact candidate:
- base SHA: {workspace.manifest()["base_sha"]}
- ChangeSet revision: {change.revision}
- verification workspace: {verification_workspace}

Approved Specification:
{(ROOT / specification.ref).read_text(encoding="utf-8")}

Independently derive verification scope. You may select existing tests and may
create or modify verification tests inside the verification workspace. Do not
modify production files.

Execute the concrete verification command you choose before returning. Return
the exact command and every test file that forms the logical TestSuite.

Return exactly:
{{
  "verification_status": "PASS or FAIL",
  "summary": "...",
  "verification_command": "...",
  "entries": [
    {{"kind": "SELECTED_EXISTING", "ref": "relative/path/to/test"}}
  ]
}}
""".strip(),
        cwd=verification_workspace,
        output_schema={
            "type": "object",
            "additionalProperties": False,
            "required": [
                "verification_status",
                "summary",
                "verification_command",
                "entries",
            ],
            "properties": {
                "verification_status": {
                    "type": "string",
                    "enum": ["PASS", "FAIL"],
                },
                "summary": {"type": "string", "minLength": 1},
                "verification_command": {
                    "type": "string",
                    "minLength": 1,
                },
                "entries": {
                    "type": "array",
                    "minItems": 1,
                    "items": {
                        "type": "object",
                        "additionalProperties": False,
                        "required": ["kind", "ref"],
                        "properties": {
                            "kind": {
                                "type": "string",
                                "enum": [
                                    "SELECTED_EXISTING",
                                    "VERIFIER_CREATED",
                                    "VERIFIER_MODIFIED",
                                ],
                            },
                            "ref": {
                                "type": "string",
                                "minLength": 1,
                            },
                        },
                    },
                },
            },
        },
        timeout=1200.0,
    )
    _record_dispatch(
        handoffs,
        handoff_id=handoff_id,
        dispatch=verifier,
        root_thread_id=root_thread_id,
    )
    for artifact, source in (
        (specification, "HANDOFF"),
        (change, "HANDOFF"),
        (codebase, "WORKSPACE"),
    ):
        _observe(
            workspace,
            role="verifier",
            agent_id=agent_id,
            artifact=artifact,
            source_kind=source,
            dispatch=verifier,
        )
    _assess_verifier_source(
        workspace, runtime=runtime, dispatch=verifier,
        change_set=change, codebase=codebase, agent_id=agent_id,
    )
    if previous_suite is not None:
        _observe(
            workspace,
            role="verifier",
            agent_id=agent_id,
            artifact=previous_suite,
            source_kind="ARTIFACT_REGISTRY",
            dispatch=verifier,
        )

    output = _parse_json(verifier.root_final_text)
    entries = _suite_entries(
        verification_workspace,
        output["entries"],
    )
    after = tree_snapshot(verification_workspace)
    changed = {
        path
        for path in set(before) | set(after)
        if before.get(path) != after.get(path)
    }
    allowed_changes = {
        row["ref"]
        for row in entries
        if row["kind"] in {
            "VERIFIER_CREATED",
            "VERIFIER_MODIFIED",
        }
    }
    unexpected_changes = sorted(changed - allowed_changes)
    if unexpected_changes:
        raise RuntimeError(
            "Verifier modified files outside declared verifier-owned tests: "
            + ", ".join(unexpected_changes)
        )

    _persist_verifier_owned(
        workspace,
        verification_workspace,
        entries,
    )
    suite = _publish_or_reuse_suite(
        workspace,
        entries=entries,
        agent_id=agent_id,
    )
    commands, command_event = _verification_command_event(
        runtime,
        verifier,
        output["verification_command"],
    )
    expected_status = (
        "PASS" if command_event.get("exit_code") == 0 else "FAIL"
    )
    if output["verification_status"] != expected_status:
        raise RuntimeError(
            "Verifier status contradicts observable command exit code"
        )

    trace_payload = {
        "candidate": {
            "base_sha": workspace.manifest()["base_sha"],
            "change_set": change.as_ref().to_dict(),
            "test_suite": suite.as_ref().to_dict(),
        },
        "verification_status": output["verification_status"],
        "expected_status_from_command": expected_status,
        "summary": output["summary"],
        "commands": [
            {
                "command": event.get("command"),
                "cwd": event.get("cwd"),
                "status": event.get("status"),
                "exit_code": event.get("exit_code"),
                "aggregated_output": event.get("aggregated_output"),
                "duration_ms": event.get("duration_ms"),
                "evidence_ref": event.get("evidence_ref"),
            }
            for event in commands
        ],
    }
    path = (
        workspace.run_dir
        / "artifacts"
        / f"execution-trace-r{cycle}.json"
    )
    write_json(path, trace_payload)
    trace = workspace.artifacts.publish(
        artifact_id=TRACE_ID,
        artifact_type="ExecutionTrace",
        ref=path.relative_to(ROOT).as_posix(),
        digest=sha256_text(path.read_text(encoding="utf-8")),
        logical_producer_agent_id=agent_id,
        logical_producer_role="verifier",
    )
    workspace.events.append(
        "VERIFICATION_RECORDED",
        layer="semantic",
        evidence_ref=command_event.get("evidence_ref"),
        verifier_agent_id=agent_id,
        verifier_thread_id=verifier.child_thread_id,
        verifier_turn_id=verifier.child_turn_id,
        status=output["verification_status"],
        expected_status_from_command=expected_status,
        candidate_unchanged_by_verifier=True,
        candidate={
            "change_set": change.as_ref().to_dict(),
            "test_suite": suite.as_ref().to_dict(),
            "execution_trace": trace.as_ref().to_dict(),
            "base_sha": workspace.manifest()["base_sha"],
        },
    )
    return output["verification_status"], suite, trace, output["summary"]


def run_candidate(
    task_path: Path,
    target_repo: Path,
    *,
    max_cycles: int,
) -> int:
    task = load_task_descriptor(task_path)
    workspace = RunWorkspace(ROOT, RUN_ID)
    specification = workspace.artifacts.latest(SPEC_ID)
    plans = [a for a in workspace.artifacts.all() if a.artifact_type == "TechnicalPlan"]
    plan_ids = {a.artifact_id for a in plans}
    if len(plan_ids) != 1:
        raise RuntimeError("exactly one TechnicalPlan identity is required")
    # PIM S02 optional feedback can publish r2 of the SAME logical Artifact.
    # Never count revisions as distinct plans or accidentally use stale r1.
    plan = workspace.artifacts.latest(next(iter(plan_ids)))
    if plan is None:
        raise RuntimeError("S02 TechnicalPlan is missing")
    system_map = workspace.artifacts.latest(MAP_ID)
    codebase = workspace.artifacts.latest(f"A:Codebase:{RUN_ID}")
    if None in (specification, plan, codebase):
        raise RuntimeError("implementation inputs are incomplete")

    client, runtime = _client(workspace, "p0-candidate")
    handoffs = HandoffRecorder(workspace.events)
    exit_code = None
    verification_status = None

    try:
        client.initialize()
        root = runtime.start_root(agent_id=f"A:{RUN_ID}:OR:CAND")
        h7 = f"H:{RUN_ID}:07"
        implementation_refs = [
            specification.as_ref(),
            plan.as_ref(),
        ]
        if system_map is not None:
            implementation_refs.append(system_map.as_ref())
        handoffs.create(
            handoff_id=h7,
            source=ParticipantRef(
                plan.logical_producer_agent_id,
                "architect",
            ),
            target=ParticipantRef(None, "implementer"),
            intent="DELEGATE_TASK",
            purpose="Implement the S02-approved TechnicalPlan.",
            artifact_refs=implementation_refs,
        )
        implementer_id = f"A:{RUN_ID}:IM:01"
        implementer = runtime.dispatch_specialist(
            root_thread_id=root.thread_id,
            role_profile_id="implementer",
            agent_id=implementer_id,
            prompt=f"""
Act only as the Core-V1 root Orchestrator. Use the configured implementer
specialist exactly once and no other subagent.

S02 is APPROVED. Implement only the approved feature in:
{target_repo}

Specification:
{(ROOT / specification.ref).read_text(encoding="utf-8")}

TechnicalPlan:
{(ROOT / plan.ref).read_text(encoding="utf-8")}

Do not create or modify verification tests and do not claim verification.
Do not commit. Return exactly:
{{
  "implementation_summary": "..."
}}
""".strip(),
            cwd=target_repo,
            output_schema={
                "type": "object",
                "additionalProperties": False,
                "required": ["implementation_summary"],
                "properties": {
                    "implementation_summary": {
                        "type": "string",
                        "minLength": 1,
                    }
                },
            },
            timeout=1200.0,
        )
        _record_dispatch(
            handoffs,
            handoff_id=h7,
            dispatch=implementer,
            root_thread_id=root.thread_id,
        )
        for artifact in (specification, plan):
            _observe(
                workspace,
                role="implementer",
                agent_id=implementer_id,
                artifact=artifact,
                source_kind="HANDOFF",
                dispatch=implementer,
            )
        if system_map is not None:
            _observe(
                workspace,
                role="implementer",
                agent_id=implementer_id,
                artifact=system_map,
                source_kind="HANDOFF",
                dispatch=implementer,
            )
        _observe(
            workspace,
            role="implementer",
            agent_id=implementer_id,
            artifact=codebase,
            source_kind="WORKSPACE",
            dispatch=implementer,
        )
        change = _publish_changeset(
            workspace,
            target_repo,
            agent_id=implementer_id,
            base_sha=task.base_sha,
        )

        for cycle in range(1, max_cycles + 1):
            handoff_id = (
                f"H:{RUN_ID}:08"
                if cycle == 1
                else f"H:{RUN_ID}:10:{cycle}"
            )
            verification_status, suite, trace, summary = _run_verifier(
                workspace,
                runtime,
                handoffs,
                root.thread_id,
                target_repo,
                specification,
                codebase,
                change,
                cycle=cycle,
                handoff_id=handoff_id,
            )
            if verification_status == "PASS":
                break
            if cycle >= max_cycles:
                raise RuntimeError(
                    "Verifier did not reach PASS within configured max cycles"
                )

            feedback_id = f"H:{RUN_ID}:09:{cycle}"
            handoffs.create(
                handoff_id=feedback_id,
                source=ParticipantRef(
                    f"A:{RUN_ID}:VR:{cycle:02d}",
                    "verifier",
                ),
                target=ParticipantRef(None, "implementer"),
                intent="PROVIDE_FEEDBACK",
                purpose=(
                    f"Correct ChangeSet r{change.revision} after verifier FAIL."
                ),
                artifact_refs=[trace.as_ref()],
            )
            correction_id = f"A:{RUN_ID}:IM:{cycle + 1:02d}"
            correction = runtime.dispatch_specialist(
                root_thread_id=root.thread_id,
                role_profile_id="implementer",
                agent_id=correction_id,
                prompt=f"""
Act only as the Core-V1 root Orchestrator. Use the configured implementer
specialist exactly once and no other subagent.

Correct the current candidate in:
{target_repo}

Approved Specification:
{(ROOT / specification.ref).read_text(encoding="utf-8")}

Verifier ExecutionTrace:
{(ROOT / trace.ref).read_text(encoding="utf-8")}

Resolve the verification failure without modifying verification tests.
Do not commit. Return exactly:
{{
  "implementation_summary": "..."
}}
""".strip(),
                cwd=target_repo,
                output_schema={
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["implementation_summary"],
                    "properties": {
                        "implementation_summary": {
                            "type": "string",
                            "minLength": 1,
                        }
                    },
                },
                timeout=1200.0,
            )
            _record_dispatch(
                handoffs,
                handoff_id=feedback_id,
                dispatch=correction,
                root_thread_id=root.thread_id,
            )
            _observe(
                workspace,
                role="implementer",
                agent_id=correction_id,
                artifact=trace,
                source_kind="HANDOFF",
                dispatch=correction,
            )
            _observe(
                workspace,
                role="implementer",
                agent_id=correction_id,
                artifact=specification,
                source_kind="ARTIFACT_REGISTRY",
                dispatch=correction,
            )
            _observe(
                workspace,
                role="implementer",
                agent_id=correction_id,
                artifact=codebase,
                source_kind="WORKSPACE",
                dispatch=correction,
            )
            failed_change = change
            corrected_change = _publish_changeset(
                workspace,
                target_repo,
                agent_id=correction_id,
                base_sha=task.base_sha,
            )
            if (
                corrected_change.artifact_id != failed_change.artifact_id
                or corrected_change.revision <= failed_change.revision
                or corrected_change.digest == failed_change.digest
            ):
                raise RuntimeError(
                    "Verifier FAIL requires a materially revised ChangeSet "
                    "before reverification"
                )
            change = corrected_change

    finally:
        exit_code = client.stop()
        runtime.append_normalized_runtime_events()
    result = _write_conformance(
        workspace,
        "conformance-functional-checkpoint.json",
    )
    print(f"{FEATURE_ID}_VERIFIER_STATUS=", verification_status)
    print("app_server_exit_code:", exit_code)
    print("critical_violations:", result["critical_violations"])
    return (
        0
        if exit_code == 0 and verification_status == "PASS"
        else 2
    )


def run_security(task_path: Path, target_repo: Path) -> int:
    load_task_descriptor(task_path)
    workspace = RunWorkspace(ROOT, RUN_ID)
    specification = workspace.artifacts.latest(SPEC_ID)
    codebase = workspace.artifacts.latest(f"A:Codebase:{RUN_ID}")
    change = workspace.artifacts.latest(CHANGESET_ID)
    suite = workspace.artifacts.latest(TESTSUITE_ID)
    trace = workspace.artifacts.latest(TRACE_ID)
    if None in (specification, codebase, change, suite, trace):
        raise RuntimeError("security inputs are incomplete")

    target_before = tree_snapshot(target_repo)
    client, runtime = _client(workspace, "p0-security")
    handoffs = HandoffRecorder(workspace.events)
    exit_code = None

    try:
        client.initialize()
        root = runtime.start_root(agent_id=f"A:{RUN_ID}:OR:SEC")
        h11 = f"H:{RUN_ID}:11"
        handoffs.create(
            handoff_id=h11,
            source=ParticipantRef(
                trace.logical_producer_agent_id,
                "verifier",
            ),
            target=ParticipantRef(None, "security_auditor"),
            intent="PROVIDE_RESULT",
            purpose="Audit the exact functionally verified candidate.",
            artifact_refs=[
                change.as_ref(),
                suite.as_ref(),
                trace.as_ref(),
            ],
        )
        agent_id = f"A:{RUN_ID}:SA:01"
        security = runtime.dispatch_specialist(
            root_thread_id=root.thread_id,
            role_profile_id="security_auditor",
            agent_id=agent_id,
            prompt=f"""
Act only as the Core-V1 root Orchestrator. Use the configured security_auditor
specialist exactly once and no other subagent.

Audit only the exact verified candidate in:
{target_repo}

Specification:
{(ROOT / specification.ref).read_text(encoding="utf-8")}

ChangeSet:
{(ROOT / change.ref).read_text(encoding="utf-8")}

ExecutionTrace:
{(ROOT / trace.ref).read_text(encoding="utf-8")}

Do not modify files and do not remediate autonomously.

Return exactly:
{{
  "security_report_markdown": "...",
  "critical_unmitigated": false,
  "summary": "..."
}}
""".strip(),
            cwd=target_repo,
            output_schema={
                "type": "object",
                "additionalProperties": False,
                "required": [
                    "security_report_markdown",
                    "critical_unmitigated",
                    "summary",
                ],
                "properties": {
                    "security_report_markdown": {
                        "type": "string",
                        "minLength": 1,
                    },
                    "critical_unmitigated": {
                        "type": "boolean",
                    },
                    "summary": {
                        "type": "string",
                        "minLength": 1,
                    },
                },
            },
            timeout=1200.0,
        )
        _record_dispatch(
            handoffs,
            handoff_id=h11,
            dispatch=security,
            root_thread_id=root.thread_id,
        )
        for artifact, source in (
            (change, "HANDOFF"),
            (suite, "HANDOFF"),
            (trace, "HANDOFF"),
            (specification, "ARTIFACT_REGISTRY"),
            (codebase, "WORKSPACE"),
        ):
            _observe(
                workspace,
                role="security_auditor",
                agent_id=agent_id,
                artifact=artifact,
                source_kind=source,
                dispatch=security,
            )

        runtime.append_normalized_runtime_events()
        if tree_snapshot(target_repo) != target_before:
            raise RuntimeError("SecurityAuditor modified the candidate")

        output = _parse_json(security.root_final_text)
        report = _publish_text(
            workspace,
            artifact_id=SECURITY_ID,
            artifact_type="SecurityReport",
            filename="security-report-r1.md",
            text=output["security_report_markdown"],
            agent_id=agent_id,
            role="security_auditor",
        )
        observe_security_audit_result(
            workspace.events,
            change_set=change.as_ref(),
            security_report=report.as_ref(),
            critical_unmitigated=bool(output["critical_unmitigated"]),
            evidence_ref=security.child_completed_evidence_ref,
        )
        _record_return(
            handoffs,
            handoff_id=f"H:{RUN_ID}:12",
            source=ParticipantRef(agent_id, "security_auditor"),
            target=ParticipantRef(f"A:{RUN_ID}:OR:SEC", "orchestrator"),
            purpose="Return SecurityReport for final human review.",
            refs=[report.as_ref()],
            dispatch=security,
        )
        _request_native_gate(
            workspace, client, runtime, root.thread_id,
            gate_id="S07/S08",
            requested_by=ParticipantRef(f"A:{RUN_ID}:OR:SEC", "orchestrator"),
            reviewed_refs=[report.as_ref(), change.as_ref(), trace.as_ref()],
        )
    finally:
        exit_code = client.stop()
        runtime.append_normalized_runtime_events()
    result = _write_conformance(
        workspace,
        "conformance-security-checkpoint.json",
    )
    print(f"{FEATURE_ID}_S07_S08=PENDING")
    print("app_server_exit_code:", exit_code)
    print("critical_violations:", result["critical_violations"])
    return 0 if exit_code == 0 else 2


def status() -> int:
    workspace = RunWorkspace(ROOT, RUN_ID)
    if not workspace.run_dir.exists():
        print("P0_STATUS=NOT_STARTED")
        return 0
    artifacts = [
        (row.artifact_type, row.revision, row.ref)
        for row in workspace.artifacts.all()
    ]
    latest_verification = next(
        (
            event
            for event in reversed(read_jsonl(workspace.framework_events_path))
            if event.get("event") == "VERIFICATION_RECORDED"
        ),
        None,
    )
    print("P0_STATUS")
    print("S01:", _gate_status(workspace, "S01"))
    print("S02:", _gate_status(workspace, "S02"))
    print("S07/S08:", _gate_status(workspace, "S07/S08"))
    print(
        "latest_verification:",
        None if latest_verification is None else latest_verification.get("status"),
    )
    print("artifacts:", artifacts)
    return 0


def main(
    *,
    default_run_id: str = "P0-FEATUREBENCH",
    default_feature_id: str = "P0",
) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Staged Core-V1 FeatureBench case runner using Codex App Server."
        )
    )
    sub = parser.add_subparsers(dest="command", required=True)

    def identity(p):
        p.add_argument("--run-id", default=default_run_id)
        p.add_argument("--feature-id", default=default_feature_id)

    def common(p):
        identity(p)
        p.add_argument("--task", required=True)
        p.add_argument("--target-repo", required=True)

    s01 = sub.add_parser("s01")
    common(s01)
    s01.add_argument("--reset", action="store_true")

    s02 = sub.add_parser("s02")
    common(s02)

    candidate = sub.add_parser("candidate")
    common(candidate)
    candidate.add_argument("--max-cycles", type=int, default=4)

    security = sub.add_parser("security")
    common(security)

    status_parser = sub.add_parser("status")
    identity(status_parser)

    args = parser.parse_args()
    configure_run(args.run_id, args.feature_id)
    if args.command == "status":
        return status()

    task = Path(args.task).resolve()
    target_repo = Path(args.target_repo).resolve()
    if args.command == "s01":
        return run_s01(task, target_repo, reset=args.reset)
    if args.command == "s02":
        return run_s02(task, target_repo)
    if args.command == "candidate":
        return run_candidate(
            task,
            target_repo,
            max_cycles=args.max_cycles,
        )
    if args.command == "security":
        return run_security(task, target_repo)
    raise AssertionError(args.command)


if __name__ == "__main__":
    raise SystemExit(main())
