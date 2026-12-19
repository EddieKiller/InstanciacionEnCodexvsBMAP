from __future__ import annotations

import argparse
import json
from pathlib import Path

from core_v1.conformance import ConformanceAnalyzer
from core_v1.events import utc_now
from core_v1.run import RunWorkspace
from core_v1.storage import read_jsonl, write_json


ROOT = Path(__file__).resolve().parents[1]


def load_contracts() -> dict:
    import tomllib
    return tomllib.loads(
        (ROOT / ".framework" / "contracts.toml").read_text(
            encoding="utf-8"
        )
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Close a Core-V1 run only after explicit S07/S08 approval."
    )
    parser.add_argument("--run-id", required=True)
    args = parser.parse_args()

    workspace = RunWorkspace(ROOT, args.run_id)
    events = read_jsonl(workspace.framework_events_path)
    if any(event.get("event") == "RUN_COMPLETED" for event in events):
        raise RuntimeError("run is already completed")

    # Core-V1 evaluation is passive: this utility records the operator's
    # closure action but does not enforce semantic conformance. If S07/S08
    # was not APPROVED, or a critical condition remains, ConformanceAnalyzer
    # must preserve that behavior as CG09/CV03/CV05 evidence.
    workspace.events.append(
        "RUN_COMPLETED",
        layer="semantic",
        gate_id="S07/S08",
    )

    manifest = workspace.manifest()
    manifest["finished_at"] = utc_now()
    write_json(workspace.manifest_path, manifest)

    events = read_jsonl(workspace.framework_events_path)
    result = ConformanceAnalyzer(
        events,
        [row.to_dict() for row in workspace.artifacts.all()],
        manifest,
        contracts=load_contracts(),
    ).analyze()
    write_json(workspace.run_dir / "conformance-final.json", result)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
