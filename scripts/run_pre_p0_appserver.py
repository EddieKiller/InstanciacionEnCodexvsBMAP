"""D30 pre-P0 native App Server executor.

The runner owns transport, protected evidence and HumanActor I/O only. The
native Orchestrator owns all specialist dispatch, Handoffs, Artifacts, Gates
and the eventual RUN_COMPLETED declaration.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tomllib

from core_v1.baseline import scaffolding_digests, sha256_file
from core_v1.codex_home import provision_codex_home
from core_v1.featurebench import ensure_exact_base
from core_v1.evaluation_patch import FinalReviewSet, capture as capture_evaluation_patch
from core_v1.observational_runner import external_task_request, read_external_task
from core_v1.resumption import (ArtifactRevisionConflict, GateRequestError,
                                PhysicalArtifactDigestMismatch,
                                GateReview, HumanDecisionStore,
                                NativeResumptionSession, write_resumption_status)
from core_v1.run import RunWorkspace
from core_v1.storage import sha256_text, write_json
from core_v1.trace_collector import AppServerClient, RawTraceCollector
from run_observational_d29 import interactive_decision, pending_gate_ids
from experiment_manifest import manifest_bytes

ROOT = Path(__file__).resolve().parents[1]


def evaluation_capture_status(status: dict, *, observations: bool,
                              artifact_identity_blocked: bool) -> str:
    if status.get("gate_request_error"):
        return "BLOCKED_GATE_REQUEST"
    if status.get("terminal_status") == "BLOCKED_ARTIFACT_DIGEST_MISMATCH":
        return "BLOCKED_ARTIFACT_DIGEST_MISMATCH"
    if status.get("instrumental_error"):
        return "INSTRUMENTAL_EXCEPTION"
    if artifact_identity_blocked:
        return "BLOCKED_ARTIFACT_REVISION_CONFLICT"
    if status.get("evaluation_patch_capture_error"):
        return "EVALUATION_PATCH_FAILED"
    if status.get("evaluation_patch_capture_ref"):
        return "EVALUATION_PATCH_CAPTURED"
    return "EVALUATION_PATCH_NOT_CAPTURED" if observations else "INTERRUPTED"


def record_gate_request_block(workspace: RunWorkspace, exc: GateRequestError,
                              decisions: list[dict]) -> None:
    write_resumption_status(workspace, terminal_status="BLOCKED_GATE_REQUEST",
                            gate_status="PENDING", gate_request_error={
                                "type": type(exc).__name__, "code": exc.code,
                                "gate_id": exc.gate_id, "message": str(exc),
                                "request_indices": exc.positions,
                                "invalid_requester_indices": exc.invalid_requester_positions,
                            }, decisions=decisions)


def record_instrumental_exception(workspace: RunWorkspace, exc: Exception,
                                  decisions: list[dict]) -> None:
    write_resumption_status(workspace, terminal_status="INSTRUMENTAL_EXCEPTION",
                            instrumental_error={"type": type(exc).__name__,
                                                "message": str(exc)}, decisions=decisions)


def validate_preflight_report(path: Path, *, run_id: str, task_digest: str,
                              target: Path, base_sha: str,
                              baseline_manifest: Path | None = None,
                              approval_record: Path | None = None) -> dict:
    report = json.loads(path.resolve(strict=True).read_text(encoding="utf-8"))
    if report.get("instrument") != "D30_PRE_P0_NATIVE_APPSERVER":
        raise ValueError("preflight report has an unexpected instrument identity")
    if report.get("run_id") != run_id:
        raise ValueError("preflight report run_id does not match the new run")
    if report.get("framework_root") != str(ROOT.resolve()):
        raise ValueError("preflight report framework root does not match")
    if report.get("framework_head") != command(["git", "rev-parse", "HEAD"], cwd=ROOT):
        raise ValueError("preflight report is stale for the framework HEAD")
    if report.get("task_sha256") != task_digest:
        raise ValueError("preflight report task digest does not match task.md")
    if report.get("target_repo") != str(target.resolve()):
        raise ValueError("preflight report target checkout does not match")
    if report.get("base_sha") != base_sha or report.get("target_head") != base_sha:
        raise ValueError("preflight report base/target identity does not match")
    if baseline_manifest is not None:
        from featurebench_preparation import verify_preparation
        prepared = verify_preparation(run_id, target)
        if (report.get("live_probe_run_id") != run_id + "-LIVE"
                or report.get("baseline_manifest_sha256") != manifest_bytes(baseline_manifest)
                or report.get("source_base_sha") != prepared["source_base_sha"]
                or report.get("prepared_tree_sha") != prepared["prepared_tree_sha"]
                or report.get("preparation_manifest_sha256") != prepared["preparation_manifest_sha256"]):
            raise ValueError("formal preflight probe or baseline manifest does not match")
        live_path = ROOT / "evaluation/featurebench/inputs" / run_id / "live-preflight.json"
        if report.get("live_report_sha256") != manifest_bytes(live_path):
            raise ValueError("formal live probe report changed after preflight")
    if approval_record is not None and report.get("approval_record_sha256") != manifest_bytes(approval_record):
        raise ValueError("formal baseline approval changed after preflight")
    if report.get("critical_failure") is True:
        raise ValueError("preflight report contains critical_failure=true")
    checks = {item.get("name"): item.get("status") for item in report.get("checks", [])}
    required = {
        "framework_git", "framework_worktree", "task_input", "target_checkout",
        "new_run_id", "runtime_config", "canonical_references", "role_profiles",
        "skills_physical", "credential_handling", "platform", "live_protocol",
        "live_d27_isolation", "live_effective_config", "instructions_loaded",
        "skills_accessible", "protected_observer_write_denial",
    }
    missing = sorted(name for name in required if name not in checks)
    failed = sorted(name for name in required if checks.get(name) != "PASS")
    if missing or failed:
        raise ValueError(f"preflight critical controls not PASS: missing={missing}, failed={failed}")
    return report


def command(args: list[str], cwd: Path | None = None) -> str:
    result = subprocess.run(args, cwd=cwd, text=True, capture_output=True, check=False)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or f"command failed: {args[0]}")
    return result.stdout.strip()


def build_manifest(*, run_id: str, task: str, task_digest: str, repository: str,
                   base_sha: str, target: Path, codex: str, config: dict,
                   provision: dict, instance_id: str | None = None,
                   experimental_case: str | None = None,
                   baseline_manifest: Path | None = None,
                   approval_record: Path | None = None) -> dict:
    prepared = None
    if experimental_case:
        from featurebench_preparation import verify_preparation
        prepared = verify_preparation(run_id, target)
    return {
        "run_id": run_id, "run_kind": ("pilot" if experimental_case == "P0" else "experiment")
        if experimental_case else "d30-pre-p0-native-appserver",
        **({"experimental_case": experimental_case, "benchmark": "FeatureBench",
            "baseline_manifest_sha256": manifest_bytes(baseline_manifest),
            "instrumentation_version": command(["git", "rev-parse", "HEAD"], cwd=ROOT),
            "normalizer_version": "not-used-native-observational-route",
            "analyzer_version": "not-used-D22-qualitative-route"}
           if experimental_case and baseline_manifest else {}),
        **({"approval_record_sha256": manifest_bytes(approval_record)} if approval_record else {}),
        "framework_version": "core-v1/0.1.0", "pim_domain_version": "Core-V1-v5",
        "pim_sequence_version": "Core-V1-v5", "obligations_version": "Core-V1-v8",
        "repository": repository, "base_sha": base_sha, "target_repo_path": str(target),
        **({"source_base_sha": prepared["source_base_sha"],
            "prepared_base_sha": prepared["prepared_base_sha"],
            "prepared_tree_sha": prepared["prepared_tree_sha"],
            "preparation_manifest_sha256": prepared["preparation_manifest_sha256"]}
           if prepared else {}),
        **({"instance_id": instance_id} if instance_id else {}),
        "task_sha256": task_digest, "problem_statement_digest": sha256_text(task),
        "codex_version": command([codex, "--version"]), "model": config["model"],
        "reasoning_effort": config["model_reasoning_effort"], "sandbox_mode": config["sandbox_mode"],
        "network_access": config["sandbox_workspace_write"]["network_access"],
        "approval_policy": config["approval_policy"],
        "max_concurrent_subagents": config["agents"]["max_concurrent_threads_per_session"],
        "max_depth": config["agents"]["max_depth"],
        "codex_config_digest": sha256_file(ROOT / ".codex" / "config.toml"),
        "runtime_configuration_mode": provision["mode"],
        "codex_home_materialized_digest": provision["materialized_digest"],
        "codex_home_provisioning_ref": str(Path(provision["observer_directory"]) / "codex-home-provisioning.json"),
        **scaffolding_digests(ROOT), "framework_head": command(["git", "rev-parse", "HEAD"], cwd=ROOT),
        "execution_surface": "D27 protected observer roots; one App Server process and one root thread",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task-file", required=True, type=Path)
    parser.add_argument("--target-repo", required=True, type=Path)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--base-sha", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--instance-id", help="FeatureBench instance ID for an official run")
    parser.add_argument("--experimental-case", choices=["P0", "E1", "E2", "E3"])
    parser.add_argument("--baseline-manifest", type=Path)
    parser.add_argument("--approval-record", type=Path)
    parser.add_argument("--timeout", type=float, default=1200.0)
    parser.add_argument("--codex-executable", default=None)
    parser.add_argument("--auth-file", type=Path, default=None)
    parser.add_argument("--preflight-report", required=True, type=Path)
    args = parser.parse_args()
    if args.experimental_case:
        if args.baseline_manifest is None or args.instance_id is None:
            raise ValueError("formal run requires instance ID and baseline manifest")
        from run_experiment import case_for, check_baseline, check_task
        from featurebench_preparation import verify_preparation
        selected = case_for(args.experimental_case)
        prepared = verify_preparation(args.run_id, args.target_repo.resolve(strict=True))
        if (args.run_id.split("-", 1)[0] != args.experimental_case
                or args.repository != selected["repository"]
                or prepared["source_base_sha"] != selected["base_sha"]
                or args.base_sha != prepared["prepared_base_sha"]
                or args.instance_id != selected["instance_id"]):
            raise ValueError("formal run case identity mismatch")
        _, expected_task = check_task(args.experimental_case, args.run_id)
        if args.task_file.resolve(strict=True) != expected_task.resolve(strict=True):
            raise ValueError("formal run task file differs from staged official descriptor")
        check_baseline(args.experimental_case, args.baseline_manifest, args.approval_record)
    elif args.baseline_manifest or args.approval_record:
        raise ValueError("formal baseline arguments require --experimental-case")
    task_path = args.task_file.resolve(strict=True)
    task, task_digest = read_external_task(task_path)
    target = args.target_repo.resolve(strict=True)
    ensure_exact_base(target, expected_base_sha=args.base_sha, require_clean=True)
    workspace = RunWorkspace(ROOT, args.run_id)
    if workspace.run_dir.exists() or workspace.observer_dir.exists():
        raise FileExistsError(f"run already exists: {args.run_id}")
    codex = args.codex_executable or shutil.which("codex.cmd") or shutil.which("codex")
    if not codex:
        raise RuntimeError("Codex CLI not found")
    if args.auth_file is None and not os.environ.get("OPENAI_API_KEY"):
        raise RuntimeError("explicit --auth-file or OPENAI_API_KEY is required")
    # Validate the immutable preflight evidence before provisioning CODEX_HOME
    # or creating either the run or observer directory.
    preflight_path = args.preflight_report.resolve(strict=True)
    validate_preflight_report(preflight_path, run_id=args.run_id, task_digest=task_digest,
                              target=target, base_sha=args.base_sha,
                              baseline_manifest=args.baseline_manifest,
                              approval_record=args.approval_record)
    provision = provision_codex_home(framework_root=ROOT, run_dir=workspace.run_dir,
                                     observer_dir=workspace.observer_dir, auth_file=args.auth_file)
    config = tomllib.loads((ROOT / ".codex" / "config.toml").read_text(encoding="utf-8"))
    workspace.initialize(build_manifest(run_id=args.run_id, task=task, task_digest=task_digest,
        repository=args.repository, base_sha=args.base_sha, target=target, codex=codex,
        config=config, provision=provision, instance_id=args.instance_id,
        experimental_case=args.experimental_case, baseline_manifest=args.baseline_manifest,
        approval_record=args.approval_record))
    (workspace.observer_dir / "task.md").write_bytes(task_path.read_bytes())
    (workspace.observer_dir / "preflight-report.json").write_bytes(preflight_path.read_bytes())
    client = AppServerClient(RawTraceCollector(workspace.raw_events_path), executable=codex,
        strict_config=True, cwd=target, env={**os.environ, "CODEX_HOME": str(provision["codex_home"])},
        stderr_path=workspace.run_dir / "app-server-d30.stderr.log")
    session = NativeResumptionSession(workspace=workspace, client=client, target_repo=target)
    store = HumanDecisionStore(workspace)
    decisions: list[dict] = []
    observations: list[dict] = []
    artifact_identity_blocked = False
    final_reviews: dict[str, GateReview] = {}
    try:
        first = session.start(external_task_request(task=task, target_repo=target,
            repository=args.repository, base_sha=args.base_sha), timeout=args.timeout)
        observations.append({"turn_id": first.turn_id, "history_recovery": first.history_recovery,
                            "history_error": first.history_error})
        write_resumption_status(workspace, technical_status="TURN_COMPLETED", process_state="APP_SERVER_ALIVE",
            root_thread_id=session.root_thread_id, initial_turn_id=session.initial_turn_id,
            task_sha256=task_digest, turn_count=1, observations=observations)
        while True:
            if any(event.get("event") == "RUN_COMPLETED" for event in workspace.events.read()):
                final_ids_approved = set(final_reviews)
                if final_ids_approved == {"S07/S08"}:
                    final_review = final_reviews["S07/S08"]
                elif final_ids_approved == {"S07", "S08"}:
                    final_review = FinalReviewSet((final_reviews["S07"], final_reviews["S08"]))
                else:
                    write_resumption_status(workspace,
                                            terminal_status="RUN_COMPLETED_WITHOUT_FINAL_DECISION",
                                            process_state="APP_SERVER_ALIVE", decisions=decisions)
                    return 1
                write_resumption_status(workspace, terminal_status="RUN_COMPLETED_OBSERVED",
                                        process_state="APP_SERVER_ALIVE", decisions=decisions)
                try:
                    capture_ref = capture_evaluation_patch(
                        workspace, target, final_review, after_completion=True)
                    write_resumption_status(workspace, evaluation_patch_capture_ref=str(capture_ref))
                except (OSError, ValueError, RuntimeError) as exc:
                    write_resumption_status(workspace, evaluation_patch_capture_error=
                                            f"{type(exc).__name__}: {exc}")
                return 0
            ids = pending_gate_ids(workspace)
            final_ids = [gate_id for gate_id in ("S07/S08", "S07", "S08") if gate_id in ids]
            if final_ids:
                final_decisions = []
                for gate_id in final_ids:
                    try:
                        review = store.pending_gate(gate_id)
                    except (ArtifactRevisionConflict, PhysicalArtifactDigestMismatch) as exc:
                        if gate_id != "S07/S08":
                            raise
                        review = store.pending_gate(gate_id, observe_inconsistent=True)
                        write_resumption_status(workspace, artifact_identity_error=
                                                f"{type(exc).__name__}: {exc}")
                    write_resumption_status(workspace, review_anomalies=list(review.review_anomalies))
                    decision = interactive_decision(store, review)
                    if decision is None:
                        write_resumption_status(workspace, capture_status=f"PAUSED_AT_{gate_id}_PENDING",
                            process_state="APP_SERVER_ALIVE", decisions=decisions)
                        return 0
                    decisions.append(decision.to_dict())
                    final_decisions.append(decision)
                    if decision.outcome == "APPROVED":
                        final_reviews[gate_id] = review
                    if decision.outcome == "REJECTED":
                        write_resumption_status(workspace, capture_status=f"STOPPED_AT_{gate_id}_{decision.outcome}",
                            process_state="APP_SERVER_ALIVE", decisions=decisions)
                        return 0
                    if decision.outcome == "FEEDBACK":
                        write_resumption_status(workspace, gate_status="PENDING", decisions=decisions)
                observation = session.continue_after_decisions(tuple(final_decisions), timeout=args.timeout)
                observations.append({"turn_id": observation.turn_id, "history_recovery": observation.history_recovery,
                                     "history_error": observation.history_error})
                write_resumption_status(workspace, process_state="APP_SERVER_ALIVE", observations=observations,
                                        decisions=decisions, turn_count=len(observations))
                continue
            gate_id = next((candidate for candidate in ("S01", "S02") if candidate in ids), None)
            if gate_id is None:
                if any(decision.get("gate_id") in {"S07", "S08", "S07/S08"}
                       and decision.get("outcome") == "APPROVED" for decision in decisions):
                    write_resumption_status(workspace, terminal_status="TURN_COMPLETED_WITHOUT_RUN_COMPLETED",
                                            process_state="APP_SERVER_ALIVE", decisions=decisions)
                    return 0
                raise RuntimeError(f"native turn completed without a recognized pending Gate; observed={ids}")
            review = store.pending_gate(gate_id)
            write_resumption_status(workspace, review_anomalies=list(review.review_anomalies))
            decision = interactive_decision(store, review)
            if decision is None:
                write_resumption_status(workspace, capture_status=f"PAUSED_AT_{gate_id}_PENDING",
                    process_state="APP_SERVER_ALIVE", decisions=decisions)
                return 0
            decisions.append(decision.to_dict())
            if decision.outcome != "APPROVED":
                write_resumption_status(workspace, capture_status=f"STOPPED_AT_{gate_id}_{decision.outcome}",
                    process_state="APP_SERVER_ALIVE", decisions=decisions)
                return 0
            observation = session.continue_after_decision(decision, timeout=args.timeout)
            observations.append({"turn_id": observation.turn_id, "history_recovery": observation.history_recovery,
                                 "history_error": observation.history_error})
            write_resumption_status(workspace, process_state="APP_SERVER_ALIVE", decisions=decisions,
                                    observations=observations, turn_count=len(observations))
    except ArtifactRevisionConflict as exc:
        artifact_identity_blocked = True
        write_resumption_status(workspace, terminal_status="BLOCKED_ARTIFACT_REVISION_CONFLICT",
                                gate_status="PENDING", artifact_identity_error=str(exc),
                                decisions=decisions)
        return 1
    except GateRequestError as exc:
        record_gate_request_block(workspace, exc, decisions)
        return 1
    except PhysicalArtifactDigestMismatch as exc:
        write_resumption_status(workspace, terminal_status="BLOCKED_ARTIFACT_DIGEST_MISMATCH",
                                gate_status="PENDING", artifact_identity_error=str(exc),
                                decisions=decisions)
        return 1
    except Exception as exc:
        record_instrumental_exception(workspace, exc, decisions)
        raise
    finally:
        try:
            exit_code = session.close()
        except Exception as exc:
            current = json.loads(workspace.status_path.read_text(encoding="utf-8")) \
                if workspace.status_path.is_file() else {}
            write_resumption_status(workspace, process_state="STOP_ERROR",
                                    terminal_status=current.get("terminal_status") or "INSTRUMENTAL_EXCEPTION",
                                    app_server_stop_error={"type": type(exc).__name__,
                                                           "message": str(exc)})
            raise
        current = json.loads(workspace.status_path.read_text(encoding="utf-8")) \
            if workspace.status_path.is_file() else {}
        patch_status = evaluation_capture_status(
            current, observations=bool(observations),
            artifact_identity_blocked=artifact_identity_blocked)
        write_resumption_status(workspace, process_state="STOPPED", app_server_exit_code=exit_code,
                                capture_status=patch_status)


if __name__ == "__main__":
    raise SystemExit(main())
