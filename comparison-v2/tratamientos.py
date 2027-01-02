"""Treatment setup and the interaction protocol shared by the three arms."""

import hashlib
import json
import re
import shutil
import subprocess
import sys
import time
import tomllib
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

from medicion import Sesion, records
from sesiones import ROOT, MODELO_TRATAMIENTO, FallaTecnica, start_thread, turn

from core_v1.resumption import HumanDecisionStore
from core_v1.run import RunWorkspace


TREATMENTS = ("core", "bmad-completo", "bmad-build")
PERMISSION = "You may use subagents whenever your workflow asks for them."
DOCUMENT_MISSING = "The expected document is missing. Complete this step and continue."
ANSWERS = {
    "aprobación": "approve",
    "elección": "Choose the option you recommend, record it as an assumption, and continue.",
    "pregunta": "The task statement contains all available information. Use your recommended answer, record it as an assumption, and continue.",
    "subagentes": "Yes. Use subagents whenever your workflow asks for them.",
}
PLANNING = (
    ("01-analisis", "$bmad-agent-analyst Create a brief for this task with the brief template.", "brief"),
    ("02-producto", "$bmad-agent-pm Create the prd-epic for the active epic.", "prd-epic"),
    ("03-arquitectura", "$bmad-agent-architect Create the arch-epic for the active epic.", "arch-epic"),
    ("04-historias", "$bmad-agent-po Refine the active epic, slice it into ordered stories and refine each story.", "historias"),
)
MAX_TIME = 120 * 60
EPIC = Path("_bmad-output/epic-tarea")


def git(checkout, *args):
    return subprocess.run(["git", "-C", str(checkout), *args], check=True, capture_output=True).stdout


def prepare(case, folder):
    checkout = folder / "checkout"
    if case["tarea"] == "piloto":
        args = [sys.executable, str(ROOT / "comparison/prepare_case.py"), "piloto", "--target", str(checkout)]
        result = subprocess.run(args, cwd=ROOT, capture_output=True, check=True, text=True, encoding="utf-8")
        prepared = json.loads(result.stdout.strip().splitlines()[-1])
        statement = Path(prepared["prompt"]).with_name("task.md")
    else:
        from uuid import uuid4
        sys.path.insert(0, str(ROOT / "scripts"))
        from run_experiment import check_environment, official_row, paths
        from featurebench_preparation import prepare as prepare_featurebench
        from core_v1.featurebench import sanitize_task_row, write_task_descriptor

        check_environment()
        run_id = f"v2-{case['tarea']}-{uuid4().hex}"
        descriptor, statement, inputs = paths(case["tarea"], run_id)
        inputs.mkdir(parents=True)
        task = sanitize_task_row(official_row(case), label=case["tarea"])
        if case["commit"] != task.base_sha or case["repo"] != task.repository:
            raise FallaTecnica("La muestra congelada no coincide con FeatureBench")
        write_task_descriptor(descriptor, task)
        statement.write_bytes(task.problem_statement.encode("utf-8"))
        manifest = prepare_featurebench(run_id, checkout)
        prepared = {"prepared_tree": manifest["prepared_tree_sha"], "instance_id": task.instance_id}
    if prepared["instance_id"] != case["instance_id"]:
        raise FallaTecnica("La instancia preparada no coincide con la planificada")
    if git(checkout, "rev-parse", "HEAD^{tree}").decode().strip() != prepared["prepared_tree"]:
        raise FallaTecnica("El árbol de la aplicación preparada no coincide")
    return checkout, statement, prepared


def instructions(workspace):
    original = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    example = ROOT / "comparison/evidence/formal/instrucciones-core/T3-2-core-20261224-151452.md"
    appendix = next(line for line in example.read_text(encoding="utf-8").splitlines()
                    if line.startswith("Linux publication note:"))
    prefix = f"""# Core-V1 isolated runtime path mapping

Resolve Core-V1 model and contract references from the read-only /framework-reference.
The application checkout is /testbed. Its code is separate from Core-V1.
Run ID: {workspace.run_id}
Framework root for artifact refs: /pilot
Absolute run publication directory: /pilot/.framework/runs/{workspace.run_id}
The provisioned Codebase and authoritative semantic event and artifact registries are there.

{appendix}

"""
    return prefix + original


def provision(arm, checkout, home, workspace=None):
    if arm == "core":
        home.mkdir()
        shutil.copyfile(ROOT / ".codex/config.toml", home / "config.toml")
        shutil.copytree(ROOT / ".codex/agents", home / "agents")
        shutil.copytree(ROOT / ".agents/skills", home / "skills")
        delivery = instructions(workspace)
        (home / "AGENTS.md").write_text(delivery, encoding="utf-8", newline="\n")
        return delivery
    subprocess.run([sys.executable, str(ROOT / "comparison/setup_bmad.py"), "--target", str(checkout),
                    "--home", str(home)], check=True, capture_output=True)
    config = home / "config.toml"
    text = config.read_text(encoding="utf-8")
    text, matches = re.subn(r"(?m)^max_concurrent_threads_per_session = 1$",
                            "max_concurrent_threads_per_session = 5", text)
    if matches != 1:
        raise FallaTecnica("No se pudo fijar el máximo de 5 subagentes de BMAD")
    config.write_text(text, encoding="utf-8", newline="\n")
    return None


def scaffold_epic(checkout, statement):
    epic = checkout / EPIC
    epic.mkdir(parents=True)
    (epic / "epic-tarea.md").write_text('---\ntype: epic\ntitle: Task\nparent: ""\n---\n', encoding="utf-8")
    shutil.copyfile(statement, epic / "enunciado.md")
    (checkout / "_bmad/custom/bmad-build.toml").write_text('[workflow]\nroute = "full"\nreview = "thorough"\n',
                                                            encoding="utf-8")
    (checkout / "_bmad/custom/config.toml").write_text('[core]\nactive_initiative = "epic-tarea"\n', encoding="utf-8")


def documents(checkout, kind):
    output = checkout / "_bmad-output"
    if kind == "historias":
        return sorted((checkout / EPIC / "tickets").glob("story-*.md"))
    if kind == "plan":
        return sorted({*output.rglob("plan*.md"), *output.rglob("*-plan.md")})
    return sorted(path for path in output.rglob("*.md")
                  if path.stem.startswith(kind) or path.parent.name.startswith(kind + "-"))


class GateStore(HumanDecisionStore):
    def _artifact_path(self, ref):
        prefix = f"/pilot/.framework/runs/{self.workspace.run_id}/"
        if ref.startswith(prefix):
            relative = PurePosixPath(ref[len(prefix):])
            artifact = (self.workspace.run_dir / Path(*relative.parts)).resolve(strict=True)
            mode = "CONTAINER_PUBLICATION"
        else:
            artifact, mode = super()._artifact_path(ref)
        if not artifact.is_relative_to((self.workspace.run_dir / "artifacts").resolve()):
            raise ValueError("La publicación está fuera de artifacts")
        return artifact, mode


class Treatment:
    def __init__(self, arm, folder, checkout, statement, connect, thread_arguments, workspace=None, runner=None):
        self.arm, self.folder, self.checkout = arm, folder, checkout
        self.statement = statement.read_text(encoding="utf-8")
        self.connect, self.thread_arguments, self.workspace = connect, thread_arguments, workspace
        self.active_ms = 0
        self.plan_routes = {}
        self.sessions = {}
        self.notes = []
        self.runner = runner
        self.story_marks = []
        self.replies = []
        self.wait_started = None
        self.wait_seconds = 0.0
        self.medidas = []

    def stages(self):
        if self.arm == "core":
            yield "01-orquestador", self.statement, None
        elif self.arm == "bmad-build":
            yield ("01-build", "$bmad-build Follow the installed interactive workflow in "
                   f"/testbed/.agents/skills/bmad-build/SKILL.md.\n\n{self.statement}\n\n{PERMISSION}", "plan")
        else:
            for index, (name, prompt, kind) in enumerate(PLANNING):
                reference = self.statement if index == 0 else f"Read /testbed/{EPIC.as_posix()}/enunciado.md."
                yield name, f"{prompt}\n\n{reference}\n\n{PERMISSION}", kind
            tickets = self.checkout / EPIC / "tickets/tickets.toml"
            if tickets.is_file():
                try:
                    stories = tomllib.loads(tickets.read_text(encoding="utf-8")).get("entry", [])
                    if not isinstance(stories, list):
                        raise ValueError("entry debe ser una lista")
                except (OSError, ValueError):
                    self.notes.append("tickets.toml: no se pudieron leer las historias")
                    return
                previous = []
                for position, story in enumerate(stories, 1):
                    if not isinstance(story, dict) or type(story.get("id")) is not int:
                        self.notes.append(f"tickets.toml: historia {position} sin identificador legible")
                        continue
                    self.clear_built_dependencies(story, previous)
                    previous.append(story)
                    reference = f"Read /testbed/{EPIC.as_posix()}/enunciado.md."
                    yield (f"{position + 4:02d}-historia-{position}",
                           f"$bmad-build {story['id']}\n\n{reference}\n\n{PERMISSION}", "plan")

    def clear_built_dependencies(self, story, previous):
        dependencies = story.get("after", [])
        if not isinstance(dependencies, list):
            self.notes.append(f"Historia {story['id']}: dependencias ilegibles")
            return
        needs_done = {str(dep) for dep in dependencies if isinstance(dep, (str, int))}
        for dependency in previous:
            identifier = str(dependency["id"])
            if identifier not in needs_done:
                continue
            expression = re.compile(rf"(?ms)\A---\s*\n(?:(?!^---).)*^ticket:\s*['\"]?{re.escape(identifier)}['\"]?\s*\n")
            candidates = [path for path in documents(self.checkout, "plan") if not path.is_symlink()
                          and (text := self.read_plan(path)) and expression.search(text)
                          and re.search(r"(?m)^status:\s*['\"]?built['\"]?\s*$", text)]
            if not candidates:
                continue
            if len(candidates) != 1 or self.runner is None:
                self.notes.append(f"Historia {identifier}: plan BMAD ambiguo o no disponible")
                continue
            try:
                self.runner("/usr/local/bin/uv", "run", "/testbed/_bmad/method/scripts/tickets.py", "--project-root",
                            "/testbed", "mark", f"/testbed/{EPIC.as_posix()}", identifier, "done")
            except FallaTecnica:
                self.notes.append(f"Historia {identifier}: no se pudo marcar el plan BMAD como done")
                continue
            self.story_marks.append({"historia": identifier, "siguiente": story["id"], "desde": "built", "hasta": "done"})

    def read_plan(self, path):
        try:
            return path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            self.notes.append(f"{path.name}: plan BMAD ilegible")
            return ""

    def gate_response(self, gate_name):
        try:
            review = GateStore(self.workspace).pending_gate(gate_name)
            revisions = ", ".join(
                f"{item['artifact_ref']['artifact_id']} r{item['artifact_ref']['revision']} {item['digest']}"
                for item in review.artifacts)
        except (OSError, ValueError, RuntimeError, LookupError, TypeError, AttributeError) as error:
            revisions = "las publicadas para esta Gate"
            reason = getattr(error, "code", None) or type(error).__name__
            self.notes.append(f"Gate {gate_name}: no se pudieron verificar las revisiones ({reason})")
        if not revisions:
            self.notes.append(f"Gate {gate_name}: sin revisiones legibles")
            revisions = "las publicadas para esta Gate"
        return (f"approve. {gate_name} APROBADO por delegacion expresa de EquipoDeDesarrollo a su operador externo.\n"
                f"Revisiones: {revisions}. Continua.")

    def run(self):
        for name, prompt, expected in self.stages():
            if self.active_ms >= MAX_TIME * 1000:
                return True
            previous = set(documents(self.checkout, expected)) if expected else set()
            (self.folder / "entradas" / f"{name}.md").write_text(prompt, encoding="utf-8", newline="\n")
            trace = self.folder / "trazas" / f"{name}.jsonl"
            self.sessions[name] = trace
            with self.connect(trace) as connection:
                started = start_thread(connection, self.thread_arguments, MODELO_TRATAMIENTO)
                thread = started["thread"]["id"]
                if self.workspace and name == "01-orquestador":
                    self.workspace.bindings.bind(thread_id=thread, session_id=started["thread"].get("sessionId"),
                        agent_id=f"A:{self.workspace.run_id}:OR", role_profile_id="orchestrator",
                        parent_thread_id=None, spawn_call_id=None,
                        evidence_ref=connection.response_evidence_refs[connection.request_id])
                warned = False
                timed_out = False
                while True:
                    remaining = MAX_TIME - self.active_ms / 1000
                    if remaining <= 0:
                        return True
                    result = turn(connection, thread, prompt, timeout=remaining)
                    self.active_ms += result["duration_ms"]
                    self.medidas.append({"sesion": name, "turno": result["turn_id"],
                                         "ms": result["duration_ms"], "fuente": result["duration_source"]})
                    if result["timeout"] or self.active_ms >= MAX_TIME * 1000:
                        timed_out = True
                        break
                    message = mensaje_operador(result["text"])
                    self.wait_started = time.monotonic()
                    try:
                        reply = yield {"estado": "turno_cerrado", "mensaje": message}
                    finally:
                        self.wait_seconds += time.monotonic() - self.wait_started
                    if reply["accion"] == "cerrar":
                        if expected and not (set(documents(self.checkout, expected)) - previous) and not warned:
                            warned = True
                            prompt = DOCUMENT_MISSING
                            continue
                        break
                    category = reply["tipo"]
                    gate = reply.get("gate") if self.workspace and category == "aprobación" else None
                    prompt = self.gate_response(gate) if gate else ANSWERS[category]
                    self.replies.append({"hora": datetime.now(UTC).isoformat(), "sesion": name,
                                         "pedido": message, "tipo": category, "texto": prompt,
                                         "sin_categoria": reply["sin_categoria"], "gate": gate,
                                         "authorizing_actor": "EquipoDeDesarrollo" if gate else "",
                                         "executed_by": "gpt-6.2-sol medium", "personal_review": False})
            if expected:
                produced = set(documents(self.checkout, expected)) - previous
                if expected == "plan":
                    routes = {match.group(1) for plan in produced if not plan.is_symlink()
                              for match in re.finditer(r"(?m)^route:\s*['\"]?(oneshot|full)\b",
                                                       self.read_plan(plan))}
                    self.plan_routes[name] = next(iter(routes)) if len(routes) == 1 else None
            if timed_out:
                return True
        return False

    def observations(self):
        if self.workspace:
            source = self.workspace.run_dir / "artifacts"
            list(records(self.workspace.framework_events_path, self.notes))
            registry = list(records(self.workspace.artifacts_path, self.notes))
            registered = {}
            store = GateStore(self.workspace)
            for entry in registry:
                if entry.get("artifact_type") == "Codebase":
                    continue
                try:
                    path, _ = store._artifact_path(entry["ref"])
                    with path.open("rb") as handle:
                        digest = "sha256:" + hashlib.file_digest(handle, "sha256").hexdigest()
                except (OSError, ValueError, KeyError, TypeError, AttributeError):
                    self.notes.append("Registro de artefactos: documento o referencia ilegible")
                    continue
                registered[path.relative_to(source.resolve()).as_posix()] = digest
                if entry.get("digest") != digest:
                    self.notes.append(f"{path.name}: SHA-256 distinto del registro")
        else:
            source = self.checkout / "_bmad-output"
            registered = None
        names = sorted(path.relative_to(source).as_posix() for path in source.rglob("*")
                       if path.is_file() and not path.is_symlink() and path.suffix.lower() in {".md", ".toml", ".json"})
        if registered is not None:
            self.notes.extend(f"{name}: documento sin registro" for name in names if name not in registered)
        output = {"tratamiento": self.arm, "sesiones": lista_sesiones(self.sessions, self.notes), "documentos": names,
                  "aprobaciones": [{"sesion": response["sesion"], "gate": response["gate"], "texto": response["texto"]}
                                   for response in self.replies if response["tipo"] == "aprobación"],
                  "anotaciones": list(dict.fromkeys(self.notes))}
        if self.plan_routes:
            output["rutas"] = self.plan_routes
        if self.story_marks:
            output["marcas_de_historias"] = self.story_marks
        return output


def lista_sesiones(traces, notes=None):
    def excerpt(prompt):
        lines = mensaje_operador(prompt).splitlines()
        return [line[:350] for line in lines if line.strip()][:4]

    result = []
    for name, path in traces.items():
        session = Sesion(path, notes)
        result.append({"sesion": name, "hilo": session.root, "subagentes": session.observaciones(excerpt)})
    return result


def mensaje_operador(message):
    """Preserve the whole last message outside Markdown fences."""
    output = []
    fence = None
    for line in message.splitlines():
        marker = re.match(r"^\s*(?:>\s*)?(`{3,}|~{3,})(.*)$", line)
        if fence:
            if marker and marker[1][0] == fence[0] and len(marker[1]) >= len(fence) and not marker[2].strip():
                fence = None
        elif marker:
            fence = marker[1]
        else:
            output.append(line)
    return "\n".join(output).strip()
