"""Treatment setup and the interaction protocol shared by the three arms."""

import json
import re
import shutil
import subprocess
import sys
import time
import tomllib
from pathlib import Path, PurePosixPath

from evidencia import read_json, write_json
from medicion import Sesion, proceso_build, proceso_core, records
from sesiones import ROOT, ESFUERZO, MODELO_TRATAMIENTO, FallaTecnica, start_thread, turn

from core_v1.resumption import HumanDecisionStore
from core_v1.run import RunWorkspace


TREATMENTS = ("core", "bmad-completo", "bmad-build")
PERMISSION = "You may use subagents whenever your workflow asks for them."
DOCUMENT_MISSING = "The expected document is missing. Complete this step and continue."
FORMAT = "The last output could not be read. Fix its format and continue."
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
    (checkout / "_bmad/custom/core.toml").write_text('[core]\nactive_initiative = "epic-tarea"\n', encoding="utf-8")


def documents(checkout, kind):
    output = checkout / "_bmad-output"
    if kind == "historias":
        return sorted((checkout / EPIC / "tickets").glob("story-*.md"))
    if kind == "plan":
        return sorted(output.rglob("plan*.md"))
    return sorted(path for path in output.rglob("*.md")
                  if path.stem.startswith(kind) or path.parent.name.startswith(kind + "-"))


class GateStore(HumanDecisionStore):
    def _artifact_path(self, ref):
        prefix = f"/pilot/.framework/runs/{self.workspace.run_id}/"
        if ref.startswith(prefix):
            relative = PurePosixPath(ref[len(prefix):])
            artifact = (self.workspace.run_dir / Path(*relative.parts)).resolve(strict=True)
            if not artifact.is_relative_to((self.workspace.run_dir / "artifacts").resolve()):
                raise ValueError("La publicación está fuera de artifacts")
            return artifact, "CONTAINER_PUBLICATION"
        return super()._artifact_path(ref)


class Treatment:
    def __init__(self, arm, folder, checkout, statement, connect, thread_arguments, workspace=None):
        self.arm, self.folder, self.checkout = arm, folder, checkout
        self.statement = statement.read_text(encoding="utf-8")
        self.connect, self.thread_arguments, self.workspace = connect, thread_arguments, workspace
        self.active_ms = 0
        self.document_checks = {}
        self.sessions = {}
        self.fixups = 0
        self.replies = []
        self.wait_started = None
        self.wait_seconds = 0.0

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
                stories = tomllib.loads(tickets.read_text(encoding="utf-8")).get("entry", [])
                for position, story in enumerate(stories, 1):
                    reference = f"Read /testbed/{EPIC.as_posix()}/enunciado.md."
                    yield (f"{position + 4:02d}-historia-{position}",
                           f"$bmad-build {story['id']}\n\n{reference}\n\n{PERMISSION}", "plan")

    def gate(self):
        if self.workspace is None:
            return None
        events_file = self.workspace.framework_events_path
        pending = {}
        for event in records(events_file):
            gate = event.get("gate", {})
            name = gate.get("gate_id")
            if event.get("event") == "GATE_REQUESTED" and gate.get("status") == "PENDING":
                pending[name] = gate
            elif event.get("event") == "GATE_DECIDED":
                pending.pop(name, None)
        return next(iter(pending), None)

    def gate_response(self, gate_name):
        review = GateStore(self.workspace).pending_gate(gate_name)
        revisions = ", ".join(f"{ref['artifact_id']} r{ref['revision']} {ref['digest']}"
                              for ref in review.reviewed_artifact_refs)
        return (f"approve. {gate_name} APROBADO por delegacion expresa de EquipoDeDesarrollo a su operador externo.\n"
                f"Revisiones: {revisions}. Continua.")

    def run(self):
        for name, prompt, expected in self.stages():
            previous = set(documents(self.checkout, expected)) if expected else set()
            (self.folder / "entradas" / f"{name}.md").write_text(prompt, encoding="utf-8", newline="\n")
            trace = self.folder / "trazas" / f"{name}.jsonl"
            with self.connect(trace) as connection:
                started = start_thread(connection, self.thread_arguments, MODELO_TRATAMIENTO)
                thread = started["thread"]["id"]
                if self.workspace and name == "01-orquestador":
                    self.workspace.bindings.bind(thread_id=thread, session_id=started["thread"].get("sessionId"),
                        agent_id=f"A:{self.workspace.run_id}:OR", role_profile_id="orchestrator",
                        parent_thread_id=None, spawn_call_id=None,
                        evidence_ref=connection.response_evidence_refs[connection.request_id])
                warned = False
                while True:
                    remaining = MAX_TIME - self.active_ms / 1000
                    if remaining <= 0:
                        return True
                    result = turn(connection, thread, prompt, timeout=remaining)
                    if result["timeout"]:
                        return True
                    self.active_ms += result["duration_ms"]
                    pending = self.gate()
                    question = last_question(result["text"])
                    if pending or question:
                        self.wait_started = time.monotonic()
                        reply = yield {"pedido": f"¿Aprueba la Gate {pending}?" if pending else question}
                        self.wait_seconds += time.monotonic() - self.wait_started
                        category = reply["tipo"]
                        prompt = self.gate_response(pending) if pending and category == "aprobación" else ANSWERS[category]
                        self.replies.append({"sesion": name, "tipo": category, "texto": prompt,
                                             "sin_categoria": reply["sin_categoria"], "gate": pending})
                        continue
                    if not result["text"].strip() and self.fixups < 2:
                        self.fixups += 1
                        prompt = FORMAT
                        continue
                    if expected and not (set(documents(self.checkout, expected)) - previous) and not warned:
                        warned = True
                        prompt = DOCUMENT_MISSING
                        continue
                    break
            self.sessions[name] = Sesion(trace)
            if expected:
                self.document_checks[name] = bool(set(documents(self.checkout, expected)) - previous)
        return False

    def process(self):
        if self.arm == "core":
            return proceso_core(self.sessions["01-orquestador"], records(self.workspace.framework_events_path))
        if self.arm == "bmad-build":
            return proceso_build(self.sessions["01-build"], self.document_checks["01-build"], completo=False)
        planning = {name: self.document_checks.get(name, False) for name, _, _ in PLANNING}
        stories = {name: proceso_build(session, self.document_checks[name], completo=True)
                   for name, session in self.sessions.items() if "-historia-" in name}
        return {"completo": all(planning.values()) and bool(stories) and all(s["completo"] for s in stories.values()),
                "documentos": planning, "historias": stories}


def last_question(message):
    """Forward only a final request, with inline code and links removed."""
    prose = re.sub(r"```.*?```", "", message, flags=re.S)
    lines = list(filter(str.strip, prose.splitlines()))
    if not lines:
        return None
    line = re.sub(r"`[^`]*`|https?://\S+", "[omitido]", lines[-1]).strip()
    if "?" in line or re.search(r"\b(?:please confirm|please approve|let me know|awaiting approval)\b", line, re.I):
        return line[:800]
    return None
