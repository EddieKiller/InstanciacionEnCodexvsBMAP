"""Deterministic preflight for the D30 native App Server instrument.

This command validates prerequisites and writes a control report. It does not
start App Server, create semantic events, approve Gates, or execute a task.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tomllib

from core_v1.featurebench import ensure_exact_base
from core_v1.observational_runner import read_external_task
from core_v1.storage import write_json
from experiment_manifest import manifest_bytes, validate as validate_manifest
from featurebench_preparation import verify_preparation

ROOT = Path(__file__).resolve().parents[1]


def require_live_identity(live: dict, expected_run_id: str) -> None:
    if live.get("run_id") != expected_run_id:
        raise ValueError("live report belongs to another run")
REFERENCE_FILES = (
    "AGENTS.md",
    "docs/architecture/MANIFEST_CORE_V1_FINAL.md",
    "models/cim/goalModel_CIM_v4.txt",
    "models/pim/PIM_Dominio_Core_V1_v5.mmd",
    "models/pim/PIM_Sequence_Core_V1_v5.mmd",
    "models/psm/transformacion_PIM_PSM_Codex_Core_V1_frozen_v2.md",
    "docs/architecture/serializacion_operacional_core_v1_frozen_v3.md",
    ".framework/contracts.toml",
)


def run(args: list[str], cwd: Path = ROOT) -> str:
    result = subprocess.run(args, cwd=cwd, text=True, capture_output=True, check=False)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or f"command failed: {args[0]}")
    return result.stdout.strip()


def check(name: str, status: str, detail: str, evidence: str | None = None) -> dict[str, str]:
    result = {"name": name, "status": status, "detail": detail}
    if evidence:
        result["evidence"] = evidence
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task-file", required=True, type=Path)
    parser.add_argument("--target-repo", required=True, type=Path)
    parser.add_argument("--base-sha", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--report", required=True, type=Path)
    parser.add_argument("--live-report", type=Path, default=None)
    parser.add_argument("--expected-live-run-id")
    parser.add_argument("--baseline-manifest", type=Path)
    parser.add_argument("--preparation-manifest", type=Path)
    parser.add_argument("--approval-record", type=Path)
    args = parser.parse_args()
    if bool(args.expected_live_run_id) != bool(args.baseline_manifest):
        raise ValueError("formal preflight requires both live run identity and baseline manifest")
    if args.approval_record and not args.baseline_manifest:
        raise ValueError("baseline approval requires a formal manifest")
    if args.expected_live_run_id and not args.live_report:
        raise ValueError("expected live probe requires a live report")
    if args.expected_live_run_id and args.expected_live_run_id != args.run_id + "-LIVE":
        raise ValueError("expected live probe is not scoped to this run")
    if args.baseline_manifest:
        validate_manifest(args.baseline_manifest, root=ROOT)
    report: list[dict[str, str]] = []
    task_path = args.task_file.resolve()
    target = args.target_repo.resolve()
    prepared = None
    if args.baseline_manifest:
        expected_preparation = ROOT / "evaluation/featurebench/inputs" / args.run_id / "preparation.json"
        if args.preparation_manifest != expected_preparation:
            raise ValueError("formal preflight requires the exact run preparation manifest")
        prepared = verify_preparation(args.run_id, target)
        if prepared["prepared_base_sha"] != args.base_sha:
            raise ValueError("preflight target is not the prepared base")
    report.append(check("framework_git", "PASS", f"branch={run(['git', 'branch', '--show-current'])}; head={run(['git', 'rev-parse', 'HEAD'])}"))
    dirty = run(["git", "status", "--porcelain"])
    report.append(check("framework_worktree", "PASS" if not dirty else "FAIL", "clean" if not dirty else "uncommitted changes present"))
    try:
        task, task_digest = read_external_task(task_path)
        report.append(check("task_input", "PASS", f"bytes={len(task.encode('utf-8'))}; sha256={task_digest}", str(task_path)))
    except Exception as exc:
        task_digest = None
        report.append(check("task_input", "FAIL", f"{type(exc).__name__}: {exc}"))
    try:
        ensure_exact_base(target, expected_base_sha=args.base_sha, require_clean=True)
        report.append(check("target_checkout", "PASS", f"base_sha={args.base_sha}; clean={target}", str(target)))
    except Exception as exc:
        report.append(check("target_checkout", "FAIL", f"{type(exc).__name__}: {exc}", str(target)))
    run_dir = ROOT / ".framework" / "runs" / args.run_id
    observer_dir = ROOT / ".framework" / "observer-runs" / args.run_id
    report.append(check("new_run_id", "PASS" if not run_dir.exists() and not observer_dir.exists() else "FAIL",
                        "publication and observer roots are unused" if not run_dir.exists() and not observer_dir.exists() else "run roots already exist"))
    config_path = ROOT / ".codex" / "config.toml"
    try:
        config = tomllib.loads(config_path.read_text(encoding="utf-8"))
        effective = {
            "model": config.get("model"),
            "reasoning_effort": config.get("model_reasoning_effort"),
            "sandbox_mode": config.get("sandbox_mode"),
            "approval_policy": config.get("approval_policy"),
            "network_access": config.get("sandbox_workspace_write", {}).get("network_access"),
            "windows_sandbox": config.get("windows", {}).get("sandbox"),
        }
        good = (effective["sandbox_mode"] == "workspace-write"
                and effective["approval_policy"] == "never"
                and effective["network_access"] is False
                and effective["windows_sandbox"] == "unelevated")
        report.append(check("runtime_config", "PASS" if good else "FAIL", json.dumps(effective, sort_keys=True), str(config_path)))
    except Exception as exc:
        report.append(check("runtime_config", "FAIL", f"{type(exc).__name__}: {exc}"))
    missing = [item for item in REFERENCE_FILES if not (ROOT / item).is_file()]
    roles = sorted((ROOT / ".codex" / "agents").glob("*.toml"))
    skills = sorted((ROOT / ".agents" / "skills").glob("*/SKILL.md"))
    report.append(check("canonical_references", "PASS" if not missing else "FAIL", f"missing={missing}"))
    report.append(check("role_profiles", "PASS" if roles else "FAIL", f"count={len(roles)}"))
    report.append(check("skills_physical", "PASS" if skills else "FAIL", f"count={len(skills)}"))
    report.append(check("app_server_capability_discovery", "NOT_VERIFIED", "No skills/list or instructionSources RPC was assumed; verify only if the installed App Server exposes such interfaces."))
    report.append(check("protected_observer_write_denial", "NOT_VERIFIED", "Requires a live isolated App Server probe; this preflight does not start a run."))
    report.append(check("human_decision_state", "PASS", "No decisions or semantic Gate events are created by preflight."))
    report.append(check("credential_handling", "PASS", "Preflight does not read or copy auth.json."))
    report.append(check("platform", "PASS", f"python={platform.python_version()}; os={platform.platform()}; codex={shutil.which('codex.cmd') or shutil.which('codex') or 'NOT_FOUND'}"))
    if args.live_report is not None:
        live = json.loads(args.live_report.resolve(strict=True).read_text(encoding="utf-8"))
        if live.get("instrument") != "D30_LIVE_APPSERVER_PREFLIGHT":
            raise ValueError("live report has an unexpected instrument identity")
        if args.expected_live_run_id:
            require_live_identity(live, args.expected_live_run_id)
        if (live.get("framework_head") != run(["git", "rev-parse", "HEAD"])
                or live.get("target_repo") != str(target)
                or live.get("base_sha") != args.base_sha):
            raise ValueError("live report is stale for this framework/target/base")
        live_checks = live.get("checks", [])
        report = [item for item in report if item["name"] != "protected_observer_write_denial"]
        for item in live_checks:
            if item.get("name") == "live_d27_isolation":
                report.append({**item, "name": "protected_observer_write_denial"})
        report.extend(live_checks)
    else:
        report.append(check("live_preflight", "NOT_VERIFIED", "No live App Server report was supplied."))
    framework_head = run(["git", "rev-parse", "HEAD"])
    target_head = run(["git", "rev-parse", "HEAD"], cwd=target)
    result = {
        "instrument": "D30_PRE_P0_NATIVE_APPSERVER",
        "run_id": args.run_id,
        "framework_root": str(ROOT),
        "target_repo": str(target),
        "base_sha": args.base_sha,
        "framework_head": framework_head,
        "target_head": target_head,
        "task_file": str(task_path),
        "task_sha256": task_digest,
        **({"live_probe_run_id": args.expected_live_run_id,
            "live_report_sha256": manifest_bytes(args.live_report),
            "baseline_manifest_sha256": manifest_bytes(args.baseline_manifest),
            "preparation_manifest_sha256": prepared["preparation_manifest_sha256"],
            "source_base_sha": prepared["source_base_sha"],
            "prepared_tree_sha": prepared["prepared_tree_sha"]}
           if args.expected_live_run_id and args.baseline_manifest else {}),
        **({"approval_record_sha256": manifest_bytes(args.approval_record)}
           if args.approval_record else {}),
        "checks": report,
        "critical_failure": any(item["status"] == "FAIL" for item in report)
        or any(item["status"] == "NOT_VERIFIED" and item["name"] in {
            "skills_accessible", "protected_observer_write_denial",
            "live_preflight", "live_protocol", "live_d27_isolation",
        } for item in report),
        "note": "This is an instrumental preflight, not a P0 or end-to-end run.",
    }
    output = args.report.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    write_json(output, result)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 1 if result["critical_failure"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
