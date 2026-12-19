from __future__ import annotations

import argparse
import json
from pathlib import Path

from core_v1.d5_audit import audit_provenance
from core_v1.run import RunWorkspace


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", required=True)
    args = parser.parse_args()
    print(json.dumps(audit_provenance(RunWorkspace(Path('.'), args.run_id)), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
