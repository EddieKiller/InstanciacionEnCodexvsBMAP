"""Interactive HumanActor adapter for Core-V1 S01, S02 and S07/S08 Gates.

This is a thin terminal UI over the frozen staged runner, *not* another
agent/orchestrator. Only explicitly confirmed human choices invoke existing
decision/feedback commands. No synthetic Gate request or auto-approval.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable

from core_v1.run import RunWorkspace
from core_v1.storage import read_jsonl


ROOT = Path(__file__).resolve().parents[1]
GATE_ORDER = ("S01", "S02", "S07/S08")
Input = Callable[[str], str]


def _run(script: str, *args: str) -> int:
    command = [sys.executable, str(ROOT / "scripts" / script), *args]
    result = subprocess.run(command, cwd=ROOT, check=False)
    return result.returncode


def _requests_and_decisions(events: list[dict[str, Any]]) -> tuple[dict, dict]:
    requested: dict[str, dict] = {}
    decisions: dict[str, dict] = {}
    for row in events:
        if row.get("event") == "GATE_REQUESTED":
            gate = row.get("gate") or {}
            gate_id = gate.get("gate_id")
            if gate_id in GATE_ORDER:
                if gate_id in requested:
                    raise RuntimeError(f"{gate_id}: duplicate Gate request")
                requested[gate_id] = row
        elif row.get("event") == "GATE_DECIDED":
            gate_id = row.get("gate_id")
            if gate_id in GATE_ORDER:
                if gate_id in decisions:
                    raise RuntimeError(f"{gate_id}: duplicate human Gate decision")
                decisions[gate_id] = row
    return requested, decisions


def select_pending_gate(events: list[dict], requested_gate: str | None = None) -> str:
    requested, decided = _requests_and_decisions(events)
    pending = [g for g in GATE_ORDER if g in requested and g not in decided]
    if requested_gate is not None:
        if requested_gate not in pending:
            raise RuntimeError(f"{requested_gate}: no active PENDING Gate")
        choice = requested_gate
    else:
        if not pending:
            raise RuntimeError("No active PENDING Gate; execute the next runner stage.")
        if len(pending) != 1:
            raise RuntimeError("Multiple pending Gates; specify --gate explicitly")
        choice = pending[0]
    for prior in GATE_ORDER[:GATE_ORDER.index(choice)]:
        if prior not in decided or decided[prior].get("status") != "APPROVED":
            raise RuntimeError(f"{choice} cannot proceed before {prior}=APPROVED")
    return choice


def current_review_refs(events: list[dict], gate_id: str) -> list[dict]:
    requested, _ = _requests_and_decisions(events)
    if gate_id not in requested:
        raise RuntimeError(f"{gate_id}: no native Gate request")
    refs = (requested[gate_id].get("gate") or {}).get("reviewed_artifact_refs", [])
    for event in events:
        if (event.get("event") == "GATE_REVIEW_UPDATED"
                and event.get("gate_id") == gate_id
                and event.get("review_update_kind") == "ARTIFACT_REFRESH"):
            refs = event.get("reviewed_artifact_refs", [])
    if not isinstance(refs, list) or not refs:
        raise RuntimeError(f"{gate_id}: missing formal review references")
    if any(not isinstance(x, dict) for x in refs):
        raise RuntimeError(f"{gate_id}: malformed formal review references")
    return refs


def _feedback_counts(events: list[dict], gate_id: str) -> tuple[int, bool]:
    feedback_count = 0
    awaiting = False
    for row in events:
        if row.get("event") != "GATE_REVIEW_UPDATED" or row.get("gate_id") != gate_id:
            continue
        if row.get("review_update_kind") == "HUMAN_FEEDBACK":
            feedback_count += 1
            awaiting = True
        elif row.get("review_update_kind") == "ARTIFACT_REFRESH":
            awaiting = False
    return feedback_count, awaiting


def _current_security_risk(events: list[dict], refs: list[dict]) -> tuple[bool, str]:
    """Only a matching, explicit native risk result permits UI approval."""
    audits = [e for e in events if e.get("event") == "SECURITY_AUDIT_RECORDED"]
    if not audits:
        return False, "Missing SecurityAuditor risk observation"
    last = audits[-1]
    members = {
        (r.get("artifact_type"), r.get("artifact_id"), r.get("revision"))
        for r in refs
    }
    for key in ("security_report", "change_set"):
        ref = last.get(key)
        if not isinstance(ref, dict):
            return False, "Security observation lacks Artifact identity"
        identity = (ref.get("artifact_type"), ref.get("artifact_id"), ref.get("revision"))
        if identity not in members:
            return False, "Security observation differs from the Gate review set"
    if last.get("critical_unmitigated") is not False:
        return False, "Critical findings are unresolved or not observable"
    return True, "No unmitigated critical finding in the reviewed SecurityReport"


def _artifact_paths(workspace: RunWorkspace, refs: list[dict]) -> list[tuple[dict, Path | None, str]]:
    records = {(r.artifact_id, r.revision, r.artifact_type): r
               for r in workspace.artifacts.all()}
    output = []
    for ref in refs:
        key = (ref.get("artifact_id"), ref.get("revision"), ref.get("artifact_type"))
        record = records.get(key)
        if record is None:
            raise RuntimeError(f"Gate references an unknown Artifact revision: {key}")
        latest = workspace.artifacts.latest(record.artifact_id)
        if latest is None or latest.revision != record.revision:
            raise RuntimeError(f"Gate references stale Artifact: {record.artifact_id}")
        path = (ROOT / record.ref).resolve()
        local = path if path.is_relative_to(ROOT.resolve()) and path.is_file() else None
        output.append((ref, local, record.digest))
    return output


def _show_review(gate_id: str, workspace: RunWorkspace, refs: list[dict]) -> None:
    print(f"\n=== {gate_id} | REVISION HUMANA | PENDING ===")
    for ref, path, digest in _artifact_paths(workspace, refs):
        print(f"- {ref['artifact_type']} r{ref['revision']} "
              f"({ref['artifact_id']})")
        print(f"  ref: {path if path else '(no physical file)'}")
        print(f"  sha256: {digest}")


def _print_artifacts(workspace: RunWorkspace, refs: list[dict]) -> None:
    for ref, path, _ in _artifact_paths(workspace, refs):
        print(f"\n=== {ref['artifact_type']} r{ref['revision']} ===")
        if path is None:
            print("Cannot display this Artifact's physical contents.")
            continue
        try:
            print(path.read_text(encoding="utf-8"))
        except UnicodeDecodeError:
            print(f"Binary Artifact; inspect its file directly: {path}")


def _require_confirmation(input_fn: Input, expected: str) -> bool:
    response = input_fn(f"Escriba {expected} para confirmar: ").strip().upper()
    return response == expected


def _feature_for_run(run_id: str, supplied: str | None) -> str:
    match = re.fullmatch(r"(P0|E1|E2|E3)-FEATUREBENCH", run_id)
    if match is None:
        raise RuntimeError("Only frozen P0/E1/E2/E3 FeatureBench run IDs are accepted")
    feature = match.group(1)
    if supplied is not None and supplied != feature:
        raise RuntimeError("Feature ID does not correspond to the selected Run")
    return feature


def _resolve_task(task: str | None, feature: str) -> Path:
    candidate = Path(task) if task else ROOT / "evaluation" / "featurebench" / (
        feature.lower() + "-task.json"
    )
    candidate = candidate if candidate.is_absolute() else ROOT / candidate
    if not candidate.is_file():
        raise RuntimeError(f"Missing sanitized task descriptor: {candidate}")
    return candidate.resolve()


def _feedback_and_remediate(
    gate_id: str, run_id: str, actor_id: str, feedback: str,
    feature: str, workspace: RunWorkspace, task_path: str | None,
    target_repo: str | None, *, requires_code_change: bool,
) -> int:
    manifest = workspace.manifest()
    target = Path(target_repo or manifest.get("target_repo_path") or "")
    if not target.is_dir():
        raise RuntimeError("Valid target repository is required for remediation")
    if gate_id in {"S01", "S02"}:
        sanitized_task = _resolve_task(task_path, feature)
        correction = [
            "--gate", gate_id, "--run-id", run_id, "--feature-id", feature,
            "--task", str(sanitized_task), "--target-repo", str(target.resolve()),
        ]
        flag: list[str] = []
        executable = "remediate_core_v1_review.py"
    else:
        correction = [
            "--run-id", run_id, "--feature-id", feature,
            "--target-repo", str(target.resolve()),
            "--max-verification-cycles", "4",
        ]
        flag = (["--requires-implementation-change"] if requires_code_change
                else ["--no-implementation-change"])
        executable = "remediate_core_v1_security.py"

    # Persist the explicit human observation before dispatching an agent.
    result = _run(
        "record_gate_feedback.py", "--run-id", run_id, "--gate", gate_id,
        "--feedback", feedback, "--human-actor-id", actor_id, *flag,
    )
    if result != 0:
        print("No se registro feedback. El Gate no ha sido decidido.")
        return result

    print("\nFeedback humano registrado. Ejecutando trayectoria nativa...")
    result = _run(executable, *correction)
    if result != 0:
        print("ERROR: remediacion incompleta. Gate PENDING; conservar logs.")
        print("No reiniciar ni reintentar ciegamente un Run con Artifacts parciales.")
        return result

    print("\nRevisiones publicadas. Gate sigue PENDING.")
    print("Vuelva a ejecutar este comando para revisar y decidir.")
    return 0


def review_once(
    workspace: RunWorkspace, *, requested_gate: str | None, feature: str,
    actor_id: str, task: str | None, target_repo: str | None,
    input_fn: Input = input,
) -> int:
    events = read_jsonl(workspace.framework_events_path)
    gate = select_pending_gate(events, requested_gate)
    refs = current_review_refs(events, gate)
    _show_review(gate, workspace, refs)
    count, awaiting = _feedback_counts(events, gate)
    if count and gate in {"S01", "S02"}:
        print("Revision correctiva opcional ya solicitada para este Gate.")
    if awaiting:
        print("ADVERTENCIA: existe feedback sin ARTIFACT_REFRESH posterior.")
        print("No se puede aprobar; inspeccione la traza antes de reintentar.")
    risk_ok = True
    if gate == "S07/S08":
        risk_ok, message = _current_security_risk(events, refs)
        print(f"Seguridad: {message}")

    while True:
        print("\n[V] Ver contenido de Artifacts")
        print("[1] Aprobar   [2] Solicitar ajustes   [3] Rechazar   [0] Salir")
        option = input_fn("Opcion: ").strip().upper()
        if option == "V":
            _print_artifacts(workspace, refs)
            continue
        if option == "0":
            print("Sin cambios. Gate permanece PENDING.")
            return 0
        if option not in {"1", "2", "3"}:
            print("Opcion invalida.")
            continue
        if option == "1":
            if awaiting:
                print("No se puede aprobar feedback aun no procesado.")
                continue
            if not risk_ok:
                print("No se permite aprobar S07/S08 con riesgo critico pendiente.")
                continue
            if not _require_confirmation(input_fn, "APROBAR"):
                print("No se registro ninguna decision.")
                return 0
            return _run(
                "record_gate_decision.py", "--run-id", workspace.run_id,
                "--gate", gate, "--decision", "APPROVED",
                "--human-actor-id", actor_id,
            )
        if option == "3":
            if not _require_confirmation(input_fn, "RECHAZAR"):
                print("No se registro ninguna decision.")
                return 0
            return _run(
                "record_gate_decision.py", "--run-id", workspace.run_id,
                "--gate", gate, "--decision", "REJECTED",
                "--human-actor-id", actor_id,
            )
        if awaiting:
            print("Ya existe feedback pendiente. Conservar y diagnosticar el Run.")
            continue
        if gate in {"S01", "S02"} and count:
            print("Esta rama del PIM permite una sola revision opcional por Gate.")
            continue
        comment = input_fn("Describa los ajustes requeridos: ").strip()
        if not comment:
            print("Feedback vacio: no se registro ningun evento.")
            continue
        needs_code = False
        if gate == "S07/S08":
            answer = input_fn(
                "Requiere modificar el codigo? [S/N]: "
            ).strip().upper()
            if answer not in {"S", "N"}:
                print("Respuesta invalida. No se registro feedback.")
                continue
            needs_code = answer == "S"
        if not _require_confirmation(input_fn, "FEEDBACK"):
            print("No se registro feedback.")
            return 0
        return _feedback_and_remediate(
            gate, workspace.run_id, actor_id, comment, feature, workspace,
            task, target_repo, requires_code_change=needs_code,
        )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Interactive, human-controlled Gate review for Core-V1."
    )
    parser.add_argument("--run-id", default="P0-FEATUREBENCH")
    parser.add_argument("--gate", choices=GATE_ORDER)
    parser.add_argument("--feature-id", choices=["P0", "E1", "E2", "E3"])
    parser.add_argument("--human-actor-id",
                        help="HumanActor identity, defaults to TEAM-<feature>")
    parser.add_argument("--task", help="Optional sanitized task descriptor override")
    parser.add_argument("--target-repo", help="Optional target checkout override")
    args = parser.parse_args()

    try:
        feature = _feature_for_run(args.run_id, args.feature_id)
        workspace = RunWorkspace(ROOT, args.run_id)
        if not workspace.manifest_path.is_file():
            raise RuntimeError(
                f"Run has not started: {args.run_id}; execute S01 first."
            )
        actor_id = args.human_actor_id or f"TEAM-{feature}"
        if not actor_id.strip():
            raise RuntimeError("HumanActor ID is required")
        return review_once(
            workspace, requested_gate=args.gate, feature=feature,
            actor_id=actor_id, task=args.task, target_repo=args.target_repo,
        )
    except (RuntimeError, ValueError, OSError) as exc:
        print(f"REVIEW_ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
