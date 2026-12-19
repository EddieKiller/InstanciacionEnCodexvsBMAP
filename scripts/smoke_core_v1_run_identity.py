"""Explicit, fail-closed identity for the three-stage synthetic Security run.

The legacy candidate id is retained only for module imports and existing
unit fixtures. Executing any stage requires a separately selected run id.
"""
from __future__ import annotations

import os
import re
from datetime import datetime
from pathlib import Path

from core_v1.run import RunWorkspace

RUN_ID_ENV = "CORE_V1_SYNTHETIC_RUN_ID"
BASELINE_SHA_ENV = "CORE_V1_SYNTHETIC_BASELINE_SHA"
LEGACY_RUN_ID = "SMOKE-CORE-V1-CANDIDATE"
MAX_VERIFICATIONS = 3
_RUN_PATTERN = re.compile(r"SMOKE-CORE-V1-SECURITY-(\d{8})-(\d{2})\Z")


def validate_run_id(value: str) -> str:
    if not isinstance(value, str):
        raise ValueError("synthetic security run id must be a string")
    match = _RUN_PATTERN.fullmatch(value)
    if match is None:
        raise ValueError(
            "run id must match SMOKE-CORE-V1-SECURITY-YYYYMMDD-NN "
            "(no paths, spaces, or legacy run ids)"
        )
    try:
        datetime.strptime(match.group(1), "%Y%m%d")
    except ValueError as exc:
        raise ValueError("invalid calendar date in run id") from exc
    return value


def configured_run_id() -> str:
    """For import-time constants only; never authorize execution by default."""
    raw = os.environ.get(RUN_ID_ENV)
    return validate_run_id(raw) if raw is not None else LEGACY_RUN_ID


def require_selected_run_id(bound_run_id: str) -> str:
    """Require an explicit choice equal to the import-time bound identity."""
    raw = os.environ.get(RUN_ID_ENV)
    if raw is None:
        raise RuntimeError(
            f"{RUN_ID_ENV} must be set explicitly before executing a "
            "synthetic stage (prefer run_core_v1_synthetic_stage.py)"
        )
    selected = validate_run_id(raw)
    if selected != bound_run_id:
        raise RuntimeError(
            "the selected run id changed after module import; restart "
            "with one consistent identity"
        )
    return selected


def require_frozen_head(actual_head: str) -> str:
    """Enforce an operator-frozen SHA, even for direct stage entrypoints."""
    selected = os.environ.get(BASELINE_SHA_ENV)
    if (
        not isinstance(selected, str)
        or re.fullmatch(r"[0-9a-f]{40}", selected) is None
        or selected != actual_head
    ):
        raise RuntimeError(
            f"{BASELINE_SHA_ENV} must equal current 40-hex Git HEAD; "
            "refusing an unfrozen or changed instrumentation baseline"
        )
    return selected


def candidate_feature_id(run_id: str) -> str:
    if run_id == LEGACY_RUN_ID:
        return "SYNTH-CANDIDATE"
    validate_run_id(run_id)
    return "SYNTH-CANDIDATE-" + run_id.rsplit("SECURITY-", 1)[1]


def reserve_new_run_dir(workspace: RunWorkspace) -> Path:
    """Atomically claim a new directory; NEVER remove or reuse old evidence."""
    require_selected_run_id(workspace.run_id)
    parent = (workspace.root / ".framework" / "runs").resolve()
    run_path = workspace.run_dir
    if run_path.parent.resolve() != parent:
        raise RuntimeError("run path escapes the approved runs directory")
    parent.mkdir(parents=True, exist_ok=True)
    try:
        run_path.mkdir(exist_ok=False)
    except FileExistsError as exc:
        raise RuntimeError(
            f"run directory already exists; refusing overwrite: {run_path}"
        ) from exc
    return run_path


def assert_run_baseline(
    workspace: RunWorkspace,
    *,
    framework_head: str,
    feature_id: str,
) -> dict:
    """Read-only predecessor validation on the exact immutable framework SHA."""
    require_selected_run_id(workspace.run_id)
    if not workspace.manifest_path.is_file():
        raise RuntimeError("missing run manifest")
    manifest = workspace.manifest()
    expected_target = (workspace.run_dir / "target-repo").resolve()
    if (
        manifest.get("run_id") != workspace.run_id
        or manifest.get("benchmark") != "synthetic"
        or manifest.get("instance_id") != feature_id
        or manifest.get("max_verifications") != MAX_VERIFICATIONS
        or manifest.get("instrumentation_version") != framework_head
        or manifest.get("normalizer_version") != framework_head
        or manifest.get("analyzer_version") != framework_head
        or manifest.get("target_repo_path") != str(expected_target)
        or not expected_target.is_dir()
    ):
        raise RuntimeError(
            "run identity, provenance, version, or candidate path mismatch"
        )
    return manifest
