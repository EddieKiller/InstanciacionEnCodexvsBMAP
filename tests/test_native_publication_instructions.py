"""Regression for agent-owned direct filesystem publication instructions.

These are static assertions. Live Codex writable-sandbox behavior must be
verified separately; the presence of instructions cannot establish it.
"""
from pathlib import Path
import tomllib


ROOT = Path(__file__).resolve().parents[1]


def test_agent_instructions_specify_native_s01_publication() -> None:
    instructions = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    for expected in (
        "Native publication by Orchestrator",
        "native filesystem/shell tools",
        "HANDOFF_CREATED",
        "HANDOFF_STATUS_CHANGED",
        "ARTIFACT_PUBLISHED",
        "GATE_REQUESTED",
        "framework-events.jsonl",
        "artifacts.jsonl",
        "raw-appserver-events.jsonl",
        "Specification",
        "TaskList",
        "PENDING",
        "readOnly",
        "Fail closed",
    ):
        assert expected in instructions, expected
    assert "create_handoff" not in instructions
    assert "core_v1_publication" not in instructions
    assert "do not create a competing `events.jsonl`" in instructions.lower()


def test_decomposer_must_return_real_complete_outputs() -> None:
    with (ROOT / ".codex" / "agents" / "decomposer.toml").open("rb") as fh:
        instructions = tomllib.load(fh)["developer_instructions"]
    skill = (
        ROOT / ".agents" / "skills" / "specification-decomposition" / "SKILL.md"
    ).read_text(encoding="utf-8")
    assert "COMPLETE contents" in instructions
    assert "Orchestrator" in instructions
    assert "complete requirements are absent" in instructions
    assert "two clearly separated, complete logical artifacts" in skill
    assert "claim physical publication" in skill and "do not" in skill


def test_native_publication_has_no_agent_facing_mcp_dependency() -> None:
    with (ROOT / ".codex" / "config.toml").open("rb") as fh:
        cfg = tomllib.load(fh)
    assert "mcp_servers" not in cfg
    assert cfg["sandbox_mode"] == "workspace-write"
    assert cfg["approval_policy"] == "never"
    assert cfg["windows"]["sandbox"] == "unelevated"
    assert "writable_roots" not in cfg["sandbox_workspace_write"]
