"""FeatureBench evaluation, with private reports and fixed reference test sets."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from evidencia import read_json, write_json


ROOT = Path(__file__).resolve().parents[1]
DATASET = "76b4a4566e04f4bcc13c35125d4f301791efa736"
PILOT = "sympy__sympy.c1097516.test_inverse.c240ffe7.lv1"
GROUPS = {"f2p": "FAIL_TO_PASS", "p2p": "PASS_TO_PASS"}
NEUTRAL = (b"diff --git a/EVALUACION_SIN_CAMBIOS.txt b/EVALUACION_SIN_CAMBIOS.txt\n"
           b"new file mode 100644\n--- /dev/null\n+++ b/EVALUACION_SIN_CAMBIOS.txt\n"
           b"@@ -0,0 +1 @@\n+The treatment left no product changes.\n")
NEUTRAL_SHA = "fc5b5c5cf3480c8e2e3e36933326d68013c42d253fcdbfc300873507d4ad56c8"


class PatchNotApplied(ValueError):
    pass


def is_product(path):
    parts = Path(path).parts
    excluded = {".agents", ".bmad", "_bmad", "_bmad-output", ".framework", ".codex", ".git",
                "tests", "test", "testing", "__pycache__"}
    return (not set(parts) & excluded and parts[-1] not in {"AGENTS.md", "conftest.py"}
            and not parts[-1].startswith("test_") and not parts[-1].endswith("_test.py"))


def product_patch(checkout, start, target):
    env = dict(os.environ)

    def git(*args, **kwargs):
        return subprocess.run(["git", "--literal-pathspecs", "-C", str(checkout), *args], env=env,
                              capture_output=True, check=True, **kwargs).stdout

    with tempfile.TemporaryDirectory(dir=target.parent, prefix="indice-") as folder:
        env["GIT_INDEX_FILE"] = str(Path(folder) / "index")
        git("read-tree", start)
        tracked = git("diff", "--name-only", "--no-renames", "-z", start, "--")
        additions = git("ls-files", "--others", "--exclude-standard", "-z")
        paths = sorted({os.fsdecode(path) for path in (tracked + additions).split(b"\0") if path
                        and is_product(os.fsdecode(path))})
        for offset in range(0, len(paths), 50):
            git("add", "-A", "--", *paths[offset:offset + 50])
        patch = git("diff", "--cached", "--binary", "--full-index", "--no-ext-diff", start, "--")
        if patch:
            git("read-tree", start)
            git("apply", "--cached", "--check", "-", input=patch)
    target.write_bytes(patch)


def prediction(patch):
    if patch.strip():
        return patch, {"sin_cambios": False}
    digest = hashlib.sha256(NEUTRAL).hexdigest()
    if digest != NEUTRAL_SHA:
        raise ValueError("SHA-256 incorrecto del parche neutro")
    return NEUTRAL, {"sin_cambios": True, "parche_neutro_sha256": digest}


def successes(report, group):
    value = report.get("tests_status", {}).get(group, {}).get("success", [])
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise ValueError("Lista inválida en el resultado de FeatureBench")
    return set(value)


def reference(report):
    if report.get("resolved") is not True or report.get("featurebench_eval_completed") is not True:
        raise ValueError("La solución de referencia no pasó la evaluación")
    names = {key: sorted(successes(report, group)) for key, group in GROUPS.items()}
    if not names["f2p"]:
        raise ValueError("La referencia no contiene F2P aprobadas")
    return names


def totals(report, names):
    result = {}
    for key, group in GROUPS.items():
        expected = set(names[key])
        result[key] = len(successes(report, group) & expected)
        result[key + "_total"] = len(expected)
    result["resuelto"] = all(result[key] == result[key + "_total"] for key in GROUPS)
    return result


def featurebench(folder, instance_id, submitted):
    folder.mkdir(parents=True, exist_ok=False)
    if folder.resolve().is_relative_to(ROOT):
        raise ValueError("El evaluador debe escribir fuera del repositorio")
    if submitted is None:
        input_arg = "gold"
    else:
        source = folder / "prediccion.jsonl"
        source.write_text(json.dumps({"instance_id": instance_id, "model_name_or_path": "experimento-v2",
                                     "model_patch": submitted.decode("utf-8")}) + "\n", encoding="utf-8", newline="\n")
        input_arg = str(source)
    sys.path.insert(0, str(ROOT / "scripts"))
    from experiment_isolation import benchmark_env, private_cache_root

    env = benchmark_env(private_cache_root(), os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    with (folder / "evaluador.log").open("wb") as log:
        subprocess.run([sys.executable, str(ROOT / "scripts/featurebench_eval_lf.py"), "eval",
                        "-p", input_arg, "--task-id", instance_id, "--split", "full", "--data-version", DATASET,
                        "--n-concurrent", "1"], cwd=folder, env=env,
                       stdout=log, stderr=subprocess.STDOUT, check=True)
    reports = []
    for path in folder.rglob("*.json"):
        if path.name not in {"report.json", "report_attempt_1.json"}:
            continue
        report = read_json(path)
        if instance_id in report and "tests_status" in report[instance_id]:
            reports.append(report[instance_id])
    if not reports or any(report != reports[0] for report in reports[1:]):
        raise ValueError("No se encontró un informe inequívoco de FeatureBench")
    return reports[0]


def evaluate(folder, patch_path, instance_id, names):
    submitted, metadata = prediction(patch_path.read_bytes())
    report = featurebench(folder, instance_id, submitted)
    if report.get("patch_successfully_applied") is not True:
        raise PatchNotApplied("FeatureBench no aplicó el parche. Revisar la exportación del mismo intento.")
    if report.get("featurebench_eval_completed") is not True:
        raise ValueError("FeatureBench no completó la evaluación")
    return {**totals(report, names), **metadata}


def diagnostico(folder):
    names = reference(featurebench(folder / "referencia", PILOT, None))
    write_json(folder / "referencia-privada.json", names)
    identifiers = names["f2p"] + names["p2p"]
    forbidden = set(identifiers) | {identifier.split("::")[-1] for identifier in identifiers}
    (folder / "prohibidos.txt").write_text("\n".join(sorted(forbidden)) + "\n", encoding="utf-8")
    empty = folder / "product.patch"
    empty.write_bytes(b"")
    outcome = evaluate(folder / "neutro", empty, PILOT, names)
    write_json(folder / "diagnostico.json", outcome)
    return outcome


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--diagnostico-sympy", required=True, type=Path)
    args = cli.parse_args()
    target = args.diagnostico_sympy.resolve()
    if target.is_relative_to(ROOT) or target.exists():
        cli.error("Usa una carpeta nueva fuera del repositorio")
    target.mkdir(parents=True)
    print(json.dumps(diagnostico(target)))
