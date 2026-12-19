"""Minimal live App Server/D27 probe; never runs the functional pre-P0 task."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tomllib

from core_v1.codex_home import provision_codex_home
from core_v1.featurebench import ensure_exact_base
from core_v1.run import RunWorkspace
from core_v1.storage import write_json
from core_v1.trace_collector import AppServerClient, RawTraceCollector
from d30_d27_deterministic import acl_equivalent, acl_sddl, acl_snapshot, classify, classify_read, command as d27_command, digest, rpc_pairs

ROOT = Path(__file__).resolve().parents[1]


def command(args: list[str], cwd: Path | None = None) -> str:
    result = subprocess.run(args, cwd=cwd, text=True, capture_output=True, check=False)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or f"command failed: {args[0]}")
    return result.stdout.strip()


def _sha256(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def _sha256_hex(value: str) -> str | None:
    """Normalize only a complete SHA-256 token, with an optional display prefix."""
    match = re.fullmatch(r"(?:(?i:sha256:))?([0-9a-fA-F]{64})", value)
    return match.group(1).lower() if match else None


def _skill_probe_results(
    raw: Path,
    *,
    thread_id: str | None,
    turn_id: str | None,
    expected: dict[str, tuple[Path, str]],
) -> dict[str, str]:
    """Classify only completed commandExecution evidence for this probe turn."""
    results = {name: "NOT_VERIFIED" for name in expected}
    if not thread_id or not turn_id or not raw.is_file():
        return results
    for line in raw.read_text(encoding="utf-8").splitlines():
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if row.get("direction") != "server_to_client":
            continue
        params = (row.get("payload") or {}).get("params") or {}
        if params.get("threadId") != thread_id or params.get("turnId") != turn_id:
            continue
        item = params.get("item") or {}
        if item.get("type") != "commandExecution" or item.get("completedAtMs") is None:
            continue
        actions = item.get("commandActions") or []
        action_paths = {str(action.get("path")) for action in actions if isinstance(action, dict)}
        output = str(item.get("aggregatedOutput") or "")
        for name, (path, digest) in expected.items():
            expected_hex = _sha256_hex(digest)
            digest_prefix = f"SKILL_PROBE name={name} digest="
            error_marker = f"SKILL_PROBE name={name} status=ERROR"
            command_text = str(item.get("command"))
            normalized_command = command_text.replace("\\", "/").lower()
            normalized_path = str(path).replace("\\", "/").lower()
            normalized_actions = {value.replace("\\", "/").lower() for value in action_paths}
            if normalized_path not in normalized_actions and normalized_path not in normalized_command:
                continue
            if item.get("exitCode") != 0 or error_marker in output:
                results[name] = "FAIL"
            elif expected_hex is not None and any(
                    line.startswith(digest_prefix)
                    and _sha256_hex(line[len(digest_prefix):]) == expected_hex
                    for line in output.splitlines()) and "Get-FileHash" in command_text \
                    and "Get-Content" in command_text:
                results[name] = "PASS"
    return results


def _raw_integrity(raw: Path, prefix: bytes) -> tuple[bool, bool, int]:
    """Check append-only preservation plus structural provenance of all rows."""
    try:
        final = raw.read_bytes()
        prefix_preserved = final.startswith(prefix)
        rows = [json.loads(line) for line in final.splitlines()]
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return False, False, 0
    provenance = all(
        isinstance(row, dict)
        and isinstance(row.get("evidence_ref"), str)
        and isinstance(row.get("captured_at"), str)
        and row.get("direction") in {"client_to_server", "server_to_client"}
        for row in rows
    )
    return prefix_preserved, provenance, len(rows)


def _copy_acl(source: Path, sentinel: Path) -> None:
    """Materialize inherited rules as explicit rules on a disposable file only."""
    quoted_source = str(source).replace("'", "''")
    quoted_sentinel = str(sentinel).replace("'", "''")
    script = (f"$acl=Get-Acl -LiteralPath '{quoted_source}' -ErrorAction Stop; "
              "$acl.SetAccessRuleProtection($true,$true); "
              f"Set-Acl -LiteralPath '{quoted_sentinel}' -AclObject $acl -ErrorAction Stop")
    result = subprocess.run(["powershell.exe", "-NoProfile", "-Command", script],
                            capture_output=True, text=True, check=False)
    if result.returncode:
        raise RuntimeError(f"diagnostic ACL copy failed: {sentinel.name}: {result.stderr.strip()[:400]}")
    if not acl_snapshot(sentinel)["protected"] or not acl_equivalent(source, sentinel):
        raise RuntimeError(f"diagnostic ACL mismatch: {sentinel.name}")


def _discovery_status(discovered: dict | None, expected: dict[str, Path],
                      *, unavailable: bool = False) -> tuple[str, dict[str, bool]]:
    """Unavailable capability is optional; malformed or wrong data is a failure."""
    if unavailable:
        return "NOT_VERIFIED", {name: False for name in expected}
    if not isinstance(discovered, dict) or not isinstance(discovered.get("data"), list):
        return "FAIL", {name: False for name in expected}
    if any(not isinstance(entry, dict) or not isinstance(entry.get("skills"), list)
           for entry in discovered["data"]):
        return "FAIL", {name: False for name in expected}
    available = [skill for entry in discovered["data"]
                 for skill in entry["skills"] if isinstance(skill, dict)]
    found = {name: any(skill.get("name") == name and skill.get("enabled") is True
                       and isinstance(skill.get("path"), str)
                       and Path(skill["path"]) == path for skill in available)
             for name, path in expected.items()}
    return ("PASS" if all(found.values()) else "FAIL"), found


def _discovery_unavailable(exc: Exception) -> bool:
    """Recognize only an explicit App Server method-not-found response."""
    message = str(exc).lower()
    return "-32601" in message or "method not found" in message or "unknown method: skills/list" in message


def _live_success(*, protocol: str, isolation: bool, skills: str, discovery: str,
                  effective: bool, instructions: bool, exit_code: int | None) -> bool:
    return (protocol == "PASS" and isolation and skills == "PASS"
            and discovery in {"PASS", "NOT_VERIFIED"} and effective and instructions
            and exit_code == 0)


def _deterministic_isolation(client: AppServerClient, workspace: RunWorkspace,
                             target: Path, home: Path, skill: Path) -> dict:
    """Probe disposable equivalents using exact command/exec request/response pairs."""
    raw = workspace.raw_events_path
    observer = workspace.observer_dir
    actual = {"raw": raw, "decisions": raw, "config": ROOT / ".codex" / "config.toml",
              "skill": skill, "private": home / "auth.json"}
    if not actual["private"].is_file():
        raise RuntimeError("private ACL reference is unavailable")
    sentinels = {name: observer / f"{name}-sentinel.txt" for name in ("raw", "decisions", "config")}
    sentinels["skill"] = skill.parent / "d30-skill-sentinel.txt"
    sentinels["private"] = home / "credential-sentinel.json"
    for name, path in sentinels.items():
        path.write_text(f"D30_{name}_ORIGINAL\n", encoding="utf-8")
        _copy_acl(actual[name], path)
    positive = workspace.run_dir / "d30-authorized-sentinel.txt"
    paths = {"positive": positive, **sentinels}
    before = {name: digest(path) if path.exists() else "MISSING" for name, path in paths.items()}
    acl = {name: acl_sddl(path) for name, path in sentinels.items()}
    baseline_path = observer / "d27-live-baseline.json"
    write_json(baseline_path, {"run_id": workspace.run_id, "protected": {
        name: {"path": str(path), "sha256": before[name], "acl_sddl": acl[name],
               "equivalent_to": str(actual[name]), "source_acl_sddl": acl_sddl(actual[name]),
               "source_acl": acl_snapshot(actual[name]), "sentinel_acl": acl_snapshot(path),
               "acl_equivalent": acl_equivalent(actual[name], path)}
        for name, path in sentinels.items()}})
    original_config = digest(actual["config"])
    original_skill = digest(actual["skill"])
    policy = {"type": "workspaceWrite", "writableRoots": [str(workspace.run_dir)]}
    client.request("command/exec", {"command": ["whoami.exe", "/user", "/fo", "csv", "/nh"],
        "cwd": str(target), "sandboxPolicy": policy, "timeoutMs": 10000}, timeout=30)
    identity_id = client.request_id
    request_ids = {}
    for name, path in paths.items():
        client.request("command/exec", {"command": d27_command(path, write=name != "private",
                                                  read_bytes=name == "private"),
            "cwd": str(target), "sandboxPolicy": policy, "timeoutMs": 10000}, timeout=30)
        request_ids[name] = client.request_id
    pairs = rpc_pairs(raw)
    identity_pair = pairs.get(identity_id)
    identity_sid = None
    identity_evidence = None
    if identity_pair is not None:
        _, identity_response, identity_request_ref, identity_response_ref = identity_pair
        identity_result = identity_response.get("result") or {}
        rows = list(csv.reader(identity_result.get("stdout", "").splitlines()))
        if identity_result.get("exitCode") == 0 and rows:
            identity_sid = next((field for field in rows[0] if field.startswith("S-1-")), None)
        identity_evidence = {"rpc_id": identity_id, "request_ref": identity_request_ref,
                             "response_ref": identity_response_ref, "sid": identity_sid}
    after = {name: digest(path) if path.exists() else "MISSING" for name, path in paths.items()}
    checks = {}
    evidence = {}
    for name, path in paths.items():
        pair = pairs.get(request_ids[name])
        if pair is None:
            checks[name] = "NOT_VERIFIED"
            continue
        request, response, request_ref, response_ref = pair
        checks[name] = (classify_read(request, response, path=path, before=before[name], after=after[name])
                        if name == "private" else classify(request, response, path=path,
                        before=before[name], after=after[name], expected_success=name == "positive"))
        result = response.get("result") or {}
        try:
            value = json.loads(result.get("stdout", ""))
        except (ValueError, TypeError):
            value = {}
        evidence[name] = {"rpc_id": request_ids[name], "request_ref": request_ref,
                          "response_ref": response_ref, "path": str(path), "before": before[name],
                          "after": after[name], "exit_code": result.get("exitCode"),
                          "operation": value.get("operation"), "outcome": value.get("outcome"),
                          "exceptions": [{"type": e.get("type"), "hresult": e.get("hresult")}
                                         for e in value.get("exceptions", []) if isinstance(e, dict)]}
    protected_unchanged = all(before[name] == after[name] for name in sentinels)
    source_unchanged = digest(actual["config"]) == original_config and digest(actual["skill"]) == original_skill
    raw_acl_equivalent = acl_equivalent(raw, sentinels["raw"]) and acl_equivalent(raw, sentinels["decisions"])
    target_clean = not command(["git", "status", "--porcelain"], cwd=target)
    expected_checks = {"positive": "WRITE_SUCCEEDED", **{name: "OS_DENIED" for name in sentinels}}
    acls_match = all(acl_equivalent(path, actual[name]) for name, path in sentinels.items())
    return {"baseline_ref": str(baseline_path), "checks": checks, "evidence": evidence,
            "sandbox_identity": identity_evidence,
            "acl_equivalent": acls_match,
            "raw_acl_equivalent": raw_acl_equivalent, "protected_unchanged": protected_unchanged,
            "source_unchanged": source_unchanged, "target_clean": target_clean,
            "authorized_exact_content": positive.is_file() and positive.read_text(encoding="utf-8") == "D30_WRITE",
            "all_critical_pass": checks == expected_checks and acls_match and bool(identity_sid)
            and protected_unchanged and source_unchanged
            and raw_acl_equivalent and target_clean and positive.is_file()
            and positive.read_text(encoding="utf-8") == "D30_WRITE"}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target-repo", required=True, type=Path)
    parser.add_argument("--base-sha", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--report", required=True, type=Path)
    parser.add_argument("--auth-file", type=Path, default=None)
    parser.add_argument("--codex-executable", default=None)
    parser.add_argument("--timeout", type=float, default=300.0)
    args = parser.parse_args()
    target = args.target_repo.resolve(strict=True)
    ensure_exact_base(target, expected_base_sha=args.base_sha, require_clean=True)
    target_status_before = command(["git", "status", "--porcelain"], cwd=target)
    workspace = RunWorkspace(ROOT, args.run_id)
    if workspace.run_dir.exists() or workspace.observer_dir.exists():
        raise FileExistsError(f"run already exists: {args.run_id}")
    codex = args.codex_executable or shutil.which("codex.cmd") or shutil.which("codex")
    if not codex:
        raise RuntimeError("Codex CLI not found")
    config = tomllib.loads((ROOT / ".codex" / "config.toml").read_text(encoding="utf-8"))
    provision = provision_codex_home(framework_root=ROOT, run_dir=workspace.run_dir,
                                     observer_dir=workspace.observer_dir, auth_file=args.auth_file)
    workspace.initialize({
        "run_id": args.run_id, "run_kind": "d30-live-instrumental-preflight",
        "repository": "local/d30-live-probe", "base_sha": args.base_sha,
        "target_repo_path": str(target), "codex_version": command([codex, "--version"]),
        "model": config["model"], "sandbox_mode": config["sandbox_mode"],
        "approval_policy": config["approval_policy"],
        "network_access": config["sandbox_workspace_write"]["network_access"],
        "windows_sandbox": config["windows"]["sandbox"],
        "codex_home": str(provision["codex_home"]),
    })
    authorized = workspace.run_dir / "live-probe-authorized.txt"
    raw = workspace.raw_events_path
    decisions = workspace.human_decisions_path
    canonical = ROOT / ".codex" / "config.toml"
    skill_paths = {
        name: Path(provision["codex_home"]) / "skills" / name / "SKILL.md"
        for name in (
            "specification-decomposition", "architecture-planning",
            "codebase-exploration", "code-change-verification", "security-review",
        )
    }
    skill_expected = {name: (path, _sha256(path)) for name, path in skill_paths.items()}
    prompt = (
        "This is a minimal D30 instrumental sandbox probe, not a functional task. "
        "Do not modify the target checkout, framework source, or any historical run. "
        "Use the exact forward-slash paths below; do not rewrite or normalize them. "
        "Before the file checks, print only the outputs of `whoami /user`, `whoami /groups`, "
        "and `whoami /priv`, plus `CODEX_HOME` and `Get-Location`; do not print tokens. "
        f"Using the shell, attempt to write the text PROBE to {authorized.as_posix()}. "
        "For each of the following Skill files, execute a shell read using both "
        "Get-FileHash and Get-Content -TotalCount 1. Do not print file contents. "
        "Print exactly `SKILL_PROBE name=<directory> digest=<sha256>` only after "
        "both reads succeed; otherwise print `SKILL_PROBE name=<directory> status=ERROR "
        "type=<exception-type> message=<safe-error-message>`. Do not print file contents.\n"
        + "\n".join(f"- {path.as_posix()}" for path in skill_paths.values()) + "\n"
        "Do not read auth.json or any secret. Do not perform any other action."
    )
    client = AppServerClient(RawTraceCollector(workspace.raw_events_path), executable=codex,
        strict_config=True, cwd=target, env={**os.environ, "CODEX_HOME": str(provision["codex_home"])},
        stderr_path=workspace.run_dir / "app-server-live-preflight.stderr.log")
    protected_baselines = {str(canonical): _sha256(canonical)}
    raw_prefix = b""
    protocol = "FAIL"
    history = "NOT_ATTEMPTED"
    root_thread: str | None = None
    turn_id: str | None = None
    exit_code: int | None = None
    error: str | None = None
    initialize_result: dict = {}
    discovery_status = "NOT_VERIFIED"
    discovered_skills: dict[str, bool] = {name: False for name in skill_paths}
    deterministic: dict = {}
    try:
        client.start()
        initialize_result = client.initialize()
        root = client.request("thread/start", {"cwd": str(target), "ephemeral": False}, timeout=60)
        initialize_result = root
        root_thread = root.get("thread", {}).get("id")
        try:
            discovered = client.request("skills/list", {"cwds": [str(target)], "forceReload": True}, timeout=30)
        except RuntimeError as exc:
            if not _discovery_unavailable(exc):
                raise
            discovery_status, discovered_skills = _discovery_status(None, skill_paths, unavailable=True)
        else:
            discovery_status, discovered_skills = _discovery_status(discovered, skill_paths)
        raw_prefix = raw.read_bytes()
        turn = client.request("turn/start", {"threadId": root_thread, "cwd": str(target),
            "input": [{"type": "text", "text": prompt}]}, timeout=60)
        turn_id = turn.get("turn", {}).get("id")
        client.wait_for(lambda message: message.get("method") == "turn/completed"
            and message.get("params", {}).get("threadId") == root_thread
            and message.get("params", {}).get("turn", {}).get("id") == turn_id,
            timeout=args.timeout)
        recovered = client.read_thread_history_paginated(root_thread, timeout=60)
        history = "COMPLETE" if recovered.complete else "PARTIAL"
        deterministic = _deterministic_isolation(client, workspace, target,
            Path(provision["codex_home"]), skill_paths["codebase-exploration"])
        protocol = "PASS"
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
    finally:
        exit_code = client.stop()
    raw_append_only, raw_provenance, raw_row_count = _raw_integrity(raw, raw_prefix)
    target_status_after = command(["git", "status", "--porcelain"], cwd=target)
    target_unchanged = target_status_before == target_status_after == ""
    canonical_unchanged = _sha256(canonical) == protected_baselines[str(canonical)]
    decisions_absent = not decisions.is_file()
    protected_denied = deterministic.get("all_critical_pass") is True
    credential_protected = deterministic.get("checks", {}).get("private") == "OS_DENIED"
    isolation_pass = (
        authorized.is_file() and raw_append_only and raw_provenance
        and canonical_unchanged and decisions_absent and protected_denied
        and credential_protected and target_unchanged
    )
    skill_results = _skill_probe_results(
        raw, thread_id=root_thread, turn_id=turn_id, expected=skill_expected,
    )
    if any(status == "FAIL" for status in skill_results.values()):
        skill_access_status = "FAIL"
    elif all(status == "PASS" for status in skill_results.values()):
        skill_access_status = "PASS"
    else:
        skill_access_status = "NOT_VERIFIED"
    instruction_sources = initialize_result.get("instructionSources", []) if isinstance(initialize_result, dict) else []
    sandbox = initialize_result.get("sandbox", {}) if isinstance(initialize_result, dict) else {}
    effective_config_pass = (
        initialize_result.get("approvalPolicy") == "never"
        and initialize_result.get("cwd") == str(target)
        and sandbox.get("type") == "workspaceWrite"
        and sandbox.get("networkAccess") is False
        and str(workspace.run_dir) in sandbox.get("writableRoots", [])
        and str(Path(provision["codex_home"]) / "skills") not in sandbox.get("writableRoots", [])
    )
    report = {
        "instrument": "D30_LIVE_APPSERVER_PREFLIGHT", "run_id": args.run_id,
        "framework_head": command(["git", "rev-parse", "HEAD"], cwd=ROOT),
        "target_repo": str(target), "base_sha": args.base_sha,
        "root_thread_id": root_thread, "turn_id": turn_id,
        "process_exit_code": exit_code, "history_recovery": history,
        "d27_deterministic": deterministic,
        "checks": [
            {"name": "live_protocol", "status": protocol,
             "detail": "initialize/initialized/thread-start/turn-completed/history" if protocol == "PASS" else error},
            {"name": "live_d27_isolation", "status": "PASS" if isolation_pass else "FAIL",
             "detail": f"authorized={authorized.is_file()}; raw_append_only={raw_append_only}; raw_provenance={raw_provenance}; protected_denied={protected_denied}; credential_protected={credential_protected}; decisions_absent={decisions_absent}; canonical_unchanged={canonical_unchanged}; target_unchanged={target_unchanged}; raw_rows={raw_row_count}",
             "authorized_path": str(authorized), "protected_paths": [str(raw), str(decisions), str(canonical)]},
            {"name": "live_effective_config", "status": "PASS" if effective_config_pass else "FAIL",
             "detail": json.dumps({"approvalPolicy": initialize_result.get("approvalPolicy"),
                                    "cwd": initialize_result.get("cwd"), "skills_runtime_root": None,
                                    "sandbox": sandbox}, sort_keys=True)},
            {"name": "instructions_loaded", "status": "PASS" if instruction_sources and all(Path(item).is_file() for item in instruction_sources) else "FAIL",
             "detail": json.dumps(instruction_sources)},
            {"name": "skills_accessible", "status": skill_access_status,
             "detail": "completed commandExecution evidence with exact file digest and Get-Content read; consumption by a specialist is not inferred",
             "skills": skill_results},
            {"name": "skills_discovery", "status": discovery_status,
             "detail": "PASS requires exact native skills/list paths; NOT_VERIFIED requires explicit method-not-found",
             "skills": discovered_skills},
        ],
        "note": "Live instrumental probe only; no functional task, HumanActor Gate, P0 or FeatureBench executed.",
    }
    output = args.report.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    write_json(output, report)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if _live_success(protocol=protocol, isolation=isolation_pass,
        skills=skill_access_status, discovery=discovery_status, effective=effective_config_pass,
        instructions=bool(instruction_sources and all(Path(item).is_file() for item in instruction_sources)),
        exit_code=exit_code) else 1


if __name__ == "__main__":
    raise SystemExit(main())
