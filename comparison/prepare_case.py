"""Prepare one clean application checkout for either treatment; controller-side only."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import sys
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

from core_v1.featurebench import sanitize_task_row, write_task_descriptor
from featurebench_preparation import prepare
from run_experiment import check_environment, official_row, paths


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("block", choices=["t1", "t2", "t3", "piloto"])
    parser.add_argument("--target", required=True, type=Path)
    args = parser.parse_args()
    target = args.target.resolve()
    if target.exists() or target.is_relative_to(ROOT):
        parser.error("Use a new target outside the controller repository")
    check_environment()
    with (ROOT / "comparison/ejecuciones.csv").open(newline="", encoding="utf-8-sig") as f:
        ids = {row["candidato"] for row in csv.DictReader(f) if row["bloque"] == args.block}
    if len(ids) != 1:
        parser.error("The block must identify exactly one task")
    with (ROOT / "comparison/candidatos.csv").open(newline="", encoding="utf-8-sig") as f:
        matches = [r for r in csv.DictReader(f) if r["instance_id"] in ids]
    if len(matches) != 1:
        parser.error("Missing or ambiguous catalog entry")
    candidate = matches[0]
    task = sanitize_task_row(official_row(candidate), label=args.block)
    if (task.base_sha, task.repository) != (candidate["base_sha"], candidate["repo"]):
        raise ValueError("Official task and public catalog disagree")
    run_id = f"comparison-{args.block}-{uuid4().hex}"
    descriptor, statement, folder = paths(args.block, run_id)
    folder.mkdir(parents=True, exist_ok=False)
    write_task_descriptor(descriptor, task)
    statement.write_bytes(task.problem_statement.encode("utf-8"))
    delivery = "Implementa la funcionalidad solicitada en este repositorio respetando todas las restricciones del enunciado."
    prompt = folder / "participant-input.md"
    prompt.write_bytes(statement.read_bytes() + b"\n\n" + delivery.encode("utf-8") + b"\n")
    manifest = prepare(run_id, target)
    print(json.dumps({"run_id": run_id, "instance_id": task.instance_id, "prompt": str(prompt),
                      "prompt_sha256": hashlib.sha256(prompt.read_bytes()).hexdigest(),
                      "prepared_tree": manifest["prepared_tree_sha"], "target": str(target)}))


if __name__ == "__main__":
    main()
