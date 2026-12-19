"""Phase 1: minimal, non-prescriptive Codex App Server execution.

This module deliberately does NOT import CoreV1Runtime.dispatch_specialist,
HandoffRecorder, GateRecorder, or ConformanceAnalyzer. The root Orchestrator
chooses its own Codex-native delegations; semantic deviations are not blocked
or repaired by this Python transport boundary.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import time
from pathlib import Path
from typing import Any

from .events import utc_now
from .run import RunWorkspace
from .storage import read_jsonl, sha256_bytes, write_json
from .trace_collector import AppServerClient, ThreadReadError, ThreadReadResult


@dataclass(frozen=True)
class ObservationalRunResult:
    run_id: str
    root_thread_id: str | None
    root_turn_id: str | None
    turn_status: str | None
    technical_status: str
    app_server_exit_code: int | None
    error: str | None
    started_at: str
    finished_at: str
    root_turn_status: str | None = None
    capture_status: str = "NOT_STARTED"
    observed_children: tuple[dict[str, Any], ...] = ()
    metadata_recovery_errors: tuple[dict[str, str | None], ...] = ()
    active_or_unresolved_children: tuple[str, ...] = ()
    reader_error: str | None = None
    root_history_recovery: str = "NOT_ATTEMPTED"
    root_history_page_evidence_refs: tuple[str, ...] = ()
    root_history_error: str | None = None


def initial_request(*, statement: str, target_repo: Path, repository: str, base_sha: str) -> str:
    """Stable objective, not a Python-authored stage/role schedule."""
    if not statement.strip():
        raise ValueError("problem statement must not be blank")
    # Only the business request and immutable target identity. Role
    # selection, publication and Gate behavior derive from native global
    # AGENTS.md, never from a Python-authored smoke script.
    return (
        f"Target checkout: {target_repo}\n"
        f"Repository: {repository}\n"
        f"Frozen base SHA: {base_sha}\n\n"
        "Development request:\n" + statement.strip()
    )


def read_external_task(task_file: Path) -> tuple[str, str]:
    """Read the immutable functional intent without adding framework instructions."""
    path = task_file.resolve(strict=True)
    content = path.read_bytes().decode("utf-8")
    if not content.strip():
        raise ValueError("task file must not be empty")
    return content, sha256_bytes(path.read_bytes())


def external_task_request(*, task: str, target_repo: Path, repository: str, base_sha: str) -> str:
    """Compose only a deterministic transport envelope plus the original task."""
    if not task.strip():
        raise ValueError("task must not be blank")
    return (
        f"Target checkout: {target_repo}\n"
        f"Repository: {repository}\n"
        f"Frozen base SHA: {base_sha}\n\n"
        "External development task (preserve this functional intent exactly):\n"
        + task
    )


class ObservationalRunner:
    """Launch one persistent root and observe one native root turn.

    A root turn may make zero, one, or many native specialist calls; the
    runner does not count, mandate, filter, or reconstruct them. This is a
    Phase-1 execution primitive, NOT an end-to-end conformance claim.
    """

    def __init__(
        self,
        *,
        workspace: RunWorkspace,
        client: AppServerClient,
        child_settle_seconds: float = 0.0,
        child_poll_seconds: float = 0.5,
        recover_root_history: bool = False,
    ) -> None:
        if child_settle_seconds < 0 or child_poll_seconds <= 0:
            raise ValueError("invalid passive collection intervals")
        self.workspace = workspace
        self.client = client
        self.child_settle_seconds = child_settle_seconds
        self.child_poll_seconds = child_poll_seconds
        self.recover_root_history = recover_root_history

    def _observe_child_terminal_notifications(self) -> None:
        """Wait only for native notifications, never call Codex wait_agent."""
        if self.child_settle_seconds == 0:
            return
        deadline = time.monotonic() + self.child_settle_seconds
        while True:
            children = self._child_thread_ids()
            if not children or all(
                self._child_lifecycle(child)["lifecycle_status"]
                in {"completed", "failed", "interrupted"}
                for child in children
            ):
                return
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return
            time.sleep(min(remaining, self.child_poll_seconds))

    def _response_evidence_ref(self, request_id: int) -> str | None:
        for row in reversed(read_jsonl(self.workspace.raw_events_path)):
            payload = row.get("payload")
            if (
                row.get("direction") == "server_to_client"
                and isinstance(payload, dict)
                and payload.get("id") == request_id
                and ("result" in payload or "error" in payload)
            ):
                value = row.get("evidence_ref")
                return value if isinstance(value, str) else None
        return None

    @staticmethod
    def _is_root_turn_completed(
        message: dict[str, Any],
        *,
        root_thread_id: str,
        root_turn_id: str,
    ) -> bool:
        params = message.get("params")
        params = params if isinstance(params, dict) else {}
        turn = params.get("turn")
        return (
            message.get("method") == "turn/completed"
            and params.get("threadId") == root_thread_id
            and isinstance(turn, dict)
            and turn.get("id") == root_turn_id
        )

    def execute(
        self,
        *,
        statement: str,
        target_repo: Path,
        timeout: float = 1200.0,
    ) -> ObservationalRunResult:
        if timeout <= 0:
            raise ValueError("timeout must be positive")
        if not self.workspace.manifest_path.exists():
            raise ValueError("initialize RunWorkspace before executing")
        manifest = self.workspace.manifest()
        prompt = initial_request(
            statement=statement,
            target_repo=target_repo.resolve(),
            repository=manifest["repository"],
            base_sha=manifest["base_sha"],
        )
        started_at = utc_now()
        root_thread_id: str | None = None
        root_turn_id: str | None = None
        turn_status: str | None = None
        technical_status = "INTERRUPTED"
        error: str | None = None
        app_server_exit_code: int | None = None
        root_turn_status: str | None = None
        capture_status = "NOT_STARTED"
        observed_children: list[dict[str, Any]] = []
        metadata_errors: list[dict[str, str | None]] = []
        unresolved_children: list[str] = []
        root_history_recovery = "NOT_ATTEMPTED"
        root_history_page_evidence_refs: tuple[str, ...] = ()
        root_history_error: str | None = None
        incomplete_history = False

        try:
            self.client.start()
            self.client.initialize()

            # D23: the isolated CODEX_HOME supplies global Core-V1 instructions;
            # both RPC calls use the same target cwd (no directory switch).
            root = self.client.request(
                "thread/start",
                {"cwd": str(target_repo.resolve()), "ephemeral": False},
                timeout=min(timeout, 120.0),
            )
            request_id = self.client.request_id
            thread = root["thread"]
            root_thread_id = thread["id"]
            if not isinstance(root_thread_id, str) or not root_thread_id:
                raise ValueError("thread/start returned no root thread id")

            self.workspace.bindings.bind(
                thread_id=root_thread_id,
                session_id=thread.get("sessionId"),
                agent_id=f"A:{self.workspace.run_id}:OR",
                role_profile_id="orchestrator",
                parent_thread_id=None,
                spawn_call_id=None,
                evidence_ref=self._response_evidence_ref(request_id),
            )

            turn_result = self.client.request(
                "turn/start",
                {
                    "threadId": root_thread_id,
                    "cwd": str(target_repo.resolve()),
                    "input": [{"type": "text", "text": prompt}],
                },
                timeout=min(timeout, 120.0),
            )
            root_turn_id = turn_result["turn"]["id"]
            if not isinstance(root_turn_id, str) or not root_turn_id:
                raise ValueError("turn/start returned no turn id")

            notification = self.client.wait_for(
                lambda message: self._is_root_turn_completed(
                    message,
                    root_thread_id=root_thread_id,
                    root_turn_id=root_turn_id,
                ),
                timeout=timeout,
            )
            turn = notification["params"]["turn"]
            turn_status = turn.get("status")
            root_turn_status = turn_status if isinstance(turn_status, str) else None
            technical_status = (
                "TURN_COMPLETED" if turn_status == "completed"
                else "TURN_NOT_COMPLETED"
            )
            if turn_status == "completed":
                capture_status = "ROOT_TURN_COMPLETED"
                # Bounded observational grace period; no model-tool calls.
                self._observe_child_terminal_notifications()
                if self.recover_root_history:
                    if not hasattr(self.client, "read_thread_history_paginated"):
                        root_history_recovery = "UNSUPPORTED"
                        root_history_error = "client lacks paginated history retrieval"
                        incomplete_history = True
                    else:
                        try:
                            root_history = self.client.read_thread_history_paginated(
                                root_thread_id, timeout=min(timeout, 30.0),
                            )
                            root_history_recovery = (
                                "COMPLETE" if root_history.complete else "PARTIAL"
                            )
                            root_history_page_evidence_refs = tuple(
                                ref
                                for page in (*root_history.turn_pages, *root_history.item_pages)
                                for ref in (page.request_evidence_ref, page.response_evidence_ref)
                                if ref is not None
                            )
                            if root_history.errors:
                                root_history_error = "; ".join(root_history.errors)
                            if not root_history.complete:
                                incomplete_history = True
                        except Exception as exc:
                            root_history_recovery = "FAILED"
                            root_history_error = f"{type(exc).__name__}: {exc}"
                            incomplete_history = True
                child_records = self._child_thread_records()
                for child_record in child_records:
                    child_id = child_record["thread_id"]
                    assert isinstance(child_id, str)
                    lifecycle = self._child_lifecycle(child_id)
                    observed = {
                        "thread_id": child_id,
                        "spawn_evidence_ref": child_record["spawn_evidence_ref"],
                        "spawn_call_id": child_record["spawn_call_id"],
                        "thread_status": lifecycle["thread_status"],
                        "thread_status_details": lifecycle["thread_status_details"],
                        "turn_id": lifecycle["turn_id"],
                        "turn_status": lifecycle["turn_status"],
                        "turn_evidence_refs": lifecycle["turn_evidence_refs"],
                        "lifecycle_status": lifecycle["lifecycle_status"],
                        "agent_role": None,
                        "parent_thread_id": None,
                        "agent_nickname": None,
                        "metadata_recovery": "NOT_ATTEMPTED",
                        "read_request_id": None,
                        "read_request_evidence_ref": None,
                        "read_response_evidence_ref": None,
                        "history_recovery": "NOT_ATTEMPTED",
                        "history_page_evidence_refs": [],
                        "history_error": None,
                    }
                    try:
                        read_result = self.client.read_thread(
                            child_id,
                            # Metadata and paginated history are separate
                            # observations. The legacy includeTurns path is
                            # retained for test doubles/older clients only.
                            include_turns=not hasattr(
                                self.client, "read_thread_history_paginated"
                            ),
                            timeout=min(timeout, 30.0),
                        )
                        if isinstance(read_result, ThreadReadResult):
                            response = read_result.result
                            observed["read_request_id"] = read_result.request_id
                            observed["read_request_evidence_ref"] = read_result.request_evidence_ref
                            observed["read_response_evidence_ref"] = read_result.response_evidence_ref
                        else:
                            response = read_result
                        thread = response.get("thread")
                        if not isinstance(thread, dict):
                            raise ValueError("thread/read response has no thread object")
                        observed_id = thread.get("id")
                        if observed_id != child_id:
                            raise ValueError(
                                "thread/read response id does not match child "
                                f"{child_id!r}: {observed_id!r}"
                            )
                        native_thread_status = thread.get("status")
                        native_thread_status_type = (
                            native_thread_status.get("type")
                            if isinstance(native_thread_status, dict)
                            else native_thread_status
                        )
                        observed.update({
                            "thread_status": (
                                native_thread_status_type
                                if isinstance(native_thread_status_type, str)
                                else observed["thread_status"]
                            ),
                            "thread_status_details": (
                                native_thread_status
                                if isinstance(native_thread_status, dict)
                                else observed["thread_status_details"]
                            ),
                            "agent_role": thread.get("agentRole"),
                            "parent_thread_id": thread.get("parentThreadId"),
                            "agent_nickname": thread.get("agentNickname"),
                            "metadata_recovery": "SUCCEEDED",
                        })
                        if hasattr(self.client, "read_thread_history_paginated"):
                            history = self.client.read_thread_history_paginated(
                                child_id,
                                timeout=min(timeout, 30.0),
                            )
                            observed["history_recovery"] = (
                                "COMPLETE" if history.complete else "PARTIAL"
                            )
                            observed["history_page_evidence_refs"] = [
                                ref
                                for page in (*history.turn_pages, *history.item_pages)
                                for ref in (
                                    page.request_evidence_ref,
                                    page.response_evidence_ref,
                                )
                                if ref is not None
                            ]
                            if history.errors:
                                observed["history_error"] = "; ".join(history.errors)
                            if not history.complete:
                                incomplete_history = True
                    except ThreadReadError as exc:
                        observed.update({
                            "read_request_id": exc.request_id,
                            "read_request_evidence_ref": exc.request_evidence_ref,
                            "read_response_evidence_ref": exc.response_evidence_ref,
                            "metadata_recovery": "FAILED",
                        })
                        metadata_errors.append({
                            "thread_id": child_id,
                            "error": str(exc),
                            "request_evidence_ref": exc.request_evidence_ref,
                            "response_evidence_ref": exc.response_evidence_ref,
                        })
                    except Exception as exc:
                        metadata_errors.append({
                            "thread_id": child_id,
                            "error": f"{type(exc).__name__}: {exc}",
                            "request_evidence_ref": observed["read_request_evidence_ref"],
                            "response_evidence_ref": observed["read_response_evidence_ref"],
                        })
                        observed["metadata_recovery"] = "FAILED"
                        if observed["history_recovery"] == "NOT_ATTEMPTED":
                            observed["history_recovery"] = "FAILED"
                        observed["history_error"] = f"{type(exc).__name__}: {exc}"
                    observed_children.append(observed)
                    if (
                        observed["lifecycle_status"] in {"ACTIVE", "UNKNOWN"}
                        or observed["metadata_recovery"] == "FAILED"
                    ):
                        unresolved_children.append(child_id)
                capture_status = (
                    "CAPTURE_INCOMPLETE"
                    if metadata_errors or unresolved_children or incomplete_history
                    else "CAPTURE_FINALIZED"
                )
            else:
                capture_status = "ROOT_TURN_NOT_COMPLETED"
        except Exception as exc:
            technical_status = "TECHNICAL_ERROR"
            error = f"{type(exc).__name__}: {exc}"
            if capture_status == "NOT_STARTED":
                capture_status = "CAPTURE_INTERRUPTED"
        finally:
            try:
                app_server_exit_code = self.client.stop()
            except Exception as exc:
                if error is None:
                    error = f"{type(exc).__name__}: {exc}"
                technical_status = "TECHNICAL_ERROR"

            reader_error = getattr(self.client, "reader_error", None)
            reader_finished = getattr(self.client, "reader_finished", None)
            if (
                reader_finished is not None
                and hasattr(reader_finished, "is_set")
                and not reader_finished.is_set()
            ):
                capture_status = "CAPTURE_INCOMPLETE"
                metadata_errors.append({
                    "thread_id": "",
                    "error": "JSON-RPC reader did not finish during shutdown",
                    "request_evidence_ref": None,
                    "response_evidence_ref": None,
                })
            if reader_error is not None:
                if not any(
                    row.get("error") == reader_error
                    for row in metadata_errors
                ):
                    metadata_errors.append({
                        "thread_id": "",
                        "error": reader_error,
                    })
                if capture_status == "CAPTURE_FINALIZED":
                    capture_status = "CAPTURE_INCOMPLETE"

            if technical_status == "TURN_COMPLETED" and app_server_exit_code != 0:
                technical_status = "PROCESS_ERROR"
                error = f"App Server exited with code {app_server_exit_code}"

            result = ObservationalRunResult(
                run_id=self.workspace.run_id,
                root_thread_id=root_thread_id,
                root_turn_id=root_turn_id,
                turn_status=turn_status if isinstance(turn_status, str) else None,
                technical_status=technical_status,
                app_server_exit_code=app_server_exit_code,
                error=error,
                started_at=started_at,
                finished_at=utc_now(),
                root_turn_status=root_turn_status,
                capture_status=capture_status,
                observed_children=tuple(observed_children),
                metadata_recovery_errors=tuple(metadata_errors),
                active_or_unresolved_children=tuple(unresolved_children),
                reader_error=reader_error,
                root_history_recovery=root_history_recovery,
                root_history_page_evidence_refs=root_history_page_evidence_refs,
                root_history_error=root_history_error,
            )
            write_json(self.workspace.status_path, asdict(result))
            # A technical terminal marker is NOT the framework's semantic
            # RUN_COMPLETED event; that requires its independent Gate evidence.
            self.workspace.events.append(
                "OBSERVATIONAL_EXECUTION_STOPPED",
                layer="runtime",
                **asdict(result),
            )

        return result

    def _child_thread_records(self) -> tuple[dict[str, str | None], ...]:
        records: dict[str, dict[str, str | None]] = {}
        for row in read_jsonl(self.workspace.raw_events_path):
            payload = row.get("payload")
            if not isinstance(payload, dict):
                continue
            params = payload.get("params")
            item = params.get("item") if isinstance(params, dict) else None
            if (
                not isinstance(item, dict)
                or item.get("type") != "collabAgentToolCall"
                or item.get("tool") != "spawnAgent"
            ):
                continue
            receivers = item.get("receiverThreadIds")
            if not isinstance(receivers, list):
                continue
            for value in receivers:
                if isinstance(value, str) and value:
                    records.setdefault(value, {
                        "thread_id": value,
                        "spawn_evidence_ref": row.get("evidence_ref"),
                        "spawn_call_id": item.get("id"),
                    })
        return tuple(records.values())

    def _child_thread_ids(self) -> tuple[str, ...]:
        return tuple(item["thread_id"] for item in self._child_thread_records())

    def _child_lifecycle(self, child_id: str) -> dict[str, Any]:
        thread_status = "UNKNOWN"
        thread_status_details: dict[str, Any] | None = None
        turn_status = "unknown"
        turn_id: str | None = None
        turns: dict[str, dict[str, Any]] = {}
        turn_order: list[str] = []
        for row in read_jsonl(self.workspace.raw_events_path):
            payload = row.get("payload")
            params = payload.get("params") if isinstance(payload, dict) else None
            if not isinstance(params, dict) or params.get("threadId") != child_id:
                continue
            if payload.get("method") in {"turn/completed", "turn/started"}:
                turn = params.get("turn")
                if isinstance(turn, dict) and isinstance(turn.get("id"), str):
                    current_id = turn["id"]
                    if current_id not in turns:
                        turn_order.append(current_id)
                    turns.setdefault(current_id, {"id": current_id, "evidence_refs": []})
                    turns[current_id]["status"] = turn.get("status", "UNKNOWN")
                    turns[current_id]["evidence_refs"].append(row.get("evidence_ref"))
            elif payload.get("method") == "thread/status/changed":
                value = params.get("status")
                if isinstance(value, dict):
                    thread_status_details = value
                    value = value.get("type")
                if isinstance(value, str):
                    thread_status = value
        if turn_order:
            turn_id = turn_order[-1]
            latest = turns[turn_id]
            turn_status = latest.get("status", "UNKNOWN")
            turn_refs = tuple(ref for ref in latest["evidence_refs"] if isinstance(ref, str))
        else:
            turn_refs = ()
        if turn_status in {"completed", "failed", "interrupted"}:
            lifecycle_status = turn_status
        elif turn_status == "inProgress":
            lifecycle_status = "ACTIVE"
        else:
            lifecycle_status = "UNKNOWN"
        return {
            "thread_status": thread_status,
            "thread_status_details": thread_status_details,
            "turn_id": turn_id,
            "turn_status": turn_status,
            "turn_evidence_refs": turn_refs,
            "lifecycle_status": lifecycle_status,
        }
