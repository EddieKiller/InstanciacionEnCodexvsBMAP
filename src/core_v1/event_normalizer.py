from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class CodexEventNormalizer:
    pending_approvals: dict[str, dict[str, Any]] = field(default_factory=dict)

    def normalize(self, raw: dict[str, Any]) -> list[dict[str, Any]]:
        ts = raw.get("captured_at")
        payload = raw.get("payload")
        direction = raw.get("direction")

        if not isinstance(ts, str) or not isinstance(payload, dict):
            return []

        method = payload.get("method")
        params = payload.get("params") if isinstance(payload.get("params"), dict) else {}
        base = {
            "layer": "runtime",
            "timestamp": ts,
            "evidence_ref": raw.get("evidence_ref"),
        }

        thread_obj = params.get("thread") if isinstance(params.get("thread"), dict) else {}
        turn_obj = params.get("turn") if isinstance(params.get("turn"), dict) else {}

        thread_id = (
            params.get("threadId")
            or params.get("thread_id")
            or thread_obj.get("id")
        )
        turn_id = (
            params.get("turnId")
            or params.get("turn_id")
            or turn_obj.get("id")
        )

        # Native approval responses are client -> server JSON-RPC responses.
        if direction == "client_to_server" and method is None and "id" in payload:
            rid = str(payload["id"])
            pending = self.pending_approvals.pop(rid, None)
            if pending:
                return [{
                    **base,
                    "event": "NATIVE_APPROVAL_DECIDED",
                    "request_id": rid,
                    "approval_method": pending["method"],
                    "response": payload.get("result") or payload.get("error"),
                }]
            return []

        if method in {
            "item/commandExecution/requestApproval",
            "item/fileChange/requestApproval",
            "item/permissions/requestApproval",
            "permissions/requestApproval",
        }:
            rid = str(payload.get("id"))
            self.pending_approvals[rid] = {"method": method}
            return [{
                **base,
                "event": "NATIVE_APPROVAL_REQUESTED",
                "request_id": rid,
                "approval_method": method,
                "thread_id": thread_id,
                "turn_id": turn_id,
                "item_id": params.get("itemId"),
            }]

        if method == "thread/started":
            return [{
                **base,
                "event": "RUNTIME_THREAD_STARTED",
                "thread_id": thread_id,
                "model": thread_obj.get("model"),
                "reasoning_effort": thread_obj.get("reasoningEffort"),
                "cwd": thread_obj.get("cwd"),
                "parent_thread_id": thread_obj.get("parentThreadId"),
                "agent_nickname": thread_obj.get("agentNickname"),
                "agent_role": thread_obj.get("agentRole"),
            }]

        if method == "thread/status/changed":
            status = params.get("status")
            if isinstance(status, dict):
                status = status.get("type")
            return [{
                **base,
                "event": "RUNTIME_THREAD_STATUS_CHANGED",
                "thread_id": thread_id,
                "turn_id": turn_id,
                "status": status,
            }]

        result_payload = payload.get("result")
        if (
            direction == "server_to_client"
            and raw.get("request_method") == "thread/read"
            and isinstance(result_payload, dict)
            and isinstance(result_payload.get("thread"), dict)
        ):
            result = result_payload
            thread = result.get("thread") if isinstance(result.get("thread"), dict) else {}
            return [{
                **base,
                "event": "RUNTIME_THREAD_METADATA_OBSERVED",
                "thread_id": thread.get("id") or thread_id,
                "parent_thread_id": thread.get("parentThreadId"),
                "agent_role": thread.get("agentRole"),
                "agent_nickname": thread.get("agentNickname"),
                "request_id": payload.get("id"),
            }]

        if method in {"turn/started", "turn/completed"}:
            return [{
                **base,
                "event": (
                    "RUNTIME_TURN_STARTED"
                    if method == "turn/started"
                    else "RUNTIME_TURN_COMPLETED"
                ),
                "thread_id": thread_id,
                "turn_id": turn_id,
                "root_turn_id": turn_obj.get("rootTurnId"),
                "status": turn_obj.get("status"),
                "started_at": turn_obj.get("startedAt"),
                "completed_at": turn_obj.get("completedAt"),
                "duration_ms": turn_obj.get("durationMs"),
            }]

        if method == "error":
            return [{
                **base,
                "event": "RUNTIME_ERROR",
                "thread_id": thread_id,
                "turn_id": turn_id,
                "error": params,
            }]

        if method not in {"item/started", "item/completed"}:
            return []

        item = params.get("item") if isinstance(params.get("item"), dict) else {}
        typ = item.get("type")
        lifecycle = "STARTED" if method == "item/started" else "COMPLETED"

        common = {
            **base,
            "thread_id": thread_id,
            "turn_id": turn_id,
            "item_id": item.get("id"),
            "item_type": typ,
        }

        if typ == "commandExecution":
            return [{
                **common,
                "event": f"COMMAND_{lifecycle}",
                "command": item.get("command"),
                "cwd": item.get("cwd"),
                "status": item.get("status"),
                "exit_code": item.get("exitCode"),
                "aggregated_output": item.get("aggregatedOutput"),
                "duration_ms": item.get("durationMs"),
                "process_id": item.get("processId"),
                "source": item.get("source"),
            }]

        if typ == "fileChange":
            return [{
                **common,
                "event": "FILE_CHANGE_OBSERVED",
                "lifecycle": lifecycle.lower(),
                "changes": item.get("changes", []),
                "status": item.get("status"),
            }]

        if typ == "collabAgentToolCall":
            agents_states = item.get("agentsStates")
            receiver_states = {}
            if isinstance(agents_states, dict):
                receiver_states = {
                    agent_thread_id: state.get("status")
                    for agent_thread_id, state in agents_states.items()
                    if isinstance(state, dict)
                }

            return [{
                **common,
                "event": f"RUNTIME_COLLAB_{lifecycle}",
                "call_id": item.get("id"),
                "tool": item.get("tool"),
                "sender_thread_id": item.get("senderThreadId") or thread_id,
                "receiver_thread_ids": item.get("receiverThreadIds", []),
                "receiver_states": receiver_states,
                "status": item.get("status"),
                "model": item.get("model"),
                "reasoning_effort": item.get("reasoningEffort"),
                "agent_nickname": item.get("agentNickname"),
                "agent_role": item.get("agentRole"),
            }]

        return []
