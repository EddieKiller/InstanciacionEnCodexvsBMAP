from __future__ import annotations

import argparse
from pathlib import Path

from core_v1.models import ArtifactRef
from core_v1.protocol import GateRecorder
from core_v1.run import RunWorkspace
from core_v1.storage import read_jsonl


ROOT = Path(__file__).resolve().parents[1]


def _current_review_refs(events: list[dict], gate_id: str) -> list[ArtifactRef]:
    for event in reversed(events):
        if (
            event.get("event") == "GATE_REVIEW_UPDATED"
            and event.get("gate_id") == gate_id
            and event.get("review_update_kind") == "ARTIFACT_REFRESH"
        ):
            refs = event.get("reviewed_artifact_refs", [])
            return [ArtifactRef(**ref) for ref in refs]
        if (
            event.get("event") == "GATE_REQUESTED"
            and (event.get("gate") or {}).get("gate_id") == gate_id
        ):
            refs = (event.get("gate") or {}).get(
                "reviewed_artifact_refs",
                [],
            )
            return [ArtifactRef(**ref) for ref in refs]
    raise RuntimeError(f"{gate_id} has not been requested")


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Record HumanActor feedback while S07/S08 remains PENDING. "
            "This is not a Gate decision."
        )
    )
    parser.add_argument("--run-id", required=True)
    parser.add_argument(
        "--gate", choices=["S01", "S02", "S07/S08"], default="S07/S08",
        help="S01/S02 PIM optional document revision or S07/S08 security review",
    )
    parser.add_argument("--feedback", required=True)
    parser.add_argument("--human-actor-id", required=True)
    group = parser.add_mutually_exclusive_group(required=False)
    group.add_argument(
        "--requires-implementation-change",
        action="store_true",
    )
    group.add_argument(
        "--no-implementation-change",
        action="store_true",
    )
    args = parser.parse_args()

    if args.gate == "S07/S08":
        if args.requires_implementation_change == args.no_implementation_change:
            parser.error("S07/S08 requires exactly one implementation-change flag")
    elif args.requires_implementation_change or args.no_implementation_change:
        parser.error("S01/S02 feedback revises documents, not implementation")
    workspace = RunWorkspace(ROOT, args.run_id)
    events = read_jsonl(workspace.framework_events_path)
    if any(
        event.get("event") == "GATE_DECIDED"
        and event.get("gate_id") == args.gate
        for event in events
    ):
        raise RuntimeError(f"{args.gate} is already decided")

    feedback_count = sum(
        event.get("event") == "GATE_REVIEW_UPDATED"
        and event.get("gate_id") == args.gate
        and event.get("review_update_kind") == "HUMAN_FEEDBACK"
        for event in events
    )
    if args.gate in {"S01", "S02"} and feedback_count:
        raise RuntimeError(
            f"{args.gate} defines one optional review round (PIM opt, not loop)"
        )
    refs = _current_review_refs(events, args.gate)
    gates = GateRecorder(workspace.events)
    gates.update_review(
        gate_id=args.gate,
        reviewed_artifact_refs=refs,
        update_kind="HUMAN_FEEDBACK",
        feedback=args.feedback,
        human_actor_id=args.human_actor_id,
        requires_implementation_change=(
            args.requires_implementation_change if args.gate == "S07/S08"
            else False
        ),
    )
    print(f"{args.gate}=PENDING")
    print(
        "requires_implementation_change:",
        args.requires_implementation_change,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
