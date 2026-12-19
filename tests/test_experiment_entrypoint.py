from __future__ import annotations

import importlib.util
import hashlib
import json
from pathlib import Path
import sys
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


def script(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


runner = script("run_experiment")
archive = script("archive_experiment")


@pytest.mark.parametrize("label", ["P0", "E1", "E2", "E3"])
def test_selected_cases_have_one_shared_runner(label):
    case = runner.case_for(label)
    assert case["label"] == label
    assert len(case["base_sha"]) == 40
    assert runner.TAGS[label] == ("core-v1-p0-recovery-candidate" if label == "P0"
                                  else "core-v1-experimental-baseline")


def test_rejects_path_like_run_ids():
    for value in ("../evil", "P0/evil", "P0\\evil", "C:evil", "x"):
        with pytest.raises(ValueError):
            runner.paths("P0", value)


def test_formal_context_rejects_cache_root_different_from_staging(tmp_path, monkeypatch):
    run_id = "P0-CACHE-MISMATCH-123"
    inputs = tmp_path / "inputs"
    base = inputs / run_id
    base.mkdir(parents=True)
    task = base / "task.md"
    task.write_bytes(b"synthetic task")
    staged_cache = tmp_path / "staged-cache"
    staged_cache.mkdir()
    other_cache = tmp_path / "other-cache"
    other_cache.mkdir()
    (base / "staging-isolation.json").write_text(json.dumps({
        "cache_root": str(staged_cache), "dataset_commit": runner.DATASET_COMMIT,
        "task_sha256": "sha256:" + hashlib.sha256(task.read_bytes()).hexdigest(),
    }), encoding="utf-8")
    target = tmp_path / "target"
    target.mkdir()
    monkeypatch.setattr(runner, "INPUTS", inputs)
    monkeypatch.setattr(runner, "check_baseline", lambda *a, **k: "a" * 40)
    monkeypatch.setattr(runner, "check_environment", lambda: None)
    monkeypatch.setattr(runner, "check_task", lambda *a: (runner.case_for("P0"), task))
    monkeypatch.setattr(runner, "private_cache_root", lambda: other_cache)
    with pytest.raises(ValueError, match="differs from the staged"):
        runner.checked_context("P0", run_id, target, manifest_path=tmp_path / "baseline.json")


def test_baseline_requires_clean_head_and_exact_tag(monkeypatch):
    monkeypatch.setattr(runner, "git", lambda *args: "dirty" if args[0] == "status" else "abc")
    with pytest.raises(RuntimeError, match="clean"):
        runner.check_baseline("P0", Path("unused"))
    monkeypatch.setattr(runner, "git", lambda *args: "" if args[0] == "status" else
                        ("abc" if args[0:2] == ("rev-parse", "HEAD") else "other"))
    with pytest.raises(RuntimeError, match="differs"):
        runner.check_baseline("E1", Path("unused"))


def test_descriptor_rejects_hidden_data_and_wrong_identity(tmp_path, monkeypatch):
    case = runner.case_for("P0")
    base = tmp_path / "input"
    base.mkdir()
    descriptor = {"label": "P0", "instance_id": case["instance_id"],
                  "repository": case["repository"], "base_sha": case["base_sha"],
                  "problem_statement": "task", "dataset_version": "V1.1", "split": "full"}
    (base / "task.json").write_text(json.dumps({**descriptor, "test_patch": "secret"}), encoding="utf-8")
    (base / "task.md").write_text("task", encoding="utf-8")
    monkeypatch.setattr(runner, "paths", lambda *_: (base / "task.json", base / "task.md", base))
    with pytest.raises(ValueError, match="forbidden"):
        runner.check_task("P0", "P0-test")
    descriptor["base_sha"] = "0" * 40
    (base / "task.json").write_text(json.dumps(descriptor), encoding="utf-8")
    with pytest.raises(ValueError, match="mismatch"):
        runner.check_task("P0", "P0-test")


def test_archive_keeps_protected_bytes_and_rejects_second_write(tmp_path, monkeypatch):
    case = runner.case_for("P0")
    run_id = "P0-test-123"
    publication = tmp_path / ".framework/runs" / run_id
    observer = tmp_path / ".framework/observer-runs" / run_id
    publication.mkdir(parents=True)
    observer.mkdir(parents=True)
    (tmp_path / "evaluation/featurebench").mkdir(parents=True)
    (tmp_path / "evaluation/featurebench/cases.json").write_text(json.dumps({"pilot": case, "formal_cases": []}), encoding="utf-8")
    manifest = {"run_id": run_id, "instance_id": case["instance_id"],
                "repository": case["repository"], "base_sha": case["base_sha"], "framework_head": "abc"}
    (observer / "run-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    raw = observer / "raw-appserver-events.jsonl"
    raw.write_bytes(b"private raw bytes\n")
    index = archive.make_index(tmp_path, "P0", run_id)
    assert index["evidence"]["raw_appserver_events"]["sha256"] == archive.sha(raw)
    assert raw.read_bytes() == b"private raw bytes\n"
    assert "private raw bytes" not in json.dumps(index)
    monkeypatch.setattr(archive, "ROOT", tmp_path)
    monkeypatch.setattr("sys.argv", ["archive_experiment.py", "--case", "P0", "--run-id", run_id])
    assert archive.main() == 0
    with pytest.raises(FileExistsError):
        archive.main()


def test_archive_accepts_explicit_source_and_prepared_bases(tmp_path):
    case = runner.case_for("P0")
    run_id = "P0-PREPARED-123"
    observer = tmp_path / ".framework/observer-runs" / run_id
    observer.mkdir(parents=True)
    cases = tmp_path / "evaluation/featurebench/cases.json"
    cases.parent.mkdir(parents=True)
    cases.write_text(json.dumps({"pilot": case, "formal_cases": []}), encoding="utf-8")
    prepared_sha = "a" * 40
    manifest = {"run_id": run_id, "instance_id": case["instance_id"],
                "repository": case["repository"], "source_base_sha": case["base_sha"],
                "prepared_base_sha": prepared_sha, "base_sha": prepared_sha}
    (observer / "run-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    index = archive.make_index(tmp_path, "P0", run_id)
    assert index["evidence"]["preparation.json"]["required_when"] == "ALWAYS"
    manifest["source_base_sha"] = "b" * 40
    (observer / "run-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError, match="selected case differ"):
        archive.make_index(tmp_path, "P0", run_id)


def test_stage_sanitizes_official_row_without_copying_hidden_fields(tmp_path, monkeypatch):
    case = runner.case_for("E2")
    row = {"instance_id": case["instance_id"], "repo": case["repository"],
           "base_commit": case["base_sha"], "problem_statement": "Add coverage.",
           "patch": "hidden gold", "test_patch": "hidden test",
           "FAIL_TO_PASS": ["hidden test name"]}
    monkeypatch.setattr(runner, "official_row", lambda selected: row)
    monkeypatch.setattr(runner, "INPUTS", tmp_path / "inputs")
    target = tmp_path / "target"
    target.mkdir()
    monkeypatch.setattr("sys.argv", ["run_experiment.py", "stage", "--case", "E2",
                                     "--run-id", "E2-test-123", "--target-repo", str(target)])
    assert runner.main() == 0
    descriptor, task, _ = runner.paths("E2", "E2-test-123")
    assert task.read_text(encoding="utf-8") == "Add coverage."
    staged = descriptor.read_text(encoding="utf-8")
    assert "hidden" not in staged
    assert json.loads(staged)["base_sha"] == case["base_sha"]
