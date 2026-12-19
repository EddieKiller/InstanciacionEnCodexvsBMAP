from __future__ import annotations

import json
from pathlib import Path

import pytest

from core_v1.observational_runner import ObservationalRunner, initial_request
from core_v1.run import RunWorkspace
from core_v1.storage import append_jsonl, read_jsonl


class FakeAppServer:
    def __init__(
        self,
        *,
        turn_status: str = "completed",
        fail_at: str | None = None,
        exit_code: int = 0,
    ) -> None:
        self.turn_status = turn_status
        self.fail_at = fail_at
        self.exit_code = exit_code
        self.calls: list[tuple[str, dict]] = []
        self.request_id = 0
        self.stopped = 0
        self.started = 0
        self.initialized = 0

    def start(self) -> None:
        self.started += 1

    def initialize(self) -> dict:
        self.initialized += 1
        return {}

    def request(self, method: str, params: dict, *, timeout: float) -> dict:
        self.request_id += 1
        self.calls.append((method, params))
        if method == self.fail_at:
            raise TimeoutError(f"synthetic {method} timeout")
        if method == "thread/start":
            return {"thread": {"id": "thr_root", "sessionId": "session_1"}}
        if method == "turn/start":
            return {"turn": {"id": "turn_root"}}
        raise AssertionError(f"unexpected RPC: {method}")

    def wait_for(self, predicate, *, timeout: float) -> dict:
        if self.fail_at == "wait_for":
            raise TimeoutError("synthetic turn timeout")
        message = {
            "method": "turn/completed",
            "params": {
                "threadId": "thr_root",
                "turn": {"id": "turn_root", "status": self.turn_status},
            },
        }
        assert predicate(message)
        return message

    def stop(self) -> int:
        self.stopped += 1
        return self.exit_code


class ChildAppServer(FakeAppServer):
    def __init__(self, *, child_status="completed", read_error=None, native_thread_status=None):
        super().__init__()
        self.child_status = child_status
        self.read_error = read_error
        self.native_thread_status = native_thread_status

    def read_thread(self, thread_id: str, *, include_turns=False, timeout=30):
        self.calls.append(("thread/read", {
            "threadId": thread_id,
            "includeTurns": include_turns,
        }))
        if self.read_error:
            raise RuntimeError(self.read_error)
        thread = {"thread": {
                "id": thread_id,
                "agentRole": "decomposer",
                "parentThreadId": "thr_root",
            }}
        if self.native_thread_status is not None:
            thread["thread"]["status"] = self.native_thread_status
        return thread


def seed_child_evidence(
    workspace: RunWorkspace,
    *,
    thread_status="idle",
    turn_status="completed",
):
    child = "thr_child"
    append_jsonl(workspace.raw_events_path, {
        "evidence_ref": "raw:fixture:child-start",
        "direction": "server_to_client",
        "captured_at": "2026-01-01T00:00:00Z",
        "payload": {
            "method": "item/completed",
            "params": {
                "threadId": "thr_root",
                "turnId": "turn_root",
                "item": {
                "id": "spawn-1",
                "type": "collabAgentToolCall",
                "tool": "spawnAgent",
                "status": "completed",
                "receiverThreadIds": [child],
                },
            },
        },
    })
    append_jsonl(workspace.raw_events_path, {
        "evidence_ref": "raw:fixture:child-status",
        "direction": "server_to_client",
        "captured_at": "2026-01-01T00:00:01Z",
        "payload": {
            "method": "thread/status/changed",
            "params": {"threadId": child, "status": {"type": thread_status}},
        },
    })
    if turn_status != "unknown":
        append_jsonl(workspace.raw_events_path, {
            "evidence_ref": "raw:fixture:child-turn-start",
            "direction": "server_to_client",
            "captured_at": "2026-01-01T00:00:02Z",
            "payload": {
                "method": "turn/started",
                "params": {
                    "threadId": child,
                    "turn": {"id": "turn_child", "status": "inProgress"},
                },
            },
        })
    if turn_status in {"completed", "failed", "interrupted"}:
        append_jsonl(workspace.raw_events_path, {
            "evidence_ref": "raw:fixture:child-turn-completed",
            "direction": "server_to_client",
            "captured_at": "2026-01-01T00:00:03Z",
            "payload": {
                "method": "turn/completed",
                "params": {
                    "threadId": child,
                    "turn": {"id": "turn_child", "status": turn_status},
                },
            },
        })


@pytest.fixture
def workspace(tmp_path: Path) -> RunWorkspace:
    ws = RunWorkspace(tmp_path / "framework", "F1-SMOKE")
    ws.initialize({
        "run_id": ws.run_id,
        "repository": "owner/target",
        "base_sha": "f" * 40,
    })
    return ws


def test_minimal_root_turn_does_not_require_spawn_or_preselect_roles(
    workspace: RunWorkspace,
    tmp_path: Path,
) -> None:
    client = FakeAppServer()
    result = ObservationalRunner(workspace=workspace, client=client).execute(
        statement="Repair the login handler.",
        target_repo=tmp_path / "target",
        timeout=5,
    )
    assert result.technical_status == "TURN_COMPLETED"
    assert result.root_thread_id == "thr_root"
    assert client.started == client.initialized == client.stopped == 1
    assert [method for method, _ in client.calls] == ["thread/start", "turn/start"]
    root_params, turn_params = client.calls[0][1], client.calls[1][1]
    assert root_params["ephemeral"] is False
    assert root_params["cwd"] == str((tmp_path / "target").resolve())
    assert turn_params["cwd"] == str((tmp_path / "target").resolve())
    assert "Repair the login handler." in turn_params["input"][0]["text"]
    assert "spawn exactly" not in turn_params["input"][0]["text"]
    assert "Decomposer" not in turn_params["input"][0]["text"]
    assert workspace.bindings.get("thr_root").role_profile_id == "orchestrator"
    events = workspace.events.read()
    assert not any(row["event"] in {"HANDOFF_CREATED", "GATE_REQUESTED", "RUN_COMPLETED"} for row in events)
    status = json.loads(workspace.status_path.read_text())
    assert status["technical_status"] == "TURN_COMPLETED"


def test_failure_is_preserved_without_semantic_repair(
    workspace: RunWorkspace,
    tmp_path: Path,
) -> None:
    append_jsonl(workspace.raw_events_path, {
        "evidence_ref": "raw:fixture:1",
        "direction": "server_to_client",
        "captured_at": "2026-01-01T00:00:00Z",
        "payload": {"method": "item/completed", "params": {"item": {"type": "collabAgentToolCall"}}},
    })
    client = FakeAppServer(fail_at="wait_for")
    result = ObservationalRunner(workspace=workspace, client=client).execute(
        statement="A synthetic task", target_repo=tmp_path, timeout=1,
    )
    assert result.technical_status == "TECHNICAL_ERROR"
    assert "TimeoutError" in result.error
    assert client.stopped == 1
    assert len(read_jsonl(workspace.raw_events_path)) == 1
    assert workspace.events.read()[-1]["event"] == "OBSERVATIONAL_EXECUTION_STOPPED"


@pytest.mark.parametrize(
    ("turn_status", "expected"),
    [("completed", "TURN_COMPLETED"), ("failed", "TURN_NOT_COMPLETED"), ("interrupted", "TURN_NOT_COMPLETED")],
)
def test_terminal_outcome_does_not_depend_on_conformance(
    workspace: RunWorkspace,
    tmp_path: Path,
    turn_status: str,
    expected: str,
) -> None:
    result = ObservationalRunner(
        workspace=workspace, client=FakeAppServer(turn_status=turn_status),
    ).execute(statement="Do the work", target_repo=tmp_path, timeout=2)
    assert result.technical_status == expected
    assert not any(row["event"] == "RUN_COMPLETED" for row in workspace.events.read())


def test_transport_failure_retains_run_manifest(
    workspace: RunWorkspace,
    tmp_path: Path,
) -> None:
    client = FakeAppServer(fail_at="thread/start")
    result = ObservationalRunner(workspace=workspace, client=client).execute(
        statement="Task", target_repo=tmp_path, timeout=2,
    )
    assert result.technical_status == "TECHNICAL_ERROR"
    assert result.root_thread_id is None
    assert workspace.manifest_path.is_file()
    assert workspace.status_path.is_file()


def test_process_error_is_distinct_from_semantic_conformance(
    workspace: RunWorkspace,
    tmp_path: Path,
) -> None:
    result = ObservationalRunner(
        workspace=workspace, client=FakeAppServer(exit_code=7),
    ).execute(statement="Task", target_repo=tmp_path, timeout=2)
    assert result.technical_status == "PROCESS_ERROR"
    assert result.app_server_exit_code == 7


def test_request_requires_a_nonempty_objective(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="statement"):
        initial_request(
            statement="  ",
            target_repo=tmp_path,
            repository="owner/target",
            base_sha="f" * 40,
        )


def test_runner_observes_completed_child_metadata(workspace, tmp_path):
    seed_child_evidence(workspace)
    client = ChildAppServer()

    result = ObservationalRunner(workspace=workspace, client=client).execute(
        statement="Inspect the module.", target_repo=tmp_path, timeout=2,
    )

    assert result.technical_status == "TURN_COMPLETED"
    assert result.capture_status == "CAPTURE_FINALIZED"
    assert result.observed_children[0]["thread_id"] == "thr_child"
    assert result.observed_children[0]["agent_role"] == "decomposer"
    assert result.metadata_recovery_errors == ()
    assert result.active_or_unresolved_children == ()
    assert result.observed_children[0]["thread_status"] == "idle"
    assert result.observed_children[0]["turn_status"] == "completed"
    assert result.observed_children[0]["lifecycle_status"] == "completed"
    assert result.observed_children[0]["spawn_evidence_ref"] == "raw:fixture:child-start"


def test_runner_preserves_unresolved_child_on_thread_read_failure(workspace, tmp_path):
    seed_child_evidence(workspace, thread_status="active", turn_status="inProgress")
    client = ChildAppServer(read_error="thread unavailable")

    result = ObservationalRunner(workspace=workspace, client=client).execute(
        statement="Inspect the module.", target_repo=tmp_path, timeout=2,
    )

    assert result.technical_status == "TURN_COMPLETED"
    assert result.capture_status == "CAPTURE_INCOMPLETE"
    assert len(result.observed_children) == 1
    assert result.observed_children[0]["thread_id"] == "thr_child"
    assert result.observed_children[0]["metadata_recovery"] == "FAILED"
    assert result.observed_children[0]["agent_role"] is None
    assert result.active_or_unresolved_children == ("thr_child",)
    assert "thread unavailable" in result.metadata_recovery_errors[0]["error"]


def test_runner_distinguishes_active_child_from_completed_turn(workspace, tmp_path):
    seed_child_evidence(workspace, thread_status="active", turn_status="inProgress")
    result = ObservationalRunner(workspace=workspace, client=ChildAppServer()).execute(
        statement="Inspect the module.", target_repo=tmp_path, timeout=2,
    )

    observed = result.observed_children[0]
    assert observed["thread_status"] == "active"
    assert observed["turn_status"] == "inProgress"
    assert observed["lifecycle_status"] == "ACTIVE"


def test_runner_preserves_completed_turn_when_new_turn_is_active(workspace, tmp_path):
    seed_child_evidence(workspace)
    append_jsonl(workspace.raw_events_path, {
        "evidence_ref": "raw:fixture:child-turn-2-start",
        "direction": "server_to_client",
        "captured_at": "2026-01-01T00:00:04Z",
        "payload": {
            "method": "turn/started",
            "params": {
                "threadId": "thr_child",
                "turn": {"id": "turn_child_2", "status": "inProgress"},
            },
        },
    })
    result = ObservationalRunner(workspace=workspace, client=ChildAppServer()).execute(
        statement="Inspect the module.", target_repo=tmp_path, timeout=2,
    )

    observed = result.observed_children[0]
    assert observed["turn_id"] == "turn_child_2"
    assert observed["turn_status"] == "inProgress"
    assert observed["lifecycle_status"] == "ACTIVE"


def test_runner_uses_native_active_thread_status_without_turn_completion(workspace, tmp_path):
    seed_child_evidence(workspace, thread_status="active", turn_status="unknown")
    result = ObservationalRunner(
        workspace=workspace,
        client=ChildAppServer(native_thread_status="active"),
    ).execute(statement="Inspect the module.", target_repo=tmp_path, timeout=2)

    observed = result.observed_children[0]
    assert observed["thread_status"] == "active"
    assert observed["turn_status"] == "unknown"
    assert observed["lifecycle_status"] == "UNKNOWN"
    assert observed["thread_id"] in result.active_or_unresolved_children


def test_runner_interprets_native_thread_status_object(workspace, tmp_path):
    seed_child_evidence(workspace, thread_status="active", turn_status="inProgress")
    result = ObservationalRunner(
        workspace=workspace,
        client=ChildAppServer(native_thread_status={"type": "active", "activeFlags": []}),
    ).execute(statement="Inspect the module.", target_repo=tmp_path, timeout=2)

    observed = result.observed_children[0]
    assert observed["thread_status"] == "active"
    assert observed["thread_status_details"] == {"type": "active", "activeFlags": []}
    assert observed["turn_status"] == "inProgress"


def test_runner_keeps_terminal_turn_without_started_event(workspace, tmp_path):
    seed_child_evidence(workspace)
    rows = read_jsonl(workspace.raw_events_path)
    rows = [row for row in rows if row["payload"].get("method") != "turn/started"]
    workspace.raw_events_path.write_text(
        "".join(json.dumps(row) + "\n" for row in rows),
        encoding="utf-8",
    )
    result = ObservationalRunner(workspace=workspace, client=ChildAppServer()).execute(
        statement="Inspect the module.", target_repo=tmp_path, timeout=2,
    )

    observed = result.observed_children[0]
    assert observed["turn_id"] == "turn_child"
    assert observed["turn_status"] == "completed"
    assert observed["turn_evidence_refs"] == ("raw:fixture:child-turn-completed",)
    assert observed["lifecycle_status"] == "completed"


def test_runner_keeps_unknown_child_lifecycle_unknown(workspace, tmp_path):
    seed_child_evidence(workspace, thread_status="unknown", turn_status="unknown")
    result = ObservationalRunner(workspace=workspace, client=ChildAppServer()).execute(
        statement="Inspect the module.", target_repo=tmp_path, timeout=2,
    )

    assert result.observed_children[0]["lifecycle_status"] == "UNKNOWN"


def test_runner_rejects_mismatched_thread_read_identity(workspace, tmp_path):
    seed_child_evidence(workspace)

    class MismatchedChildServer(ChildAppServer):
        def read_thread(self, thread_id, *, include_turns=False, timeout=30):
            self.calls.append(("thread/read", {"threadId": thread_id}))
            return {"thread": {"id": "other-child", "agentRole": "decomposer"}}

    result = ObservationalRunner(
        workspace=workspace, client=MismatchedChildServer(),
    ).execute(statement="Inspect the module.", target_repo=tmp_path, timeout=2)

    assert result.capture_status == "CAPTURE_INCOMPLETE"
    assert "does not match child" in result.metadata_recovery_errors[0]["error"]


def test_child_history_recovery_requests_turns(workspace, tmp_path):
    seed_child_evidence(workspace)
    client = ChildAppServer()

    ObservationalRunner(workspace=workspace, client=client).execute(
        statement="Inspect the module.", target_repo=tmp_path, timeout=2,
    )

    reads = [params for method, params in client.calls if method == "thread/read"]
    assert reads == [{"threadId": "thr_child", "includeTurns": True}]


def test_initial_request_contains_no_observer_or_evaluator_instructions(tmp_path: Path) -> None:
    prompt = initial_request(
        statement="Inspect the requested module.",
        target_repo=tmp_path / "target",
        repository="local/example",
        base_sha="f" * 40,
    )
    assert "Inspect the requested module." in prompt
    assert f"Target checkout: {tmp_path / 'target'}" in prompt
    assert "Repository: local/example" in prompt
    assert "Frozen base SHA: " + "f" * 40 in prompt
    for forbidden in (
        "observational", "observer", "evaluator", "conformance",
        "python will not", "thread/read", "raw-appserver-events",
        "Orchestrator", "Decomposer", "spawn_agent", "Specification",
        "TaskList", "S01", "Gate", "approval",
    ):
        assert forbidden.lower() not in prompt.lower()


def test_agent_instruction_surfaces_do_not_contain_instrumentation_directives() -> None:
    root = Path(__file__).resolve().parents[1]
    surfaces = [root / "AGENTS.md"]
    surfaces.extend(sorted((root / ".codex" / "agents").glob("*.toml")))
    surfaces.extend(sorted((root / ".agents" / "skills").glob("*/SKILL.md")))
    assert len(surfaces) == 12  # root, six RoleProfiles, five Skills
    forbidden = (
        "thread/read",
        "observational execution",
        "the framework verifies",
        "framework schedules a separate",
        "raw app server events",
        "evidence and conformance",
        "c_d=s/(s+v)",
    )
    for surface in surfaces:
        content = surface.read_text(encoding="utf-8").lower()
        for phrase in forbidden:
            assert phrase not in content, f"{surface}: forbidden directive {phrase!r}"
