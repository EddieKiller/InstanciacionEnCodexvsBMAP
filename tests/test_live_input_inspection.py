"""Pure offline diagnostics for an existing authenticated Codex run."""
from __future__ import annotations

import sys
from pathlib import Path

from core_v1.observations import observe_role_artifact_input
from core_v1.run import RunWorkspace
from core_v1.storage import append_jsonl, sha256_text

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from inspect_core_v1_input_live import inspect_existing_run  # noqa: E402


SPEC = (
    "# Synthetic Specification\n"
    "Observability sentinel: 1234567890abcdef1234567890abcdef\n"
    "Architect shall inspect this exact input as context; no workspace "
    "files need to be changed.\n"
)


def make_run(tmp_path: Path, received: str, *, persisted: bool = True):
    workspace = RunWorkspace(tmp_path, "SMOKE-INPUT-TEST")
    workspace.initialize({
        "run_id": workspace.run_id, "repository": "test/core",
        "base_sha": "abcdef",
    })
    spec_path = workspace.run_dir / "artifacts" / "spec.md"
    spec_path.parent.mkdir(exist_ok=True)
    spec_path.write_text(SPEC, encoding="utf-8")
    artifact = workspace.artifacts.publish(
        artifact_id="A:Specification:TEST",
        artifact_type="Specification",
        ref=spec_path.relative_to(tmp_path).as_posix(),
        digest=sha256_text(SPEC),
        logical_producer_agent_id="DEC",
        logical_producer_role="decomposer",
    )
    observe_role_artifact_input(
        workspace.events,
        role="architect",
        agent_id="A:ARCH",
        artifact=artifact.as_ref(),
        source_kind="HANDOFF",
        evidence_ref="raw:s:3",
        thread_id="CHILD",
        turn_id="CHILD-TURN",
        observed_consumption=False,
    )
    append_jsonl(workspace.raw_events_path, {
        "captured_at": "2026-11-11T18:00:00Z",
        "direction": "client_to_server", "evidence_ref": "raw:s:1",
        "payload": {
            "id": 5,
            "method": "thread/read",
            "params": {"threadId": "CHILD", "includeTurns": True},
        },
    })
    payload = {
        "id": 5,
        "result": {"thread": {
            "id": "CHILD",
            "turns": [{
                "id": "CHILD-TURN", "status": "completed",
                "itemsView": "full", "items": [{
                    "type": "userMessage",
                    "content": [{"type": "text", "text": received}],
                }],
            }],
        }},
    } if persisted else {
        "id": 5, "error": {
            "code": -32600,
            "message": "ephemeral threads do not support includeTurns",
        },
    }
    append_jsonl(workspace.raw_events_path, {
        "captured_at": "2026-11-11T18:00:01Z",
        "direction": "server_to_client", "evidence_ref": "raw:s:2",
        "payload": payload,
    })
    return workspace, spec_path


def test_offline_inspection_exact_native_spec(tmp_path):
    ws, _ = make_run(tmp_path, "delegated task: " + SPEC)
    report = inspect_existing_run(tmp_path, ws.run_id)
    assert report["SPEC_DIGEST_MATCH"] is True
    assert report["CHILD_INPUT_TEXT_COUNT"] == 1
    assert report["EXACT_SPEC_SUBSTRING"] is True
    assert report["RECOMPUTED_NATIVE_PROOF_METHOD_OFFLINE"] == "NATIVE_CHILD_INPUT_EXACT_ARTIFACT"
    assert report["EOL_NORMALIZED_SPEC_SUBSTRING"] is True
    assert report["SPEC_SENTINEL_PRESENT"] is True


def test_offline_inspection_distinguishes_newline_only(tmp_path):
    ws, _ = make_run(tmp_path, "delegated task:\r\n" + SPEC.replace("\n", "\r\n"))
    report = inspect_existing_run(tmp_path, ws.run_id)
    assert report["EXACT_SPEC_SUBSTRING"] is False
    assert report["EOL_NORMALIZED_SPEC_SUBSTRING"] is True
    assert report["RECOMPUTED_NATIVE_PROOF_METHOD_OFFLINE"] == (
        "NATIVE_CHILD_INPUT_SPEC_LINE_EDGE_EQUIVALENT"
    )


def test_offline_inspection_line_edge_variation_has_distinct_native_method(tmp_path):
    received = (
        "Delegate to architect:\n"
        "  # Synthetic Specification \n"
        "Observability sentinel: 1234567890abcdef1234567890abcdef   \n"
        " Architect shall inspect this exact input as context; no workspace "
        "files need to be changed.\n"
    )
    ws, _ = make_run(tmp_path, received)
    report = inspect_existing_run(tmp_path, ws.run_id)
    assert report["ROLE_INPUT_EVENT"] == "ROLE_ARTIFACT_INPUT_PRESENTED"
    assert report["EXACT_SPEC_SUBSTRING"] is False
    assert report["LINE_TRIMMED_SPEC_SUBSTRING_DIAGNOSTIC_ONLY"] is True
    assert report["RECOMPUTED_NATIVE_PROOF_METHOD_OFFLINE"] == (
        "NATIVE_CHILD_INPUT_SPEC_LINE_EDGE_EQUIVALENT"
    )


def test_offline_inspection_does_not_promote_partial_context(tmp_path):
    ws, _ = make_run(
        tmp_path, "See the Observability sentinel: "
        "1234567890abcdef1234567890abcdef, but no full spec",
    )
    report = inspect_existing_run(tmp_path, ws.run_id)
    assert report["EXACT_SPEC_SUBSTRING"] is False
    assert report["EOL_NORMALIZED_SPEC_SUBSTRING"] is False
    assert report["SPEC_SENTINEL_PRESENT"] is True
    assert report["SPEC_BODY_PRESENT"] is False
    assert report["RECOMPUTED_NATIVE_PROOF_METHOD_OFFLINE"] == "NONE"


def test_offline_inspection_surfaces_changed_artifact_digest(tmp_path):
    ws, spec_path = make_run(tmp_path, "delegated task: " + SPEC)
    spec_path.write_text(SPEC + "changed", encoding="utf-8")
    report = inspect_existing_run(tmp_path, ws.run_id)
    assert report["SPEC_DIGEST_MATCH"] is False
    assert report["RECOMPUTED_NATIVE_PROOF_METHOD_OFFLINE"] == "NONE"


def test_offline_inspection_does_not_infer_input_from_rpc_error(tmp_path):
    ws, _ = make_run(tmp_path, SPEC, persisted=False)
    report = inspect_existing_run(tmp_path, ws.run_id)
    assert report["NATIVE_READ_ERROR_PRESENT"] is True
    assert report["CHILD_INPUT_TEXT_COUNT"] == 0
    assert report["EXACT_SPEC_SUBSTRING"] is False


def test_offline_inspection_error_has_no_native_proof(tmp_path):
    ws, _ = make_run(tmp_path, SPEC, persisted=False)
    report = inspect_existing_run(tmp_path, ws.run_id)
    assert report["NATIVE_READ_ERROR_PRESENT"] is True
    assert report["RECOMPUTED_NATIVE_PROOF_METHOD_OFFLINE"] == "NONE"
