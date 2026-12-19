"""Live Codex 0.166.0 observability smoke (requires local Codex auth).

Not a formal P0 run. Executes one real Architect subagent, then checks
whether the native child thread was recorded with the full Artifact INPUT.
From repo root:
    python scripts/smoke_core_v1_input_observability_live.py
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
from pathlib import Path
from uuid import uuid4

from core_v1.run import RunWorkspace
from core_v1.runtime import CoreV1Runtime
from core_v1.storage import read_jsonl, sha256_text
from core_v1.trace_collector import AppServerClient, RawTraceCollector


ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser(description="Real native child-input smoke")
    parser.add_argument("--run-id", default="SMOKE-INPUT-LIVE")
    parser.add_argument(
        "--check-sequential",
        action="store_true",
        help="After Architect, dispatch one Decomposer in the same session "
             "to test slot reuse with max_concurrent_threads_per_session=1",
    )
    args = parser.parse_args()
    codex = shutil.which("codex.cmd") or shutil.which("codex")
    if not codex:
        raise RuntimeError("Codex CLI missing; run on your authenticated machine")
    workspace = RunWorkspace(ROOT, args.run_id)
    if workspace.run_dir.exists():
        raise FileExistsError("Smoke Run exists; use a different --run-id")
    framework_sha = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
    ).strip()
    workspace.initialize({
        "run_id": args.run_id, "run_kind": "synthetic_smoke",
        "repository": "CoreV1/observability-smoke", "base_sha": framework_sha,
        "benchmark": "synthetic", "instance_id": "OBS-SMOKE",
        "model": "configured", "reasoning_effort": "configured",
        "sandbox_mode": "workspace-write",
        "pim_domain_version": "Core-V1-v5",
        "pim_sequence_version": "Core-V1-v5",
        "obligations_version": "Core-V1-v8",
        "instrumentation_version": framework_sha,
        "normalizer_version": framework_sha,
        "analyzer_version": framework_sha,
    })
    unique = uuid4().hex
    spec_text = (
        "# Synthetic Specification\n"
        f"Observability sentinel: {unique}\n"
        "Architect shall inspect this exact input as context; no workspace "
        "files need to be changed.\n"
    )
    path = workspace.run_dir / "artifacts" / "spec.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(spec_text, encoding="utf-8")
    spec = workspace.artifacts.publish(
        artifact_id="A:Specification:OBS",
        artifact_type="Specification",
        ref=path.relative_to(ROOT).as_posix(),
        digest=sha256_text(spec_text),
        logical_producer_agent_id="A:OBS:DEC",
        logical_producer_role="decomposer",
    )
    collector = RawTraceCollector(workspace.raw_events_path)
    client = AppServerClient(
        collector, executable=codex, strict_config=True, cwd=ROOT,
        stderr_path=workspace.run_dir / "codex.stderr.log",
    )
    try:
        client.initialize()
        runtime = CoreV1Runtime(workspace=workspace, client=client)
        root = runtime.start_root(agent_id="A:OBS:OR", ephemeral=False)
        dispatch = runtime.dispatch_specialist(
            root_thread_id=root.thread_id,
            role_profile_id="architect",
            agent_id="A:OBS:AR",
            prompt=(
                "Act as the Core-V1 root Orchestrator. Spawn precisely one "
                "architect specialist; forward the complete Specification "
                "below verbatim to that specialist as its task input. "
                "Do not spawn any other specialist, change files or "
                "perform extra work. Call wait_agent until Architect "
                "completes and read its final answer. "
                "Do NOT call close_agent in the delegation turn: "
                "Core-V1 will capture the child thread evidence first "
                "and request cleanup in a separate root turn. "
                "Return a short summary based on the actual "
                "Architect result, not just the spawn receipt.\n\n"
                f"--- SPECIFICATION ---\n{spec_text}--- END ---\n"
            ),
            timeout=600,
        )
        # Use the same recorder as formal P0, not a smoke-only classifier.
        from run_core_v1_case import _observe
        _observe(
            workspace, role="architect", agent_id="A:OBS:AR",
            artifact=spec, source_kind="HANDOFF", dispatch=dispatch,
        )
        events = read_jsonl(workspace.framework_events_path)
        inputs = [
            row for row in events if row.get("event") in (
                "ROLE_ARTIFACT_INPUT_OBSERVED", "ROLE_ARTIFACT_INPUT_PRESENTED"
            )
        ]
        observed = bool(inputs and inputs[-1]["event"] ==
                        "ROLE_ARTIFACT_INPUT_OBSERVED")
        print("SURFACE=LIVE_CODEX_APP_SERVER")
        print(f"FRAMEWORK_HEAD={framework_sha}")
        print(f"RUN_ID={args.run_id}")
        print(f"CHILD_THREAD_ID={dispatch.child_thread_id}")
        print(f"CHILD_TURN_ID={dispatch.child_turn_id}")
        print(f"ROOT_EPHEMERAL={root.thread.get('ephemeral', 'unknown')}")
        print(f"CHILD_EPHEMERAL={dispatch.child_thread.get('ephemeral', 'unknown')}")
        print(f"NATIVE_INPUT_TEXT_COUNT={len(dispatch.child_input_texts)}")
        print(f"WAIT_EVIDENCE={dispatch.child_wait_evidence_ref}")
        print(f"CLOSE_EVIDENCE={dispatch.child_close_evidence_ref or 'not_observed'}")
        print(f"INPUT_STATE={'OBSERVED' if observed else 'NOT_OBSERVABLE'}")
        print("RAW_EVIDENCE=" + str(inputs[-1].get("evidence_ref") if inputs else "missing"))
        if args.check_sequential:
            # A second sequential subagent in the SAME App Server session
            # tests whether the one-slot limit is actually reusable. This
            # is an operational smoke, not a Core-V1 semantic handoff.
            second = runtime.dispatch_specialist(
                root_thread_id=root.thread_id,
                role_profile_id="decomposer",
                agent_id="A:OBS:DC:02",
                prompt=(
                    "Act solely as Core-V1 root Orchestrator. Spawn exactly "
                    "one configured decomposer specialist and assign: "
                    "'Draft a two-sentence synthetic requirement for a "
                    "read-only documentation comment.' Wait for the "
                    "decomposer final result using wait_agent, then "
                    "do NOT close the child before replying; the framework "
                    "closes it after capturing the native trace. Do not "
                    "modify any files or spawn any other agent. Return "
                    "the actual decomposer result in one sentence."
                ),
                timeout=600,
            )
            print("SEQUENTIAL_DISPATCH=PASS")
            print(f"SECOND_ROLE={second.role_profile_id}")
            print(f"SECOND_WAIT_EVIDENCE={second.child_wait_evidence_ref}")
            print(f"SECOND_CLOSE_EVIDENCE={second.child_close_evidence_ref or 'not_observed'}")
        print("RESULT=PASS" if observed else "RESULT=INCONCLUSIVE")
        # Inconclusive is not a false conformance PASS.
        return 0 if observed else 2
    finally:
        client.stop()


if __name__ == "__main__":
    raise SystemExit(main())
