from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

from core_v1.baseline import (
    FROZEN_FIELDS, baseline_matches, scaffolding_digests, sha256_file,
)
from core_v1.run import RunWorkspace
from core_v1.storage import sha256_text, write_json


def _scaffolding(root: Path) -> None:
    for parent in (
        root / ".codex" / "agents",
        root / ".agents" / "skills" / "example",
        root / ".framework",
        root / "evaluation" / "featurebench",
    ):
        parent.mkdir(parents=True, exist_ok=True)
    (root / "AGENTS.md").write_text("Orchestrator\n", encoding="utf-8")
    (root / ".codex" / "agents" / "architect.toml").write_text(
        'name = "architect"\n', encoding="utf-8"
    )
    (root / ".agents" / "skills" / "example" / "SKILL.md").write_text(
        "skill\n", encoding="utf-8"
    )
    (root / ".framework" / "contracts.toml").write_text(
        "[io_contracts]\n", encoding="utf-8"
    )
    (root / ".codex" / "config.toml").write_text(
        'model = "frozen"\n', encoding="utf-8"
    )
    (root / "evaluation" / "featurebench" / "experimental-config.json").write_text(
        "{}\n", encoding="utf-8"
    )


def test_baseline_digests_detect_role_or_contract_mutations(tmp_path):
    _scaffolding(tmp_path)
    scaffold = scaffolding_digests(tmp_path)
    observed = {
        "framework_head": "commit-sha",
        **scaffold,
        "codex_version_observed": "codex 0.166.0",
        "featurebench_version_observed": "featurebench 0.3.0",
        "experimental_config_sha256": sha256_file(
            tmp_path / "evaluation" / "featurebench" / "experimental-config.json"
        ),
        "codex_config_sha256": sha256_file(
            tmp_path / ".codex" / "config.toml"
        ),
    }
    assert baseline_matches(dict(observed), observed)
    (tmp_path / ".codex" / "agents" / "architect.toml").write_text(
        'name = "modified"\n', encoding="utf-8"
    )
    assert not baseline_matches(dict(observed), {
        **observed, **scaffolding_digests(tmp_path),
    })
    assert not baseline_matches({}, observed)


def test_freeze_requires_successful_pilot_and_matching_head(tmp_path, monkeypatch):
    _scaffolding(tmp_path)
    digests = scaffolding_digests(tmp_path)
    workspace = RunWorkspace(tmp_path, "P0-FEATUREBENCH")
    workspace.initialize({
        "run_id": "P0-FEATUREBENCH",
        "repository": "owner/repo",
        "base_sha": "0123456789",
        "run_kind": "pilot",
        "instance_id": "X",
        "instrumentation_version": "frozen-commit",
        "codex_version": "codex 0.166.0",
        **digests,
    })
    exit_file = tmp_path / "evaluation" / "featurebench" / "p0-exit-validation.json"
    preflight_file = tmp_path / "evaluation" / "featurebench" / "preflight-p0.json"
    write_json(exit_file, {
        "run_id": "P0-FEATUREBENCH",
        "technical_pilot_exit": True,
        "criteria": {f"C{i}": True for i in range(1, 10)},
    })
    write_json(preflight_file, {
        "framework_head": "frozen-commit",
        "status": "PASS",
        "codex_version_observed": "codex 0.166.0",
        "featurebench_version_observed": "featurebench 0.3.0",
    })
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import freeze_core_v1_baseline as freeze

    monkeypatch.setattr(freeze, "ROOT", tmp_path)
    monkeypatch.setattr(
        freeze, "command",
        lambda *cmd: "frozen-commit" if cmd == ("rev-parse", "HEAD") else "",
    )
    monkeypatch.setattr(sys, "argv", ["freeze_core_v1_baseline.py"])
    assert freeze.main() == 0
    result = json.loads(
        (tmp_path / ".framework" / "frozen-baseline.json").read_text(encoding="utf-8")
    )
    assert result["framework_head"] == "frozen-commit"
    assert baseline_matches(result, {
        key: result[key] for key in FROZEN_FIELDS
    })

    write_json(exit_file, {
        "run_id": "P0-FEATUREBENCH",
        "technical_pilot_exit": False,
        "criteria": {f"C{i}": True for i in range(1, 10)},
    })
    with pytest.raises(RuntimeError, match="not validated"):
        freeze.main()


def test_private_oracle_archive_keeps_reports_outside_framework(tmp_path, monkeypatch):
    from core_v1.featurebench import read_featurebench_instance_result

    root = tmp_path / "framework"
    root.mkdir()
    workspace = RunWorkspace(root, "P0-FEATUREBENCH")
    workspace.initialize({
        "run_id": "P0-FEATUREBENCH", "repository": "owner/repo",
        "base_sha": "abcdef123", "instance_id": "X",
        "target_repo_path": str(tmp_path / "target"),
        "task_sha256": "sha256:task-fixture",
    })
    patch = "diff --git a/a.py b/a.py\n"
    patch_file = workspace.run_dir / "changeset.patch"
    patch_file.write_text(patch, encoding="utf-8")
    change = workspace.artifacts.publish(
        artifact_id="A:ChangeSet:P0", artifact_type="ChangeSet",
        ref=patch_file.relative_to(root).as_posix(),
        digest=sha256_text(patch),
        logical_producer_agent_id="IM-1", logical_producer_role="implementer",
    )
    workspace.events.append(
        "GATE_REQUESTED", layer="semantic",
        gate={"gate_id": "S07/S08",
              "reviewed_artifact_refs": [change.as_ref().to_dict()]},
    )
    workspace.events.append(
        "GATE_DECIDED", layer="semantic",
        gate_id="S07/S08", status="APPROVED",
    )
    workspace.events.append("RUN_COMPLETED", layer="semantic")

    prediction = root / "evaluation" / "featurebench" / "p0-prediction.jsonl"
    prediction.parent.mkdir(parents=True, exist_ok=True)
    prediction.write_text(
        json.dumps({
            "instance_id": "X", "model_patch": patch,
            "model_name_or_path": "core-v1",
        }) + "\n", encoding="utf-8",
    )
    staged = workspace.run_dir / "oracle" / "prediction.jsonl"
    staged.parent.mkdir(parents=True, exist_ok=True)
    staged.write_bytes(prediction.read_bytes())
    report = workspace.run_dir / "oracle" / "eval_outputs" / "X" / "attempt-1" / "report.json"
    write_json(report, {
        "X": {
            "featurebench_eval_completed": True, "n_attempt": 1,
            "resolved": False, "patch_successfully_applied": True,
            "pass_rate": 0.5,
            "tests_status": {
                "FAIL_TO_PASS": {"success": ["hidden"], "failure": []},
                "PASS_TO_PASS": {"success": [], "failure": []},
            },
        }
    })
    oracle_metadata = {
        "run_id": "P0-FEATUREBENCH", "instance_id": "X",
        "change_set": {
            "artifact_id": change.artifact_id,
            "revision": change.revision,
            "digest": change.digest,
        },
        "evaluation_patch": {"patch_sha256": sha256_text(patch),
                             "candidate_tree": "fixture-tree",
                             "manifest_ref": "fixture-manifest"},
        "returncode": 0, "result_valid": True,
        "functional_result": read_featurebench_instance_result(report, instance_id="X"),
        "evaluation_status": "FUNCTIONAL_FAIL",
        "report_ref": report.relative_to(workspace.run_dir).as_posix(),
        "report_sha256": "sha256:" + hashlib.sha256(report.read_bytes()).hexdigest(),
        "prediction_ref": staged.relative_to(workspace.run_dir).as_posix(),
        "prediction_sha256": "sha256:" + hashlib.sha256(staged.read_bytes()).hexdigest(),
        "command": ["fb", "eval", "-p", str(staged.resolve())],
    }
    metadata = root / "evaluation" / "featurebench" / "p0-featurebench-eval-invocation.json"
    write_json(metadata, oracle_metadata)

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import archive_private_oracle as archiver
    monkeypatch.setattr(archiver, "ROOT", root)
    monkeypatch.setattr(archiver, "validate", lambda *_args, **_kwargs: {
        "change_set": {"artifact_id": change.artifact_id,
                       "revision": change.revision, "digest": change.digest},
    })
    external = tmp_path / "private"
    external.mkdir()
    argv = [
        "archive_private_oracle.py", "--run-id", "P0-FEATUREBENCH",
        "--prediction", str(prediction),
        "--featurebench-eval", str(metadata),
        "--destination", str(external),
    ]
    monkeypatch.setattr(sys, "argv", argv)
    assert archiver.main() == 0
    target = external / "P0-FEATUREBENCH"
    assert (target / "eval_outputs" / "X" / "attempt-1" / "report.json").is_file()
    archive_manifest = json.loads(
        (target / "private-evidence-manifest.json").read_text(encoding="utf-8")
    )
    assert archive_manifest["change_set"]["digest"] == change.digest
    with pytest.raises(FileExistsError):
        archiver.main()
    monkeypatch.setattr(sys, "argv", argv[:-1] + [str(root)])
    with pytest.raises(ValueError, match="inside the repository"):
        archiver.main()
