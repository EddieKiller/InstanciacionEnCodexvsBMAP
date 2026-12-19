from __future__ import annotations

import argparse
import json
from pathlib import Path

from core_v1.featurebench import sanitize_task_row, write_task_descriptor


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Create an agent-visible FeatureBench task descriptor containing "
            "only repository, base SHA and problem statement."
        )
    )
    parser.add_argument("--input", required=True, help="Official task JSON row")
    parser.add_argument("--output", required=True)
    parser.add_argument("--label", required=True)
    parser.add_argument("--dataset-version", default="V1.1")
    parser.add_argument("--split", default="full")
    args = parser.parse_args()

    source = json.loads(Path(args.input).read_text(encoding="utf-8"))
    task = sanitize_task_row(
        source,
        label=args.label,
        dataset_version=args.dataset_version,
        split=args.split,
    )
    write_task_descriptor(args.output, task)
    print(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
