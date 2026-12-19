"""D28 live smoke: native S01 pause, real HumanActor decision, same-thread resume.

The process intentionally pauses for terminal input after S01. Python transports
the confirmed decision and observes the next native turn; it never selects the
next role or creates semantic Handoffs/Gates.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from core_v1.baseline import scaffolding_digests, sha256_file
from core_v1.codex_home import provision_codex_home
from core_v1.featurebench import ensure_exact_base
from core_v1.resumption import (
    HumanDecisionStore,
    NativeResumptionSession,
    write_resumption_status,
)
from core_v1.run import RunWorkspace
from core_v1.storage import sha256_text
from core_v1.trace_collector import AppServerClient, RawTraceCollector


ROOT = Path(__file__).resolve().parents[1]


def _command(args: list[str], *, cwd: Path | None = None) -> str:
    completed = subprocess.run(
        args, cwd=cwd, text=True, capture_output=True, check=False,
    )
    if completed.returncode:
        raise RuntimeError(f"command failed: {args[0]!r}: {completed.stderr.strip()}")
    return completed.stdout.strip()


def _manifest(*, run_id: str, statement: str, repository: str, base_sha: str,
              target_repo: Path, codex: str, config: dict, provision: dict) -> dict:
    return {
        "run_id": run_id,
        "run_kind": "d28-native-resumption-smoke",
        "framework_version": "core-v1/0.1.0",
        "pim_domain_version": "Core-V1-v5",
        "pim_sequence_version": "Core-V1-v5",
        "obligations_version": "Core-V1-v8",
        "repository": repository,
        "base_sha": base_sha,
        "target_repo_path": str(target_repo),
        "problem_statement_digest": sha256_text(statement),
        "codex_version": _command([codex, "--version"]),
        "model": config["model"],
        "reasoning_effort": config["model_reasoning_effort"],
        "sandbox_mode": config["sandbox_mode"],
        "network_access": config["sandbox_workspace_write"]["network_access"],
        "approval_policy": config["approval_policy"],
        "max_concurrent_subagents": config["agents"]["max_concurrent_threads_per_session"],
        "max_depth": config["agents"]["max_depth"],
        "codex_config_digest": sha256_file(ROOT / ".codex" / "config.toml"),
        "runtime_configuration_mode": provision["mode"],
        "codex_home_materialized_digest": provision["materialized_digest"],
        "codex_home_provisioning_ref": str(provision["observer_directory"] + "\\codex-home-provisioning.json"),
        **scaffolding_digests(ROOT),
        "framework_head": _command(["git", "rev-parse", "HEAD"], cwd=ROOT),
        "execution_surface": "D27 protected observer roots; same App Server process and root thread",
    }


def _print_review(review) -> None:
    print(f"Pending Gate: {review.gate['gate_id']}")
    print(f"Purpose: {review.gate.get('purpose', '')}")
    for item in review.artifacts:
        path = Path(item["ref"])
        if not path.is_absolute():
            path = ROOT / path
        print(f"Artifact: {item['artifact_ref']} ")
        print(f"  ref={item['ref']}")
        print(f"  digest={item['digest']}")
        print("  content:")
        print(path.read_text(encoding="utf-8"))


def _interactive_decision(store: HumanDecisionStore, review):
    _print_review(review)
    print("\nNo decision is inferred from silence. Type 'exit' to leave S01 PENDING.")
    actor = input("HumanActor ID: ").strip()
    choice = input("Decision [approve/reject/feedback/exit]: ").strip().lower()
    if choice == "exit":
        return None
    if choice not in {"approve", "reject", "feedback"}:
        raise ValueError("decision must be approve, reject, feedback or exit")
    confirmation = input(f"Type {choice.upper()} to confirm explicitly: ").strip().lower()
    if confirmation != choice:
        raise ValueError("explicit confirmation did not match the selected decision")
    feedback = input("Feedback (blank if none): ").strip() or None
    outcome = {"approve": "APPROVED", "reject": "REJECTED", "feedback": "FEEDBACK"}[choice]
    if outcome == "FEEDBACK" and not feedback:
        raise ValueError("feedback decision requires non-empty feedback")
    return store.record(
        review,
        human_actor_id=actor,
        outcome=outcome,
        feedback=feedback if outcome == "FEEDBACK" else None,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--target-repo", required=True, type=Path)
    parser.add_argument("--prompt-file", required=True, type=Path)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--base-sha", required=True)
    parser.add_argument("--timeout", type=float, default=1200.0)
    parser.add_argument("--codex-executable", default=None)
    parser.add_argument("--auth-file", type=Path, default=None)
    args = parser.parse_args()

    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}", args.run_id):
        parser.error("--run-id must be a simple unique identifier")
    target = args.target_repo.resolve(strict=True)
    statement = args.prompt_file.resolve(strict=True).read_text(encoding="utf-8").strip()
    if not statement:
        parser.error("prompt file must not be empty")
    ensure_exact_base(target, expected_base_sha=args.base_sha, require_clean=True)

    workspace = RunWorkspace(ROOT, args.run_id)
    if workspace.run_dir.exists() or workspace.observer_dir.exists():
        raise FileExistsError(f"run already exists: {args.run_id}")
    codex = args.codex_executable or shutil.which("codex.cmd") or shutil.which("codex")
    if not codex:
        raise RuntimeError("Codex CLI not found")
    if args.auth_file is None and not os.environ.get("OPENAI_API_KEY"):
        raise RuntimeError("explicit --auth-file or OPENAI_API_KEY is required")

    provision = provision_codex_home(
        framework_root=ROOT,
        run_dir=workspace.run_dir,
        observer_dir=workspace.observer_dir,
        auth_file=args.auth_file,
    )
    config = json.loads(json.dumps(__import__("tomllib").loads(
        (ROOT / ".codex" / "config.toml").read_text(encoding="utf-8")
    )))
    workspace.initialize(_manifest(
        run_id=args.run_id,
        statement=statement,
        repository=args.repository,
        base_sha=args.base_sha,
        target_repo=target,
        codex=codex,
        config=config,
        provision=provision,
    ))
    client = AppServerClient(
        RawTraceCollector(workspace.raw_events_path),
        executable=codex,
        strict_config=True,
        cwd=target,
        env={**os.environ, "CODEX_HOME": str(provision["codex_home"])},
        stderr_path=workspace.run_dir / "app-server-d28.stderr.log",
    )
    session = NativeResumptionSession(workspace=workspace, client=client, target_repo=target)
    store = HumanDecisionStore(workspace)
    closed = False
    try:
        from core_v1.observational_runner import initial_request
        first = session.start(
            initial_request(
                statement=statement,
                target_repo=target,
                repository=args.repository,
                base_sha=args.base_sha,
            ),
            timeout=args.timeout,
        )
        review = store.pending_gate("S01")
        write_resumption_status(
            workspace,
            technical_status="TURN_COMPLETED",
            capture_status="PAUSED_AT_S01_PENDING",
            process_state="APP_SERVER_ALIVE",
            root_thread_id=session.root_thread_id,
            initial_turn_id=session.initial_turn_id,
            initial_history_recovery=first.history_recovery,
            initial_history_error=first.history_error,
            gate_id="S01",
            gate_status="PENDING",
        )
        print(json.dumps({
            "run_id": args.run_id,
            "root_thread_id": session.root_thread_id,
            "initial_turn_id": session.initial_turn_id,
            "status": "S01_PENDING",
            "process_state": "APP_SERVER_ALIVE",
        }, indent=2))
        decision = _interactive_decision(store, review)
        if decision is None:
            print("S01 remains PENDING; no HumanActor decision was recorded.")
            return 0
        write_resumption_status(
            workspace,
            human_decision=decision.to_dict(),
            gate_status=decision.outcome if decision.outcome != "FEEDBACK" else "PENDING",
        )
        if decision.outcome != "APPROVED":
            print(json.dumps({"status": decision.outcome, "normal_path_continued": False}, indent=2))
            return 0
        second = session.continue_after_decision(decision, timeout=args.timeout)
        events = workspace.events.read()
        s02 = next((event.get("gate") for event in events
                    if event.get("event") == "GATE_REQUESTED"
                    and isinstance(event.get("gate"), dict)
                    and event["gate"].get("gate_id") == "S02"), None)
        plan = next((record for record in workspace.artifacts.all()
                     if record.artifact_type == "TechnicalPlan"), None)
        write_resumption_status(
            workspace,
            process_state="APP_SERVER_ALIVE",
            continuation_turn_id=session.continuation_turn_id,
            continuation_history_recovery=second.history_recovery,
            continuation_history_error=second.history_error,
            s02_status=s02.get("status") if s02 else None,
            technical_plan_ref=plan.ref if plan else None,
        )
        print(json.dumps({
            "run_id": args.run_id,
            "root_thread_id": session.root_thread_id,
            "initial_turn_id": session.initial_turn_id,
            "continuation_turn_id": session.continuation_turn_id,
            "same_root_thread": True,
            "technical_plan_published": plan is not None,
            "s02_status": s02.get("status") if s02 else None,
        }, indent=2))
        return 0
    finally:
        if not closed:
            exit_code = session.close()
            final_status = {
                "process_state": "STOPPED",
                "app_server_exit_code": exit_code,
                "finished_at": __import__("core_v1.events", fromlist=["utc_now"]).utc_now(),
            }
            if session.continuation_turn_id is not None:
                final_status["capture_status"] = "CAPTURE_FINALIZED"
            write_resumption_status(workspace, **final_status)


if __name__ == "__main__":
    raise SystemExit(main())
