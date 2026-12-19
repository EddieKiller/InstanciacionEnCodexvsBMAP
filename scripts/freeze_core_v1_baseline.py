from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

from core_v1.baseline import scaffolding_digests, sha256_file
from core_v1.run import RunWorkspace
from core_v1.storage import write_json


ROOT = Path(__file__).resolve().parents[1]


def command(*args: str) -> str:
    result = subprocess.run(
        ["git", *args], cwd=ROOT, text=True,
        capture_output=True, check=True,
    )
    return result.stdout.strip()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Freeze the validated Core-V1 Pilot baseline before formal cases."
    )
    parser.add_argument("--run-id", default="P0-FEATUREBENCH")
    parser.add_argument(
        "--exit-validation",
        default="evaluation/featurebench/p0-exit-validation.json",
    )
    parser.add_argument(
        "--preflight",
        default="evaluation/featurebench/preflight-p0.json",
    )
    parser.add_argument(
        "--output", default=".framework/frozen-baseline.json"
    )
    args = parser.parse_args()

    exit_result = json.loads(
        (ROOT / args.exit_validation).read_text(encoding="utf-8")
    )
    if (
        exit_result.get("run_id") != args.run_id
        or exit_result.get("technical_pilot_exit") is not True
        or any(value is not True for value in exit_result.get("criteria", {}).values())
        or len(exit_result.get("criteria", {})) != 9
    ):
        raise RuntimeError("P0 technical exit is not validated; cannot freeze")

    workspace = RunWorkspace(ROOT, args.run_id)
    manifest = workspace.manifest()
    preflight = json.loads(
        (ROOT / args.preflight).read_text(encoding="utf-8")
    )
    head = command("rev-parse", "HEAD")
    if command("status", "--porcelain"):
        raise RuntimeError(
            "framework working tree must be clean before freezing P0"
        )
    if (
        manifest.get("instrumentation_version") != head
        or preflight.get("framework_head") != head
        or preflight.get("status") != "PASS"
        or manifest.get("run_kind") != "pilot"
    ):
        raise RuntimeError("Pilot, preflight and current HEAD are not identical")
    digests = scaffolding_digests(ROOT)
    if any(manifest.get(key) != value for key, value in digests.items()):
        raise RuntimeError("Core-V1 scaffolding changed after the Pilot")
    if (
        manifest.get("codex_version") != preflight.get("codex_version_observed")
        or not isinstance(preflight.get("featurebench_version_observed"), str)
    ):
        raise RuntimeError("Pilot and preflight tool versions disagree")

    frozen = {
        "pilot_run_id": args.run_id,
        "framework_head": head,
        **digests,
        "codex_version_observed": preflight["codex_version_observed"],
        "featurebench_version_observed": preflight["featurebench_version_observed"],
        "experimental_config_sha256": sha256_file(
            ROOT / "evaluation" / "featurebench" / "experimental-config.json"
        ),
        "codex_config_sha256": sha256_file(ROOT / ".codex" / "config.toml"),
        "source_pilot_manifest": ".framework/runs/P0-FEATUREBENCH/run-manifest.json",
        "source_pilot_exit_validation": args.exit_validation,
    }
    write_json(ROOT / args.output, frozen)
    print(json.dumps(frozen, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
