from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess

import pytest

import historical_p0_postprocess as postprocess
from core_v1.run import RunWorkspace


def git(root: Path, *args: str) -> bytes:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, check=True).stdout.strip()


def test_historical_baseline_requires_exact_original_tag_and_blobs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = tmp_path / "framework"
    root.mkdir()
    git(root, "init", "-q")
    (root / "marker.txt").write_bytes(b"original\n")
    git(root, "add", "marker.txt")
    git(root, "-c", "user.name=Test", "-c", "user.email=t@example.com",
        "commit", "-qm", "baseline")
    original = git(root, "rev-parse", "HEAD").decode("ascii")
    git(root, "tag", postprocess.TAG)
    workspace = RunWorkspace(root, "HISTORICAL-P0")
    workspace.initialize({"run_id": "HISTORICAL-P0", "framework_head": original,
                          "repository": "local/synthetic", "base_sha": "a" * 40})
    (root / ".git" / "info" / "exclude").write_text(".framework/\n", encoding="utf-8")
    baseline = tmp_path / "baseline.json"
    baseline.write_text(json.dumps({"framework_head": original, "files": {
        "marker.txt": "sha256:" + hashlib.sha256(b"original\n").hexdigest(),
    }}), encoding="utf-8")
    monkeypatch.setattr(postprocess, "ROOT", root)
    assert postprocess.verify_baseline(workspace, baseline)[0] == original
    (root / "marker.txt").write_bytes(b"new instrumentation\n")
    git(root, "add", "marker.txt")
    git(root, "-c", "user.name=Test", "-c", "user.email=t@example.com",
        "commit", "-qm", "instrumentation")
    assert postprocess.verify_baseline(workspace, baseline)[0] == original
    assert postprocess.head() != original
    bad = json.loads(baseline.read_text(encoding="utf-8"))
    bad["files"]["marker.txt"] = "sha256:" + "0" * 64
    baseline.write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(ValueError, match="baseline blob differs"):
        postprocess.verify_baseline(workspace, baseline)


def test_postprocess_verification_rejects_modified_manifest_and_prediction(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = tmp_path / "framework"
    root.mkdir()
    monkeypatch.setattr(postprocess, "ROOT", root)
    workspace = RunWorkspace(root, "HISTORICAL-P0")
    target = tmp_path / "target"
    target.mkdir()
    workspace.initialize({"run_id": "HISTORICAL-P0", "target_repo_path": str(target),
                          "repository": "local/synthetic", "base_sha": "a" * 40})
    baseline = tmp_path / "baseline.json"
    baseline.write_text("{}", encoding="utf-8")
    patch = b"diff --git a/production.py b/production.py\n"
    manifest = tmp_path / "postprocess-manifest.json"
    derived = tmp_path / "derived.patch"
    prediction = tmp_path / "prediction.jsonl"
    record = {"schema_version": "core-v1-historical-p0-postprocess/v1", "run_id": workspace.run_id,
              "baseline_manifest_ref": str(baseline), "instance_id": "X",
              "derived_patch_sha256": postprocess.digest(patch), "derived_candidate_tree": "tree"}
    derived.write_bytes(patch)
    manifest.write_text(json.dumps(record), encoding="utf-8")
    prediction.write_text(json.dumps({"instance_id": "X", "model_patch": patch.decode("utf-8")}) + "\n")
    monkeypatch.setattr(postprocess, "verified_context", lambda *_: (record, {"patch": patch,
        "captured": {"source": "verified"}}))
    assert postprocess.verify_postprocess(manifest, prediction)["patch_bytes"] == patch
    prediction.write_text(json.dumps({"instance_id": "X", "model_patch": "changed"}) + "\n")
    with pytest.raises(ValueError, match="prediction differs"):
        postprocess.verify_postprocess(manifest, prediction)
    prediction.write_text(json.dumps({"instance_id": "X", "model_patch": patch.decode("utf-8")}) + "\n")
    derived.write_bytes(b"tampered")
    with pytest.raises(ValueError, match="derived production patch"):
        postprocess.verify_postprocess(manifest, prediction)
