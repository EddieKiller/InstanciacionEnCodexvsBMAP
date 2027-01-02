"""Read native App Server evidence without scoring the product."""

import gzip
import json
import re
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from pathlib import Path


CORE_ROLES = ("Decomposer", "Architect", "Implementer", "Verifier", "SecurityAuditor")
ROLE = re.compile(r"\b(Decomposer|Architect|Explorer|Implementer|Verifier|Security[ _]?Auditor)\b", re.I)
REVIEWERS = {
    "quick": re.compile(r"unmet requirements, invariants, OKR|\bquick (?:code )?review", re.I),
    "blind-hunter": re.compile(r"blind.hunter|conduct a review of content", re.I),
    "edge-case-hunter": re.compile(r"edge-case-hunter\.md|edge case hunter", re.I),
    "verification-gap": re.compile(r"verification-gap\.md|verification gap reviewer", re.I),
    "intent-alignment": re.compile(r"intent.alignment auditor", re.I),
}
IMPLEMENTER = re.compile(r"\bimplement(?:er|ation subagent)\b|\bimplement (?:the|this|only)\b", re.I)


def records(path: Path) -> Iterable[dict]:
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8-sig") as stream:
        for line in stream:
            if line.strip():
                yield json.loads(line)


@dataclass(frozen=True)
class Tokens:
    entrada: int
    cache: int
    salida: int
    total: int

    @classmethod
    def from_native(cls, counter):
        tokens = cls(*(counter[name] for name in (
            "inputTokens", "cachedInputTokens", "outputTokens", "totalTokens")))
        if any(type(value) is not int or value < 0 for value in asdict(tokens).values()):
            raise ValueError("Contador de tokens inválido")
        if tokens.entrada + tokens.salida != tokens.total or tokens.cache > tokens.entrada:
            raise ValueError("El contador de tokens no cuadra")
        return tokens


class Sesion:
    def __init__(self, path: Path):
        self.root = None
        self.tokens = {}
        self.turns = {}
        self.spawn = {}
        self.finished = set()
        self.roles = {}
        for record in records(path):
            row = record.get("payload", record)
            params = row.get("params", {})
            match row.get("method"):
                case "thread/started":
                    thread = params["thread"]
                    if self.root is None:
                        self.root = thread["id"]
                    if thread.get("agentRole"):
                        self.roles[thread["id"]] = thread["agentRole"]
                case "thread/tokenUsage/updated":
                    self.tokens[params["threadId"]] = Tokens.from_native(params["tokenUsage"]["total"])
                case "turn/completed":
                    turn = params["turn"]
                    self.turns[params["threadId"], turn["id"]] = turn.get("durationMs")
                case "item/completed":
                    self._collaboration(params["item"])
        if self.root is None:
            raise ValueError(f"Traza sin inicio de sesión: {path.name}")

    def _collaboration(self, item):
        if item.get("type") != "collabAgentToolCall" or item.get("status") != "completed":
            return
        if item.get("tool") == "spawnAgent":
            for thread in item.get("receiverThreadIds", []):
                self.spawn[thread] = (item.get("senderThreadId"), item.get("prompt") or "")
        if item.get("tool") == "wait":
            self.finished.update(thread for thread, state in item.get("agentsStates", {}).items()
                                 if state.get("status") == "completed")

    def participantes(self):
        return {thread: prompt for thread, (parent, prompt) in self.spawn.items()
                if parent == self.root and thread != self.root and thread in self.finished
                and thread in self.tokens}

    def duracion_ms(self):
        durations = [value for (thread, _), value in self.turns.items() if thread == self.root]
        if not durations or any(type(value) is not int or value < 0 for value in durations):
            raise ValueError("Falta durationMs de un turno principal")
        return sum(durations)

    def filas(self, nombre):
        if self.root not in self.tokens or self.spawn.keys() - self.tokens.keys():
            raise ValueError("Faltan contadores nativos de una sesión o subagente")
        for thread, counter in self.tokens.items():
            yield {"sesion": nombre, "hilo": thread,
                   "rol": self.roles.get(thread, "principal" if thread == self.root else "subagente"),
                   **asdict(counter)}


def proceso_core(sesion, events):
    roles = {}
    for thread, prompt in sesion.participantes().items():
        match = ROLE.search(sesion.roles.get(thread, prompt))
        if match:
            label = re.sub(r"[ _]", "", match.group(1)).casefold()
            roles.setdefault(label, []).append(thread)
    requested = set()
    approved = set()
    for event in events:
        gate = event.get("gate", {})
        name = gate.get("gate_id")
        if event.get("event") == "GATE_REQUESTED" and gate.get("status") == "PENDING":
            requested.add(name)
            approved.discard(name)
        if event.get("event") == "GATE_DECIDED" and name in requested and gate.get("status") == "APPROVED":
            approved.add(name)
    gates = {"S01": "S01" in approved, "S02": "S02" in approved,
             "S07/S08": bool(approved & {"S07/S08", "S07S08"}) or {"S07", "S08"} <= approved}
    agents = {role: roles.get(role.casefold(), []) for role in CORE_ROLES}
    return {"completo": all(agents.values()) and all(gates.values()), "agentes": agents, "gates": gates}


def proceso_build(sesion, plan: bool, *, completo: bool):
    participants = sesion.participantes()
    expected = set(REVIEWERS) - {"quick"} if completo else {"quick"}
    reviews = {name: [] for name in sorted(expected)}
    implementers = []
    for thread, prompt in participants.items():
        matches = [name for name, pattern in REVIEWERS.items() if pattern.search(prompt)]
        if len(matches) == 1 and matches[0] in reviews:
            reviews[matches[0]].append(thread)
        if not matches and IMPLEMENTER.search(prompt):
            implementers.append(thread)
    finished = plan and all(reviews.values()) and (not completo or bool(implementers))
    return {"completo": finished, "plan": plan, "implementadores": implementers, "revisores": reviews}
