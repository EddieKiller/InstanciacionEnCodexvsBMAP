"""Order candidates and apply the reviewer's private FeatureBench observations."""

import argparse
import csv
import json
import random
import subprocess
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SEED = 2027
TREATMENTS = ("core", "bmad-completo", "bmad-build")


def read_csv(path):
    with path.open(newline="", encoding="utf-8-sig") as file:
        return list(csv.DictReader(file))


def candidates():
    used = {row["candidato"] for row in read_csv(ROOT / "comparison/ejecuciones.csv")}
    rows = sorted(read_csv(ROOT / "comparison/candidatos.csv"), key=lambda row: row["instance_id"])
    eligible = [row for row in rows if row["instance_id"] not in used and int(row["gpu_requeridas"]) <= 1]
    random.Random(SEED).shuffle(eligible)
    return eligible


def reason(review, lines):
    if review["referencia_f2p"] != review["total_f2p"] or review["referencia_p2p"] != review["total_p2p"]:
        return "referencia"
    if review["recorte_f2p"] != review["total_f2p"]:
        return "recorte"
    if 10 * review["f2p_con_texto_oculto"] > review["total_f2p"]:
        return "texto_oculto"
    if review["lineas_recortadas"] < lines:
        return "lineas"
    return None


def select(rows, reviews, lines):
    accepted, rejected, repositories = [], [], set()
    for row in rows:
        repo, instance = row["repo"], row["instance_id"]
        if repo in repositories:
            rejected.append(dict(candidata=instance, regla="repositorio_aceptado", minimo_lineas=lines))
            continue
        if instance not in reviews:
            raise ValueError(f"Falta la revisión de la candidata {instance}")
        review = reviews[instance]
        failed = reason(review, lines)
        if failed:
            rejected.append(dict(candidata=instance, regla=failed, minimo_lineas=lines))
            continue
        repositories.add(repo)
        accepted.append(dict(tarea=f"t{len(accepted) + 1}", instance_id=instance, repo=repo,
                             commit=row["base_sha"], imagen_digest=review["imagen_digest"],
                             f2p=review["total_f2p"], p2p=review["total_p2p"],
                             lineas_recortadas=review["lineas_recortadas"]))
        if len(accepted) == 8:
            break
    return accepted, rejected


def order(tasks):
    rng = random.Random(SEED)
    for task in tasks:
        label = task["tarea"]
        treatments = list(TREATMENTS * 2)
        rng.shuffle(treatments)
        for position, treatment in enumerate(treatments, 1):
            yield dict(tarea=label, posicion=position, tratamiento=treatment,
                       corrida=f"v2-{label}-{position}-{treatment}")


def save_csv(path, rows, fields):
    with path.open("x", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    commands.add_parser("candidatas")
    finalize = commands.add_parser("cerrar")
    finalize.add_argument("--revision-privada", type=Path, required=True)
    args = cli.parse_args()
    subprocess.run(["git", "merge-base", "--is-ancestor", "refs/tags/muestra-formal-v2", "HEAD"],
                   cwd=ROOT, check=True)
    rows = candidates()
    if args.command == "candidatas":
        print(json.dumps([row["instance_id"] for row in rows], indent=2))
        return
    reviewed = args.revision_privada.resolve(strict=True)
    if reviewed.is_relative_to(ROOT):
        cli.error("La revisión debe estar fuera del repositorio")
    reviews = json.loads(reviewed.read_text(encoding="utf-8-sig"))
    tasks, rejected = select(rows, reviews, 200)
    limit = 200
    if len(tasks) < 8:
        limit = 100
        tasks, second_pass = select(rows, reviews, limit)
        rejected.extend(second_pass)
    if len(tasks) != 8:
        cli.error(f"Solo cumplen {len(tasks)} candidatas con el mínimo de {limit} líneas")
    sample, excluded, schedule = (HERE / name for name in ("muestra.json", "rechazadas.csv", "orden.csv"))
    if any(path.exists() for path in (sample, excluded, schedule)):
        cli.error("Ya existe una salida de la selección")
    with sample.open("x", encoding="utf-8") as file:
        json.dump(dict(semilla=SEED, minimo_lineas=limit, tareas=tasks), file, indent=2)
        file.write("\n")
    save_csv(excluded, rejected, ("candidata", "regla", "minimo_lineas"))
    save_csv(schedule, order(tasks), ("tarea", "posicion", "tratamiento", "corrida"))


if __name__ == "__main__":
    main()
