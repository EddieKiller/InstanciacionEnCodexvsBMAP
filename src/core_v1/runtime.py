from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .event_normalizer import CodexEventNormalizer
from .input_observability import completed_child_input_texts
from .run import RunWorkspace
from .storage import append_jsonl, read_jsonl
from .trace_collector import AppServerClient


# The root must await the specialist's final result. In Codex 0.166.0,
# spawnAgent is an asynchronous creation operation, not a join.
_DELEGATION_PROTOCOL = """Core-V1 delegation protocol (mandatory):
- Act as the root Orchestrator; spawn precisely the requested one specialist.
- Forward the complete required task input to that specialist.
- A successful spawn_agent only means the child was created.
- Use wait_agent until that child's final status is completed. A timeout
  or empty wait result is NOT completion: continue waiting.
- Read the child's actual final response and base your own final output
  on its result. If the child failed, report failure, not invented output.
- Do NOT call close_agent in this delegation turn: the framework must
  first read and preserve the child thread/turn as independent evidence.
  The framework requests close_agent in a separate cleanup turn afterward.
- Do not finish the root turn or dispatch a second specialist before
  the child's result has been processed.
"""


@dataclass(frozen=True)
class RootRuntime:
    thread_id: str
    session_id: str | None
    evidence_ref: str | None
    thread: dict[str, Any]
    start_result: dict[str, Any]


@dataclass(frozen=True)
class SpecialistDispatch:
    root_thread_id: str
    root_turn_id: str
    child_thread_id: str
    child_turn_id: str | None
    spawn_call_id: str
    role_profile_id: str
    root_final_text: str
    spawn_evidence_ref: str | None
    child_started_evidence_ref: str | None
    child_started_timestamp: str | None
    child_completed_evidence_ref: str | None
    child_completed_timestamp: str | None
    root_completed_evidence_ref: str | None
    root_completed_timestamp: str | None
    child_read_evidence_ref: str | None
    child_thread: dict[str, Any]
    observed_spawn_count: int
    unexpected_spawns: tuple[dict[str, Any], ...]
    # Native child-turn input proof, fetched AFTER completion. Missing or
    # incomplete native history remains unobservable (never inferred).
    child_input_texts: tuple[str, ...] = ()
    child_input_evidence_ref: str | None = None
    child_wait_evidence_ref: str | None = None
    child_close_evidence_ref: str | None = None
    # Final child output recovered from native thread/read(includeTurns=true).
    # This is intentionally separate from the root Orchestrator response.
    child_final_text: str | None = None
    child_final_evidence_ref: str | None = None


class CoreV1Runtime:
    def __init__(
        self,
        *,
        workspace: RunWorkspace,
        client: AppServerClient,
    ) -> None:
        self.workspace = workspace
        self.client = client

    def _raw_rows(self) -> list[dict[str, Any]]:
        return read_jsonl(self.workspace.raw_events_path)

    def _response_evidence_ref(
        self,
        request_id: int,
    ) -> str | None:
        for row in reversed(self._raw_rows()):
            if row.get("direction") != "server_to_client":
                continue

            payload = row.get("payload")
            if not isinstance(payload, dict):
                continue

            if payload.get("id") == request_id and (
                "result" in payload
                or "error" in payload
            ):
                value = row.get("evidence_ref")
                return value if isinstance(value, str) else None

        return None

    def normalized_runtime_events(self) -> list[dict[str, Any]]:
        normalizer = CodexEventNormalizer()
        events: list[dict[str, Any]] = []

        for raw in self._raw_rows():
            events.extend(normalizer.normalize(raw))

        return events

    def append_normalized_runtime_events(self) -> int:
        count = 0
        existing = {
            json.dumps(
                event,
                sort_keys=True,
                separators=(",", ":"),
            )
            for event in read_jsonl(
                self.workspace.framework_events_path
            )
        }

        for event in self.normalized_runtime_events():
            event = {
                **event,
                "run_id": self.workspace.run_id,
            }
            signature = json.dumps(
                event,
                sort_keys=True,
                separators=(",", ":"),
            )
            if signature in existing:
                continue
            append_jsonl(
                self.workspace.framework_events_path,
                event,
            )
            existing.add(signature)
            count += 1

        return count

    def start_root(
        self,
        *,
        agent_id: str,
        role_profile_id: str = "orchestrator",
        ephemeral: bool = False,
    ) -> RootRuntime:
        """Start a durable root for native child INPUT evidence.

        Codex App Server 0.166.0 rejects thread/read(includeTurns=true)
        on ephemeral threads. A child inherits the parent's effective
        config; the default must therefore be non-ephemeral for CC01.
        Pass ephemeral=True only for explicitly non-evaluable sessions.
        """
        result = self.client.request(
            "thread/start",
            {
                "cwd": str(self.workspace.root),
                "ephemeral": ephemeral,
            },
        )
        request_id = self.client.request_id
        thread = result["thread"]
        thread_id = thread["id"]

        evidence_ref = self._response_evidence_ref(
            request_id,
        )

        self.workspace.bindings.bind(
            thread_id=thread_id,
            session_id=thread.get("sessionId"),
            agent_id=agent_id,
            role_profile_id=role_profile_id,
            parent_thread_id=None,
            spawn_call_id=None,
            evidence_ref=evidence_ref,
        )

        return RootRuntime(
            thread_id=thread_id,
            session_id=thread.get("sessionId"),
            evidence_ref=evidence_ref,
            thread=thread,
            start_result=result,
        )

    @staticmethod
    def _final_agent_text(
        turn_completed: dict[str, Any],
    ) -> str:
        params = turn_completed.get("params")
        params = params if isinstance(params, dict) else {}
        turn = params.get("turn")
        turn = turn if isinstance(turn, dict) else {}
        items = turn.get("items")
        items = items if isinstance(items, list) else []

        finals = [
            item.get("text")
            for item in items
            if isinstance(item, dict)
            and item.get("type") == "agentMessage"
            and item.get("phase") == "final_answer"
            and isinstance(item.get("text"), str)
        ]

        if not finals:
            raise RuntimeError(
                "root turn completed without a final agentMessage"
            )

        return finals[-1]

    @staticmethod
    def _final_child_text(
        thread: dict[str, Any],
        *,
        turn_id: str,
    ) -> str | None:
        """Return a final child message from the exact native turn."""
        turns = thread.get("turns")
        if not isinstance(turns, list):
            return None
        matching = [
            turn for turn in turns
            if isinstance(turn, dict) and turn.get("id") == turn_id
        ]
        if not matching:
            return None
        items = matching[-1].get("items")
        if not isinstance(items, list):
            return None
        finals = [
            item.get("text")
            for item in items
            if isinstance(item, dict)
            and item.get("type") == "agentMessage"
            and item.get("phase") == "final_answer"
            and isinstance(item.get("text"), str)
        ]
        return finals[-1] if finals else None

    @staticmethod
    def _deduplicate_spawn_events(
        events: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        unique: list[dict[str, Any]] = []
        seen: set[tuple[str, tuple[str, ...]]] = set()

        for event in events:
            call_id = event.get("call_id")
            receivers = event.get("receiver_thread_ids")
            receivers = receivers if isinstance(receivers, list) else []
            receiver_tuple = tuple(
                value
                for value in receivers
                if isinstance(value, str)
            )
            key = (
                str(call_id),
                receiver_tuple,
            )

            if key in seen:
                continue

            seen.add(key)
            unique.append(event)

        return unique

    def _close_specialist_after_observation(
        self,
        *,
        root_thread_id: str,
        child_thread_id: str,
        timeout: float,
    ) -> str | None:
        """Ask root to release the V1 slot AFTER the native child read.

        V2 has no close_agent tool, so lack of a close event remains
        explicit and is never treated as proof of released V1 capacity.
        The dedicated cleanup turn is observable and cannot silently
        rewrite the specialist result from the delegation turn.
        """
        cleanup_result = self.client.request(
            "turn/start",
            {
                "threadId": root_thread_id,
                "input": [{
                    "type": "text",
                    "text": (
                        "Core-V1 control-plane cleanup only. The specialist "
                        f"thread {child_thread_id} has already completed "
                        "and its native evidence has been preserved. "
                        "If the native close_agent tool is available "
                        "(Codex multi-agent V1), call close_agent exactly "
                        f"once with target={child_thread_id}. "
                        "Do not spawn or message other agents; do not modify "
                        "files or perform specialist work. If close_agent "
                        "does not exist (multi-agent V2), report that it "
                        "is unavailable. Return a brief cleanup status."
                    ),
                }],
            },
            timeout=timeout,
        )
        cleanup_turn_id = cleanup_result["turn"]["id"]
        self.client.wait_for(
            lambda message: (
                message.get("method") == "turn/completed"
                and isinstance(message.get("params"), dict)
                and message["params"].get("threadId") == root_thread_id
                and isinstance(message["params"].get("turn"), dict)
                and message["params"]["turn"].get("id") == cleanup_turn_id
            ),
            timeout=timeout,
        )
        close_events = [
            event for event in self.normalized_runtime_events()
            if event.get("event") == "RUNTIME_COLLAB_COMPLETED"
            and event.get("tool") == "closeAgent"
            and event.get("sender_thread_id") == root_thread_id
            and event.get("turn_id") == cleanup_turn_id
            and child_thread_id in event.get("receiver_thread_ids", [])
            and event.get("status") == "completed"
            and isinstance(event.get("evidence_ref"), str)
        ]
        return close_events[-1]["evidence_ref"] if close_events else None

    def dispatch_specialist(
        self,
        *,
        root_thread_id: str,
        role_profile_id: str,
        agent_id: str,
        prompt: str,
        output_schema: dict[str, Any] | None = None,
        cwd: str | Path | None = None,
        timeout: float = 180.0,
    ) -> SpecialistDispatch:
        turn_params: dict[str, Any] = {
            "threadId": root_thread_id,
            "input": [
                {
                    "type": "text",
                    "text": _DELEGATION_PROTOCOL + "\n\n" + prompt,
                }
            ],
        }

        if output_schema is not None:
            turn_params["outputSchema"] = output_schema

        if cwd is not None:
            turn_params["cwd"] = str(cwd)

        turn_result = self.client.request(
            "turn/start",
            turn_params,
            timeout=timeout,
        )

        root_turn_id = turn_result["turn"]["id"]

        try:
            turn_completed = self.client.wait_for(
                lambda message: (
                    message.get("method") == "turn/completed"
                    and isinstance(message.get("params"), dict)
                    and message["params"].get("threadId") == root_thread_id
                    and isinstance(message["params"].get("turn"), dict)
                    and message["params"]["turn"].get("id") == root_turn_id
                ),
                timeout=timeout,
            )
        except TimeoutError as exc:
            events = self.normalized_runtime_events()

            spawn_count = sum(
                event.get("event") == "RUNTIME_COLLAB_COMPLETED"
                and event.get("tool") == "spawnAgent"
                and event.get("turn_id") == root_turn_id
                for event in events
            )
            child_started = [
                event
                for event in events
                if event.get("event") == "RUNTIME_TURN_STARTED"
                and event.get("root_turn_id") == root_turn_id
                and event.get("thread_id") != root_thread_id
            ]
            child_completed = [
                event
                for event in events
                if event.get("event") == "RUNTIME_TURN_COMPLETED"
                and event.get("root_turn_id") == root_turn_id
                and event.get("thread_id") != root_thread_id
            ]
            root_statuses = [
                event.get("status")
                for event in events
                if event.get("event") == "RUNTIME_THREAD_STATUS_CHANGED"
                and event.get("thread_id") == root_thread_id
            ]

            raise TimeoutError(
                "root turn did not complete within the configured timeout; "
                f"root_turn_id={root_turn_id}, "
                f"spawn_completed={spawn_count}, "
                f"child_turn_started={len(child_started)}, "
                f"child_turn_completed={len(child_completed)}, "
                f"root_statuses={root_statuses[-5:]}"
            ) from exc

        runtime_events = self.normalized_runtime_events()

        raw_spawn_events = [
            event
            for event in runtime_events
            if event.get("event") == "RUNTIME_COLLAB_COMPLETED"
            and event.get("tool") == "spawnAgent"
            and event.get("sender_thread_id") == root_thread_id
            and event.get("turn_id") == root_turn_id
        ]

        # App Server may emit repeated completed snapshots for the same
        # collab item. Deduplicate before interpreting process behavior.
        spawn_events = self._deduplicate_spawn_events(
            raw_spawn_events
        )

        if not spawn_events:
            raise RuntimeError(
                "no completed spawnAgent event observed "
                f"for root turn {root_turn_id}"
            )

        observed_spawns: list[dict[str, Any]] = []

        for candidate in spawn_events:
            call_id = candidate.get("call_id")
            receivers = candidate.get("receiver_thread_ids")
            receivers = receivers if isinstance(receivers, list) else []

            for receiver_thread_id in receivers:
                if not isinstance(receiver_thread_id, str):
                    continue

                child_read_result = self.client.request(
                    "thread/read",
                    {
                        "threadId": receiver_thread_id,
                        "includeTurns": False,
                    },
                    timeout=timeout,
                )
                request_id = self.client.request_id
                thread = child_read_result["thread"]

                observed = {
                    "spawn_event": candidate,
                    "thread": thread,
                    "thread_id": receiver_thread_id,
                    "role_profile_id": thread.get("agentRole"),
                    "parent_thread_id": thread.get("parentThreadId"),
                    "call_id": call_id,
                    "read_evidence_ref": self._response_evidence_ref(
                        request_id,
                    ),
                }
                observed_spawns.append(observed)

                self.workspace.events.append(
                    "RUNTIME_SPECIALIST_OBSERVED",
                    layer="runtime",
                    evidence_ref=observed["read_evidence_ref"],
                    root_turn_id=root_turn_id,
                    thread_id=receiver_thread_id,
                    parent_thread_id=thread.get("parentThreadId"),
                    role_profile_id=thread.get("agentRole"),
                    spawn_call_id=call_id,
                    expected_role_profile_id=role_profile_id,
                )

        matching = [
            item
            for item in observed_spawns
            if item.get("role_profile_id") == role_profile_id
            and item.get("parent_thread_id") == root_thread_id
        ]

        if len(matching) != 1:
            observed_roles = [
                item.get("role_profile_id")
                for item in observed_spawns
            ]
            raise RuntimeError(
                "cannot unambiguously correlate requested specialist; "
                f"expected_role={role_profile_id}, "
                f"matching_spawns={len(matching)}, "
                f"observed_roles={observed_roles}"
            )

        selected = matching[0]
        spawn = selected["spawn_event"]
        spawn_call_id = selected["call_id"]
        child_thread_id = selected["thread_id"]
        child_thread = selected["thread"]
        child_read_evidence_ref = selected["read_evidence_ref"]

        if not isinstance(spawn_call_id, str) or not spawn_call_id:
            raise RuntimeError(
                "selected spawnAgent event does not expose call_id"
            )

        self.workspace.bindings.bind_observed_specialist(
            thread=child_thread,
            agent_id=agent_id,
            expected_role_profile_id=role_profile_id,
            spawn_call_id=spawn_call_id,
            evidence_ref=child_read_evidence_ref,
        )

        unexpected_spawns = tuple(
            {
                "thread_id": item.get("thread_id"),
                "role_profile_id": item.get("role_profile_id"),
                "parent_thread_id": item.get("parent_thread_id"),
                "spawn_call_id": item.get("call_id"),
                "evidence_ref": item.get("read_evidence_ref"),
            }
            for item in observed_spawns
            if item is not selected
        )

        runtime_events = self.normalized_runtime_events()

        child_started = [
            event
            for event in runtime_events
            if event.get("event") == "RUNTIME_TURN_STARTED"
            and event.get("thread_id") == child_thread_id
            and event.get("root_turn_id") == root_turn_id
        ]

        child_completed = [
            event
            for event in runtime_events
            if event.get("event") == "RUNTIME_TURN_COMPLETED"
            and event.get("thread_id") == child_thread_id
            and event.get("root_turn_id") == root_turn_id
        ]

        root_completed = [
            event
            for event in runtime_events
            if event.get("event") == "RUNTIME_TURN_COMPLETED"
            and event.get("thread_id") == root_thread_id
            and event.get("turn_id") == root_turn_id
        ]

        if not child_started:
            raise RuntimeError(
                "child turn start is not observable in raw telemetry"
            )

        if not child_completed:
            # Allow the trace reader a short bounded flush window. This does
            # not authorize claiming that the root consumed a later result.
            deadline = time.monotonic() + min(2.0, timeout / 10)
            while time.monotonic() < deadline:
                time.sleep(0.1)
                runtime_events = self.normalized_runtime_events()
                child_completed = [
                    event for event in runtime_events
                    if event.get("event") == "RUNTIME_TURN_COMPLETED"
                    and event.get("thread_id") == child_thread_id
                    and event.get("root_turn_id") == root_turn_id
                ]
                if child_completed:
                    break
            if not child_completed:
                raise RuntimeError(
                    "root turn finished without observable child completion; "
                    "spawnAgent is not a join. The Orchestrator must use "
                    "wait_agent before its final response. "
                    f"root_turn_id={root_turn_id}, child_thread_id={child_thread_id}"
                )

        if not root_completed:
            raise RuntimeError(
                "root turn completion is not observable in raw telemetry"
            )

        # Correlate the child's final turn and the root's native wait. A
        # successful spawn or a timed-out wait does NOT prove result delivery.
        waits = [
            event for event in runtime_events
            if event.get("event") == "RUNTIME_COLLAB_COMPLETED"
            and event.get("tool") in ("wait", "waitAgent")
            and event.get("sender_thread_id") == root_thread_id
            and event.get("turn_id") == root_turn_id
            and child_thread_id in event.get("receiver_thread_ids", [])
            and event.get("status") == "completed"
            and isinstance(event.get("evidence_ref"), str)
        ]
        if not waits:
            raise RuntimeError(
                "Orchestrator did not perform an observable wait_agent "
                "for the specialist before returning; no completed "
                "Handoff may be recorded"
            )
        wait_event = waits[-1]
        states = wait_event.get("receiver_states") or {}
        # Codex V1 reports an empty receiver_states map after a wait timeout
        # while the wait tool-call itself can still have status=completed.
        # Require a terminal status for the exact specialist.
        if states.get(child_thread_id) not in ("completed", "Completed"):
            raise RuntimeError(
                "wait_agent did not report a completed specialist "
                "(a completed wait tool-call may have timed out): "
                f"{states.get(child_thread_id)!r}"
            )

        # A child completion occurring AFTER the root completed cannot
        # substantiate the parent's reported specialist result.
        ref_positions = {
            row.get("evidence_ref"): i
            for i, row in enumerate(self._raw_rows())
        }
        child_index = ref_positions.get(child_completed[-1].get("evidence_ref"))
        root_index = ref_positions.get(root_completed[-1].get("evidence_ref"))
        wait_index = ref_positions.get(wait_event["evidence_ref"])
        if (
            child_index is not None and root_index is not None
            and child_index >= root_index
        ):
            raise RuntimeError(
                "specialist completed after the Orchestrator final response; "
                "the root did not process that final result"
            )
        if (
            wait_index is not None and root_index is not None
            and wait_index >= root_index
        ):
            raise RuntimeError(
                "wait_agent finished after the Orchestrator final response"
            )
        # A close within the delegation turn invalidates subsequent
        # thread/read on Codex V1. Keep that ordering as a hard invariant:
        # read native evidence first, request close in a later root turn.
        premature_closes = [
            event for event in runtime_events
            if event.get("event") == "RUNTIME_COLLAB_COMPLETED"
            and event.get("tool") == "closeAgent"
            and event.get("sender_thread_id") == root_thread_id
            and event.get("turn_id") == root_turn_id
            and child_thread_id in event.get("receiver_thread_ids", [])
        ]
        if premature_closes:
            raise RuntimeError(
                "Orchestrator closed the specialist before the framework "
                "could read its native evidence; close_agent must occur "
                "in a separate post-observation cleanup turn"
            )

        child_turn_id = child_completed[-1].get("turn_id")

        if not isinstance(child_turn_id, str) or not child_turn_id:
            raise RuntimeError(
                "child turn completion does not expose turn_id"
            )

        child_input_texts: tuple[str, ...] = ()
        child_input_evidence_ref: str | None = None
        child_final_text: str | None = None
        child_final_evidence_ref: str | None = None
        try:
            # App Server 0.166.0 exposes the persisted native user input of
            # a subagent via thread/read(includeTurns=true). Only the exact
            # child thread AND completed child turn are eligible for proof.
            result = self.client.request(
                "thread/read",
                {"threadId": child_thread_id, "includeTurns": True},
                timeout=min(timeout, 120.0),
            )
            response_ref = self._response_evidence_ref(
                self.client.request_id
            )
            if response_ref is not None:
                child_final_text = self._final_child_text(
                    result.get("thread", {}), turn_id=child_turn_id
                )
                if child_final_text:
                    child_final_evidence_ref = response_ref
                child_input_texts = completed_child_input_texts(
                    result, thread_id=child_thread_id,
                    turn_id=child_turn_id,
                )
                if child_input_texts:
                    child_input_evidence_ref = response_ref
        except (RuntimeError, TimeoutError, TypeError, ValueError, KeyError):
            # Observability must not introduce a runtime gate or turn failure.
            # An absent/unsupported native history is NOT_OBSERVABLE.
            pass

        # Preserve final root output before cleanup; cleanup must not
        # replace or reinterpret the specialist's semantic result.
        root_final_text = self._final_agent_text(turn_completed)
        # Native thread/read(includeTurns=true) has now been attempted,
        # so a V1 close cannot invalidate the captured INPUT proof.
        close_evidence_ref = self._close_specialist_after_observation(
            root_thread_id=root_thread_id,
            child_thread_id=child_thread_id,
            timeout=timeout,
        )

        return SpecialistDispatch(
            root_thread_id=root_thread_id,
            root_turn_id=root_turn_id,
            child_thread_id=child_thread_id,
            child_turn_id=child_turn_id,
            spawn_call_id=spawn_call_id,
            role_profile_id=role_profile_id,
            root_final_text=root_final_text,
            spawn_evidence_ref=spawn.get("evidence_ref"),
            child_started_evidence_ref=(
                child_started[-1].get("evidence_ref")
                if child_started
                else None
            ),
            child_started_timestamp=(
                child_started[-1].get("timestamp")
                if child_started
                else None
            ),
            child_completed_evidence_ref=(
                child_completed[-1].get("evidence_ref")
                if child_completed
                else None
            ),
            child_completed_timestamp=(
                child_completed[-1].get("timestamp")
                if child_completed
                else None
            ),
            root_completed_evidence_ref=(
                root_completed[-1].get("evidence_ref")
                if root_completed
                else None
            ),
            root_completed_timestamp=(
                root_completed[-1].get("timestamp")
                if root_completed
                else None
            ),
            child_read_evidence_ref=child_read_evidence_ref,
            child_thread=child_thread,
            observed_spawn_count=len(observed_spawns),
            unexpected_spawns=unexpected_spawns,
            child_input_texts=child_input_texts,
            child_input_evidence_ref=child_input_evidence_ref,
            child_wait_evidence_ref=wait_event["evidence_ref"],
            child_close_evidence_ref=close_evidence_ref,
            child_final_text=child_final_text,
            child_final_evidence_ref=child_final_evidence_ref,
        )
