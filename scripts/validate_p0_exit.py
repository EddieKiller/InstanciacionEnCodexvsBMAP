from __future__ import annotations

import argparse
import json
from pathlib import Path

from core_v1.featurebench import (
    final_changeset_approved,
    oracle_result_is_valid,
)
from core_v1.pilot_validation import validate_pilot_evidence
from core_v1.run import RunWorkspace
from core_v1.storage import read_jsonl, sha256_text, write_json


ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Validate Core-V1 technical Pilot exit criteria."
    )
    parser.add_argument("--run-id", default="P0-FEATUREBENCH")
    parser.add_argument(
        "--featurebench-eval",
        default="evaluation/featurebench/p0-featurebench-eval-invocation.json",
    )
    parser.add_argument(
        "--output",
        default="evaluation/featurebench/p0-exit-validation.json",
    )
    parser.add_argument(
        "--prediction",
        default="evaluation/featurebench/p0-prediction.jsonl",
    )
    args = parser.parse_args()

    workspace = RunWorkspace(ROOT, args.run_id)
    conformance_path = workspace.run_dir / "conformance-final.json"
    if not conformance_path.exists():
        raise RuntimeError("conformance-final.json is missing")
    conformance = json.loads(
        conformance_path.read_text(encoding="utf-8")
    )
    manifest = workspace.manifest()
    events = read_jsonl(workspace.framework_events_path)
    bindings = read_jsonl(workspace.bindings_path)
    raw = read_jsonl(workspace.raw_events_path)

    dimensions = conformance.get("dimensions", {})
    pilot_checks = validate_pilot_evidence(
        raw=raw,
        bindings=bindings,
        events=events,
        artifacts=[row.to_dict() for row in workspace.artifacts.all()],
        manifest=manifest,
        conformance=conformance,
        schema_dir=ROOT / ".framework" / "schemas",
    )

    changesets = [
        row
        for row in workspace.artifacts.all()
        if row.artifact_type == "ChangeSet"
    ]
    final_change = max(
        changesets,
        key=lambda row: row.revision,
        default=None,
    )
    reconstructibility = [
        event
        for event in events
        if event.get("event")
        == "CHANGESET_RECONSTRUCTIBILITY_VALIDATED"
        and event.get("status") == "PASS"
        and final_change is not None
        and (event.get("artifact") or {}).get("artifact_id")
        == final_change.artifact_id
        and (event.get("artifact") or {}).get("revision")
        == final_change.revision
        and event.get("expected_digest") == final_change.digest
        and event.get("reconstructed_digest") == final_change.digest
    ]

    eval_path = ROOT / args.featurebench_eval
    evaluator = (
        json.loads(eval_path.read_text(encoding="utf-8"))
        if eval_path.exists()
        else None
    )

    final_patch_valid = (
        final_change is not None
        and (ROOT / final_change.ref).is_file()
        and sha256_text(
            (ROOT / final_change.ref).read_text(encoding="utf-8")
        ) == final_change.digest
    )
    criteria = {
        **pilot_checks,
        "C8_final_changeset_reconstructible": bool(
            reconstructibility
            and final_patch_valid
            and any(
                event.get("base_sha") == manifest.get("base_sha")
                for event in reconstructibility
            )
        ),
        "C9_external_featurebench_result_valid": (
            final_change is not None
            and final_changeset_approved(
                events, final_change=final_change.to_dict()
            )
            and oracle_result_is_valid(
                evaluator,
                run_dir=workspace.run_dir,
                instance_id=str(manifest.get("instance_id") or ""),
                run_id=args.run_id,
                final_changeset=final_change.to_dict(),
                prediction_path=ROOT / args.prediction,
            )
        ),
    }

    gate_approved = any(
        event.get("event") == "GATE_DECIDED"
        and event.get("gate_id") == "S07/S08"
        and event.get("status") == "APPROVED"
        for event in events
    )
    run_completed = any(
        event.get("event") == "RUN_COMPLETED"
        for event in events
    )

    result = {
        "run_id": args.run_id,
        "framework_head": manifest.get("instrumentation_version"),
        "criteria": criteria,
        "gate_s07_s08_approved": gate_approved,
        "run_completed": run_completed,
        "critical_violations": conformance.get(
            "critical_violations",
            [],
        ),
        "process_profile": {
            name: {
                "C_d": value.get("C_d"),
                "E_d": value.get("E_d"),
                "counts": value.get("counts"),
            }
            for name, value in dimensions.items()
            if isinstance(value, dict)
        },
        "technical_pilot_exit": (
            all(criteria.values())
            and gate_approved
            and run_completed
        ),
    }
    write_json(ROOT / args.output, result)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["technical_pilot_exit"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
