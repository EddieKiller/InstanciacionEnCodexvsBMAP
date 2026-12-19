"""Deterministic protocol-fixture smoke; NOT a live Codex execution.

Invoke from repo root: python scripts/smoke_core_v1_input_observability.py
"""
from __future__ import annotations

import tempfile
from pathlib import Path

from core_v1.input_observability import (
    completed_child_input_texts,
    observe_artifact_input,
)
from core_v1.models import ArtifactRecord
from core_v1.storage import sha256_text


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="core-v1-input-smoke-") as directory:
        root = Path(directory)
        content = "Specification r1 contains a unique requirement to verify user input."
        (root / "spec.md").write_text(content, encoding="utf-8")
        spec = ArtifactRecord(
            "A:Specification:SMOKE", "Specification", 1,
            "spec.md", sha256_text(content), "DEC", "decomposer",
        )
        def native(text: str, thread_id: str):
            return {"thread": {"id": thread_id, "turns": [
                {"id": "TURN-CHILD", "status": "completed", "itemsView": "full",
                 "items": [{"id": "input", "type": "userMessage",
                            "content": [{"type": "text", "text": text}]}]},
            ]}}
        def classify(result):
            return observe_artifact_input(
                spec, framework_root=root,
                child_thread_id="CHILD", child_turn_id="TURN-CHILD",
                child_input_texts=completed_child_input_texts(
                    result, thread_id="CHILD", turn_id="TURN-CHILD"
                ),
                child_input_evidence_ref="raw:thread-read:1",
                runtime_events=[], target_repo=None,
            )

        assert classify(native(content, "CHILD")) is not None
        assert classify(native(content, "ROOT")) is None
        assert classify(native("I read Specification r1.", "CHILD")) is None
        print("SMOKE_PROOF_EXACT_CHILD_INPUT=PASS")
        print("SMOKE_REJECT_ROOT_ONLY=PASS")
        print("SMOKE_REJECT_AGENT_CLAIM=PASS")
        print("SMOKE_SURFACE=SIMULATED_CODEX_0_166_PROTOCOL")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
