"""Write a small, non-overwriting public index for a protected experimental run."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
from collections import Counter

ROOT = Path(__file__).resolve().parents[1]
SOURCES = {
    "run_manifest": ("observer", "run-manifest.json"),
    "artifact_records": ("run", "artifacts.jsonl"),
    "semantic_events": ("run", "framework-events.jsonl"),
    "thread_bindings": ("run", "thread-bindings.jsonl"),
    "raw_appserver_events": ("observer", "raw-appserver-events.jsonl"),
    "observer_status": ("observer", "observational-execution-status.json"),
    "human_decisions": ("observer", "human-decisions.jsonl"),
    "patch_index": ("observer", "evaluation-patch-index.jsonl"),
    "codex_home_provisioning": ("observer", "codex-home-provisioning.json"),
}
OBLIGATION_IDS = re.compile(r"\b(?:ST|CHI|CH|CA|CG|CC|CV)\d{2}\b")


def sha(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def source_record(path: Path, *, area: str, relative: str, required_when: str,
                  missing_reason: str) -> dict:
    record = {"area": area, "relative_path": relative, "required_when": required_when,
              "exists": path.is_file(), "sha256": None, "bytes": None,
              "integrity": "MISSING", "missing_reason": None}
    if path.is_symlink():
        record["integrity"] = "UNSAFE_REFERENCE"
    elif path.is_file():
        first = path.read_bytes()
        second = path.read_bytes()
        record.update({"sha256": "sha256:" + hashlib.sha256(first).hexdigest(),
                       "bytes": len(first), "integrity": "STABLE_READ" if first == second else "CHANGED_DURING_READ"})
    else:
        record["missing_reason"] = missing_reason
    return record


def classify(status: dict, evaluation: dict, files: dict, events: list[dict]) -> dict:
    terminal = status.get("terminal_status")
    capture = status.get("capture_status") or ""
    decisions = status.get("decisions") or []
    requested = Counter(str((item.get("gate") or {}).get("gate_id")) for item in events
                        if item.get("event") == "GATE_REQUESTED")
    decided = Counter(str(item.get("gate_id")) for item in decisions if isinstance(item, dict))
    undecided_request = any(count > decided[gate] for gate, count in requested.items())
    if (status.get("instrumental_error") or status.get("app_server_stop_error")
            or terminal in {"INSTRUMENTAL_EXCEPTION", "BLOCKED_GATE_REQUEST",
                            "BLOCKED_ARTIFACT_DIGEST_MISMATCH", "BLOCKED_ARTIFACT_REVISION_CONFLICT"}):
        execution = "INCOMPLETE_INSTRUMENTAL"
    elif any(item.get("outcome") == "REJECTED" for item in decisions if isinstance(item, dict)):
        execution = "HUMAN_REJECTED"
    elif (capture.startswith("PAUSED_AT_") and capture.endswith("_PENDING")) or undecided_request:
        execution = "GATE_PENDING"
    elif terminal == "RUN_COMPLETED_OBSERVED":
        patch_files = [item for key, item in files.items() if key.startswith("evaluation-patches/")]
        execution = "COMPLETE" if (capture == "EVALUATION_PATCH_CAPTURED" and patch_files
                                  and files["patch_index"]["exists"]) else "CAPTURE_INSUFFICIENT"
    else:
        execution = "INCOMPLETE_UNRESOLVED"
    capture_integrity = "INSUFFICIENT" if (
        any(item["integrity"] not in {"STABLE_READ", "MISSING"} for item in files.values())
        or any(item["required_when"] == "ALWAYS" and not item["exists"] for item in files.values())
    ) else "STABLE_SOURCES"
    if capture_integrity == "INSUFFICIENT" and execution == "COMPLETE":
        execution = "CAPTURE_INSUFFICIENT"
    outcome = evaluation.get("evaluation_status")
    if outcome in {"FUNCTIONAL_PASS", "FUNCTIONAL_FAIL"}:
        functional = "COMPLETED" if files["oracle_report"]["integrity"] == "STABLE_READ" else "INCOMPLETE_OR_ERROR"
    elif outcome:
        functional = "INCOMPLETE_OR_ERROR"
    elif execution in {"GATE_PENDING", "HUMAN_REJECTED"}:
        functional = "NOT_APPLICABLE"
    else:
        functional = "NOT_RUN"
    return {"execution": execution, "capture_integrity": capture_integrity,
            "functional_evaluation": functional,
            "reason": "Derived only from observer status and evaluator metadata; no Gate decision inferred"}


def d22_state(root: Path, path: Path | None) -> dict:
    if path is None:
        return {"status": "PENDING", "sha256": None,
                "reason": "No qualitative matrix supplied; no D22 judgment inferred"}
    text = path.resolve(strict=True).read_text(encoding="utf-8")
    normative = (root / "evaluation/obligations/obligaciones_conformidad_core_v1_v8.md").read_text(encoding="utf-8")
    expected = set(OBLIGATION_IDS.findall(normative))
    observed = set(re.findall(r"^\|[^|\n]*\b((?:ST|CHI|CH|CA|CG|CC|CV)\d{2})\b", text, re.M))
    missing = sorted(expected - observed)
    return {"status": "STRUCTURALLY_COMPLETE" if not missing else "INCOMPLETE",
            "sha256": sha(path), "expected_ids": len(expected), "missing_ids": missing,
            "reason": "Structural ID coverage only; human D22 judgments are not validated"}


def make_index(root: Path, label: str, run_id: str, *, matrix: Path | None = None) -> dict:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{5,99}", run_id):
        raise ValueError("invalid run-id")
    run = root / ".framework/runs" / run_id
    observer = root / ".framework/observer-runs" / run_id
    if not run.is_dir() and not observer.is_dir():
        raise FileNotFoundError("no protected evidence exists for this run")
    manifest_path = observer / "run-manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.is_file() else {}
    cases = json.loads((root / "evaluation/featurebench/cases.json").read_text(encoding="utf-8"))
    selected = [cases["pilot"], *cases["formal_cases"]]
    selected = next(item for item in selected if item["label"] == label)
    source_sha = manifest.get("source_base_sha", manifest.get("base_sha"))
    if manifest and (manifest.get("run_id") != run_id or manifest.get("instance_id") != selected["instance_id"]
            or manifest.get("repository") != selected["repository"] or source_sha != selected["base_sha"]
            or (manifest.get("prepared_base_sha") is not None
                and manifest.get("base_sha") != manifest["prepared_base_sha"])):
        raise ValueError("run manifest and selected case differ")
    files = {}
    for name, (area, relative) in SOURCES.items():
        path = (run if area == "run" else observer) / relative
        required = "ALWAYS" if name in {"run_manifest", "artifact_records", "semantic_events",
                                        "raw_appserver_events", "observer_status"} else "IF_OBSERVED"
        files[name] = source_record(path, area=area, relative=relative,
                                    required_when=required,
                                    missing_reason="Not produced in this observed path or capture is incomplete")
    report_relative = f"oracle/eval_outputs/{selected['instance_id']}/attempt-1/report.json"
    oracle_report = run / report_relative
    files["oracle_report"] = source_record(oracle_report, area="run", relative=report_relative,
                                             required_when="IF_EVALUATED",
                                             missing_reason="External oracle was not run or did not produce a report")
    patch_root = observer / "evaluation-patches"
    if patch_root.is_dir():
        for path in sorted(patch_root.rglob("*")):
            if path.is_file():
                if not path.resolve().is_relative_to(patch_root.resolve()):
                    raise ValueError("patch evidence escapes observer root")
                relative = path.relative_to(observer).as_posix()
                files[relative] = source_record(path, area="observer", relative=relative,
                                                required_when="IF_PATCH_CAPTURED", missing_reason="")
    index_path = observer / "evaluation-patch-index.jsonl"
    if index_path.is_file():
        for line in index_path.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            if not row.get("manifest_ref") or not row.get("manifest_sha256"):
                continue
            candidate = Path(row["manifest_ref"]).resolve()
            if not candidate.is_relative_to(patch_root.resolve()):
                raise ValueError("patch index references outside observer root")
            relative = candidate.relative_to(observer.resolve()).as_posix()
            record = files.get(relative)
            if record is None or record["sha256"] != row["manifest_sha256"]:
                if record is not None:
                    record["integrity"] = "DECLARED_MISMATCH"
                else:
                    files[relative] = source_record(candidate, area="observer", relative=relative,
                                                    required_when="IF_PATCH_CAPTURED",
                                                    missing_reason="Indexed patch manifest is missing")
                    files[relative]["integrity"] = "DECLARED_MISMATCH"
    inputs = root / "evaluation/featurebench/inputs" / run_id
    for filename in ("task.json", "task.md", "staging-isolation.json", "preparation.json",
                     "preparation.sha256", "derived.patch", "postprocess-manifest.json",
                     "prediction.jsonl", "eval-metadata.json"):
        path = inputs / filename
        files[filename] = source_record(path, area="protected_input", relative=filename,
                                        required_when="ALWAYS" if filename in {"task.json", "task.md", "staging-isolation.json"}
                                        or (manifest.get("prepared_base_sha") and filename in {"preparation.json", "preparation.sha256"})
                                        else "IF_EXPORTED",
                                        missing_reason="No corresponding staging, export or evaluation output")
    status_path = observer / "observational-execution-status.json"
    status = json.loads(status_path.read_text(encoding="utf-8")) if status_path.is_file() else {}
    evaluation_path = inputs / "eval-metadata.json"
    evaluation = json.loads(evaluation_path.read_text(encoding="utf-8")) if evaluation_path.is_file() else {}
    for name, declared in (("oracle_report", evaluation.get("report_sha256")),
                           ("prediction.jsonl", evaluation.get("prediction_sha256"))):
        if declared is not None and files[name]["sha256"] != declared:
            files[name]["integrity"] = "DECLARED_MISMATCH"
    events_path = run / "framework-events.jsonl"
    events = [json.loads(line) for line in events_path.read_text(encoding="utf-8").splitlines() if line.strip()] if events_path.is_file() else []
    return {"case": label, "run_id": run_id,
            "selected_instance_id": selected["instance_id"],
            "instance_id": manifest.get("instance_id"),
            "framework_head": manifest.get("framework_head"),
            "terminal_status": status.get("terminal_status"),
            "capture_status": status.get("capture_status"),
            "evaluation_status": evaluation.get("evaluation_status"),
            "completeness": classify(status, evaluation, files, events),
            "d22_audit": d22_state(root, matrix),
            "evidence": files,
            "note": "Digests point to protected local evidence. No raw content is copied to Git."}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True, choices=["P0", "E1", "E2", "E3"])
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--d22-matrix", type=Path)
    args = parser.parse_args()
    index = make_index(ROOT, args.case, args.run_id, matrix=args.d22_matrix)
    output = ROOT / "evaluation/runs" / args.case / args.run_id
    output.mkdir(parents=True, exist_ok=False)
    (output / "evidence-index.json").write_text(json.dumps(index, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
