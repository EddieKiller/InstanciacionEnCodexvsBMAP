import pytest

from core_v1.thread_bindings import ThreadBindingRegistry


def test_bind_observed_specialist_uses_runtime_role_and_parent(tmp_path):
    registry = ThreadBindingRegistry(tmp_path / "bindings.jsonl")

    binding = registry.bind_observed_specialist(
        thread={
            "id": "T-child",
            "sessionId": "S-child",
            "parentThreadId": "T-root",
            "agentNickname": "Archimedes",
            "agentRole": "decomposer",
            "model": "gpt-5.6-luna",
            "reasoningEffort": "medium",
        },
        agent_id="agent-decomposer-1",
        expected_role_profile_id="decomposer",
        spawn_call_id="spawn-1",
        evidence_ref="raw:42",
        bound_at="2026-10-30T19:00:00+00:00",
    )

    assert binding.thread_id == "T-child"
    assert binding.session_id == "S-child"
    assert binding.agent_id == "agent-decomposer-1"
    assert binding.role_profile_id == "decomposer"
    assert binding.parent_thread_id == "T-root"
    assert binding.spawn_call_id == "spawn-1"
    assert binding.evidence_ref == "raw:42"


def test_bind_observed_specialist_rejects_role_mismatch(tmp_path):
    registry = ThreadBindingRegistry(tmp_path / "bindings.jsonl")

    with pytest.raises(ValueError, match="RoleProfile mismatch"):
        registry.bind_observed_specialist(
            thread={
                "id": "T-child",
                "parentThreadId": "T-root",
                "agentRole": "explorer",
            },
            agent_id="agent-decomposer-1",
            expected_role_profile_id="decomposer",
            spawn_call_id="spawn-1",
            evidence_ref="raw:42",
        )


def test_bind_observed_specialist_requires_parent_thread(tmp_path):
    registry = ThreadBindingRegistry(tmp_path / "bindings.jsonl")

    with pytest.raises(ValueError, match="parentThreadId"):
        registry.bind_observed_specialist(
            thread={
                "id": "T-child",
                "agentRole": "decomposer",
            },
            agent_id="agent-decomposer-1",
            expected_role_profile_id="decomposer",
            spawn_call_id="spawn-1",
            evidence_ref="raw:42",
        )


def test_bind_observed_specialist_rejects_missing_native_role(tmp_path):
    registry = ThreadBindingRegistry(tmp_path / "bindings.jsonl")

    with pytest.raises(ValueError, match="does not expose agentRole"):
        registry.bind_observed_specialist(
            thread={"id": "T-child", "parentThreadId": "T-root"},
            agent_id="agent-unknown-1",
            expected_role_profile_id="decomposer",
            spawn_call_id="spawn-1",
            evidence_ref="raw:42",
        )
