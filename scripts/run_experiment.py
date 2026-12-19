"""One declarative entry point for the four native observational experiments.

No specialist selection, Gate decision, or semantic event is made here.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tomllib
from importlib.metadata import version
from datetime import datetime

from core_v1.featurebench import ensure_exact_base, load_task_descriptor, sanitize_task_row, write_task_descriptor
from experiment_manifest import manifest_bytes, validate as validate_manifest
from experiment_isolation import (agent_env, benchmark_env, private_cache_root,
                                  require_outside, require_no_known_hidden_copies)
from featurebench_preparation import prepare as prepare_workspace, verify_preparation

ROOT = Path(__file__).resolve().parents[1]
INPUTS = ROOT / "evaluation" / "featurebench" / "inputs"
TAGS = {"P0": "core-v1-p0-recovery-candidate", "E1": "core-v1-experimental-baseline",
        "E2": "core-v1-experimental-baseline", "E3": "core-v1-experimental-baseline"}
SCRIPTS = {"live-preflight": "live_preflight_appserver.py",
           "preflight": "preflight_pre_p0_appserver.py",
           "run": "run_pre_p0_appserver.py",
           "export": "export_featurebench_prediction.py",
           "evaluate": "run_featurebench_eval.py"}
DATASET_COMMIT = "76b4a4566e04f4bcc13c35125d4f301791efa736"


def git(*args: str) -> str:
    result = subprocess.run(["git", *args], cwd=ROOT, text=True, capture_output=True)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "git command failed")
    return result.stdout.strip()


def case_for(label: str) -> dict:
    cases = json.loads((ROOT / "evaluation/featurebench/cases.json").read_text(encoding="utf-8"))
    items = [cases["pilot"], *cases["formal_cases"]]
    matches = [item for item in items if item["label"] == label]
    if len(matches) != 1:
        raise ValueError("case selection is missing or ambiguous")
    return matches[0]


def official_row(selected: dict) -> dict:
    """Read only agent-visible fields from the pinned official V1.1 release."""
    cache = private_cache_root()
    require_outside(cache, ROOT)
    os.environ.update(benchmark_env(cache, os.environ))
    from datasets import load_dataset

    dataset = load_dataset("LiberCoders/FeatureBench", split="full", revision=DATASET_COMMIT)
    cache_paths = [entry.get("filename", "") for entry in dataset.cache_files]
    require_official_cache(cache_paths, cache)
    visible = dataset.select_columns(["instance_id", "repo", "base_commit", "problem_statement"])
    matches = [row for row in visible if row["instance_id"] == selected["instance_id"]]
    if len(matches) != 1:
        raise ValueError("selected instance absent or duplicated in official V1.1 full split")
    return matches[0]


def require_official_cache(paths: list[str], cache: Path) -> None:
    if not paths or not all(DATASET_COMMIT in path and Path(path).resolve().is_relative_to(cache)
                            for path in paths):
        raise RuntimeError("dataset cache cannot prove the pinned V1.1 revision")


def paths(label: str, run_id: str) -> tuple[Path, Path, Path]:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{5,99}", run_id):
        raise ValueError("invalid run-id")
    base = INPUTS / run_id
    return base / "task.json", base / "task.md", base


def check_baseline(label: str, manifest_path: Path, approval_path: Path | None = None) -> str:
    if git("status", "--porcelain"):
        raise RuntimeError("framework working tree must be clean")
    head = git("rev-parse", "HEAD")
    tag = TAGS[label]
    if git("rev-parse", "--verify", f"refs/tags/{tag}^{{commit}}") != head:
        raise RuntimeError(f"HEAD differs from required {tag} baseline")
    manifest = validate_manifest(manifest_path, root=ROOT)
    if manifest["framework_head"] != head:
        raise ValueError("baseline manifest HEAD mismatch")
    if label == "P0" and approval_path is not None:
        raise ValueError("P0 candidate does not take an E1-E3 approval record")
    if label != "P0":
        if approval_path is None:
            raise ValueError("E1-E3 require an explicit researcher baseline approval record")
        if approval_path.resolve(strict=True).is_relative_to(ROOT.resolve()):
            raise ValueError("baseline approval record must be outside the executable checkout")
        approval = json.loads(approval_path.resolve(strict=True).read_text(encoding="utf-8"))
        if (approval.get("decision") != "APPROVED"
                or approval.get("framework_head") != head
                or approval.get("manifest_sha256") != manifest_bytes(manifest_path)
                or not approval.get("human_actor_id")
                or not approval.get("decided_at_utc")
                or not approval.get("p0_run_id")):
            raise ValueError("baseline approval identity or decision is incomplete")
        decided = datetime.fromisoformat(approval["decided_at_utc"].replace("Z", "+00:00"))
        if decided.tzinfo is None or decided.utcoffset().total_seconds() != 0:
            raise ValueError("baseline approval time must be explicit UTC")
        for key, expected in (("p0_evidence_index_ref", "p0_evidence_index_sha256"),
                              ("instrumentation_assessment_ref", "instrumentation_assessment_sha256")):
            path = Path(approval.get(key, "")).resolve(strict=True)
            if manifest_bytes(path) != approval.get(expected):
                raise ValueError(f"baseline approval {key} digest mismatch")
        index = json.loads(Path(approval["p0_evidence_index_ref"]).read_text(encoding="utf-8"))
        assessment = json.loads(Path(approval["instrumentation_assessment_ref"]).read_text(encoding="utf-8"))
        if (index.get("case") != "P0" or index.get("run_id") != approval["p0_run_id"]
                or assessment.get("p0_run_id") != approval["p0_run_id"]
                or assessment.get("instrumentation_sufficient") is not True
                or assessment.get("human_actor_id") != approval["human_actor_id"]):
            raise ValueError("baseline approval lacks matching P0 evidence and explicit assessment")
    return head


def check_environment() -> None:
    config = json.loads((ROOT / "evaluation/featurebench/experimental-config.json").read_text(encoding="utf-8"))
    if config.get("featurebench_dataset_commit") != DATASET_COMMIT:
        raise RuntimeError("pinned FeatureBench dataset commit mismatch")
    codex_config = tomllib.loads((ROOT / ".codex/config.toml").read_text(encoding="utf-8"))
    if sys.version_info < (3, 12):
        raise RuntimeError("Python >=3.12 required")
    if version("featurebench") != config["featurebench_cli_version"]:
        raise RuntimeError("FeatureBench version mismatch")
    expected = {"model": config["model"], "model_reasoning_effort": config["reasoning_effort"],
                "sandbox_mode": config["sandbox_mode"], "approval_policy": config["approval_policy"]}
    if any(codex_config.get(key) != value for key, value in expected.items()):
        raise RuntimeError("Codex configuration mismatch")
    if codex_config.get("web_search") != "disabled":
        raise RuntimeError("Codex web search must be disabled")
    if codex_config["sandbox_workspace_write"]["network_access"] is not config["network_access"]:
        raise RuntimeError("Codex network policy mismatch")
    if codex_config["agents"]["max_concurrent_threads_per_session"] != config["max_concurrent_subagents"]:
        raise RuntimeError("Codex agent concurrency mismatch")
    if (codex_config["windows"]["sandbox"] != "unelevated"
            or codex_config["features"].get("multi_agent_v2") is not False
            or codex_config["agents"].get("enabled") is not True):
        raise RuntimeError("Codex native-agent or Windows sandbox setting mismatch")
    executable = shutil.which("codex.cmd") or shutil.which("codex")
    if executable is None:
        raise RuntimeError("Codex CLI executable not found")
    codex = subprocess.run([executable, "--version"], text=True, capture_output=True)
    if codex.returncode or config["codex_version"] not in codex.stdout:
        raise RuntimeError("Codex CLI version mismatch")


def check_task(label: str, run_id: str) -> tuple[dict, Path]:
    selected = case_for(label)
    descriptor_path, task_path, _ = paths(label, run_id)
    task = load_task_descriptor(descriptor_path)
    for field in ("label", "instance_id", "repository", "base_sha"):
        if getattr(task, field) != selected[field]:
            raise ValueError(f"official task {field} mismatch")
    if task.dataset_version != "V1.1" or task.split != "full":
        raise ValueError("official task dataset or split mismatch")
    if not task_path.is_file() or task_path.read_bytes() != task.problem_statement.encode("utf-8"):
        raise ValueError("task.md bytes differ from sanitized official statement")
    return selected, task_path


def checked_context(label: str, run_id: str, target: Path, *, manifest_path: Path,
                    approval_path: Path | None = None,
                    require_clean_target: bool = True) -> tuple[dict, Path, str]:
    head = check_baseline(label, manifest_path, approval_path)
    check_environment()
    selected, task_path = check_task(label, run_id)
    staging = json.loads((INPUTS / run_id / "staging-isolation.json").read_text(encoding="utf-8"))
    cache = Path(staging["cache_root"]).resolve(strict=True)
    if cache != private_cache_root():
        raise ValueError("active benchmark cache differs from the staged exclusive cache")
    empty_agent_cache = Path(agent_env(run_id, os.environ)["HF_HOME"])
    surfaces = [ROOT, target, empty_agent_cache]
    if os.environ.get("CODEX_HOME"):
        surfaces.append(Path(os.environ["CODEX_HOME"]))
    require_outside(cache, *surfaces)
    if staging.get("dataset_commit") != DATASET_COMMIT or staging.get("task_sha256") != (
            "sha256:" + hashlib.sha256(task_path.read_bytes()).hexdigest()):
        raise ValueError("staging isolation record does not match official task")
    prepared = verify_preparation(run_id, target, require_clean=require_clean_target)
    if prepared.get("evaluator_prepatch_tree_sha") != prepared["prepared_tree_sha"]:
        raise ValueError("formal run lacks verified evaluator prepatch tree equality")
    if prepared["source_base_sha"] != selected["base_sha"] or prepared["repository"] != selected["repository"]:
        raise ValueError("prepared workspace differs from selected official source")
    require_no_known_hidden_copies(cache)
    ensure_exact_base(target.resolve(strict=True), expected_base_sha=prepared["prepared_base_sha"],
                      require_clean=require_clean_target)
    selected = {**selected, "prepared_base_sha": prepared["prepared_base_sha"],
                "prepared_tree_sha": prepared["prepared_tree_sha"],
                "preparation_manifest_sha256": prepared["preparation_manifest_sha256"]}
    return selected, task_path, head


def call(script: str, args: list[str], *, run_id: str, benchmark: bool = False) -> int:
    env = benchmark_env(private_cache_root(), os.environ) if benchmark else agent_env(run_id, os.environ)
    env["PYTHONPATH"] = str(ROOT / "src")
    return subprocess.call([sys.executable, str(ROOT / "scripts" / script), *args], cwd=ROOT, env=env)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["stage", "prepare", "check", *SCRIPTS, "archive"])
    parser.add_argument("--case", required=True, choices=list(TAGS))
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--target-repo", type=Path)
    parser.add_argument("--auth-file", type=Path)
    parser.add_argument("--baseline-manifest", type=Path)
    parser.add_argument("--approval-record", type=Path)
    parser.add_argument("--d22-matrix", type=Path)
    args = parser.parse_args()
    label, run_id = args.case, args.run_id
    selected = case_for(label)
    descriptor_path, task_path, base = paths(label, run_id)
    if args.action == "stage":
        if base.exists():
            raise FileExistsError("staged run input already exists")
        if args.target_repo is None:
            parser.error("stage requires --target-repo to check cache isolation")
        cache = private_cache_root()
        surfaces = [ROOT, args.target_repo, Path(agent_env(run_id, os.environ)["HF_HOME"])]
        if os.environ.get("CODEX_HOME"):
            surfaces.append(Path(os.environ["CODEX_HOME"]))
        require_outside(cache, *surfaces)
        row = official_row(selected)
        task = sanitize_task_row(row, label=label)
        for field in ("instance_id", "repository", "base_sha"):
            if getattr(task, field) != selected[field]:
                raise ValueError(f"official row {field} mismatch")
        base.mkdir(parents=True)
        write_task_descriptor(descriptor_path, task)
        task_path.write_bytes(task.problem_statement.encode("utf-8"))
        (base / "staging-isolation.json").write_text(json.dumps({
            "dataset_commit": DATASET_COMMIT, "cache_root": str(cache),
            "task_sha256": "sha256:" + hashlib.sha256(task_path.read_bytes()).hexdigest(),
            "static_surface_check": "PASS", "sandbox_hidden_data_access": "NOT_VERIFIED",
        }, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"descriptor": str(descriptor_path), "task_sha256":
                          "sha256:" + hashlib.sha256(task_path.read_bytes()).hexdigest()}))
        return 0
    if args.action == "prepare":
        if args.target_repo is None:
            parser.error("prepare requires --target-repo")
        if args.baseline_manifest is None:
            parser.error("prepare requires --baseline-manifest")
        check_baseline(label, args.baseline_manifest, args.approval_record)
        check_environment()
        check_task(label, run_id)
        staging = json.loads((base / "staging-isolation.json").read_text(encoding="utf-8"))
        if (Path(staging["cache_root"]).resolve(strict=True) != private_cache_root()
                or staging.get("dataset_commit") != DATASET_COMMIT
                or staging.get("task_sha256") != "sha256:" + hashlib.sha256(task_path.read_bytes()).hexdigest()):
            raise ValueError("prepare requires the exact staged private cache and task")
        record = prepare_workspace(run_id, args.target_repo)
        print(json.dumps({key: record[key] for key in (
            "run_id", "source_base_sha", "prepared_base_sha", "prepared_tree_sha",
            "preparation_manifest_sha256")}, sort_keys=True))
        return 0
    if args.action == "archive":
        argv = ["--case", label, "--run-id", run_id]
        if args.d22_matrix:
            argv += ["--d22-matrix", str(args.d22_matrix)]
        return call("archive_experiment.py", argv, run_id=run_id)
    if args.target_repo is None:
        parser.error("this action requires --target-repo")
    if args.baseline_manifest is None:
        parser.error("formal actions require --baseline-manifest")
    target = args.target_repo.resolve(strict=True)
    selected, task_path, head = checked_context(label, run_id, target,
                                               manifest_path=args.baseline_manifest,
                                               approval_path=args.approval_record,
                                               require_clean_target=args.action in {"check", "live-preflight", "preflight", "run"})
    if args.action == "check":
        print(json.dumps({"case": label, "run_id": run_id, "framework_head": head,
                          "baseline_tag": TAGS[label], "source_base_sha": selected["base_sha"],
                          "target_head": selected["prepared_base_sha"]}))
        return 0
    common = ["--target-repo", str(target), "--base-sha", selected["prepared_base_sha"],
              "--run-id", run_id]
    live = base / "live-preflight.json"
    report = base / "preflight.json"
    if args.action == "live-preflight":
        if live.exists():
            raise FileExistsError("live preflight report exists")
        argv = ["--target-repo", str(target), "--base-sha", selected["prepared_base_sha"],
                "--run-id", run_id + "-LIVE", "--report", str(live)]
        if args.auth_file:
            argv += ["--auth-file", str(args.auth_file)]
        return call(SCRIPTS[args.action], argv, run_id=run_id)
    if args.action == "preflight":
        if report.exists():
            raise FileExistsError("preflight report exists")
        argv = ["--task-file", str(task_path), *common,
                "--live-report", str(live), "--expected-live-run-id", run_id + "-LIVE",
                "--baseline-manifest", str(args.baseline_manifest), "--report", str(report),
                "--preparation-manifest", str(base / "preparation.json")]
        if args.approval_record:
            argv += ["--approval-record", str(args.approval_record)]
        return call(SCRIPTS[args.action], argv, run_id=run_id)
    if args.action == "run":
        argv = ["--task-file", str(task_path), *common, "--repository", selected["repository"],
                "--instance-id", selected["instance_id"], "--experimental-case", label,
                "--baseline-manifest", str(args.baseline_manifest),
                "--preflight-report", str(report)]
        if args.approval_record:
            argv += ["--approval-record", str(args.approval_record)]
        if args.auth_file:
            argv += ["--auth-file", str(args.auth_file)]
        return call(SCRIPTS[args.action], argv, run_id=run_id)
    prediction = base / "prediction.jsonl"
    if args.action == "export":
        if prediction.exists():
            raise FileExistsError("prediction already exists")
        return call(SCRIPTS[args.action], ["--run-id", run_id, "--task", str(descriptor_path),
                                           "--target-repo", str(target), "--output", str(prediction)], run_id=run_id)
    if args.action == "evaluate":
        return call(SCRIPTS[args.action], ["--predictions", str(prediction), "--split", "full",
                                           "--data-version", DATASET_COMMIT,
                                           "--run-id", run_id, "--metadata-output", str(base / "eval-metadata.json")],
                    run_id=run_id, benchmark=True)
    raise AssertionError(args.action)


if __name__ == "__main__":
    raise SystemExit(main())
