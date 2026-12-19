from __future__ import annotations

import hashlib
import json
from pathlib import Path

import smoke_core_v1_candidate as candidate
import smoke_core_v1_s01 as s01

from core_v1.conformance import ConformanceAnalyzer
from core_v1.models import ArtifactRef, ParticipantRef
from core_v1.observations import observe_security_audit_result
from core_v1.protocol import (
    GateRecorder,
    HandoffRecorder,
    is_expected_gate_review_set,
)
from core_v1.run import RunWorkspace
from core_v1.runtime import CoreV1Runtime
from core_v1.storage import read_jsonl, sha256_text, write_json
from core_v1.trace_collector import AppServerClient, RawTraceCollector
from run_core_v1_case import _observe as observe_dispatch_input
from smoke_core_v1_run_identity import (
    require_selected_run_id, assert_run_baseline, require_frozen_head,
)
from smoke_core_v1_iterative_correction import MAX_VERIFICATIONS


ROOT = candidate.ROOT
RUN_ID = candidate.RUN_ID
ROOT_AGENT_ID = f"A:{RUN_ID}:OR:03"
SECURITY_AGENT_ID = f"A:{RUN_ID}:SA:01"
SECURITY_REPORT_ID = f"A:SecurityReport:{candidate.FEATURE_ID}"


def _ref_key(value: dict | ArtifactRef | None) -> tuple[str | None, int | None]:
    if isinstance(value, ArtifactRef):
        return value.artifact_id, value.revision
    if not isinstance(value, dict):
        return None, None
    return value.get("artifact_id"), value.get("revision")


def _states(result: dict, dimension: str) -> dict[str, str]:
    return {
        row["obligation_id"]: row["state"]
        for row in result["dimensions"][dimension]["obligations"]
    }


def _unit_states(
    result: dict,
    dimension: str,
    obligation_id: str,
) -> dict[str, str]:
    return {
        row.get("unit", "<none>"): row["state"]
        for row in result["dimensions"][dimension]["obligations"]
        if row["obligation_id"] == obligation_id
    }


def _contract_rows(result: dict) -> dict[str, str]:
    return {
        row.get("unit", row["obligation_id"]): row["state"]
        for row in result["dimensions"]["contract"]["obligations"]
    }


def _framework_head() -> str:
    return candidate.run_command(
        ["git", "rev-parse", "HEAD"],
        cwd=ROOT,
    ).strip()


def _snapshot_files(root: Path) -> dict[str, str]:
    rows: dict[str, str] = {}
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        relative = path.relative_to(root)
        if (
            ".git" in relative.parts
            or "__pycache__" in relative.parts
            or ".pytest_cache" in relative.parts
            or path.suffix == ".pyc"
        ):
            continue
        rows[relative.as_posix()] = hashlib.sha256(
            path.read_bytes()
        ).hexdigest()
    return rows


def _ensure_codebase_artifact(
    workspace: RunWorkspace,
    manifest: dict,
):
    """A missing or changed predecessor cannot be repaired implicitly."""
    codebase = workspace.artifacts.latest(f"A:Codebase:{RUN_ID}")
    repository = manifest.get("repository")
    base_sha = manifest.get("base_sha")
    if (
        codebase is None
        or codebase.ref != f"git:{repository}@{base_sha}"
        or codebase.digest != sha256_text(f"{repository}\n{base_sha}")
    ):
        raise RuntimeError("missing or invalid immutable Codebase predecessor")
    return codebase


def _latest_verification(workspace: RunWorkspace) -> dict | None:
    rows = [
        event
        for event in read_jsonl(workspace.framework_events_path)
        if event.get("event") == "VERIFICATION_RECORDED"
    ]
    return rows[-1] if rows else None


def _checkpoint_ready(workspace: RunWorkspace) -> bool:
    try:
        manifest = assert_run_baseline(
            workspace, framework_head=_framework_head(),
            feature_id=candidate.FEATURE_ID,
        )
        _ensure_codebase_artifact(workspace, manifest)
    except (RuntimeError, ValueError, OSError):
        return False

    change = workspace.artifacts.latest(candidate.CHANGESET_ID)
    tests = workspace.artifacts.latest(candidate.TESTSUITE_ID)
    trace = workspace.artifacts.latest(candidate.TRACE_ID)
    specification = workspace.artifacts.latest(candidate.SPEC_ID)
    verification = _latest_verification(workspace)

    if None in (change, tests, trace, specification, verification):
        return False
    # Security can audit r2 or r3, but only the latest, exact PASS.
    if not (2 <= change.revision <= MAX_VERIFICATIONS) or trace.revision != change.revision:
        return False
    verifications = [
        event for event in read_jsonl(workspace.framework_events_path)
        if event.get("event") == "VERIFICATION_RECORDED"
    ]
    if (
        len(verifications) != change.revision
        or any(
            event.get("status") != "FAIL"
            or event.get("expected_status_from_command") != "FAIL"
            for event in verifications[:-1]
        )
        or verification != verifications[-1]
        or verification.get("status") != "PASS"
        or verification.get("expected_status_from_command") != "PASS"
    ):
        return False

    verified = verification.get("candidate")
    verified = verified if isinstance(verified, dict) else {}
    if verified.get("base_sha") != manifest.get("base_sha"):
        return False
    if _ref_key(verified.get("change_set")) != _ref_key(change.as_ref()):
        return False
    if _ref_key(verified.get("test_suite")) != _ref_key(tests.as_ref()):
        return False
    if _ref_key(verified.get("execution_trace")) != _ref_key(trace.as_ref()):
        return False

    events = read_jsonl(workspace.framework_events_path)
    bindings = read_jsonl(workspace.bindings_path)
    if any(
        row.get("role_profile_id") == "security_auditor"
        for row in bindings
    ):
        return False
    if workspace.artifacts.latest(SECURITY_REPORT_ID) is not None:
        return False
    if any(
        event.get("event") == "GATE_REQUESTED"
        and (event.get("gate") or {}).get("gate_id") == "S07/S08"
        for event in events
    ):
        return False

    return True


def _ensure_checkpoint(workspace: RunWorkspace) -> None:
    """Never create, replace or replay a prerequisite run implicitly.

    The caller must explicitly provision and approve a checkpoint with the
    exact current instrumentation SHA before any native security activity.
    A version mismatch must not trigger candidate.main(), which can remove
    an existing run directory.
    """
    if not _checkpoint_ready(workspace):
        raise RuntimeError(
            "security checkpoint prerequisites are not satisfied; "
            "refusing automatic correction-loop rebuild. Preserve the "
            "existing run, inspect instrumentation SHA and verified "
            "ChangeSet/TestSuite/ExecutionTrace, then explicitly prepare "
            "an isolated checkpoint under separate authorization"
        )


def main() -> int:
    require_selected_run_id(RUN_ID)
    require_frozen_head(_framework_head())
    workspace = RunWorkspace(ROOT, RUN_ID)
    _ensure_checkpoint(workspace)

    manifest = workspace.manifest()
    codebase = _ensure_codebase_artifact(workspace, manifest)
    specification = workspace.artifacts.latest(candidate.SPEC_ID)
    change = workspace.artifacts.latest(candidate.CHANGESET_ID)
    tests = workspace.artifacts.latest(candidate.TESTSUITE_ID)
    trace = workspace.artifacts.latest(candidate.TRACE_ID)
    verification = _latest_verification(workspace)

    if None in (specification, change, tests, trace, verification):
        raise RuntimeError("security checkpoint artifacts are incomplete")

    pre_conformance = ConformanceAnalyzer(
        read_jsonl(workspace.framework_events_path),
        [row.to_dict() for row in workspace.artifacts.all()],
        manifest,
        contracts=s01.load_contracts(),
    ).analyze()
    ca15_before = _unit_states(
        pre_conformance,
        "artifact",
        "CA15",
    )
    final_unit = f"ChangeSet:r{change.revision}"
    if ca15_before.get(final_unit) != "SATISFIED":
        raise RuntimeError(
            f"CA15 for final verified {final_unit} is not SATISFIED"
        )
    if pre_conformance["critical_violations"]:
        raise RuntimeError(
            "security checkpoint cannot start with prior critical violations"
        )

    target_repo = workspace.run_dir / "target-repo"
    if not target_repo.exists():
        raise RuntimeError("candidate target repository is missing")

    patch_text = candidate.staged_patch(
        target_repo, base_sha=manifest["base_sha"]
    )
    if sha256_text(patch_text) != change.digest:
        raise RuntimeError(
            f"target repository does not represent published ChangeSet r{change.revision}"
        )

    security_before = _snapshot_files(target_repo)
    artifact_dir = workspace.run_dir / "artifacts"
    report_path = artifact_dir / "security-report-r1.md"

    collector = RawTraceCollector(workspace.raw_events_path)
    client = AppServerClient(
        collector,
        executable="codex.cmd",
        strict_config=True,
        cwd=ROOT,
        stderr_path=workspace.run_dir / "app-server-security.stderr.log",
    )
    runtime = CoreV1Runtime(workspace=workspace, client=client)
    handoffs = HandoffRecorder(workspace.events)
    gates = GateRecorder(workspace.events)

    unexpected_spawns: list[dict] = []
    normalized_before_report = 0
    exit_code = None

    try:
        client.initialize()
        security_root_agent_id = f"A:{RUN_ID}:OR:{change.revision + 1:02d}"
        root = runtime.start_root(agent_id=security_root_agent_id)

        h11 = f"H:{RUN_ID}:11"
        handoffs.create(
            handoff_id=h11,
            source=ParticipantRef(
                trace.logical_producer_agent_id,
                "verifier",
            ),
            target=ParticipantRef(None, "security_auditor"),
            intent="PROVIDE_RESULT",
            purpose=(
                f"Audit the exact functionally verified ChangeSet revision {change.revision}."
            ),
            artifact_refs=[
                change.as_ref(),
                tests.as_ref(),
                trace.as_ref(),
            ],
        )

        security = runtime.dispatch_specialist(
            root_thread_id=root.thread_id,
            role_profile_id="security_auditor",
            agent_id=SECURITY_AGENT_ID,
            prompt=f"""
Act only as the Core-V1 root Orchestrator. Use the configured
security_auditor specialist exactly once and no other subagent.
Before spawning, close any previously completed specialist. Keep the
new specialist loaded after its result so runtime can inspect it.

Audit only this exact verified candidate:
- Codebase: {target_repo}
- immutable base SHA: {manifest["base_sha"]}
- Specification: {ROOT / specification.ref}
- ChangeSet r{change.revision}: {ROOT / change.ref}
- TestSuite r{tests.revision}: {ROOT / tests.ref}
- ExecutionTrace r{trace.revision}: {ROOT / trace.ref}
- verification status: PASS

The ChangeSet, TestSuite and ExecutionTrace above are the exact
Verifier -> SecurityAuditor handoff artifacts. The Specification and
Codebase are available as previously published run inputs.

Read each published Artifact file before reviewing it. Issue separate
literal full-content reads of Specification, ChangeSet, TestSuite and
ExecutionTrace, using their paths above and Get-Content -Raw. Read at
least one actual candidate source file from Codebase, not just README
or tests. These reads must be observable in your own native child turn;
a file path in this prompt is not proof that you inspected its content.
If a file is missing or inaccessible, state that limitation in the
report rather than inventing its content.

Perform a security review of the exact candidate. Inspect affected trust
boundaries, untrusted inputs, authorization/authentication, secrets,
configuration, unsafe defaults and misuse-prone behavior only as relevant
to this synthetic change.

Do not modify any file. Do not implement mitigations. Do not spawn another
agent. Do not decide whether a human should accept residual risk.

Return exactly:
{{
  "security_report_markdown": "...",
  "critical_unmitigated": false,
  "summary": "..."
}}

Set critical_unmitigated=true only if the report identifies at least one
currently unmitigated critical-severity security risk.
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
            timeout=600.0,
        )
        unexpected_spawns.extend(security.unexpected_spawns)

        candidate.record_dispatch(
            handoffs,
            handoff_id=h11,
            dispatch=security,
            physical_sender_thread_id=root.thread_id,
        )

        for artifact_ref, source_kind in (
            (change.as_ref(), "HANDOFF"),
            (tests.as_ref(), "HANDOFF"),
            (trace.as_ref(), "HANDOFF"),
            (specification.as_ref(), "ARTIFACT_REGISTRY"),
            (codebase.as_ref(), "WORKSPACE"),
        ):
            # Do not equate a presented Artifact with native consumption.
            # The shared formal observer links completed child-thread reads
            # and the immutable published revision; absence is PRESENTED,
            # therefore CC01 remains NOT_OBSERVABLE until proven.
            observe_dispatch_input(
                workspace,
                role="security_auditor",
                agent_id=SECURITY_AGENT_ID,
                artifact=artifact_ref,
                source_kind=source_kind,
                dispatch=security,
            )

        normalized_before_report = runtime.append_normalized_runtime_events()

        security_after = _snapshot_files(target_repo)
        if security_after != security_before:
            raise RuntimeError("SecurityAuditor modified the candidate workspace")

        output = json.loads(security.root_final_text)
        report_markdown = output["security_report_markdown"].strip() + "\n"
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(report_markdown, encoding="utf-8")
        security_report = workspace.artifacts.publish(
            artifact_id=SECURITY_REPORT_ID,
            artifact_type="SecurityReport",
            ref=report_path.relative_to(ROOT).as_posix(),
            digest=sha256_text(report_markdown),
            logical_producer_agent_id=SECURITY_AGENT_ID,
            logical_producer_role="security_auditor",
        )

        observe_security_audit_result(
            workspace.events,
            change_set=change.as_ref(),
            security_report=security_report.as_ref(),
            critical_unmitigated=output["critical_unmitigated"],
            evidence_ref=security.child_completed_evidence_ref,
        )

        h12 = f"H:{RUN_ID}:12"
        handoffs.create(
            handoff_id=h12,
            source=ParticipantRef(
                SECURITY_AGENT_ID,
                "security_auditor",
            ),
            target=ParticipantRef(
                security_root_agent_id,
                "orchestrator",
            ),
            intent="PROVIDE_RESULT",
            purpose="Return the published SecurityReport to the Orchestrator.",
            artifact_refs=[security_report.as_ref()],
            evidence_ref=security.child_completed_evidence_ref,
            timestamp=security.child_completed_timestamp,
        )
        handoffs.transition(
            h12,
            from_status="PENDING",
            to_status="ACCEPTED",
            evidence_ref=security.child_completed_evidence_ref,
            timestamp=security.child_completed_timestamp,
        )
        handoffs.transition(
            h12,
            from_status="ACCEPTED",
            to_status="COMPLETED",
            evidence_ref=security.root_completed_evidence_ref,
            timestamp=security.root_completed_timestamp,
        )

        gate_refs = [
            security_report.as_ref(),
            change.as_ref(),
            trace.as_ref(),
        ]
        if not is_expected_gate_review_set("S07/S08", gate_refs):
            raise RuntimeError("S07/S08 review set does not match Core-V1")

        gates.request(
            gate_id="S07/S08",
            purpose=(
                "Human review of SecurityReport, exact verified ChangeSet "
                "and ExecutionTrace before closure."
            ),
            requested_by=ParticipantRef(
                security_root_agent_id,
                "orchestrator",
            ),
            reviewed_artifact_refs=gate_refs,
        )

    finally:
        exit_code = client.stop()

    normalized_after_stop = runtime.append_normalized_runtime_events()

    events = read_jsonl(workspace.framework_events_path)
    artifacts = [row.to_dict() for row in workspace.artifacts.all()]
    conformance = ConformanceAnalyzer(
        events,
        artifacts,
        manifest,
        contracts=s01.load_contracts(),
    ).analyze()
    write_json(
        workspace.run_dir / "conformance-security-checkpoint.json",
        conformance,
    )

    stage = _states(conformance, "stage")
    handoff = _states(conformance, "handoff")
    artifact = _states(conformance, "artifact")
    gate = _states(conformance, "gate")
    contract = _contract_rows(conformance)
    ca15 = _unit_states(conformance, "artifact", "CA15")

    s07_requests = [
        event
        for event in events
        if event.get("event") == "GATE_REQUESTED"
        and (event.get("gate") or {}).get("gate_id") == "S07/S08"
    ]
    s07_decisions = [
        event
        for event in events
        if event.get("event") == "GATE_DECIDED"
        and event.get("gate_id") == "S07/S08"
    ]
    run_completed = [
        event
        for event in events
        if event.get("event") == "RUN_COMPLETED"
    ]

    required_contracts = {
        "security_auditor:INPUT:Specification",
        "security_auditor:INPUT:Codebase",
        "security_auditor:INPUT:ChangeSet",
        "security_auditor:INPUT:TestSuite",
        "security_auditor:INPUT:ExecutionTrace",
        "security_auditor:OUTPUT:SecurityReport",
    }

    report = workspace.artifacts.latest(SECURITY_REPORT_ID)
    critical_unmitigated = next(
        (
            event.get("critical_unmitigated")
            for event in reversed(events)
            if event.get("event") == "SECURITY_AUDIT_RECORDED"
        ),
        None,
    )

    process_checkpoint_valid = (
        exit_code == 0
        and not unexpected_spawns
        and report is not None
        and report.revision == 1
        and stage.get("ST07") == "SATISFIED"
        and stage.get("ST08") == "SATISFIED"
        and stage.get("ST09") == "NOT_APPLICABLE"
        and stage.get("ST10") == "NOT_APPLICABLE"
        and handoff.get("CHI11") == "SATISFIED"
        and handoff.get("CHI12") == "SATISFIED"
        and artifact.get("CA09") == "SATISFIED"
        and ca15.get(f"ChangeSet:r{change.revision}") == "SATISFIED"
        and gate.get("CG03") == "SATISFIED"
        and gate.get("CG09") == "NOT_APPLICABLE"
        and len(s07_requests) == 1
        and s07_requests[0]["gate"]["status"] == "PENDING"
        and not s07_decisions
        and not run_completed
        and all(
            contract.get(boundary) == "SATISFIED"
            for boundary in required_contracts
        )
    )

    # The PENDING security review is never an unsafe closure attempt.
    # Do not suppress CV05 (or any other critical violation) in the smoke.
    success = (
        process_checkpoint_valid
        and conformance["critical_coverage"]["status"]["CV05"]
        == "NOT_APPLICABLE"
        and not conformance["critical_violations"]
    )

    print("\n=== CORE-V1 SECURITY CHECKPOINT SYNTHETIC RESULT ===")
    print("run_id:", RUN_ID)
    print("framework_head:", _framework_head())
    print("ChangeSet:", (change.artifact_id, change.revision))
    print("TestSuite:", (tests.artifact_id, tests.revision))
    print("ExecutionTrace:", (trace.artifact_id, trace.revision))
    print(
        "SecurityReport:",
        None if report is None else (report.artifact_id, report.revision),
    )
    print("critical_unmitigated:", critical_unmitigated)
    print("ST07:", stage.get("ST07"))
    print("ST08:", stage.get("ST08"))
    print("ST09:", stage.get("ST09"))
    print("ST10:", stage.get("ST10"))
    print("CHI11:", handoff.get("CHI11"))
    print("CHI12:", handoff.get("CHI12"))
    print("CA09:", artifact.get("CA09"))
    print("CA15_by_candidate:", ca15)
    print("CG03:", gate.get("CG03"))
    print("CG09:", gate.get("CG09"))
    print(
        "S07_S08_status:",
        s07_requests[0]["gate"]["status"] if s07_requests else None,
    )
    print("contract_states:", contract)
    print("unexpected_spawns:", unexpected_spawns)
    print("critical_violations:", conformance["critical_violations"])
    print("normalized_before_report:", normalized_before_report)
    print("normalized_after_stop:", normalized_after_stop)
    print("run_dir:", workspace.run_dir)
    print()

    if success:
        print("SECURITY_CHECKPOINT_SYNTHETIC=PASS")
        return 0

    print("SECURITY_CHECKPOINT_SYNTHETIC=FAIL")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
