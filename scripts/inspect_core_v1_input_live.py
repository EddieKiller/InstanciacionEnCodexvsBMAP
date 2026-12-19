"""Offline, metadata-only diagnosis of a captured live Artifact INPUT.

Use existing raw RPC evidence; does not start Codex or change the run.
From repository root:
    python scripts/inspect_core_v1_input_live.py --run-id SMOKE-INPUT-JOIN-04

No message text, sentinel value or artifact contents are printed.
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path
from typing import Any

from core_v1.input_observability import (
    completed_child_input_texts, observe_artifact_input,
)
from core_v1.models import ArtifactRecord
from core_v1.run import RunWorkspace
from core_v1.storage import read_jsonl, sha256_text


ROOT = Path(__file__).resolve().parents[1]


def inspect_existing_run(root: Path, run_id: str) -> dict[str, Any]:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", run_id):
        raise ValueError("run-id must contain only letters, digits, '-' and '_'")
    workspace = RunWorkspace(root, run_id)
    if not workspace.run_dir.is_dir():
        raise FileNotFoundError(f"Run directory not found: {workspace.run_dir}")

    events = read_jsonl(workspace.framework_events_path)
    raw = read_jsonl(workspace.raw_events_path)
    artifacts = read_jsonl(workspace.artifacts_path)
    presented = [
        row for row in events
        if row.get("event") in (
            "ROLE_ARTIFACT_INPUT_PRESENTED",
            "ROLE_ARTIFACT_INPUT_OBSERVED",
        )
        and row.get("role") == "architect"
        and row.get("artifact_type") == "Specification"
    ]
    if len(presented) != 1:
        raise ValueError(f"Expected one Architect Specification INPUT event; got {len(presented)}")
    input_event = presented[0]
    child_id = input_event.get("thread_id")
    turn_id = input_event.get("turn_id")
    if not isinstance(child_id, str) or not isinstance(turn_id, str):
        raise ValueError("Observed role input is missing child thread/turn attribution")

    revisions = [
        row for row in artifacts
        if row.get("artifact_id") == input_event.get("artifact_id")
        and row.get("revision") == input_event.get("revision")
        and row.get("artifact_type") == "Specification"
    ]
    if len(revisions) != 1:
        raise ValueError("Cannot identify exactly one published Specification revision")
    spec = revisions[0]
    spec_path = (root / spec["ref"]).resolve()
    if not spec_path.is_relative_to(root.resolve()) or not spec_path.is_file():
        raise ValueError("Published Specification path unavailable or outside repo")
    spec_text = spec_path.read_text(encoding="utf-8")

    # Match native JSON-RPC responses with requests in the same capture
    # session, not just an id that could collide between App Server sessions.
    reads = []
    for index, row in enumerate(raw):
        payload = row.get("payload")
        if row.get("direction") != "client_to_server" or not isinstance(payload, dict):
            continue
        if payload.get("method") != "thread/read":
            continue
        params = payload.get("params")
        if not isinstance(params, dict) or params.get("threadId") != child_id:
            continue
        if params.get("includeTurns") is not True:
            continue
        ref = row.get("evidence_ref")
        if not isinstance(ref, str) or ":" not in ref:
            continue
        prefix = ref.rsplit(":", 1)[0] + ":"
        for response in raw[index + 1:]:
            response_ref = response.get("evidence_ref")
            rp = response.get("payload")
            if (
                response.get("direction") == "server_to_client"
                and isinstance(response_ref, str)
                and response_ref.startswith(prefix)
                and isinstance(rp, dict)
                and rp.get("id") == payload.get("id")
                and ("result" in rp or "error" in rp)
            ):
                reads.append((rp, response_ref))
                break

    read, read_ref = reads[-1] if reads else (None, None)
    result = read.get("result") if isinstance(read, dict) else None
    texts = completed_child_input_texts(result, thread_id=child_id, turn_id=turn_id)
    # This does NOT rewrite the historical ROLE_ARTIFACT_INPUT_PRESENTED
    # record or substitute for the full independent Pilot C4 recheck.
    proof = observe_artifact_input(
        ArtifactRecord(**spec),
        framework_root=root,
        child_thread_id=child_id,
        child_turn_id=turn_id,
        child_input_texts=texts,
        child_input_evidence_ref=read_ref,
        runtime_events=[],
        target_repo=None,
    )
    normalize_eol = lambda value: value.replace("\r\n", "\n").replace("\r", "\n")
    # Diagnostic only. Line-trimmed equality MUST NOT be used as a
    # conformance proof (it discards differences from the published file).
    normalize_lines = lambda value: "\n".join(
        line.strip() for line in normalize_eol(value).strip().split("\n")
    )
    sentinel_line = next(
        (line for line in spec_text.splitlines() if line.startswith("Observability sentinel: ")),
        None,
    )
    body_line = next(
        (line for line in spec_text.splitlines() if line.startswith("Architect shall inspect")),
        None,
    )

    return {
        "RUN_ID": run_id,
        "ROLE_INPUT_EVENT": input_event.get("event"),
        "RECOMPUTED_NATIVE_PROOF_METHOD_OFFLINE": (
            proof.method if proof is not None else "NONE"
        ),
        "SPEC_FILE_PRESENT": True,
        "SPEC_DIGEST_MATCH": sha256_text(spec_text) == spec.get("digest"),
        "NATIVE_READ_REQUEST_RESPONSE_FOUND": read is not None,
        "NATIVE_READ_ERROR_PRESENT": isinstance(read, dict) and "error" in read,
        "CHILD_INPUT_TEXT_COUNT": len(texts),
        "CHILD_INPUT_LENGTHS": ",".join(str(len(t)) for t in texts),
        "EXACT_SPEC_SUBSTRING": any(spec_text in t for t in texts),
        "EOL_NORMALIZED_SPEC_SUBSTRING": any(
            normalize_eol(spec_text) in normalize_eol(t) for t in texts
        ),
        "LINE_TRIMMED_SPEC_SUBSTRING_DIAGNOSTIC_ONLY": any(
            normalize_lines(spec_text) in normalize_lines(t) for t in texts
        ),
        "SPEC_SENTINEL_PRESENT": (
            bool(sentinel_line) and any(sentinel_line in t for t in texts)
        ),
        "SPEC_HEADER_PRESENT": any("# Synthetic Specification" in t for t in texts),
        "SPEC_BODY_PRESENT": (
            bool(body_line) and any(body_line in t for t in texts)
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Inspect existing child INPUT metadata only")
    parser.add_argument("--run-id", required=True)
    args = parser.parse_args()
    report = inspect_existing_run(ROOT, args.run_id)
    for key, value in report.items():
        print(f"{key}={value}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
