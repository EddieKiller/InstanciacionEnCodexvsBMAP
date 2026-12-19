"""Observer-owned, reproducible Git snapshot for external functional evaluation.

This is deliberately outside the Core-V1 Artifact and Handoff registries.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from .resumption import GateReview
from .run import RunWorkspace
from .storage import read_jsonl


def digest(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


@dataclass(frozen=True)
class FinalReviewSet:
    """Observer grouping of real final Gate reviews, never a synthetic Gate."""

    reviews: tuple[GateReview, ...]

    def __post_init__(self) -> None:
        gate_ids = tuple(review.gate.get("gate_id") for review in self.reviews)
        if gate_ids not in {("S07/S08",), ("S07", "S08")}:
            raise ValueError(f"unsupported final Gate review set: {gate_ids}")
        if any(not review.lifecycle_id for review in self.reviews):
            raise ValueError("final Gate review lacks lifecycle identity")

    @property
    def mode(self) -> str:
        return "CANONICAL" if len(self.reviews) == 1 else "SPLIT_NONCANONICAL"

    @property
    def lifecycle_ids(self) -> list[str]:
        return [review.lifecycle_id for review in self.reviews]

    @property
    def gate_ids(self) -> list[str]:
        return [str(review.gate["gate_id"]) for review in self.reviews]


def _git(repo: Path, *args: str, env: dict[str, str] | None = None,
         input_bytes: bytes | None = None) -> bytes:
    result = subprocess.run(["git", *args], cwd=repo, env=env, input=input_bytes,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    if result.returncode:
        raise RuntimeError(f"git {args[0]} failed ({result.returncode}): "
                           + result.stderr.decode("utf-8", "replace").strip())
    return result.stdout


def _text(repo: Path, *args: str, env: dict[str, str] | None = None) -> str:
    return _git(repo, *args, env=env).decode("utf-8").strip()


def _test_path(path: str) -> bool:
    parts = path.replace("\\", "/").split("/")
    return "tests" in parts or any(part.startswith("test_") or part.endswith("_test.py") for part in parts)


def _generated_path(path: str) -> bool:
    parts = path.replace("\\", "/").split("/")
    return (bool({"__pycache__", ".pytest_cache"} & set(parts))
            or parts[-1].endswith((".pyc", ".pyo"))
            or parts[-1] == ".coverage")


def snapshot(repo: Path, base_sha: str, *, exclude_tests: bool = False,
             proven_test_paths: tuple[str, ...] = ()) -> dict[str, Any]:
    """Build a worktree patch with a private index, including untracked files."""
    repo = repo.resolve(strict=True)
    if _text(repo, "rev-parse", "HEAD") != base_sha:
        raise ValueError("candidate HEAD differs from base_sha")
    with tempfile.TemporaryDirectory(prefix="core-v1-evaluation-index-") as directory:
        index = str(Path(directory) / "index")
        env = {**os.environ, "GIT_INDEX_FILE": index}
        _git(repo, "read-tree", base_sha, env=env)
        _git(repo, "add", "-A", "--", ".", env=env)
        all_names = _git(repo, "diff", "--cached", "--name-only", "-z", base_sha, env=env)
        all_paths = [part.decode("utf-8") for part in all_names.split(b"\0") if part]
        generated_paths = [path for path in all_paths if _generated_path(path)]
        if generated_paths:
            _git(repo, "reset", base_sha, "--", *generated_paths, env=env)
        all_paths = [path for path in all_paths if path not in generated_paths]
        test_paths = [path for path in all_paths if _test_path(path) or path in proven_test_paths]
        if exclude_tests and test_paths:
            _git(repo, "reset", base_sha, "--", *test_paths, env=env)
        tree = _text(repo, "write-tree", env=env)
        patch = _git(repo, "diff", "--cached", "--binary", "--full-index", base_sha, env=env)
        names = _git(repo, "diff", "--cached", "--name-only", "-z", base_sha, env=env)
        paths = [part.decode("utf-8") for part in names.split(b"\0") if part]
        entries = _git(repo, "ls-files", "-s", "-z", env=env)
        files = {}
        for row in entries.split(b"\0"):
            if row:
                meta, path = row.split(b"\t", 1)
                mode, blob, _stage = meta.decode("ascii").split(" ")
                files[path.decode("utf-8")] = {"mode": mode, "blob": blob}
    if not patch:
        raise ValueError("candidate patch is empty")
    if _text(repo, "rev-parse", "HEAD") != base_sha:
        raise ValueError("candidate HEAD changed during capture")
    # A second independent snapshot detects a concurrent mutation during capture.
    return {"patch": patch, "tree": tree, "files": files, "changed_paths": paths,
            "generated_paths": generated_paths,
            "test_paths": test_paths}


def proven_verifier_tests(workspace: RunWorkspace, target: Path,
                          changed_paths: list[str]) -> dict[str, dict[str, str]]:
    """Require a published TestSuite, physical digest and native Verifier diff."""
    records = [row for row in read_jsonl(workspace.artifacts_path)
               if row.get("artifact_type") == "TestSuite"]
    if not records:
        return {}
    latest = max(row.get("revision", 0) for row in records)
    selected = [row for row in records if row.get("revision") == latest]
    if len(selected) != 1 or selected[0].get("logical_producer_role") != "verifier":
        return {}
    record = selected[0]
    from .resumption import HumanDecisionStore
    artifact, _ = HumanDecisionStore(workspace)._artifact_path(str(record.get("ref")))
    if digest(artifact.read_bytes()) != record.get("digest"):
        raise ValueError("published Verifier TestSuite digest mismatch")
    body = artifact.read_text(encoding="utf-8")
    paths = re.findall(r"(?m)^- Verifier-owned test file: `([^`]+)`$", body)
    digests = re.findall(r"(?m)^- Digest: `(sha256:[0-9a-f]{64})`$", body)
    if len(paths) != 1 or len(digests) != 1:
        return {}
    relative = Path(paths[0])
    if (relative.is_absolute() or ".." in relative.parts or paths[0] not in changed_paths):
        return {}
    file = (target / relative).resolve(strict=True)
    if not file.is_relative_to(target.resolve()) or digest(file.read_bytes()) != digests[0]:
        raise ValueError("Verifier test file differs from published TestSuite")
    header = f"diff --git a/{paths[0]} b/{paths[0]}"
    native = [row for row in read_jsonl(workspace.raw_events_path)
              if (row.get("payload") or {}).get("method") == "turn/diff/updated"
              and ((row.get("payload") or {}).get("params") or {}).get("threadId")
              == record.get("logical_producer_agent_id")
              and header in str(((row.get("payload") or {}).get("params") or {}).get("diff", ""))
              and "new file mode" in str(((row.get("payload") or {}).get("params") or {}).get("diff", ""))]
    if not native:
        return {}
    return {paths[0]: {"test_suite_artifact_id": record["artifact_id"],
                       "test_suite_revision": str(latest), "test_suite_digest": record["digest"],
                       "file_sha256": digests[0], "native_evidence_ref": native[0]["evidence_ref"]}}


def reproduce(repo: Path, base_sha: str, patch: bytes, expected_tree: str,
              expected_files: dict[str, dict[str, str]]) -> dict[str, Any]:
    """Apply on a disposable local clone; compare full tree, blob IDs and modes."""
    with tempfile.TemporaryDirectory(prefix="core-v1-evaluation-replay-") as directory:
        clone = Path(directory) / "clone"
        _git(repo, "clone", "--no-hardlinks", "--quiet", str(repo), str(clone))
        _git(clone, "checkout", "--quiet", "--detach", base_sha)
        _git(clone, "apply", "--binary", "--index", "-", input_bytes=patch)
        tree = _text(clone, "write-tree")
        entries = _git(clone, "ls-files", "-s", "-z")
        files = {}
        for row in entries.split(b"\0"):
            if row:
                meta, path = row.split(b"\t", 1)
                mode, blob, _stage = meta.decode("ascii").split(" ")
                files[path.decode("utf-8")] = {"mode": mode, "blob": blob}
        if tree != expected_tree or files != expected_files:
            raise ValueError("EvaluationPatch applies but reconstructs a different candidate")
        return {"base_sha": base_sha, "tree": tree, "files_verified": len(files),
                "patch_applied": True, "exact_candidate": True}


def _artifact_identity(item: dict[str, Any]) -> dict[str, Any]:
    ref = item["artifact_ref"]
    return {"artifact_id": ref["artifact_id"], "artifact_type": ref["artifact_type"],
            "revision": ref["revision"], "ref": item["ref"], "digest": item["digest"],
            "resolution_mode": item["resolution_mode"],
            "anomaly": item.get("anomaly"), "snapshot_path": item.get("snapshot_path")}


def _review_identity(review: GateReview) -> list[dict[str, Any]]:
    return [_artifact_identity(item) for item in review.artifacts]


def _reviewed_union(reviews: tuple[GateReview, ...]) -> list[dict[str, Any]]:
    unique: dict[tuple[str, int], dict[str, Any]] = {}
    for review in reviews:
        for item in _review_identity(review):
            key = (item["artifact_id"], item["revision"])
            if key in unique and unique[key] != item:
                raise ValueError(f"final Gates reviewed conflicting Artifact bytes: {key}")
            unique[key] = item
    return list(unique.values())


def _same_reviewed_artifacts(refs: Any, items: list[dict[str, Any]],
                             registry: list[dict[str, Any]], *,
                             allow_observed_conflict: bool = False) -> bool:
    """Compare enriched native refs without rewriting or blessing their schema."""
    if not isinstance(refs, list) or len(refs) != len(items):
        return False
    keys = {"artifact_id", "artifact_type", "revision"}
    optional = {"ref", "digest", "logical_producer_agent_id", "logical_producer_role"}
    seen: set[tuple[str, int]] = set()
    for ref, item in zip(refs, items):
        if not isinstance(ref, dict) or not keys <= ref.keys() or set(ref) - keys - optional:
            return False
        if (not isinstance(ref["artifact_id"], str) or not isinstance(ref["artifact_type"], str)
                or type(ref["revision"]) is not int or ref["revision"] < 1):
            return False
        identity = (ref["artifact_id"], ref["revision"])
        if identity in seen or any(ref[key] != item[key] for key in keys):
            return False
        seen.add(identity)
        records = [row for row in registry if (row.get("artifact_id"), row.get("revision")) == identity]
        if (not records or (len(records) != 1 and not (allow_observed_conflict and item.get("anomaly")))
                or any(row.get("artifact_type") != ref["artifact_type"]
                       or row.get("ref") != item["ref"] for row in records)):
            return False
        if "ref" in ref and ref["ref"] != item["ref"]:
            return False
        if ("digest" in ref and ref["digest"] != item["digest"]
                and not (allow_observed_conflict and item.get("anomaly")
                         and ref["digest"] in {row.get("digest") for row in records})):
            return False
        if any(ref[key] != records[0].get(key)
               for key in ("logical_producer_agent_id", "logical_producer_role") if key in ref):
            return False
    return True


def _find_final_item(items: list[dict[str, Any]], artifact_type: str) -> dict[str, Any]:
    rows = [item for item in items if item["artifact_type"] == artifact_type]
    if len(rows) != 1:
        raise ValueError(f"final Gate reviews require exactly one {artifact_type}")
    return rows[0]


def _split_closure_evidence(workspace: RunWorkspace, reviews: tuple[GateReview, ...]) -> list[dict[str, Any]]:
    """Check exact human and semantic closure for real S07 and S08 reviews."""
    events = read_jsonl(workspace.framework_events_path)
    decisions = read_jsonl(workspace.human_decisions_path)
    completion_positions = [i for i, row in enumerate(events) if row.get("event") == "RUN_COMPLETED"]
    if not completion_positions:
        raise ValueError("split final Gates lack RUN_COMPLETED")
    latest: dict[str, str] = {}
    for event in events:
        gate = event.get("gate")
        gate_id = gate.get("gate_id") if isinstance(gate, dict) else event.get("gate_id")
        if event.get("event") == "GATE_REQUESTED" and gate_id:
            latest[str(gate_id)] = "PENDING"
        elif event.get("event") == "GATE_DECIDED" and gate_id:
            latest[str(gate_id)] = str(gate.get("status") if isinstance(gate, dict) else event.get("status"))
        elif event.get("event") == "GATE_REVIEW_UPDATED" and gate_id:
            latest[str(gate_id)] = str(event.get("status", "PENDING"))
    if any(value == "PENDING" for value in latest.values()):
        raise ValueError("split final closure leaves a pending Gate")
    if latest.get("S07") != "APPROVED" or latest.get("S08") != "APPROVED":
        raise ValueError("split final Gates are not both approved")
    approved: list[dict[str, Any]] = []
    for review in reviews:
        gate_id = str(review.gate["gate_id"])
        matching = [row for row in decisions if row.get("gate_id") == gate_id
                    and row.get("gate_lifecycle_id") == review.lifecycle_id
                    and row.get("outcome") == "APPROVED"
                    and row.get("source_of_confirmation") == "interactive_terminal_explicit"]
        if len(matching) != 1:
            raise ValueError(f"split final Gate {gate_id} lacks a unique authentic approval")
        decision = matching[0]
        refs = [item["artifact_ref"] for item in review.artifacts]
        digests = [{"ref": item["ref"], "digest": item["digest"]} for item in review.artifacts]
        if (decision.get("reviewed_artifact_refs") != refs
                or decision.get("reviewed_artifact_digests") != digests):
            raise ValueError(f"split final Gate {gate_id} reviewed different Artifact bytes")
        requests = [i for i, event in enumerate(events) if event.get("event") == "GATE_REQUESTED"
                    and isinstance(event.get("gate"), dict)
                    and event["gate"].get("gate_id") == gate_id]
        approvals = [i for i, event in enumerate(events) if event.get("event") == "GATE_DECIDED"
                     and isinstance(event.get("gate"), dict)
                     and event["gate"].get("gate_id") == gate_id
                     and event["gate"].get("status") == "APPROVED"
                     and event["gate"].get("decided_by_human_actor_id") == decision["human_actor_id"]
                     and event["gate"].get("reviewed_artifact_refs") == refs]
        if len(requests) != 1 or len(approvals) != 1 or not requests[0] < approvals[0]:
            raise ValueError(f"split final Gate {gate_id} has inconsistent semantic lifecycle")
        review_refs = events[requests[0]]["gate"].get("reviewed_artifact_refs")
        for event in events[requests[0] + 1:approvals[0]]:
            if event.get("event") == "GATE_REVIEW_UPDATED" and event.get("gate_id") == gate_id:
                review_refs = event.get("reviewed_artifact_refs")
        if review_refs != review.gate["reviewed_artifact_refs"]:
            raise ValueError(f"split final Gate {gate_id} review set changed without matching decision")
        if not any(approvals[0] < end for end in completion_positions):
            raise ValueError(f"split final Gate {gate_id} was decided after RUN_COMPLETED")
        approved.append(decision)
    if decisions[-2:] != approved:
        raise ValueError("split final approvals are not the latest human decisions")
    from .resumption import HumanDecisionStore
    registry = read_jsonl(workspace.artifacts_path)
    store = HumanDecisionStore(workspace)
    for item in _reviewed_union(reviews):
        path, resolution_mode = store._artifact_path(item["ref"])
        records = [row for row in registry if row.get("artifact_id") == item["artifact_id"]
                   and row.get("revision") == item["revision"]]
        if (not path.is_relative_to(workspace.run_dir.resolve())
                or resolution_mode != item["resolution_mode"]
                or digest(path.read_bytes()) != item["digest"]
                or len(records) != 1
                or any(records[0].get(key) != item[key] for key in ("artifact_type", "ref", "digest"))):
            raise ValueError("split final Gate reviewed Artifact bytes changed")
    return approved


def _native_final_turn_completed(workspace: RunWorkspace) -> bool:
    if not workspace.status_path.is_file():
        return False
    status = json.loads(workspace.status_path.read_text(encoding="utf-8"))
    observations = status.get("observations") or []
    if (status.get("terminal_status") != "RUN_COMPLETED_OBSERVED"
            or status.get("process_state") != "STOPPED" or not observations
            or status.get("capture_status") != "EVALUATION_PATCH_CAPTURED"
            or status.get("evaluation_patch_capture_error")
            or not status.get("root_thread_id")):
        return False
    final_turn = observations[-1].get("turn_id")
    decisions = [row for row in read_jsonl(workspace.human_decisions_path)
                 if row.get("gate_id") in {"S07", "S08"} and row.get("outcome") == "APPROVED"]
    if len(decisions) != 2:
        return False
    decided_at = max(datetime.fromisoformat(row["timestamp"].replace("Z", "+00:00"))
                     for row in decisions)
    return any(
        row.get("direction") == "server_to_client"
        and (row.get("payload") or {}).get("method") == "turn/completed"
        and (row["payload"].get("params") or {}).get("threadId") == status["root_thread_id"]
        and ((row["payload"].get("params") or {}).get("turn") or {}).get("id") == final_turn
        and ((row["payload"].get("params") or {}).get("turn") or {}).get("status") == "completed"
        and isinstance(row.get("captured_at"), str)
        and datetime.fromisoformat(row["captured_at"].replace("Z", "+00:00")) > decided_at
        for row in read_jsonl(workspace.raw_events_path)
    )


def _completed_after_decision(workspace: RunWorkspace, lifecycle_id: str) -> bool:
    decisions = [row for row in read_jsonl(workspace.human_decisions_path)
                 if row.get("gate_id") == "S07/S08" and row.get("outcome") == "APPROVED"
                 and row.get("gate_lifecycle_id") == lifecycle_id]
    if len(decisions) != 1:
        return False
    decided_at = datetime.fromisoformat(decisions[0]["timestamp"].replace("Z", "+00:00"))
    return any(
        datetime.fromisoformat(row["timestamp"].replace("Z", "+00:00")) > decided_at
        for row in read_jsonl(workspace.framework_events_path)
        if row.get("event") == "RUN_COMPLETED" and isinstance(row.get("timestamp"), str)
    )


def capture(workspace: RunWorkspace, target: Path, review: GateReview | FinalReviewSet, *,
            after_completion: bool = False) -> Path:
    closure = review if isinstance(review, FinalReviewSet) else FinalReviewSet((review,))
    if closure.mode == "SPLIT_NONCANONICAL" and not after_completion:
        raise ValueError("split final Gate capture requires RUN_COMPLETED")
    reviewed_artifacts = _reviewed_union(closure.reviews)
    for required_type in ("ChangeSet", "ExecutionTrace", "SecurityReport"):
        _find_final_item(reviewed_artifacts, required_type)
    manifest = workspace.manifest()
    if Path(manifest["target_repo_path"]).resolve() != target.resolve():
        raise ValueError("target checkout differs from run manifest")
    if not manifest.get("task_sha256") or not manifest.get("framework_head"):
        raise ValueError("run manifest lacks task or framework identity")
    if _text(workspace.root, "rev-parse", "HEAD") != manifest["framework_head"]:
        raise ValueError("framework HEAD changed before capture")
    from .resumption import HumanDecisionStore
    if after_completion:
        if closure.mode == "CANONICAL":
            if not _completed_after_decision(workspace, closure.lifecycle_ids[0]):
                raise ValueError("final capture requires RUN_COMPLETED after an explicit final human decision")
        else:
            _split_closure_evidence(workspace, closure.reviews)
    else:
        current = HumanDecisionStore(workspace).pending_gate("S07/S08")
        if current != closure.reviews[0]:
            raise ValueError("final Gate review changed before capture")
    full = snapshot(target, manifest["base_sha"])
    proven_tests = proven_verifier_tests(workspace, target, full["changed_paths"])
    shot = snapshot(target, manifest["base_sha"], exclude_tests=after_completion,
                    proven_test_paths=tuple(proven_tests))
    replay = reproduce(target, manifest["base_sha"], shot["patch"], shot["tree"], shot["files"])
    # A fresh independent index detects changes after the first snapshot.
    again = snapshot(target, manifest["base_sha"])
    if (full["tree"], full["patch"]) != (again["tree"], again["patch"]):
        raise ValueError("candidate changed during capture")
    serial = hashlib.sha256(("|".join(closure.lifecycle_ids) + (":final" if after_completion else ""))
                            .encode("utf-8")).hexdigest()[:16]
    capture_dir = workspace.observer_dir / "evaluation-patches" / serial
    if capture_dir.exists():
        raise FileExistsError("EvaluationPatch capture already exists for this Gate review")
    capture_dir.mkdir(parents=True)
    patch_path = capture_dir / "evaluation.patch"
    patch_path.write_bytes(shot["patch"])
    index_path = workspace.observer_dir / "evaluation-patch-index.jsonl"
    # No claims about test authorship are made from names alone. Formal export
    # blocks when tests are present and provenance is not established.
    raw_rows = read_jsonl(workspace.raw_events_path)
    semantic_rows = read_jsonl(workspace.framework_events_path)
    gate_event = next((row for row in reversed(semantic_rows)
                       if row.get("event") in {"GATE_REQUESTED", "GATE_REVIEW_UPDATED"}
                       and (row.get("gate") or {}).get("gate_id", row.get("gate_id")) == "S07/S08"), None)
    split_decisions = (_split_closure_evidence(workspace, closure.reviews)
                       if closure.mode == "SPLIT_NONCANONICAL" else [])
    evidence = {
        "kind": "EvaluationPatch", "version": 1, "run_id": workspace.run_id,
        "capture_phase": "AFTER_RUN_COMPLETED" if after_completion else "GATE_REVIEW",
        "task_sha256": manifest["task_sha256"], "framework_head": manifest["framework_head"],
        "repository": manifest["repository"], "target_repo": str(target.resolve()),
        "base_sha": manifest["base_sha"],
        "closure_mode": closure.mode, "gate_ids": closure.gate_ids,
        "gate_lifecycle_ids": closure.lifecycle_ids,
        "gate_reviews": [{"gate_id": r.gate["gate_id"], "lifecycle_id": r.lifecycle_id,
                          "reviewed_artifact_refs": r.gate["reviewed_artifact_refs"],
                          "artifacts": list(r.artifacts)} for r in closure.reviews],
        "human_final_decisions": split_decisions,
        "gate_id": "S07/S08" if closure.mode == "CANONICAL" else None,
        "gate_lifecycle_id": closure.lifecycle_ids[0] if closure.mode == "CANONICAL" else None,
        "reviewed_artifacts": reviewed_artifacts,
        "change_set": _find_final_item(reviewed_artifacts, "ChangeSet"),
        "execution_trace": _find_final_item(reviewed_artifacts, "ExecutionTrace"),
        "security_report": _find_final_item(reviewed_artifacts, "SecurityReport"),
        "candidate_tree": shot["tree"], "candidate_files": shot["files"],
        "full_checkout_tree": full["tree"],
        "excluded_generated_paths": full["generated_paths"],
        "changed_paths": shot["changed_paths"], "test_paths": shot["test_paths"],
        "proven_verifier_tests": proven_tests,
        "provenance_status": ("TEST_PATHS_EXCLUDED" if after_completion
                              else "UNRESOLVED") if shot["test_paths"] else "NO_TEST_PATHS_CHANGED",
        "patch_sha256": digest(shot["patch"]), "replay": replay,
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "source": ("observer:run_pre_p0_appserver:run_completed" if after_completion
                   else "observer:run_pre_p0_appserver:final_gate_review"),
        "raw_ref": str(workspace.raw_events_path),
        "raw_tail_evidence_ref": raw_rows[-1].get("evidence_ref") if raw_rows else None,
        "semantic_ref": str(workspace.framework_events_path),
        "semantic_gate_event": gate_event,
    }
    manifest_path = capture_dir / "manifest.json"
    manifest_path.write_text(json.dumps(evidence, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
                             encoding="utf-8")
    if digest(patch_path.read_bytes()) != evidence["patch_sha256"]:
        raise RuntimeError("persisted EvaluationPatch digest mismatch")
    row = {"run_id": workspace.run_id,
           "closure_mode": closure.mode, "gate_lifecycle_ids": closure.lifecycle_ids,
           "gate_lifecycle_id": closure.lifecycle_ids[0] if closure.mode == "CANONICAL" else None,
           "capture_phase": evidence["capture_phase"],
           "manifest_ref": str(manifest_path), "manifest_sha256": digest(manifest_path.read_bytes())}
    with index_path.open("a", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(row, sort_keys=True) + "\n")
    return manifest_path


def validate(workspace: RunWorkspace, target: Path, *, task_sha256: str,
             instance_id: str | None = None, require_approval: bool = True,
             historical_framework_head: str | None = None) -> dict[str, Any]:
    """Validate protected capture, current candidate and authentic final review."""
    run = workspace.manifest()
    if (run.get("run_id") != workspace.run_id or run.get("task_sha256") != task_sha256
            or Path(run["target_repo_path"]).resolve() != target.resolve()):
        raise ValueError("run/task/target identity mismatch")
    if instance_id is not None and run.get("instance_id") != instance_id:
        raise ValueError("instance_id mismatch")
    rows = read_jsonl(workspace.observer_dir / "evaluation-patch-index.jsonl")
    if not rows:
        raise ValueError("EvaluationPatch capture is missing")
    events = read_jsonl(workspace.framework_events_path)
    decisions = read_jsonl(workspace.human_decisions_path)
    approvals = [d for d in decisions if d.get("gate_id") == "S07/S08"
                 and d.get("outcome") == "APPROVED"
                 and d.get("source_of_confirmation") in {
                     "interactive_terminal_explicit", "interactive_terminal_observational"}]
    split_rows = [r for r in rows if r.get("closure_mode") == "SPLIT_NONCANONICAL"
                  and r.get("capture_phase") == "AFTER_RUN_COMPLETED"]
    if len(split_rows) > 1 or (split_rows and approvals):
        raise ValueError("ambiguous final Gate closure modes or captures")
    split = bool(split_rows)
    if require_approval and not split and len(approvals) != 1:
        raise ValueError("exactly one authentic final approval is required")
    if require_approval and not split and decisions[-1] != approvals[0]:
        raise ValueError("final approval is not the latest human decision")
    approval = approvals[0] if approvals and not split else None
    selected = [r for r in rows if approval and r.get("gate_lifecycle_id") == approval.get("gate_lifecycle_id")]
    final = [r for r in selected if r.get("capture_phase") == "AFTER_RUN_COMPLETED"]
    if final:
        selected = final
    if split:
        selected = split_rows
    if require_approval and len(selected) != 1:
        raise ValueError("approved Gate has no unique EvaluationPatch capture")
    row = selected[0] if selected else rows[-1]
    path = Path(row["manifest_ref"]).resolve(strict=True)
    if not path.is_relative_to((workspace.observer_dir / "evaluation-patches").resolve()):
        raise ValueError("EvaluationPatch manifest escapes observer root")
    if digest(path.read_bytes()) != row["manifest_sha256"]:
        raise ValueError("EvaluationPatch manifest digest mismatch")
    data = json.loads(path.read_text(encoding="utf-8"))
    if row.get("capture_phase") and data.get("capture_phase") != row["capture_phase"]:
        raise ValueError("EvaluationPatch capture phase mismatch")
    if split:
        if (data.get("closure_mode") != "SPLIT_NONCANONICAL"
                or data.get("gate_ids") != ["S07", "S08"]
                or data.get("gate_lifecycle_ids") != row.get("gate_lifecycle_ids")
                or data.get("gate_id") is not None
                or data.get("gate_lifecycle_id") is not None):
            raise ValueError("split final Gate capture identity mismatch")
    patch = path.with_name("evaluation.patch").read_bytes()
    if (data.get("kind") != "EvaluationPatch" or data.get("run_id") != workspace.run_id
            or (not split and data.get("gate_lifecycle_id") != row["gate_lifecycle_id"])
            or data.get("task_sha256") != task_sha256 or data.get("base_sha") != run["base_sha"]
            or data.get("framework_head") != run["framework_head"]
            or data.get("repository") != run["repository"]
            or data.get("target_repo") != str(target.resolve())
            or digest(patch) != data.get("patch_sha256")):
        raise ValueError("EvaluationPatch identity or patch digest mismatch")
    if historical_framework_head is not None and historical_framework_head != run["framework_head"]:
        raise ValueError("historical framework identity differs from original run")
    if historical_framework_head is None and _text(workspace.root, "rev-parse", "HEAD") != run["framework_head"]:
        raise ValueError("framework HEAD changed after capture")
    if historical_framework_head is not None:
        _git(workspace.root, "cat-file", "-e", f"{historical_framework_head}^{{commit}}")
    registry = read_jsonl(workspace.artifacts_path)
    for item in data["reviewed_artifacts"]:
        from .resumption import HumanDecisionStore
        artifact, resolution_mode = HumanDecisionStore(workspace)._artifact_path(item["ref"])
        if not artifact.is_relative_to(workspace.run_dir.resolve()):
            raise ValueError("approved Artifact escapes run directory")
        if not item.get("anomaly") and digest(artifact.read_bytes()) != item["digest"]:
            raise ValueError("approved Artifact physical digest mismatch")
        if item.get("anomaly"):
            snapshot_path = Path(item["snapshot_path"]).resolve(strict=True)
            if not snapshot_path.is_relative_to((workspace.observer_dir / "gate-review-snapshots").resolve()) \
                    or digest(snapshot_path.read_bytes()) != item["digest"]:
                raise ValueError("observed Artifact snapshot digest mismatch")
        if resolution_mode != item["resolution_mode"]:
            raise ValueError("approved Artifact ref resolution changed")
        records = [r for r in registry
                   if r.get("artifact_id") == item["artifact_id"] and r.get("revision") == item["revision"]]
        if item.get("anomaly"):
            if ([r.get("digest") for r in records] != item["anomaly"]["published_digests"]
                    or any(r.get("ref") != item["ref"] for r in records)
                    or item["anomaly"]["observed_physical_digest"] != item["digest"]):
                raise ValueError("observed Artifact anomaly evidence changed")
        elif len(records) != 1 or any(records[0].get(key) != item[key] for key in
                                      ("artifact_type", "ref", "digest")):
            raise ValueError("approved Artifact registry identity mismatch")
    if approval:
        refs = data["reviewed_artifacts"]
        digests = [{"ref": item["ref"], "digest": item["digest"]} for item in data["reviewed_artifacts"]]
        observed = approval.get("source_of_confirmation") == "interactive_terminal_observational"
        if (not _same_reviewed_artifacts(approval.get("reviewed_artifact_refs"), refs, registry,
                                         allow_observed_conflict=observed)
                or approval.get("reviewed_artifact_digests") != digests):
            raise ValueError("human approval reviewed different Artifact revisions")
        anomalies = [item["anomaly"] for item in data["reviewed_artifacts"] if item.get("anomaly")]
        if observed != bool(anomalies) or approval.get("artifact_anomalies", []) != anomalies:
            raise ValueError("human decision does not match observed Artifact anomalies")
        request_positions = [i for i, e in enumerate(events) if e.get("event") == "GATE_REQUESTED"
                             and isinstance(e.get("gate"), dict) and e["gate"].get("gate_id") == "S07/S08"]
        if len(request_positions) != 1 or not _same_reviewed_artifacts(
                events[request_positions[0]]["gate"].get("reviewed_artifact_refs"), refs, registry,
                allow_observed_conflict=observed):
            raise ValueError("final Gate request reviewed different Artifact revisions")
        decision_positions = [i for i, e in enumerate(events) if e.get("event") == "GATE_DECIDED"
                              and isinstance(e.get("gate"), dict)
                              and e["gate"].get("gate_id") == "S07/S08"
                              and e["gate"].get("status") == "APPROVED"
                              and e["gate"].get("decided_by_human_actor_id") == approval["human_actor_id"]
                              and _same_reviewed_artifacts(e["gate"].get("reviewed_artifact_refs"),
                                                           refs, registry,
                                                           allow_observed_conflict=observed)]
        completion_positions = [i for i, event in enumerate(events)
                                if event.get("event") == "RUN_COMPLETED"]
        if observed:
            if (not request_positions or not completion_positions
                    or data.get("capture_phase") != "AFTER_RUN_COMPLETED"
                    or not _completed_after_decision(workspace, approval["gate_lifecycle_id"])):
                raise ValueError("observational decision lacks final run completion")
        elif (not request_positions or not decision_positions
              or not any(req < dec < end for req in request_positions for dec in decision_positions
                         for end in completion_positions)):
            raise ValueError("final Gate approval and RUN_COMPLETED sequence missing")
    if split:
        saved = data.get("gate_reviews")
        if not isinstance(saved, list) or len(saved) != 2:
            raise ValueError("split final Gate reviews are missing")
        reviews = tuple(GateReview(
            gate={"gate_id": item["gate_id"],
                  "reviewed_artifact_refs": item["reviewed_artifact_refs"]},
            artifacts=tuple(item["artifacts"]), lifecycle_id=item["lifecycle_id"])
            for item in saved)
        closure = FinalReviewSet(reviews)
        if (closure.lifecycle_ids != data["gate_lifecycle_ids"]
                or _reviewed_union(reviews) != data["reviewed_artifacts"]
                or _split_closure_evidence(workspace, reviews) != data.get("human_final_decisions")):
            raise ValueError("split final Gate evidence changed")
        if not _native_final_turn_completed(workspace):
            raise ValueError("split final closure lacks corroborated native terminal turn")
        status = json.loads(workspace.status_path.read_text(encoding="utf-8"))
        if status.get("evaluation_patch_capture_ref") != str(path):
            raise ValueError("split final closure status references another capture")
    full = snapshot(target, run["base_sha"])
    proven_tests = data.get("proven_verifier_tests", {})
    if proven_tests:
        actual_proof = proven_verifier_tests(workspace, target, full["changed_paths"])
        if actual_proof != proven_tests:
            raise ValueError("Verifier test provenance changed after capture")
    current = snapshot(target, run["base_sha"],
                       exclude_tests=data.get("capture_phase") == "AFTER_RUN_COMPLETED",
                       proven_test_paths=tuple(proven_tests))
    if (full["tree"] != data.get("full_checkout_tree", data["candidate_tree"])
            or current["tree"] != data["candidate_tree"] or current["patch"] != patch
            or current["test_paths"] != data["test_paths"]):
        raise ValueError("candidate changed after EvaluationPatch capture")
    reproduce(target, run["base_sha"], patch, data["candidate_tree"], data["candidate_files"])
    if data.get("test_paths") and data.get("provenance_status") != "TEST_PATHS_EXCLUDED":
        raise ValueError("test-file provenance unresolved; formal export blocked")
    return {**data, "patch_bytes": patch, "manifest_ref": str(path)}
