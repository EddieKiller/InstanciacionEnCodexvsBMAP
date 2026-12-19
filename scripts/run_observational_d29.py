"""D29 native continuation: S01/S02 approvals through S07/S08 pending.

The observer records real HumanActor decisions and transports only their exact
evidence. Native Orchestrator behavior chooses specialists, Handoffs and
Artifacts; this script does not schedule or synthesize them.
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
from core_v1.resumption import HumanDecisionStore, NativeResumptionSession, write_resumption_status
from core_v1.run import RunWorkspace
from core_v1.storage import sha256_text
from core_v1.trace_collector import AppServerClient, RawTraceCollector

ROOT = Path(__file__).resolve().parents[1]


def command(args: list[str], *, cwd: Path | None = None) -> str:
    result = subprocess.run(args, cwd=cwd, text=True, capture_output=True, check=False)
    if result.returncode:
        raise RuntimeError(f"command failed: {args[0]!r}: {result.stderr.strip()}")
    return result.stdout.strip()


def manifest(*, run_id: str, statement: str, repository: str, base_sha: str,
             target_repo: Path, codex: str, config: dict, provision: dict) -> dict:
    return {
        "run_id": run_id, "run_kind": "d29-native-s02-to-security-review",
        "framework_version": "core-v1/0.1.0", "pim_domain_version": "Core-V1-v5",
        "pim_sequence_version": "Core-V1-v5", "obligations_version": "Core-V1-v8",
        "repository": repository, "base_sha": base_sha, "target_repo_path": str(target_repo),
        "problem_statement_digest": sha256_text(statement), "codex_version": command([codex, "--version"]),
        "model": config["model"], "reasoning_effort": config["model_reasoning_effort"],
        "sandbox_mode": config["sandbox_mode"],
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


def pending_gate_ids(workspace: RunWorkspace) -> list[str]:
    """Discover candidate pending IDs; HumanDecisionStore validates each review."""
    latest: dict[str, str] = {}
    for event in workspace.events.read():
        gate = event.get("gate") if event.get("event") == "GATE_REQUESTED" else None
        if isinstance(gate, dict) and isinstance(gate.get("gate_id"), str):
            latest[gate["gate_id"]] = str(gate.get("status"))
        decided = event.get("gate") if event.get("event") == "GATE_DECIDED" else None
        if isinstance(decided, dict) and isinstance(decided.get("gate_id"), str):
            latest[decided["gate_id"]] = str(decided.get("status"))
        if event.get("event") == "GATE_REVIEW_UPDATED" and isinstance(event.get("gate_id"), str):
            latest[event["gate_id"]] = str(event.get("status", "PENDING"))
    return [gate_id for gate_id, status in latest.items() if status == "PENDING"]


def print_review(review) -> None:
    print(f"Pending Gate: {review.gate['gate_id']}")
    print(f"Purpose: {review.gate.get('purpose', '')}")
    for anomaly in review.review_anomalies:
        print(f"  OBSERVATIONAL RECOVERY: {json.dumps(anomaly, ensure_ascii=False)}")
        print("  Original Gate review set remains VIOLATED under D22; recovered associations require an explicit HumanActor decision.")
    for item in review.artifacts:
        path = Path(item.get("snapshot_path") or item["physical_path"])
        print(f"Artifact: {item['artifact_ref']}")
        print(f"  ref={item['ref']}")
        print(f"  resolution_mode={item['resolution_mode']}")
        if item["resolution_mode"] == "FRAMEWORK_PARENT_RELATIVE":
            print("  observational_note=published ref includes framework directory name")
        if item["resolution_mode"] == "FRAMEWORK_DIRECTORY_RELATIVE":
            print("  observational_note=published ref is relative to .framework; assess under D22")
        print(f"  digest={item['digest']}")
        if item.get("anomaly"):
            print(f"  ARCHITECTURAL ANOMALY: {item['anomaly']}")
            print("  Decision below concerns these physical bytes; it does not certify the logical Artifact revision.")
        print("  content:")
        print(path.read_text(encoding="utf-8"))


def interactive_decision(store: HumanDecisionStore, review):
    print_review(review)
    print("\nNo decision is inferred from silence. Type 'exit' to leave this Gate PENDING.")
    actor = ""
    while not actor:
        actor = input("HumanActor ID: ").strip()
        if not actor:
            print("HumanActor ID cannot be empty.")
    while True:
        choice = input("Decision [approve/reject/feedback/exit]: ").strip().lower()
        if choice not in {"approve", "reject", "feedback", "exit"}:
            print("Invalid decision. Valid options: approve, reject, feedback, exit.")
            continue
        feedback = None
        if choice == "feedback":
            feedback = input("Feedback (required): ").strip()
            if not feedback:
                print("Feedback cannot be empty.")
                continue
        confirmation = input(f"Type {choice.upper()} to confirm explicitly: ").strip().lower()
        if confirmation != choice:
            print("Confirmation did not match; no decision was recorded.")
            continue
        if choice == "exit":
            return None
        outcome = {"approve": "APPROVED", "reject": "REJECTED", "feedback": "FEEDBACK"}[choice]
        return store.record(review, human_actor_id=actor, outcome=outcome, feedback=feedback)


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
    ensure_exact_base(target, expected_base_sha=args.base_sha, require_clean=True)
    workspace = RunWorkspace(ROOT, args.run_id)
    if workspace.run_dir.exists() or workspace.observer_dir.exists():
        raise FileExistsError(f"run already exists: {args.run_id}")
    codex = args.codex_executable or shutil.which("codex.cmd") or shutil.which("codex")
    if not codex:
        raise RuntimeError("Codex CLI not found")
    if args.auth_file is None and not os.environ.get("OPENAI_API_KEY"):
        raise RuntimeError("explicit --auth-file or OPENAI_API_KEY is required")
    provision = provision_codex_home(framework_root=ROOT, run_dir=workspace.run_dir,
                                     observer_dir=workspace.observer_dir, auth_file=args.auth_file)
    import tomllib
    config = tomllib.loads((ROOT / ".codex" / "config.toml").read_text(encoding="utf-8"))
    workspace.initialize(manifest(run_id=args.run_id, statement=statement, repository=args.repository,
                                  base_sha=args.base_sha, target_repo=target, codex=codex,
                                  config=config, provision=provision))
    client = AppServerClient(RawTraceCollector(workspace.raw_events_path), executable=codex,
        strict_config=True, cwd=target, env={**os.environ, "CODEX_HOME": str(provision["codex_home"])},
        stderr_path=workspace.run_dir / "app-server-d29.stderr.log")
    session = NativeResumptionSession(workspace=workspace, client=client, target_repo=target)
    store = HumanDecisionStore(workspace)
    decisions: list[dict] = []
    observations: list[dict] = []
    try:
        from core_v1.observational_runner import initial_request
        first = session.start(initial_request(statement=statement, target_repo=target,
            repository=args.repository, base_sha=args.base_sha), timeout=args.timeout)
        observations.append({"turn_id": first.turn_id, "history_recovery": first.history_recovery,
                            "history_error": first.history_error})
        write_resumption_status(workspace, technical_status="TURN_COMPLETED",
            process_state="APP_SERVER_ALIVE", root_thread_id=session.root_thread_id,
            initial_turn_id=session.initial_turn_id, turn_count=1, gate_status="PENDING")
        while True:
            ids = pending_gate_ids(workspace)
            final_ids = [gate_id for gate_id in ids if gate_id in {"S07", "S08", "S07/S08"}]
            if final_ids:
                write_resumption_status(workspace, capture_status="STOPPED_AT_S07_S08_PENDING",
                    process_state="APP_SERVER_ALIVE", pending_gate_ids=final_ids,
                    decisions=decisions, observations=observations)
                print(json.dumps({"run_id": args.run_id, "root_thread_id": session.root_thread_id,
                    "status": "S07_S08_PENDING", "pending_gate_ids": final_ids,
                    "same_root_thread": True, "decisions": decisions}, indent=2))
                return 0
            gate_id = next((candidate for candidate in ("S01", "S02") if candidate in ids), None)
            if gate_id is None:
                raise RuntimeError(f"native turn completed without expected pending Gate; observed={ids}")
            review = store.pending_gate(gate_id)
            if gate_id == "S01" and decisions:
                raise RuntimeError("S01 was requested again after a prior decision")
            if gate_id == "S02" and not any(d["gate_id"] == "S01" and d["outcome"] == "APPROVED" for d in decisions):
                raise RuntimeError("S02 requested before approved S01")
            write_resumption_status(workspace, gate_id=gate_id, gate_status="PENDING",
                                    review_artifact_refs=[a["artifact_ref"] for a in review.artifacts],
                                    review_anomalies=list(review.review_anomalies))
            decision = interactive_decision(store, review)
            if decision is None:
                write_resumption_status(workspace, capture_status=f"PAUSED_AT_{gate_id}_PENDING",
                    process_state="APP_SERVER_ALIVE", decisions=decisions)
                print(json.dumps({"run_id": args.run_id, "root_thread_id": session.root_thread_id,
                    "status": f"{gate_id}_PENDING", "process_state": "APP_SERVER_ALIVE"}, indent=2))
                return 0
            decisions.append(decision.to_dict())
            write_resumption_status(workspace, decisions=decisions,
                gate_status=decision.outcome if decision.outcome != "FEEDBACK" else "PENDING")
            if decision.outcome != "APPROVED":
                write_resumption_status(workspace, capture_status=f"STOPPED_AT_{gate_id}_{decision.outcome}",
                    process_state="APP_SERVER_ALIVE", normal_path_continued=False)
                return 0
            observation = session.continue_after_decision(decision, timeout=args.timeout)
            observations.append({"turn_id": observation.turn_id, "history_recovery": observation.history_recovery,
                                 "history_error": observation.history_error})
            write_resumption_status(workspace, process_state="APP_SERVER_ALIVE",
                                    turn_count=len(observations), observations=observations)
    finally:
        exit_code = session.close()
        current = {"process_state": "STOPPED", "app_server_exit_code": exit_code}
        if decisions and decisions[-1]["outcome"] == "APPROVED" and len(observations) >= 3:
            current["capture_status"] = "CAPTURE_FINALIZED"
        write_resumption_status(workspace, **current)


if __name__ == "__main__":
    raise SystemExit(main())
