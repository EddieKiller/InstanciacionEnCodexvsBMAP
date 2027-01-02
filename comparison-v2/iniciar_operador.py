"""Launch the isolated operator for one run or a block of pending runs."""

import argparse
import csv
import hashlib
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from ejecutor import no_suspension, runtime_checks, worker
from evaluacion import PILOT, PatchNotApplied, evaluate, product_patch
from evidencia import publish, read_json, write_csv, write_json
from sesiones import ROOT, MODELO_TRATAMIENTO, TYPES, FallaTecnica, actual_profile, app_server, operador, start_thread, turn
from tratamientos import TREATMENTS, Treatment, git, prepare, provision, scaffold_epic
from medicion import Sesion

from core_v1.run import RunWorkspace


PREPARACION = "01a2d3b6-1880-7bd0-8164-369254ba43dc"
MODELO_PREPARACION = "gpt-6.2-sol"
PILOT_IMAGE = "experimento-v2-sympy:0.166.0"
HOME = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "experimento-v2"
ROWS_TOKENS = ("sesion", "hilo", "rol", "entrada", "cache", "salida", "total")
ROWS_REPLIES = ("hora", "sesion", "pedido", "tipo", "texto", "sin_categoria", "gate", "authorizing_actor",
                "executed_by", "personal_review")


def choices(label):
    if label == "piloto":
        return [dict(tarea=label, corrida=f"v2-piloto-{index}-{arm}", tratamiento=arm,
                     instance_id=PILOT, image=PILOT_IMAGE, repo="sympy/sympy")
                for index, arm in enumerate(TREATMENTS, 1)]
    subprocess.run(["git", "merge-base", "--is-ancestor", "refs/tags/muestra-formal-v2", "HEAD"],
                   cwd=ROOT, check=True)
    tasks = read_json(ROOT / "comparison-v2/muestra.json")["tareas"]
    task = next(row for row in tasks if row["tarea"] == label)
    with (ROOT / "comparison-v2/orden.csv").open(encoding="utf-8", newline="") as stream:
        return [{**task, **row, "image": f"experimento-v2-{label}:0.166.0"} for row in csv.DictReader(stream)
                if row["tarea"] == label]


class Calificacion:
    def __init__(self):
        self.decision = None

    def __call__(self, action, arguments):
        if (self.decision is None and action == "calificar" and isinstance(arguments, dict)
                and set(arguments) == {"completo", "motivo"} and type(arguments["completo"]) is bool
                and isinstance(arguments["motivo"], str) and arguments["motivo"].strip()):
            self.decision = dict(arguments)
            return True, {"estado": "calificado"}
        return False, {"mensaje": "Usa calificar una vez, con completo y motivo."}


class Acciones:
    def __init__(self, check, stream, observations):
        self.check, self.stream, self.observations = check, stream, observations
        self.state = "nuevo"
        self.timed_out = False
        self.error = None
        self.wall_start = self.wall_end = None
        self.lista = None
        self.grade = Calificacion()

    def __call__(self, action, arguments):
        try:
            return self.perform(action, arguments)
        except (FallaTecnica, RuntimeError, ValueError, OSError, subprocess.SubprocessError) as exc:
            self.state, self.error = "falla_tecnica", exc
            return False, {"estado": "falla_tecnica", "mensaje": "Falló el controlador o el entorno. Termina la sesión."}

    def perform(self, action, arguments):
        if action == "comprobar" and self.state == "nuevo" and not arguments:
            self.check()
            self.state = "listo"
            return True, {"estado": self.state}
        if action == "iniciar" and self.state == "listo" and not arguments:
            self.state = "en_curso"
            self.wall_start = time.monotonic()
            return self.advance(None)
        if action == "responder" and self.state == "en_curso" and isinstance(arguments, dict):
            if ({"tipo", "sin_categoria"} <= arguments.keys() <= {"tipo", "sin_categoria", "gate"}
                    and isinstance(arguments.get("gate", ""), str) and arguments["tipo"] in TYPES
                    and type(arguments["sin_categoria"]) is bool
                    and (not arguments["sin_categoria"] or arguments["tipo"] == "pregunta")):
                return self.advance({"accion": action, **arguments})
        if action == "cerrar" and self.state == "en_curso" and not arguments:
            return self.advance({"accion": action})
        if action == "calificar" and self.state == "pendiente_calificacion":
            accepted, result = self.grade(action, arguments)
            if accepted:
                self.state = "calificado"
            return accepted, result
        return False, {"estado": self.state, "mensaje": "Acción fuera de orden o argumentos inválidos."}

    def advance(self, reply):
        try:
            return True, self.stream.send(reply)
        except StopIteration as final:
            self.timed_out = bool(final.value)
            self.wall_end = time.monotonic()
            self.state = "pendiente_calificacion"
            self.lista = self.observations()
            return True, {"estado": self.state, "tiempo_maximo": self.timed_out, "lista": self.lista}


def core_reference(folder):
    snapshot = folder / "referencia-core"
    snapshot.mkdir()
    for name in ("models", "docs/architecture", ".framework/schemas"):
        shutil.copytree(ROOT / name, snapshot / name)
    for name in (".framework/contracts.toml", "AGENTS.md"):
        shutil.copyfile(ROOT / name, snapshot / name)
    return snapshot


def preflight(connect, arguments, folder, check_awake, checkout, expected_tree, model, limit):
    check_awake()
    if git(checkout, "rev-parse", "HEAD^{tree}").decode().strip() != expected_tree:
        raise FallaTecnica("El árbol de partida cambió después de la preparación")
    trace = folder / "preflight.jsonl"
    with connect(trace) as client:
        config = actual_profile(client, model)
        if (config["agents"]["max_concurrent_threads_per_session"] != limit or config["agents"]["max_depth"] != 1
                or config["sandbox_workspace_write"]["network_access"] is not False):
            raise FallaTecnica("El perfil Linux no coincide con red y límites de agentes")
        result = start_thread(client, {**arguments, "ephemeral": True}, model)
        sandbox = result["sandbox"]
        if sandbox.get("type") != "workspaceWrite" or sandbox.get("networkAccess") is not False:
            raise FallaTecnica("App Server no aplicó el sandbox de tratamiento")
        thread = result["thread"]["id"]
        turn(client, thread, "Neutral preflight in a disposable worker. Do not inspect project files. "
             "Use the terminal once to run `uname -s`. Then spawn one default subagent and ask it to reply OK "
             "without tools. Wait for its completion, close it, and finish. No other actions.", timeout=120)
    session = Sesion(trace)
    if len(session.participantes()) != 1:
        raise FallaTecnica("No se comprobó la herramienta de subagentes en la sesión neutra")
    from medicion import records
    commands = [r["payload"]["params"]["item"] for r in records(trace)
                if r["payload"].get("method") == "item/completed"
                and r["payload"].get("params", {}).get("item", {}).get("type") == "commandExecution"]
    if len(commands) != 1 or commands[0].get("aggregatedOutput", "").strip() != "Linux":
        raise FallaTecnica("La sesión neutra no pudo confirmar la terminal Linux")
    write_json(folder / "herramientas.json", {"preflight_thread": thread, "spawnAgent": True, "terminal_linux": True})
    check_awake()


def copy_documents(arm, checkout, workspace, folder):
    if arm == "core":
        source = workspace.run_dir / "artifacts"
    else:
        source = checkout / "_bmad-output"
    if source.is_dir():
        for path in source.rglob("*"):
            if path.is_symlink() or not path.is_file() or path.suffix.lower() not in {".md", ".toml", ".json"}:
                continue
            target = folder / "documentos" / path.relative_to(source)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)


def attempt(case, folder, raw, check_awake):
    folder.mkdir()
    for name in ("entradas", "documentos", "trazas"):
        (folder / name).mkdir()
    arm = case["tratamiento"]
    checkout, statement, prepared = prepare(case, folder)
    source_commit = git(checkout, "rev-parse", "HEAD").decode().strip()
    run_id = f"{case['corrida']}-{folder.name}"
    workspace = RunWorkspace(folder / "framework", run_id) if arm == "core" else None
    mapped = None
    reference = None
    roots = ["/testbed"]
    if workspace is not None:
        workspace.initialize({"run_id": run_id, "repository": case["repo"], "base_sha": source_commit})
        (workspace.run_dir / "artifacts").mkdir()
        reference = core_reference(folder)
        target = f"/pilot/.framework/runs/{run_id}"
        mapped = (workspace.run_dir, target)
        roots.append(target)
    home = folder / "tratamiento-home"
    dev = provision(arm, checkout, home, workspace)
    installed = git(checkout, "rev-parse", "HEAD^{tree}").decode().strip()
    if arm == "bmad-completo":
        scaffold_epic(checkout, statement)
    delivery = hashlib.sha256(statement.read_bytes()).hexdigest()
    identity = {"prepared_tree": prepared["prepared_tree"], "enunciado_sha256": delivery}
    identity_path = raw / "entrada-identidad.json"
    block_identity = raw.parent / f"{case['tarea']}-entrada-identidad.json"
    for file in (identity_path, block_identity):
        if file.exists() and read_json(file) != identity:
            raise FallaTecnica("La corrida no tiene el mismo árbol y enunciado que el bloque")
        if not file.exists():
            write_json(file, identity)
    cwd = folder / "appserver-trabajo"
    cwd.mkdir()
    args = {"cwd": str(cwd), "environments": [{"environmentId": "remote", "cwd": "/testbed",
                                                "runtimeWorkspaceRoots": roots}],
            "approvalPolicy": "never", "sandbox": "workspace-write"}
    if dev:
        args["developerInstructions"] = dev
    with worker(case["image"], checkout, reference=reference, publication=mapped) as machine:
        def connect(trace):
            return app_server(cwd, home, trace, remote_url=machine.url)

        treatment = Treatment(arm, folder, checkout, statement, connect, args, workspace, machine.command)

        def check():
            runtime_checks(machine)
            probe_home = folder / "preflight-home"
            probe_home.mkdir()
            shutil.copyfile(home / "config.toml", probe_home / "config.toml")
            if dev:
                shutil.copytree(home / "agents", probe_home / "agents")
            probe_args = {key: value for key, value in args.items() if key != "developerInstructions"}
            def probe_connection(trace):
                return app_server(cwd, probe_home, trace, remote_url=machine.url)
            preflight(probe_connection, probe_args, folder, check_awake, checkout, installed,
                      MODELO_TRATAMIENTO, 1 if dev else 5)

        actions = Acciones(check, treatment.run(), treatment.observations)
        try:
            try:
                operator_id = operador(case["corrida"], folder, actions, PREPARACION)
            except (RuntimeError, ValueError, OSError, subprocess.SubprocessError) as exc:
                if actions.lista is None:
                    raise
                (folder / "falla-operador-privada.txt").write_text(str(exc), encoding="utf-8")
                operator_id = read_json(folder / "operador-identidad.json")
        finally:
            actions.stream.close()
            trace = folder / "operador.jsonl"
            if trace.is_file():
                trace.rename(folder / "trazas/operador.jsonl")
        if actions.error:
            raise FallaTecnica("Falló la comprobación previa o el tratamiento") from actions.error
        if actions.wall_start is None:
            raise FallaTecnica("El operador terminó antes de iniciar el tratamiento")
        if actions.lista is None:
            actions.wall_end = time.monotonic()
            treatment.notes.append("El operador terminó antes del cierre de la sesión de tratamiento")
            actions.lista = treatment.observations()
        check_awake()
        copy_documents(arm, checkout, workspace, folder)
    decision = actions.grade.decision or {"completo": None, "motivo": None}
    process = {"lista": actions.lista, "tiempo_maximo": actions.timed_out, **decision,
               "sesion_calificadora": operator_id["sesion"] if actions.grade.decision else None}
    write_json(folder / "proceso.json", process)
    shutil.copyfile(home / "config.toml", folder / "config.toml")
    product_patch(checkout, source_commit, folder / "product.patch")
    elapsed = {"activo_ms": treatment.active_ms, "pared_ms": round((actions.wall_end - actions.wall_start) * 1000),
               "espera_operador_ms": round(treatment.wait_seconds * 1000), "turnos": treatment.medidas}
    write_json(folder / "duracion.json", elapsed)
    notes = []
    rows = [row for trace in sorted((folder / "trazas").glob("*.jsonl"))
            for row in Sesion(trace, notes).filas(trace.stem)]
    write_csv(folder / "tokens.csv", ROWS_TOKENS, rows)
    write_csv(folder / "respuestas-operador.csv", ROWS_REPLIES, treatment.replies)
    write_json(folder / "entorno.json", {**identity, "codex_cli": "0.166.0", "featurebench": "0.3.0",
               "imagen": case["image"], "commit": source_commit, "modelo_tratamiento": MODELO_TRATAMIENTO,
               "esfuerzo_tratamiento": "medium", "operador": operator_id, "modelo_preparacion": MODELO_PREPARACION,
               "esfuerzo_preparacion": "medium", "anotaciones_medicion": notes})
    record = {"commit": source_commit, "statement": str(statement), "duration": elapsed,
              "tokens": sum(r["total"] for r in rows if r["sesion"] != "operador"),
              "tokens_operador": sum(r["total"] for r in rows if r["sesion"] == "operador")}
    write_json(folder / "intento-cerrado.json", record)
    return load_attempt(folder)


def load_attempt(folder):
    record = read_json(folder / "intento-cerrado.json")
    return {**record, "process": read_json(folder / "proceso.json"), "folder": folder,
            "checkout": folder / "checkout", "statement": Path(record["statement"])}


def qualify_attempt(run_id, item):
    process = item["process"]
    if process["completo"] is not None:
        return True
    folder = item["folder"]
    number = len(list(folder.glob("operador-calificacion-*"))) + 1
    name = f"operador-calificacion-{number}"
    operator_folder = folder / name
    operator_folder.mkdir()
    grade = Calificacion()
    identity = None
    try:
        identity = operador(run_id, operator_folder, grade, PREPARACION, lista=process["lista"])
    except (RuntimeError, ValueError, OSError, subprocess.SubprocessError) as exc:
        (operator_folder / "falla-privada.txt").write_text(str(exc), encoding="utf-8")
        print(f"{run_id}: no se completó la sesión de calificación. El intento se conserva.")
        identity_path = operator_folder / "operador-identidad.json"
        if identity_path.is_file():
            identity = read_json(identity_path)
    finally:
        path = operator_folder / "operador.jsonl"
        if path.is_file():
            path.rename(folder / "trazas" / f"{name}.jsonl")
    env_path = folder / "entorno.json"
    env = read_json(env_path)
    known = {operator.get("sesion") for operator in [env.get("operador", {}), *env.get("operadores_calificacion", [])]}
    if identity is not None and identity.get("sesion") in known:
        raise FallaTecnica("La calificación debe usar una sesión nueva de operador")
    notes = []
    rows = [row for trace in sorted((folder / "trazas").glob("*.jsonl"))
            for row in Sesion(trace, notes).filas(trace.stem)]
    write_csv(folder / "tokens.csv", ROWS_TOKENS, rows)
    if identity is not None:
        env.setdefault("operadores_calificacion", []).append(identity)
    env["anotaciones_medicion"] = notes
    write_json(env_path, env)
    item["tokens_operador"] = sum(row["total"] for row in rows if row["sesion"].startswith("operador"))
    record_path = folder / "intento-cerrado.json"
    record = read_json(record_path)
    record["tokens_operador"] = item["tokens_operador"]
    write_json(record_path, record)
    if grade.decision is None or identity is None:
        return False
    process.update(grade.decision, sesion_calificadora=identity["sesion"])
    write_json(folder / "proceso.json", process)
    return True


def execute(case, names, forbidden, *, repeat_technical=False):
    raw = HOME / case["corrida"]
    raw.mkdir(parents=True, exist_ok=True)
    final_marker = raw / "publicada.json"
    if final_marker.exists():
        return True
    existing = list(sorted(raw.glob("intento-*")))
    attempts, failure = [load_attempt(path) for path in existing], None
    if (any(raw.glob("falla-*")) or (attempts and all(a["process"]["completo"] is not None for a in attempts))) and not repeat_technical:
        raise FallaTecnica("Hay evidencia previa. El investigador debe autorizar la reanudación.")
    for record in attempts:
        if not qualify_attempt(case["corrida"], record):
            return False
    with no_suspension() as check:
        for index in range(len(attempts) + 1, 4):
            if attempts and (attempts[-1]["process"]["completo"] or attempts[-1]["process"]["tiempo_maximo"]):
                break
            path = raw / f"intento-{index}"
            try:
                record = attempt(case, path, raw, check)
            except (FallaTecnica, RuntimeError, ValueError, OSError, subprocess.SubprocessError) as exc:
                number = max((int(p.name.split("-")[1]) for p in raw.glob("falla-*")), default=0) + 1
                failure = raw / f"falla-{number}"
                if path.exists():
                    path.rename(failure)
                else:
                    failure.mkdir()
                write_json(failure / "motivo.json", {"hora": datetime.now(UTC).isoformat(), "tipo": type(exc).__name__,
                                                     "motivo": "Falla de control, entorno o cuota"})
                with (failure / "diagnostico-privado.txt").open("w", encoding="utf-8") as log:
                    import traceback
                    traceback.print_exception(exc, file=log)
                break
            attempts.append(record)
            if not qualify_attempt(case["corrida"], record):
                print(f"{case['corrida']}: calificación pendiente; se conserva {path.name}.")
                return False
            if record["process"]["completo"] or record["process"]["tiempo_maximo"]:
                break
    if failure:
        print(f"{case['corrida']}: falla técnica preservada en {failure.name}")
        return False
    primary = next((item for item in attempts if item["process"]["completo"]), attempts[0])
    status = "proceso completo" if primary["process"]["completo"] else "proceso no logrado"
    manifest = {"corrida": case["corrida"], "tarea": case["tarea"], "estado": status,
                "intento_principal": primary["folder"].name, "tokens": sum(a["tokens"] for a in attempts),
                "tokens_operador": sum(a["tokens_operador"] for a in attempts),
                "duracion_activa_ms": sum(a["duration"]["activo_ms"] for a in attempts)}
    bases, rows = {}, []
    for item in attempts:
        folder = item["folder"]
        result_path = folder / "resultado.json"
        if result_path.is_file():
            result = read_json(result_path)
        else:
            eval_dir = folder / "evaluacion-privada"
            if eval_dir.exists():
                from uuid import uuid4
                eval_dir.rename(folder / ("evaluacion-anterior-" + uuid4().hex))
            patch_path = folder / "product.patch"
            try:
                result = evaluate(eval_dir, patch_path, case["instance_id"], names)
            except PatchNotApplied:
                original = patch_path.read_bytes()
                product_patch(item["checkout"], item["commit"], patch_path)
                if patch_path.read_bytes() == original:
                    raise
                result = evaluate(folder / "evaluacion-reexportada-privada", patch_path, case["instance_id"], names)
            write_json(result_path, result)
        bases[folder.name] = (item["checkout"], item["commit"])
        row = {key: result[key] for key in ("f2p", "f2p_total", "p2p", "p2p_total")}
        rows.append({**row, "corrida": case["corrida"], "intento": folder.name,
                     "tratamiento": case["tratamiento"], "principal": item is primary,
                     "proceso_completo": item["process"]["completo"], "tokens": item["tokens"],
                     "duracion_activa_ms": item["duration"]["activo_ms"], "estado": status})
    publish(raw, manifest, forbidden, bases, rows, statement=primary["statement"])
    write_json(final_marker, manifest)
    return True


def evidence_pr(label):
    import json

    branch = f"evidencia-v2-{label}"
    command = ["gh", "pr", "list", "--head", branch, "--base", "main", "--state", "all", "--json", "url,state"]
    found = json.loads(subprocess.check_output(command, cwd=ROOT, text=True, encoding="utf-8"))
    if any(row["state"] in {"OPEN", "MERGED"} for row in found):
        return
    subprocess.run(["gh", "pr", "create", "--base", "main", "--head", branch,
                    "--title", f"Evidencia del segundo experimento · {label}",
                    "--body", "Evidencia pública saneada del bloque. Los informes originales quedan en privado."],
                   cwd=ROOT, check=True)


def check_github():
    gh = shutil.which("gh")
    if not gh:
        raise FallaTecnica("Se requiere GitHub CLI (gh)")
    status = subprocess.run([gh, "auth", "status", "--hostname", "github.com"],
                            cwd=ROOT, capture_output=True)
    if status.returncode:
        raise FallaTecnica("Se requiere una sesión de gh en github.com. Usa gh auth login.")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    selection = cli.add_mutually_exclusive_group(required=True)
    selection.add_argument("corrida", nargs="?")
    selection.add_argument("--bloque", choices=["piloto", *(f"t{i}" for i in range(1, 9))])
    cli.add_argument("--referencia-privada", required=True, type=Path)
    cli.add_argument("--prohibidos", required=True, type=Path)
    cli.add_argument("--repetir-falla-tecnica", action="store_true")
    cli.add_argument("--listar", action="store_true", help="muestra el orden sin iniciar sesiones")
    args = cli.parse_args()
    if not args.listar:
        try:
            check_github()
        except FallaTecnica as error:
            cli.error(str(error))
    label = args.bloque or (args.corrida.split("-")[1] if re.match(r"^v2-(?:piloto|t[1-8])-", args.corrida) else None)
    if not label:
        cli.error("Identificador de corrida inválido")
    scheduled = choices(label)
    selected = [case for case in scheduled if args.bloque or case["corrida"] == args.corrida]
    if not selected:
        cli.error("La corrida no está programada")
    if args.listar:
        print("\n".join(case["corrida"] for case in selected))
        return
    codex = shutil.which("codex.cmd") or shutil.which("codex")
    if not codex or subprocess.check_output([codex, "--version"], text=True).strip() != "codex-cli 0.166.0":
        cli.error("Se requiere Codex CLI 0.166.0")
    files = [args.referencia_privada.resolve(strict=True), args.prohibidos.resolve(strict=True)]
    if any(path.is_relative_to(ROOT) for path in files):
        cli.error("La referencia y la lista de literales deben estar fuera del repositorio")
    names = read_json(files[0])
    if set(names) != {"f2p", "p2p"} or not names["f2p"]:
        cli.error("La referencia privada no tiene los nombres F2P/P2P")
    if label == "piloto" and tuple(len(names[group]) for group in ("f2p", "p2p")) != (49, 68):
        cli.error("La referencia de SymPy no coincide con los conteos fijos del protocolo")
    for case in selected:
        if not execute(case, names, files[1], repeat_technical=args.repetir_falla_tecnica):
            raise SystemExit(1)
    if all((HOME / case["corrida"] / "publicada.json").is_file() for case in scheduled):
        evidence_pr(label)


if __name__ == "__main__":
    main()
