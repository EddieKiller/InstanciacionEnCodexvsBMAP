from __future__ import annotations

import json
import queue
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable
from uuid import uuid4

from .events import utc_now
from .storage import append_jsonl


@dataclass(frozen=True)
class ThreadReadResult:
    result: dict[str, Any]
    request_id: int
    request_evidence_ref: str | None
    response_evidence_ref: str | None


class ThreadReadError(RuntimeError):
    def __init__(
        self,
        message: str,
        *,
        request_id: int,
        request_evidence_ref: str | None,
        response_evidence_ref: str | None,
    ) -> None:
        super().__init__(message)
        self.request_id = request_id
        self.request_evidence_ref = request_evidence_ref
        self.response_evidence_ref = response_evidence_ref


@dataclass(frozen=True)
class HistoryPage:
    method: str
    result: dict[str, Any]
    request_id: int
    request_evidence_ref: str | None
    response_evidence_ref: str | None
    cursor: str | dict[str, Any] | None
    next_cursor: str | None


class HistoryPageError(RuntimeError):
    def __init__(
        self,
        message: str,
        *,
        method: str,
        request_id: int,
        request_evidence_ref: str | None,
        response_evidence_ref: str | None,
        cursor: str | dict[str, Any] | None,
    ) -> None:
        super().__init__(message)
        self.method = method
        self.request_id = request_id
        self.request_evidence_ref = request_evidence_ref
        self.response_evidence_ref = response_evidence_ref
        self.cursor = cursor


@dataclass(frozen=True)
class PaginatedHistory:
    thread_id: str
    turns: tuple[dict[str, Any], ...]
    items: tuple[dict[str, Any], ...]
    turn_pages: tuple[HistoryPage, ...]
    item_pages: tuple[HistoryPage, ...]
    complete: bool
    errors: tuple[str, ...] = ()


def _redact_reasoning(value: Any) -> Any:
    if isinstance(value, list):
        return [_redact_reasoning(item) for item in value]

    if not isinstance(value, dict):
        return value

    if value.get("type") == "reasoning":
        return {
            "type": "reasoning",
            "id": value.get("id"),
            "redacted": True,
        }

    method = value.get("method")
    if isinstance(method, str) and "reasoning" in method.lower():
        params = value.get("params")
        params = params if isinstance(params, dict) else {}
        return {
            "method": method,
            "params": {
                "threadId": params.get("threadId"),
                "turnId": params.get("turnId"),
                "itemId": params.get("itemId"),
                "redacted": True,
            },
            "emittedAtMs": value.get("emittedAtMs"),
        }

    return {
        key: _redact_reasoning(item)
        for key, item in value.items()
    }


class RawTraceCollector:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.counter = 0
        # Multiple App Server sessions append to the same run trace. A
        # collector-local ordinal alone would recycle raw:1, raw:2, etc.
        self.session_id = uuid4().hex
        self._lock = threading.Lock()

    def capture(
        self,
        payload: dict[str, Any],
        *,
        direction: str,
        request_method: str | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            self.counter += 1
            row = {
                "captured_at": utc_now(),
                "direction": direction,
                "evidence_ref": f"raw:{self.session_id}:{self.counter}",
                "payload": _redact_reasoning(payload),
            }
            if request_method is not None:
                row["request_method"] = request_method
            append_jsonl(self.path, row)
            return row


class AppServerClient:
    """NDJSON client for `codex app-server --listen stdio://`.

    JSON-RPC responses are separated from asynchronous notifications/server
    requests so waiting for one response never reorders the runtime event
    stream consumed by the harness.
    """

    def __init__(
        self,
        collector: RawTraceCollector,
        *,
        executable: str = "codex",
        strict_config: bool = True,
        cwd: str | Path | None = None,
        env: dict[str, str] | None = None,
        stderr_path: str | Path | None = None,
    ) -> None:
        self.collector = collector
        self.executable = executable
        self.strict_config = strict_config
        self.cwd = str(cwd) if cwd is not None else None
        self.env = dict(env) if env is not None else None
        self.stderr_path = (
            Path(stderr_path)
            if stderr_path is not None
            else None
        )
        self.process: subprocess.Popen[str] | None = None
        self.notifications: queue.Queue[dict[str, Any]] = queue.Queue()
        self.request_id = 0
        self.last_notification: dict[str, Any] | None = None
        self.notification_count = 0
        self._responses: dict[int, dict[str, Any]] = {}
        self._responses_condition = threading.Condition()
        self.reader_error: str | None = None
        self.reader_eof = False
        self.stop_requested = False
        self.reader_finished = threading.Event()
        self._reader_thread: threading.Thread | None = None
        self.request_methods: dict[int, str] = {}
        self.request_evidence_refs: dict[int, str] = {}
        self.response_evidence_refs: dict[int, str] = {}

    def start(self) -> None:
        if self.process:
            return

        args = [
            self.executable,
            "app-server",
            "--listen",
            "stdio://",
        ]

        if self.strict_config:
            args.append("--strict-config")

        self.process = subprocess.Popen(
            args,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=(
                subprocess.PIPE
                if self.stderr_path is not None
                else subprocess.DEVNULL
            ),
            text=True,
            encoding="utf-8",
            bufsize=1,
            cwd=self.cwd,
            env=self.env,
        )

        self._reader_thread = threading.Thread(
            target=self._reader,
            daemon=True,
        )
        self._reader_thread.start()

        if self.stderr_path is not None:
            threading.Thread(
                target=self._stderr_reader,
                daemon=True,
            ).start()

    def _reader(self) -> None:
        assert self.process and self.process.stdout
        try:
            for line in self.process.stdout:
                line = line.strip()

                if not line:
                    continue

                payload = json.loads(line)

                response_id = payload.get("id")
                request_method = (
                    self.request_methods.get(response_id)
                    if isinstance(response_id, int)
                    else None
                )
                captured = self.collector.capture(
                    payload,
                    direction="server_to_client",
                    request_method=request_method,
                )
                if isinstance(response_id, int) and request_method is not None:
                    self.response_evidence_refs[response_id] = captured["evidence_ref"]
                is_response = (
                    isinstance(response_id, int)
                    and (
                        "result" in payload
                        or "error" in payload
                    )
                )

                if is_response:
                    with self._responses_condition:
                        self._responses[response_id] = payload
                        self._responses_condition.notify_all()
                else:
                    self.last_notification = payload
                    self.notification_count += 1
                    self.notifications.put(payload)
        except Exception as exc:  # pragma: no cover - exercised by integration
            self.reader_error = f"{type(exc).__name__}: {exc}"
            self.notifications.put({"__reader_error__": self.reader_error})
            with self._responses_condition:
                self._responses_condition.notify_all()
        finally:
            if self.reader_error is None and not self.stop_requested:
                self.reader_eof = True
                self.reader_error = "JSON-RPC reader reached EOF"
                self.notifications.put({"__reader_error__": self.reader_error})
                with self._responses_condition:
                    self._responses_condition.notify_all()
            self.reader_finished.set()

    def _stderr_reader(self) -> None:
        assert self.process and self.process.stderr
        assert self.stderr_path is not None

        self.stderr_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        with self.stderr_path.open(
            "a",
            encoding="utf-8",
        ) as target:
            for line in self.process.stderr:
                target.write(line)
                target.flush()

    def send(self, payload: dict[str, Any]) -> None:
        if not self.process:
            self.start()

        assert self.process and self.process.stdin

        captured = self.collector.capture(
            payload,
            direction="client_to_server",
        )
        if isinstance(payload.get("id"), int):
            self.request_methods[payload["id"]] = payload.get("method", "")
            self.request_evidence_refs[payload["id"]] = captured["evidence_ref"]

        self.process.stdin.write(
            json.dumps(
                payload,
                separators=(",", ":"),
            )
            + "\n"
        )

        self.process.stdin.flush()

    def request(
        self,
        method: str,
        params: dict[str, Any] | None = None,
        *,
        timeout: float = 120.0,
    ) -> dict[str, Any]:
        self.request_id += 1
        rid = self.request_id

        self.send(
            {
                "id": rid,
                "method": method,
                "params": params or {},
            }
        )

        deadline = time.monotonic() + timeout

        with self._responses_condition:
            while rid not in self._responses:
                if self.reader_error is not None:
                    raise RuntimeError(
                        f"JSON-RPC reader failed: {self.reader_error}"
                    )
                remaining = deadline - time.monotonic()

                if remaining <= 0:
                    raise TimeoutError(
                        f"timeout waiting for App Server response id={rid}"
                    )

                self._responses_condition.wait(remaining)

        message = self._responses.pop(rid)

        if "error" in message:
            raise RuntimeError(message["error"])

        return message["result"]

    def read_thread(
        self,
        thread_id: str,
        *,
        include_turns: bool = False,
        timeout: float = 30.0,
    ) -> dict[str, Any]:
        """Observe native thread metadata without changing runtime state."""
        if not thread_id:
            raise ValueError("thread_id must not be blank")
        request_id = self.request_id + 1
        try:
            result = self.request(
                "thread/read",
                {"threadId": thread_id, "includeTurns": include_turns},
                timeout=timeout,
            )
        except Exception as exc:
            raise ThreadReadError(
                str(exc),
                request_id=request_id,
                request_evidence_ref=self.request_evidence_refs.get(request_id),
                response_evidence_ref=self.response_evidence_refs.get(request_id),
            ) from exc
        return ThreadReadResult(
            result=result,
            request_id=request_id,
            request_evidence_ref=self.request_evidence_refs.get(request_id),
            response_evidence_ref=self.response_evidence_refs.get(request_id),
        )

    def _history_page(
        self,
        method: str,
        params: dict[str, Any],
        *,
        cursor: str | dict[str, Any] | None,
        timeout: float,
    ) -> HistoryPage:
        request_id = self.request_id + 1
        try:
            result = self.request(method, params, timeout=timeout)
        except Exception as exc:
            raise HistoryPageError(
                str(exc),
                method=method,
                request_id=request_id,
                request_evidence_ref=self.request_evidence_refs.get(request_id),
                response_evidence_ref=self.response_evidence_refs.get(request_id),
                cursor=cursor,
            ) from exc
        if not isinstance(result, dict):
            raise HistoryPageError(
                f"{method} response must be an object",
                method=method,
                request_id=request_id,
                request_evidence_ref=self.request_evidence_refs.get(request_id),
                response_evidence_ref=self.response_evidence_refs.get(request_id),
                cursor=cursor,
            )
        next_cursor = result.get("nextCursor")
        if next_cursor is not None and not isinstance(next_cursor, str):
            raise HistoryPageError(
                f"{method} nextCursor must be a string or null",
                method=method,
                request_id=request_id,
                request_evidence_ref=self.request_evidence_refs.get(request_id),
                response_evidence_ref=self.response_evidence_refs.get(request_id),
                cursor=cursor,
            )
        return HistoryPage(
            method=method,
            result=result,
            request_id=request_id,
            request_evidence_ref=self.request_evidence_refs.get(request_id),
            response_evidence_ref=self.response_evidence_refs.get(request_id),
            cursor=cursor,
            next_cursor=next_cursor,
        )

    def list_thread_turns(
        self,
        thread_id: str,
        *,
        cursor: str | None = None,
        limit: int | None = None,
        sort_direction: str = "asc",
        timeout: float = 30.0,
    ) -> HistoryPage:
        if not thread_id:
            raise ValueError("thread_id must not be blank")
        if limit is not None and limit <= 0:
            raise ValueError("limit must be positive")
        params: dict[str, Any] = {
            "threadId": thread_id,
            "sortDirection": sort_direction,
        }
        if cursor is not None:
            params["cursor"] = cursor
        if limit is not None:
            params["limit"] = limit
        return self._history_page(
            "thread/turns/list", params, cursor=cursor, timeout=timeout,
        )

    def list_thread_items(
        self,
        thread_id: str,
        *,
        turn_id: str | None = None,
        cursor: str | dict[str, Any] | None = None,
        limit: int | None = None,
        sort_direction: str = "asc",
        timeout: float = 30.0,
    ) -> HistoryPage:
        if not thread_id:
            raise ValueError("thread_id must not be blank")
        if limit is not None and limit <= 0:
            raise ValueError("limit must be positive")
        params: dict[str, Any] = {
            "threadId": thread_id,
            "sortDirection": sort_direction,
        }
        if turn_id is not None:
            params["turnId"] = turn_id
        if cursor is not None:
            params["cursor"] = cursor
        if limit is not None:
            params["limit"] = limit
        return self._history_page(
            "thread/items/list", params, cursor=cursor, timeout=timeout,
        )

    def read_thread_history_paginated(
        self,
        thread_id: str,
        *,
        limit: int = 100,
        timeout: float = 30.0,
    ) -> PaginatedHistory:
        """Recover persisted turns/items without deprecated full hydration."""
        turns: list[dict[str, Any]] = []
        items: list[dict[str, Any]] = []
        turn_pages: list[HistoryPage] = []
        item_pages: list[HistoryPage] = []
        errors: list[str] = []
        seen_turn_ids: set[str] = set()
        seen_item_ids: set[str] = set()
        seen_cursors: set[str] = set()
        cursor: str | None = None
        complete = True
        while True:
            if cursor is not None:
                if cursor in seen_cursors:
                    errors.append("thread/turns/list returned a repeated cursor")
                    complete = False
                    break
                seen_cursors.add(cursor)
            try:
                page = self.list_thread_turns(
                    thread_id, cursor=cursor, limit=limit, timeout=timeout,
                )
            except HistoryPageError as exc:
                errors.append(f"{exc.method}: {exc}")
                complete = False
                break
            turn_pages.append(page)
            page_turns = page.result.get("data", [])
            if not isinstance(page_turns, list):
                errors.append("thread/turns/list data is not an array")
                complete = False
                break
            for turn in page_turns:
                if isinstance(turn, dict) and isinstance(turn.get("id"), str):
                    if turn["id"] not in seen_turn_ids:
                        seen_turn_ids.add(turn["id"])
                        turns.append(turn)
            cursor = page.next_cursor
            if cursor is None:
                break

        for turn in turns:
            turn_id = turn.get("id")
            cursor = None
            local_cursors: set[str] = set()
            while True:
                if cursor is not None:
                    if cursor in local_cursors:
                        errors.append(
                            f"thread/items/list returned a repeated cursor for turn {turn_id}"
                        )
                        complete = False
                        break
                    local_cursors.add(cursor)
                try:
                    page = self.list_thread_items(
                        thread_id,
                        turn_id=turn_id if isinstance(turn_id, str) else None,
                        cursor=cursor,
                        limit=limit,
                        timeout=timeout,
                    )
                except HistoryPageError as exc:
                    errors.append(f"{exc.method}: {exc}")
                    complete = False
                    break
                item_pages.append(page)
                page_items = page.result.get("data", [])
                if not isinstance(page_items, list):
                    errors.append("thread/items/list data is not an array")
                    complete = False
                    break
                for entry in page_items:
                    if not isinstance(entry, dict):
                        continue
                    item = entry.get("item") if isinstance(entry.get("item"), dict) else entry
                    item_id = item.get("id") if isinstance(item, dict) else None
                    key = item_id if isinstance(item_id, str) else json.dumps(entry, sort_keys=True)
                    if key not in seen_item_ids:
                        seen_item_ids.add(key)
                        items.append(entry)
                cursor = page.next_cursor
                if cursor is None:
                    break
        return PaginatedHistory(
            thread_id=thread_id,
            turns=tuple(turns),
            items=tuple(items),
            turn_pages=tuple(turn_pages),
            item_pages=tuple(item_pages),
            complete=complete and not errors,
            errors=tuple(errors),
        )

    def next_message(
        self,
        *,
        timeout: float = 120.0,
    ) -> dict[str, Any]:
        return self.notifications.get(timeout=timeout)

    def wait_for(
        self,
        predicate: Callable[[dict[str, Any]], bool],
        *,
        timeout: float = 120.0,
    ) -> dict[str, Any]:
        deadline = time.monotonic() + timeout

        while True:
            if self.reader_error is not None:
                raise RuntimeError(
                    f"JSON-RPC reader failed: {self.reader_error}"
                )
            remaining = deadline - time.monotonic()

            if remaining <= 0:
                raise TimeoutError(
                    "timeout waiting for App Server notification"
                )

            try:
                message = self.next_message(timeout=remaining)
            except queue.Empty as exc:
                last_method = (
                    self.last_notification.get("method")
                    if isinstance(self.last_notification, dict)
                    else None
                )
                raise TimeoutError(
                    "timeout waiting for App Server notification; "
                    f"notifications_observed={self.notification_count}, "
                    f"last_method={last_method!r}"
                ) from exc

            if "__reader_error__" in message:
                raise RuntimeError(
                    f"JSON-RPC reader failed: {message['__reader_error__']}"
                )

            if predicate(message):
                return message

    def initialize(self) -> dict[str, Any]:
        result = self.request(
            "initialize",
            {
                "clientInfo": {
                    "name": "agent_integration_framework_core_v1",
                    "title": "Agent Integration Framework Core-V1",
                    "version": "0.1.0",
                }
            },
        )

        self.send({"method": "initialized"})

        return result

    def stop(
        self,
        *,
        timeout: float = 10.0,
    ) -> int:
        if self.process is None:
            return 0

        if self.process.stdin is not None:
            self.stop_requested = True
            self.process.stdin.close()

        try:
            exit_code = self.process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            self.process.terminate()
            exit_code = self.process.wait(timeout=timeout)
        if self._reader_thread is not None:
            self._reader_thread.join(timeout=1.0)
        return exit_code
