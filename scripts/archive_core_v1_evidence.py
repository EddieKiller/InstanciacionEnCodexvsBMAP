from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path

from core_v1.run import RunWorkspace
from core_v1.storage import write_json


ROOT = Path(__file__).resolve().parents[1]


def digest(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def copy_if_exists(source: Path, target: Path) -> bool:
    if not source.exists():
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)
    return True


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Create a curated, versionable Core-V1 run evidence bundle."
    )
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--label", required=True)
    parser.add_argument("--prediction", required=True)
    parser.add_argument("--featurebench-eval", required=True)
    parser.add_argument("--exit-validation")
    parser.add_argument("--output-dir")
    args = parser.parse_args()

    workspace = RunWorkspace(ROOT, args.run_id)
    output = (
        ROOT / args.output_dir
        if args.output_dir
        else ROOT / "evaluation" / "runs" / args.label
    )
    if output.exists():
        shutil.rmtree(output)
    output.mkdir(parents=True)

    selected = [
        (workspace.manifest_path, output / "run-manifest.json"),
        (
            workspace.run_dir / "conformance-final.json",
            output / "conformance-final.json",
        ),
        (workspace.artifacts_path, output / "artifacts.jsonl"),
        (ROOT / args.prediction, output / "prediction.jsonl"),
        (
            ROOT / args.featurebench_eval,
            output / "featurebench-eval-invocation.json",
        ),
    ]
    frozen_baseline = ROOT / ".framework" / "frozen-baseline.json"
    if frozen_baseline.is_file():
        selected.append(
            (frozen_baseline, output / "frozen-baseline.json")
        )
    if args.exit_validation:
        selected.append(
            (
                ROOT / args.exit_validation,
                output / "exit-validation.json",
            )
        )

    copied: list[Path] = []
    missing_required: list[str] = []
    for source, target in selected:
        if copy_if_exists(source, target):
            copied.append(target)
        elif source in {
            workspace.manifest_path,
            workspace.run_dir / "conformance-final.json",
            workspace.artifacts_path,
            ROOT / args.prediction,
            ROOT / args.featurebench_eval,
        }:
            missing_required.append(str(source))
    if missing_required:
        raise RuntimeError(
            "required evidence is missing: "
            + ", ".join(missing_required)
        )

    artifact_rows = workspace.artifacts.all()
    security_reports = sorted(
        (
            row
            for row in artifact_rows
            if row.artifact_type == "SecurityReport"
        ),
        key=lambda row: row.revision,
    )
    for report in security_reports:
        source = ROOT / report.ref
        target = output / "security" / f"security-report-r{report.revision}.md"
        if copy_if_exists(source, target):
            copied.append(target)

    changesets = [
        row
        for row in artifact_rows
        if row.artifact_type == "ChangeSet"
    ]
    final_change = max(
        changesets,
        key=lambda row: row.revision,
        default=None,
    )
    if final_change is None:
        raise RuntimeError("final ChangeSet Artifact is missing")
    target = output / "final-changeset.patch"
    if not copy_if_exists(ROOT / final_change.ref, target):
        raise RuntimeError("final ChangeSet physical reference is missing")
    copied.append(target)

    digests = {
        path.relative_to(output).as_posix(): digest(path)
        for path in copied
        if path.is_file()
    }
    evaluator_path = ROOT / args.featurebench_eval
    if evaluator_path.is_file():
        evaluator = json.loads(evaluator_path.read_text(encoding="utf-8"))
        outcome = evaluator.get("functional_result")
        if evaluator.get("result_valid") is True and isinstance(outcome, dict):
            result_path = output / "functional-result.json"
            write_json(result_path, outcome)
            digests[result_path.relative_to(output).as_posix()] = digest(result_path)

    write_json(output / "evidence-digests.json", digests)

    readme = f"""# {args.label} curated evidence

This directory contains the compact, versionable evidence bundle for Core-V1
run {args.run_id}. Raw App Server telemetry remains outside Git because
.framework/runs/* is intentionally ignored.

ProcessConformance and FunctionalAdequacy must be interpreted separately.
"""
    (output / "README.md").write_text(readme, encoding="utf-8")
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
