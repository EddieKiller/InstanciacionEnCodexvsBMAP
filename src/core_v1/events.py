from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .storage import append_jsonl, read_jsonl


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class FrameworkEventStore:
    def __init__(self, path: str | Path, run_id: str | None = None) -> None:
        self.path = Path(path)
        self.run_id = run_id

    def append(self, event: str, *, layer: str, timestamp: str | None = None,
               evidence_ref: str | None = None, **data: Any) -> dict[str, Any]:
        record = {
            "event": event,
            "layer": layer,
            "timestamp": timestamp or utc_now(),
            "run_id": self.run_id,
            "evidence_ref": evidence_ref,
            **data,
        }
        append_jsonl(self.path, record)
        return record

    def read(self) -> list[dict[str, Any]]:
        return read_jsonl(self.path)
