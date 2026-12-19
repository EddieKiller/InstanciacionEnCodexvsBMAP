from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

from core_v1.baseline import baseline_matches, scaffolding_digests, sha256_file
from core_v1.featurebench import (
    ensure_exact_base,
    installed_featurebench_version,
    load_task_descriptor,
)
from core_v1.storage import sha256_text, write_json


ROOT = Path(__file__).resolve().parents[1]


def command(command: list[str], *, cwd: Path | None = None) -> str:
    completed = subprocess.run(
        command,
        cwd=cwd,
        text=True,
        capture_output=True,
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(
            f"command failed ({completed.returncode}): {' '.join(command)}\n"
            f"{completed.stderr.strip()}"
        )
    return completed.stdout.strip()


def main(*, expected_label: str | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate the frozen Core-V1 environment before a FeatureBench case."
    )
    parser.add_argument("--task", required=True)
    parser.add_argument("--target-repo", required=True)
    parser.add_argument("--output")
    args = parser.parse_args()

    task = load_task_descriptor(args.task)
    if sys.version_info < (3, 12):
        raise RuntimeError(
            "formal FeatureBench runs require Python 3.12 or newer"
        )
    if expected_label is not None and task.label != expected_label:
        raise ValueError(
            f"expected task label {expected_label}, got {task.label}"
        )

    cases = json.loads(
        (ROOT / "evaluation" / "featurebench" / "cases.json").read_text(
            encoding="utf-8"
        )
    )
    selected = [cases["pilot"], *cases["formal_cases"]]
    case = next(
        (row for row in selected if row["label"] == task.label),
        None,
    )
    if case is None:
        raise ValueError(
            f"task label {task.label!r} is not part of the frozen case selection"
        )
    expected = {
        "label": case["label"],
        "instance_id": case["instance_id"],
        "repository": case["repository"],
        "base_sha": case["base_sha"],
    }
    actual = {
        "label": task.label,
        "instance_id": task.instance_id,
        "repository": task.repository,
        "base_sha": task.base_sha,
    }
    if actual != expected:
        raise ValueError(
            f"task descriptor does not match frozen {task.label} selection: {actual}"
        )

    target_repo = Path(args.target_repo).resolve()
    ensure_exact_base(
        target_repo,
        expected_base_sha=task.base_sha,
        require_clean=True,
    )

    cfg = tomllib.loads(
        (ROOT / ".codex" / "config.toml").read_text(encoding="utf-8")
    )
    experimental = json.loads(
        (
            ROOT
            / "evaluation"
            / "featurebench"
            / "experimental-config.json"
        ).read_text(encoding="utf-8")
    )

    codex_executable = shutil.which("codex.cmd") or shutil.which("codex")
    if not codex_executable:
        raise RuntimeError("Codex CLI executable not found")

    fb_executable = shutil.which("fb")
    if not fb_executable:
        raise RuntimeError(
            "FeatureBench CLI 'fb' not found; install it before formal P0"
        )

    docker_executable = shutil.which("docker")
    if not docker_executable:
        raise RuntimeError("Docker executable not found")

    codex_version = command([codex_executable, "--version"])
    fb_version = installed_featurebench_version()
    docker_version = command([docker_executable, "--version"])
    command([docker_executable, "info"])

    expected_codex = experimental["codex_version"]
    expected_fb = experimental.get("featurebench_cli_version")
    if expected_fb and fb_version != f"featurebench {expected_fb}":
        raise RuntimeError(
            f"FeatureBench version mismatch: expected {expected_fb}, got {fb_version}"
        )
    if expected_codex not in codex_version:
        raise RuntimeError(
            f"Codex version mismatch: expected {expected_codex}, got {codex_version}"
        )

    checks = {
        "model": cfg.get("model") == experimental["model"],
        "reasoning_effort": (
            cfg.get("model_reasoning_effort")
            == experimental["reasoning_effort"]
        ),
        "sandbox_mode": (
            cfg.get("sandbox_mode") == experimental["sandbox_mode"]
        ),
        "network_access": (
            cfg.get("sandbox_workspace_write", {}).get("network_access")
            == experimental["network_access"]
        ),
        "approval_policy": (
            cfg.get("approval_policy") == experimental["approval_policy"]
        ),
        "max_concurrent_subagents": (
            cfg.get("agents", {}).get("max_concurrent_threads_per_session")
            == experimental["max_concurrent_subagents"]
        ),
        "subagent_model": (
            cfg.get("agents", {}).get("default_subagent_model")
            == experimental["model"]
        ),
        "subagent_reasoning": (
            cfg.get("agents", {}).get(
                "default_subagent_reasoning_effort"
            )
            == experimental["reasoning_effort"]
        ),
    }
    failed = [name for name, ok in checks.items() if not ok]
    if failed:
        raise RuntimeError(
            "experimental Codex configuration mismatch: "
            + ", ".join(failed)
        )

    framework_head = command(["git", "rev-parse", "HEAD"], cwd=ROOT)
    branch = command(
        ["git", "rev-parse", "--abbrev-ref", "HEAD"],
        cwd=ROOT,
    )
    framework_status = command(
        ["git", "status", "--porcelain"],
        cwd=ROOT,
    )
    if framework_status:
        raise RuntimeError(
            "framework working tree must be clean before formal P0"
        )

    current_baseline = {
        "framework_head": framework_head,
        **scaffolding_digests(ROOT),
        "codex_version_observed": codex_version,
        "featurebench_version_observed": fb_version,
        "experimental_config_sha256": sha256_file(
            ROOT / "evaluation" / "featurebench" / "experimental-config.json"
        ),
        "codex_config_sha256": sha256_file(ROOT / ".codex" / "config.toml"),
    }
    if task.label != "P0":
        frozen_path = ROOT / ".framework" / "frozen-baseline.json"
        if not frozen_path.is_file():
            raise RuntimeError(
                "E1-E3 require the validated P0 frozen baseline; "
                "run scripts/freeze_core_v1_baseline.py after P0"
            )
        frozen = json.loads(frozen_path.read_text(encoding="utf-8"))
        if not baseline_matches(frozen, current_baseline):
            raise RuntimeError(
                "formal case does not match the P0-frozen SHA, tool versions "
                "or scaffolding digests"
            )

    report = {
        "status": "PASS",
        "frozen_baseline_verified": task.label != "P0",
        "task": actual,
        "dataset_version": task.dataset_version,
        "split": task.split,
        "framework_head": framework_head,
        "framework_branch": branch,
        "target_repo": str(target_repo),
        "codex_version_observed": codex_version,
        "featurebench_version_observed": fb_version,
        "docker_version_observed": docker_version,
        "execution_surface": "python Core-V1 control plane -> codex app-server",
        "oracle_surface": "external FeatureBench fb eval",
        "config_checks": checks,
        "problem_statement_digest": sha256_text(task.problem_statement),
    }
    output = (
        Path(args.output)
        if args.output
        else Path(
            "evaluation"
        ) / "featurebench" / f"preflight-{task.label.lower()}.json"
    )
    write_json(ROOT / output, report)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
