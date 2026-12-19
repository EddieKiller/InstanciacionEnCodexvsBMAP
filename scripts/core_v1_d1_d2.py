#!/usr/bin/env python3
"""Core-V1 D1/D2 native diagnostic driver. Run from the framework checkout.

Uses only the existing observational runner. Does not orchestrate specialists,
modify AGENTS.md, alter the canonical PIM, or interpret missing evidence as PASS.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SHA_RE = re.compile(r"[0-9a-fA-F]{40}\Z")


def run_command(argv: list[str], *, cwd: Path | None = None, timeout: float | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(argv, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, check=False)


def read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
        return obj if isinstance(obj, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    result: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as fh:
        for number, line in enumerate(fh, 1):
            if not line.strip():
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                result.append({"_malformed_line": number})
                continue
            if isinstance(item, dict):
                result.append(item)
    return result


def original_task_from_run(run_dir: Path) -> str:
    for row in read_jsonl(run_dir / "raw-appserver-events.jsonl"):
        payload = row.get("payload")
        if not isinstance(payload, dict) or payload.get("method") != "turn/start" or row.get("direction") != "client_to_server":
            continue
        params = payload.get("params") if isinstance(payload.get("params"), dict) else {}
        for item in params.get("input", []):
            if isinstance(item, dict) and item.get("type") == "text" and isinstance(item.get("text"), str):
                source = item["text"]
                if "Development request:\n" in source:
                    task = source.split("Development request:\n", 1)[1].strip()
                    if task:
                        return task
    raise ValueError(f"Cannot recover an exact root task from {run_dir}")


def inspect_trace(raw: list[dict[str, Any]], status: dict[str, Any]) -> dict[str, Any]:
    root = status.get("root_thread_id")
    started: set[str] = set()
    spawn_calls: set[str] = set()
    children: set[str] = set()
    children_via_parent: set[str] = set()
    subagent_activity_events = 0
    reads: dict[int, dict[str, Any]] = {}
    paginated_requests: dict[int, dict[str, Any]] = {}
    replies: dict[int, dict[str, Any]] = {}
    root_file_changes = 0
    child_file_changes = 0
    for row in raw:
        payload = row.get("payload")
        if not isinstance(payload, dict):
            continue
        method = payload.get("method")
        params = payload.get("params") if isinstance(payload.get("params"), dict) else {}
        item = params.get("item") if isinstance(params.get("item"), dict) else {}
        if method == "thread/started":
            thread = params.get("thread") if isinstance(params.get("thread"), dict) else {}
            if isinstance(thread.get("id"), str):
                started.add(thread["id"])
                if thread.get("parentThreadId") == root:
                    children_via_parent.add(thread["id"])
        if method in ("item/started", "item/completed"):
            if item.get("type") == "subAgentActivity":
                subagent_activity_events += 1
            if item.get("type") == "collabAgentToolCall" and item.get("tool") == "spawnAgent":
                if isinstance(item.get("id"), str):
                    spawn_calls.add(item["id"])
                for tid in item.get("receiverThreadIds", []):
                    if isinstance(tid, str) and tid:
                        children.add(tid)
            if method == "item/completed" and item.get("type") == "fileChange":
                if params.get("threadId") == root:
                    root_file_changes += 1
                else:
                    child_file_changes += 1
        rid = payload.get("id")
        if isinstance(rid, int):
            if row.get("direction") == "client_to_server" and method == "thread/read":
                reads[rid] = params
            if row.get("direction") == "client_to_server" and method in {"thread/turns/list", "thread/items/list"}:
                paginated_requests[rid] = {"method": method, "params": params}
            if row.get("direction") == "server_to_client" and ("result" in payload or "error" in payload):
                replies[rid] = payload
    children.update(children_via_parent)
    history = []
    for rid, request in sorted(reads.items()):
        response = replies.get(rid, {})
        result = response.get("result") if isinstance(response.get("result"), dict) else {}
        thread = result.get("thread") if isinstance(result.get("thread"), dict) else {}
        turns = thread.get("turns")
        history.append({"thread_id": request.get("threadId"), "include_turns": request.get("includeTurns"), "response_received": bool(response), "returned_thread_id": thread.get("id"), "turns_count": len(turns) if isinstance(turns, list) else None, "error": response.get("error")})
    paginated_history = []
    for rid, request in sorted(paginated_requests.items()):
        response = replies.get(rid, {})
        result = response.get("result") if isinstance(response.get("result"), dict) else {}
        data = result.get("data")
        paginated_history.append({
            "request_id": rid,
            "method": request["method"],
            "thread_id": request["params"].get("threadId"),
            "turn_id": request["params"].get("turnId"),
            "cursor": request["params"].get("cursor"),
            "response_received": bool(response),
            "error": response.get("error"),
            "data_count": len(data) if isinstance(data, list) else None,
            "next_cursor": result.get("nextCursor"),
            "data_is_list": isinstance(data, list),
        })
    paginated_by_child: dict[str, list[dict[str, Any]]] = {}
    for page in paginated_history:
        thread_id = page.get("thread_id")
        if isinstance(thread_id, str):
            paginated_by_child.setdefault(thread_id, []).append(page)

    def paginated_complete(thread_id: str) -> bool:
        pages = paginated_by_child.get(thread_id, [])
        turn_pages = [p for p in pages if p["method"] == "thread/turns/list"]
        item_pages = [p for p in pages if p["method"] == "thread/items/list"]
        if not turn_pages or not item_pages:
            return False
        if any(
            not p["response_received"] or p["error"] is not None
            or not p["data_is_list"] or p["data_count"] is None
            for p in pages
        ):
            return False
        # A terminal page must be observed for both lists. This rejects a
        # metadata response or a page whose cursor chain was interrupted.
        if not any(p["next_cursor"] is None for p in turn_pages):
            return False
        if not any(p["next_cursor"] is None for p in item_pages):
            return False
        # The paired list responses and terminal cursor are sufficient for
        # transport-level recovery; semantic item identity is evaluated by
        # the runtime history reader itself.
        return bool(item_pages)
    observed = status.get("observed_children") or []
    roles = sorted({record.get("agent_role") for record in observed if isinstance(record, dict) and isinstance(record.get("agent_role"), str)})
    legacy_complete = bool(children) and all(any(h["thread_id"] == tid and h["include_turns"] is True and h["returned_thread_id"] == tid and isinstance(h["turns_count"], int) and h["turns_count"] > 0 and not h["error"] for h in history) for tid in children)
    paginated_complete_children = bool(children) and all(paginated_complete(tid) for tid in children)
    return {"native_spawn_calls": len(spawn_calls), "native_child_threads": sorted(children), "child_threads_via_parent": sorted(children_via_parent), "subagent_activity_events": subagent_activity_events, "spawn_receiver_threads": sorted(children - children_via_parent), "thread_started_ids": sorted(started), "observed_children": observed, "observed_roles": roles, "native_child_history_reads": history, "paginated_child_history": paginated_history, "full_child_history_confirmed": legacy_complete or paginated_complete_children, "full_child_history_mode": "thread/read" if legacy_complete else ("paginated" if paginated_complete_children else None), "root_file_change_events": root_file_changes, "other_file_change_events": child_file_changes}


def run_smoke(*, label: str, run_id: str, target: Path, prompt_file: Path, repository: str, base_sha: str, timeout: float, codex: str, report_dir: Path) -> dict[str, Any]:
    cmd = [sys.executable, str(ROOT / "scripts" / "run_observational_core_v1.py"), "--run-id", run_id, "--target-repo", str(target), "--prompt-file", str(prompt_file), "--repository", repository, "--base-sha", base_sha, "--timeout", str(timeout), "--codex-executable", codex]
    result: dict[str, Any] = {"label": label, "run_id": run_id, "target_checkout": str(target), "prompt_file": str(prompt_file), "command": cmd}
    try:
        proc = run_command(cmd, cwd=ROOT, timeout=timeout + 180)
        result["runner_exit_code"] = proc.returncode
        (report_dir / f"{label}-runner.stdout.log").write_text(proc.stdout, encoding="utf-8")
        (report_dir / f"{label}-runner.stderr.log").write_text(proc.stderr, encoding="utf-8")
    except subprocess.TimeoutExpired as exc:
        result["runner_exit_code"] = None
        result["runner_error"] = f"outer process timeout: {exc}"
    run_dir = ROOT / ".framework" / "runs" / run_id
    status = read_json(run_dir / "observational-execution-status.json")
    raw = read_jsonl(run_dir / "raw-appserver-events.jsonl")
    result["status"] = {key: status.get(key) for key in ("technical_status", "capture_status", "app_server_exit_code", "root_thread_id", "root_turn_id", "error", "active_or_unresolved_children", "metadata_recovery_errors")}
    result["trace"] = inspect_trace(raw, status)
    result["raw_event_count"] = len(raw)
    git_status = run_command(["git", "-C", str(target), "status", "--porcelain"], timeout=30)
    result["target_git_status"] = git_status.stdout.splitlines() if git_status.returncode == 0 else ["ERROR: " + git_status.stderr]
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Execute Core-V1 D1 (controlled) and D2 (autonomous) through the real App Server, retaining evidence.")
    parser.add_argument("--from-run-id")
    parser.add_argument("--fixture-repo", type=Path)
    parser.add_argument("--base-sha")
    parser.add_argument("--task-file", type=Path)
    parser.add_argument("--repository")
    parser.add_argument("--timeout", type=float, default=1200)
    parser.add_argument("--codex-executable")
    parser.add_argument("--skip-regression", action="store_true")
    parser.add_argument("--preflight-only", action="store_true")
    args = parser.parse_args()
    framework = ROOT.resolve()
    old_manifest: dict[str, Any] = {}
    prior_run: Path | None = None
    if args.from_run_id:
        prior_run = framework / ".framework" / "runs" / args.from_run_id
        old_manifest = read_json(prior_run / "run-manifest.json")
        if not old_manifest:
            parser.error(f"reference run manifest missing: {prior_run}")
    fixture_arg = args.fixture_repo or (Path(old_manifest["target_repo_path"]) if old_manifest.get("target_repo_path") else None)
    base_sha = args.base_sha or old_manifest.get("base_sha")
    repository = args.repository or old_manifest.get("repository")
    if fixture_arg is None or base_sha is None or not repository:
        parser.error("Provide --from-run-id or all of --fixture-repo, --base-sha and --repository")
    fixture = fixture_arg.resolve(strict=True)
    task_content = args.task_file.resolve(strict=True).read_text(encoding="utf-8") if args.task_file else (original_task_from_run(prior_run) if prior_run else None)
    if task_content is None:
        parser.error("Provide --task-file or a reference run containing a root turn/start input")
    if not fixture.is_dir() or fixture == framework or framework in fixture.parents:
        parser.error("Fixture must be a separate Git repository outside the framework")
    if not isinstance(base_sha, str) or not SHA_RE.fullmatch(base_sha):
        parser.error("--base-sha requires a full 40-character Git commit SHA")
    if not task_content.strip():
        parser.error("--task-file is empty")
    sha = run_command(["git", "-C", str(fixture), "rev-parse", "--verify", base_sha + "^{commit}"], timeout=30)
    if sha.returncode or sha.stdout.strip().lower() != base_sha.lower():
        parser.error("Base SHA cannot be resolved to the exact fixture commit")
    codex = args.codex_executable or shutil.which("codex.cmd") or shutil.which("codex")
    if not codex:
        parser.error("Codex CLI is missing from PATH")
    version = run_command([codex, "--version"], timeout=30)
    if version.returncode:
        parser.error("codex --version failed")
    if args.preflight_only:
        print(json.dumps({"ready": True, "codex_version": version.stdout.strip(), "framework": str(framework), "fixture": str(fixture), "base_sha": base_sha}, indent=2))
        return 0
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:6]
    report_dir = fixture.parent / f"{fixture.name}-d1-d2-{stamp}"
    report_dir.mkdir(parents=False, exist_ok=False)
    report: dict[str, Any] = {"session": stamp, "baseline_sha": run_command(["git", "-C", str(framework), "rev-parse", "HEAD"]).stdout.strip(), "codex_version": version.stdout.strip(), "fixture_base_sha": base_sha, "reference_run_id": args.from_run_id, "reference_framework_head": old_manifest.get("framework_head"), "report_dir": str(report_dir), "regression": None, "smokes": []}
    summary = report_dir / "summary.json"
    def save() -> None:
        summary.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    try:
        if not args.skip_regression:
            regression = run_command([sys.executable, "-m", "pytest", "tests", "-q"], cwd=framework, timeout=600)
            report["regression"] = {"exit_code": regression.returncode, "stdout": regression.stdout, "stderr": regression.stderr}
            save()
            if regression.returncode:
                return 2
        for label in ("d1", "d2"):
            worktree = report_dir / f"worktree-{label}"
            checkout = run_command(["git", "-C", str(fixture), "worktree", "add", "--detach", str(worktree), base_sha], timeout=120)
            if checkout.returncode:
                report["smokes"].append({"label": label, "error": checkout.stderr})
                save()
                return 2
            prompt = report_dir / f"{label}-prompt.txt"
            if label == "d1":
                prompt.write_text("Act as the Core-V1 root Orchestrator. Delegate exactly one native Decomposer specialist, wait for its completed result, and report only the observed result. Do not modify the target repository.\n\nDevelopment request:\n" + task_content, encoding="utf-8")
            else:
                prompt.write_text("Development request:\n" + task_content, encoding="utf-8")
            item = run_smoke(label=label, run_id=f"H1-D1-D2-{label.upper()}-{stamp}", target=worktree, prompt_file=prompt, repository=repository, base_sha=base_sha, timeout=args.timeout, codex=codex, report_dir=report_dir)
            report["smokes"].append(item)
            save()
        d1, d2 = report["smokes"]
        d1_ok = d1.get("trace", {}).get("native_spawn_calls", 0) >= 1 and d1.get("trace", {}).get("full_child_history_confirmed") is True
        d2_ok = d2.get("trace", {}).get("native_spawn_calls", 0) >= 1 and d2.get("trace", {}).get("full_child_history_confirmed") is True
        report["diagnostic"] = {"D1_DELEGATION_AND_HISTORY": "PASS" if d1_ok else "FAIL", "D2_AUTONOMOUS_DELEGATION": "PASS" if d2_ok else "FAIL"}
        save()
        return 0 if d1_ok and d2_ok else 3
    finally:
        save()


if __name__ == "__main__":
    raise SystemExit(main())
