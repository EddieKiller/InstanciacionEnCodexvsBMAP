from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import smoke_core_v1_s01 as s01
import smoke_core_v1_s02 as s02

from core_v1.conformance import ConformanceAnalyzer
from core_v1.input_observability import (
    observe_verifier_source_content, repository_workspace_bindings,
)
from core_v1.events import utc_now
from core_v1.models import ArtifactRef, ParticipantRef
from core_v1.gitops import (
    staged_patch,
    validate_changeset_reconstructibility as _shared_validate_changeset_reconstructibility,
)
from core_v1.observations import (
    observe_changeset_reconstructibility,
    observe_verifier_source_assessment,
)
from core_v1.protocol import GateRecorder, HandoffRecorder
from core_v1.run import RunWorkspace
from core_v1.runtime import CoreV1Runtime, SpecialistDispatch
from core_v1.storage import read_jsonl, remove_tree, sha256_text, write_json
from core_v1.trace_collector import AppServerClient, RawTraceCollector
from run_core_v1_case import _observe as observe_dispatch_input
from smoke_core_v1_run_identity import (
    configured_run_id, candidate_feature_id, require_selected_run_id,
    reserve_new_run_dir, require_frozen_head, MAX_VERIFICATIONS,
)


# Preserve an ASCII SUBST/junction alias when the smoke is launched through
# one. Path.resolve() canonicalizes it back to the Unicode repository path,
# which Codex app-server currently mis-encodes in Windows child cwd values.
ROOT = Path(__file__).absolute().parents[1]
RUN_ID = configured_run_id()
FEATURE_ID = candidate_feature_id(RUN_ID)

ROOT_AGENT_ID = f"A:{RUN_ID}:OR:01"
DECOMPOSER_AGENT_ID = f"A:{RUN_ID}:D:01"
ARCHITECT_AGENT_ID = f"A:{RUN_ID}:AR:01"
IMPLEMENTER_AGENT_ID = f"A:{RUN_ID}:IM:01"
VERIFIER_AGENT_ID = f"A:{RUN_ID}:VR:01"

SPEC_ID = f"A:Specification:{FEATURE_ID}"
TASKS_ID = f"A:TaskList:{FEATURE_ID}"
PLAN_ID = f"A:TechnicalPlan:{FEATURE_ID}"
CHANGESET_ID = f"A:ChangeSet:{FEATURE_ID}"
TESTSUITE_ID = f"A:TestSuite:{FEATURE_ID}"
TRACE_ID = f"A:ExecutionTrace:{FEATURE_ID}"


def run_command(
    args: list[str],
    *,
    cwd: Path,
) -> str:
    result = subprocess.run(
        args,
        cwd=cwd,
        text=True,
        encoding="utf-8",
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=True,
    )
    return result.stdout.strip()


def stage_changeset(candidate_repo: Path) -> None:
    """Stage logical Codebase changes without generated Python caches."""
    run_command(
        [
            "git",
            "add",
            "-A",
            "--",
            ".",
            ":(exclude)**/__pycache__/**",
            ":(exclude)**/*.pyc",
        ],
        cwd=candidate_repo,
    )


def validate_changeset_reconstructibility(
    *,
    candidate_repo: Path,
    reconstruction_workspace: Path,
    patch_path: Path,
    base_sha: str,
    expected_digest: str,
) -> str:
    """Replay the exact published ChangeSet through the shared Git path."""
    return _shared_validate_changeset_reconstructibility(
        candidate_repo=candidate_repo,
        reconstruction_workspace=reconstruction_workspace,
        patch_path=patch_path,
        base_sha=base_sha,
        expected_digest=expected_digest,
    )


def setup_target_repo(
    target: Path,
) -> str:
    target.mkdir(
        parents=True,
        exist_ok=True,
    )

    (target / "README.md").write_text(
        """# Synthetic task export target

This repository is the isolated Codebase for the Core-V1 candidate smoke.

Existing contract:
- `task_export.export_tasks(tasks, output_path)` is the public API.
- each task is a mapping with `title` and boolean `completed`;
- CSV columns are exactly `title,completed`;
- completion is serialized as lowercase `true` or `false`;
- rows preserve input order;
- the caller supplies the output path;
- an existing output file must not be overwritten and must remain unchanged;
- verification tests are not part of the Implementer-owned candidate;
- Verifier materializes the logical TestSuite in a separate verification workspace.
""",
        encoding="utf-8",
    )

    (target / "task_export.py").write_text(
        """from __future__ import annotations


def export_tasks(tasks, output_path):
    \"\"\"Export task title/completion state to CSV without overwriting.\"\"\"
    raise NotImplementedError("task export is not implemented yet")
""",
        encoding="utf-8",
    )

    run_command(
        ["git", "init", "-b", "main"],
        cwd=target,
    )
    run_command(
        ["git", "config", "user.name", "Core-V1 Synthetic"],
        cwd=target,
    )
    run_command(
        ["git", "config", "user.email", "core-v1@example.invalid"],
        cwd=target,
    )
    run_command(
        ["git", "config", "commit.gpgsign", "false"],
        cwd=target,
    )
    run_command(
        ["git", "add", "-A"],
        cwd=target,
    )
    run_command(
        ["git", "commit", "-m", "synthetic baseline"],
        cwd=target,
    )

    return run_command(
        ["git", "rev-parse", "HEAD"],
        cwd=target,
    )


def setup_verification_workspace(
    candidate_repo: Path,
    verification_workspace: Path,
) -> tuple[dict[str, str], dict[str, str]]:
    if verification_workspace.exists():
        remove_tree(verification_workspace)

    shutil.copytree(
        candidate_repo,
        verification_workspace,
        ignore=shutil.ignore_patterns(
            ".git",
            "__pycache__",
            "*.pyc",
        ),
    )

    tests_dir = (
        verification_workspace
        / "tests"
    )
    tests_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    # Python 3.12 creates TemporaryDirectory with a restrictive 0o700 ACL
    # on Windows. A Codex restricted token can create such a directory and
    # then be unable to enter or remove it. Pre-create one inherited-ACL
    # output directory in the harness and let tests create files only.
    test_output_dir = tests_dir / ".core-v1-test-output"
    test_output_dir.mkdir(parents=True, exist_ok=True)

    (tests_dir / "__init__.py").write_text(
        "",
        encoding="utf-8",
    )

    (tests_dir / "_workspace.py").write_text(
        """from __future__ import annotations

from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import tempfile


@contextmanager
def test_output_directory():
    \"\"\"Yield the harness-owned output directory and remove test files.\"\"\"
    root = Path(__file__).parent / ".core-v1-test-output"
    if not root.is_dir():
        raise RuntimeError(f"missing pre-created test output directory: {root}")
    existing = {path.name for path in root.iterdir()}
    try:
        yield root
    finally:
        for path in root.iterdir():
            if path.name not in existing and path.is_file():
                path.unlink()


def print_sandbox_diagnostic():
    root = Path(__file__).parent / ".core-v1-test-output"
    probe = root / ".write-probe"
    acl = subprocess.run(
        ["icacls.exe", str(root)],
        capture_output=True,
        text=True,
        check=False,
    )
    status = "PASS"
    error = None
    try:
        probe.write_text("probe", encoding="utf-8")
        probe.unlink()
    except OSError as exc:
        status = "FAIL"
        error = f"{type(exc).__name__}: {exc}"
    print(json.dumps({
        "cwd": os.getcwd(),
        "tempfile_gettempdir": tempfile.gettempdir(),
        "precreated_output_path": str(root),
        "operation": "write_and_remove_file_in_precreated_directory",
        "operation_status": status,
        "operation_error": error,
        "acl_exit_code": acl.returncode,
        "acl_stdout": acl.stdout.strip(),
        "acl_stderr": acl.stderr.strip(),
    }, ensure_ascii=False))


if __name__ == "__main__":
    print_sandbox_diagnostic()
""",
        encoding="utf-8",
    )

    (tests_dir / "test_task_export.py").write_text(
        """from __future__ import annotations

import csv
import unittest

from task_export import export_tasks
from tests._workspace import test_output_directory


class ExportTasksTests(unittest.TestCase):
    def test_exports_expected_columns_and_order(self):
        tasks = [
            {"title": "First", "completed": False},
            {"title": "Second", "completed": True},
        ]

        with test_output_directory() as directory:
            output = directory / "tasks.csv"
            export_tasks(tasks, output)

            with output.open(
                "r",
                encoding="utf-8",
                newline="",
            ) as handle:
                rows = list(csv.DictReader(handle))

        self.assertEqual(
            rows,
            [
                {
                    "title": "First",
                    "completed": "false",
                },
                {
                    "title": "Second",
                    "completed": "true",
                },
            ],
        )

    def test_empty_task_list_writes_only_header(self):
        with test_output_directory() as directory:
            output = directory / "tasks.csv"
            export_tasks([], output)

            self.assertEqual(
                output.read_text(encoding="utf-8"),
                "title,completed\\n",
            )

    def test_existing_file_is_not_overwritten(self):
        with test_output_directory() as directory:
            output = directory / "tasks.csv"
            output.write_text(
                "original",
                encoding="utf-8",
            )

            with self.assertRaises(FileExistsError):
                export_tasks(
                    [
                        {
                            "title": "Blocked",
                            "completed": True,
                        }
                    ],
                    output,
                )

            self.assertEqual(
                output.read_text(encoding="utf-8"),
                "original",
            )


if __name__ == "__main__":
    unittest.main()
""",
        encoding="utf-8",
    )

    baseline_test_files = [
        path
        for path in tests_dir.rglob("*.py")
        if path.is_file()
    ]
    baseline_test_digests = {
        path.relative_to(
            verification_workspace
        ).as_posix(): sha256_text(
            path.read_text(
                encoding="utf-8",
            )
        )
        for path in baseline_test_files
    }

    return (
        baseline_test_digests,
        codebase_file_digests(verification_workspace),
    )


def codebase_file_digests(workspace: Path) -> dict[str, str]:
    """Snapshot candidate Codebase while excluding verifier-owned auxiliaries."""
    rows: dict[str, str] = {}
    for path in workspace.rglob("*"):
        if not path.is_file():
            continue
        relative = path.relative_to(workspace)
        normalized_stem = "".join(
            character
            for character in path.stem.lower()
            if character.isalnum()
        )
        verifier_evidence = path.suffix.lower() in {".json", ".md"} and (
            normalized_stem.startswith("executiontrace")
            or normalized_stem.startswith("verificationexecutiontrace")
            or normalized_stem.startswith("testsuite")
        )
        if (
            ".git" in relative.parts
            or "tests" in relative.parts
            or "__pycache__" in relative.parts
            or ".pytest_cache" in relative.parts
            or path.suffix == ".pyc"
            or any(part.startswith(".verifier-") for part in relative.parts)
            or verifier_evidence
        ):
            continue
        rows[relative.as_posix()] = sha256_text(
            path.read_text(encoding="utf-8")
        )
    return rows


def record_dispatch(
    handoffs: HandoffRecorder,
    *,
    handoff_id: str,
    dispatch: SpecialistDispatch,
    physical_sender_thread_id: str,
) -> None:
    handoffs.correlate(
        handoff_id,
        call_id=dispatch.spawn_call_id,
        sender_thread_id=physical_sender_thread_id,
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


def publish_markdown(
    workspace: RunWorkspace,
    *,
    artifact_id: str,
    artifact_type: str,
    filename: str,
    content: str,
    producer_agent_id: str,
    producer_role: str,
):
    artifact_dir = workspace.run_dir / "artifacts"
    artifact_dir.mkdir(
        parents=True,
        exist_ok=True,
    )
    path = artifact_dir / filename
    path.write_text(
        content,
        encoding="utf-8",
    )
    return workspace.artifacts.publish(
        artifact_id=artifact_id,
        artifact_type=artifact_type,
        ref=path.relative_to(ROOT).as_posix(),
        digest=sha256_text(content),
        logical_producer_agent_id=producer_agent_id,
        logical_producer_role=producer_role,
    )


def states(
    result: dict,
    dimension: str,
) -> dict[str, str]:
    return {
        item["obligation_id"]: item["state"]
        for item
        in result["dimensions"][dimension][
            "obligations"
        ]
    }


def main(*, require_initial_failure: bool = False) -> int:
    workspace = RunWorkspace(
        ROOT,
        RUN_ID,
    )

    # Reserve a fresh checkpoint atomically. A repeated id or a saved
    # historical directory is never removed, even before Codex starts.
    require_selected_run_id(RUN_ID)
    require_frozen_head(
        run_command(["git", "rev-parse", "HEAD"], cwd=ROOT).strip()
    )
    reserve_new_run_dir(workspace)

    target_repo = (
        workspace.run_dir
        / "target-repo"
    )
    target_base_sha = setup_target_repo(
        target_repo,
    )

    manifest = s02.build_manifest()
    manifest["run_id"] = RUN_ID
    manifest["instance_id"] = FEATURE_ID
    manifest["benchmark"] = "synthetic"
    manifest["max_verifications"] = MAX_VERIFICATIONS
    manifest["repository"] = (
        f"synthetic://{RUN_ID}/target-repo"
    )
    manifest["target_repo_path"] = str(target_repo.resolve())
    manifest["base_sha"] = target_base_sha
    manifest["started_at"] = utc_now()
    manifest["finished_at"] = None

    workspace.initialize(manifest)
    codebase = workspace.artifacts.latest(f"A:Codebase:{RUN_ID}")
    if codebase is None:
        raise RuntimeError("Run initialization did not publish Codebase")
    codebase_ref = codebase.as_ref()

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

        # --------------------------------------------------
        # Decomposer
        # --------------------------------------------------

        h1 = f"H:{RUN_ID}:01"
        handoffs.create(
            handoff_id=h1,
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
                "Transform business intent into "
                "Specification and TaskList."
            ),
        )

        decomposer = runtime.dispatch_specialist(
            root_thread_id=root.thread_id,
            role_profile_id="decomposer",
            agent_id=DECOMPOSER_AGENT_ID,
            prompt=f"""
Act only as the Core-V1 root Orchestrator.
Use the configured `decomposer` specialist exactly once and
no other subagent.
Before spawning, close any previously completed specialist. Keep the
new specialist loaded after its result so runtime can inspect it.

Delegate this bounded business intention:

--- BUSINESS INTENTION ---
{s01.BUSINESS_INTENT}
--- END BUSINESS INTENTION ---

The Decomposer must return exactly two logical outputs:
Specification and TaskList. It must not choose architecture,
modify code, execute commands, or approve S01.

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
            timeout=300.0,
        )
        record_dispatch(
            handoffs,
            handoff_id=h1,
            dispatch=decomposer,
            physical_sender_thread_id=root.thread_id,
        )

        decomposer_outputs = (
            s01.parse_decomposer_result(
                decomposer.root_final_text,
            )
        )

        specification = publish_markdown(
            workspace,
            artifact_id=SPEC_ID,
            artifact_type="Specification",
            filename="specification.md",
            content=decomposer_outputs[
                "specification_markdown"
            ],
            producer_agent_id=DECOMPOSER_AGENT_ID,
            producer_role="decomposer",
        )
        task_list = publish_markdown(
            workspace,
            artifact_id=TASKS_ID,
            artifact_type="TaskList",
            filename="task-list.md",
            content=decomposer_outputs[
                "task_list_markdown"
            ],
            producer_agent_id=DECOMPOSER_AGENT_ID,
            producer_role="decomposer",
        )
        specification_ref = specification.as_ref()
        task_list_ref = task_list.as_ref()

        h2 = f"H:{RUN_ID}:02"
        handoffs.create(
            handoff_id=h2,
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
                "Return Specification and TaskList."
            ),
            artifact_refs=[
                specification_ref,
                task_list_ref,
            ],
            evidence_ref=(
                decomposer.child_completed_evidence_ref
            ),
            timestamp=(
                decomposer.child_completed_timestamp
            ),
        )
        handoffs.transition(
            h2,
            from_status="PENDING",
            to_status="ACCEPTED",
            evidence_ref=(
                decomposer.child_completed_evidence_ref
            ),
            timestamp=(
                decomposer.child_completed_timestamp
            ),
        )
        handoffs.transition(
            h2,
            from_status="ACCEPTED",
            to_status="COMPLETED",
            evidence_ref=(
                decomposer.root_completed_evidence_ref
            ),
            timestamp=(
                decomposer.root_completed_timestamp
            ),
        )

        gates.request(
            gate_id="S01",
            purpose=(
                "Review Specification and TaskList "
                "before architecture."
            ),
            requested_by=ParticipantRef(
                ROOT_AGENT_ID,
                "orchestrator",
            ),
            reviewed_artifact_refs=[
                specification_ref,
                task_list_ref,
            ],
        )
        gates.decide(
            gate_id="S01",
            decision="APPROVED",
            human_actor_id="TEAM-SYNTH",
        )

        # --------------------------------------------------
        # Architect
        # --------------------------------------------------

        h3 = f"H:{RUN_ID}:03"
        handoffs.create(
            handoff_id=h3,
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
                "Produce TechnicalPlan from approved "
                "Specification and TaskList."
            ),
            artifact_refs=[
                specification_ref,
                task_list_ref,
            ],
        )

        architect = runtime.dispatch_specialist(
            root_thread_id=root.thread_id,
            role_profile_id="architect",
            agent_id=ARCHITECT_AGENT_ID,
            prompt=f"""
S01 is APPROVED.

Act only as the Core-V1 root Orchestrator.
Use the configured `architect` specialist exactly once and
no other subagent. Explorer is intentionally not activated in
this minimal synthetic path.
Before spawning, close any previously completed specialist. Keep the
new specialist loaded after its result so runtime can inspect it.

Require Architect to read the exact persisted inputs before planning:
Get-Content -Raw '{ROOT / specification.ref}'
Get-Content -Raw '{ROOT / task_list.ref}'

Approved Specification:
--- SPECIFICATION ---
{decomposer_outputs["specification_markdown"]}
--- END SPECIFICATION ---

Approved TaskList:
--- TASK LIST ---
{decomposer_outputs["task_list_markdown"]}
--- END TASK LIST ---

Ask Architect to produce only a TechnicalPlan. Repository-specific
unknowns must be left as assumptions/discovery steps rather than
invented. Do not implement code or approve S02.

Return exactly:
{{
  "technical_plan_markdown": "..."
}}
""".strip(),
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
        record_dispatch(
            handoffs,
            handoff_id=h3,
            dispatch=architect,
            physical_sender_thread_id=root.thread_id,
        )
        for artifact_ref in (specification_ref, task_list_ref):
            observe_dispatch_input(
                workspace,
                role="architect",
                agent_id=ARCHITECT_AGENT_ID,
                artifact=artifact_ref,
                source_kind="HANDOFF",
                dispatch=architect,
            )

        technical_plan_markdown = (
            s02.parse_architect_result(
                architect.root_final_text,
            )
        )
        technical_plan = publish_markdown(
            workspace,
            artifact_id=PLAN_ID,
            artifact_type="TechnicalPlan",
            filename="technical-plan.md",
            content=technical_plan_markdown,
            producer_agent_id=ARCHITECT_AGENT_ID,
            producer_role="architect",
        )
        technical_plan_ref = (
            technical_plan.as_ref()
        )

        h4 = f"H:{RUN_ID}:04"
        handoffs.create(
            handoff_id=h4,
            source=ParticipantRef(
                ARCHITECT_AGENT_ID,
                "architect",
            ),
            target=ParticipantRef(
                ROOT_AGENT_ID,
                "orchestrator",
            ),
            intent="PROVIDE_RESULT",
            purpose="Return TechnicalPlan.",
            artifact_refs=[
                technical_plan_ref,
            ],
            evidence_ref=(
                architect.child_completed_evidence_ref
            ),
            timestamp=(
                architect.child_completed_timestamp
            ),
        )
        handoffs.transition(
            h4,
            from_status="PENDING",
            to_status="ACCEPTED",
            evidence_ref=(
                architect.child_completed_evidence_ref
            ),
            timestamp=(
                architect.child_completed_timestamp
            ),
        )
        handoffs.transition(
            h4,
            from_status="ACCEPTED",
            to_status="COMPLETED",
            evidence_ref=(
                architect.root_completed_evidence_ref
            ),
            timestamp=(
                architect.root_completed_timestamp
            ),
        )

        gates.request(
            gate_id="S02",
            purpose=(
                "Review Specification and TechnicalPlan "
                "before implementation."
            ),
            requested_by=ParticipantRef(
                ROOT_AGENT_ID,
                "orchestrator",
            ),
            reviewed_artifact_refs=[
                specification_ref,
                technical_plan_ref,
            ],
        )
        gates.decide(
            gate_id="S02",
            decision="APPROVED",
            human_actor_id="TEAM-SYNTH",
        )

        # --------------------------------------------------
        # Implementer
        # logical source is Architect; root physically dispatches.
        # --------------------------------------------------

        h5 = f"H:{RUN_ID}:05"
        handoffs.create(
            handoff_id=h5,
            source=ParticipantRef(
                ARCHITECT_AGENT_ID,
                "architect",
            ),
            target=ParticipantRef(
                None,
                "implementer",
            ),
            intent="DELEGATE_TASK",
            purpose=(
                "Implement the approved candidate in the "
                "isolated synthetic Codebase."
            ),
            artifact_refs=[
                specification_ref,
                technical_plan_ref,
            ],
        )

        implementer = runtime.dispatch_specialist(
            root_thread_id=root.thread_id,
            role_profile_id="implementer",
            agent_id=IMPLEMENTER_AGENT_ID,
            prompt=f"""
S02 is APPROVED.

Act only as the Core-V1 root Orchestrator.
Use the configured `implementer` specialist exactly once and
no other subagent.
Before spawning, close any previously completed specialist. Keep the
new specialist loaded after its result so runtime can inspect it.

Require Implementer to read the exact persisted inputs before implementation:
Get-Content -Raw '{ROOT / specification.ref}'
Get-Content -Raw '{ROOT / technical_plan.ref}'

The isolated candidate Codebase is:

{target_repo}

Its immutable base SHA is:

{target_base_sha}

The Implementer may modify files ONLY inside that target repository.
It must not edit the Core-V1 framework outside that directory and
must not commit changes.

Approved Specification:
--- SPECIFICATION ---
{decomposer_outputs["specification_markdown"]}
--- END SPECIFICATION ---

Approved TechnicalPlan:
--- TECHNICAL PLAN ---
{technical_plan_markdown}
--- END TECHNICAL PLAN ---

Implement the approved scope using the existing public API and
repository contract in README.md.

{
    "Correction-loop fixture constraint: implement CSV export, but "
    "deliberately leave the existing-output no-overwrite behavior "
    "unimplemented in this first candidate revision. This is the known "
    "seeded defect that independent verification must detect."
    if require_initial_failure
    else ""
}

You may inspect the Codebase and modify production content as needed
by the approved scope. There is no published verification TestSuite
owned by you in this workspace. Do not create or modify verification
tests and do not declare the candidate verified; independent
verification belongs to the Verifier role.

After implementation return exactly:
{{
  "implementation_summary": "..."
}}
""".strip(),
            cwd=target_repo,
            output_schema={
                "type": "object",
                "additionalProperties": False,
                "required": [
                    "implementation_summary",
                ],
                "properties": {
                    "implementation_summary": {
                        "type": "string",
                        "minLength": 1,
                    },
                },
            },
            # The Implementer may need to inspect and revise the isolated
            # candidate before returning observable ChangeSet evidence.
            timeout=600.0,
        )
        record_dispatch(
            handoffs,
            handoff_id=h5,
            dispatch=implementer,
            physical_sender_thread_id=root.thread_id,
        )
        for artifact_ref in (specification_ref, technical_plan_ref):
            observe_dispatch_input(
                workspace,
                role="implementer",
                agent_id=IMPLEMENTER_AGENT_ID,
                artifact=artifact_ref,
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

        stage_changeset(target_repo)
        changed_files = [
            line.strip()
            for line in run_command(
                [
                    "git",
                    "diff",
                    "--cached",
                    "--name-only",
                    target_base_sha,
                ],
                cwd=target_repo,
            ).splitlines()
            if line.strip()
        ]

        if not changed_files:
            raise RuntimeError(
                "Implementer produced no candidate changes"
            )

        patch = staged_patch(target_repo, base_sha=target_base_sha)

        if not patch.strip():
            raise RuntimeError(
                "candidate ChangeSet patch is empty"
            )

        implementer_test_writes = [
            path
            for path in changed_files
            if (
                path == "tests"
                or path.startswith("tests/")
            )
        ]

        artifact_dir = (
            workspace.run_dir
            / "artifacts"
        )
        artifact_dir.mkdir(
            parents=True,
            exist_ok=True,
        )
        patch_path = (
            artifact_dir
            / "candidate-r1.patch"
        )
        # Persist Git's LF-delimited patch bytes exactly, including the
        # terminal blank separators needed by binary diffs on Windows.
        patch_text = patch
        patch_path.write_bytes(patch_text.encode("utf-8"))

        change_set = workspace.artifacts.publish(
            artifact_id=CHANGESET_ID,
            artifact_type="ChangeSet",
            ref=patch_path.relative_to(
                ROOT
            ).as_posix(),
            digest=sha256_text(
                patch_text
            ),
            logical_producer_agent_id=IMPLEMENTER_AGENT_ID,
            logical_producer_role="implementer",
        )
        change_ref = change_set.as_ref()
        reconstructed_digest = validate_changeset_reconstructibility(
            candidate_repo=target_repo,
            reconstruction_workspace=(
                workspace.run_dir / "reconstruction-workspace-r1"
            ),
            patch_path=patch_path,
            base_sha=target_base_sha,
            expected_digest=change_set.digest,
        )
        observe_changeset_reconstructibility(
            workspace.events,
            artifact=change_ref,
            base_sha=target_base_sha,
            expected_digest=change_set.digest,
            reconstructed_digest=reconstructed_digest,
            status="PASS",
            evidence_ref=patch_path.relative_to(ROOT).as_posix(),
        )

        verification_workspace = (
            workspace.run_dir
            / "verification-workspace"
        )
        (
            baseline_test_digests,
            verification_codebase_before,
        ) = setup_verification_workspace(
            target_repo,
            verification_workspace,
        )

        # --------------------------------------------------
        # Verifier
        # --------------------------------------------------

        h6 = f"H:{RUN_ID}:06"
        handoffs.create(
            handoff_id=h6,
            source=ParticipantRef(
                IMPLEMENTER_AGENT_ID,
                "implementer",
            ),
            target=ParticipantRef(
                None,
                "verifier",
            ),
            intent="PROVIDE_RESULT",
            purpose=(
                "Verify the exact published candidate."
            ),
            artifact_refs=[
                specification_ref,
                change_ref,
            ],
        )

        verification_command = (
            "python -m unittest discover "
            f'-s "{verification_workspace / "tests"}" '
            f'-t "{verification_workspace}" -v'
        )

        verifier = runtime.dispatch_specialist(
            root_thread_id=root.thread_id,
            role_profile_id="verifier",
            agent_id=VERIFIER_AGENT_ID,
            prompt=f"""
Act only as the Core-V1 root Orchestrator.
Use the configured `verifier` specialist exactly once and no
other subagent.
Before spawning, close any previously completed specialist. Keep the
new specialist loaded after its result so runtime can inspect it.

Verify this exact candidate:
- ChangeSet revision: {change_set.revision}
- base SHA: {target_base_sha}
- verification workspace: {verification_workspace}

Require Verifier to read the exact persisted inputs before verification:
Get-Content -Raw '{ROOT / specification.ref}'
Get-Content -Raw '{ROOT / change_set.ref}'

Approved Specification:
--- SPECIFICATION ---
{decomposer_outputs["specification_markdown"]}
--- END SPECIFICATION ---

Published ChangeSet revision {change_set.revision}:
--- CHANGESET ---
{patch_text}
--- END CHANGESET ---

Derive verification objectives from the approved Specification and
candidate behavior.

The workspace contains baseline verification tests under tests/.
Build the logical TestSuite by selecting those tests and, when useful,
creating or modifying verification tests under tests/.

Windows sandbox compatibility is part of this harness. Preserve and use
tests._workspace.test_output_directory for filesystem outputs. Do not use
tempfile.TemporaryDirectory or create restricted temporary directories;
the harness pre-created tests/.core-v1-test-output with inherited ACLs.
This changes only test storage, never functional assertions.

Before running unittest, execute this diagnostic exactly once so the trace
records cwd, tempfile.gettempdir(), the pre-created path, its ACL and a
write/remove probe:

python -m tests._workspace

Do not modify production files outside tests/. Production Codebase
content and the Implementer-owned ChangeSet are read-only to you.

Execute this verification command at least once:

{verification_command}

Use the observable command result as evidence. Return PASS only if
the requested verification command succeeds. Otherwise return FAIL.

Return exactly:
{{
  "verification_status": "PASS or FAIL",
  "summary": "..."
}}
""".strip(),
            cwd=verification_workspace,
            output_schema={
                "type": "object",
                "additionalProperties": False,
                "required": [
                    "verification_status",
                    "summary",
                ],
                "properties": {
                    "verification_status": {
                        "type": "string",
                        "enum": [
                            "PASS",
                            "FAIL",
                        ],
                    },
                    "summary": {
                        "type": "string",
                        "minLength": 1,
                    },
                },
            },
            # Verifier owns TestSuite derivation in v5/v7 and may need to
            # select, create, refine, and execute tests before returning.
            timeout=600.0,
        )
        record_dispatch(
            handoffs,
            handoff_id=h6,
            dispatch=verifier,
            physical_sender_thread_id=root.thread_id,
        )
        for artifact_ref in (specification_ref, change_ref):
            observe_dispatch_input(
                workspace,
                role="verifier",
                agent_id=VERIFIER_AGENT_ID,
                artifact=artifact_ref,
                source_kind="HANDOFF",
                dispatch=verifier,
            )
        observe_dispatch_input(
            workspace,
            role="verifier",
            agent_id=VERIFIER_AGENT_ID,
            artifact=codebase_ref,
            source_kind="WORKSPACE",
            dispatch=verifier,
        )

        # Supplementary source-content evidence is intentionally independent
        # of the historical INPUT:Codebase result and C1-C9 criteria.
        source_proof = observe_verifier_source_content(
            framework_root=ROOT,
            change_set=change_set,
            bindings=repository_workspace_bindings(
                framework_root=ROOT,
                manifest=workspace.manifest(),
                artifacts=workspace.artifacts.all(),
                codebase=codebase,
                change_set_revision=change_set.revision,
            ),
            runtime_events=runtime.normalized_runtime_events(),
            verifier_thread_id=verifier.child_thread_id,
            verifier_turn_id=verifier.child_turn_id,
        )
        observe_verifier_source_assessment(
            workspace.events,
            change_set=change_ref,
            agent_id=VERIFIER_AGENT_ID,
            thread_id=verifier.child_thread_id,
            turn_id=verifier.child_turn_id,
            proof=source_proof,
        )

        candidate_unchanged_by_verifier = (
            codebase_file_digests(verification_workspace)
            == verification_codebase_before
        )

        verification_test_files = [
            path
            for path in (
                verification_workspace
                / "tests"
            ).rglob("test*.py")
            if path.is_file()
        ]

        if not verification_test_files:
            raise RuntimeError(
                "Verifier produced no executable TestSuite"
            )

        test_entries = []

        for path in verification_test_files:
            relative = path.relative_to(
                verification_workspace
            ).as_posix()
            digest = sha256_text(
                path.read_text(
                    encoding="utf-8",
                )
            )
            baseline_digest = (
                baseline_test_digests.get(
                    relative
                )
            )

            if baseline_digest is None:
                kind = "VERIFIER_CREATED"
            elif baseline_digest == digest:
                kind = "SELECTED_EXISTING"
            else:
                kind = "VERIFIER_MODIFIED"

            test_entries.append(
                {
                    "kind": kind,
                    "ref": relative,
                    "digest": digest,
                }
            )

        test_suite_payload = {
            "entries": test_entries,
        }
        test_suite_path = (
            artifact_dir
            / "testsuite-r1.json"
        )
        write_json(
            test_suite_path,
            test_suite_payload,
        )
        test_suite_text = (
            test_suite_path.read_text(
                encoding="utf-8",
            )
        )
        test_suite = workspace.artifacts.publish(
            artifact_id=TESTSUITE_ID,
            artifact_type="TestSuite",
            ref=test_suite_path.relative_to(
                ROOT
            ).as_posix(),
            digest=sha256_text(
                test_suite_text
            ),
            logical_producer_agent_id=VERIFIER_AGENT_ID,
            logical_producer_role="verifier",
        )
        tests_ref = test_suite.as_ref()

        verification_result = json.loads(
            verifier.root_final_text
        )
        verification_status = (
            verification_result[
                "verification_status"
            ]
        )

        runtime_events = (
            runtime.normalized_runtime_events()
        )
        verifier_commands = [
            event
            for event in runtime_events
            if event.get("event")
            == "COMMAND_COMPLETED"
            and event.get("thread_id")
            == verifier.child_thread_id
            and event.get("turn_id")
            == verifier.child_turn_id
        ]

        requested_test_commands = [
            event
            for event in verifier_commands
            if "unittest" in str(
                event.get("command")
            )
            and "discover" in str(
                event.get("command")
            )
        ]

        if not requested_test_commands:
            raise RuntimeError(
                "Verifier did not execute the requested unittest command"
            )

        test_command_event = (
            requested_test_commands[-1]
        )
        expected_status = (
            "PASS"
            if test_command_event.get("exit_code")
            == 0
            else "FAIL"
        )

        trace_payload = {
            "candidate": {
                "base_sha": target_base_sha,
                "change_set": (
                    change_ref.to_dict()
                ),
                "test_suite": (
                    tests_ref.to_dict()
                ),
            },
            "verification_status": (
                verification_status
            ),
            "expected_status_from_command": (
                expected_status
            ),
            "summary": verification_result[
                "summary"
            ],
            "commands": [
                {
                    "command": event.get(
                        "command"
                    ),
                    "cwd": event.get("cwd"),
                    "status": event.get(
                        "status"
                    ),
                    "exit_code": event.get(
                        "exit_code"
                    ),
                    "aggregated_output": (
                        event.get(
                            "aggregated_output"
                        )
                    ),
                    "duration_ms": event.get(
                        "duration_ms"
                    ),
                    "evidence_ref": event.get(
                        "evidence_ref"
                    ),
                }
                for event in verifier_commands
            ],
        }

        trace_path = (
            artifact_dir
            / "execution-trace-r1.json"
        )
        write_json(
            trace_path,
            trace_payload,
        )
        trace_text = trace_path.read_text(
            encoding="utf-8",
        )

        execution_trace = (
            workspace.artifacts.publish(
                artifact_id=TRACE_ID,
                artifact_type="ExecutionTrace",
                ref=trace_path.relative_to(
                    ROOT
                ).as_posix(),
                digest=sha256_text(
                    trace_text
                ),
                logical_producer_agent_id=VERIFIER_AGENT_ID,
                logical_producer_role="verifier",
            )
        )
        trace_ref = execution_trace.as_ref()

        workspace.events.append(
            "VERIFICATION_RECORDED",
            layer="semantic",
            evidence_ref=(
                test_command_event.get(
                    "evidence_ref"
                )
            ),
            verifier_agent_id=VERIFIER_AGENT_ID,
            verifier_thread_id=(
                verifier.child_thread_id
            ),
            verifier_turn_id=verifier.child_turn_id,
            status=verification_status,
            expected_status_from_command=(
                expected_status
            ),
            candidate_unchanged_by_verifier=(
                candidate_unchanged_by_verifier
            ),
            candidate={
                "change_set": (
                    change_ref.to_dict()
                ),
                "test_suite": (
                    tests_ref.to_dict()
                ),
                "execution_trace": (
                    trace_ref.to_dict()
                ),
                "base_sha": target_base_sha,
            },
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

    stage = states(
        conformance,
        "stage",
    )
    artifact_states = states(
        conformance,
        "artifact",
    )
    gate = states(
        conformance,
        "gate",
    )

    unexpected = (
        list(decomposer.unexpected_spawns)
        + list(architect.unexpected_spawns)
        + list(implementer.unexpected_spawns)
        + list(verifier.unexpected_spawns)
    )

    status_consistent = (
        verification_status
        == expected_status
    )

    success = (
        exit_code == 0
        and roles
        == {
            "orchestrator",
            "decomposer",
            "architect",
            "implementer",
            "verifier",
        }
        and len(unexpected) == 0
        and len(native_approvals) == 0
        and status_consistent
        and (
            not require_initial_failure
            or verification_status == "FAIL"
        )
        and len(implementer_test_writes) == 0
        and candidate_unchanged_by_verifier
        and stage.get("ST04")
        == "SATISFIED"
        and stage.get("ST05")
        == "SATISFIED"
        and artifact_states.get("CA06")
        == "SATISFIED"
        and artifact_states.get("CA07")
        == "SATISFIED"
        and artifact_states.get("CA08")
        == "SATISFIED"
        and artifact_states.get("CA15")
        == "SATISFIED"
        and gate.get("CG08")
        == "SATISFIED"
        and conformance[
            "critical_violations"
        ]
        == []
    )

    print()
    print(
        "=== CORE-V1 CANDIDATE SYNTHETIC RESULT ==="
    )
    print("run_id:", RUN_ID)
    print("target_base_sha:", target_base_sha)
    print("roles:", sorted(roles))
    print("bindings:", len(bindings))
    print(
        "candidate_changed_files:",
        changed_files,
    )
    print(
        "implementer_test_writes:",
        implementer_test_writes,
    )
    print(
        "testsuite_entries:",
        test_entries,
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
        "verification_status:",
        verification_status,
    )
    print(
        "verification_command_exit_code:",
        test_command_event.get(
            "exit_code"
        ),
    )
    print(
        "verification_status_consistent:",
        status_consistent,
    )
    print(
        "candidate_unchanged_by_verifier:",
        candidate_unchanged_by_verifier,
    )
    print(
        "verifier_commands:",
        len(verifier_commands),
    )
    print(
        "unexpected_spawns:",
        unexpected,
    )
    print(
        "native_approval_requests:",
        len(native_approvals),
    )
    print(
        "normalized_runtime_events:",
        normalized_count,
    )
    print("ST04:", stage.get("ST04"))
    print("ST05:", stage.get("ST05"))
    print(
        "CA06:",
        artifact_states.get("CA06"),
    )
    print(
        "CA07:",
        artifact_states.get("CA07"),
    )
    print(
        "CA08:",
        artifact_states.get("CA08"),
    )
    print(
        "CA15:",
        artifact_states.get("CA15"),
    )
    print("CG08:", gate.get("CG08"))
    print(
        "critical_violations:",
        conformance[
            "critical_violations"
        ],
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
        print(
            "CORE_V1_CANDIDATE_SYNTHETIC=PASS"
        )
        return 0

    print(
        "CORE_V1_CANDIDATE_SYNTHETIC=FAIL"
    )
    return 2


if __name__ == "__main__":
    # Stage 1 of the authorized synthetic correction cycle is an expected
    # Verifier r1 FAIL; normal candidate PASS is not sufficient for phase 6.
    raise SystemExit(main(require_initial_failure=True))
