"""Optional S01/S02 HUMAN_FEEDBACK branches from PIM Sequence Core-V1 v5.

One optional review round per Gate (Mermaid `opt`, not an unbounded `loop`).
Every specialist output is read from its native child thread, revisions remain
immutable, and the root Orchestrator must declare the exact refreshed review
set before a framework event is recorded.  No human decision is fabricated.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import run_core_v1_case as core

from core_v1.featurebench import ensure_exact_base, load_task_descriptor
from core_v1.models import ParticipantRef
from core_v1.native_declarations import (
    declared_decomposition, declared_exploration_choice, declared_plan,
    gate_review_update_key, gate_review_update_schema, validate_gate_review_update,
)
from core_v1.protocol import GateRecorder, HandoffRecorder, make_context
from core_v1.run import RunWorkspace
from core_v1.storage import read_jsonl, sha256_bytes


def pending_review_feedback(workspace: RunWorkspace, gate_id: str) -> dict[str, Any]:
    """Require exactly one unprocessed feedback for an undecided, requested Gate."""
    if gate_id not in {"S01", "S02"}:
        raise ValueError("Only PIM S01/S02 optional reviews are supported")
    rows = read_jsonl(workspace.framework_events_path)
    requests = [
        i for i, e in enumerate(rows)
        if e.get("event") == "GATE_REQUESTED"
        and (e.get("gate") or {}).get("gate_id") == gate_id
    ]
    if len(requests) != 1:
        raise RuntimeError(f"{gate_id}: exactly one original Gate request required")
    if any(e.get("event") == "GATE_DECIDED" and e.get("gate_id") == gate_id
           for e in rows):
        raise RuntimeError(f"{gate_id}: decision already final")
    feedback = [
        (i, e) for i, e in enumerate(rows)
        if i > requests[0] and e.get("event") == "GATE_REVIEW_UPDATED"
        and e.get("gate_id") == gate_id
        and e.get("review_update_kind") == "HUMAN_FEEDBACK"
    ]
    if len(feedback) != 1:
        raise RuntimeError(f"{gate_id}: expected one pending optional feedback")
    index, row = feedback[0]
    if any(
        e.get("event") == "GATE_REVIEW_UPDATED"
        and e.get("gate_id") == gate_id
        and e.get("review_update_kind") == "ARTIFACT_REFRESH"
        for e in rows[index + 1:]
    ):
        raise RuntimeError(f"{gate_id}: optional feedback already processed")
    return row


def _normalized(text: str) -> bytes:
    return (text.replace("\r\n", "\n").replace("\r", "\n").strip() + "\n").encode("utf-8")


def publish_revision(
    workspace: RunWorkspace, previous, *, text: str, stem: str,
    agent_id: str, role: str,
):
    """Never overwrite prior physical revisions or invent a new revision for no change."""
    digest = sha256_bytes(_normalized(text))
    if digest == previous.digest:
        return previous
    next_revision = previous.revision + 1
    expected_path = (
        workspace.run_dir / "artifacts" / f"{stem}-r{next_revision}.md"
    )
    if expected_path.exists():
        raise RuntimeError(
            "A partial Artifact revision already exists; preserve it and "
            "diagnose the prior attempt before retrying"
        )
    published = core._publish_text(
        workspace, artifact_id=previous.artifact_id,
        artifact_type=previous.artifact_type,
        filename=f"{stem}-r{next_revision}.md",
        text=text, agent_id=agent_id, role=role,
    )
    if published.revision != next_revision:
        raise RuntimeError("Artifact revision did not advance as declared")
    return published


def _native_review_refresh(
    workspace: RunWorkspace, client, runtime, root_thread_id: str,
    gate_id: str, reviewed_refs: list,
    context_refs: list | None = None,
) -> None:
    """Root must emit native PENDING review-update declaration for exact refs."""
    formal = [ref.to_dict() for ref in reviewed_refs]
    context = [ref.to_dict() for ref in (context_refs or [])]
    key = gate_review_update_key(gate_id)
    prompt = f"""
Act only as the Core-V1 root Orchestrator. No further specialist calls.
The human Gate {gate_id} remains PENDING; no human decision is authorized.
Declare an UPDATE of the original Gate review set, not a new Gate request.
The EXACT revised formal Artifact refs are:
{json.dumps(formal, ensure_ascii=False)}
These are CONTEXT ONLY, not formal review members:
{json.dumps(context, ensure_ascii=False)}
Return JSON containing ONLY {key}: gate_id, status=PENDING, artifact_refs.
Do not invent or substitute Artifact identities, revisions, or a human approval.
""".strip()
    started = client.request(
        "turn/start", {
            "threadId": root_thread_id,
            "input": [{"type": "text", "text": prompt}],
            "outputSchema": gate_review_update_schema(gate_id, len(formal)),
        }, timeout=900.0,
    )
    turn_id = started["turn"]["id"]
    completed = client.wait_for(
        lambda message: (
            message.get("method") == "turn/completed"
            and (message.get("params") or {}).get("threadId") == root_thread_id
            and ((message.get("params") or {}).get("turn") or {}).get("id") == turn_id
        ), timeout=900.0,
    )
    evidence_ref = core._root_gate_evidence_ref(workspace, root_thread_id, turn_id)
    try:
        if not evidence_ref:
            raise RuntimeError("Native Gate review refresh lacks raw evidence")
        validate_gate_review_update(runtime._final_agent_text(completed),
                                    gate_id, reviewed_refs)
    except Exception as exc:
        workspace.events.append(
            "NATIVE_GATE_REVIEW_REFRESH_REJECTED", layer="audit",
            gate_id=gate_id, evidence_ref=evidence_ref,
            reason=str(exc), artifact_refs=formal,
        )
        raise
    GateRecorder(workspace.events).update_review(
        gate_id=gate_id, reviewed_artifact_refs=reviewed_refs,
        update_kind="ARTIFACT_REFRESH",
    )
    workspace.events.append(
        "GATE_REVIEW_REFRESH_OBSERVED_IN_NATIVE_RESULT", layer="audit",
        gate_id=gate_id, evidence_ref=evidence_ref, status="PENDING",
        root_thread_id=root_thread_id, turn_id=turn_id,
        artifact_refs=formal, context_artifact_refs=context,
    )


def _check_gate_setup(workspace: RunWorkspace, gate_id: str, task_path: Path,
                      target_repo: Path, feature_id: str) -> tuple[dict, Any]:
    task = load_task_descriptor(task_path)
    if task.label != feature_id:
        raise RuntimeError("task label does not match feature ID")
    manifest = workspace.manifest()
    if (manifest.get("repository") != task.repository
            or manifest.get("instance_id") != task.instance_id
            or manifest.get("base_sha") != task.base_sha):
        raise RuntimeError("task descriptor does not match existing Run")
    ensure_exact_base(target_repo, expected_base_sha=task.base_sha,
                      require_clean=True)
    feedback = pending_review_feedback(workspace, gate_id)
    if gate_id == "S02" and core._gate_status(workspace, "S01") != "APPROVED":
        raise RuntimeError("S02 review requires S01 APPROVED")
    return feedback, task


def remediate_s01(task_path: Path, target_repo: Path) -> int:
    workspace = RunWorkspace(core.ROOT, core.RUN_ID)
    feedback, _ = _check_gate_setup(workspace, "S01", task_path, target_repo,
                                    core.FEATURE_ID)
    spec_old = workspace.artifacts.latest(core.SPEC_ID)
    tasks_old = workspace.artifacts.latest(core.TASKS_ID)
    if spec_old is None or tasks_old is None:
        raise RuntimeError("S01 source artifacts missing")
    client, runtime = core._client(workspace, "s01-review")
    handoffs = HandoffRecorder(workspace.events)
    exit_code = None
    try:
        client.initialize()
        root_id = f"A:{core.RUN_ID}:OR:S01:FB"
        child_id = f"A:{core.RUN_ID}:DC:FB:01"
        root = runtime.start_root(agent_id=root_id)
        handoff_id = f"H:{core.RUN_ID}:S01:FB:01"
        handoffs.create(
            handoff_id=handoff_id,
            source=ParticipantRef(root_id, "orchestrator"),
            target=ParticipantRef(None, "decomposer"),
            intent="PROVIDE_FEEDBACK",
            purpose="Revise Specification and TaskList under S01 PENDING.",
            artifact_refs=[spec_old.as_ref(), tasks_old.as_ref()],
            context=make_context(
                context_id=f"CTX:{handoff_id}", summary=feedback["feedback"],
                source_refs=[],
            ),
        )
        specialist = runtime.dispatch_specialist(
            root_thread_id=root.thread_id, role_profile_id="decomposer",
            agent_id=child_id,
            prompt=f"""
Act only as the Core-V1 root Orchestrator. Dispatch exactly one Decomposer
specialist, wait for its result and relay it without rewriting.
S01 is still PENDING; do not approve or reject it.
HumanActor review feedback:
--- FEEDBACK ---
{feedback["feedback"]}
--- END FEEDBACK ---
Current Specification r{spec_old.revision}:
--- SPECIFICATION ---
{(core.ROOT / spec_old.ref).read_text(encoding="utf-8")}
--- END SPECIFICATION ---
Current TaskList r{tasks_old.revision}:
--- TASK LIST ---
{(core.ROOT / tasks_old.ref).read_text(encoding="utf-8")}
--- END TASK LIST ---
The Decomposer CHILD must return native JSON with the complete revised
specification_markdown and task_list_markdown. Never synthesize content.
Return exactly:
{{"specification_markdown":"...", "task_list_markdown":"..."}}
""".strip(),
            output_schema={
                "type": "object", "additionalProperties": False,
                "required": ["specification_markdown", "task_list_markdown"],
                "properties": {
                    "specification_markdown": {"type": "string", "minLength": 1},
                    "task_list_markdown": {"type": "string", "minLength": 1},
                },
            },
            timeout=600.0,
        )
        core._record_dispatch(handoffs, handoff_id=handoff_id,
                              dispatch=specialist, root_thread_id=root.thread_id)
        for artifact in (spec_old, tasks_old):
            core._observe(workspace, role="decomposer", agent_id=child_id,
                          artifact=artifact, source_kind="HANDOFF",
                          dispatch=specialist)
        if not specialist.child_final_evidence_ref:
            raise RuntimeError("Decomposer review lacks native child evidence")
        spec_text, tasks_text = declared_decomposition(specialist.child_final_text)
        if (sha256_bytes(_normalized(spec_text)) == spec_old.digest
                and sha256_bytes(_normalized(tasks_text)) == tasks_old.digest):
            raise RuntimeError("S01 feedback produced no material Artifact change")
        spec_new = publish_revision(
            workspace, spec_old, text=spec_text, stem="specification",
            agent_id=child_id, role="decomposer",
        )
        tasks_new = publish_revision(
            workspace, tasks_old, text=tasks_text, stem="task-list",
            agent_id=child_id, role="decomposer",
        )
        core._record_return(
            handoffs, handoff_id=f"{handoff_id}:RETURN",
            source=ParticipantRef(child_id, "decomposer"),
            target=ParticipantRef(root_id, "orchestrator"),
            purpose="Return revised S01 Artifacts.",
            refs=[spec_new.as_ref(), tasks_new.as_ref()],
            dispatch=specialist,
        )
        workspace.events.append(
            "DECOMPOSER_REVIEW_MATERIALIZED_FROM_NATIVE_CHILD", layer="audit",
            evidence_ref=specialist.child_final_evidence_ref,
            producer_thread_id=specialist.child_thread_id,
            artifact_refs=[spec_new.as_ref().to_dict(), tasks_new.as_ref().to_dict()],
        )
        _native_review_refresh(
            workspace, client, runtime, root.thread_id, "S01",
            [spec_new.as_ref(), tasks_new.as_ref()],
        )
    finally:
        exit_code = client.stop()
        runtime.append_normalized_runtime_events()
    result = core._write_conformance(workspace, "conformance-s01-review.json")
    print(f"{core.FEATURE_ID}_S01=PENDING_REVIEW_UPDATED")
    print("app_server_exit_code:", exit_code)
    print("critical_violations:", result["critical_violations"])
    return 0 if exit_code == 0 else 2


def remediate_s02(task_path: Path, target_repo: Path) -> int:
    workspace = RunWorkspace(core.ROOT, core.RUN_ID)
    feedback, _ = _check_gate_setup(workspace, "S02", task_path, target_repo,
                                    core.FEATURE_ID)
    spec = workspace.artifacts.latest(core.SPEC_ID)
    tasks = workspace.artifacts.latest(core.TASKS_ID)
    codebase = workspace.artifacts.latest(f"A:Codebase:{core.RUN_ID}")
    plans = [a for a in workspace.artifacts.all()
             if a.artifact_type == "TechnicalPlan"]
    ids = {a.artifact_id for a in plans}
    if len(ids) != 1 or None in (spec, tasks, codebase):
        raise RuntimeError("S02 requires one TechnicalPlan identity and S01 artifacts")
    old_plan = workspace.artifacts.latest(next(iter(ids)))
    old_map = workspace.artifacts.latest(core.MAP_ID)
    assert old_plan is not None
    next_revision = old_plan.revision + 1
    client, runtime = core._client(workspace, "s02-review")
    handoffs = HandoffRecorder(workspace.events)
    exit_code = None
    try:
        client.initialize()
        root_id = f"A:{core.RUN_ID}:OR:S02:FB"
        root = runtime.start_root(agent_id=root_id)
        architect_id = f"A:{core.RUN_ID}:AR:FB:01"
        h = f"H:{core.RUN_ID}:S02:FB:01"
        input_refs = [spec.as_ref(), tasks.as_ref(), old_plan.as_ref()]
        if old_map is not None:
            input_refs.append(old_map.as_ref())
        handoffs.create(
            handoff_id=h, source=ParticipantRef(root_id, "orchestrator"),
            target=ParticipantRef(None, "architect"), intent="PROVIDE_FEEDBACK",
            purpose="Revise TechnicalPlan under S02 PENDING.",
            artifact_refs=input_refs,
            context=make_context(
                context_id=f"CTX:{h}", summary=feedback["feedback"], source_refs=[],
            ),
        )
        architect = runtime.dispatch_specialist(
            root_thread_id=root.thread_id, role_profile_id="architect",
            agent_id=architect_id,
            prompt=f"""
Act only as the root Orchestrator. Dispatch exactly one Architect, await its
native result and relay its needs_explorer decision. No other subagent yet.
S02 is still PENDING. HumanActor feedback:
--- FEEDBACK ---
{feedback["feedback"]}
--- END FEEDBACK ---
Current Specification:
{(core.ROOT / spec.ref).read_text(encoding="utf-8")}
TaskList:
{(core.ROOT / tasks.ref).read_text(encoding="utf-8")}
Previous TechnicalPlan r{old_plan.revision} (identity {old_plan.artifact_id}):
{(core.ROOT / old_plan.ref).read_text(encoding="utf-8")}
Previous SystemMap (if available):
{(core.ROOT / old_map.ref).read_text(encoding="utf-8") if old_map else "(none)"}
The Architect CHILD must declare needs_explorer and exploration_scope.
When needs_explorer=false, it must also return artifact_id=
{old_plan.artifact_id}, artifact_type=TechnicalPlan, revision={next_revision},
technical_plan_markdown with a complete revised plan.
When needs_explorer=true, request a precise scope and do not claim a plan yet.
Do not invent a new TechnicalPlan identity. Do not modify the Codebase.
Root must relay the Architect choice faithfully.
Return exactly:
{{"needs_explorer":false,"exploration_scope":null,
  "technical_plan_markdown":"... or null"}}
""".strip(),
            output_schema={
                "type": "object", "additionalProperties": False,
                "required": ["needs_explorer", "exploration_scope",
                             "technical_plan_markdown"],
                "properties": {
                    "needs_explorer": {"type": "boolean"},
                    "exploration_scope": {"type": ["string", "null"]},
                    "technical_plan_markdown": {"type": ["string", "null"]},
                },
            },
            timeout=600.0,
        )
        core._record_dispatch(handoffs, handoff_id=h, dispatch=architect,
                              root_thread_id=root.thread_id)
        for art in input_refs:
            core._observe(workspace, role="architect", agent_id=architect_id,
                          artifact=art, source_kind="HANDOFF", dispatch=architect)
        if not architect.child_final_evidence_ref:
            raise RuntimeError("Architect feedback decision lacks native child evidence")
        relay = core._parse_json(architect.root_final_text)
        requires_explorer, scope = declared_exploration_choice(
            architect.child_final_text, expected_revision=next_revision,
            expected_artifact_id=old_plan.artifact_id,
        )
        if relay.get("needs_explorer") is not requires_explorer:
            raise RuntimeError("Root relayed an inconsistent Architect review choice")

        plan_source = architect
        plan_agent_id = architect_id
        system_map = old_map
        if requires_explorer:
            ex_id = f"A:{core.RUN_ID}:EX:FB:01"
            ex_h = f"H:{core.RUN_ID}:S02:FB:EX:01"
            handoffs.create(
                handoff_id=ex_h, source=ParticipantRef(architect_id, "architect"),
                target=ParticipantRef(None, "explorer"), intent="REQUEST_INFO",
                purpose=str(scope), artifact_refs=[codebase.as_ref()],
            )
            explorer = runtime.dispatch_specialist(
                root_thread_id=root.thread_id, role_profile_id="explorer",
                agent_id=ex_id,
                prompt=f"""
Act only as the root Orchestrator. Dispatch exactly one Explorer.
Explore only this Architect-requested Codebase scope:
{scope}
Target repository: {target_repo}
Specification:
{(core.ROOT / spec.ref).read_text(encoding="utf-8")}
Do not modify files. Explorer CHILD must return native JSON:
{{"system_map_markdown":"complete directed SystemMap"}}
Root must relay the native result without rewriting.
""".strip(),
                cwd=target_repo,
                output_schema={
                    "type": "object", "additionalProperties": False,
                    "required": ["system_map_markdown"],
                    "properties": {
                        "system_map_markdown": {"type": "string", "minLength": 1},
                    },
                },
                timeout=600.0,
            )
            core._record_dispatch(handoffs, handoff_id=ex_h, dispatch=explorer,
                                  root_thread_id=root.thread_id)
            core._observe(workspace, role="explorer", agent_id=ex_id,
                          artifact=codebase, source_kind="HANDOFF", dispatch=explorer)
            core._observe(workspace, role="explorer", agent_id=ex_id,
                          artifact=spec, source_kind="ARTIFACT_REGISTRY",
                          dispatch=explorer)
            if not explorer.child_final_evidence_ref:
                raise RuntimeError("Explorer review lacks native child evidence")
            native_map = core._parse_json(explorer.child_final_text)
            map_text = native_map.get("system_map_markdown")
            if not isinstance(map_text, str) or not map_text.strip():
                raise RuntimeError("Explorer did not produce revised SystemMap")
            if system_map is None:
                system_map = core._publish_text(
                    workspace, artifact_id=core.MAP_ID, artifact_type="SystemMap",
                    filename="system-map.md", text=map_text,
                    agent_id=ex_id, role="explorer",
                )
            else:
                system_map = publish_revision(
                    workspace, system_map, text=map_text, stem="system-map",
                    agent_id=ex_id, role="explorer",
                )
            architect2_id = f"A:{core.RUN_ID}:AR:FB:02"
            core._record_return(
                handoffs, handoff_id=f"{ex_h}:RETURN",
                source=ParticipantRef(ex_id, "explorer"),
                target=ParticipantRef(architect2_id, "architect"),
                purpose="Return revised directed SystemMap.",
                refs=[system_map.as_ref()], dispatch=explorer,
            )
            second_h = f"H:{core.RUN_ID}:S02:FB:AR:02"
            handoffs.create(
                handoff_id=second_h,
                source=ParticipantRef(root_id, "orchestrator"),
                target=ParticipantRef(None, "architect"),
                intent="PROVIDE_FEEDBACK",
                purpose="Complete revised TechnicalPlan using Explorer findings.",
                artifact_refs=[spec.as_ref(), tasks.as_ref(),
                               old_plan.as_ref(), system_map.as_ref()],
                context=make_context(
                    context_id=f"CTX:{second_h}", summary=feedback["feedback"],
                    source_refs=[],
                ),
            )
            architect2 = runtime.dispatch_specialist(
                root_thread_id=root.thread_id, role_profile_id="architect",
                agent_id=architect2_id,
                prompt=f"""
Act only as root Orchestrator. Dispatch exactly one Architect, await and relay.
S02 is still PENDING; the Architect requested updated Explorer evidence.
Human feedback:
{feedback["feedback"]}
Specification:
{(core.ROOT / spec.ref).read_text(encoding="utf-8")}
TaskList:
{(core.ROOT / tasks.ref).read_text(encoding="utf-8")}
Previous TechnicalPlan:
{(core.ROOT / old_plan.ref).read_text(encoding="utf-8")}
Revised SystemMap:
{(core.ROOT / system_map.ref).read_text(encoding="utf-8")}
Architect CHILD must declare the SAME artifact_id={old_plan.artifact_id},
artifact_type=TechnicalPlan, revision={next_revision}, and full revised
technical_plan_markdown. Root must not invent the artifact identity.
Return exactly: {{"technical_plan_markdown":"..."}}
""".strip(),
                output_schema={
                    "type": "object", "additionalProperties": False,
                    "required": ["technical_plan_markdown"],
                    "properties": {
                        "technical_plan_markdown": {"type": "string", "minLength": 1},
                    },
                },
                timeout=600.0,
            )
            core._record_dispatch(handoffs, handoff_id=second_h,
                                  dispatch=architect2, root_thread_id=root.thread_id)
            for artifact in (spec, tasks, old_plan, system_map):
                core._observe(workspace, role="architect",
                              agent_id=architect2_id, artifact=artifact,
                              source_kind="HANDOFF", dispatch=architect2)
            plan_source, plan_agent_id = architect2, architect2_id

        if not plan_source.child_final_evidence_ref:
            raise RuntimeError("Revised TechnicalPlan has no native child evidence")
        declared_id, declared_revision, plan_text = declared_plan(
            plan_source.child_final_text, expected_revision=next_revision,
            expected_artifact_id=old_plan.artifact_id,
        )
        if sha256_bytes(_normalized(plan_text)) == old_plan.digest:
            raise RuntimeError("S02 feedback did not materially revise TechnicalPlan")
        plan = publish_revision(
            workspace, old_plan, text=plan_text, stem="technical-plan",
            agent_id=plan_agent_id, role="architect",
        )
        if plan.artifact_id != declared_id or plan.revision != declared_revision:
            raise RuntimeError("Published TechnicalPlan mismatches native declaration")
        workspace.events.append(
            "REVISED_TECHNICAL_PLAN_DECLARED_IN_NATIVE_CHILD_RESULT", layer="audit",
            evidence_ref=plan_source.child_final_evidence_ref,
            child_thread_id=plan_source.child_thread_id,
            artifact_ref=plan.as_ref().to_dict(),
        )
        returned = [plan.as_ref()]
        if system_map is not None:
            returned.append(system_map.as_ref())
        core._record_return(
            handoffs, handoff_id=f"{h}:RETURN",
            source=ParticipantRef(plan_agent_id, "architect"),
            target=ParticipantRef(root_id, "orchestrator"),
            purpose="Return revised TechnicalPlan and optional SystemMap.",
            refs=returned, dispatch=plan_source,
        )
        review = [spec.as_ref(), plan.as_ref()]
        if system_map is not None:
            review.append(system_map.as_ref())
        _native_review_refresh(
            workspace, client, runtime, root.thread_id, "S02",
            review, context_refs=[tasks.as_ref()],
        )
    finally:
        exit_code = client.stop()
        runtime.append_normalized_runtime_events()
    result = core._write_conformance(workspace, "conformance-s02-review.json")
    print(f"{core.FEATURE_ID}_S02=PENDING_REVIEW_UPDATED")
    print("app_server_exit_code:", exit_code)
    print("critical_violations:", result["critical_violations"])
    return 0 if exit_code == 0 else 2


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Apply optional PIM S01/S02 feedback to published Artifacts."
    )
    parser.add_argument("--gate", required=True, choices=["S01", "S02"])
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--feature-id", required=True)
    parser.add_argument("--task", required=True)
    parser.add_argument("--target-repo", required=True)
    args = parser.parse_args()
    core.configure_run(args.run_id, args.feature_id)
    task_path, target_repo = Path(args.task).resolve(), Path(args.target_repo).resolve()
    if args.gate == "S01":
        return remediate_s01(task_path, target_repo)
    return remediate_s02(task_path, target_repo)


if __name__ == "__main__":
    raise SystemExit(main())
