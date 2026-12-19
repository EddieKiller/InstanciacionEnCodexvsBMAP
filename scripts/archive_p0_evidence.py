from __future__ import annotations

import sys

from archive_core_v1_evidence import main


if __name__ == "__main__":
    defaults = [
        "--run-id",
        "P0-FEATUREBENCH",
        "--label",
        "P0",
        "--prediction",
        "evaluation/featurebench/p0-prediction.jsonl",
        "--featurebench-eval",
        "evaluation/featurebench/p0-featurebench-eval-invocation.json",
        "--exit-validation",
        "evaluation/featurebench/p0-exit-validation.json",
    ]
    sys.argv = [sys.argv[0], *defaults, *sys.argv[1:]]
    raise SystemExit(main())
