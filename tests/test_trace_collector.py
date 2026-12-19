import threading
import time
from types import SimpleNamespace

import pytest

from core_v1.storage import read_jsonl
from core_v1.trace_collector import RawTraceCollector


def test_raw_trace_redacts_reasoning_items_recursively(tmp_path):
    path = tmp_path / "raw.jsonl"
    collector = RawTraceCollector(path)

    collector.capture(
        {
            "method": "turn/completed",
            "params": {
                "turn": {
                    "items": [
                        {
                            "type": "reasoning",
                            "id": "R1",
                            "summary": "private reasoning",
                            "content": "must not persist",
                        },
                        {
                            "type": "agentMessage",
                            "id": "M1",
                            "text": "public result",
                        },
                    ]
                }
            },
        },
        direction="server_to_client",
    )

    payload = read_jsonl(path)[0]["payload"]
    items = payload["params"]["turn"]["items"]

    assert items[0] == {
        "type": "reasoning",
        "id": "R1",
        "redacted": True,
    }
    assert items[1]["text"] == "public result"


def test_raw_trace_redacts_reasoning_notifications(tmp_path):
    path = tmp_path / "raw.jsonl"
    collector = RawTraceCollector(path)

    collector.capture(
        {
            "method": "item/reasoning/delta",
            "params": {
                "threadId": "T1",
                "turnId": "U1",
                "itemId": "R1",
                "delta": "private reasoning",
            },
            "emittedAtMs": 123,
        },
        direction="server_to_client",
    )

    payload = read_jsonl(path)[0]["payload"]

    assert payload["params"] == {
        "threadId": "T1",
        "turnId": "U1",
        "itemId": "R1",
        "redacted": True,
    }
    assert "delta" not in payload["params"]


def test_wait_for_reports_last_notification_on_timeout(tmp_path):
    collector = RawTraceCollector(tmp_path / "raw.jsonl")
    from core_v1.trace_collector import AppServerClient

    client = AppServerClient(
        collector,
        executable="unused",
        cwd=tmp_path,
    )
    client.last_notification = {
        "method": "turn/started",
    }
    client.notification_count = 7

    with pytest.raises(
        TimeoutError,
        match="notifications_observed=7",
    ):
        client.wait_for(
            lambda _: False,
            timeout=0.01,
        )


def test_raw_evidence_refs_remain_unique_across_collector_restarts(tmp_path):
    path = tmp_path / "raw.jsonl"
    first = RawTraceCollector(path)
    first.capture({"method": "turn/started"}, direction="server_to_client")
    second = RawTraceCollector(path)
    second.capture({"method": "turn/completed"}, direction="server_to_client")
    second.capture({"method": "item/completed"}, direction="server_to_client")

    refs = [event["evidence_ref"] for event in read_jsonl(path)]
    assert len(refs) == 3
    assert len(set(refs)) == 3
    assert all(ref.startswith("raw:") for ref in refs)


def test_read_thread_uses_metadata_only_request(tmp_path):
    from core_v1.trace_collector import AppServerClient

    client = AppServerClient(RawTraceCollector(tmp_path / "raw.jsonl"))
    calls = []

    def request(method, params, *, timeout):
        calls.append((method, params, timeout))
        return {"thread": {"id": "T-child", "agentRole": "decomposer"}}

    client.request = request
    result = client.read_thread("T-child", timeout=3)

    assert result.result["thread"]["agentRole"] == "decomposer"
    assert result.request_id == 1
    assert calls == [("thread/read", {"threadId": "T-child", "includeTurns": False}, 3)]


def test_reader_error_interrupts_wait_for_without_full_timeout(tmp_path):
    from core_v1.trace_collector import AppServerClient

    client = AppServerClient(RawTraceCollector(tmp_path / "raw.jsonl"))
    def fail_reader():
        time.sleep(0.02)
        client.reader_error = "invalid JSON"
        client.notifications.put({"__reader_error__": client.reader_error})

    threading.Thread(target=fail_reader, daemon=True).start()

    with pytest.raises(RuntimeError, match="JSON-RPC reader failed"):
        client.wait_for(lambda _: False, timeout=30)


def test_reader_json_decode_error_interrupts_blocked_wait_for(tmp_path):
    from core_v1.trace_collector import AppServerClient

    class BrokenStdout:
        def __iter__(self):
            yield "{not-json}"

    client = AppServerClient(RawTraceCollector(tmp_path / "raw.jsonl"))
    client.process = SimpleNamespace(stdout=BrokenStdout())
    reader = threading.Thread(target=client._reader, daemon=True)
    reader.start()
    started = time.monotonic()
    with pytest.raises(RuntimeError, match="JSONDecodeError"):
        client.wait_for(lambda _: False, timeout=30)
    assert time.monotonic() - started < 2
    reader.join(timeout=1)


def test_thread_read_error_has_operation_specific_refs(tmp_path):
    from core_v1.trace_collector import AppServerClient, ThreadReadError

    client = AppServerClient(RawTraceCollector(tmp_path / "raw.jsonl"))

    def request(method, params, *, timeout):
        client.request_id += 1
        client.request_evidence_refs[client.request_id] = "raw:req-1"
        raise TimeoutError("no response")

    client.request = request
    with pytest.raises(ThreadReadError) as caught:
        client.read_thread("T-child", timeout=0.01)

    assert caught.value.request_id == 1
    assert caught.value.request_evidence_ref == "raw:req-1"
    assert caught.value.response_evidence_ref is None
