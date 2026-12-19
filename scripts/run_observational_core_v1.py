"""Phase-1 entry point: one autonomous Orchestrator turn, no Python stage plan.

Usage: python scripts/run_observational_core_v1.py --run-id SMOKE-H1-001
       --task path/to/sanitized-task.json --target-repo path/to/checkout

This is NOT the frozen FeatureBench P0 execution command.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import tomllib
from pathlib import Path

from core_v1.baseline import scaffolding_digests, sha256_file
from core_v1.codex_home import provision_codex_home
from core_v1.events import utc_now
from core_v1.featurebench import ensure_exact_base, load_task_descriptor
from core_v1.observational_runner import ObservationalRunner
from core_v1.run import RunWorkspace
from core_v1.storage import sha256_text
from core_v1.trace_collector import AppServerClient, RawTraceCollector


ROOT = Path(__file__).resolve().parents[1]


def _command(args: list[str], *, cwd: Path | None = None) -> str:
    completed = subprocess.run(
        args, cwd=cwd, text=True, capture_output=True, check=False,
    )
    if completed.returncode:
        raise RuntimeError(
            f"command failed: {args[0]!r}: {completed.stderr.strip()}"
        )
    return completed.stdout.strip()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Core-V1 Phase-1 native autonomous Orchestrator smoke run."
    )
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--target-repo", type=Path, required=True)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--task", type=Path, help="Sanitized FeatureBench task descriptor")
    source.add_argument("--prompt-file", type=Path, help="Plain UTF-8 task objective")
    parser.add_argument("--repository", help="Required with --prompt-file")
    parser.add_argument("--base-sha", help="Required with --prompt-file")
    parser.add_argument("--timeout", type=float, default=1200.0)
    parser.add_argument("--codex-executable", default=None)
    parser.add_argument("--auth-file", type=Path, default=None,
                        help="Explicit opt-in: copy Codex auth.json into the isolated home; never archived")
    args = parser.parse_args()

    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}", args.run_id) or ".." in args.run_id:
        parser.error("--run-id must be a simple unique identifier")
    if args.timeout <= 0:
        parser.error("--timeout must be positive")

    target_repo = args.target_repo.resolve(strict=True)
    if not target_repo.is_dir():
        parser.error("--target-repo must be a directory")
    if target_repo == ROOT:
        parser.error("use a separate target checkout, not the framework repository")

    if args.task is not None:
        task = load_task_descriptor(args.task)
        statement, repository, base_sha = (
            task.problem_statement, task.repository, task.base_sha,
        )
        task_identity = {"instance_id": task.instance_id, "dataset_version": task.dataset_version}
    else:
        if not args.repository or not args.base_sha:
            parser.error("--repository and --base-sha are required with --prompt-file")
        statement = args.prompt_file.read_text(encoding="utf-8")
        repository, base_sha = args.repository, args.base_sha
        task_identity = None
    if not statement.strip():
        parser.error("the task objective cannot be empty")

    # A pre-run baseline guard is for reproducibility, not semantic
    # enforcement. Deviations occurring during execution are retained.
    ensure_exact_base(target_repo, expected_base_sha=base_sha, require_clean=True)
    workspace = RunWorkspace(ROOT, args.run_id)
    if workspace.run_dir.exists():
        raise FileExistsError(
            f"run already exists: {workspace.run_dir}; use a new --run-id"
        )

    codex = args.codex_executable or shutil.which("codex.cmd") or shutil.which("codex")
    if not codex:
        raise RuntimeError("Codex CLI not found; install Codex before the smoke run")

    # CODEX_HOME is per-run. Never read or copy user credentials implicitly.
    if args.auth_file is None and not os.environ.get("OPENAI_API_KEY"):
        raise RuntimeError(
            "isolated CODEX_HOME requires explicit --auth-file /path/to/auth.json "
            "or OPENAI_API_KEY in the environment"
        )
    provision = provision_codex_home(
        framework_root=ROOT,
        run_dir=workspace.run_dir,
        observer_dir=workspace.observer_dir,
        auth_file=args.auth_file,
    )
    config = tomllib.loads((ROOT / ".codex" / "config.toml").read_text(encoding="utf-8"))
    workspace.initialize({
        "run_id": args.run_id,
        "run_kind": "phase1-observational-smoke",
        "framework_version": "core-v1/0.1.0",
        "pim_domain_version": "Core-V1-v5",
        "pim_sequence_version": "Core-V1-v5",
        "obligations_version": "Core-V1-v8",
        "repository": repository,
        "base_sha": base_sha,
        "target_repo_path": str(target_repo),
        "task_identity": task_identity,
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
        "codex_home_provisioning_ref": str(workspace.provisioning_path),
        **scaffolding_digests(ROOT),
        "framework_head": _command(["git", "rev-parse", "HEAD"], cwd=ROOT),
        "execution_surface": "D23 isolated CODEX_HOME; target cwd stable; agent-led App Server",
        "started_at": utc_now(),
        "finished_at": None,
    })
    client = AppServerClient(
        RawTraceCollector(workspace.raw_events_path),
        executable=codex,
        strict_config=True,
        cwd=target_repo,
        env={**os.environ, "CODEX_HOME": str(provision["codex_home"])},
        stderr_path=workspace.run_dir / "app-server-observational.stderr.log",
    )
    collection = tomllib.loads(
        (ROOT / ".framework" / "observability.toml").read_text(encoding="utf-8")
    )["collection"]
    result = ObservationalRunner(
        workspace=workspace,
        client=client,
        child_settle_seconds=float(collection["child_settle_seconds"]),
        child_poll_seconds=float(collection["child_poll_seconds"]),
        recover_root_history=bool(collection["recover_root_history"]),
    ).execute(
        statement=statement,
        target_repo=target_repo,
        timeout=args.timeout,
    )
    print(json.dumps({
        "run_id": result.run_id,
        "technical_status": result.technical_status,
        "turn_status": result.turn_status,
        "capture_status": result.capture_status,
        "active_or_unresolved_children": result.active_or_unresolved_children,
        "root_history_recovery": result.root_history_recovery,
        "root_thread_id": result.root_thread_id,
        "codex_home_provisioning_path": str(workspace.provisioning_path),
        "root_turn_id": result.root_turn_id,
        "raw_events_path": str(workspace.raw_events_path),
        "status_path": str(workspace.status_path),
        "error": result.error,
    }, indent=2, ensure_ascii=False))
    # Capture completeness is a technical exit condition, not process conformance.
    return 0 if (
        result.technical_status == "TURN_COMPLETED"
        and result.capture_status == "CAPTURE_FINALIZED"
    ) else 2


if __name__ == "__main__":
    raise SystemExit(main())
