from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

from .events import FrameworkEventStore, utc_now
from .models import ThreadBinding
from .storage import append_jsonl, read_jsonl


class ThreadBindingRegistry:
    def __init__(
        self,
        path: str | Path,
        *,
        event_store: FrameworkEventStore | None = None,
    ) -> None:
        self.path = Path(path)
        self.event_store = event_store

    def _current(self) -> dict[str, ThreadBinding]:
        state = {}

        for row in read_jsonl(self.path):
            state[row["thread_id"]] = ThreadBinding(**row)

        return state

    def get(self, thread_id: str) -> ThreadBinding:
        try:
            return self._current()[thread_id]
        except KeyError as exc:
            raise KeyError(f"unbound thread: {thread_id}") from exc

    def bind(
        self,
        *,
        thread_id: str,
        session_id: str | None,
        agent_id: str,
        role_profile_id: str,
        parent_thread_id: str | None,
        spawn_call_id: str | None,
        evidence_ref: str | None,
        bound_at: str | None = None,
    ) -> ThreadBinding:
        current = self._current()

        if thread_id in current:
            existing = current[thread_id]

            if (
                existing.agent_id == agent_id
                and existing.role_profile_id == role_profile_id
            ):
                return existing

            raise ValueError(f"thread {thread_id} already bound")

        for binding in current.values():
            if (
                binding.closed_at is None
                and binding.agent_id == agent_id
            ):
                raise ValueError(
                    f"logical agent {agent_id} already has an active thread"
                )

        binding = ThreadBinding(
            thread_id,
            session_id,
            agent_id,
            role_profile_id,
            parent_thread_id,
            spawn_call_id,
            bound_at or utc_now(),
            None,
            evidence_ref,
        )

        append_jsonl(
            self.path,
            binding.to_dict(),
        )

        if self.event_store:
            self.event_store.append(
                "AGENT_BOUND",
                layer="semantic",
                evidence_ref=evidence_ref,
                binding=binding.to_dict(),
            )

        return binding

    def bind_observed_specialist(
        self,
        *,
        thread: dict[str, Any],
        agent_id: str,
        expected_role_profile_id: str,
        spawn_call_id: str | None,
        evidence_ref: str | None,
        bound_at: str | None = None,
    ) -> ThreadBinding:
        """
        Bind a specialist Agent to a Codex child thread using metadata returned
        by thread/read. The RoleProfile is observed from runtime evidence and
        checked against the role requested by the framework.

        Root Orchestrator binding is intentionally outside this helper because
        root threads do not expose a specialist agentRole.
        """
        thread_id = thread.get("id")
        runtime_role = thread.get("agentRole")
        parent_thread_id = thread.get("parentThreadId")
        session_id = thread.get("sessionId")

        if not isinstance(thread_id, str) or not thread_id:
            raise ValueError("observed specialist thread.id is required")

        if not isinstance(runtime_role, str) or not runtime_role:
            raise ValueError(
                f"thread {thread_id} does not expose agentRole"
            )

        if runtime_role != expected_role_profile_id:
            raise ValueError(
                "runtime RoleProfile mismatch: "
                f"expected {expected_role_profile_id}, observed {runtime_role}"
            )

        if not isinstance(parent_thread_id, str) or not parent_thread_id:
            raise ValueError(
                f"specialist thread {thread_id} does not expose parentThreadId"
            )

        return self.bind(
            thread_id=thread_id,
            session_id=session_id if isinstance(session_id, str) else None,
            agent_id=agent_id,
            role_profile_id=runtime_role,
            parent_thread_id=parent_thread_id,
            spawn_call_id=spawn_call_id,
            evidence_ref=evidence_ref,
            bound_at=bound_at,
        )

    def close(
        self,
        thread_id: str,
        *,
        closed_at: str | None = None,
    ) -> ThreadBinding:
        current = self.get(thread_id)

        if current.closed_at is not None:
            return current

        updated = replace(
            current,
            closed_at=closed_at or utc_now(),
        )

        append_jsonl(
            self.path,
            updated.to_dict(),
        )

        return updated
