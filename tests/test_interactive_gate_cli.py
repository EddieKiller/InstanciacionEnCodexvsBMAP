"""Terminal HumanActor UI: deterministic mocked CLI, no live Codex needed."""
from __future__ import annotations

from pathlib import Path

import pytest

from core_v1.models import ArtifactRef, ParticipantRef
from core_v1.protocol import GateRecorder
from core_v1.run import RunWorkspace
from core_v1.storage import sha256_text
from scripts import review_core_v1_gate as ui


def _workspace(tmp_path: Path, gate: str, *, risk: bool | None = False):
    ws = RunWorkspace(tmp_path, "P0-FEATUREBENCH")
    ws.initialize({
        "run_id": ws.run_id, "repository": "test/repo", "base_sha": "a" * 40,
        "target_repo_path": str(tmp_path / "metaflow-p0"),
    })
    (tmp_path / "metaflow-p0").mkdir()
    all_refs = {}
    for type_, ident, role in [
        ("Specification", "A:Specification:P0", "decomposer"),
        ("TaskList", "A:TaskList:P0", "decomposer"),
        ("TechnicalPlan", "ArchitectChosenID", "architect"),
        ("SecurityReport", "A:SecurityReport:P0", "securityauditor"),
        ("ChangeSet", "A:ChangeSet:P0", "implementer"),
        ("ExecutionTrace", "A:ExecutionTrace:P0", "verifier"),
    ]:
        p = ws.run_dir / "artifacts" / (type_.lower() + ".md")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(type_ + " contents", encoding="utf-8")
        record = ws.artifacts.publish(
            artifact_id=ident, artifact_type=type_,
            ref=p.relative_to(tmp_path).as_posix(),
            digest=sha256_text(type_ + " contents"),
            logical_producer_agent_id="A:agent", logical_producer_role=role,
        )
        all_refs[type_] = record.as_ref()
    groups = {
        "S01": ["Specification", "TaskList"],
        "S02": ["Specification", "TechnicalPlan"],
        "S07/S08": ["SecurityReport", "ChangeSet", "ExecutionTrace"],
    }
    for g in ui.GATE_ORDER[:ui.GATE_ORDER.index(gate) + 1]:
        GateRecorder(ws.events).request(
            gate_id=g, purpose="Review", requested_by=ParticipantRef("OR", "orchestrator"),
            reviewed_artifact_refs=[all_refs[t] for t in groups[g]],
        )
        if g != gate:
            GateRecorder(ws.events).decide(
                gate_id=g, decision="APPROVED", human_actor_id="TEAM-P0",
            )
    if gate == "S07/S08" and risk is not None:
        ws.events.append(
            "SECURITY_AUDIT_RECORDED", layer="semantic",
            security_report=all_refs["SecurityReport"].to_dict(),
            change_set=all_refs["ChangeSet"].to_dict(),
            critical_unmitigated=risk, evidence_ref="raw:test",
        )
    return ws


def _prompt(*responses: str):
    values = iter(responses)
    return lambda _prompt: next(values)


def test_select_only_active_pending_gate_and_preserve_gate_order(tmp_path: Path):
    ws = _workspace(tmp_path, "S02")
    events = ws.events.read()
    assert ui.select_pending_gate(events) == "S02"
    with pytest.raises(RuntimeError, match="no active PENDING"):
        ui.select_pending_gate(events, "S01")
    with pytest.raises(RuntimeError, match="cannot proceed"):
        ui.select_pending_gate([
            x for x in events
            if not (x["event"] == "GATE_DECIDED" and x.get("gate_id") == "S01")
        ], "S02")


def test_read_only_display_never_records_human_decision(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys,
):
    ws = _workspace(tmp_path, "S01")
    monkeypatch.setattr(ui, "ROOT", tmp_path)
    calls = []
    monkeypatch.setattr(ui, "_run", lambda *args: calls.append(args) or 0)
    assert ui.review_once(ws, requested_gate=None, feature="P0", actor_id="TEAM-P0",
                          task=None, target_repo=None,
                          input_fn=_prompt("V", "0")) == 0
    assert "Specification contents" in capsys.readouterr().out
    assert calls == []
    assert not any(x["event"] == "GATE_DECIDED" for x in ws.events.read())


def test_approval_requires_typed_confirmation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
):
    ws = _workspace(tmp_path, "S01")
    monkeypatch.setattr(ui, "ROOT", tmp_path)
    calls = []
    monkeypatch.setattr(ui, "_run", lambda *args: calls.append(args) or 0)
    assert ui.review_once(ws, requested_gate=None, feature="P0", actor_id="TEAM-P0",
                          task=None, target_repo=None,
                          input_fn=_prompt("1", "cancel")) == 0
    assert calls == []
    assert ui.review_once(ws, requested_gate=None, feature="P0", actor_id="TEAM-P0",
                          task=None, target_repo=None,
                          input_fn=_prompt("1", "APROBAR")) == 0
    assert calls[0][0] == "record_gate_decision.py"
    assert "APPROVED" in calls[0]
    assert "TEAM-P0" in calls[0]


def test_rejection_is_explicit_and_does_not_run_remediation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
):
    ws = _workspace(tmp_path, "S02")
    monkeypatch.setattr(ui, "ROOT", tmp_path)
    calls = []
    monkeypatch.setattr(ui, "_run", lambda *args: calls.append(args) or 0)
    assert ui.review_once(ws, requested_gate="S02", feature="P0", actor_id="TEAM-P0",
                          task=None, target_repo=None,
                          input_fn=_prompt("3", "RECHAZAR")) == 0
    assert len(calls) == 1
    assert calls[0][0] == "record_gate_decision.py"
    assert "REJECTED" in calls[0]


@pytest.mark.parametrize("gate", ["S01", "S02"])
def test_optional_feedback_is_dispatched_to_correct_existing_scripts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, gate: str,
):
    ws = _workspace(tmp_path, gate)
    monkeypatch.setattr(ui, "ROOT", tmp_path)
    task = tmp_path / "evaluation" / "featurebench" / "p0-task.json"
    task.parent.mkdir(parents=True)
    task.write_text("{}", encoding="utf-8")
    calls = []
    monkeypatch.setattr(ui, "_run", lambda *args: calls.append(args) or 0)
    assert ui.review_once(
        ws, requested_gate=None, feature="P0", actor_id="TEAM-P0",
        task=None, target_repo=None,
        input_fn=_prompt("2", "Clarify requirements", "FEEDBACK"),
    ) == 0
    assert [call[0] for call in calls] == [
        "record_gate_feedback.py", "remediate_core_v1_review.py"
    ]
    assert calls[0][calls[0].index("--feedback") + 1] == "Clarify requirements"
    assert calls[1][calls[1].index("--gate") + 1] == gate
    assert calls[1][calls[1].index("--feature-id") + 1] == "P0"
    assert "APPROVED" not in str(calls)


def test_failed_feedback_registration_does_not_dispatch_specialist(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
):
    ws = _workspace(tmp_path, "S01")
    monkeypatch.setattr(ui, "ROOT", tmp_path)
    (tmp_path / "evaluation" / "featurebench").mkdir(parents=True)
    (tmp_path / "evaluation" / "featurebench" / "p0-task.json").write_text("{}")
    calls = []
    monkeypatch.setattr(ui, "_run", lambda *args: calls.append(args) or 23)
    rc = ui.review_once(ws, requested_gate=None, feature="P0", actor_id="TEAM-P0",
                        task=None, target_repo=None,
                        input_fn=_prompt("2", "Fix", "FEEDBACK"))
    assert rc == 23
    assert len(calls) == 1


def test_feedback_pending_cannot_be_approved(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys,
):
    ws = _workspace(tmp_path, "S01")
    current = ui.current_review_refs(ws.events.read(), "S01")
    GateRecorder(ws.events).update_review(
        gate_id="S01", reviewed_artifact_refs=[ArtifactRef(**r) for r in current],
        update_kind="HUMAN_FEEDBACK", feedback="Please revise",
        human_actor_id="TEAM-P0", requires_implementation_change=False,
    )
    monkeypatch.setattr(ui, "ROOT", tmp_path)
    calls = []
    monkeypatch.setattr(ui, "_run", lambda *args: calls.append(args) or 0)
    assert ui.review_once(ws, requested_gate=None, feature="P0", actor_id="TEAM-P0",
                          task=None, target_repo=None,
                          input_fn=_prompt("1", "0")) == 0
    assert calls == []
    assert "No se puede aprobar" in capsys.readouterr().out


def test_only_one_s01_s02_optional_feedback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
):
    ws = _workspace(tmp_path, "S02")
    current = ui.current_review_refs(ws.events.read(), "S02")
    refs = [ArtifactRef(**r) for r in current]
    GateRecorder(ws.events).update_review(
        gate_id="S02", reviewed_artifact_refs=refs,
        update_kind="HUMAN_FEEDBACK", feedback="Revise", human_actor_id="TEAM-P0",
        requires_implementation_change=False,
    )
    GateRecorder(ws.events).update_review(
        gate_id="S02", reviewed_artifact_refs=refs, update_kind="ARTIFACT_REFRESH",
    )
    monkeypatch.setattr(ui, "ROOT", tmp_path)
    calls = []
    monkeypatch.setattr(ui, "_run", lambda *args: calls.append(args) or 0)
    assert ui.review_once(ws, requested_gate=None, feature="P0", actor_id="TEAM-P0",
                          task=None, target_repo=None,
                          input_fn=_prompt("2", "0")) == 0
    assert calls == []


@pytest.mark.parametrize("risk", [True, None])
def test_s07_ui_does_not_approve_unmitigated_or_unknown_critical_risk(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, risk,
):
    ws = _workspace(tmp_path, "S07/S08", risk=risk)
    monkeypatch.setattr(ui, "ROOT", tmp_path)
    calls = []
    monkeypatch.setattr(ui, "_run", lambda *args: calls.append(args) or 0)
    assert ui.review_once(ws, requested_gate=None, feature="P0", actor_id="TEAM-P0",
                          task=None, target_repo=None,
                          input_fn=_prompt("1", "0")) == 0
    assert calls == []


@pytest.mark.parametrize("requires_code,answer,flag", [
    (True, "S", "--requires-implementation-change"),
    (False, "N", "--no-implementation-change"),
])
def test_s07_feedback_selects_proper_remediation_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    requires_code: bool, answer: str, flag: str,
):
    ws = _workspace(tmp_path, "S07/S08")
    monkeypatch.setattr(ui, "ROOT", tmp_path)
    calls = []
    monkeypatch.setattr(ui, "_run", lambda *args: calls.append(args) or 0)
    assert ui.review_once(ws, requested_gate=None, feature="P0", actor_id="TEAM-P0",
                          task=None, target_repo=None,
                          input_fn=_prompt("2", "Security feedback", answer, "FEEDBACK")) == 0
    assert len(calls) == 2
    assert calls[0][0] == "record_gate_feedback.py"
    assert flag in calls[0]
    assert calls[1][0] == "remediate_core_v1_security.py"
    assert calls[1][calls[1].index("--max-verification-cycles")+1] == "4"


def test_s07_clear_report_requires_explicit_human_approval(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
):
    ws = _workspace(tmp_path, "S07/S08")
    monkeypatch.setattr(ui, "ROOT", tmp_path)
    calls = []
    monkeypatch.setattr(ui, "_run", lambda *args: calls.append(args) or 0)
    assert ui.review_once(ws, requested_gate=None, feature="P0", actor_id="TEAM-P0",
                          task=None, target_repo=None,
                          input_fn=_prompt("1", "APROBAR")) == 0
    assert len(calls) == 1 and "APPROVED" in calls[0]
    assert "remediate" not in calls[0][0]


def test_no_automatic_or_stale_gate_review(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
):
    ws = _workspace(tmp_path, "S01")
    monkeypatch.setattr(ui, "ROOT", tmp_path)
    old = ui.current_review_refs(ws.events.read(), "S01")
    artifact = ws.artifacts.latest(old[0]["artifact_id"])
    assert artifact is not None
    new_path = ws.run_dir / "artifacts" / "spec-r2.md"
    new_path.write_text("revised")
    ws.artifacts.publish(
        artifact_id=artifact.artifact_id, artifact_type=artifact.artifact_type,
        ref=new_path.relative_to(tmp_path).as_posix(),
        digest=sha256_text("revised"),
        logical_producer_role="decomposer", logical_producer_agent_id="DC2",
    )
    with pytest.raises(RuntimeError, match="stale"):
        ui.review_once(ws, requested_gate=None, feature="P0", actor_id="TEAM-P0",
                       task=None, target_repo=None,
                       input_fn=_prompt("1", "APROBAR"))


@pytest.mark.parametrize("run_id,feature", [
    ("P0-FEATUREBENCH", "P0"),
    ("E1-FEATUREBENCH", "E1"),
    ("E2-FEATUREBENCH", "E2"),
    ("E3-FEATUREBENCH", "E3"),
])
def test_all_frozen_experiment_run_ids_are_supported(run_id: str, feature: str):
    assert ui._feature_for_run(run_id, None) == feature
    with pytest.raises(RuntimeError):
        ui._feature_for_run(run_id, "other")
