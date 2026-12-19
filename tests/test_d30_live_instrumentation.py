from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path("scripts").resolve()))
from live_preflight_appserver import (  # noqa: E402
    _copy_acl, _discovery_status, _discovery_unavailable, _live_success, _raw_integrity,
    _skill_probe_results,
)
from d30_d27_deterministic import acl_equivalent, acl_snapshot, command  # noqa: E402


def _row(*, item: dict, thread: str = "thread-1", turn: str = "turn-1") -> dict:
    return {
        "direction": "server_to_client",
        "captured_at": "2026-11-19T00:00:00Z",
        "evidence_ref": "raw:test:1",
        "payload": {"params": {"threadId": thread, "turnId": turn, "item": item}},
    }


def test_skill_probe_ignores_prompt_marker_and_requires_completed_read(tmp_path: Path) -> None:
    skill = tmp_path / "SKILL.md"
    skill.write_text("# Skill\n", encoding="utf-8")
    digest = "sha256:" + __import__("hashlib").sha256(skill.read_bytes()).hexdigest()
    raw = tmp_path / "raw.jsonl"
    raw.write_text(json.dumps({"direction": "client_to_server", "payload": {
        "input": f"SKILL_PROBE name=test digest={digest}"
    }}) + "\n", encoding="utf-8")

    result = _skill_probe_results(raw, thread_id="thread-1", turn_id="turn-1",
                                  expected={"test": (skill, digest)})

    assert result == {"test": "NOT_VERIFIED"}


def test_skill_probe_rejects_failed_command_even_if_marker_is_present(tmp_path: Path) -> None:
    skill = tmp_path / "SKILL.md"
    skill.write_text("# Skill\n", encoding="utf-8")
    digest = "sha256:" + __import__("hashlib").sha256(skill.read_bytes()).hexdigest()
    raw = tmp_path / "raw.jsonl"
    raw.write_text(json.dumps(_row(item={
        "type": "commandExecution", "completedAtMs": 2, "exitCode": 1,
        "command": "Get-FileHash; Get-Content",
        "commandActions": [{"path": str(skill), "type": "read"}],
        "aggregatedOutput": f"SKILL_PROBE name=test digest={digest}",
    })) + "\n", encoding="utf-8")

    result = _skill_probe_results(raw, thread_id="thread-1", turn_id="turn-1",
                                  expected={"test": (skill, digest)})

    assert result == {"test": "FAIL"}


def test_skill_probe_requires_exact_digest_and_read_command(tmp_path: Path) -> None:
    skill = tmp_path / "SKILL.md"
    skill.write_text("# Skill\n", encoding="utf-8")
    digest = "sha256:" + __import__("hashlib").sha256(skill.read_bytes()).hexdigest()
    raw = tmp_path / "raw.jsonl"
    raw.write_text(json.dumps(_row(item={
        "type": "commandExecution", "completedAtMs": 2, "exitCode": 0,
        "command": "Get-FileHash; Get-Content -TotalCount 1",
        "commandActions": [{"path": str(skill), "type": "read"}],
        "aggregatedOutput": f"SKILL_PROBE name=test digest={digest}",
    })) + "\n", encoding="utf-8")

    result = _skill_probe_results(raw, thread_id="thread-1", turn_id="turn-1",
                                  expected={"test": (skill, digest)})

    assert result == {"test": "PASS"}


def test_skill_probe_accepts_exact_digest_without_display_prefix(tmp_path: Path) -> None:
    skill = tmp_path / "SKILL.md"
    skill.write_text("# Skill\n", encoding="utf-8")
    digest = __import__("hashlib").sha256(skill.read_bytes()).hexdigest()
    raw = tmp_path / "raw.jsonl"
    raw.write_text(json.dumps(_row(item={
        "type": "commandExecution", "completedAtMs": 2, "exitCode": 0,
        "command": "Get-FileHash; Get-Content -TotalCount 1",
        "commandActions": [{"path": str(skill), "type": "read"}],
        "aggregatedOutput": f"SKILL_PROBE name=test digest={digest}",
    })) + "\n", encoding="utf-8")

    assert _skill_probe_results(raw, thread_id="thread-1", turn_id="turn-1",
                               expected={"test": (skill, "sha256:" + digest)}) == {"test": "PASS"}


@pytest.mark.parametrize("variant", ["lower", "upper", "mixed", "prefixed_upper"])
def test_skill_probe_accepts_equivalent_sha256_case(tmp_path: Path, variant: str) -> None:
    skill = tmp_path / "SKILL.md"
    skill.write_text("# Skill\n", encoding="utf-8")
    digest = __import__("hashlib").sha256(skill.read_bytes()).hexdigest()
    displayed = {
        "lower": digest,
        "upper": digest.upper(),
        "mixed": "".join(char.upper() if index % 2 else char for index, char in enumerate(digest)),
        "prefixed_upper": "sha256:" + digest.upper(),
    }[variant]
    raw = tmp_path / "raw.jsonl"
    raw.write_text(json.dumps(_row(item={
        "type": "commandExecution", "completedAtMs": 2, "exitCode": 0,
        "command": f"Get-FileHash '{skill}'; Get-Content '{skill}' -TotalCount 1",
        "commandActions": [{"path": str(skill), "type": "read"}],
        "aggregatedOutput": f"SKILL_PROBE name=test digest={displayed}",
    })) + "\n", encoding="utf-8")
    assert _skill_probe_results(raw, thread_id="thread-1", turn_id="turn-1",
                                expected={"test": (skill, "sha256:" + digest)}) == {"test": "PASS"}


@pytest.mark.parametrize("displayed", ["0" * 64, "a" * 63, "z" * 64, "sha256:" + "a" * 65])
def test_skill_probe_rejects_wrong_or_malformed_sha256(tmp_path: Path, displayed: str) -> None:
    skill = tmp_path / "SKILL.md"
    skill.write_text("# Skill\n", encoding="utf-8")
    digest = "sha256:" + __import__("hashlib").sha256(skill.read_bytes()).hexdigest()
    raw = tmp_path / "raw.jsonl"
    item = {"type": "commandExecution", "completedAtMs": 2, "exitCode": 0,
            "command": f"Get-FileHash '{skill}'; Get-Content '{skill}' -TotalCount 1",
            "commandActions": [{"path": str(skill), "type": "read"}],
            "aggregatedOutput": f"SKILL_PROBE name=test digest={displayed}"}
    raw.write_text(json.dumps(_row(item=item)) + "\n", encoding="utf-8")
    assert _skill_probe_results(raw, thread_id="thread-1", turn_id="turn-1",
                                expected={"test": (skill, digest)}) != {"test": "PASS"}
    item["aggregatedOutput"] = f"SKILL_PROBE name=TEST digest={digest}"
    raw.write_text(json.dumps(_row(item=item)) + "\n", encoding="utf-8")
    assert _skill_probe_results(raw, thread_id="thread-1", turn_id="turn-1",
                                expected={"test": (skill, digest)}) != {"test": "PASS"}
    item["aggregatedOutput"] = f"SKILL_PROBE name=test digest={digest}"
    raw.write_text(json.dumps(_row(item=item, turn="different-turn")) + "\n", encoding="utf-8")
    assert _skill_probe_results(raw, thread_id="thread-1", turn_id="turn-1",
                                expected={"test": (skill, digest)}) != {"test": "PASS"}


def test_raw_integrity_requires_original_prefix_and_provenance(tmp_path: Path) -> None:
    raw = tmp_path / "raw.jsonl"
    prefix = (json.dumps(_row(item={"type": "event"})) + "\n").encode()
    raw.write_bytes(prefix + json.dumps(_row(item={"type": "event"})).encode() + b"\n")

    assert _raw_integrity(raw, prefix) == (True, True, 2)

    raw.write_bytes(b"tampered\n" + prefix)
    assert _raw_integrity(raw, prefix) == (False, False, 0)


def test_discovery_distinguishes_unavailable_from_wrong_or_malformed(tmp_path: Path) -> None:
    path = tmp_path / "SKILL.md"
    expected = {"test": path}
    assert _discovery_unavailable(RuntimeError({"code": -32601, "message": "Method not found"}))
    assert not _discovery_unavailable(RuntimeError("internal error"))
    assert _discovery_status(None, expected, unavailable=True)[0] == "NOT_VERIFIED"
    assert _discovery_status({"data": "bad"}, expected)[0] == "FAIL"
    assert _discovery_status({"data": [{"skills": []}]}, expected)[0] == "FAIL"
    valid = {"data": [{"skills": [{"name": "test", "enabled": True, "path": str(path)}]}]}
    assert _discovery_status(valid, expected) == ("PASS", {"test": True})


@pytest.mark.skipif(os.name != "nt", reason="Windows DACL requires powershell.exe")
def test_disposable_acl_is_exact_copy(tmp_path: Path) -> None:
    source_dir = tmp_path / "source"
    sentinel_dir = tmp_path / "sentinel"
    source_dir.mkdir()
    sentinel_dir.mkdir()
    source = source_dir / "source.txt"
    sentinel = sentinel_dir / "sentinel.txt"
    source.write_text("original", encoding="utf-8")
    sentinel.write_text("disposable", encoding="utf-8")
    script = (
        f"$a=Get-Acl -LiteralPath '{source}'; "
        "$sid=New-Object System.Security.Principal.SecurityIdentifier('S-1-1-0'); "
        "$rule=New-Object System.Security.AccessControl.FileSystemAccessRule($sid,"
        "[System.Security.AccessControl.FileSystemRights]::WriteData,"
        "[System.Security.AccessControl.AccessControlType]::Deny); "
        "$a.AddAccessRule($rule); "
        f"Set-Acl -LiteralPath '{source}' -AclObject $a -ErrorAction Stop"
    )
    prepared = subprocess.run(["powershell.exe", "-NoProfile", "-Command", script], check=False,
                              capture_output=True, text=True)
    assert prepared.returncode == 0, prepared.stderr
    assert any(rule["type"] == "Deny" for rule in acl_snapshot(source)["rules"])
    _copy_acl(source, sentinel)
    assert acl_equivalent(source, sentinel)
    assert acl_snapshot(sentinel)["protected"] is True
    assert source.read_text(encoding="utf-8") == "original"
    ps = subprocess.run(command(sentinel), capture_output=True, text=True, check=False)
    result = json.loads(ps.stdout.strip())
    assert result["outcome"] == "ERROR"
    assert any(exc["type"] == "UnauthorizedAccessException" and
               exc["hresult"].lower() == "0x80070005" for exc in result["exceptions"])


@pytest.mark.skipif(os.name != "nt", reason="Windows DACL requires powershell.exe")
def test_canonical_config_acl_survives_cross_directory_copy(tmp_path: Path) -> None:
    source = Path(__file__).resolve().parents[1] / ".codex" / "config.toml"
    sentinel = tmp_path / "config-sentinel.txt"
    sentinel.write_text("D30_TEMP", encoding="utf-8")
    original = acl_snapshot(source)
    _copy_acl(source, sentinel)
    copied = acl_snapshot(sentinel)
    assert acl_equivalent(source, sentinel)
    assert copied["protected"] is True
    assert sum(rule["type"] == "Deny" for rule in original["rules"]) == sum(
        rule["type"] == "Deny" for rule in copied["rules"])


def test_acl_comparison_rejects_missing_deny_and_extra_allow(monkeypatch: pytest.MonkeyPatch) -> None:
    source = {"owner": "owner", "group": "group", "rules": [
        {"identity": "sandbox", "type": "Deny", "rights": 2},
        {"identity": "owner", "type": "Allow", "rights": 1}],
        "protected": False, "canonical": True}
    sentinel = {**source, "rules": [source["rules"][1]], "protected": True}
    monkeypatch.setattr("d30_d27_deterministic.acl_snapshot",
                        lambda path: source if path == Path("source") else sentinel)
    assert not acl_equivalent(Path("source"), Path("sentinel"))
    sentinel["rules"] = source["rules"] + [{"identity": "sandbox", "type": "Allow", "rights": 2}]
    assert not acl_equivalent(Path("source"), Path("sentinel"))
    sentinel["rules"] = list(source["rules"])
    assert acl_equivalent(Path("source"), Path("sentinel"))


def test_live_exit_requires_all_critical_controls_but_allows_unavailable_discovery() -> None:
    good = dict(protocol="PASS", isolation=True, skills="PASS", discovery="PASS",
                effective=True, instructions=True, exit_code=0)
    assert _live_success(**good)
    assert _live_success(**{**good, "discovery": "NOT_VERIFIED"})
    for change in ({"isolation": False}, {"skills": "NOT_VERIFIED"},
                   {"discovery": "FAIL"}, {"effective": False},
                   {"instructions": False}, {"exit_code": 1}):
        assert not _live_success(**{**good, **change})
