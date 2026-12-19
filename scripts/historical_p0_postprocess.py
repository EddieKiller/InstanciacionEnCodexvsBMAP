"""Export a completed P0 with separately versioned, evidence-bound instrumentation.

This path never starts agents or changes the original run, capture, or target.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile

from core_v1.evaluation_patch import digest, proven_verifier_tests, reproduce, validate
from core_v1.featurebench import build_prediction, load_task_descriptor
from core_v1.run import RunWorkspace
from experiment_manifest import EXCLUDED_PREFIXES

ROOT = Path(__file__).resolve().parents[1]
TAG = "core-v1-p0-recovery-candidate"


def git(repo: Path, *args: str, input_bytes: bytes | None = None) -> bytes:
    result = subprocess.run(["git", *args], cwd=repo, input=input_bytes, capture_output=True)
    if result.returncode:
        raise RuntimeError(f"historical postprocess git {args[0]} failed")
    return result.stdout


def head() -> str:
    if git(ROOT, "status", "--porcelain").strip():
        raise RuntimeError("postprocess instrumentation must be a clean commit")
    return git(ROOT, "rev-parse", "HEAD").decode("ascii").strip()


def verify_baseline(workspace: RunWorkspace, manifest_path: Path) -> tuple[str, str]:
    run = workspace.manifest()
    original = run["framework_head"]
    tagged = git(ROOT, "rev-parse", f"{TAG}^{{commit}}").decode("ascii").strip()
    if original != tagged:
        raise ValueError("historical P0 baseline tag differs from run")
    raw = manifest_path.resolve(strict=True).read_bytes()
    baseline = json.loads(raw)
    names = git(ROOT, "ls-tree", "-rz", "--name-only", original).split(b"\0")
    expected = {name.decode("utf-8") for name in names if name
                and not name.decode("utf-8").startswith(EXCLUDED_PREFIXES)}
    if (baseline.get("framework_head") != original or set(baseline.get("files", {})) != expected):
        raise ValueError("historical baseline manifest identity differs from Git")
    for name in sorted(expected):
        if baseline["files"][name] != digest(git(ROOT, "show", f"{original}:{name}")):
            raise ValueError(f"historical baseline blob differs: {name}")
    return original, digest(raw)


def production_path(workspace: RunWorkspace, captured: dict, target: Path) -> str:
    change = captured["change_set"]
    if change.get("revision") != 2 or change.get("anomaly"):
        raise ValueError("historical P0 requires the unambiguous approved ChangeSet r2")
    record = [row for row in workspace.artifacts.all()
              if row.artifact_id == change["artifact_id"] and row.revision == 2]
    if len(record) != 1:
        raise ValueError("approved ChangeSet publication is ambiguous")
    from core_v1.resumption import HumanDecisionStore
    path, _ = HumanDecisionStore(workspace)._artifact_path(change["ref"])
    body = path.read_text(encoding="utf-8")
    matches = re.findall(r"(?m)^- Changed path: `([^`]+)`$", body)
    hashes = re.findall(r"(?m)^- Candidate file SHA-256: `([0-9a-f]{64})`$", body)
    if len(matches) != 1 or len(hashes) != 1:
        raise ValueError("ChangeSet does not identify one production path and digest")
    relative = Path(matches[0])
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError("ChangeSet production path is unsafe")
    physical = (target / relative).resolve(strict=True)
    if not physical.is_relative_to(target.resolve()) or hashlib.sha256(physical.read_bytes()).hexdigest() != hashes[0]:
        raise ValueError("ChangeSet production bytes differ from approved candidate")
    return matches[0]


def derive(target: Path, captured: dict, production: str, excluded: str) -> tuple[bytes, str, dict]:
    if set(captured["changed_paths"]) != {production, excluded}:
        raise ValueError("capture contains unaccounted changed paths")
    with tempfile.TemporaryDirectory(prefix="core-v1-historical-derive-") as directory:
        clone = Path(directory) / "clone"
        git(target, "clone", "--no-hardlinks", "--quiet", str(target), str(clone))
        git(clone, "checkout", "--quiet", "--detach", captured["base_sha"])
        git(clone, "apply", "--binary", "--index", "-", input_bytes=captured["patch_bytes"])
        git(clone, "reset", "-q", captured["base_sha"], "--", excluded)
        names = [name.decode("utf-8") for name in git(
            clone, "diff", "--cached", "--name-only", "-z", captured["base_sha"]).split(b"\0") if name]
        if names != [production]:
            raise ValueError("derived patch changed paths differ from approved production path")
        patch = git(clone, "diff", "--cached", "--binary", "--full-index", captured["base_sha"])
        tree = git(clone, "write-tree").decode("ascii").strip()
        files = {}
        for row in git(clone, "ls-files", "-s", "-z").split(b"\0"):
            if row:
                meta, name = row.split(b"\t", 1)
                mode, blob, _ = meta.decode("ascii").split(" ")
                files[name.decode("utf-8")] = {"mode": mode, "blob": blob}
    if not patch or patch == captured["patch_bytes"]:
        raise ValueError("derived production patch is absent or not distinct")
    replay = reproduce(target, captured["base_sha"], patch, tree, files)
    return patch, tree, replay


def verified_context(run_id: str, target: Path, baseline_manifest: Path) -> tuple[dict, dict]:
    instrumentation = head()
    workspace = RunWorkspace(ROOT, run_id)
    original, baseline_sha = verify_baseline(workspace, baseline_manifest)
    run = workspace.manifest()
    if run.get("experimental_case") != "P0" or Path(run["target_repo_path"]).resolve() != target.resolve():
        raise ValueError("historical run is not the selected P0 target")
    task = load_task_descriptor(ROOT / "evaluation" / "featurebench" / "inputs" / run_id / "task.json")
    if run.get("instance_id") != task.instance_id or run.get("repository") != task.repository:
        raise ValueError("historical task descriptor differs from run")
    captured = validate(workspace, target, task_sha256=run["task_sha256"],
                        instance_id=task.instance_id, historical_framework_head=original)
    proven = proven_verifier_tests(workspace, target, captured["changed_paths"])
    if len(proven) != 1:
        raise ValueError("exactly one Verifier-owned test path must have native provenance")
    production = production_path(workspace, captured, target)
    excluded, evidence = next(iter(proven.items()))
    patch, tree, replay = derive(target, captured, production, excluded)
    source_manifest = Path(captured["manifest_ref"])
    record = {"schema_version": "core-v1-historical-p0-postprocess/v1",
              "run_id": run_id, "instance_id": task.instance_id,
              "execution_framework_head": original, "postprocess_instrumentation_head": instrumentation,
              "baseline_manifest_ref": str(baseline_manifest.resolve()),
              "baseline_manifest_sha256": baseline_sha,
              "source_manifest_ref": str(source_manifest),
              "source_manifest_sha256": digest(source_manifest.read_bytes()),
              "source_patch_sha256": captured["patch_sha256"],
              "derived_patch_sha256": digest(patch),
              "source_candidate_tree": captured["candidate_tree"],
              "derived_candidate_tree": tree, "base_sha": captured["base_sha"],
              "change_set": captured["change_set"], "production_path": production,
              "excluded_paths": [excluded], "exclusion_evidence": {excluded: evidence},
              "replay": replay,
              "architectural_conformance": "NOT_INFERRED_FROM_POSTPROCESSING"}
    return record, {"patch": patch, "task": task, "captured": captured}


def verify_postprocess(manifest_path: Path, predictions_path: Path) -> dict:
    manifest_path = manifest_path.resolve(strict=True)
    saved = json.loads(manifest_path.read_text(encoding="utf-8"))
    if saved.get("schema_version") != "core-v1-historical-p0-postprocess/v1":
        raise ValueError("historical postprocess manifest schema mismatch")
    run_id = saved["run_id"]
    target = Path(RunWorkspace(ROOT, run_id).manifest()["target_repo_path"])
    current, output = verified_context(run_id, target, Path(saved["baseline_manifest_ref"]))
    if saved != current:
        raise ValueError("historical postprocess manifest differs from verified evidence")
    derived = manifest_path.with_name("derived.patch").read_bytes()
    if digest(derived) != saved["derived_patch_sha256"] or derived != output["patch"]:
        raise ValueError("derived production patch bytes differ from verified replay")
    prediction = [json.loads(line) for line in predictions_path.read_text(encoding="utf-8").splitlines() if line]
    if (len(prediction) != 1 or prediction[0].get("instance_id") != saved["instance_id"]
            or prediction[0].get("model_patch", "").encode("utf-8") != derived):
        raise ValueError("prediction differs from verified derived production patch")
    return {**output["captured"], "patch_bytes": derived, "patch_sha256": digest(derived),
            "candidate_tree": saved["derived_candidate_tree"], "manifest_ref": str(manifest_path),
            "historical_postprocess": saved}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["export", "verify"])
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--target-repo", required=True, type=Path)
    parser.add_argument("--baseline-manifest", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    expected = ROOT / "evaluation" / "featurebench" / "inputs" / args.run_id / "prediction.jsonl"
    if output != expected.resolve():
        raise ValueError("historical prediction must use the run's protected input directory")
    meta = output.with_name("postprocess-manifest.json")
    derived = output.with_name("derived.patch")
    if args.action == "verify":
        verify_postprocess(meta, output)
        print("HISTORICAL_POSTPROCESS_VERIFIED")
        return 0
    if any(path.exists() for path in (output, meta, derived)):
        raise FileExistsError("historical postprocess output already exists")
    record, result = verified_context(args.run_id, args.target_repo.resolve(strict=True),
                                      args.baseline_manifest)
    patch = result["patch"]
    prediction = build_prediction(instance_id=result["task"].instance_id,
                                  model_patch=patch.decode("utf-8"),
                                  model_name_or_path="core-v1/historical-p0")
    with derived.open("xb") as stream:
        stream.write(patch)
    with meta.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(record, stream, indent=2, ensure_ascii=False)
        stream.write("\n")
    with output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(prediction, stream, ensure_ascii=False)
        stream.write("\n")
    verify_postprocess(meta, output)
    print(json.dumps({"prediction_ref": str(output), "postprocess_manifest_ref": str(meta),
                      "source_patch_sha256": record["source_patch_sha256"],
                      "derived_patch_sha256": record["derived_patch_sha256"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
