from __future__ import annotations

import json
import os
from pathlib import Path
import stat
import tomllib

import pytest

from core_v1.codex_home import REFERENCE_FILES, provision_codex_home
from core_v1.trace_collector import AppServerClient, RawTraceCollector


def make_framework(tmp_path: Path) -> Path:
    root = tmp_path / "framework"
    (root / ".codex" / "agents").mkdir(parents=True)
    (root / ".agents" / "skills" / "specification-decomposition").mkdir(parents=True)
    (root / "AGENTS.md").write_text(
        "# Canonical Orchestrator\nDelegation is decided by Orchestrator.\n",
        encoding="utf-8",
    )
    (root / ".codex" / "config.toml").write_text(
        'model = "test-model"\n'
        'sandbox_mode = "workspace-write"\n'
        '[windows]\nsandbox = "unelevated"\n'
        '[sandbox_workspace_write]\nnetwork_access = false\n'
        '[agents]\nenabled = true\n'
        '[agents.decomposer]\nconfig_file = "agents/decomposer.toml"\n',
        encoding="utf-8",
    )
    (root / ".codex" / "agents" / "decomposer.toml").write_text(
        'name = "decomposer"\n', encoding="utf-8"
    )
    (root / ".agents" / "skills" / "specification-decomposition" / "SKILL.md").write_text(
        "---\nname: specification-decomposition\ndescription: test\n---\n",
        encoding="utf-8",
    )
    for relative in REFERENCE_FILES:
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("Canonical source for " + relative + "\n", encoding="utf-8")
    return root


def test_isolated_home_materializes_native_global_scaffold_without_touching_target(tmp_path):
    root = make_framework(tmp_path)
    target = tmp_path / "target"
    target.mkdir()
    (target / "application.py").write_text("original = True\n", encoding="utf-8")
    before = sorted(p.relative_to(target).as_posix() for p in target.rglob("*"))

    run_dir = root / ".framework" / "runs" / "D23-SMOKE"
    record = provision_codex_home(framework_root=root, run_dir=run_dir,
                                  home_root=tmp_path / "private-homes")

    home = Path(record["codex_home"])
    assert home.is_relative_to(tmp_path / "private-homes")
    assert not home.is_relative_to(run_dir)
    assert not (run_dir / "codex-home").exists()
    assert record["location_policy"] == "USER_PRIVATE_OUTSIDE_REPOSITORY"
    assert (home / "AGENTS.md").read_text(encoding="utf-8").endswith(
        (root / "AGENTS.md").read_text(encoding="utf-8")
    )
    assert str(home / "core-v1-reference") in (home / "AGENTS.md").read_text()
    source_config = tomllib.loads((root / ".codex" / "config.toml").read_text(encoding="utf-8"))
    installed_config = tomllib.loads((home / "config.toml").read_text(encoding="utf-8"))
    assert installed_config["agents"] == source_config["agents"]
    assert installed_config["windows"]["sandbox"] == "unelevated"
    assert installed_config["sandbox_workspace_write"]["network_access"] is False
    expected_roots = [str(run_dir.resolve())]
    assert installed_config["sandbox_workspace_write"]["writable_roots"] == expected_roots
    assert "mcp_servers" not in installed_config
    assert record["publication_mode"] == "NATIVE_AGENT_DECLARED_FILESYSTEM_JSONL"
    assert record["requested_additional_writable_root"] == str(run_dir.resolve())
    artifacts_dir = run_dir / "artifacts"
    assert artifacts_dir.is_dir()
    probe = artifacts_dir / "publication-probe.txt"
    probe.write_bytes(b"native publication probe\n")
    assert probe.read_bytes() == b"native publication probe\n"
    observer_dir = Path(record["observer_directory"])
    assert not observer_dir.is_relative_to(run_dir)
    assert observer_dir == run_dir.parent.parent / "observer-runs" / run_dir.name
    assert (observer_dir / "codex-home-provisioning.json").is_file()
    instructions = (home / "AGENTS.md").read_text(encoding="utf-8")
    assert "Absolute run publication directory: " + str(run_dir.resolve()) in instructions
    assert "framework-events.jsonl" in instructions
    assert "artifacts.jsonl" in instructions
    assert (home / "agents" / "decomposer.toml").exists()
    assert (home / "skills" / "specification-decomposition" / "SKILL.md").exists()
    assert (home / "core-v1-reference" / ".framework" / "contracts.toml").exists()
    assert all(path.is_file() for path in (home / "core-v1-reference").rglob("*") if not path.is_dir())
    assert record["mode"] == "CODEX_HOME_ISOLATED"
    assert record["materialized_digest"].startswith("sha256:")
    assert record["authentication"] == "EXTERNAL_ENVIRONMENT"
    assert "auth.json" not in json.dumps(record)
    assert sorted(p.relative_to(target).as_posix() for p in target.rglob("*")) == before
    assert (target / "application.py").read_text() == "original = True\n"
    assert json.loads((Path(record["observer_directory"]) / "codex-home-provisioning.json").read_text()) == record


def test_run_dir_creation_preserves_windows_acl_inheritance(monkeypatch, tmp_path):
    import core_v1.codex_home as codex_home

    calls = []

    def fake_mkdir(self, *args, **kwargs):
        calls.append((args, kwargs))

    monkeypatch.setattr(codex_home.Path, "mkdir", fake_mkdir)
    monkeypatch.setattr(codex_home.os, "name", "nt")
    codex_home._create_run_dir(tmp_path / "runs" / "windows")
    assert calls == [((), {"parents": True})]


def test_run_dir_creation_keeps_restrictive_mode_off_windows(monkeypatch, tmp_path):
    import core_v1.codex_home as codex_home

    calls = []

    def fake_mkdir(self, *args, **kwargs):
        calls.append((args, kwargs))

    monkeypatch.setattr(codex_home.Path, "mkdir", fake_mkdir)
    monkeypatch.setattr(codex_home.os, "name", "posix")
    codex_home._create_run_dir(tmp_path / "runs" / "posix")
    assert calls == [((), {"parents": True, "mode": 0o700})]


def test_sandbox_principal_is_discovered_from_effective_user_token(monkeypatch, tmp_path):
    import core_v1.codex_home as codex_home

    class Result:
        returncode = 0
        stdout = '"DESKTOP\\RuntimeSandbox","S-1-5-21-1-2-3-1001"\n'
        stderr = ""

    monkeypatch.setattr(codex_home.subprocess, "run", lambda *args, **kwargs: Result())

    assert codex_home._sandbox_principal(tmp_path / "run") == "DESKTOP\\RuntimeSandbox"


def test_sandbox_skill_grant_is_read_execute_only(monkeypatch, tmp_path):
    import core_v1.codex_home as codex_home

    calls = []

    class Result:
        returncode = 0
        stdout = ""
        stderr = ""

    def fake_run(args, **kwargs):
        calls.append(args)
        return Result()

    monkeypatch.setattr(codex_home.subprocess, "run", fake_run)
    codex_home._grant_sandbox_read(tmp_path / "skills", "DESKTOP\\RuntimeSandbox", recursive=True)

    assert calls == [[
        "icacls", str(tmp_path / "skills"), "/grant:r",
        "DESKTOP\\RuntimeSandbox:(RX)", "/t", "/c",
    ]]
    assert "auth.json" not in json.dumps(calls)


def test_auth_is_explicit_and_excluded_from_provisioning_manifest(tmp_path):
    root = make_framework(tmp_path)
    auth = tmp_path / "auth.json"
    auth.write_text('{"secret": "only-for-testing"}\n', encoding="utf-8")
    run_dir = tmp_path / "runs" / "auth"
    record = provision_codex_home(
        framework_root=root, run_dir=run_dir, auth_file=auth,
        home_root=tmp_path / "private-homes",
    )
    installed = Path(record["codex_home"]) / "auth.json"
    assert not list(run_dir.rglob("auth.json"))
    assert installed.read_bytes() == auth.read_bytes()
    assert "only-for-testing" not in json.dumps(record)
    assert "auth.json" not in json.dumps(record["installed_files"])
    if os.name != "nt":
        assert stat.S_IMODE(installed.stat().st_mode) == 0o600


def test_preflight_fails_closed_if_roles_or_references_missing(tmp_path):
    root = make_framework(tmp_path)
    (root / ".codex" / "agents" / "decomposer.toml").unlink()
    run_dir = tmp_path / "runs" / "broken"
    with pytest.raises(ValueError, match="specialist config"):
        provision_codex_home(framework_root=root, run_dir=run_dir,
                             home_root=tmp_path / "private-homes")
    assert not run_dir.exists()


def test_provisioner_refuses_reused_run_and_does_not_overwrite(tmp_path):
    root = make_framework(tmp_path)
    run_dir = tmp_path / "runs" / "existing"
    provision_codex_home(framework_root=root, run_dir=run_dir,
                         home_root=tmp_path / "private-homes")
    with pytest.raises(FileExistsError):
        provision_codex_home(framework_root=root, run_dir=run_dir)


def test_collector_client_keeps_isolated_environment_separate(tmp_path):
    env = {"CODEX_HOME": str(tmp_path / "codex-home"), "DUMMY": "1"}
    client = AppServerClient(RawTraceCollector(tmp_path / "raw.jsonl"),
                             cwd=tmp_path, env=env)
    assert client.env == env
    env["CODEX_HOME"] = "mutated"
    assert client.env["CODEX_HOME"] == str(tmp_path / "codex-home")


def test_app_server_subprocess_receives_codex_home(monkeypatch, tmp_path):
    import core_v1.trace_collector as collector_module

    captured = {}

    class FakePopen:
        def __init__(self, *args, **kwargs):
            captured["args"] = args
            captured["kwargs"] = kwargs

    class NoopThread:
        def __init__(self, *args, **kwargs):
            pass

        def start(self):
            pass

    monkeypatch.setattr(collector_module.subprocess, "Popen", FakePopen)
    monkeypatch.setattr(collector_module.threading, "Thread", NoopThread)
    env = {"CODEX_HOME": str(tmp_path / "isolated-codex-home")}
    client = AppServerClient(
        RawTraceCollector(tmp_path / "raw.jsonl"),
        executable="codex",
        strict_config=True,
        cwd=tmp_path,
        env=env,
    )
    client.start()
    assert captured["args"][0][:2] == ["codex", "app-server"]
    assert captured["kwargs"]["cwd"] == str(tmp_path)
    assert captured["kwargs"]["env"] == env
