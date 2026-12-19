from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path

from core_v1.provenance import framework_provenance

ROOT = Path(__file__).resolve().parents[1]
RUN_ID = "H1-D7.4-S02-20261117-02"
D75_RUN_ID = "H1-D7.5-S02-20261117-01"


def check(name: str, status: str, evidence: str, blocking: bool = False, suggestion: str | None = None) -> dict:
    row = {"check": name, "status": status, "evidence": evidence, "blocks": blocking}
    if suggestion:
        row["suggestion"] = suggestion
    return row


def main() -> int:
    parser = argparse.ArgumentParser(description="Offline Core-V1/P0 readiness check")
    parser.add_argument("--output")
    args = parser.parse_args()
    results = []
    required = [
        "models/pim/PIM_Dominio_Core_V1_v5.mmd",
        "models/pim/PIM_Sequence_Core_V1_v5.mmd",
        "models/psm/transformacion_PIM_PSM_Codex_Core_V1_frozen_v2.md",
        "evaluation/obligations/obligaciones_conformidad_core_v1_v8.md",
        ".framework/contracts.toml",
        "evaluation/featurebench/RUNBOOK_P0.md",
        "evaluation/featurebench/p0-task.json",
        "evaluation/featurebench/experimental-config.json",
    ]
    missing = [x for x in required if not (ROOT / x).is_file()]
    results.append(check("normative_baseline", "PASS" if not missing else "FAIL", "all required files present" if not missing else ", ".join(missing), bool(missing)))

    prov = framework_provenance(ROOT, configuration_variant="D7.5-P0-READINESS")
    results.append(check("effective_framework_provenance", "PASS", json.dumps(prov, ensure_ascii=False)))
    if not prov["working_tree_clean_at_start"]:
        results.append(check("clean_worktree_for_formal_p0", "FAIL", prov["working_tree_status_at_start"] or "dirty", True, "freeze and validate an exact clean SHA before P0"))
    else:
        results.append(check("clean_worktree_for_formal_p0", "PASS", "clean"))

    run = ROOT / ".framework" / "runs" / RUN_ID
    artifacts_path = run / "artifacts.jsonl"
    events_path = run / "framework-events.jsonl"
    manifest_path = run / "run-manifest.json"
    if not run.is_dir():
        results.append(check("d74_run_available", "FAIL", str(run), True))
    else:
        records = [json.loads(x) for x in artifacts_path.read_text(encoding="utf-8").splitlines() if x.strip()]
        by_type = {x["artifact_type"]: x for x in records}
        plan = by_type.get("TechnicalPlan")
        digest_ok = False
        if plan and Path(plan["ref"]).is_file():
            digest_ok = "sha256:" + hashlib.sha256(Path(plan["ref"]).read_bytes()).hexdigest() == plan["digest"]
        results.append(check("d74_technical_plan_integrity", "PASS" if digest_ok else "FAIL", plan["artifact_id"] if plan else "TechnicalPlan missing", not digest_ok))
        events = [json.loads(x) for x in events_path.read_text(encoding="utf-8").splitlines() if x.strip()]
        gate = next((x for x in events if x.get("event") == "GATE_REQUESTED" and x.get("gate", {}).get("gate_id") == "S02"), None)
        refs = gate.get("gate", {}).get("reviewed_artifact_refs", []) if gate else []
        results.append(check("d74_s02_pending", "PASS" if gate and gate["gate"].get("status") == "PENDING" else "FAIL", json.dumps(refs), not bool(gate)))
        handoffs = [x for x in events if x.get("event") == "HANDOFF_CREATED"]
        handoff_status = "PASS" if {x["handoff"]["handoff_id"].split(":")[-1] for x in handoffs} >= {"CHI03", "CHI06"} else "FAIL"
        results.append(check("d74_chi03_chi06", handoff_status, str(len(handoffs)), handoff_status == "FAIL"))
        implementer = any(x.get("role_profile_id") == "implementer" or x.get("agent_role") == "implementer" for x in events)
        results.append(check("no_implementer_before_s02", "PASS" if not implementer else "FAIL", "no Implementer evidence" if not implementer else "Implementer observed", implementer))

    d75 = ROOT / ".framework" / "runs" / D75_RUN_ID
    d75_events = d75 / "framework-events.jsonl"
    d75_gate = None
    if d75_events.is_file():
        d75_gate = next((x for x in (json.loads(line) for line in d75_events.read_text(encoding="utf-8").splitlines() if line.strip()) if x.get("event") == "GATE_REQUESTED" and x.get("gate", {}).get("gate_id") == "S02"), None)
    results.append(check("d75_s02_corrected_review_set", "PASS" if d75_gate and d75_gate.get("gate", {}).get("status") == "PENDING" and {x.get("artifact_type") for x in d75_gate["gate"].get("reviewed_artifact_refs", [])} == {"Specification", "TechnicalPlan"} else "FAIL", json.dumps(d75_gate.get("gate", {}).get("reviewed_artifact_refs", []) if d75_gate else []), not bool(d75_gate)))

    task = json.loads((ROOT / "evaluation/featurebench/p0-task.json").read_text(encoding="utf-8")) if (ROOT / "evaluation/featurebench/p0-task.json").is_file() else {}
    results.append(check("p0_descriptor", "PASS" if task.get("label") == "P0" else "FAIL", json.dumps({k: task.get(k) for k in ("label", "instance_id", "repository", "base_sha")}), task.get("label") != "P0"))
    for tool in ("codex.cmd", "docker", "fb"):
        results.append(check(f"tool_{tool}", "PASS" if shutil.which(tool) else "NOT_OBSERVABLE", shutil.which(tool) or f"{tool} not found", False, "run the formal Windows preflight" if not shutil.which(tool) else None))
    results.append(check("native_p0_execution", "NOT_APPLICABLE", "not executed by this offline preflight"))
    blocking = [x for x in results if x["status"] == "FAIL" and x["blocks"]]
    status = "FAIL" if blocking else "PASS"
    report = {"status": status, "run_id": RUN_ID, "checks": results, "blocking_failures": blocking, "normative_states_not_replaced": True}
    text = json.dumps(report, indent=2, ensure_ascii=False)
    if args.output:
        (ROOT / args.output).write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
