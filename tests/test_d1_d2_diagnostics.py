"""Offline regression tests for the D1/D2 diagnostic driver."""
import importlib.util
import json
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "core_v1_d1_d2.py"
spec = importlib.util.spec_from_file_location("core_v1_d1_d2", SCRIPT)
driver = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(driver)


def row(payload, direction="server_to_client"):
    return {"direction": direction, "payload": payload}


def test_full_child_history_requires_nonempty_turns():
    base = [row({"method": "item/completed", "params": {"threadId": "root", "item": {"id": "s1", "type": "collabAgentToolCall", "tool": "spawnAgent", "receiverThreadIds": ["child"]}}}), row({"id": 2, "method": "thread/read", "params": {"threadId": "child", "includeTurns": True}}, "client_to_server")]
    reply = row({"id": 2, "result": {"thread": {"id": "child", "turns": [{"id": "turn-1", "items": [{"type": "agentMessage", "text": "Proposed specification"}]}]}}})
    status = {"root_thread_id": "root", "observed_children": [{"thread_id": "child", "agent_role": "decomposer"}]}
    assert driver.inspect_trace(base + [reply], status)["full_child_history_confirmed"] is True
    empty_reply = row({"id": 2, "result": {"thread": {"id": "child", "turns": []}}})
    assert driver.inspect_trace(base + [empty_reply], status)["full_child_history_confirmed"] is False


def test_metadata_only_never_counts_as_full_history():
    raw = [row({"method": "item/completed", "params": {"threadId": "root", "item": {"id": "s1", "type": "collabAgentToolCall", "tool": "spawnAgent", "receiverThreadIds": ["child"]}}}), row({"id": 2, "method": "thread/read", "params": {"threadId": "child", "includeTurns": False}}, "client_to_server"), row({"id": 2, "result": {"thread": {"id": "child"}}})]
    result = driver.inspect_trace(raw, {"root_thread_id": "root"})
    assert result["native_spawn_calls"] == 1
    assert result["full_child_history_confirmed"] is False


def test_paginated_history_counts_as_complete_only_with_turn_and_item_pages():
    raw = [
        row({"method": "item/completed", "params": {"threadId": "root", "item": {"type": "collabAgentToolCall", "tool": "spawnAgent", "receiverThreadIds": ["child"]}}}),
        row({"id": 5, "method": "thread/turns/list", "params": {"threadId": "child", "limit": 100}}, "client_to_server"),
        row({"id": 5, "result": {"data": [{"id": "turn-1"}], "nextCursor": None}}),
        row({"id": 6, "method": "thread/items/list", "params": {"threadId": "child", "turnId": "turn-1", "limit": 100}}, "client_to_server"),
        row({"id": 6, "result": {"data": [{"id": "item-1"}], "nextCursor": None}}),
    ]
    result = driver.inspect_trace(raw, {"root_thread_id": "root"})
    assert result["full_child_history_confirmed"] is True
    assert result["full_child_history_mode"] == "paginated"
    assert len(result["paginated_child_history"]) == 2


def test_paginated_metadata_or_missing_terminal_page_is_not_complete():
    raw = [
        row({"method": "item/completed", "params": {"threadId": "root", "item": {"type": "collabAgentToolCall", "tool": "spawnAgent", "receiverThreadIds": ["child"]}}}),
        row({"id": 5, "method": "thread/turns/list", "params": {"threadId": "child"}}, "client_to_server"),
        row({"id": 5, "result": {"data": [{"id": "turn-1"}], "nextCursor": "next"}}),
        row({"id": 6, "method": "thread/items/list", "params": {"threadId": "child", "turnId": "turn-1"}}, "client_to_server"),
        row({"id": 6, "result": {"data": [{"id": "item-1"}], "nextCursor": "next-items"}}),
    ]
    result = driver.inspect_trace(raw, {"root_thread_id": "root"})
    assert result["full_child_history_confirmed"] is False


def test_child_parent_thread_identity_is_independent_of_spawn_tool():
    raw = [row({"method": "thread/started", "params": {"thread": {"id": "child", "parentThreadId": "root"}}})]
    result = driver.inspect_trace(raw, {"root_thread_id": "root"})
    assert result["native_child_threads"] == ["child"]
    assert result["native_spawn_calls"] == 0


def test_no_spawn_plus_root_file_change_is_observed_not_fabricated():
    raw = [row({"method": "item/completed", "params": {"threadId": "root", "item": {"type": "fileChange", "status": "completed"}}})]
    result = driver.inspect_trace(raw, {"root_thread_id": "root"})
    assert result["native_child_threads"] == []
    assert result["root_file_change_events"] == 1


def test_original_task_is_extracted_from_exact_root_input(tmp_path):
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    raw = row({"id": 3, "method": "turn/start", "params": {"input": [{"type": "text", "text": "Header\nDevelopment request:\nRepair username parsing."}]}}, "client_to_server")
    (run_dir / "raw-appserver-events.jsonl").write_text(json.dumps(raw) + "\n", encoding="utf-8")
    assert driver.original_task_from_run(run_dir) == "Repair username parsing."
