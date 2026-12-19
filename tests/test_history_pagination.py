from __future__ import annotations

from typing import Any

import pytest

from core_v1.trace_collector import AppServerClient, HistoryPageError


def _client(responses: list[dict[str, Any] | Exception]) -> tuple[AppServerClient, list[tuple[str, dict[str, Any]]]]:
    client = AppServerClient.__new__(AppServerClient)
    client.request_id = 0
    client.request_evidence_refs = {}
    client.response_evidence_refs = {}
    calls: list[tuple[str, dict[str, Any]]] = []
    queue = list(responses)

    def request(method: str, params: dict[str, Any] | None = None, *, timeout: float = 30.0):
        client.request_id += 1
        rid = client.request_id
        client.request_evidence_refs[rid] = f"req:{rid}"
        calls.append((method, params or {}))
        response = queue.pop(0)
        if isinstance(response, Exception):
            raise response
        client.response_evidence_refs[rid] = f"resp:{rid}"
        return response

    client.request = request  # type: ignore[method-assign]
    return client, calls


def test_paginated_history_single_page_preserves_evidence() -> None:
    client, calls = _client([
        {"data": [{"id": "turn-1"}], "nextCursor": None},
        {"data": [{"id": "item-1", "type": "message"}], "nextCursor": None},
    ])
    history = client.read_thread_history_paginated("thread-1", limit=10)
    assert history.complete is True
    assert [turn["id"] for turn in history.turns] == ["turn-1"]
    assert [item["id"] for item in history.items] == ["item-1"]
    assert history.turn_pages[0].request_evidence_ref == "req:1"
    assert history.item_pages[0].response_evidence_ref == "resp:2"
    assert calls == [
        ("thread/turns/list", {"threadId": "thread-1", "sortDirection": "asc", "limit": 10}),
        ("thread/items/list", {"threadId": "thread-1", "sortDirection": "asc", "turnId": "turn-1", "limit": 10}),
    ]


def test_paginated_history_multiple_pages_and_cursors() -> None:
    client, calls = _client([
        {"data": [{"id": "turn-1"}], "nextCursor": "t-next"},
        {"data": [{"id": "turn-2"}], "nextCursor": None},
        {"data": [{"id": "item-1"}], "nextCursor": "i-next"},
        {"data": [{"id": "item-2"}], "nextCursor": None},
        {"data": [{"id": "item-3"}], "nextCursor": None},
    ])
    history = client.read_thread_history_paginated("thread-1")
    assert history.complete is True
    assert [x["id"] for x in history.turns] == ["turn-1", "turn-2"]
    assert [x["id"] for x in history.items] == ["item-1", "item-2", "item-3"]
    assert calls[1][1]["cursor"] == "t-next"
    assert calls[3][1]["cursor"] == "i-next"


def test_repeated_cursor_marks_history_partial() -> None:
    client, _ = _client([
        {"data": [{"id": "turn-1"}], "nextCursor": "same"},
        {"data": [{"id": "turn-2"}], "nextCursor": "same"},
    ])
    history = client.read_thread_history_paginated("thread-1")
    assert history.complete is False
    assert any("repeated cursor" in error for error in history.errors)


def test_duplicate_entries_are_deduplicated() -> None:
    client, _ = _client([
        {"data": [{"id": "turn-1"}, {"id": "turn-1"}], "nextCursor": None},
        {"data": [{"id": "item-1"}, {"id": "item-1"}], "nextCursor": None},
    ])
    history = client.read_thread_history_paginated("thread-1")
    assert len(history.turns) == 1
    assert len(history.items) == 1


def test_page_error_preserves_partial_result_and_does_not_fake_response_ref() -> None:
    client, _ = _client([TimeoutError("reader stopped")])
    history = client.read_thread_history_paginated("thread-1")
    assert history.complete is False
    assert history.turns == ()
    assert history.item_pages == ()
    assert "reader stopped" in history.errors[0]


def test_invalid_page_result_raises_typed_error() -> None:
    client, _ = _client([{"data": [], "nextCursor": 42}])
    with pytest.raises(HistoryPageError):
        client.list_thread_turns("thread-1")
