import json

import pytest

from core_v1.featurebench import (
    FeatureBenchTask,
    build_prediction,
    load_task_descriptor,
    sanitize_task_row,
    write_prediction_jsonl,
    write_task_descriptor,
)


def test_task_sanitization_keeps_only_agent_visible_fields(tmp_path):
    row = {
        "instance_id": "X",
        "repository": "owner/repo",
        "base_sha": "abcdef1",
        "problem_statement": "Implement feature.",
        "gold_patch": "SECRET",
        "test_patch": "SECRET TEST",
        "FAIL_TO_PASS": ["hidden"],
        "PASS_TO_PASS": ["hidden"],
    }
    task = sanitize_task_row(row, label="P0")
    path = tmp_path / "task.json"
    write_task_descriptor(path, task)
    written = json.loads(path.read_text(encoding="utf-8"))

    assert written["instance_id"] == "X"
    assert "gold_patch" not in written
    assert "test_patch" not in written
    assert "FAIL_TO_PASS" not in written
    assert "PASS_TO_PASS" not in written


def test_runtime_descriptor_rejects_forbidden_fields(tmp_path):
    path = tmp_path / "task.json"
    path.write_text(
        json.dumps(
            {
                "label": "P0",
                "instance_id": "X",
                "repository": "owner/repo",
                "base_sha": "abcdef1",
                "problem_statement": "Task.",
                "dataset_version": "V1.1",
                "split": "full",
                "gold_patch": "must-not-enter-runtime",
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="forbidden evaluator fields"):
        load_task_descriptor(path)


def test_prediction_format_is_external_oracle_ready(tmp_path):
    prediction = build_prediction(
        instance_id="X",
        model_patch="diff --git a/a.py b/a.py\n",
        model_name_or_path="core-v1/gpt-5.6-luna",
    )
    path = tmp_path / "prediction.jsonl"
    write_prediction_jsonl(path, prediction)
    row = json.loads(path.read_text(encoding="utf-8"))
    assert set(row) == {
        "instance_id",
        "model_patch",
        "model_name_or_path",
    }



def _native_report(instance_id: str, *, resolved: bool = False) -> dict:
    return {
        instance_id: {
            "n_attempt": 1,
            "featurebench_eval_completed": True,
            "resolved": resolved,
            "patch_successfully_applied": True,
            "pass_rate": 0.5,
            "tests_status": {
                "FAIL_TO_PASS": {"success": ["hidden-a"], "failure": ["hidden-b"]},
                "PASS_TO_PASS": {"success": ["hidden-c"], "failure": []},
            },
        }
    }


def test_completed_featurebench_fail_is_valid_and_sanitized(tmp_path):
    import hashlib

    from core_v1.featurebench import (
        oracle_result_is_valid,
        read_featurebench_instance_result,
    )
    from core_v1.storage import write_json

    base = tmp_path / "run"
    path = base / "oracle" / "eval_outputs" / "X" / "attempt-1" / "report.json"
    write_json(path, _native_report("X"))
    outcome = read_featurebench_instance_result(path, instance_id="X")
    assert outcome["status"] == "FAIL"
    assert outcome["test_counts"]["fail_to_pass"] == {"passed": 1, "failed": 1}
    assert "hidden-a" not in json.dumps(outcome)
    metadata = {
        "run_id": "R1", "instance_id": "X", "returncode": 0,
        "result_valid": True, "functional_result": outcome,
        "evaluation_status": "FUNCTIONAL_FAIL",
        "report_ref": "oracle/eval_outputs/X/attempt-1/report.json",
        "report_sha256": "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest(),
    }
    assert oracle_result_is_valid(metadata, run_dir=base, instance_id="X", run_id="R1")
    assert not oracle_result_is_valid(metadata, run_dir=base, instance_id="Y", run_id="R1")
    assert not oracle_result_is_valid(metadata, run_dir=base, instance_id="X", run_id="R2")
    path.write_text('{"X": {}}', encoding="utf-8")
    assert not oracle_result_is_valid(metadata, run_dir=base, instance_id="X", run_id="R1")


def test_featurebench_oracle_rejects_incomplete_or_error(tmp_path):
    from core_v1.featurebench import read_featurebench_instance_result

    report = _native_report("X")
    report["X"]["featurebench_eval_completed"] = False
    path = tmp_path / "report.json"
    path.write_text(json.dumps(report), encoding="utf-8")
    with pytest.raises(ValueError, match="not complete"):
        read_featurebench_instance_result(path, instance_id="X")

    report["X"]["featurebench_eval_completed"] = True
    report["X"]["error"] = "infra failure"
    path.write_text(json.dumps(report), encoding="utf-8")
    with pytest.raises(ValueError, match="evaluator error"):
        read_featurebench_instance_result(path, instance_id="X")


def test_featurebench_wrapper_preserves_raw_hidden_reports_outside_git(
    tmp_path, monkeypatch
):
    import sys
    from types import SimpleNamespace

    from core_v1.run import RunWorkspace
    from core_v1.storage import write_json

    sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1] / "scripts"))
    import run_featurebench_eval as wrapper

    workspace = RunWorkspace(tmp_path, "P0-FEATUREBENCH")
    workspace.initialize({
        "run_id": "P0-FEATUREBENCH",
        "repository": "owner/repo",
        "base_sha": "0123456789",
        "instance_id": "X",
        "target_repo_path": str(tmp_path / "target"),
        "task_sha256": "sha256:task-fixture",
    })
    # The wrapper must evaluate the exact finalized and approved ChangeSet.
    from core_v1.storage import sha256_text

    final_patch_path = workspace.run_dir / "final.patch"
    final_patch_path.write_text("some patch", encoding="utf-8")
    change = workspace.artifacts.publish(
        artifact_id="A:ChangeSet:P0", artifact_type="ChangeSet",
        ref=final_patch_path.relative_to(tmp_path).as_posix(),
        digest=sha256_text("some patch"),
        logical_producer_agent_id="IM-1",
        logical_producer_role="implementer",
    )
    workspace.events.append(
        "GATE_REQUESTED", layer="semantic",
        gate={"gate_id": "S07/S08",
              "reviewed_artifact_refs": [change.as_ref().to_dict()]},
    )
    workspace.events.append(
        "GATE_DECIDED", layer="semantic", gate_id="S07/S08",
        status="APPROVED",
    )
    workspace.events.append("RUN_COMPLETED", layer="semantic")
    prediction = tmp_path / "p0-prediction.jsonl"
    prediction.write_text(
        json.dumps({"instance_id": "X", "model_patch": "some patch", "model_name_or_path": "core-v1"}) + "\n",
        encoding="utf-8",
    )

    def fake_run(cmd, **kwargs):
        assert str(workspace.run_dir / "oracle" / "prediction.jsonl") in cmd
        write_json(
            workspace.run_dir / "oracle" / "eval_outputs" / "X" / "attempt-1" / "report.json",
            _native_report("X"),
        )
        return SimpleNamespace(returncode=0, stdout="hidden-test-identifiers", stderr="")

    monkeypatch.setattr(wrapper, "ROOT", tmp_path)
    monkeypatch.setattr(wrapper.shutil, "which", lambda _: "/usr/bin/fb")
    monkeypatch.setattr(wrapper, "validate", lambda *_args, **_kwargs: {
        "patch_sha256": sha256_text("some patch"), "patch_bytes": b"some patch",
        "change_set": {"artifact_id": change.artifact_id, "revision": change.revision,
                       "digest": change.digest},
        "manifest_ref": str(tmp_path / "evaluation-manifest.json"),
        "candidate_tree": "fixture-tree",
    })
    monkeypatch.setattr(wrapper.subprocess, "run", fake_run)
    monkeypatch.setattr(sys, "argv", [
        "run_featurebench_eval.py", "--run-id", "P0-FEATUREBENCH",
        "--predictions", str(prediction),
    ])
    assert wrapper.main() == 0
    metadata = json.loads(
        (tmp_path / "evaluation" / "featurebench" / "p0-featurebench-eval-invocation.json").read_text(encoding="utf-8")
    )
    assert metadata["result_valid"] is True
    assert metadata["evaluation_patch"]["patch_sha256"] == sha256_text("some patch")
    assert metadata["functional_result"]["status"] == "FAIL"
    assert "hidden-test-identifiers" not in json.dumps(metadata)
    assert (workspace.run_dir / "oracle" / "fb-stdout.log").read_text(encoding="utf-8") == "hidden-test-identifiers"


def test_oracle_chain_rejects_stale_predictions_and_revisions(tmp_path):
    import hashlib

    from core_v1.featurebench import oracle_result_is_valid, read_featurebench_instance_result
    from core_v1.storage import write_json, sha256_text

    instance = "X"
    base = tmp_path / "run"
    staged = base / "oracle" / "prediction.jsonl"
    exported = tmp_path / "p0-prediction.jsonl"
    patch = "diff --git a/f b/f\n"
    payload = json.dumps({
        "instance_id": instance, "model_patch": patch,
        "model_name_or_path": "core-v1"
    }) + "\n"
    staged.parent.mkdir(parents=True, exist_ok=True)
    staged.write_text(payload, encoding="utf-8")
    exported.write_text(payload, encoding="utf-8")
    report = base / "oracle" / "eval_outputs" / instance / "attempt-1" / "report.json"
    write_json(report, _native_report(instance))
    outcome = read_featurebench_instance_result(report, instance_id=instance)
    final_change = {
        "artifact_id": "A:ChangeSet:P0", "revision": 2,
        "digest": sha256_text(patch),
    }
    metadata = {
        "run_id": "P0-FEATUREBENCH", "instance_id": instance,
        "returncode": 0, "result_valid": True,
        "functional_result": outcome,
        "evaluation_status": "FUNCTIONAL_FAIL",
        "report_ref": report.relative_to(base).as_posix(),
        "report_sha256": "sha256:" + hashlib.sha256(report.read_bytes()).hexdigest(),
        "prediction_ref": staged.relative_to(base).as_posix(),
        "prediction_sha256": "sha256:" + hashlib.sha256(staged.read_bytes()).hexdigest(),
        "change_set": dict(final_change),
        "evaluation_patch": {"patch_sha256": sha256_text(patch),
                             "candidate_tree": "fixture-tree",
                             "manifest_ref": "fixture-manifest"},
        "command": ["/bin/fb", "eval", "-p", str(staged.resolve())],
    }
    def valid():
        return oracle_result_is_valid(
            metadata, run_dir=base, instance_id=instance,
            run_id="P0-FEATUREBENCH", final_changeset=final_change,
            prediction_path=exported,
        )
    assert valid()
    exported.write_text(payload.replace("b/f", "b/other"), encoding="utf-8")
    assert not valid()
    exported.write_text(payload, encoding="utf-8")
    final_change["revision"] += 1
    assert not valid()
    final_change["revision"] -= 1
    assert valid()
    staged.write_text(payload.replace("a/f", "a/other"), encoding="utf-8")
    assert not valid()


def test_final_changeset_approved_requires_matching_review_and_closure():
    from core_v1.featurebench import final_changeset_approved

    expected = {"artifact_id": "A:ChangeSet:P0", "revision": 2}
    events = [
        {"event": "GATE_REQUESTED", "gate": {
            "gate_id": "S07/S08", "reviewed_artifact_refs": [
                {"artifact_id": "A:ChangeSet:P0", "revision": 1,
                 "artifact_type": "ChangeSet"},
            ]}},
        {"event": "GATE_DECIDED", "gate_id": "S07/S08", "status": "APPROVED"},
        {"event": "RUN_COMPLETED"},
    ]
    assert not final_changeset_approved(events, final_change=expected)
    events[0]["gate"]["reviewed_artifact_refs"][0]["revision"] = 2
    assert final_changeset_approved(events, final_change=expected)
    events.pop()
    assert not final_changeset_approved(events, final_change=expected)



def test_featurebench_version_reads_package_metadata_not_unsupported_cli(monkeypatch):
    import core_v1.featurebench as featurebench

    seen = []
    def version(distribution):
        seen.append(distribution)
        return "0.3.0"

    monkeypatch.setattr(featurebench, "distribution_version", version)
    assert featurebench.installed_featurebench_version() == "featurebench 0.3.0"
    assert seen == ["featurebench"]
