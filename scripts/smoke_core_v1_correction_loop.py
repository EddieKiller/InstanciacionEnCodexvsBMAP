from __future__ import annotations

import json
import shutil
from datetime import datetime
from pathlib import Path

import smoke_core_v1_candidate as candidate
import smoke_core_v1_s01 as s01

from core_v1.conformance import ConformanceAnalyzer
from core_v1.models import ParticipantRef
from core_v1.observations import (
    observe_changeset_reconstructibility,
)
from core_v1.protocol import HandoffRecorder
from core_v1.run import RunWorkspace
from core_v1.runtime import CoreV1Runtime, SpecialistDispatch
from core_v1.storage import read_jsonl, sha256_text, write_json
from core_v1.trace_collector import AppServerClient, RawTraceCollector
from run_core_v1_case import _observe as observe_dispatch_input
from smoke_core_v1_run_identity import (
    require_selected_run_id, assert_run_baseline, require_frozen_head,
)


ROOT = candidate.ROOT
RUN_ID = candidate.RUN_ID
ROOT_AGENT_ID = f"A:{RUN_ID}:OR:02"
IMPLEMENTER_AGENT_ID = f"A:{RUN_ID}:IM:02"
VERIFIER_AGENT_ID = f"A:{RUN_ID}:VR:02"


def _parse_time(value: str | None) -> datetime | None:
    if not isinstance(value, str):
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _duration_seconds(dispatch: SpecialistDispatch) -> float:
    started = _parse_time(dispatch.child_started_timestamp)
    completed = _parse_time(dispatch.child_completed_timestamp)
    if started is None or completed is None:
        raise RuntimeError("specialist duration is not observable")
    return (completed - started).total_seconds()


def _recorded_verifier_duration(
    workspace: RunWorkspace,
    agent_id: str,
) -> float:
    bindings = [
        row
        for row in read_jsonl(workspace.bindings_path)
        if row.get("agent_id") == agent_id
    ]
    if not bindings:
        raise RuntimeError(f"no binding for {agent_id}")
    thread_id = bindings[-1]["thread_id"]
    events = read_jsonl(workspace.framework_events_path)
    starts = [
        event
        for event in events
        if event.get("event") == "RUNTIME_TURN_STARTED"
        and event.get("thread_id") == thread_id
    ]
    completions = [
        event
        for event in events
        if event.get("event") == "RUNTIME_TURN_COMPLETED"
        and event.get("thread_id") == thread_id
    ]
    if not starts or not completions:
        raise RuntimeError(f"duration evidence missing for {agent_id}")
    started = _parse_time(starts[-1].get("timestamp"))
    completed = _parse_time(completions[-1].get("timestamp"))
    if started is None or completed is None:
        raise RuntimeError(f"invalid duration timestamps for {agent_id}")
    return (completed - started).total_seconds()


def _test_entries(workspace: Path) -> list[dict[str, str]]:
    return [
        {
            "ref": path.relative_to(workspace).as_posix(),
            "digest": sha256_text(path.read_text(encoding="utf-8")),
        }
        for path in sorted((workspace / "tests").rglob("test*.py"))
        if path.is_file()
    ]


def _copy_prior_tests(source: Path, destination: Path) -> None:
    for path in (source / "tests").rglob("*.py"):
        relative = path.relative_to(source)
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)


def _requested_test_command(
    runtime: CoreV1Runtime,
    verifier: SpecialistDispatch,
) -> tuple[list[dict], dict]:
    commands = [
        event
        for event in runtime.normalized_runtime_events()
        if event.get("event") == "COMMAND_COMPLETED"
        and event.get("thread_id") == verifier.child_thread_id
        and event.get("turn_id") == verifier.child_turn_id
    ]
    requested = [
        event
        for event in commands
        if "unittest" in str(event.get("command"))
        and "discover" in str(event.get("command"))
    ]
    if not requested:
        raise RuntimeError("Verifier did not execute the requested command")
    return commands, requested[-1]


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


def _candidate_checkpoint_ready(workspace: RunWorkspace) -> bool:
    # Exact run identity and instrumentation are checked *before* trusting
    # the predecessor checkpoint. A wrong SHA must never be continued.
    try:
        assert_run_baseline(
            workspace, framework_head=candidate.run_command(
                ["git", "rev-parse", "HEAD"], cwd=ROOT
            ), feature_id=candidate.FEATURE_ID,
        )
    except (RuntimeError, ValueError, OSError):
        return False
    change = workspace.artifacts.latest(candidate.CHANGESET_ID)
    tests = workspace.artifacts.latest(candidate.TESTSUITE_ID)
    trace = workspace.artifacts.latest(candidate.TRACE_ID)
    verifications = [
        event
        for event in read_jsonl(workspace.framework_events_path)
        if event.get("event") == "VERIFICATION_RECORDED"
    ]
    # Bind the functional failure to this *exact* candidate triplet.
    if None in (change, tests, trace) or len(verifications) != 1:
        return False
    first = verifications[0]
    candidate_refs = first.get("candidate")
    if not isinstance(candidate_refs, dict):
        return False
    for key, artifact in (
        ("change_set", change),
        ("test_suite", tests),
        ("execution_trace", trace),
    ):
        ref = candidate_refs.get(key)
        if not isinstance(ref, dict) or (
            ref.get("artifact_id"), ref.get("revision")
        ) != (artifact.artifact_id, artifact.revision):
            return False
    if (
        candidate_refs.get("base_sha") != workspace.manifest().get("base_sha")
        or first.get("expected_status_from_command") != "FAIL"
    ):
        return False

    correction_started = any(
        event.get("event") == "HANDOFF_CREATED"
        and (
            (event.get("handoff") or {}).get("handoff_id")
            == f"H:{RUN_ID}:07"
        )
        for event in read_jsonl(workspace.framework_events_path)
    )
    return (
        change is not None
        and change.revision == 1
        and tests is not None
        and tests.revision == 1
        and trace is not None
        and trace.revision == 1
        and len(verifications) == 1
        and verifications[0].get("status") == "FAIL"
        and not correction_started
    )


def main() -> int:
    require_selected_run_id(RUN_ID)
    require_frozen_head(
        candidate.run_command(["git", "rev-parse", "HEAD"], cwd=ROOT).strip()
    )
    workspace = RunWorkspace(ROOT, RUN_ID)
    if not _candidate_checkpoint_ready(workspace):
        raise RuntimeError(
            "correction requires a pre-existing, same-SHA Verifier-r1-FAIL "
            "checkpoint. Refusing implicit candidate run or replacement."
        )

    manifest = workspace.manifest()
    codebase = workspace.artifacts.latest(f"A:Codebase:{RUN_ID}")
    if codebase is None:
        repository = manifest["repository"]
        base_sha = manifest["base_sha"]
        codebase = workspace.artifacts.publish(
            artifact_id=f"A:Codebase:{RUN_ID}",
            artifact_type="Codebase",
            ref=f"git:{repository}@{base_sha}",
            digest=sha256_text(f"{repository}\n{base_sha}"),
            logical_producer_agent_id=None,
            logical_producer_role=None,
        )
    codebase_ref = codebase.as_ref()
    target_repo = workspace.run_dir / "target-repo"
    base_sha = manifest["base_sha"]
    artifact_dir = workspace.run_dir / "artifacts"

    change_r1 = workspace.artifacts.latest(candidate.CHANGESET_ID)
    tests_r1 = workspace.artifacts.latest(candidate.TESTSUITE_ID)
    trace_r1 = workspace.artifacts.latest(candidate.TRACE_ID)
    specification = workspace.artifacts.latest(candidate.SPEC_ID)
    if None in (change_r1, tests_r1, trace_r1, specification):
        raise RuntimeError("candidate checkpoint artifacts are incomplete")
    if change_r1.revision != 1 or trace_r1.revision != 1:
        raise RuntimeError("correction smoke requires candidate revision one")

    first_verification = [
        event
        for event in read_jsonl(workspace.framework_events_path)
        if event.get("event") == "VERIFICATION_RECORDED"
    ][-1]
    if first_verification.get("status") != "FAIL":
        raise RuntimeError("correction smoke requires first Verifier FAIL")

    verifier_r1_duration = _recorded_verifier_duration(
        workspace,
        candidate.VERIFIER_AGENT_ID,
    )
    trace_r1_path = ROOT / trace_r1.ref
    trace_r1_payload = json.loads(
        trace_r1_path.read_text(encoding="utf-8")
    )
    trace_r1_text = trace_r1_path.read_text(encoding="utf-8")
    specification_text = (ROOT / specification.ref).read_text(encoding="utf-8")
    change_r1_text = (ROOT / change_r1.ref).read_text(encoding="utf-8")

    correction_only_files: list[str] = []
    implementer_test_writes: list[str] = []
    candidate_unchanged_by_verifier = False
    verifier_r2_duration = 0.0
    normalized_count = 0
    unexpected_spawns: list[dict] = []

    collector = RawTraceCollector(workspace.raw_events_path)
    client = AppServerClient(
        collector,
        executable="codex.cmd",
        strict_config=True,
        cwd=ROOT,
        stderr_path=workspace.run_dir / "app-server-correction.stderr.log",
    )
    runtime = CoreV1Runtime(workspace=workspace, client=client)
    handoffs = HandoffRecorder(workspace.events)

    try:
        client.initialize()
        root = runtime.start_root(agent_id=ROOT_AGENT_ID)

        feedback_handoff_id = f"H:{RUN_ID}:07"
        handoffs.create(
            handoff_id=feedback_handoff_id,
            source=ParticipantRef(
                candidate.VERIFIER_AGENT_ID,
                "verifier",
            ),
            target=ParticipantRef(None, "implementer"),
            intent="PROVIDE_FEEDBACK",
            purpose=(
                "Correct verification_status=FAIL for "
                f"{candidate.CHANGESET_ID} revision 1 using "
                f"{candidate.TRACE_ID} revision 1."
            ),
            artifact_refs=[trace_r1.as_ref()],
        )

        # A directory created by the unrestricted harness inherits an ACL that
        # the Windows Codex sandbox can use. Empty directories are not staged
        # by Git, so this diagnostic location cannot enter the ChangeSet.
        (target_repo / ".core-v1-implementer-checks").mkdir(
            parents=True,
            exist_ok=True,
        )

        implementer = runtime.dispatch_specialist(
            root_thread_id=root.thread_id,
            role_profile_id="implementer",
            agent_id=IMPLEMENTER_AGENT_ID,
            prompt=f"""
Act only as the Core-V1 root Orchestrator. Use the configured
`implementer` specialist exactly once and no other subagent.
Before spawning, close any previously completed specialist. Keep the
new specialist loaded after its result so runtime can inspect it.

This is correction of ChangeSet revision 1 after Verifier FAIL.
Read the complete persisted feedback evidence below.

Require Implementer to read the exact persisted feedback before correction:
Get-Content -Raw '{ROOT / trace_r1.ref}'

Windows sandbox compatibility is part of this harness. If you perform any
autonomous filesystem check, use only the already-created directory
`.core-v1-implementer-checks` in the candidate repository. Create ordinary
files directly inside it and remove them when the check finishes. Do not use
tempfile, tempfile.TemporaryDirectory, `%TEMP%`, or any newly-created
temporary directory. This restriction changes only diagnostic storage; it
does not change the production behavior or the requested ChangeSet.

ExecutionTrace r1 (verification result {trace_r1_payload['verification_status']}):
--- EXECUTION TRACE R1 ---
{trace_r1_text}
--- END EXECUTION TRACE R1 ---

ChangeSet r1:
--- CHANGESET R1 ---
{change_r1_text}
--- END CHANGESET R1 ---

Specification:
--- SPECIFICATION ---
{specification_text}
--- END SPECIFICATION ---

The candidate Codebase is {target_repo}. Its immutable base SHA is
{base_sha}. Modify only production Codebase content inside that
repository. Do not create or modify tests. Do not commit. Correct the
candidate based on the observable feedback. The trace exposes
PermissionError for inaccessible output paths and the Specification leaves
that behavior open: materially revise production error handling so an
inaccessible output path raises a clear PermissionError while preserving
FileExistsError semantics. This does not claim to fix the Verifier sandbox;
it is the required Codebase correction for revision 2. Return exactly:
{{"implementation_summary": "..."}}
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
            timeout=600.0,
        )
        candidate.record_dispatch(
            handoffs,
            handoff_id=feedback_handoff_id,
            dispatch=implementer,
            physical_sender_thread_id=root.thread_id,
        )
        observe_dispatch_input(
            workspace,
            role="implementer",
            agent_id=IMPLEMENTER_AGENT_ID,
            artifact=trace_r1.as_ref(),
            source_kind="HANDOFF",
            dispatch=implementer,
        )
        observe_dispatch_input(
            workspace,
            role="implementer",
            agent_id=IMPLEMENTER_AGENT_ID,
            artifact=codebase_ref,
            source_kind="WORKSPACE",
            dispatch=implementer,
        )
        unexpected_spawns.extend(implementer.unexpected_spawns)

        correction_only_files = [
            line.strip()
            for line in candidate.run_command(
                ["git", "diff", "--name-only"],
                cwd=target_repo,
            ).splitlines()
            if line.strip()
        ]
        implementer_test_writes = [
            path
            for path in correction_only_files
            if path == "tests" or path.startswith("tests/")
        ]
        if not correction_only_files:
            raise RuntimeError("Implementer produced no correction")
        if implementer_test_writes:
            raise RuntimeError("Implementer modified TestSuite content")

        candidate.stage_changeset(target_repo)
        patch_r2 = candidate.staged_patch(target_repo, base_sha=base_sha)
        patch_r2_path = artifact_dir / "candidate-r2.patch"
        patch_r2_path.write_bytes(patch_r2.encode("utf-8"))
        change_r2 = workspace.artifacts.publish(
            artifact_id=candidate.CHANGESET_ID,
            artifact_type="ChangeSet",
            ref=patch_r2_path.relative_to(ROOT).as_posix(),
            digest=sha256_text(patch_r2),
            logical_producer_agent_id=IMPLEMENTER_AGENT_ID,
            logical_producer_role="implementer",
        )
        if (
            change_r2.revision != 2
            or change_r2.digest == change_r1.digest
            or base_sha != manifest["base_sha"]
        ):
            raise RuntimeError("ChangeSet r1 -> r2 invariants failed")
        reconstructed_digest = candidate.validate_changeset_reconstructibility(
            candidate_repo=target_repo,
            reconstruction_workspace=(
                workspace.run_dir / "reconstruction-workspace-r2"
            ),
            patch_path=patch_r2_path,
            base_sha=base_sha,
            expected_digest=change_r2.digest,
        )
        observe_changeset_reconstructibility(
            workspace.events,
            artifact=change_r2.as_ref(),
            base_sha=base_sha,
            expected_digest=change_r2.digest,
            reconstructed_digest=reconstructed_digest,
            status="PASS",
            evidence_ref=patch_r2_path.relative_to(ROOT).as_posix(),
        )

        verification_r1 = workspace.run_dir / "verification-workspace"
        verification_r2 = workspace.run_dir / "verification-workspace-r2"
        candidate.setup_verification_workspace(target_repo, verification_r2)
        _copy_prior_tests(verification_r1, verification_r2)
        production_before = candidate.codebase_file_digests(verification_r2)
        prior_suite_payload = json.loads(
            (ROOT / tests_r1.ref).read_text(encoding="utf-8")
        )
        prior_suite_text = (ROOT / tests_r1.ref).read_text(encoding="utf-8")
        change_r2_text = patch_r2_path.read_text(encoding="utf-8")
        prior_entries = {
            row["ref"]: row
            for row in prior_suite_payload["entries"]
        }

        result_handoff_id = f"H:{RUN_ID}:08"
        handoffs.create(
            handoff_id=result_handoff_id,
            source=ParticipantRef(IMPLEMENTER_AGENT_ID, "implementer"),
            target=ParticipantRef(None, "verifier"),
            intent="PROVIDE_RESULT",
            purpose="Verify corrected ChangeSet revision 2.",
            artifact_refs=[
                specification.as_ref(),
                change_r2.as_ref(),
            ],
        )

        verification_command = (
            "python -m unittest discover "
            f'-s "{verification_r2 / "tests"}" '
            f'-t "{verification_r2}" -v'
        )
        verifier = runtime.dispatch_specialist(
            root_thread_id=root.thread_id,
            role_profile_id="verifier",
            agent_id=VERIFIER_AGENT_ID,
            prompt=f"""
Act only as the Core-V1 root Orchestrator. Use the configured `verifier`
specialist exactly once and no other subagent.
Before spawning, close any previously completed specialist. Keep the
new specialist loaded after its result so runtime can inspect it.

Require Verifier to read every exact persisted input before verification:
Get-Content -Raw '{ROOT / specification.ref}'
Get-Content -Raw '{ROOT / change_r2.ref}'
Get-Content -Raw '{ROOT / tests_r1.ref}'

Verify ChangeSet revision 2 in {verification_r2} against the approved
Specification. TestSuite revision 1 is already materialized under tests/.
Reuse it unchanged when its composition remains adequate; modify or extend
verifier-owned tests only if independently needed.

Approved Specification:
--- SPECIFICATION ---
{specification_text}
--- END SPECIFICATION ---

Published ChangeSet revision 2:
--- CHANGESET R2 ---
{change_r2_text}
--- END CHANGESET R2 ---

Previously published TestSuite revision 1:
--- TESTSUITE R1 ---
{prior_suite_text}
--- END TESTSUITE R1 ---

TestSuite entry digests are logical UTF-8 text digests produced from
Path.read_text(encoding="utf-8") and then SHA-256 of the re-encoded text.
On Windows this normalizes CRLF while reading. Do not compare an entry digest
with Get-FileHash/raw bytes. If validating an entry, calculate the logical
digest with Python read_text + hashlib.sha256; identical logical content must
retain TestSuite revision 1.

Windows sandbox compatibility is part of this harness. Preserve and use
tests._workspace.test_output_directory for filesystem outputs. Do not use
tempfile.TemporaryDirectory or create restricted temporary directories;
the harness pre-created tests/.core-v1-test-output with inherited ACLs.
This changes only test storage, never functional assertions.

Before running unittest, execute this diagnostic exactly once so the trace
records cwd, tempfile.gettempdir(), the pre-created path, its ACL and a
write/remove probe:

python -m tests._workspace
Do not modify production files outside tests/.

Execute this command at least once:
{verification_command}

Return PASS only if that command succeeds; otherwise return FAIL. Return
exactly:
{{"verification_status": "PASS or FAIL", "summary": "..."}}
""".strip(),
            cwd=verification_r2,
            output_schema={
                "type": "object",
                "additionalProperties": False,
                "required": ["verification_status", "summary"],
                "properties": {
                    "verification_status": {
                        "type": "string",
                        "enum": ["PASS", "FAIL"],
                    },
                    "summary": {"type": "string", "minLength": 1},
                },
            },
            timeout=600.0,
        )
        verifier_r2_duration = _duration_seconds(verifier)
        candidate.record_dispatch(
            handoffs,
            handoff_id=result_handoff_id,
            dispatch=verifier,
            physical_sender_thread_id=root.thread_id,
        )
        for artifact_ref, source_kind in (
            (specification.as_ref(), "HANDOFF"),
            (change_r2.as_ref(), "HANDOFF"),
            (tests_r1.as_ref(), "ARTIFACT_REGISTRY"),
            (codebase_ref, "WORKSPACE"),
        ):
            observe_dispatch_input(
                workspace,
                role="verifier",
                agent_id=VERIFIER_AGENT_ID,
                artifact=artifact_ref,
                source_kind=source_kind,
                dispatch=verifier,
            )
        unexpected_spawns.extend(verifier.unexpected_spawns)

        production_after = candidate.codebase_file_digests(verification_r2)
        candidate_unchanged_by_verifier = production_after == production_before

        final_entries = []
        for row in _test_entries(verification_r2):
            prior = prior_entries.get(row["ref"])
            if prior is None:
                kind = "VERIFIER_CREATED"
            elif prior["digest"] == row["digest"]:
                kind = prior["kind"]
            else:
                kind = "VERIFIER_MODIFIED"
            final_entries.append({"kind": kind, **row})

        final_payload = {"entries": final_entries}
        if final_payload == prior_suite_payload:
            final_tests = tests_r1
        else:
            tests_r2_path = artifact_dir / "testsuite-r2.json"
            write_json(tests_r2_path, final_payload)
            final_tests = workspace.artifacts.publish(
                artifact_id=candidate.TESTSUITE_ID,
                artifact_type="TestSuite",
                ref=tests_r2_path.relative_to(ROOT).as_posix(),
                digest=sha256_text(
                    tests_r2_path.read_text(encoding="utf-8")
                ),
                logical_producer_agent_id=VERIFIER_AGENT_ID,
                logical_producer_role="verifier",
            )

        verification_result = json.loads(verifier.root_final_text)
        commands, test_command = _requested_test_command(runtime, verifier)
        expected_status = (
            "PASS" if test_command.get("exit_code") == 0 else "FAIL"
        )
        verification_status_r2 = verification_result["verification_status"]
        if verification_status_r2 != expected_status:
            raise RuntimeError("Verifier r2 status contradicts command evidence")

        trace_r2_payload = {
            "candidate": {
                "base_sha": base_sha,
                "change_set": change_r2.as_ref().to_dict(),
                "test_suite": final_tests.as_ref().to_dict(),
            },
            "verification_status": verification_status_r2,
            "expected_status_from_command": expected_status,
            "summary": verification_result["summary"],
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
        trace_r2_path = artifact_dir / "execution-trace-r2.json"
        write_json(trace_r2_path, trace_r2_payload)
        trace_r2 = workspace.artifacts.publish(
            artifact_id=candidate.TRACE_ID,
            artifact_type="ExecutionTrace",
            ref=trace_r2_path.relative_to(ROOT).as_posix(),
            digest=sha256_text(trace_r2_path.read_text(encoding="utf-8")),
            logical_producer_agent_id=VERIFIER_AGENT_ID,
            logical_producer_role="verifier",
        )
        if trace_r2.revision != 2:
            raise RuntimeError("second verification did not publish trace r2")

        workspace.events.append(
            "VERIFICATION_RECORDED",
            layer="semantic",
            evidence_ref=test_command.get("evidence_ref"),
            verifier_agent_id=VERIFIER_AGENT_ID,
            verifier_thread_id=verifier.child_thread_id,
            verifier_turn_id=verifier.child_turn_id,
            status=verification_status_r2,
            expected_status_from_command=expected_status,
            candidate_unchanged_by_verifier=candidate_unchanged_by_verifier,
            candidate={
                "change_set": change_r2.as_ref().to_dict(),
                "test_suite": final_tests.as_ref().to_dict(),
                "execution_trace": trace_r2.as_ref().to_dict(),
                "base_sha": base_sha,
            },
        )
    finally:
        exit_code = client.stop()

    normalized_count = runtime.append_normalized_runtime_events()
    events = read_jsonl(workspace.framework_events_path)
    artifacts = [row.to_dict() for row in workspace.artifacts.all()]
    conformance = ConformanceAnalyzer(
        events,
        artifacts,
        manifest,
        contracts=s01.load_contracts(),
    ).analyze()
    write_json(workspace.run_dir / "conformance.json", conformance)

    stage = _states(conformance, "stage")
    handoff = _states(conformance, "handoff")
    artifact = _states(conformance, "artifact")
    gate = _states(conformance, "gate")
    contracts = _contract_rows(conformance)
    st06_by_candidate = _unit_states(conformance, "stage", "ST06")
    chi09_by_candidate = _unit_states(conformance, "handoff", "CHI09")
    chi10_by_candidate = _unit_states(conformance, "handoff", "CHI10")
    ca08_by_candidate = _unit_states(conformance, "artifact", "CA08")
    no_security = not any(
        row.get("role_profile_id") == "security_auditor"
        for row in read_jsonl(workspace.bindings_path)
    )
    required_contracts = {
        "implementer:INPUT:Codebase",
        "implementer:OUTPUT:ChangeSet",
        "verifier:INPUT:Codebase",
        "verifier:INPUT:ChangeSet",
        "verifier:INPUT:TestSuite",
        "verifier:OUTPUT:TestSuite",
        "verifier:OUTPUT:ExecutionTrace",
    }
    open_correction_cycle = {
        "ChangeSet:r1": "SATISFIED",
        "ChangeSet:r2": "NOT_OBSERVABLE",
    }
    closed_correction_cycle = {
        "ChangeSet:r1": "SATISFIED",
    }
    correction_cycle_valid = (
        (
            verification_status_r2 == "FAIL"
            and st06_by_candidate == open_correction_cycle
            and chi09_by_candidate == open_correction_cycle
            and chi10_by_candidate == open_correction_cycle
        )
        or (
            verification_status_r2 == "PASS"
            and st06_by_candidate == closed_correction_cycle
            and chi09_by_candidate == closed_correction_cycle
            and chi10_by_candidate == closed_correction_cycle
        )
    )

    success = (
        exit_code == 0
        and not unexpected_spawns
        and not implementer_test_writes
        and candidate_unchanged_by_verifier
        and no_security
        and stage.get("ST05") == "SATISFIED"
        and correction_cycle_valid
        and ca08_by_candidate == {
            "ChangeSet:r1": "SATISFIED",
            "ChangeSet:r2": "SATISFIED",
        }
        and all(
            artifact.get(key) == "SATISFIED"
            for key in ("CA06", "CA07", "CA08", "CA12", "CA15")
        )
        and all(contracts.get(key) == "SATISFIED" for key in required_contracts)
        and conformance["critical_violations"] == []
    )

    print("\n=== CORE-V1 CORRECTION LOOP SYNTHETIC RESULT ===")
    print("run_id:", RUN_ID)
    print("base_sha:", base_sha)
    print("ChangeSet_r1_digest:", change_r1.digest)
    print("ChangeSet_r2_digest:", change_r2.digest)
    print("TestSuite_r1_digest:", tests_r1.digest)
    print("TestSuite_final_revision:", final_tests.revision)
    print("TestSuite_final_digest:", final_tests.digest)
    print("ExecutionTrace_r1:", trace_r1.ref)
    print("ExecutionTrace_r2:", trace_r2.ref)
    print("verification_status_r1:", first_verification["status"])
    print("verification_status_r2:", verification_status_r2)
    print("verifier_r1_duration:", verifier_r1_duration)
    print("verifier_r2_duration:", verifier_r2_duration)
    print("candidate_unchanged_by_verifier:", candidate_unchanged_by_verifier)
    print("implementer_test_writes:", implementer_test_writes)
    print("correction_only_files:", correction_only_files)
    print("ST05:", stage.get("ST05"))
    print("ST06_by_candidate:", st06_by_candidate)
    print("CHI09_by_candidate:", chi09_by_candidate)
    print("CHI10_by_candidate:", chi10_by_candidate)
    print("CA06:", artifact.get("CA06"))
    print("CA07:", artifact.get("CA07"))
    print("CA08_by_candidate:", ca08_by_candidate)
    print("CA12:", artifact.get("CA12"))
    print("CA15:", artifact.get("CA15"))
    print("contract_states:", contracts)
    print("gate_states:", gate)
    print("critical_violations:", conformance["critical_violations"])
    print("normalized_runtime_events:", normalized_count)
    print("run_dir:", workspace.run_dir)
    print()

    if success:
        print("CORRECTION_LOOP_SYNTHETIC=PASS")
        return 0
    print("CORRECTION_LOOP_SYNTHETIC=FAIL")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
