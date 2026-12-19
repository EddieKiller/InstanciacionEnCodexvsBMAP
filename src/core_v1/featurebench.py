from __future__ import annotations

import hashlib
import json
import subprocess
from importlib.metadata import version as distribution_version
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .storage import write_json


def installed_featurebench_version() -> str:
    """Report the installed CLI distribution version.

    FeatureBench 0.3.0's `fb` executable has no --version option.
    The package metadata is the stable source for the preflight and
    frozen experimental environment identity.
    """
    return "featurebench " + distribution_version("featurebench")


ALLOWED_TASK_FIELDS = {
    "label",
    "instance_id",
    "repository",
    "base_sha",
    "problem_statement",
    "dataset_version",
    "split",
}

FORBIDDEN_TASK_FIELDS = {
    "gold_patch",
    "patch",
    "test_patch",
    "FAIL_TO_PASS",
    "PASS_TO_PASS",
    "fail_to_pass",
    "pass_to_pass",
}


@dataclass(frozen=True)
class FeatureBenchTask:
    label: str
    instance_id: str
    repository: str
    base_sha: str
    problem_statement: str
    dataset_version: str = "V1.1"
    split: str = "full"

    def __post_init__(self) -> None:
        required = {
            "label": self.label,
            "instance_id": self.instance_id,
            "repository": self.repository,
            "base_sha": self.base_sha,
            "problem_statement": self.problem_statement,
            "dataset_version": self.dataset_version,
            "split": self.split,
        }
        missing = [name for name, value in required.items() if not value]
        if missing:
            raise ValueError(
                "FeatureBench task fields are required: "
                + ", ".join(missing)
            )

    def to_dict(self) -> dict[str, str]:
        return {
            "label": self.label,
            "instance_id": self.instance_id,
            "repository": self.repository,
            "base_sha": self.base_sha,
            "problem_statement": self.problem_statement,
            "dataset_version": self.dataset_version,
            "split": self.split,
        }


def sanitize_task_row(
    row: dict[str, Any],
    *,
    label: str,
    dataset_version: str = "V1.1",
    split: str = "full",
) -> FeatureBenchTask:
    if not isinstance(row, dict):
        raise ValueError("FeatureBench task row must be a JSON object")

    present_forbidden = sorted(FORBIDDEN_TASK_FIELDS.intersection(row))
    # The staging process may read an official benchmark row containing hidden
    # evaluator fields, but none of them are copied into the Core-V1 descriptor.
    # Their names are reported only to make the sanitization boundary explicit.
    _ = present_forbidden

    repository = row.get("repository") or row.get("repo")
    base_sha = row.get("base_sha") or row.get("base_commit")
    problem_statement = row.get("problem_statement")
    instance_id = row.get("instance_id")

    return FeatureBenchTask(
        label=label,
        instance_id=str(instance_id or ""),
        repository=str(repository or ""),
        base_sha=str(base_sha or ""),
        problem_statement=str(problem_statement or ""),
        dataset_version=dataset_version,
        split=split,
    )


def load_task_descriptor(path: str | Path) -> FeatureBenchTask:
    source = Path(path)
    value = json.loads(source.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("task descriptor must be a JSON object")

    unknown = set(value) - ALLOWED_TASK_FIELDS
    forbidden = unknown.intersection(FORBIDDEN_TASK_FIELDS)
    if forbidden:
        raise ValueError(
            "task descriptor exposes forbidden evaluator fields: "
            + ", ".join(sorted(forbidden))
        )
    if unknown:
        raise ValueError(
            "task descriptor contains non-allowlisted fields: "
            + ", ".join(sorted(unknown))
        )

    return FeatureBenchTask(
        label=str(value.get("label") or ""),
        instance_id=str(value.get("instance_id") or ""),
        repository=str(value.get("repository") or ""),
        base_sha=str(value.get("base_sha") or ""),
        problem_statement=str(value.get("problem_statement") or ""),
        dataset_version=str(value.get("dataset_version") or "V1.1"),
        split=str(value.get("split") or "full"),
    )


def write_task_descriptor(
    path: str | Path,
    task: FeatureBenchTask,
) -> None:
    write_json(Path(path), task.to_dict())


def build_prediction(
    *,
    instance_id: str,
    model_patch: str,
    model_name_or_path: str,
) -> dict[str, str]:
    if not instance_id:
        raise ValueError("instance_id is required")
    if not model_patch.strip():
        raise ValueError("model_patch must not be empty")
    if not model_name_or_path:
        raise ValueError("model_name_or_path is required")
    return {
        "instance_id": instance_id,
        "model_patch": model_patch,
        "model_name_or_path": model_name_or_path,
    }


def write_prediction_jsonl(
    path: str | Path,
    prediction: dict[str, str],
) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(prediction, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def command_output(command: list[str], *, cwd: Path | None = None) -> str:
    completed = subprocess.run(
        command,
        cwd=cwd,
        text=True,
        capture_output=True,
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(
            f"command failed ({completed.returncode}): {' '.join(command)}\n"
            f"{completed.stderr.strip()}"
        )
    return completed.stdout.strip()


def ensure_exact_base(
    target_repo: str | Path,
    *,
    expected_base_sha: str,
    require_clean: bool = True,
) -> None:
    repo = Path(target_repo)
    actual = command_output(["git", "rev-parse", "HEAD"], cwd=repo)
    if actual != expected_base_sha:
        raise ValueError(
            f"target repo HEAD mismatch: expected {expected_base_sha}, got {actual}"
        )
    if require_clean:
        status = command_output(["git", "status", "--porcelain"], cwd=repo)
        if status:
            raise ValueError(
                "target repo must be clean before Core-V1 starts"
            )


def read_featurebench_instance_result(
    report_path: str | Path, *, instance_id: str
) -> dict[str, Any]:
    """Validate the FeatureBench 0.3.0 completed per-instance report.

    The returned summary excludes hidden test identifiers. A completed
    functional failure is evidence; an evaluator error is not.
    """
    report = json.loads(Path(report_path).read_text(encoding="utf-8"))
    if not isinstance(report, dict):
        raise ValueError("FeatureBench report must be a JSON object")
    record = report.get(instance_id)
    if not isinstance(record, dict):
        raise ValueError("FeatureBench report does not identify the instance")
    if record.get("featurebench_eval_completed") is not True:
        raise ValueError("FeatureBench instance evaluation is not complete")
    if record.get("error"):
        raise ValueError("FeatureBench evaluator error is not a functional result")
    if record.get("n_attempt") != 1:
        raise ValueError("FeatureBench report must contain attempt 1")
    for key in ("resolved", "patch_successfully_applied"):
        if not isinstance(record.get(key), bool):
            raise ValueError(f"FeatureBench report missing boolean {key}")
    pass_rate = record.get("pass_rate")
    if type(pass_rate) not in (int, float) or not 0 <= pass_rate <= 1:
        raise ValueError("FeatureBench pass_rate is invalid")
    statuses = record.get("tests_status")
    if not isinstance(statuses, dict):
        raise ValueError("FeatureBench test statuses are missing")
    counts = {}
    for group in ("FAIL_TO_PASS", "PASS_TO_PASS"):
        tests = statuses.get(group)
        if not isinstance(tests, dict):
            raise ValueError(f"FeatureBench status {group} missing")
        successes, failures = tests.get("success"), tests.get("failure")
        if not isinstance(successes, list) or not isinstance(failures, list):
            raise ValueError(f"FeatureBench status {group} malformed")
        counts[group.lower()] = {
            "passed": len(successes),
            "failed": len(failures),
        }
    resolved = record["resolved"]
    return {
        "instance_id": instance_id,
        "completed": True,
        "status": "PASS" if resolved else "FAIL",
        "resolved": resolved,
        "patch_successfully_applied": record["patch_successfully_applied"],
        "pass_rate": float(pass_rate),
        "test_counts": counts,
    }


def oracle_result_is_valid(
    metadata: Any,
    *,
    run_dir: Path,
    instance_id: str,
    run_id: str,
    final_changeset: dict[str, Any] | None = None,
    prediction_path: Path | None = None,
) -> bool:
    """Check the oracle report and, when supplied, its full ChangeSet chain.

    The native report is retained outside Git. This confirms the local
    invocation's provenance, not a cryptographically signed oracle receipt.
    """
    if not isinstance(metadata, dict) or (
        metadata.get("run_id") != run_id
        or metadata.get("instance_id") != instance_id
        or metadata.get("returncode") != 0
        or metadata.get("result_valid") is not True
    ):
        return False
    report_ref, expected_hash = metadata.get("report_ref"), metadata.get("report_sha256")
    if not isinstance(report_ref, str) or not isinstance(expected_hash, str):
        return False
    base = run_dir.resolve()
    path = (base / report_ref).resolve()
    if not path.is_relative_to(base) or not path.is_file():
        return False
    if "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest() != expected_hash:
        return False
    try:
        observed = read_featurebench_instance_result(path, instance_id=instance_id)
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        return False
    if observed != metadata.get("functional_result"):
        return False
    expected_status = ("PATCH_APPLICATION_ERROR" if not observed["patch_successfully_applied"]
                       else "FUNCTIONAL_PASS" if observed["resolved"] else "FUNCTIONAL_FAIL")
    if metadata.get("evaluation_status") != expected_status:
        return False

    if (final_changeset is None) != (prediction_path is None):
        return False
    if final_changeset is None:
        # Compatible with callers inspecting a single report, but P0's C9
        # always supplies both values and applies the stronger checks below.
        return True

    if not isinstance(final_changeset, dict):
        return False
    final_identity = {
        "artifact_id": final_changeset.get("artifact_id"),
        "revision": final_changeset.get("revision"),
        "digest": final_changeset.get("digest"),
    }
    if metadata.get("change_set") != final_identity:
        return False
    if not isinstance(final_identity["digest"], str) or not final_identity["digest"].startswith("sha256:"):
        return False
    evaluation_patch = metadata.get("evaluation_patch")
    if (not isinstance(evaluation_patch, dict)
            or not isinstance(evaluation_patch.get("patch_sha256"), str)
            or not isinstance(evaluation_patch.get("candidate_tree"), str)
            or not isinstance(evaluation_patch.get("manifest_ref"), str)):
        return False
    patch_digest = evaluation_patch["patch_sha256"]

    prediction_ref = metadata.get("prediction_ref")
    if not isinstance(prediction_ref, str):
        return False
    staged = (base / prediction_ref).resolve()
    if not staged.is_relative_to(base) or not staged.is_file():
        return False
    try:
        original_bytes = prediction_path.read_bytes()
        staged_bytes = staged.read_bytes()
        expected_prediction_hash = "sha256:" + hashlib.sha256(original_bytes).hexdigest()
        if (
            original_bytes != staged_bytes
            or metadata.get("prediction_sha256") != expected_prediction_hash
        ):
            return False
        rows = [json.loads(line) for line in staged_bytes.decode("utf-8").splitlines() if line.strip()]
        if len(rows) != 1 or not isinstance(rows[0], dict):
            return False
        prediction = rows[0]
        patch = prediction.get("model_patch")
        if (
            prediction.get("instance_id") != instance_id
            or not isinstance(patch, str)
            or "sha256:" + hashlib.sha256(patch.encode("utf-8")).hexdigest()
            != patch_digest
        ):
            return False
        # The command record must identify the same staged prediction file
        # that remains available for independent reinspection.
        command = metadata.get("command")
        if not isinstance(command, list) or str(staged) not in command:
            return False
    except (OSError, UnicodeDecodeError, ValueError, TypeError, json.JSONDecodeError):
        return False
    return True


def final_changeset_approved(
    events: list[dict[str, Any]], *, final_change: dict[str, Any]
) -> bool:
    """Confirm the last human S07/S08 approval reviewed this exact revision."""
    approvals = [
        index for index, event in enumerate(events)
        if event.get("event") == "GATE_DECIDED"
        and event.get("gate_id") == "S07/S08"
        and event.get("status") == "APPROVED"
    ]
    if not approvals:
        return False
    approval_index = approvals[-1]
    review_sets = []
    for index, event in enumerate(events[:approval_index]):
        if event.get("event") == "GATE_REQUESTED":
            gate = event.get("gate")
            if isinstance(gate, dict) and gate.get("gate_id") == "S07/S08":
                review_sets.append((index, gate.get("reviewed_artifact_refs")))
        elif (
            event.get("event") == "GATE_REVIEW_UPDATED"
            and event.get("gate_id") == "S07/S08"
            and event.get("review_update_kind") == "ARTIFACT_REFRESH"
        ):
            review_sets.append((index, event.get("reviewed_artifact_refs")))
    if not review_sets:
        return False
    refs = review_sets[-1][1]
    if not isinstance(refs, list):
        return False
    identity = (final_change.get("artifact_id"), final_change.get("revision"))
    reviewed = any(
        isinstance(ref, dict)
        and (ref.get("artifact_id"), ref.get("revision")) == identity
        and ref.get("artifact_type") == "ChangeSet"
        for ref in refs
    )
    closed = any(
        index > approval_index and event.get("event") == "RUN_COMPLETED"
        for index, event in enumerate(events)
    )
    return reviewed and closed
