from __future__ import annotations

import argparse
from pathlib import Path

from core_v1.featurebench import (
    build_prediction,
    load_task_descriptor,
    write_prediction_jsonl,
)
from core_v1.evaluation_patch import digest, validate
from core_v1.run import RunWorkspace
from core_v1.storage import sha256_text
from featurebench_preparation import verify_preparation


ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Export a completed Core-V1 ChangeSet for external FeatureBench evaluation."
    )
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--task", required=True)
    parser.add_argument("--target-repo", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    task = load_task_descriptor(args.task)
    workspace = RunWorkspace(ROOT, args.run_id)
    if not workspace.manifest_path.exists():
        raise RuntimeError("run manifest not found")

    manifest = workspace.manifest()
    prepared = (verify_preparation(args.run_id, Path(args.target_repo), require_clean=False)
                if manifest.get("experimental_case") else None)
    if (
        manifest.get("repository") != task.repository
        or (manifest.get("source_base_sha", task.base_sha) != task.base_sha)
        or manifest.get("base_sha") != (prepared["prepared_base_sha"] if prepared else task.base_sha)
        or (prepared is not None and (
            manifest.get("prepared_tree_sha") != prepared["prepared_tree_sha"]
            or manifest.get("preparation_manifest_sha256") != prepared["preparation_manifest_sha256"]))
        or manifest.get("instance_id") != task.instance_id
        or (manifest.get("problem_statement_digest") is not None
            and manifest["problem_statement_digest"] != sha256_text(task.problem_statement))
    ):
        raise RuntimeError("run manifest does not match the P0 task descriptor")
    captured = validate(workspace, Path(args.target_repo), task_sha256=manifest["task_sha256"],
                        instance_id=task.instance_id)
    if captured["base_sha"] != (prepared["prepared_base_sha"] if prepared else task.base_sha) or captured["repository"] != task.repository:
        raise ValueError("EvaluationPatch differs from task descriptor")
    patch = captured["patch_bytes"].decode("utf-8")
    if digest(patch.encode("utf-8")) != captured["patch_sha256"]:
        raise ValueError("model_patch bytes differ from EvaluationPatch")
    prediction = build_prediction(
        instance_id=task.instance_id,
        model_patch=patch,
        model_name_or_path=(
            f"core-v1/{manifest.get('model', 'unknown')}"
        ),
    )
    write_prediction_jsonl(args.output, prediction)
    print(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
