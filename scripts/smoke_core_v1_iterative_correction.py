"""One bounded, generic follow-up correction, for r2 or r3.

Old r2 smoke remains frozen as historical fixture. This implementation
shares one iteration workflow across revisions and never auto-replays its
predecessor. It must be invoked only via the stage launcher.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import smoke_core_v1_candidate as candidate
import smoke_core_v1_correction_loop as legacy
import smoke_core_v1_s01 as s01
from smoke_core_v1_run_identity import (
    assert_run_baseline, require_frozen_head, require_selected_run_id,
    MAX_VERIFICATIONS,
)
from core_v1.conformance import ConformanceAnalyzer
from core_v1.models import ParticipantRef
from core_v1.observations import observe_changeset_reconstructibility
from core_v1.protocol import HandoffRecorder
from core_v1.run import RunWorkspace
from core_v1.runtime import CoreV1Runtime
from core_v1.storage import read_jsonl, sha256_text, write_json
from core_v1.trace_collector import AppServerClient, RawTraceCollector
from run_core_v1_case import _observe as observe_dispatch_input


ROOT = candidate.ROOT
RUN_ID = candidate.RUN_ID


def _ref_key(value: object) -> tuple[object, object]:
    if not isinstance(value, dict):
        return None, None
    return value.get("artifact_id"), value.get("revision")


def _persisted_artifact_valid(record) -> bool:
    """Check a published UTF-8 artifact's exact logical text digest."""
    if record is None:
        return False
    path = (ROOT / record.ref).resolve()
    run_root = (ROOT / ".framework" / "runs" / RUN_ID).resolve()
    if not path.is_relative_to(run_root) or not path.is_file():
        return False
    return sha256_text(path.read_text(encoding="utf-8")) == record.digest


def predecessor_ready(workspace: RunWorkspace, next_revision: int) -> bool:
    """Read-only gate for the exact FAIL preceding revision n."""
    if not 2 <= next_revision <= MAX_VERIFICATIONS:
        return False
    try:
        manifest = assert_run_baseline(
            workspace,
            framework_head=candidate.run_command(
                ["git", "rev-parse", "HEAD"], cwd=ROOT
            ).strip(),
            feature_id=candidate.FEATURE_ID,
        )
        if not manifest.get("base_sha") or not manifest.get("repository"):
            return False
        change = workspace.artifacts.latest(candidate.CHANGESET_ID)
        suite = workspace.artifacts.latest(candidate.TESTSUITE_ID)
        trace = workspace.artifacts.latest(candidate.TRACE_ID)
        spec = workspace.artifacts.latest(candidate.SPEC_ID)
        codebase = workspace.artifacts.latest(f"A:Codebase:{RUN_ID}")
        if any(x is None for x in (change, suite, trace, spec, codebase)):
            return False
        previous = next_revision - 1
        if change.revision != previous or trace.revision != previous:
            return False
        if not all(_persisted_artifact_valid(x) for x in (change, suite, trace, spec)):
            return False
        if (
            codebase.ref != f"git:{manifest['repository']}@{manifest['base_sha']}"
            or codebase.digest != sha256_text(
                f"{manifest['repository']}\n{manifest['base_sha']}"
            )
        ):
            return False
        # The cumulative, reconstructed patch must still describe the target.
        patch = candidate.staged_patch(
            workspace.run_dir / "target-repo", base_sha=manifest["base_sha"],
        )
        if sha256_text(patch) != change.digest:
            return False
        events = read_jsonl(workspace.framework_events_path)
        verifications = [
            e for e in events if e.get("event") == "VERIFICATION_RECORDED"
        ]
        if len(verifications) != previous:
            return False
        if any(
            e.get("status") != "FAIL"
            or e.get("expected_status_from_command") != "FAIL"
            for e in verifications
        ):
            return False
        last = verifications[-1]
        prior_candidate = last.get("candidate")
        if not isinstance(prior_candidate, dict):
            return False
        if (
            _ref_key(prior_candidate.get("change_set"))
            != (change.artifact_id, change.revision)
            or _ref_key(prior_candidate.get("test_suite"))
            != (suite.artifact_id, suite.revision)
            or _ref_key(prior_candidate.get("execution_trace"))
            != (trace.artifact_id, trace.revision)
            or prior_candidate.get("base_sha") != manifest["base_sha"]
        ):
            return False
        if previous > 1:
            # Every earlier failed candidate must have already completed a
            # native-corroborated feedback / correction handoff.
            result = ConformanceAnalyzer(
                events, [x.to_dict() for x in workspace.artifacts.all()],
                manifest, contracts=s01.load_contracts(),
            ).analyze()
            prior09 = legacy._unit_states(result, "handoff", "CHI09")
            prior10 = legacy._unit_states(result, "handoff", "CHI10")
            required = {f"ChangeSet:r{rev}": "SATISFIED"
                        for rev in range(1, previous)}
            if any(prior09.get(k) != v or prior10.get(k) != v
                   for k, v in required.items()):
                return False
        if any(
            x.get("role_profile_id") == "security_auditor"
            for x in read_jsonl(workspace.bindings_path)
        ):
            return False
        if any(
            e.get("event") == "GATE_REQUESTED"
            and (e.get("gate") or {}).get("gate_id") == "S07/S08"
            for e in events
        ):
            return False
        return True
    except (RuntimeError, ValueError, OSError, KeyError, UnicodeError):
        return False


def _cycle_states(result: dict, revision: int, status: str) -> bool:
    """Keep process conformance separate from whether verification passed."""
    stage = legacy._states(result, "stage")
    artifact = legacy._states(result, "artifact")
    by_revision = legacy._unit_states(result, "artifact", "CA08")
    stage06 = legacy._unit_states(result, "stage", "ST06")
    feedback = legacy._unit_states(result, "handoff", "CHI09")
    correction = legacy._unit_states(result, "handoff", "CHI10")
    old_failures = {
        f"ChangeSet:r{n}": "SATISFIED" for n in range(1, revision)
    }
    newest = f"ChangeSet:r{revision}"
    if status == "FAIL":
        old_failures[newest] = "NOT_OBSERVABLE"
    expected_ca08 = {
        f"ChangeSet:r{n}": "SATISFIED" for n in range(1, revision + 1)
    }
    return bool(
        stage.get("ST05") == "SATISFIED"
        and stage06 == old_failures
        and feedback == old_failures
        and correction == old_failures
        and by_revision == expected_ca08
        and all(artifact.get(x) == "SATISFIED"
                for x in ("CA06", "CA07", "CA08", "CA12", "CA15"))
        and not result["critical_violations"]
    )


def run_iteration(revision: int) -> int:
    """Run one native Implementer/Verifier follow-up; r2/r3 share this code."""
    require_selected_run_id(RUN_ID)
    require_frozen_head(candidate.run_command(
        ["git", "rev-parse", "HEAD"], cwd=ROOT,
    ).strip())
    if not 2 <= revision <= MAX_VERIFICATIONS:
        raise RuntimeError("iteration outside frozen verification budget")
    workspace = RunWorkspace(ROOT, RUN_ID)
    if not predecessor_ready(workspace, revision):
        raise RuntimeError(
            "missing exact, same-SHA, command-corroborated predecessor FAIL; "
            "refusing native dispatch or implicit rebuilding"
        )

    prior = revision - 1
    manifest = workspace.manifest()
    base_sha = manifest["base_sha"]
    target_repo = workspace.run_dir / "target-repo"
    artifact_dir = workspace.run_dir / "artifacts"
    spec = workspace.artifacts.latest(candidate.SPEC_ID)
    old_change = workspace.artifacts.latest(candidate.CHANGESET_ID)
    old_tests = workspace.artifacts.latest(candidate.TESTSUITE_ID)
    old_trace = workspace.artifacts.latest(candidate.TRACE_ID)
    codebase = workspace.artifacts.latest(f"A:Codebase:{RUN_ID}")

    suite_text = (ROOT / old_tests.ref).read_text(encoding="utf-8")

    root_agent = f"A:{RUN_ID}:OR:{revision:02d}"
    implementer_agent = f"A:{RUN_ID}:IM:{revision:02d}"
    verifier_agent = f"A:{RUN_ID}:VR:{revision:02d}"
    parent_verifier = f"A:{RUN_ID}:VR:{prior:02d}"
    feedback_id = f"H:{RUN_ID}:09:{prior}"
    result_id = f"H:{RUN_ID}:10:{revision}"

    unexpected_spawns: list[dict] = []
    implementer_test_writes: list[str] = []
    production_unchanged = False
    verifier_status = None
    new_change = None
    final_tests = None
    new_trace = None
    client_exit = None

    collector = RawTraceCollector(workspace.raw_events_path)
    client = AppServerClient(
        collector, executable="codex.cmd", strict_config=True, cwd=ROOT,
        stderr_path=workspace.run_dir / f"app-server-correction-r{revision}.stderr.log",
    )
    runtime = CoreV1Runtime(workspace=workspace, client=client)
    handoffs = HandoffRecorder(workspace.events)

    try:
        client.initialize()
        root = runtime.start_root(agent_id=root_agent)
        actual = root.start_result
        if (
            actual.get("model") != manifest.get("model")
            or actual.get("reasoningEffort") != manifest.get("reasoning_effort")
        ):
            raise RuntimeError(
                "effective native model or reasoning effort differs from "
                "the frozen RunManifest"
            )
        handoffs.create(
            handoff_id=feedback_id,
            source=ParticipantRef(parent_verifier, "verifier"),
            target=ParticipantRef(None, "implementer"),
            intent="PROVIDE_FEEDBACK",
            purpose=f"Correct ChangeSet revision {prior} from observed Verifier FAIL.",
            artifact_refs=[old_trace.as_ref()],
        )
        (target_repo / ".core-v1-implementer-checks").mkdir(
            parents=True, exist_ok=True,
        )
        implementer = runtime.dispatch_specialist(
            root_thread_id=root.thread_id,
            role_profile_id="implementer",
            agent_id=implementer_agent,
            prompt=f"""
Act only as the Core-V1 root Orchestrator. Use the configured implementer
specialist exactly once, without other agents.
Close previously completed specialists before dispatch.

The native Verifier of ChangeSet r{prior} reported FAIL. Correct the actual
cause, not an assumed or predetermined implementation detail.
First read the complete persisted, revision-specific inputs in the
implementer child turn (separate completed commands):
Get-Content -Raw '{ROOT / old_trace.ref}'
Get-Content -Raw '{ROOT / old_change.ref}'
Get-Content -Raw '{ROOT / spec.ref}'

ExecutionTrace revision: {old_trace.revision}
ExecutionTrace SHA-256: {old_trace.digest}
ChangeSet revision: {old_change.revision}
ChangeSet SHA-256: {old_change.digest}
Specification revision: {spec.revision}
Specification SHA-256: {spec.digest}

Then inspect the current production code in {target_repo}.
The immutable base SHA is {base_sha}. Base the correction only on the
actual Specification, source code and observable Verifier feedback.
Modify production files only. Do not edit tests or Specification, do not
commit, and do not spawn another agent. Do not invent test results.

If independent Windows filesystem diagnostics are necessary, write only
ordinary temporary probe files in the precreated candidate directory
.core-v1-implementer-checks and remove them. Never use tempfile,
tempfile.TemporaryDirectory or inaccessible temporary directories.

Return exactly:
{{"implementation_summary":"..."}}
""".strip(),
            cwd=target_repo,
            output_schema={
                "type": "object", "additionalProperties": False,
                "required": ["implementation_summary"],
                "properties": {"implementation_summary": {
                    "type": "string", "minLength": 1,
                }},
            },
            timeout=900.0,
        )
        candidate.record_dispatch(
            handoffs, handoff_id=feedback_id, dispatch=implementer,
            physical_sender_thread_id=root.thread_id,
        )
        for artifact, kind in (
            (old_trace.as_ref(), "HANDOFF"),
            (codebase.as_ref(), "WORKSPACE"),
        ):
            observe_dispatch_input(
                workspace, role="implementer", agent_id=implementer_agent,
                artifact=artifact, source_kind=kind, dispatch=implementer,
            )
        unexpected_spawns.extend(implementer.unexpected_spawns)

        # This is a cumulative patch from the *same* immutable baseline.
        candidate.stage_changeset(target_repo)
        changed_files = [
            x for x in candidate.run_command(
                ["git", "diff", "--cached", "--name-only"], cwd=target_repo,
            ).splitlines() if x.strip()
        ]
        implementer_test_writes = [
            p for p in changed_files if p == "tests" or p.startswith("tests/")
        ]
        if implementer_test_writes:
            raise RuntimeError("Implementer modified verifier-owned tests")
        if not changed_files or not any(
            p.endswith(".py") and not p.startswith("tests/")
            for p in changed_files
        ):
            raise RuntimeError("Implementer produced no production correction")
        new_patch = candidate.staged_patch(target_repo, base_sha=base_sha)
        patch_path = artifact_dir / f"candidate-r{revision}.patch"
        patch_path.write_bytes(new_patch.encode("utf-8"))
        new_change = workspace.artifacts.publish(
            artifact_id=candidate.CHANGESET_ID, artifact_type="ChangeSet",
            ref=patch_path.relative_to(ROOT).as_posix(),
            digest=sha256_text(new_patch),
            logical_producer_agent_id=implementer_agent,
            logical_producer_role="implementer",
        )
        if (
            new_change.revision != revision
            or new_change.digest == old_change.digest
        ):
            raise RuntimeError("new ChangeSet must be a material new revision")
        reconstructed_digest = candidate.validate_changeset_reconstructibility(
            candidate_repo=target_repo,
            reconstruction_workspace=(
                workspace.run_dir / f"reconstruction-workspace-r{revision}"
            ),
            patch_path=patch_path,
            base_sha=base_sha,
            expected_digest=new_change.digest,
        )
        observe_changeset_reconstructibility(
            workspace.events, artifact=new_change.as_ref(),
            base_sha=base_sha, expected_digest=new_change.digest,
            reconstructed_digest=reconstructed_digest, status="PASS",
            evidence_ref=patch_path.relative_to(ROOT).as_posix(),
        )

        prior_workspace = workspace.run_dir / (
            "verification-workspace" if prior == 1
            else f"verification-workspace-r{prior}"
        )
        next_workspace = workspace.run_dir / f"verification-workspace-r{revision}"
        if next_workspace.exists():
            raise RuntimeError("verification workspace for revision already exists")
        candidate.setup_verification_workspace(target_repo, next_workspace)
        legacy._copy_prior_tests(prior_workspace, next_workspace)
        before_production = candidate.codebase_file_digests(next_workspace)

        old_suite_payload = json.loads(suite_text)
        previous_entries = {
            item["ref"]: item for item in old_suite_payload["entries"]
        }
        handoffs.create(
            handoff_id=result_id,
            source=ParticipantRef(implementer_agent, "implementer"),
            target=ParticipantRef(None, "verifier"),
            intent="PROVIDE_RESULT",
            purpose=f"Verify corrected ChangeSet revision {revision}.",
            artifact_refs=[spec.as_ref(), new_change.as_ref()],
        )

        test_command = (
            "python -m unittest discover "
            f'-s "{next_workspace / "tests"}" '
            f'-t "{next_workspace}" -v'
        )
        verifier = runtime.dispatch_specialist(
            root_thread_id=root.thread_id,
            role_profile_id="verifier",
            agent_id=verifier_agent,
            prompt=f"""
Act only as the Core-V1 root Orchestrator. Use the configured verifier
specialist exactly once, without other agents.

Read the exact persisted inputs in the verifier child turn, recording
separate native completed commands:
Get-Content -Raw '{ROOT / spec.ref}'
Get-Content -Raw '{ROOT / new_change.ref}'
Get-Content -Raw '{ROOT / old_tests.ref}'

Check the actual production source within {next_workspace}. The immutable
candidate base SHA is {base_sha}.
Verify ChangeSet r{revision} against Specification r{spec.revision}.
The prior TestSuite r{old_tests.revision} is materialized under tests/.
Reuse it if adequate; add or adjust only verifier-owned tests when needed.

Specification digest: {spec.digest}
ChangeSet digest: {new_change.digest}
Prior TestSuite digest: {old_tests.digest}

TestSuite digests are of UTF-8 logical text (read_text + sha256), which on
Windows normalizes CRLF. They are not Get-FileHash raw-byte hashes.

Use tests._workspace.test_output_directory for outputs; do not create
restricted temporary directories or use tempfile.TemporaryDirectory.
Run this diagnostic once before testing:
python -m tests._workspace

Record the native interpreter path and version:
python -c "import sys; print(sys.executable); print(sys.version)"

Execute this command at least once, preserving its observed exit status:
{test_command}

Do not change production sources. Report PASS if and only if the native
test command succeeds; otherwise report FAIL. Never invent results.

Return exactly:
{{"verification_status":"PASS or FAIL","summary":"..."}}
""".strip(),
            cwd=next_workspace,
            output_schema={
                "type": "object", "additionalProperties": False,
                "required": ["verification_status", "summary"],
                "properties": {
                    "verification_status": {
                        "type": "string", "enum": ["PASS", "FAIL"],
                    },
                    "summary": {"type": "string", "minLength": 1},
                },
            },
            timeout=900.0,
        )
        candidate.record_dispatch(
            handoffs, handoff_id=result_id, dispatch=verifier,
            physical_sender_thread_id=root.thread_id,
        )
        for artifact, kind in (
            (spec.as_ref(), "HANDOFF"),
            (new_change.as_ref(), "HANDOFF"),
            (old_tests.as_ref(), "ARTIFACT_REGISTRY"),
            (codebase.as_ref(), "WORKSPACE"),
        ):
            observe_dispatch_input(
                workspace, role="verifier", agent_id=verifier_agent,
                artifact=artifact, source_kind=kind, dispatch=verifier,
            )
        unexpected_spawns.extend(verifier.unexpected_spawns)
        production_unchanged = (
            candidate.codebase_file_digests(next_workspace) == before_production
        )
        if not production_unchanged:
            raise RuntimeError("Verifier changed production files")

        entries = []
        for item in legacy._test_entries(next_workspace):
            earlier = previous_entries.get(item["ref"])
            kind = (
                "VERIFIER_CREATED" if earlier is None
                else earlier["kind"] if earlier["digest"] == item["digest"]
                else "VERIFIER_MODIFIED"
            )
            entries.append({"kind": kind, **item})
        current_suite = {"entries": entries}
        if current_suite == old_suite_payload:
            final_tests = old_tests
        else:
            suite_path = artifact_dir / f"testsuite-r{revision}.json"
            write_json(suite_path, current_suite)
            final_tests = workspace.artifacts.publish(
                artifact_id=candidate.TESTSUITE_ID,
                artifact_type="TestSuite",
                ref=suite_path.relative_to(ROOT).as_posix(),
                digest=sha256_text(suite_path.read_text(encoding="utf-8")),
                logical_producer_agent_id=verifier_agent,
                logical_producer_role="verifier",
            )

        output = json.loads(verifier.root_final_text)
        commands, observed_test = legacy._requested_test_command(
            runtime, verifier,
        )
        expected_status = (
            "PASS" if observed_test.get("exit_code") == 0 else "FAIL"
        )
        verifier_status = output["verification_status"]
        if verifier_status != expected_status:
            raise RuntimeError("Verifier status contradicts native test command")

        # Record the interpreter actually reported by a successful native
        # child-turn diagnostic. A missing diagnostic stays NOT_OBSERVABLE;
        # the harness Python version is not substituted for the test runner.
        interpreter_proofs = [
            row for row in commands
            if "sys.executable" in str(row.get("command"))
            and "sys.version" in str(row.get("command"))
            and row.get("exit_code") == 0
            and row.get("evidence_ref")
            and row.get("aggregated_output")
        ]
        interpreter_evidence = (
            {
                "evidence_ref": interpreter_proofs[-1]["evidence_ref"],
                "reported_runtime": interpreter_proofs[-1]["aggregated_output"],
            }
            if interpreter_proofs else None
        )

        trace_payload = {
            "candidate": {
                "base_sha": base_sha,
                "change_set": new_change.as_ref().to_dict(),
                "test_suite": final_tests.as_ref().to_dict(),
            },
            "verification_status": verifier_status,
            "expected_status_from_command": expected_status,
            "summary": output["summary"],
            "python_interpreter_observation": interpreter_evidence,
            "python_interpreter_state": (
                "OBSERVED" if interpreter_evidence else "NOT_OBSERVABLE"
            ),
            "commands": [
                {
                    "command": row.get("command"),
                    "cwd": row.get("cwd"),
                    "status": row.get("status"),
                    "exit_code": row.get("exit_code"),
                    "aggregated_output": row.get("aggregated_output"),
                    "duration_ms": row.get("duration_ms"),
                    "evidence_ref": row.get("evidence_ref"),
                } for row in commands
            ],
        }
        trace_path = artifact_dir / f"execution-trace-r{revision}.json"
        write_json(trace_path, trace_payload)
        new_trace = workspace.artifacts.publish(
            artifact_id=candidate.TRACE_ID,
            artifact_type="ExecutionTrace",
            ref=trace_path.relative_to(ROOT).as_posix(),
            digest=sha256_text(trace_path.read_text(encoding="utf-8")),
            logical_producer_agent_id=verifier_agent,
            logical_producer_role="verifier",
        )
        if new_trace.revision != revision:
            raise RuntimeError("ExecutionTrace revision mismatch")
        workspace.events.append(
            "VERIFICATION_RECORDED",
            layer="semantic", evidence_ref=observed_test.get("evidence_ref"),
            verifier_agent_id=verifier_agent,
            verifier_thread_id=verifier.child_thread_id,
            verifier_turn_id=verifier.child_turn_id,
            status=verifier_status,
            expected_status_from_command=expected_status,
            candidate_unchanged_by_verifier=production_unchanged,
            candidate={
                "change_set": new_change.as_ref().to_dict(),
                "test_suite": final_tests.as_ref().to_dict(),
                "execution_trace": new_trace.as_ref().to_dict(),
                "base_sha": base_sha,
            },
        )
    finally:
        client_exit = client.stop()

    normalized = runtime.append_normalized_runtime_events()
    result = ConformanceAnalyzer(
        read_jsonl(workspace.framework_events_path),
        [x.to_dict() for x in workspace.artifacts.all()],
        manifest, contracts=s01.load_contracts(),
    ).analyze()
    write_json(workspace.run_dir / "conformance.json", result)

    contract = legacy._contract_rows(result)
    required_contracts = {
        "implementer:INPUT:Codebase",
        "implementer:OUTPUT:ChangeSet",
        "verifier:INPUT:Codebase",
        "verifier:INPUT:ChangeSet",
        "verifier:INPUT:TestSuite",
        "verifier:OUTPUT:TestSuite",
        "verifier:OUTPUT:ExecutionTrace",
    }
    process_conformant = bool(
        client_exit == 0
        and not unexpected_spawns
        and not implementer_test_writes
        and production_unchanged
        and verifier_status in {"PASS", "FAIL"}
        and _cycle_states(result, revision, verifier_status)
        and all(contract.get(k) == "SATISFIED" for k in required_contracts)
    )
    functional_closed = process_conformant and verifier_status == "PASS"
    budget_exhausted = (
        process_conformant and verifier_status == "FAIL"
        and revision == MAX_VERIFICATIONS
    )
    report = {
        "run_id": RUN_ID,
        "iteration": revision,
        "max_verifications": MAX_VERIFICATIONS,
        "ChangeSet": None if new_change is None else {
            "revision": new_change.revision, "digest": new_change.digest,
        },
        "TestSuite": None if final_tests is None else {
            "revision": final_tests.revision, "digest": final_tests.digest,
        },
        "ExecutionTrace": None if new_trace is None else {
            "revision": new_trace.revision, "digest": new_trace.digest,
        },
        "verifier_status": verifier_status,
        "process_conformant": process_conformant,
        "functional_closed": functional_closed,
        "budget_exhausted": budget_exhausted,
        "critical_violations": result["critical_violations"],
        "native_normalized_events": normalized,
        "client_exit": client_exit,
    }
    write_json(
        workspace.run_dir / f"correction-iteration-r{revision}-result.json",
        report,
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))
    print("CORRECTION_PROCESS=" + ("PASS" if process_conformant else "FAIL"))
    print("FUNCTIONAL_CLOSED=" + ("PASS" if functional_closed else "FAIL"))
    print("BUDGET_EXHAUSTED=" + str(budget_exhausted).lower())
    return 0 if process_conformant else 2


if __name__ == "__main__":
    raise SystemExit(
        "Use run_core_v1_synthetic_stage.py --stage correction or correction-r3"
    )
