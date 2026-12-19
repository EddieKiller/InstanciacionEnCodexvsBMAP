"""D21 regression: each agent-visible IOContract mirrors the canonical TOML.

These tests assert declarative visibility only, not runtime access or compliance.
"""
from pathlib import Path
import tomllib
import pytest

ROOT = Path(__file__).resolve().parents[1]
ROLE_FILES = {
    "decomposer": "decomposer.toml",
    "explorer": "explorer.toml",
    "architect": "architect.toml",
    "implementer": "implementer.toml",
    "verifier": "verifier.toml",
    "security_auditor": "security-auditor.toml",
}

@pytest.mark.parametrize("role,filename", sorted(ROLE_FILES.items()))
def test_agent_visible_io_contract_matches_canonical(role: str, filename: str) -> None:
    with (ROOT / ".framework" / "contracts.toml").open("rb") as fh:
        contracts = tomllib.load(fh)
    with (ROOT / ".codex" / "agents" / filename).open("rb") as fh:
        agent = tomllib.load(fh)
    assert role in contracts["io_contracts"]
    io = contracts["io_contracts"][role]
    text = agent["developer_instructions"]
    render = lambda values: ", ".join(values) if values else "(none)"
    expected = (
        "IOContract (declarative; canon: .framework/contracts.toml "
        f"[io_contracts.{role}]): INPUT=[{render(io['input'])}]; "
        f"OUTPUT=[{render(io['output'])}]."
    )
    assert expected in text
    assert "Do not invoke a Python Handoff validator" in text


def test_observational_execution_does_not_import_prescriptive_recorders() -> None:
    source = (ROOT / "src" / "core_v1" / "observational_runner.py").read_text(encoding="utf-8")
    # The module's docstring references these names as non-imports; test import lines.
    import_lines = [
        line.strip() for line in source.splitlines()
        if line.lstrip().startswith(("from ", "import "))
    ]
    joined = "\n".join(import_lines)
    assert "HandoffRecorder" not in joined
    assert "GateRecorder" not in joined
    assert "ConformanceAnalyzer" not in joined
    assert "dispatch_specialist" not in joined
