"""D5 vertical smoke: native Decomposer result -> S01 PENDING."""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from core_v1.d5_materialization import materialize_s01
from core_v1.run import RunWorkspace


ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--target-repo", type=Path, required=True)
    parser.add_argument("--prompt-file", type=Path, required=True)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--base-sha", required=True)
    parser.add_argument("--timeout", type=float, default=1200.0)
    args = parser.parse_args()
    command = [
        sys.executable, str(ROOT / "scripts" / "run_observational_core_v1.py"),
        "--run-id", args.run_id, "--target-repo", str(args.target_repo),
        "--prompt-file", str(args.prompt_file), "--repository", args.repository,
        "--base-sha", args.base_sha, "--timeout", str(args.timeout),
    ]
    completed = subprocess.run(command, cwd=ROOT, text=True)
    if completed.returncode != 0:
        return completed.returncode
    result = materialize_s01(RunWorkspace(ROOT, args.run_id))
    import json
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
