"""Safe staged entrypoint for the Core V1 isolated Security checkpoint.

Examples (after freeze and explicit human approval for --execute):
  python scripts/run_core_v1_synthetic_stage.py --run-id ... \
      --expected-sha <40-hex> --stage candidate --preflight
  python scripts/run_core_v1_synthetic_stage.py --run-id ... \
      --expected-sha <40-hex> --stage candidate --execute

--preflight never creates runs or starts Codex. --execute advances exactly
one independently authorized stage, and never auto-replays a predecessor.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

from smoke_core_v1_run_identity import (
    BASELINE_SHA_ENV,
    RUN_ID_ENV,
    assert_run_baseline,
    require_frozen_head,
    validate_run_id,
)

ROOT = Path(__file__).absolute().parents[1]


def _git(*args: str) -> str:
    result = subprocess.run(
        ["git", *args], cwd=ROOT, text=True,
        encoding="utf-8", capture_output=True, check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {result.stderr.strip()}")
    return result.stdout.strip()


def _check_config() -> dict[str, object]:
    cfg = tomllib.loads(
        (ROOT / ".codex" / "config.toml").read_text(encoding="utf-8")
    )
    checks = {
        "sandbox_mode": cfg.get("sandbox_mode") == "workspace-write",
        "network_access": cfg.get("sandbox_workspace_write", {}).get(
            "network_access"
        ) is False,
        "approval_policy": cfg.get("approval_policy") == "never",
        "agents_enabled": cfg.get("agents", {}).get("enabled") is True,
        "max_concurrent_subagents": cfg.get("agents", {}).get(
            "max_concurrent_threads_per_session"
        ) == 1,
    }
    if not all(checks.values()):
        raise RuntimeError(f"Codex frozen sandbox/config mismatch: {checks}")
    return checks


def _preflight(stage: str, run_id: str, expected_sha: str) -> dict:
    """Read-only preflight. Never create, rename, run or amend a checkpoint."""
    head = _git("rev-parse", "HEAD")
    require_frozen_head(head)
    if head != expected_sha:
        raise RuntimeError("framework HEAD differs from the selected frozen SHA")
    branch = _git("branch", "--show-current")
    if branch != "build/core-v1-runtime":
        raise RuntimeError(f"unexpected framework branch: {branch}")
    dirty = _git("status", "--porcelain")
    if dirty:
        raise RuntimeError("framework working tree must be clean: " + dirty)

    config = _check_config()
    executable = shutil.which("codex.cmd")
    if executable is None:
        raise RuntimeError("codex.cmd unavailable; Windows native preflight required")
    tool_version = subprocess.run(
        [executable, "--version"], cwd=ROOT,
        capture_output=True, text=True, check=False,
    )
    if tool_version.returncode != 0:
        raise RuntimeError("codex.cmd --version returned nonzero status")

    # Import AFTER the environment is set so agent/Artifact/Handoff
    # identities have the same run_id across every independently launched
    # native App Server session.
    import smoke_core_v1_candidate as candidate
    import smoke_core_v1_correction_loop as correction
    import smoke_core_v1_iterative_correction as iterative
    import smoke_core_v1_security_checkpoint as security
    from core_v1.run import RunWorkspace

    if len({candidate.RUN_ID, correction.RUN_ID, iterative.RUN_ID, security.RUN_ID, run_id}) != 1:
        raise RuntimeError("cross-stage run identity mismatch")
    workspace = RunWorkspace(ROOT, run_id)
    run_exists = workspace.run_dir.exists() or workspace.run_dir.is_symlink()
    if stage == "candidate":
        if run_exists:
            raise RuntimeError(
                "candidate run path exists: refusing overwrite or retry "
                f"within the same run: {workspace.run_dir}"
            )
    else:
        manifest = assert_run_baseline(
            workspace, framework_head=head, feature_id=candidate.FEATURE_ID
        )
        if not manifest.get("base_sha") or not manifest.get("repository"):
            raise RuntimeError("missing immutable candidate base sha/repository")
        if stage in {"correction", "correction-r3"}:
            next_revision = 2 if stage == "correction" else 3
            if not iterative.predecessor_ready(workspace, next_revision):
                raise RuntimeError(
                    "prior revision is not a verified native FAIL with the "
                    "exact published artifact triplet; refusing replay"
                )
        if stage == "security" and not security._checkpoint_ready(workspace):
            raise RuntimeError(
                "security checkpoint lacks the exact same-SHA verified "
                "ChangeSet/TestSuite/ExecutionTrace; refusing implicit replay"
            )

    return {
        "status": "PASS", "execution_started": False,
        "stage": stage, "run_id": run_id,
        "feature_id": candidate.FEATURE_ID,
        "max_verifications": iterative.MAX_VERIFICATIONS,
        "framework_head": head, "framework_branch": branch,
        "run_dir": str(workspace.run_dir),
        "run_dir_exists": run_exists,
        "python_version": sys.version.split()[0],
        "codex_version": tool_version.stdout.strip(),
        "config_checks": config,
        "next_action": "EXPLICIT_AUTHORIZATION_REQUIRED_FOR_EXECUTION",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run exactly one approved Core V1 synthetic stage safely."
    )
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--expected-sha", required=True)
    parser.add_argument(
        "--stage", choices=("candidate", "correction", "correction-r3", "security"),
        required=True,
    )
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument("--preflight", action="store_true")
    actions.add_argument("--execute", action="store_true")
    args = parser.parse_args(argv)
    run_id = validate_run_id(args.run_id)
    if re.fullmatch(r"[0-9a-f]{40}", args.expected_sha) is None:
        parser.error("--expected-sha requires an exact 40-hex commit SHA")

    # No stage module may be imported before the identity is selected.
    os.environ[RUN_ID_ENV] = run_id
    os.environ[BASELINE_SHA_ENV] = args.expected_sha
    report = _preflight(args.stage, run_id, args.expected_sha)
    print(json.dumps(report, indent=2, ensure_ascii=False))

    if args.preflight:
        return 0
    # Stage execution requires an intentional, separate --execute action.
    # Each stage is separately authorized by the user, outside this script.
    if args.stage == "candidate":
        import smoke_core_v1_candidate as candidate
        return candidate.main(require_initial_failure=True)
    if args.stage in {"correction", "correction-r3"}:
        import smoke_core_v1_iterative_correction as iterative
        return iterative.run_iteration(
            2 if args.stage == "correction" else 3
        )
    import smoke_core_v1_security_checkpoint as security
    return security.main()


if __name__ == "__main__":
    raise SystemExit(main())
