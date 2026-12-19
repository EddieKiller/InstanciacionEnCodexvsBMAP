from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
from pathlib import Path

from core_v1.featurebench import oracle_result_is_valid
from core_v1.evaluation_patch import validate
from core_v1.run import RunWorkspace
from core_v1.storage import write_json


ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Preserve native FeatureBench reports in a PRIVATE directory "
            "outside the versioned framework checkout."
        )
    )
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--prediction", required=True)
    parser.add_argument("--featurebench-eval", required=True)
    parser.add_argument(
        "--destination", required=True,
        help="Existing private/encrypted storage directory OUTSIDE the repository.",
    )
    args = parser.parse_args()

    destination = Path(args.destination).expanduser().resolve()
    if destination.is_relative_to(ROOT.resolve()):
        raise ValueError(
            "Native oracle reports cannot be archived inside the repository"
        )
    if not destination.is_dir():
        raise FileNotFoundError(
            "Create the private destination directory before archival"
        )

    workspace = RunWorkspace(ROOT, args.run_id)
    manifest = workspace.manifest()
    captured = validate(workspace, Path(manifest["target_repo_path"]),
                        task_sha256=manifest["task_sha256"],
                        instance_id=manifest["instance_id"])

    metadata_path = ROOT / args.featurebench_eval
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    if not oracle_result_is_valid(
        metadata,
        run_dir=workspace.run_dir,
        instance_id=str(manifest.get("instance_id") or ""),
        run_id=args.run_id,
        final_changeset=captured["change_set"],
        prediction_path=ROOT / args.prediction,
    ):
        raise RuntimeError("invalid or stale FeatureBench report")

    source = (workspace.run_dir / "oracle").resolve()
    if not source.is_dir() or not source.is_relative_to(workspace.run_dir.resolve()):
        raise RuntimeError("native oracle directory is missing or redirected")
    target = destination / args.run_id
    if target.exists():
        raise FileExistsError(
            "archive for this Run already exists; never silently overwrite evidence"
        )

    shutil.copytree(source, target)
    paths = sorted(p for p in target.rglob("*") if p.is_file())
    digest_manifest = {
        "run_id": args.run_id,
        "instance_id": manifest["instance_id"],
        "change_set": metadata["change_set"],
        "evaluation_patch": metadata["evaluation_patch"],
        "files": {
            path.relative_to(target).as_posix():
                "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()
            for path in paths
        },
    }
    write_json(target / "private-evidence-manifest.json", digest_manifest)

    # On POSIX, restrict directory/files to the current account. On Windows,
    # the selected destination must enforce private ACLs / encryption itself.
    if os.name == "posix":
        for directory in [target, *(p for p in target.rglob("*") if p.is_dir())]:
            directory.chmod(0o700)
        for file in target.rglob("*"):
            if file.is_file():
                file.chmod(0o600)
    print(f"Private oracle evidence preserved at {target}")
    print("Keep this directory access-controlled; never commit its contents.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
