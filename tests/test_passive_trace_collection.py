"""Synthetic evidence: passive collection and native trace indexing."""
from __future__ import annotations

import json
from pathlib import Path

from core_v1.native_trace_index import build_native_trace_index, write_native_trace_index
from core_v1.observational_runner import ObservationalRunner
from core_v1.run import RunWorkspace
from core_v1.storage import append_jsonl


class FakeServer:
    def __init__(self):
        self.calls = []
        self.request_id = 0

    def start(self): pass
    def initialize(self): return {}
    def stop(self): return 0

    def request(self, method, params, *, timeout=30):
        self.calls.append((method, params))
        self.request_id += 1
        if method == "thread/start":
            return {"thread": {"id": "root", "sessionId": "session-1"}}
        if method == "turn/start":
            return {"turn": {"id": "root-turn"}}
        raise AssertionError(method)

    def wait_for(self, predicate, *, timeout):
        message = {"method": "turn/completed", "params": {
            "threadId": "root", "turn": {"id": "root-turn", "status": "completed"}
        }}
        assert predicate(message)
        return message

    def read_thread(self, thread_id, *, include_turns=False, timeout=30):
        self.calls.append(("thread/read", {"threadId": thread_id}))
        return {"thread": {"id": thread_id, "agentRole": "decomposer",
                           "parentThreadId": "root"}}


def make_workspace(tmp_path):
    ws = RunWorkspace(tmp_path, "TRACE-SYNTHETIC")
    ws.initialize({"run_id": ws.run_id, "repository": "test/repo", "base_sha": "f" * 40})
    return ws


def seed_child(ws, terminal):
    append_jsonl(ws.raw_events_path, {
        "evidence_ref": "raw:test:1", "captured_at": "2026-11-18T10:00:00Z",
        "direction": "server_to_client", "payload": {"method": "item/completed",
        "params": {"threadId": "root", "turnId": "root-turn",
        "item": {"id": "spawn-1", "type": "collabAgentToolCall",
                 "tool": "spawnAgent", "receiverThreadIds": ["child"]}}},
    })
    append_jsonl(ws.raw_events_path, {
        "evidence_ref": "raw:test:2", "captured_at": "2026-11-18T10:00:01Z",
        "direction": "server_to_client", "payload": {"method": "turn/started",
        "params": {"threadId": "child", "turn": {"id": "child-turn", "status": "inProgress"}}},
    })
    if terminal:
        append_jsonl(ws.raw_events_path, {
            "evidence_ref": "raw:test:3", "captured_at": "2026-11-18T10:00:02Z",
            "direction": "server_to_client", "payload": {"method": "turn/completed",
            "params": {"threadId": "child", "turn": {"id": "child-turn", "status": "completed"}}},
        })


def test_active_child_does_not_produce_capture_finalized(tmp_path: Path):
    ws = make_workspace(tmp_path)
    seed_child(ws, terminal=False)
    client = FakeServer()
    result = ObservationalRunner(workspace=ws, client=client,
        child_settle_seconds=0.01, child_poll_seconds=0.005
    ).execute(statement="Fix a synthetic bug", target_repo=tmp_path, timeout=1)
    assert result.technical_status == "TURN_COMPLETED"
    assert result.capture_status == "CAPTURE_INCOMPLETE"
    assert result.active_or_unresolved_children == ("child",)
    assert all(method != "wait_agent" for method, _ in client.calls)


def test_terminal_child_capture_is_final(tmp_path: Path):
    ws = make_workspace(tmp_path)
    seed_child(ws, terminal=True)
    result = ObservationalRunner(workspace=ws, client=FakeServer(),
        child_settle_seconds=0.01
    ).execute(statement="Fix a synthetic bug", target_repo=tmp_path, timeout=1)
    assert result.capture_status == "CAPTURE_FINALIZED"
    assert result.active_or_unresolved_children == ()


def test_posthoc_trace_index_preserves_original_refs(tmp_path: Path):
    ws = make_workspace(tmp_path)
    seed_child(ws, terminal=True)
    idx = build_native_trace_index(ws.run_dir)
    assert idx["kind"] == "POSTHOC_NATIVE_TRACE_INDEX"
    assert idx["raw_row_count"] == 3
    assert idx["threads"]["child"][0]["evidence_ref"] == "raw:test:2"
    assert idx["threads"]["root"][0]["native_tool"] == "spawnAgent"
    assert "handoffs" not in idx
    out = write_native_trace_index(ws.run_dir)
    assert json.loads(out.read_text(encoding="utf-8"))["source_sha256"] == idx["source_sha256"]

def test_posthoc_index_maps_history_rpc_response_to_requested_thread(tmp_path: Path):
    ws = make_workspace(tmp_path)
    append_jsonl(ws.raw_events_path, {
        "direction": "client_to_server", "evidence_ref": "raw:rpc:1",
        "payload": {"id": 23, "method": "thread/turns/list",
                    "params": {"threadId": "thr-child-23"}},
    })
    append_jsonl(ws.raw_events_path, {
        "direction": "server_to_client", "evidence_ref": "raw:rpc:2",
        "request_method": "thread/turns/list",
        "payload": {"id": 23, "result": {"data": [{"id": "turn-1"}]}},
    })
    idx = build_native_trace_index(ws.run_dir)
    assert [r["evidence_ref"] for r in idx["threads"]["thr-child-23"]] == [
        "raw:rpc:1", "raw:rpc:2",
    ]
    assert idx["threads"]["thr-child-23"][-1]["rpc_id"] == 23
