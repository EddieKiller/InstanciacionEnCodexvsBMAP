from __future__ import annotations

import argparse
from pathlib import Path

from core_v1.protocol import GateRecorder
from core_v1.run import RunWorkspace
from core_v1.storage import read_jsonl


ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Record an explicit HumanActor decision for a pending Core-V1 Gate."
    )
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--gate", required=True, choices=["S01", "S02", "S07/S08"])
    parser.add_argument(
        "--decision",
        required=True,
        choices=["APPROVED", "REJECTED"],
    )
    parser.add_argument("--human-actor-id", required=True)
    parser.add_argument("--feedback")
    args = parser.parse_args()

    workspace = RunWorkspace(ROOT, args.run_id)
    events = read_jsonl(workspace.framework_events_path)
    requested = any(
        event.get("event") == "GATE_REQUESTED"
        and (event.get("gate") or {}).get("gate_id") == args.gate
        for event in events
    )
    if not requested:
        raise RuntimeError(f"Gate {args.gate} has not been requested")
    already_decided = any(
        event.get("event") == "GATE_DECIDED"
        and event.get("gate_id") == args.gate
        for event in events
    )
    if already_decided:
        raise RuntimeError(f"Gate {args.gate} already has a decision")

    # A feedback request is not a human approval. Require the specialist
    # to publish/refresh the review set before approving the Gate.
    if args.decision == "APPROVED":
        requests = [
            (i, e) for i, e in enumerate(events)
            if e.get("event") == "GATE_REQUESTED"
            and (e.get("gate") or {}).get("gate_id") == args.gate
        ]
        if len(requests) != 1:
            raise RuntimeError("Approval requires exactly one original Gate request")
        start, req = requests[0]
        updates = [
            (i, e) for i, e in enumerate(events)
            if i > start and e.get("event") == "GATE_REVIEW_UPDATED"
            and e.get("gate_id") == args.gate
        ]
        feedbacks = [i for i, e in updates
                     if e.get("review_update_kind") == "HUMAN_FEEDBACK"]
        refreshes = [
            (i, e) for i, e in updates
            if e.get("review_update_kind") == "ARTIFACT_REFRESH"
        ]
        if feedbacks and (
            not refreshes or refreshes[-1][0] <= feedbacks[-1]
        ):
            raise RuntimeError(
                "Cannot approve pending human feedback without Artifact refresh"
            )
        refs = (
            refreshes[-1][1].get("reviewed_artifact_refs", [])
            if refreshes
            else req["gate"].get("reviewed_artifact_refs", [])
        )
        if not refs:
            raise RuntimeError("Cannot approve an empty review set")
        for ref in refs:
            if not isinstance(ref, dict):
                raise RuntimeError("Malformed Gate review ArtifactRef")
            latest = workspace.artifacts.latest(str(ref.get("artifact_id")))
            if (latest is None
                    or latest.revision != ref.get("revision")
                    or latest.artifact_type != ref.get("artifact_type")):
                raise RuntimeError(
                    "Cannot approve stale Gate Artifact revisions"
                )

    GateRecorder(workspace.events).decide(
        gate_id=args.gate,
        decision=args.decision,
        human_actor_id=args.human_actor_id,
        feedback=args.feedback,
    )
    print(f"{args.gate}={args.decision}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
