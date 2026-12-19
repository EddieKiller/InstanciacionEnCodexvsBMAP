from core_v1.run import RunWorkspace
from core_v1.runtime import CoreV1Runtime
from core_v1.storage import append_jsonl, read_jsonl
from core_v1.trace_collector import AppServerClient, RawTraceCollector


def make_runtime(tmp_path):
    workspace = RunWorkspace(tmp_path, "R1")
    collector = RawTraceCollector(workspace.raw_events_path)
    client = AppServerClient(
        collector,
        executable="unused",
        cwd=tmp_path,
    )
    return workspace, client, CoreV1Runtime(
        workspace=workspace,
        client=client,
    )


def test_response_evidence_ref_uses_matching_rpc_response(tmp_path):
    workspace, _, runtime = make_runtime(tmp_path)

    append_jsonl(
        workspace.raw_events_path,
        {
            "captured_at": "2026-10-30T12:00:00Z",
            "direction": "server_to_client",
            "evidence_ref": "raw:1",
            "payload": {
                "method": "turn/started",
                "params": {},
            },
        },
    )
    append_jsonl(
        workspace.raw_events_path,
        {
            "captured_at": "2026-10-30T12:00:01Z",
            "direction": "server_to_client",
            "evidence_ref": "raw:2",
            "payload": {
                "id": 4,
                "result": {"thread": {"id": "T1"}},
            },
        },
    )

    assert runtime._response_evidence_ref(4) == "raw:2"


def test_final_agent_text_uses_final_answer_item(tmp_path):
    _, _, runtime = make_runtime(tmp_path)

    text = runtime._final_agent_text(
        {
            "method": "turn/completed",
            "params": {
                "turn": {
                    "items": [
                        {
                            "type": "agentMessage",
                            "phase": "commentary",
                            "text": "progress",
                        },
                        {
                            "type": "agentMessage",
                            "phase": "final_answer",
                            "text": '{"ok": true}',
                        },
                    ]
                }
            },
        }
    )

    assert text == '{"ok": true}'


def test_normalized_runtime_events_preserve_root_turn_correlation(tmp_path):
    workspace, _, runtime = make_runtime(tmp_path)

    append_jsonl(
        workspace.raw_events_path,
        {
            "captured_at": "2026-10-30T12:00:00Z",
            "direction": "server_to_client",
            "evidence_ref": "raw:7",
            "payload": {
                "method": "turn/completed",
                "params": {
                    "threadId": "T-child",
                    "turn": {
                        "id": "U-child",
                        "rootTurnId": "U-root",
                        "status": "completed",
                        "startedAt": 1,
                        "completedAt": 2,
                        "durationMs": 1000,
                    },
                },
            },
        },
    )

    event = runtime.normalized_runtime_events()[0]

    assert event["event"] == "RUNTIME_TURN_COMPLETED"
    assert event["thread_id"] == "T-child"
    assert event["turn_id"] == "U-child"
    assert event["root_turn_id"] == "U-root"
    assert event["evidence_ref"] == "raw:7"


def test_spawn_event_deduplication_uses_call_and_receivers(tmp_path):
    _, _, runtime = make_runtime(tmp_path)

    duplicate_a = {
        "call_id": "C1",
        "receiver_thread_ids": ["T1"],
        "evidence_ref": "raw:10",
    }
    duplicate_b = {
        "call_id": "C1",
        "receiver_thread_ids": ["T1"],
        "evidence_ref": "raw:11",
    }
    distinct = {
        "call_id": "C2",
        "receiver_thread_ids": ["T2"],
        "evidence_ref": "raw:12",
    }

    unique = runtime._deduplicate_spawn_events(
        [
            duplicate_a,
            duplicate_b,
            distinct,
        ]
    )

    assert unique == [
        duplicate_a,
        distinct,
    ]


def test_append_normalized_runtime_events_is_idempotent(tmp_path):
    workspace, _, runtime = make_runtime(tmp_path)
    append_jsonl(
        workspace.raw_events_path,
        {
            "captured_at": "2026-10-30T12:00:00Z",
            "direction": "server_to_client",
            "evidence_ref": "raw:20",
            "payload": {
                "method": "turn/completed",
                "params": {
                    "threadId": "T-child",
                    "turn": {
                        "id": "U-child",
                        "status": "completed",
                    },
                },
            },
        },
    )

    assert runtime.append_normalized_runtime_events() == 1
    assert runtime.append_normalized_runtime_events() == 0
    assert len(read_jsonl(workspace.framework_events_path)) == 1



def test_dispatch_reads_actual_child_turn_input_and_keeps_its_rpc_evidence(
    tmp_path, monkeypatch
):
    import types

    workspace, _, runtime = make_runtime(tmp_path)
    texts = "Canonical Specification r1: only this child input is eligible."
    class FakeClient:
        request_id = 0
        calls = []
        def request(self, method, params, *, timeout):
            self.request_id += 1
            self.calls.append((method, dict(params)))
            if method == "turn/start":
                return {"turn": {"id": "U-ROOT"}}
            if params.get("includeTurns") is False:
                return {"thread": {
                    "id": "T-CHILD", "agentRole": "architect",
                    "parentThreadId": "T-ROOT", "sessionId": "SESSION",
                }}
            assert method == "thread/read" and params["includeTurns"] is True
            return {"thread": {"id": "T-CHILD", "turns": [{
                "id": "U-CHILD", "status": "completed", "itemsView": "full",
                "items": [{"id": "u", "type": "userMessage",
                           "content": [{"type": "text", "text": texts}]}],
            }]}}
        def wait_for(self, predicate, *, timeout):
            result = {
                "method": "turn/completed",
                "params": {
                    "threadId": "T-ROOT",
                    "turn": {"id": "U-ROOT", "items": [
                        {"id": "msg", "type": "agentMessage",
                         "phase": "final_answer", "text": "done"},
                    ]},
                },
            }
            assert predicate(result)
            return result

    client = FakeClient()
    runtime.client = client
    monkeypatch.setattr(runtime, "_response_evidence_ref",
                        lambda request_id: f"raw:{request_id}")
    events = [
        {"event": "RUNTIME_COLLAB_COMPLETED",
         "tool": "spawnAgent", "sender_thread_id": "T-ROOT",
         "turn_id": "U-ROOT", "call_id": "CALL-1",
         "receiver_thread_ids": ["T-CHILD"],
         "evidence_ref": "raw:spawn"},
        {"event": "RUNTIME_TURN_STARTED", "thread_id": "T-CHILD",
         "root_turn_id": "U-ROOT", "evidence_ref": "raw:start"},
        {"event": "RUNTIME_TURN_COMPLETED", "thread_id": "T-CHILD",
         "root_turn_id": "U-ROOT", "turn_id": "U-CHILD",
         "evidence_ref": "raw:child"},
        {"event": "RUNTIME_COLLAB_COMPLETED", "tool": "wait",
         "sender_thread_id": "T-ROOT", "turn_id": "U-ROOT",
         "receiver_thread_ids": ["T-CHILD"],
         "receiver_states": {"T-CHILD": "completed"},
         "status": "completed", "evidence_ref": "raw:wait"},
        # Closing the previous specialist in this turn must not be confused
        # with prematurely closing the newly dispatched child.
        {"event": "RUNTIME_COLLAB_COMPLETED", "tool": "closeAgent",
         "sender_thread_id": "T-ROOT", "turn_id": "U-ROOT",
         "receiver_thread_ids": ["T-PREVIOUS"],
         "status": "completed", "evidence_ref": "raw:close-previous"},
        {"event": "RUNTIME_TURN_COMPLETED", "thread_id": "T-ROOT",
         "turn_id": "U-ROOT", "evidence_ref": "raw:root"},
    ]
    monkeypatch.setattr(runtime, "normalized_runtime_events", lambda: events)
    dispatch = runtime.dispatch_specialist(
        root_thread_id="T-ROOT", role_profile_id="architect",
        agent_id="AR-1", prompt="task", timeout=10.0,
    )
    assert dispatch.child_input_texts == (texts,)
    assert dispatch.child_input_evidence_ref == "raw:3"
    assert dispatch.child_wait_evidence_ref == "raw:wait"
    assert dispatch.child_close_evidence_ref is None
    assert "wait_agent" in client.calls[0][1]["input"][0]["text"]
    assert "Do NOT call close_agent" in client.calls[0][1]["input"][0]["text"]
    assert ("thread/read", {"threadId": "T-CHILD", "includeTurns": True}) in client.calls
    assert client.calls[-1][0] == "turn/start"
    assert "close_agent" in client.calls[-1][1]["input"][0]["text"]
    assert workspace.bindings.get("T-CHILD").agent_id == "AR-1"


def test_dispatch_tolerates_unavailable_child_input_history(
    tmp_path, monkeypatch
):
    # Do not turn an instrumentation gap into a hard runtime failure.
    workspace, _, runtime = make_runtime(tmp_path)
    class Unavailable:
        request_id = 0
        def request(self, method, params, *, timeout):
            self.request_id += 1
            if method == "turn/start":
                return {"turn": {"id": "R-TURN"}}
            if params.get("includeTurns") is False:
                return {"thread": {
                    "id": "CHILD", "agentRole": "architect",
                    "parentThreadId": "ROOT", "sessionId": "S",
                }}
            raise RuntimeError("thread/read turns unsupported")
        def wait_for(self, predicate, *, timeout):
            return {"method": "turn/completed", "params": {
                "threadId": "ROOT", "turn": {
                    "id": "R-TURN", "items": [{
                        "type": "agentMessage", "phase": "final_answer",
                        "text": "done",
                    }],
                },
            }}
    runtime.client = Unavailable()
    monkeypatch.setattr(runtime, "_response_evidence_ref", lambda rid: f"raw:{rid}")
    monkeypatch.setattr(runtime, "normalized_runtime_events", lambda: [
        {"event": "RUNTIME_COLLAB_COMPLETED",
         "tool": "spawnAgent", "sender_thread_id": "ROOT",
         "turn_id": "R-TURN", "call_id": "C",
         "receiver_thread_ids": ["CHILD"], "evidence_ref": "raw:spawn"},
        {"event": "RUNTIME_TURN_STARTED", "thread_id": "CHILD",
         "root_turn_id": "R-TURN", "evidence_ref": "raw:start"},
        {"event": "RUNTIME_TURN_COMPLETED", "thread_id": "CHILD",
         "root_turn_id": "R-TURN", "turn_id": "C-TURN",
         "evidence_ref": "raw:child"},
        {"event": "RUNTIME_COLLAB_COMPLETED", "tool": "wait",
         "sender_thread_id": "ROOT", "turn_id": "R-TURN",
         "receiver_thread_ids": ["CHILD"],
         "receiver_states": {"CHILD": "completed"},
         "status": "completed", "evidence_ref": "raw:wait"},
        {"event": "RUNTIME_TURN_COMPLETED", "thread_id": "ROOT",
         "turn_id": "R-TURN", "evidence_ref": "raw:root"},
    ])
    dispatch = runtime.dispatch_specialist(
        root_thread_id="ROOT", role_profile_id="architect",
        agent_id="AR-2", prompt="task", timeout=10.0,
    )
    assert dispatch.child_input_texts == ()
    assert dispatch.child_input_evidence_ref is None



def test_dispatch_rejects_root_that_only_spawns_and_never_waits(
    tmp_path, monkeypatch
):
    """Regression: real smoke 2026-11-11 root final preceded child finish."""
    import pytest

    workspace, _, runtime = make_runtime(tmp_path)

    class FakeClient:
        request_id = 0

        def request(self, method, params, *, timeout):
            self.request_id += 1
            if method == "turn/start":
                return {"turn": {"id": "U-ROOT"}}
            if method == "thread/read":
                return {"thread": {
                    "id": "T-CHILD", "agentRole": "architect",
                    "parentThreadId": "T-ROOT",
                }}
            raise AssertionError(method)

        def wait_for(self, predicate, *, timeout):
            return {
                "method": "turn/completed",
                "params": {"threadId": "T-ROOT", "turn": {
                    "id": "U-ROOT", "items": [
                        {"type": "agentMessage", "phase": "final_answer",
                         "text": "spawned"},
                    ],
                }},
            }

    runtime.client = FakeClient()
    monkeypatch.setattr(runtime, "_response_evidence_ref",
                        lambda request_id: f"raw:{request_id}")
    events = [
        {"event": "RUNTIME_COLLAB_COMPLETED",
         "tool": "spawnAgent", "sender_thread_id": "T-ROOT",
         "turn_id": "U-ROOT", "call_id": "C1",
         "receiver_thread_ids": ["T-CHILD"], "status": "completed",
         "evidence_ref": "raw:spawn"},
        {"event": "RUNTIME_TURN_STARTED", "thread_id": "T-CHILD",
         "root_turn_id": "U-ROOT", "turn_id": "U-CHILD",
         "evidence_ref": "raw:child-start"},
        {"event": "RUNTIME_TURN_COMPLETED", "thread_id": "T-ROOT",
         "turn_id": "U-ROOT", "evidence_ref": "raw:root"},
    ]
    monkeypatch.setattr(runtime, "normalized_runtime_events", lambda: events)
    monkeypatch.setattr("core_v1.runtime.time.sleep", lambda _: None)
    # The root's final answer is not a proxy for child completion.
    with pytest.raises(RuntimeError, match="without observable child completion"):
        runtime.dispatch_specialist(
            root_thread_id="T-ROOT", role_profile_id="architect",
            agent_id="AR-SMOKE", prompt="task", timeout=0.01,
        )


def test_dispatch_rejects_missing_wait_or_nonfinal_wait(
    tmp_path, monkeypatch
):
    """Do not turn a completed spawn into a semantic PROVIDE_RESULT."""
    import pytest

    workspace, _, runtime = make_runtime(tmp_path)
    class Client:
        request_id = 0
        def request(self, method, params, *, timeout):
            self.request_id += 1
            if method == "turn/start":
                return {"turn": {"id": "U-ROOT"}}
            return {"thread": {
                "id": "T-CHILD", "agentRole": "architect",
                "parentThreadId": "T-ROOT",
            }}
        def wait_for(self, predicate, *, timeout):
            return {"method": "turn/completed", "params": {
                "threadId": "T-ROOT", "turn": {
                    "id": "U-ROOT", "items": [{
                        "type": "agentMessage", "phase": "final_answer",
                        "text": "done",
                    }],
                },
            }}
    runtime.client = Client()
    monkeypatch.setattr(runtime, "_response_evidence_ref",
                        lambda rid: f"raw:{rid}")
    base = [
        {"event": "RUNTIME_COLLAB_COMPLETED", "tool": "spawnAgent",
         "sender_thread_id": "T-ROOT", "turn_id": "U-ROOT",
         "call_id": "CALL-1", "receiver_thread_ids": ["T-CHILD"],
         "evidence_ref": "raw:spawn"},
        {"event": "RUNTIME_TURN_STARTED", "thread_id": "T-CHILD",
         "root_turn_id": "U-ROOT", "evidence_ref": "raw:start"},
        {"event": "RUNTIME_TURN_COMPLETED", "thread_id": "T-CHILD",
         "turn_id": "U-CHILD", "root_turn_id": "U-ROOT",
         "evidence_ref": "raw:child"},
        {"event": "RUNTIME_TURN_COMPLETED", "thread_id": "T-ROOT",
         "turn_id": "U-ROOT", "evidence_ref": "raw:root"},
    ]
    monkeypatch.setattr(runtime, "normalized_runtime_events", lambda: base)
    with pytest.raises(RuntimeError, match="did not perform an observable wait_agent"):
        runtime.dispatch_specialist(
            root_thread_id="T-ROOT", role_profile_id="architect",
            agent_id="AR-1", prompt="task", timeout=0.01,
        )

    wait_timeout = {"event": "RUNTIME_COLLAB_COMPLETED", "tool": "wait",
        "sender_thread_id": "T-ROOT", "turn_id": "U-ROOT",
        "status": "completed", "receiver_thread_ids": ["T-CHILD"],
        "receiver_states": {"T-CHILD": "running"},
        "evidence_ref": "raw:wait"}
    monkeypatch.setattr(runtime, "normalized_runtime_events",
                        lambda: base[:-1] + [wait_timeout, base[-1]])
    # Reuse the same bound logical child in this synthetic retry.
    with pytest.raises(RuntimeError, match="did not report a completed specialist"):
        runtime.dispatch_specialist(
            root_thread_id="T-ROOT", role_profile_id="architect",
            agent_id="AR-1", prompt="task", timeout=0.01,
        )

    # A native wait tool-call can report "completed" but contain no
    # terminal receiver status when it timed out. Never count as a join.
    empty_wait = {**wait_timeout, "receiver_states": {}}
    monkeypatch.setattr(runtime, "normalized_runtime_events",
                        lambda: base[:-1] + [empty_wait, base[-1]])
    with pytest.raises(RuntimeError, match="timed out"):
        runtime.dispatch_specialist(
            root_thread_id="T-ROOT", role_profile_id="architect",
            agent_id="AR-1", prompt="task", timeout=0.01,
        )


def test_waiting_for_second_specialist_with_single_slot_is_serial(
    tmp_path, monkeypatch
):
    """Sequential roles may reuse the one slot only after close_agent."""
    workspace, _, runtime = make_runtime(tmp_path)
    role_calls = []

    class Client:
        request_id = 0
        def request(self, method, params, *, timeout):
            self.request_id += 1
            if method == "turn/start":
                return {"turn": {"id": f"ROOT-{self.request_id}"}}
            return {"thread": {
                "id": self.child_id, "agentRole": self.role,
                "parentThreadId": "T-ROOT",
            }}
        def wait_for(self, predicate, *, timeout):
            return {"method": "turn/completed", "params": {
                "threadId": "T-ROOT", "turn": {"id": self.root_turn,
                    "items": [{"type": "agentMessage",
                               "phase": "final_answer", "text": "done"}]},
            }}
    client = Client()
    runtime.client = client
    monkeypatch.setattr(runtime, "_response_evidence_ref",
                        lambda rid: f"raw:{rid}")
    def make_events(root, child):
        return [
            {"event": "RUNTIME_COLLAB_COMPLETED", "tool": "spawnAgent",
             "sender_thread_id": "T-ROOT", "turn_id": root,
             "call_id": "SPAWN-" + root, "status": "completed",
             "receiver_thread_ids": [child], "evidence_ref": "raw:spawn"},
            {"event": "RUNTIME_TURN_STARTED", "thread_id": child,
             "root_turn_id": root, "evidence_ref": "raw:child-start"},
            {"event": "RUNTIME_TURN_COMPLETED", "thread_id": child,
             "root_turn_id": root, "turn_id": "CHILD-" + root,
             "evidence_ref": "raw:child"},
            {"event": "RUNTIME_COLLAB_COMPLETED", "tool": "wait",
             "sender_thread_id": "T-ROOT", "turn_id": root,
             "status": "completed", "receiver_thread_ids": [child],
             "receiver_states": {child: "completed"},
             "evidence_ref": "raw:wait"},
            {"event": "RUNTIME_TURN_COMPLETED", "thread_id": "T-ROOT",
             "turn_id": root, "evidence_ref": "raw:root"},
        ]
    for role, child in (("architect", "T-AR"), ("verifier", "T-VR")):
        client.child_id = child
        client.role = role
        client.root_turn = f"ROOT-{client.request_id + 1}"
        monkeypatch.setattr(runtime, "normalized_runtime_events",
                            lambda root=client.root_turn, child=child: make_events(root, child))
        dispatch = runtime.dispatch_specialist(
            root_thread_id="T-ROOT", role_profile_id=role,
            agent_id=f"AG-{role}", prompt="task", timeout=10,
        )
        role_calls.append(dispatch.child_close_evidence_ref)
    assert role_calls == [None, None]



def test_dispatch_rejects_child_completion_recorded_after_root_final(
    tmp_path, monkeypatch
):
    """A late child cannot retroactively authorize a completed Handoff."""
    import pytest

    _, _, runtime = make_runtime(tmp_path)

    class Client:
        request_id = 0
        def request(self, method, params, *, timeout):
            self.request_id += 1
            if method == "turn/start":
                return {"turn": {"id": "U-ROOT"}}
            if params.get("includeTurns") is False:
                return {"thread": {
                    "id": "T-CHILD", "agentRole": "architect",
                    "parentThreadId": "T-ROOT",
                }}
            return {"thread": {"id": "T-CHILD", "turns": []}}
        def wait_for(self, predicate, *, timeout):
            return {"method": "turn/completed", "params": {
                "threadId": "T-ROOT", "turn": {
                    "id": "U-ROOT", "items": [
                        {"type": "agentMessage",
                         "phase": "final_answer", "text": "done"},
                    ],
                },
            }}

    runtime.client = Client()
    monkeypatch.setattr(runtime, "_response_evidence_ref", lambda rid: f"raw:rpc:{rid}")
    events = [
        {"event": "RUNTIME_COLLAB_COMPLETED", "tool": "spawnAgent",
         "sender_thread_id": "T-ROOT", "turn_id": "U-ROOT",
         "call_id": "CALL", "receiver_thread_ids": ["T-CHILD"],
         "status": "completed", "evidence_ref": "raw:spawn"},
        {"event": "RUNTIME_TURN_STARTED", "thread_id": "T-CHILD",
         "root_turn_id": "U-ROOT", "evidence_ref": "raw:started"},
        {"event": "RUNTIME_COLLAB_COMPLETED", "tool": "wait",
         "sender_thread_id": "T-ROOT", "turn_id": "U-ROOT",
         "receiver_thread_ids": ["T-CHILD"],
         "receiver_states": {"T-CHILD": "completed"},
         "status": "completed", "evidence_ref": "raw:wait"},
        {"event": "RUNTIME_TURN_COMPLETED", "thread_id": "T-CHILD",
         "root_turn_id": "U-ROOT", "turn_id": "U-CHILD",
         "evidence_ref": "raw:child"},
        {"event": "RUNTIME_TURN_COMPLETED", "thread_id": "T-ROOT",
         "turn_id": "U-ROOT", "evidence_ref": "raw:root"},
    ]
    monkeypatch.setattr(runtime, "normalized_runtime_events", lambda: events)
    # The semantic event list can be stale/replayed; raw capture order
    # is the independent evidence about which completion happened first.
    monkeypatch.setattr(runtime, "_raw_rows", lambda: [
        {"evidence_ref": ref}
        for ref in (
            "raw:spawn", "raw:started", "raw:wait",
            "raw:root", "raw:child",
        )
    ])
    with pytest.raises(RuntimeError, match="specialist completed after"):
        runtime.dispatch_specialist(
            root_thread_id="T-ROOT", role_profile_id="architect",
            agent_id="AR-LATE", prompt="task", timeout=5,
        )



def test_native_cleanup_runs_only_after_child_read_and_preserves_close_evidence(
    tmp_path, monkeypatch,
):
    """V1 close happens in a second root turn, after native input capture."""
    _, _, runtime = make_runtime(tmp_path)

    class Client:
        request_id = 0
        def __init__(self):
            self.calls = []
        def request(self, method, params, *, timeout):
            self.request_id += 1
            self.calls.append((method, params))
            assert method == "turn/start"
            return {"turn": {"id": "U-CLEANUP"}}
        def wait_for(self, predicate, *, timeout):
            completed = {"method": "turn/completed", "params": {
                "threadId": "T-ROOT", "turn": {"id": "U-CLEANUP"}
            }}
            assert predicate(completed)
            return completed

    client = Client()
    runtime.client = client
    monkeypatch.setattr(runtime, "normalized_runtime_events", lambda: [
        {"event": "RUNTIME_COLLAB_COMPLETED",
         "tool": "closeAgent", "sender_thread_id": "T-ROOT",
         "turn_id": "U-CLEANUP", "receiver_thread_ids": ["T-CHILD"],
         "status": "completed", "evidence_ref": "raw:close:after-read"}
    ])
    value = runtime._close_specialist_after_observation(
        root_thread_id="T-ROOT", child_thread_id="T-CHILD", timeout=10,
    )
    assert value == "raw:close:after-read"
    assert "close_agent" in client.calls[0][1]["input"][0]["text"]
    assert "T-CHILD" in client.calls[0][1]["input"][0]["text"]


def test_native_cleanup_does_not_invent_close_when_tool_unavailable(
    tmp_path, monkeypatch,
):
    _, _, runtime = make_runtime(tmp_path)
    class Client:
        request_id = 0
        def request(self, method, params, *, timeout):
            return {"turn": {"id": "U-CLEANUP"}}
        def wait_for(self, predicate, *, timeout):
            return {"method": "turn/completed", "params": {
                "threadId": "ROOT", "turn": {"id": "U-CLEANUP"}
            }}
    runtime.client = Client()
    monkeypatch.setattr(runtime, "normalized_runtime_events", lambda: [])
    assert runtime._close_specialist_after_observation(
        root_thread_id="ROOT", child_thread_id="CHILD", timeout=5,
    ) is None


def test_premature_close_rejected_in_dispatch(tmp_path, monkeypatch):
    """Prevent recurrence of live 'thread not loaded' after early close."""
    import pytest
    _, _, runtime = make_runtime(tmp_path)

    class Client:
        request_id = 0
        def request(self, method, params, *, timeout):
            self.request_id += 1
            if method == "turn/start":
                return {"turn": {"id": "ROOT-TURN"}}
            if params.get("includeTurns") is False:
                # Even when a provider still exposes closed thread metadata,
                # the root's early close must not be accepted.
                return {"thread": {
                    "id": "CHILD", "agentRole": "architect",
                    "parentThreadId": "ROOT",
                }}
            raise AssertionError("Do not read closed child history")
        def wait_for(self, predicate, *, timeout):
            return {"method": "turn/completed", "params": {
                "threadId": "ROOT", "turn": {
                    "id": "ROOT-TURN", "items": [
                        {"type": "agentMessage", "phase": "final_answer",
                         "text": "done"}
                    ],
                },
            }}

    runtime.client = Client()
    monkeypatch.setattr(runtime, "_response_evidence_ref", lambda n: f"raw:{n}")
    events = [
        {"event": "RUNTIME_COLLAB_COMPLETED", "tool": "spawnAgent",
         "sender_thread_id": "ROOT", "turn_id": "ROOT-TURN",
         "call_id": "S", "receiver_thread_ids": ["CHILD"],
         "evidence_ref": "raw:spawn"},
        {"event": "RUNTIME_TURN_STARTED", "thread_id": "CHILD",
         "root_turn_id": "ROOT-TURN", "evidence_ref": "raw:start"},
        {"event": "RUNTIME_TURN_COMPLETED", "thread_id": "CHILD",
         "root_turn_id": "ROOT-TURN", "turn_id": "CHILD-TURN",
         "evidence_ref": "raw:child"},
        {"event": "RUNTIME_COLLAB_COMPLETED", "tool": "wait",
         "sender_thread_id": "ROOT", "turn_id": "ROOT-TURN",
         "receiver_thread_ids": ["CHILD"],
         "receiver_states": {"CHILD": "completed"},
         "status": "completed", "evidence_ref": "raw:wait"},
        {"event": "RUNTIME_COLLAB_COMPLETED", "tool": "closeAgent",
         "sender_thread_id": "ROOT", "turn_id": "ROOT-TURN",
         "receiver_thread_ids": ["CHILD"],
         "status": "completed", "evidence_ref": "raw:close"},
        {"event": "RUNTIME_TURN_COMPLETED", "thread_id": "ROOT",
         "turn_id": "ROOT-TURN", "evidence_ref": "raw:root"},
    ]
    monkeypatch.setattr(runtime, "normalized_runtime_events", lambda: events)
    with pytest.raises(RuntimeError, match="closed the specialist before"):
        runtime.dispatch_specialist(
            root_thread_id="ROOT", role_profile_id="architect",
            agent_id="AR", prompt="task", timeout=5,
        )



def test_dispatch_captures_native_child_input_before_v1_cleanup_closes_thread(
    tmp_path, monkeypatch,
):
    """Live regression: thread/read fails with 'thread not loaded' AFTER close.

    The control plane must read both child metadata and full turn first,
    then ask the Orchestrator to close the one-slot V1 specialist.
    """
    from core_v1.input_observability import completed_child_input_texts

    _, _, runtime = make_runtime(tmp_path)
    input_text = (
        "Specification sentinel 12345678; complete artifact before cleanup"
    )

    class NativeV1:
        request_id = 0
        closed = False
        def __init__(self):
            self.calls = []
            self.turns = 0
            self.full_read_complete = False

        def request(self, method, params, *, timeout):
            self.request_id += 1
            self.calls.append(method)
            if method == "turn/start":
                self.turns += 1
                if self.turns == 1:
                    assert "Do NOT call close_agent" in params["input"][0]["text"]
                    return {"turn": {"id": "DELEGATION"}}
                assert self.full_read_complete
                assert "close_agent" in params["input"][0]["text"]
                self.closed = True
                return {"turn": {"id": "CLEANUP"}}
            if method == "thread/read":
                if self.closed:
                    raise RuntimeError({
                        "code": -32600, "message": "thread not loaded: CHILD"
                    })
                if params["includeTurns"] is False:
                    return {"thread": {
                        "id": "CHILD", "agentRole": "architect",
                        "parentThreadId": "ROOT",
                    }}
                assert params["includeTurns"] is True
                self.full_read_complete = True
                return {"thread": {"id": "CHILD", "turns": [{
                    "id": "CHILD-TURN", "status": "completed",
                    "items": [{
                        "type": "userMessage", "content": [
                            {"type": "text", "text": input_text}
                        ]
                    }],
                }]}}
            raise AssertionError(method)

        def wait_for(self, predicate, *, timeout):
            name = "DELEGATION" if self.turns == 1 else "CLEANUP"
            result = {"method": "turn/completed", "params": {
                "threadId": "ROOT", "turn": {
                    "id": name, "items": [{
                        "type": "agentMessage",
                        "phase": "final_answer",
                        "text": "specialist finished" if self.turns == 1 else "closed",
                    }],
                },
            }}
            assert predicate(result)
            return result

    client = NativeV1()
    runtime.client = client
    monkeypatch.setattr(runtime, "_response_evidence_ref",
                        lambda rid: f"raw:rpc:{rid}")

    deleg = [
        {"event": "RUNTIME_COLLAB_COMPLETED",
         "tool": "spawnAgent", "sender_thread_id": "ROOT",
         "turn_id": "DELEGATION", "call_id": "SPAWN",
         "receiver_thread_ids": ["CHILD"], "status": "completed",
         "evidence_ref": "raw:spawn"},
        {"event": "RUNTIME_TURN_STARTED", "thread_id": "CHILD",
         "turn_id": "CHILD-TURN", "root_turn_id": "DELEGATION",
         "evidence_ref": "raw:started"},
        {"event": "RUNTIME_TURN_COMPLETED", "thread_id": "CHILD",
         "turn_id": "CHILD-TURN", "root_turn_id": "DELEGATION",
         "evidence_ref": "raw:child-completed"},
        {"event": "RUNTIME_COLLAB_COMPLETED", "tool": "wait",
         "sender_thread_id": "ROOT", "turn_id": "DELEGATION",
         "receiver_thread_ids": ["CHILD"],
         "receiver_states": {"CHILD": "completed"},
         "status": "completed", "evidence_ref": "raw:wait"},
        {"event": "RUNTIME_TURN_COMPLETED", "thread_id": "ROOT",
         "turn_id": "DELEGATION", "evidence_ref": "raw:root-completed"},
    ]
    def normalized():
        if client.closed:
            return deleg + [
                {"event": "RUNTIME_COLLAB_COMPLETED",
                 "tool": "closeAgent", "sender_thread_id": "ROOT",
                 "turn_id": "CLEANUP",
                 "receiver_thread_ids": ["CHILD"],
                 "status": "completed", "evidence_ref": "raw:close"},
            ]
        return deleg
    monkeypatch.setattr(runtime, "normalized_runtime_events", normalized)

    dispatch = runtime.dispatch_specialist(
        root_thread_id="ROOT", role_profile_id="architect",
        agent_id="AR", prompt="delegation", timeout=10,
    )
    assert dispatch.root_final_text == "specialist finished"
    assert dispatch.child_input_texts == (input_text,)
    assert dispatch.child_close_evidence_ref == "raw:close"
    assert client.calls == [
        "turn/start", "thread/read", "thread/read", "turn/start",
    ]
    assert client.closed



def test_start_root_is_durable_by_default_to_enable_child_input_history(
    tmp_path, monkeypatch
):
    """Ephemeral roots made the live CC01 smoke impossible on Codex 0.166.0."""
    workspace, _, runtime = make_runtime(tmp_path)

    class Client:
        request_id = 0

        def __init__(self):
            self.params = []

        def request(self, method, params, *, timeout=120.0):
            assert method == "thread/start"
            self.request_id += 1
            self.params.append(params)
            return {"thread": {
                "id": "ROOT", "sessionId": "ROOT",
                "ephemeral": params["ephemeral"],
                "cwd": str(tmp_path),
            }}

    client = Client()
    runtime.client = client
    monkeypatch.setattr(
        runtime, "_response_evidence_ref", lambda request_id: f"raw:{request_id}"
    )
    root = runtime.start_root(agent_id="A:OBS:OR")
    assert root.thread["ephemeral"] is False
    assert client.params == [{
        "cwd": str(workspace.root),
        "ephemeral": False,
    }]
    assert workspace.bindings.get("ROOT").role_profile_id == "orchestrator"


def test_dispatch_exposes_final_child_message_separately_from_root(
    tmp_path, monkeypatch
):
    workspace, _, runtime = make_runtime(tmp_path)

    class Client:
        request_id = 0
        def request(self, method, params, *, timeout):
            self.request_id += 1
            if method == "turn/start":
                return {"turn": {"id": "ROOT-TURN"}}
            if params.get("includeTurns") is False:
                return {"thread": {
                    "id": "CHILD", "agentRole": "architect",
                    "parentThreadId": "ROOT",
                }}
            return {"thread": {"id": "CHILD", "turns": [{
                "id": "CHILD-TURN",
                "items": [{
                    "type": "agentMessage", "phase": "final_answer",
                    "text": '{"artifact_id":"Plan:username","artifact_type":"TechnicalPlan"}',
                }],
            }]}}

        def wait_for(self, predicate, *, timeout):
            return {"method": "turn/completed", "params": {
                "threadId": "ROOT", "turn": {"id": "ROOT-TURN", "items": [
                    {"type": "agentMessage", "phase": "final_answer",
                     "text": '{"s02_request":{"status":"PENDING"}}'},
                ],
            }}}

    runtime.client = Client()
    monkeypatch.setattr(runtime, "_response_evidence_ref", lambda rid: f"raw:{rid}")
    events = [
        {"event": "RUNTIME_COLLAB_COMPLETED", "tool": "spawnAgent",
         "sender_thread_id": "ROOT", "turn_id": "ROOT-TURN", "call_id": "SPAWN",
         "receiver_thread_ids": ["CHILD"], "status": "completed", "evidence_ref": "raw:spawn"},
        {"event": "RUNTIME_TURN_STARTED", "thread_id": "CHILD",
         "root_turn_id": "ROOT-TURN", "evidence_ref": "raw:started"},
        {"event": "RUNTIME_TURN_COMPLETED", "thread_id": "CHILD",
         "root_turn_id": "ROOT-TURN", "turn_id": "CHILD-TURN", "evidence_ref": "raw:child"},
        {"event": "RUNTIME_COLLAB_COMPLETED", "tool": "wait",
         "sender_thread_id": "ROOT", "turn_id": "ROOT-TURN",
         "receiver_thread_ids": ["CHILD"], "receiver_states": {"CHILD": "completed"},
         "status": "completed", "evidence_ref": "raw:wait"},
        {"event": "RUNTIME_TURN_COMPLETED", "thread_id": "ROOT",
         "turn_id": "ROOT-TURN", "evidence_ref": "raw:root"},
    ]
    monkeypatch.setattr(runtime, "normalized_runtime_events", lambda: events)
    dispatch = runtime.dispatch_specialist(
        root_thread_id="ROOT", role_profile_id="architect", agent_id="A:ARCH",
        prompt="task", timeout=10,
    )
    assert '"artifact_id":"Plan:username"' in dispatch.child_final_text
    assert dispatch.child_final_evidence_ref == "raw:3"
    assert dispatch.root_final_text != dispatch.child_final_text


def test_start_root_ephemeral_remains_explicitly_configurable(
    tmp_path, monkeypatch
):
    """An opt-in in-memory thread is allowed, but not a native INPUT proof."""
    _, _, runtime = make_runtime(tmp_path)

    class Client:
        request_id = 0
        def request(self, method, params, *, timeout=120.0):
            assert method == "thread/start"
            self.request_id += 1
            assert params["ephemeral"] is True
            return {"thread": {
                "id": "ROOT-EPHEMERAL",
                "sessionId": "ROOT-EPHEMERAL",
                "ephemeral": True,
            }}

    runtime.client = Client()
    monkeypatch.setattr(runtime, "_response_evidence_ref", lambda rid: f"raw:{rid}")
    root = runtime.start_root(agent_id="A:EPH:OR", ephemeral=True)
    assert root.thread["ephemeral"] is True
    assert root.thread_id == "ROOT-EPHEMERAL"
