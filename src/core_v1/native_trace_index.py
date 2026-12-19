"""Offline index of native Codex JSON-RPC evidence. Never infer semantic Handoffs."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from .storage import read_jsonl, write_json


def build_native_trace_index(run_dir: Path) -> dict[str, Any]:
    observer_dir = run_dir.parent.parent / "observer-runs" / run_dir.name
    raw_path = observer_dir / "raw-appserver-events.jsonl"
    if not raw_path.is_file():
        # Read-only compatibility for historical runs using the D21/D26 layout.
        raw_path = run_dir / "raw-appserver-events.jsonl"
    if not raw_path.is_file():
        raise FileNotFoundError(raw_path)
    status_path = observer_dir / "observational-execution-status.json"
    if not status_path.is_file():
        status_path = run_dir / "observational-execution-status.json"
    status = json.loads(status_path.read_text(encoding="utf-8")) if status_path.is_file() else {}
    rows = read_jsonl(raw_path)
    threads: dict[str, list[dict[str, Any]]] = {}
    unattributed: list[dict[str, Any]] = []
    missing_refs: list[int] = []
    # Match read-only history responses with their original client request.
    # This is transport correlation, not semantic Handoff inference.
    rpc_targets: dict[int, str] = {}
    for row in rows:
        payload = row.get("payload")
        if row.get("direction") != "client_to_server" or not isinstance(payload, dict):
            continue
        request_id = payload.get("id")
        params = payload.get("params")
        if type(request_id) is int and isinstance(params, dict):
            tid = params.get("threadId")
            if isinstance(tid, str) and tid:
                rpc_targets[request_id] = tid
    for n, row in enumerate(rows, 1):
        payload = row.get("payload")
        payload = payload if isinstance(payload, dict) else {}
        params = payload.get("params") if isinstance(payload.get("params"), dict) else {}
        result = payload.get("result") if isinstance(payload.get("result"), dict) else {}
        thread = params.get("thread")
        if not isinstance(thread, dict):
            thread = result.get("thread")
        thread = thread if isinstance(thread, dict) else {}
        turn = params.get("turn") if isinstance(params.get("turn"), dict) else {}
        item = params.get("item") if isinstance(params.get("item"), dict) else {}
        ref = row.get("evidence_ref")
        if not isinstance(ref, str) or not ref:
            missing_refs.append(n)
        request_id = payload.get("id")
        request_thread = rpc_targets.get(request_id) if type(request_id) is int else None
        entry = {
            "row": n,
            "rpc_id": request_id if type(request_id) is int else None,
            "evidence_ref": ref,
            "captured_at": row.get("captured_at"),
            "direction": row.get("direction"),
            "method": payload.get("method") or row.get("request_method"),
            "request_method": row.get("request_method"),
            "thread_id": params.get("threadId") or thread.get("id") or request_thread,
            "turn_id": params.get("turnId") or turn.get("id"),
            "item_id": item.get("id"),
            "item_type": item.get("type"),
            "native_tool": item.get("tool"),
            "sender_thread_id": item.get("senderThreadId"),
            "receiver_thread_ids": item.get("receiverThreadIds"),
        }
        tid = entry["thread_id"]
        if isinstance(tid, str) and tid:
            threads.setdefault(tid, []).append(entry)
        else:
            unattributed.append(entry)
    return {
        "kind": "POSTHOC_NATIVE_TRACE_INDEX",
        "meaning": "navigation only, not a reconstructed Handoff or conformance claim",
        "source": "raw-appserver-events.jsonl",
        "source_sha256": "sha256:" + hashlib.sha256(raw_path.read_bytes()).hexdigest(),
        "root_thread_id": status.get("root_thread_id"),
        "capture_status": status.get("capture_status", "UNKNOWN"),
        "raw_row_count": len(rows),
        "missing_evidence_ref_rows": missing_refs,
        "threads": threads,
        "unattributed_events": unattributed,
    }


def write_native_trace_index(run_dir: Path) -> Path:
    index = build_native_trace_index(run_dir)
    output = run_dir / "native-trace-index.json"
    write_json(output, index)
    return output
