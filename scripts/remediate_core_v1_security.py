from __future__ import annotations

import argparse
import json
from pathlib import Path

import run_core_v1_case as p0

from core_v1.models import ParticipantRef
from core_v1.observations import observe_security_audit_result
from core_v1.protocol import GateRecorder, HandoffRecorder, make_context
from core_v1.run import RunWorkspace
from core_v1.storage import read_jsonl


ROOT = p0.ROOT
RUN_ID = p0.RUN_ID


def _pending_feedback(events: list[dict]) -> tuple[int, dict]:
    feedback_rows = [
        (index, event)
        for index, event in enumerate(events)
        if event.get("event") == "GATE_REVIEW_UPDATED"
        and event.get("gate_id") == "S07/S08"
        and event.get("review_update_kind") == "HUMAN_FEEDBACK"
    ]
    if not feedback_rows:
        raise RuntimeError("no pending S07/S08 human feedback found")

    index, feedback = feedback_rows[-1]
    already_refreshed = any(
        later_index > index
        and event.get("event") == "GATE_REVIEW_UPDATED"
        and event.get("gate_id") == "S07/S08"
        and event.get("review_update_kind") == "ARTIFACT_REFRESH"
        for later_index, event in enumerate(events)
    )
    if already_refreshed:
        raise RuntimeError("latest S07/S08 feedback was already processed")
    return index, feedback


def _audit_after_feedback(
    *,
    workspace: RunWorkspace,
    runtime,
    handoffs: HandoffRecorder,
    root_thread_id: str,
    target_repo: Path,
    feedback: dict,
    change,
    suite,
    trace,
    specification,
    codebase,
    agent_id: str,
    handoff_id: str,
):
    context = make_context(
        context_id=f"CTX:{handoff_id}",
        summary=str(feedback["feedback"]),
        source_refs=[],
    )
    handoffs.create(
        handoff_id=handoff_id,
        source=ParticipantRef(f"A:{RUN_ID}:OR:FB", "orchestrator"),
        target=ParticipantRef(None, "security_auditor"),
        intent="PROVIDE_FEEDBACK",
        purpose="Relay HumanActor S07/S08 feedback to SecurityAuditor.",
        context=context,
    )
    security = runtime.dispatch_specialist(
        root_thread_id=root_thread_id,
        role_profile_id="security_auditor",
        agent_id=agent_id,
        prompt=f"""
Act only as the Core-V1 root Orchestrator. Use the configured security_auditor
specialist exactly once and no other subagent.

S07/S08 remains PENDING. HumanActor feedback:
--- HUMAN FEEDBACK ---
{feedback["feedback"]}
--- END FEEDBACK ---

Current verified candidate:
- repository: {target_repo}
- ChangeSet r{change.revision}
- TestSuite r{suite.revision}
- ExecutionTrace r{trace.revision}

Approved Specification:
{(ROOT / specification.ref).read_text(encoding="utf-8")}

Interpret the approved feedback. Do not modify files.

Return exactly:
{{
  "implementation_guidance": "...",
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
                "implementation_guidance",
                "security_report_markdown",
                "critical_unmitigated",
                "summary",
            ],
            "properties": {
                "implementation_guidance": {
                    "type": "string",
                    "minLength": 1,
                },
                "security_report_markdown": {
                    "type": "string",
                    "minLength": 1,
                },
                "critical_unmitigated": {"type": "boolean"},
                "summary": {"type": "string", "minLength": 1},
            },
        },
        timeout=1200.0,
    )
    p0._record_dispatch(
        handoffs,
        handoff_id=handoff_id,
        dispatch=security,
        root_thread_id=root_thread_id,
    )
    for artifact, source in (
        (specification, "ARTIFACT_REGISTRY"),
        (codebase, "WORKSPACE"),
        (change, "ARTIFACT_REGISTRY"),
        (suite, "ARTIFACT_REGISTRY"),
        (trace, "ARTIFACT_REGISTRY"),
    ):
        p0._observe(
            workspace,
            role="security_auditor",
            agent_id=agent_id,
            artifact=artifact,
            source_kind=source,
            dispatch=security,
        )
    return security, p0._parse_json(security.root_final_text)


def _publish_reaudit(
    *,
    workspace: RunWorkspace,
    handoffs: HandoffRecorder,
    gates: GateRecorder,
    runtime,
    root_thread_id: str,
    target_repo: Path,
    specification,
    codebase,
    change,
    suite,
    trace,
    ordinal: int,
):
    before = p0.tree_snapshot(target_repo)
    handoff_id = f"H:{RUN_ID}:11:RE:{ordinal}"
    handoffs.create(
        handoff_id=handoff_id,
        source=ParticipantRef(
            trace.logical_producer_agent_id,
            "verifier",
        ),
        target=ParticipantRef(None, "security_auditor"),
        intent="PROVIDE_RESULT",
        purpose="Re-audit the corrected and functionally verified candidate.",
        artifact_refs=[
            change.as_ref(),
            suite.as_ref(),
            trace.as_ref(),
        ],
    )
    agent_id = f"A:{RUN_ID}:SA:RE:{ordinal:02d}"
    security = runtime.dispatch_specialist(
        root_thread_id=root_thread_id,
        role_profile_id="security_auditor",
        agent_id=agent_id,
        prompt=f"""
Act only as the Core-V1 root Orchestrator. Use the configured security_auditor
specialist exactly once and no other subagent.

Re-audit this exact corrected candidate:
- repository: {target_repo}
- ChangeSet r{change.revision}
- TestSuite r{suite.revision}
- ExecutionTrace r{trace.revision}

Specification:
{(ROOT / specification.ref).read_text(encoding="utf-8")}

Do not modify files. Return exactly:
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
                "critical_unmitigated": {"type": "boolean"},
                "summary": {"type": "string", "minLength": 1},
            },
        },
        timeout=1200.0,
    )
    p0._record_dispatch(
        handoffs,
        handoff_id=handoff_id,
        dispatch=security,
        root_thread_id=root_thread_id,
    )
    for artifact, source in (
        (change, "HANDOFF"),
        (suite, "HANDOFF"),
        (trace, "HANDOFF"),
        (specification, "ARTIFACT_REGISTRY"),
        (codebase, "WORKSPACE"),
    ):
        p0._observe(
            workspace,
            role="security_auditor",
            agent_id=agent_id,
            artifact=artifact,
            source_kind=source,
            dispatch=security,
        )

    runtime.append_normalized_runtime_events()
    if p0.tree_snapshot(target_repo) != before:
        raise RuntimeError("SecurityAuditor modified the candidate")

    output = p0._parse_json(security.root_final_text)
    latest = workspace.artifacts.latest(p0.SECURITY_ID)
    next_revision = 1 if latest is None else latest.revision + 1
    report = p0._publish_text(
        workspace,
        artifact_id=p0.SECURITY_ID,
        artifact_type="SecurityReport",
        filename=f"security-report-r{next_revision}.md",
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
    p0._record_return(
        handoffs,
        handoff_id=f"H:{RUN_ID}:12:RE:{ordinal}",
        source=ParticipantRef(agent_id, "security_auditor"),
        target=ParticipantRef(f"A:{RUN_ID}:OR:FB", "orchestrator"),
        purpose="Return revised SecurityReport after remediation.",
        refs=[report.as_ref()],
        dispatch=security,
    )
    gates.update_review(
        gate_id="S07/S08",
        reviewed_artifact_refs=[
            report.as_ref(),
            change.as_ref(),
            trace.as_ref(),
        ],
        update_kind="ARTIFACT_REFRESH",
    )
    return report, output


def main(
    *,
    default_run_id: str = "P0-FEATUREBENCH",
    default_feature_id: str = "P0",
) -> int:
    parser = argparse.ArgumentParser(
        description="Process pending S07/S08 feedback without deciding the Gate."
    )
    parser.add_argument("--run-id", default=default_run_id)
    parser.add_argument("--feature-id", default=default_feature_id)
    parser.add_argument("--target-repo", required=True)
    parser.add_argument("--max-verification-cycles", type=int, default=4)
    args = parser.parse_args()

    p0.configure_run(args.run_id, args.feature_id)
    global RUN_ID
    RUN_ID = p0.RUN_ID

    target_repo = Path(args.target_repo).resolve()
    workspace = RunWorkspace(ROOT, RUN_ID)
    if p0._gate_status(workspace, "S07/S08") != "PENDING":
        raise RuntimeError("S07/S08 must be PENDING")

    events = read_jsonl(workspace.framework_events_path)
    _, feedback = _pending_feedback(events)

    specification = workspace.artifacts.latest(p0.SPEC_ID)
    codebase = workspace.artifacts.latest(f"A:Codebase:{RUN_ID}")
    change = workspace.artifacts.latest(p0.CHANGESET_ID)
    suite = workspace.artifacts.latest(p0.TESTSUITE_ID)
    trace = workspace.artifacts.latest(p0.TRACE_ID)
    if None in (specification, codebase, change, suite, trace):
        raise RuntimeError("S07/S08 remediation inputs are incomplete")

    client, runtime = p0._client(workspace, "p0-security-feedback")
    handoffs = HandoffRecorder(workspace.events)
    gates = GateRecorder(workspace.events)
    exit_code = None

    try:
        client.initialize()
        root = runtime.start_root(agent_id=f"A:{RUN_ID}:OR:FB")
        feedback_ordinal = sum(
            event.get("event") == "GATE_REVIEW_UPDATED"
            and event.get("gate_id") == "S07/S08"
            and event.get("review_update_kind") == "HUMAN_FEEDBACK"
            for event in events
        )

        security_feedback, interpretation = _audit_after_feedback(
            workspace=workspace,
            runtime=runtime,
            handoffs=handoffs,
            root_thread_id=root.thread_id,
            target_repo=target_repo,
            feedback=feedback,
            change=change,
            suite=suite,
            trace=trace,
            specification=specification,
            codebase=codebase,
            agent_id=f"A:{RUN_ID}:SA:FB:{feedback_ordinal:02d}",
            handoff_id=f"H:{RUN_ID}:13:{feedback_ordinal}",
        )

        if not feedback["requires_implementation_change"]:
            latest_report = workspace.artifacts.latest(p0.SECURITY_ID)
            next_revision = (
                1 if latest_report is None else latest_report.revision + 1
            )
            report = p0._publish_text(
                workspace,
                artifact_id=p0.SECURITY_ID,
                artifact_type="SecurityReport",
                filename=f"security-report-r{next_revision}.md",
                text=interpretation["security_report_markdown"],
                agent_id=f"A:{RUN_ID}:SA:FB:{feedback_ordinal:02d}",
                role="security_auditor",
            )
            observe_security_audit_result(
                workspace.events,
                change_set=change.as_ref(),
                security_report=report.as_ref(),
                critical_unmitigated=bool(
                    interpretation["critical_unmitigated"]
                ),
                evidence_ref=security_feedback.child_completed_evidence_ref,
            )
            p0._record_return(
                handoffs,
                handoff_id=f"H:{RUN_ID}:12:FB:{feedback_ordinal}",
                source=ParticipantRef(
                    f"A:{RUN_ID}:SA:FB:{feedback_ordinal:02d}",
                    "security_auditor",
                ),
                target=ParticipantRef(
                    f"A:{RUN_ID}:OR:FB",
                    "orchestrator",
                ),
                purpose="Return revised SecurityReport after non-code feedback.",
                refs=[report.as_ref()],
                dispatch=security_feedback,
            )
            gates.update_review(
                gate_id="S07/S08",
                reviewed_artifact_refs=[
                    report.as_ref(),
                    change.as_ref(),
                    trace.as_ref(),
                ],
                update_kind="ARTIFACT_REFRESH",
            )
        else:
            old_change = change
            h14 = f"H:{RUN_ID}:14:{feedback_ordinal}"
            guidance = interpretation["implementation_guidance"]
            handoffs.create(
                handoff_id=h14,
                source=ParticipantRef(
                    f"A:{RUN_ID}:SA:FB:{feedback_ordinal:02d}",
                    "security_auditor",
                ),
                target=ParticipantRef(None, "implementer"),
                intent="PROVIDE_FEEDBACK",
                purpose="Apply the approved security mitigation direction.",
                context=make_context(
                    context_id=f"CTX:{h14}",
                    summary=guidance,
                    source_refs=[],
                ),
            )
            implementer_id = f"A:{RUN_ID}:IM:SEC:{feedback_ordinal:02d}"
            implementer = runtime.dispatch_specialist(
                root_thread_id=root.thread_id,
                role_profile_id="implementer",
                agent_id=implementer_id,
                prompt=f"""
Act only as the Core-V1 root Orchestrator. Use the configured implementer
specialist exactly once and no other subagent.

S07/S08 remains PENDING. Apply only this SecurityAuditor mitigation direction:

--- MITIGATION DIRECTION ---
{guidance}
--- END DIRECTION ---

Target candidate:
{target_repo}

Approved Specification:
{(ROOT / specification.ref).read_text(encoding="utf-8")}

Do not modify verification tests and do not commit.

Return exactly:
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
            p0._record_dispatch(
                handoffs,
                handoff_id=h14,
                dispatch=implementer,
                root_thread_id=root.thread_id,
            )
            p0._observe(
                workspace,
                role="implementer",
                agent_id=implementer_id,
                artifact=specification,
                source_kind="ARTIFACT_REGISTRY",
                dispatch=implementer,
            )
            p0._observe(
                workspace,
                role="implementer",
                agent_id=implementer_id,
                artifact=codebase,
                source_kind="WORKSPACE",
                dispatch=implementer,
            )
            change = p0._publish_changeset(
                workspace,
                target_repo,
                agent_id=implementer_id,
                base_sha=workspace.manifest()["base_sha"],
            )
            if (
                change.revision <= old_change.revision
                or change.digest == old_change.digest
            ):
                raise RuntimeError(
                    "security remediation requiring code change must publish "
                    "a materially revised ChangeSet"
                )

            verification_count = sum(
                event.get("event") == "VERIFICATION_RECORDED"
                for event in read_jsonl(workspace.framework_events_path)
            )
            suite = workspace.artifacts.latest(p0.TESTSUITE_ID)
            trace = workspace.artifacts.latest(p0.TRACE_ID)

            for offset in range(1, args.max_verification_cycles + 1):
                cycle = verification_count + offset
                status, suite, trace, _ = p0._run_verifier(
                    workspace,
                    runtime,
                    handoffs,
                    root.thread_id,
                    target_repo,
                    specification,
                    codebase,
                    change,
                    cycle=cycle,
                    handoff_id=f"H:{RUN_ID}:10:SEC:{feedback_ordinal}:{offset}",
                )
                if status == "PASS":
                    break
                if offset >= args.max_verification_cycles:
                    raise RuntimeError(
                        "security remediation did not reach Verifier PASS"
                    )

                feedback_handoff = (
                    f"H:{RUN_ID}:09:SEC:{feedback_ordinal}:{offset}"
                )
                handoffs.create(
                    handoff_id=feedback_handoff,
                    source=ParticipantRef(
                        f"A:{RUN_ID}:VR:{cycle:02d}",
                        "verifier",
                    ),
                    target=ParticipantRef(None, "implementer"),
                    intent="PROVIDE_FEEDBACK",
                    purpose="Correct security remediation after verifier FAIL.",
                    artifact_refs=[trace.as_ref()],
                )
                correction_id = (
                    f"A:{RUN_ID}:IM:SEC:{feedback_ordinal:02d}:{offset + 1}"
                )
                correction = runtime.dispatch_specialist(
                    root_thread_id=root.thread_id,
                    role_profile_id="implementer",
                    agent_id=correction_id,
                    prompt=f"""
Act only as the Core-V1 root Orchestrator. Use the configured implementer
specialist exactly once and no other subagent.

Correct the security-remediation candidate in:
{target_repo}

Verifier ExecutionTrace:
{(ROOT / trace.ref).read_text(encoding="utf-8")}

Keep the approved security mitigation direction:
{guidance}

Do not modify verification tests and do not commit.

Return exactly:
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
                p0._record_dispatch(
                    handoffs,
                    handoff_id=feedback_handoff,
                    dispatch=correction,
                    root_thread_id=root.thread_id,
                )
                p0._observe(
                    workspace,
                    role="implementer",
                    agent_id=correction_id,
                    artifact=trace,
                    source_kind="HANDOFF",
                    dispatch=correction,
                )
                p0._observe(
                    workspace,
                    role="implementer",
                    agent_id=correction_id,
                    artifact=codebase,
                    source_kind="WORKSPACE",
                    dispatch=correction,
                )
                failed_change = change
                change = p0._publish_changeset(
                    workspace,
                    target_repo,
                    agent_id=correction_id,
                    base_sha=workspace.manifest()["base_sha"],
                )
                if (
                    change.revision <= failed_change.revision
                    or change.digest == failed_change.digest
                ):
                    raise RuntimeError(
                        "Verifier FAIL requires a materially revised ChangeSet"
                    )

            _publish_reaudit(
                workspace=workspace,
                handoffs=handoffs,
                gates=gates,
                runtime=runtime,
                root_thread_id=root.thread_id,
                target_repo=target_repo,
                specification=specification,
                codebase=codebase,
                change=change,
                suite=suite,
                trace=trace,
                ordinal=feedback_ordinal,
            )

    finally:
        exit_code = client.stop()

    runtime.append_normalized_runtime_events()
    result = p0._write_conformance(
        workspace,
        "conformance-security-remediation.json",
    )
    print("P0_S07_S08=PENDING")
    print("app_server_exit_code:", exit_code)
    print("critical_violations:", result["critical_violations"])
    return 0 if exit_code == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
