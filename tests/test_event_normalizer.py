from core_v1.event_normalizer import CodexEventNormalizer


def raw(payload, direction="server_to_client", request_method=None):
    row = {
        "captured_at": "2026-10-30T12:00:00Z",
        "direction": direction,
        "evidence_ref": "raw:1",
        "payload": payload,
    }
    if request_method is not None:
        row["request_method"] = request_method
    return row


def test_thread_started_uses_nested_thread_shape():
    n = CodexEventNormalizer()
    event = n.normalize(
        raw({
            "method": "thread/started",
            "params": {
                "thread": {
                    "id": "T0",
                    "model": "gpt-5.6-luna",
                    "reasoningEffort": "medium",
                    "cwd": "C:/repo",
                    "parentThreadId": None,
                    "agentNickname": None,
                    "agentRole": None,
                }
            },
        })
    )[0]

    assert event["event"] == "RUNTIME_THREAD_STARTED"
    assert event["thread_id"] == "T0"
    assert event["model"] == "gpt-5.6-luna"
    assert event["reasoning_effort"] == "medium"
    assert event["cwd"] == "C:/repo"


def test_turn_events_use_nested_turn_shape_and_root_turn_correlation():
    n = CodexEventNormalizer()

    started = n.normalize(
        raw({
            "method": "turn/started",
            "params": {
                "threadId": "T1",
                "turn": {
                    "id": "U2",
                    "rootTurnId": "U1",
                    "status": "inProgress",
                    "startedAt": 1,
                    "completedAt": None,
                    "durationMs": None,
                },
            },
        })
    )[0]

    completed = n.normalize(
        raw({
            "method": "turn/completed",
            "params": {
                "threadId": "T1",
                "turn": {
                    "id": "U2",
                    "rootTurnId": "U1",
                    "status": "completed",
                    "startedAt": 1,
                    "completedAt": 3,
                    "durationMs": 2000,
                },
            },
        })
    )[0]

    assert started["thread_id"] == "T1"
    assert started["turn_id"] == "U2"
    assert started["root_turn_id"] == "U1"
    assert started["status"] == "inProgress"
    assert completed["turn_id"] == "U2"
    assert completed["root_turn_id"] == "U1"
    assert completed["status"] == "completed"
    assert completed["duration_ms"] == 2000


def test_thread_status_normalizes_status_type():
    n = CodexEventNormalizer()
    event = n.normalize(
        raw({
            "method": "thread/status/changed",
            "params": {
                "threadId": "T0",
                "status": {"type": "active", "activeFlags": []},
            },
        })
    )[0]

    assert event["event"] == "RUNTIME_THREAD_STATUS_CHANGED"
    assert event["thread_id"] == "T0"
    assert event["status"] == "active"


def test_collab_and_command_preserve_observed_runtime_evidence():
    n = CodexEventNormalizer()

    collab = n.normalize(
        raw({
            "method": "item/completed",
            "params": {
                "threadId": "T0",
                "turnId": "U1",
                "item": {
                    "id": "C1",
                    "type": "collabAgentToolCall",
                    "tool": "spawnAgent",
                    "senderThreadId": "T0",
                    "receiverThreadIds": ["T1"],
                    "status": "completed",
                    "model": "gpt-5.6-luna",
                    "reasoningEffort": "medium",
                    "agentsStates": {
                        "T1": {
                            "status": "pendingInit",
                            "message": None,
                        }
                    },
                },
            },
        })
    )[0]

    assert collab["event"] == "RUNTIME_COLLAB_COMPLETED"
    assert collab["sender_thread_id"] == "T0"
    assert collab["receiver_thread_ids"] == ["T1"]
    assert collab["receiver_states"] == {"T1": "pendingInit"}
    assert collab["model"] == "gpt-5.6-luna"
    assert collab["reasoning_effort"] == "medium"

    command = n.normalize(
        raw({
            "method": "item/completed",
            "params": {
                "threadId": "T1",
                "turnId": "U2",
                "item": {
                    "id": "X",
                    "type": "commandExecution",
                    "command": "pytest",
                    "cwd": "C:/repo",
                    "status": "completed",
                    "exitCode": 0,
                    "aggregatedOutput": "1 passed",
                    "durationMs": 602,
                    "processId": "78767",
                    "source": "unifiedExecStartup",
                },
            },
        })
    )[0]

    assert command["event"] == "COMMAND_COMPLETED"
    assert command["exit_code"] == 0
    assert command["aggregated_output"] == "1 passed"
    assert command["duration_ms"] == 602
    assert command["process_id"] == "78767"


def test_permissions_approval_request_is_observable():
    n = CodexEventNormalizer()
    event = n.normalize(
        raw({
            "id": 9,
            "method": "permissions/requestApproval",
            "params": {
                "threadId": "T0",
                "turnId": "U1",
                "itemId": "X",
            },
        })
    )[0]

    assert event["event"] == "NATIVE_APPROVAL_REQUESTED"
    assert event["request_id"] == "9"


def test_thread_read_response_preserves_optional_identity_metadata():
    n = CodexEventNormalizer()
    event = n.normalize(raw({
        "id": 11,
        "result": {
            "thread": {
                "id": "T-child",
                "parentThreadId": "T-root",
                "agentRole": "decomposer",
                "agentNickname": "Planck",
            }
        },
    }, request_method="thread/read"))[0]

    assert event["event"] == "RUNTIME_THREAD_METADATA_OBSERVED"
    assert event["thread_id"] == "T-child"
    assert event["parent_thread_id"] == "T-root"
    assert event["agent_role"] == "decomposer"
    assert event["evidence_ref"] == "raw:1"


def test_thread_read_response_keeps_missing_identity_as_none():
    n = CodexEventNormalizer()
    event = n.normalize(raw({
        "id": 12,
        "result": {"thread": {"id": "T-child"}},
    }, request_method="thread/read"))[0]

    assert event["event"] == "RUNTIME_THREAD_METADATA_OBSERVED"
    assert event["agent_role"] is None
    assert event["parent_thread_id"] is None


def test_thread_start_response_is_not_thread_read_metadata():
    n = CodexEventNormalizer()
    assert n.normalize(raw({
        "id": 13,
        "result": {"thread": {"id": "T-root", "agentRole": None}},
    })) == []
