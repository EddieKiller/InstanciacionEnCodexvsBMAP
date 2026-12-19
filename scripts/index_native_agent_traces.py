"""Build a nonsemantic index of already captured raw agent traces; no App Server calls."""
from __future__ import annotations

import argparse
from pathlib import Path

from core_v1.native_trace_index import write_native_trace_index

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser(description="Index native evidence from an existing run.")
    parser.add_argument("--run-id", required=True)
    args = parser.parse_args()
    if not args.run_id or any(part in args.run_id for part in ("/", "\\", "..")):
        parser.error("--run-id must be a single simple identifier")
    output = write_native_trace_index(ROOT / ".framework" / "runs" / args.run_id)
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
