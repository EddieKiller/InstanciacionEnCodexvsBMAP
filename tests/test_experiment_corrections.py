from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import archive_experiment as archive
import experiment_isolation as isolation
import experiment_manifest as baseline
import preflight_pre_p0_appserver as preflight
import run_experiment as runner
import run_pre_p0_appserver as native
from core_v1.validation import SchemaSet


def git(root: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)


def fixture_repo(root: Path) -> None:
    root.mkdir()
    git(root, "init", "-q")
    git(root, "config", "user.email", "fixture@example.test")
    git(root, "config", "user.name", "Fixture")
    for relative in ("AGENTS.md", "pyproject.toml", "models/m.mmd", "tests/test_a.py",
                     ".github/workflows/ci.yml", "docs/decisions/D21.md"):
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("original\n", encoding="utf-8")
    git(root, "add", ".")
    git(root, "commit", "-qm", "fixture")


@pytest.mark.parametrize("changed", ["models/m.mmd", "tests/test_a.py",
                                       ".github/workflows/ci.yml", "pyproject.toml"])
def test_manifest_covers_committed_surface_and_detects_changes(tmp_path: Path, changed: str) -> None:
    repo = tmp_path / "repo"
    fixture_repo(repo)
    value = baseline.build(repo)
    assert value["schema_version"] == baseline.SCHEMA
    assert changed in value["files"]
    saved = tmp_path / "baseline.json"
    saved.write_text(json.dumps(value), encoding="utf-8")
    baseline.validate(saved, root=repo)
    (repo / changed).write_text("changed\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="clean"):
        baseline.validate(saved, root=repo)
    git(repo, "add", changed)
    git(repo, "commit", "-qm", "changed")
    with pytest.raises(ValueError, match="differs"):
        baseline.validate(saved, root=repo)


def test_manifest_excludes_run_evidence_and_never_overwrites(tmp_path: Path, monkeypatch) -> None:
    repo = tmp_path / "repo"
    fixture_repo(repo)
    evidence = repo / "evaluation/runs/P0/old/evidence-index.json"
    evidence.parent.mkdir(parents=True)
    evidence.write_text("{}", encoding="utf-8")
    git(repo, "add", evidence.relative_to(repo).as_posix())
    git(repo, "commit", "-qm", "evidence")
    assert evidence.relative_to(repo).as_posix() not in baseline.build(repo)["files"]
    output = tmp_path / "manifest.json"
    monkeypatch.setattr(baseline, "ROOT", repo)
    monkeypatch.setattr(sys, "argv", ["experiment_manifest.py", "--output", str(output)])
    baseline.main()
    original = output.read_bytes()
    with pytest.raises(FileExistsError):
        baseline.main()
    assert output.read_bytes() == original


def test_manifest_uses_committed_bytes_across_line_endings(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    fixture_repo(repo)
    expected = baseline.build(repo)
    git(repo, "config", "core.autocrlf", "true")
    (repo / "AGENTS.md").write_bytes(b"original\r\n")
    git(repo, "add", "--renormalize", "AGENTS.md")
    assert baseline.git(repo, "diff", "--cached", "--exit-code") == b""
    assert baseline.git(repo, "status", "--porcelain") == b""
    assert baseline.build(repo) == expected


@pytest.mark.parametrize("label,kind", [("P0", "pilot"), ("E1", "experiment"),
                                         ("E2", "experiment"), ("E3", "experiment")])
def test_formal_run_identity_uses_same_native_builder(tmp_path: Path, monkeypatch, label: str, kind: str) -> None:
    manifest = tmp_path / "baseline.json"
    manifest.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(native, "command", lambda *a, **k: "codex-cli 0.166.0" if a[0][0] != "git" else "a" * 40)
    monkeypatch.setattr(native, "scaffolding_digests", lambda root: {})
    monkeypatch.setattr(native, "sha256_file", lambda path: "sha256:" + "a" * 64)
    config = {"model": "test", "model_reasoning_effort": "medium", "sandbox_mode": "workspace-write",
              "sandbox_workspace_write": {"network_access": False}, "approval_policy": "never",
              "agents": {"max_concurrent_threads_per_session": 1, "max_depth": 1}}
    provision = {"mode": "test", "materialized_digest": "x", "observer_directory": str(tmp_path)}
    case = runner.case_for(label)
    prepared_sha = "b" * 40
    import featurebench_preparation
    monkeypatch.setattr(featurebench_preparation, "verify_preparation", lambda run_id, target: {
        "source_base_sha": case["base_sha"], "prepared_base_sha": prepared_sha,
        "prepared_tree_sha": "c" * 40,
        "preparation_manifest_sha256": "sha256:" + "d" * 64,
    })
    value = native.build_manifest(run_id=label + "-TEST", task="task", task_digest="sha256:x",
        repository=case["repository"], base_sha=prepared_sha, target=tmp_path,
        codex="codex", config=config, provision=provision, instance_id=case["instance_id"],
        experimental_case=label, baseline_manifest=manifest)
    assert value["run_kind"] == kind
    assert value["experimental_case"] == label
    assert value["instance_id"] == case["instance_id"]
    assert value["source_base_sha"] == case["base_sha"]
    assert value["base_sha"] == prepared_sha
    SchemaSet(ROOT / ".framework/schemas").validate("run-manifest.schema.json", value)
    historical = native.build_manifest(run_id="D30-TEST", task="task", task_digest="sha256:x",
        repository="local/test", base_sha="a" * 40, target=tmp_path, codex="codex",
        config=config, provision=provision)
    assert historical["run_kind"] == "d30-pre-p0-native-appserver"


def test_live_report_cannot_cross_runs_with_same_checkout() -> None:
    report = {"run_id": "P0-first-LIVE", "framework_head": "a" * 40,
              "target_repo": "same", "base_sha": "b" * 40}
    preflight.require_live_identity(report, "P0-first-LIVE")
    with pytest.raises(ValueError, match="another run"):
        preflight.require_live_identity(report, "P0-second-LIVE")


def test_native_runner_rejects_replaced_live_probe_after_preflight(tmp_path: Path, monkeypatch) -> None:
    run_id = "P0-attempt-123"
    target = tmp_path / "target"
    target.mkdir()
    base = "b" * 40
    head = "a" * 40
    baseline_path = tmp_path / "baseline.json"
    baseline_path.write_text("{}", encoding="utf-8")
    live = tmp_path / "evaluation/featurebench/inputs" / run_id / "live-preflight.json"
    live.parent.mkdir(parents=True)
    live.write_text('{"run_id":"P0-attempt-123-LIVE"}', encoding="utf-8")
    monkeypatch.setattr(native, "ROOT", tmp_path)
    monkeypatch.setattr(native, "command", lambda *a, **k: head)
    prepared = {"source_base_sha": "c" * 40, "prepared_base_sha": base,
                "prepared_tree_sha": "d" * 40,
                "preparation_manifest_sha256": "sha256:" + "e" * 64}
    import featurebench_preparation
    monkeypatch.setattr(featurebench_preparation, "verify_preparation", lambda run_id, target: prepared)
    required = {"framework_git", "framework_worktree", "task_input", "target_checkout",
                "new_run_id", "runtime_config", "canonical_references", "role_profiles",
                "skills_physical", "credential_handling", "platform", "live_protocol",
                "live_d27_isolation", "live_effective_config", "instructions_loaded",
                "skills_accessible", "protected_observer_write_denial"}
    report = {"instrument": "D30_PRE_P0_NATIVE_APPSERVER", "run_id": run_id,
              "framework_root": str(tmp_path.resolve()), "framework_head": head,
              "task_sha256": "sha256:" + "c" * 64, "target_repo": str(target.resolve()),
              "base_sha": base, "target_head": base, "critical_failure": False,
              "live_probe_run_id": run_id + "-LIVE",
              "live_report_sha256": baseline.manifest_bytes(live),
              "baseline_manifest_sha256": baseline.manifest_bytes(baseline_path),
              "source_base_sha": prepared["source_base_sha"],
              "prepared_tree_sha": prepared["prepared_tree_sha"],
              "preparation_manifest_sha256": prepared["preparation_manifest_sha256"],
              "checks": [{"name": name, "status": "PASS"} for name in required]}
    report_path = tmp_path / "preflight.json"
    report_path.write_text(json.dumps(report), encoding="utf-8")
    native.validate_preflight_report(report_path, run_id=run_id, task_digest=report["task_sha256"],
                                     target=target, base_sha=base, baseline_manifest=baseline_path)
    live.write_text('{"run_id":"P0-other-LIVE"}', encoding="utf-8")
    with pytest.raises(ValueError, match="changed"):
        native.validate_preflight_report(report_path, run_id=run_id, task_digest=report["task_sha256"],
                                         target=target, base_sha=base, baseline_manifest=baseline_path)


def test_formal_baseline_requires_explicit_matching_p0_approval(tmp_path: Path, monkeypatch) -> None:
    head = "a" * 40
    manifest = tmp_path / "manifest.json"
    manifest.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(runner, "git", lambda *args: "" if args[0] == "status" else head)
    monkeypatch.setattr(runner, "validate_manifest", lambda path, root: {"framework_head": head})
    with pytest.raises(ValueError, match="explicit researcher"):
        runner.check_baseline("E1", manifest)
    index = tmp_path / "p0-index.json"
    index.write_text(json.dumps({"case": "P0", "run_id": "P0-REAL"}), encoding="utf-8")
    assessment = tmp_path / "assessment.json"
    assessment.write_text(json.dumps({"p0_run_id": "P0-REAL", "human_actor_id": "INVESTIGADOR",
                                      "instrumentation_sufficient": True}), encoding="utf-8")
    record = {"decision": "APPROVED", "framework_head": head,
              "manifest_sha256": baseline.manifest_bytes(manifest),
              "human_actor_id": "INVESTIGADOR", "decided_at_utc": "2026-11-21T12:00:00Z",
              "p0_run_id": "P0-REAL", "p0_evidence_index_ref": str(index),
              "p0_evidence_index_sha256": baseline.manifest_bytes(index),
              "instrumentation_assessment_ref": str(assessment),
              "instrumentation_assessment_sha256": baseline.manifest_bytes(assessment)}
    approval = tmp_path / "approval.json"
    approval.write_text(json.dumps(record), encoding="utf-8")
    with pytest.raises(ValueError, match="P0 candidate"):
        runner.check_baseline("P0", manifest, approval)
    for label in ("E1", "E2", "E3"):
        assert runner.check_baseline(label, manifest, approval) == head
    approval.write_text(json.dumps({**record, "manifest_sha256": "sha256:wrong"}), encoding="utf-8")
    with pytest.raises(ValueError, match="incomplete"):
        runner.check_baseline("E1", manifest, approval)


def test_cache_and_agent_environment_are_separate(tmp_path: Path) -> None:
    cache = tmp_path / "private-cache"
    target = tmp_path / "checkout"
    target.mkdir()
    isolation.require_outside(cache, target)
    with pytest.raises(ValueError, match="overlaps"):
        isolation.require_outside(target / "cache", target)
    with pytest.raises(ValueError, match="overlaps"):
        isolation.require_outside(tmp_path, target)
    env = isolation.agent_env("P0-TEST", {"HF_HOME": str(cache), "HF_TOKEN": "secret",
                                           "CORE_V1_BENCH_CACHE_ROOT": str(cache), "LOCALAPPDATA": str(tmp_path)})
    assert env["HF_HOME"] != str(cache)
    assert "HF_TOKEN" not in env and "CORE_V1_BENCH_CACHE_ROOT" not in env
    assert env["HF_HUB_OFFLINE"] == "1"
    with pytest.raises(ValueError, match="overlaps"):
        isolation.require_outside(Path(env["HF_HOME"]).parent, Path(env["HF_HOME"]))
    with pytest.raises(RuntimeError, match="pinned V1.1"):
        runner.require_official_cache([str(cache / "wrong/data.arrow")], cache)
    with pytest.raises(RuntimeError, match="pinned V1.1"):
        runner.require_official_cache([str(target / runner.DATASET_COMMIT / "data.arrow")], cache)


def test_archive_classifies_real_states_without_inventing_d22(tmp_path: Path) -> None:
    files = {"run_manifest": {"exists": True, "integrity": "STABLE_READ", "required_when": "ALWAYS"},
             "raw_appserver_events": {"exists": True, "integrity": "STABLE_READ", "required_when": "ALWAYS"},
             "observer_status": {"exists": True, "integrity": "STABLE_READ", "required_when": "ALWAYS"},
             "patch_index": {"exists": False, "integrity": "MISSING", "required_when": "IF_OBSERVED"},
             "oracle_report": {"exists": False, "integrity": "MISSING", "required_when": "IF_EVALUATED"}}
    pending = archive.classify({"capture_status": "EVALUATION_PATCH_NOT_CAPTURED"}, {}, files,
                               [{"event": "GATE_REQUESTED", "gate": {"gate_id": "S01"}}])
    assert pending["execution"] == "GATE_PENDING"
    rejected = archive.classify({"decisions": [{"gate_id": "S01", "outcome": "REJECTED"}]}, {}, files, [])
    assert rejected["execution"] == "HUMAN_REJECTED"
    assert archive.classify({"instrumental_error": {"type": "Error"}}, {}, files, [])["execution"] == "INCOMPLETE_INSTRUMENTAL"
    assert archive.classify({"terminal_status": "RUN_COMPLETED_OBSERVED"}, {}, files, [])["execution"] == "CAPTURE_INSUFFICIENT"
    assert archive.d22_state(tmp_path, None)["status"] == "PENDING"
    normative = tmp_path / "evaluation/obligations/obligaciones_conformidad_core_v1_v8.md"
    normative.parent.mkdir(parents=True)
    normative.write_text("ST01 CH01", encoding="utf-8")
    matrix = tmp_path / "matrix.md"
    matrix.write_text("| Stage / ST01 | evidence |\n", encoding="utf-8")
    assert archive.d22_state(tmp_path, matrix)["missing_ids"] == ["CH01"]


def test_archive_detects_declared_oracle_digest_mismatch(tmp_path: Path) -> None:
    selected = runner.case_for("P0")
    run_id = "P0-audit-123"
    observer = tmp_path / ".framework/observer-runs" / run_id
    observer.mkdir(parents=True)
    run = tmp_path / ".framework/runs" / run_id
    report = run / "oracle/eval_outputs" / selected["instance_id"] / "attempt-1/report.json"
    report.parent.mkdir(parents=True)
    report.write_text("{}", encoding="utf-8")
    manifest = {"run_id": run_id, "instance_id": selected["instance_id"],
                "repository": selected["repository"], "base_sha": selected["base_sha"]}
    (observer / "run-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    cases = tmp_path / "evaluation/featurebench/cases.json"
    cases.parent.mkdir(parents=True)
    cases.write_text(json.dumps({"pilot": selected, "formal_cases": []}), encoding="utf-8")
    inputs = tmp_path / "evaluation/featurebench/inputs" / run_id
    inputs.mkdir(parents=True)
    (inputs / "eval-metadata.json").write_text(json.dumps({"evaluation_status": "FUNCTIONAL_PASS",
                                                        "report_sha256": "sha256:" + "0" * 64}), encoding="utf-8")
    indexed = archive.make_index(tmp_path, "P0", run_id)
    assert indexed["evidence"]["oracle_report"]["integrity"] == "DECLARED_MISMATCH"
    assert indexed["completeness"]["functional_evaluation"] == "INCOMPLETE_OR_ERROR"
