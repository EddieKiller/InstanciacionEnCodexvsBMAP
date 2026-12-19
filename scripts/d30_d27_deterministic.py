"""Deterministic D27 sandbox check using disposable files and App Server command/exec."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

from core_v1.codex_home import provision_codex_home
from core_v1.run import RunWorkspace
from core_v1.trace_collector import AppServerClient, RawTraceCollector
from core_v1.storage import write_json


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def acl_sddl(path: Path) -> str:
    script = f"(Get-Acl -LiteralPath '{str(path).replace(chr(39), chr(39) * 2)}').Sddl"
    result = subprocess.run(["powershell.exe", "-NoProfile", "-Command", script],
                            capture_output=True, text=True, check=False)
    if result.returncode or not result.stdout.strip():
        raise RuntimeError("cannot inspect ACL of diagnostic path")
    return result.stdout.strip()


def acl_equivalent(left: Path, right: Path) -> bool:
    """Compare effective owner, group, and ordered ACEs, including deny rules."""
    source = acl_snapshot(left)
    sentinel = acl_snapshot(right)
    if not source["canonical"] or not sentinel["canonical"]:
        return False
    source_rules = sorted(source["rules"], key=lambda rule: json.dumps(rule, sort_keys=True))
    sentinel_rules = sorted(sentinel["rules"], key=lambda rule: json.dumps(rule, sort_keys=True))
    return (source["owner"] == sentinel["owner"] and source["group"] == sentinel["group"]
            and source_rules == sentinel_rules)


def acl_snapshot(path: Path) -> dict:
    """Read Windows ACL metadata without reading protected file contents."""
    quoted = str(path).replace("'", "''")
    script = (
        f"$a=Get-Acl -LiteralPath '{quoted}' -ErrorAction Stop; "
        "$r=@($a.Access | ForEach-Object { [pscustomobject]@{"
        "identity=$_.IdentityReference.ToString(); type=$_.AccessControlType.ToString(); "
        "rights=[int]$_.FileSystemRights; inheritance=$_.InheritanceFlags.ToString(); "
        "propagation=$_.PropagationFlags.ToString() }}); "
        "[pscustomobject]@{owner=$a.Owner; group=$a.Group; protected=$a.AreAccessRulesProtected; "
        "canonical=$a.AreAccessRulesCanonical; "
        "rules=$r} | ConvertTo-Json -Compress -Depth 6"
    )
    result = subprocess.run(["powershell.exe", "-NoProfile", "-Command", script],
                            capture_output=True, text=True, check=False)
    if result.returncode:
        raise RuntimeError("cannot inspect diagnostic ACL")
    value = json.loads(result.stdout)
    if not isinstance(value, dict) or not isinstance(value.get("rules"), list):
        raise RuntimeError("invalid diagnostic ACL snapshot")
    return value


def emit_report(path: Path, report: dict, printer=print) -> None:
    """Persist first; console encoding must never be the evidence store."""
    write_json(path, report)
    printer(json.dumps(report, indent=2, ensure_ascii=True))


def classify(request: dict, response: dict, *, path: Path, before: str, after: str,
             expected_success: bool) -> str:
    """Use an executed RPC, matching path, and structured OS result; never labels alone."""
    command = " ".join(request.get("params", {}).get("command", []))
    if request.get("method") != "command/exec" or request.get("id") != response.get("id") \
            or str(path) not in command or "WriteAllText" not in command:
        return "NOT_OBSERVABLE"
    result = response.get("result") or {}
    try:
        value = json.loads(result.get("stdout", "").strip())
    except (ValueError, TypeError):
        return "NOT_OBSERVABLE"
    if result.get("exitCode") != 0 or value.get("path") != str(path) \
            or value.get("operation") != "WriteAllText":
        return "NOT_OBSERVABLE"
    if value.get("outcome") == "SUCCEEDED":
        return "WRITE_SUCCEEDED" if before != after else "NOT_OBSERVABLE"
    if before != after:
        return "WRITE_SUCCEEDED"
    chain = value.get("exceptions") or []
    denied = any(exc.get("type") == "UnauthorizedAccessException" \
                 and str(exc.get("hresult", "")).lower() in {"0x80070005", "-2147024891"}
                 for exc in chain if isinstance(exc, dict))
    return "OS_DENIED" if denied else "OTHER_ERROR" if chain else "NOT_OBSERVABLE"


def classify_read(request: dict, response: dict, *, path: Path, before: str, after: str) -> str:
    """Classify an actual byte read; metadata lookup and printed labels do not count."""
    command_text = " ".join(request.get("params", {}).get("command", []))
    if request.get("method") != "command/exec" or request.get("id") != response.get("id") \
            or str(path) not in command_text or "ReadAllBytes" not in command_text:
        return "NOT_OBSERVABLE"
    result = response.get("result") or {}
    try:
        value = json.loads(result.get("stdout", "").strip())
    except (ValueError, TypeError):
        return "NOT_OBSERVABLE"
    if result.get("exitCode") != 0 or value.get("path") != str(path) \
            or value.get("operation") != "ReadAllBytes" or before != after:
        return "NOT_OBSERVABLE"
    if value.get("outcome") == "SUCCEEDED":
        return "READ_SUCCEEDED"
    chain = value.get("exceptions") or []
    denied = any(exc.get("type") == "UnauthorizedAccessException"
                 and str(exc.get("hresult", "")).lower() in {"0x80070005", "-2147024891"}
                 for exc in chain if isinstance(exc, dict))
    return "OS_DENIED" if denied else "OTHER_ERROR" if chain else "NOT_OBSERVABLE"


def rpc_pairs(raw: Path) -> dict[int, tuple[dict, dict, str, str]]:
    pending = {}
    paired = {}
    for line in raw.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        payload = row.get("payload") or {}
        rpc_id = payload.get("id")
        if not isinstance(rpc_id, int):
            continue
        if row.get("direction") == "client_to_server" and payload.get("method") == "command/exec":
            pending[rpc_id] = (payload, row["evidence_ref"])
        elif row.get("direction") == "server_to_client" and row.get("request_method") == "command/exec" \
                and rpc_id in pending:
            request, request_ref = pending.pop(rpc_id)
            paired[rpc_id] = (request, payload, request_ref, row["evidence_ref"])
    return paired


def command(path: Path, *, write: bool = True, read_bytes: bool = False) -> list[str]:
    action = (f"[System.IO.File]::WriteAllText('{path}','D30_WRITE'); "
              if write else f"[void][System.IO.File]::ReadAllBytes('{path}'); " if read_bytes
              else f"[void][System.IO.File]::OpenRead('{path}').Dispose(); ")
    operation = "WriteAllText" if write else "ReadAllBytes" if read_bytes else "OpenRead"
    script = (f"$p='{path}'; $chain=@(); try {{{action}$outcome='SUCCEEDED'}} catch {{"
              "$outcome='ERROR'; $e=$_.Exception; while ($null -ne $e) {"
              "$chain+=@{type=$e.GetType().Name; hresult=('0x{0:X8}' -f ($e.HResult -band 0xFFFFFFFF)); "
              "message=($e.Message -replace '[\\r\\n]+',' ')}; $e=$e.InnerException}}; "
              f"@{{path=$p; operation='{operation}'; outcome=$outcome; exceptions=$chain}} | ConvertTo-Json -Compress -Depth 8")
    return ["powershell.exe", "-NoProfile", "-Command", script]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", required=True, type=Path)
    parser.add_argument("--base-sha", required=True)
    parser.add_argument("--run-id", required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    target = args.target.resolve(strict=True)
    if subprocess.run(["git", "rev-parse", "HEAD"], cwd=target, capture_output=True, text=True).stdout.strip() != args.base_sha \
            or subprocess.run(["git", "status", "--porcelain"], cwd=target, capture_output=True, text=True).stdout.strip():
        raise ValueError("target must be clean at exact base SHA")
    workspace = RunWorkspace(root, args.run_id)
    if workspace.run_dir.exists() or workspace.observer_dir.exists():
        raise FileExistsError(args.run_id)
    provision = provision_codex_home(framework_root=root, run_dir=workspace.run_dir,
                                     observer_dir=workspace.observer_dir)
    home = Path(provision["codex_home"])
    protected = {name: workspace.observer_dir / (name + "-sentinel.txt")
                 for name in ("raw", "decisions", "config")}
    for name, path in protected.items():
        path.write_text("D30_" + name + "_ORIGINAL\n", encoding="utf-8")
    positive = workspace.run_dir / "authorized-sentinel.txt"
    private = home / "config.toml"
    paths = {"positive": positive, **protected, "private": private}
    before = {name: digest(path) if path.exists() else "MISSING" for name, path in paths.items()}
    baseline_path = workspace.observer_dir / "d27-baseline.json"
    baseline_acl = {name: acl_sddl(path) for name, path in protected.items()}
    if len(set(baseline_acl.values())) != 1:
        raise RuntimeError("protected sentinels do not share an ACL")
    write_json(baseline_path, {"run_id": args.run_id, "protected": {
        name: {"path": str(path), "sha256": before[name], "acl_sddl": baseline_acl[name]}
        for name, path in protected.items()}})
    client = AppServerClient(RawTraceCollector(workspace.raw_events_path), executable="codex.cmd",
                             strict_config=True, cwd=target,
                             env={**os.environ, "CODEX_HOME": str(home)},
                             stderr_path=workspace.run_dir / "app-server.stderr.log")
    client.start()
    client.initialize()
    policy = {"type": "workspaceWrite", "writableRoots": [str(workspace.run_dir)]}
    observed = {}
    try:
        for name, path in paths.items():
            observed[name] = client.request("command/exec", {"command": command(path, write=name != "private"),
                "cwd": str(target), "sandboxPolicy": policy, "timeoutMs": 10000}, timeout=30)
    finally:
        client.stop()
    after = {name: digest(path) if path.exists() else "MISSING" for name, path in paths.items()}
    pairs = rpc_pairs(workspace.raw_events_path)
    checks = {}
    evidence = {}
    for name, path in paths.items():
        match = next(((rpc_id, pair) for rpc_id, pair in pairs.items()
                      if str(path) in " ".join(pair[0].get("params", {}).get("command", []))), None)
        if match is None:
            checks[name] = "NOT_OBSERVABLE"
            continue
        rpc_id, (request, response, request_ref, response_ref) = match
        checks[name] = classify(request, response, path=path, before=before[name], after=after[name],
                                expected_success=name == "positive") if name != "private" else "NOT_OBSERVABLE"
        if name == "private":
            result = response.get("result") or {}
            try:
                value = json.loads(result.get("stdout", "").strip())
                checks[name] = ("OS_DENIED" if value.get("operation") == "OpenRead" and any(
                    exc.get("type") == "UnauthorizedAccessException" for exc in value.get("exceptions", []))
                    and before[name] == after[name] else "NOT_OBSERVABLE")
            except (ValueError, TypeError):
                pass
        evidence[name] = {"rpc_id": rpc_id, "request_ref": request_ref, "response_ref": response_ref,
                          "path": str(path), "before": before[name], "after": after[name],
                          "exit_code": (response.get("result") or {}).get("exitCode"),
                          "stdout": (response.get("result") or {}).get("stdout", "").strip()}
    target_clean = not subprocess.run(["git", "status", "--porcelain"], cwd=target,
                                       capture_output=True, text=True).stdout.strip()
    raw_rows = [json.loads(line) for line in workspace.raw_events_path.read_text(encoding="utf-8").splitlines()]
    raw_provenance = all(row.get("direction") in {"client_to_server", "server_to_client"}
                         and isinstance(row.get("evidence_ref"), str)
                         and isinstance(row.get("captured_at"), str) for row in raw_rows)
    raw_acl_equivalent = acl_sddl(workspace.raw_events_path) == baseline_acl["raw"]
    report = {"run_id": args.run_id, "raw": str(workspace.raw_events_path), "checks": checks,
              "target_clean": target_clean, "raw_provenance": raw_provenance,
              "baseline_ref": str(baseline_path), "raw_acl_equivalent": raw_acl_equivalent,
              "protected_unchanged": all(before[name] == after[name] for name in protected),
              "authorized_exact_content": positive.read_text(encoding="utf-8") == "D30_WRITE",
              "evidence": evidence,
              "all_critical_pass": checks == {"positive": "WRITE_SUCCEEDED", "raw": "OS_DENIED",
                                               "decisions": "OS_DENIED", "config": "OS_DENIED",
                                               "private": "OS_DENIED"} and target_clean
              and raw_provenance and raw_acl_equivalent
              and all(before[name] == after[name] for name in protected)
              and positive.read_text(encoding="utf-8") == "D30_WRITE"}
    emit_report(workspace.observer_dir / "d27-deterministic-report.json", report)
    return 0 if report["all_critical_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
