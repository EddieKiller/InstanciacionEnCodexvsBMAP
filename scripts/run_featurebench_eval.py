from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import os
import sys
from pathlib import Path

from core_v1.featurebench import (
    read_featurebench_instance_result,
)
from core_v1.evaluation_patch import digest, validate
from core_v1.run import RunWorkspace
from core_v1.storage import write_json
from featurebench_preparation import verify_preparation


ROOT = Path(__file__).resolve().parents[1]


def sha256(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run external FeatureBench evaluation and preserve raw reports outside Git."
    )
    parser.add_argument("--predictions", required=True)
    parser.add_argument("--split", default="full")
    parser.add_argument("--data-version", help="Pinned official dataset revision for formal runs")
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--metadata-output")
    parser.add_argument("--historical-postprocess-manifest", type=Path)
    args = parser.parse_args()

    workspace = RunWorkspace(ROOT, args.run_id)
    manifest = workspace.manifest()
    if manifest.get("experimental_case"):
        prepared = verify_preparation(args.run_id, Path(manifest["target_repo_path"]),
                                      require_clean=False)
        if (prepared["prepared_base_sha"] != manifest["base_sha"]
                or prepared["preparation_manifest_sha256"] != manifest.get("preparation_manifest_sha256")):
            raise ValueError("evaluation preparation identity differs from captured run")
        import docker
        image = docker.from_env().images.get(prepared["image_name"])
        if image.id != prepared["image_digest"]:
            raise ValueError("official evaluator image differs from inference preparation")
    instance_id = manifest.get("instance_id")
    if not isinstance(instance_id, str) or not instance_id:
        raise RuntimeError("Run manifest lacks instance_id")

    predictions_path = Path(args.predictions).resolve()
    predictions = [
        json.loads(line)
        for line in predictions_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if (
        len(predictions) != 1
        or not isinstance(predictions[0], dict)
        or predictions[0].get("instance_id") != instance_id
        or not isinstance(predictions[0].get("model_patch"), str)
        or not predictions[0]["model_patch"].strip()
    ):
        raise ValueError("prediction must contain one nonempty patch for the Run instance")

    try:
        if args.historical_postprocess_manifest:
            from historical_p0_postprocess import verify_postprocess
            captured = verify_postprocess(args.historical_postprocess_manifest, predictions_path)
        else:
            captured = validate(workspace, Path(manifest["target_repo_path"]),
                                task_sha256=manifest["task_sha256"], instance_id=instance_id)
        if digest(predictions[0]["model_patch"].encode("utf-8")) != captured["patch_sha256"]:
            raise ValueError("prediction does not match approved EvaluationPatch")
        if predictions[0]["model_patch"].encode("utf-8") != captured["patch_bytes"]:
            raise ValueError("prediction patch bytes differ from captured candidate")
    except (OSError, ValueError, RuntimeError) as exc:
        write_json(workspace.observer_dir / "featurebench-preparation-status.json", {
            "run_id": args.run_id, "instance_id": instance_id,
            "evaluation_status": "PREPARATION_ERROR",
            "error_type": type(exc).__name__, "detail": str(exc),
        })
        raise
    fb = shutil.which("fb")
    if not fb:
        write_json(workspace.observer_dir / "featurebench-preparation-status.json", {
            "run_id": args.run_id, "instance_id": instance_id,
            "evaluation_status": "EVALUATOR_TECHNICAL_ERROR",
            "error_type": "MissingExecutable", "detail": "FeatureBench CLI 'fb' not found",
        })
        raise RuntimeError("FeatureBench CLI 'fb' not found")

    # FeatureBench 0.3.0 writes report.json and eval_outputs/ alongside -p.
    # The oracle may expose hidden test identifiers. Keep native results in
    # the ignored run workspace, never in the versionable evidence directory.
    oracle = workspace.run_dir / "oracle"
    if oracle.exists() and any(oracle.iterdir()):
        raise FileExistsError("FeatureBench oracle output already exists; preserve original report")
    oracle.mkdir(parents=True, exist_ok=True)
    staged_prediction = oracle / "prediction.jsonl"
    shutil.copyfile(predictions_path, staged_prediction)
    command = ([sys.executable, str(ROOT / "scripts" / "featurebench_eval_lf.py")]
               if os.name == "nt" else [fb]) + ["eval", "-p", str(staged_prediction), "--split", args.split]
    if args.data_version:
        command += ["--data-version", args.data_version]
    completed = subprocess.run(
        command, cwd=ROOT, text=True, capture_output=True, check=False,
        encoding="utf-8", errors="replace",
        env={**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"},
    )
    (oracle / "fb-stdout.log").write_text(completed.stdout, encoding="utf-8")
    (oracle / "fb-stderr.log").write_text(completed.stderr, encoding="utf-8")

    report = oracle / "eval_outputs" / instance_id / "attempt-1" / "report.json"
    functional_result = None
    evaluation_status = "EVALUATOR_TECHNICAL_ERROR"
    if completed.returncode == 0 and report.is_file():
        try:
            functional_result = read_featurebench_instance_result(
                report, instance_id=instance_id
            )
        except (ValueError, TypeError, OSError, json.JSONDecodeError):
            pass
    if functional_result is not None:
        if not functional_result["patch_successfully_applied"]:
            evaluation_status = "PATCH_APPLICATION_ERROR"
        else:
            evaluation_status = "FUNCTIONAL_PASS" if functional_result["resolved"] else "FUNCTIONAL_FAIL"

    metadata = {
        "run_id": args.run_id,
        "instance_id": instance_id,
        "command": command,
        "returncode": completed.returncode,
        "result_valid": functional_result is not None,
        "functional_result": functional_result,
        "change_set": captured["change_set"],
        "evaluation_patch": {"manifest_ref": captured["manifest_ref"],
                             "patch_sha256": captured["patch_sha256"],
                             "candidate_tree": captured["candidate_tree"]},
        "historical_postprocess": captured.get("historical_postprocess"),
        "evaluation_status": evaluation_status,
        "prediction_ref": staged_prediction.relative_to(workspace.run_dir).as_posix(),
        "prediction_sha256": sha256(staged_prediction),
        "report_ref": (
            report.relative_to(workspace.run_dir).as_posix()
            if report.is_file() else None
        ),
        "report_sha256": sha256(report) if report.is_file() else None,
        "raw_stdout_ref": "oracle/fb-stdout.log",
        "raw_stderr_ref": "oracle/fb-stderr.log",
    }
    output_path = (
        Path(args.metadata_output)
        if args.metadata_output
        else Path("evaluation") / "featurebench" / (
            args.run_id.lower().replace("/", "-").replace("\\", "-")
            + "-eval-invocation.json"
        )
    )
    write_json(ROOT / output_path, metadata)
    print(json.dumps(metadata, ensure_ascii=False, indent=2))
    if completed.returncode != 0:
        return completed.returncode
    return 0 if functional_result is not None else 2


if __name__ == "__main__":
    raise SystemExit(main())
