"""Read native App Server evidence without scoring the product."""

import gzip
import json
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from pathlib import Path


def records(path: Path, notes=None) -> Iterable[dict]:
    opener = gzip.open if path.suffix == ".gz" else open
    try:
        with opener(path, "rb") as stream:
            for number, raw in enumerate(stream, 1):
                if not raw.strip():
                    continue
                try:
                    row = json.loads(raw.decode("utf-8-sig"))
                    if not isinstance(row, dict):
                        raise ValueError("Se esperaba un objeto JSON")
                except (ValueError, UnicodeError):
                    if notes is None:
                        raise
                    notes.append(f"{path.name}, línea {number}: registro JSONL ilegible")
                    continue
                yield row
    except OSError:
        if notes is None:
            raise
        notes.append(f"{path.name}: registro no disponible")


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
    def __init__(self, path: Path, notes=None):
        self.root = None
        self.tokens = {}
        self.turns = {}
        self.spawn = {}
        self.finished = set()
        self.roles = {}
        self.notes = notes
        for record in records(path, notes):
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
        if self.root is None and notes is None:
            raise ValueError(f"Traza sin inicio de sesión: {path.name}")
        if self.root is None and notes is not None:
            notes.append(f"{path.name}: sin evento de inicio de sesión")

    def _collaboration(self, item):
        if item.get("type") != "collabAgentToolCall" or item.get("status") != "completed":
            return
        if item.get("tool") == "spawnAgent":
            for thread in item.get("receiverThreadIds", []):
                self.spawn[thread] = (item.get("senderThreadId"), item.get("prompt") or "")
        self.finished.update(thread for thread, state in item.get("agentsStates", {}).items()
                             if state.get("status") == "completed")

    def participantes(self):
        return {thread: prompt for thread, (parent, prompt) in self.spawn.items()
                if parent == self.root and thread != self.root and thread in self.finished
                and thread in self.tokens}

    def observaciones(self, extract):
        return [{"hilo": thread, "hilo_padre": parent, "rol_nativo": self.roles.get(thread),
                 "encargo": extract(prompt), "terminó": thread in self.finished}
                for thread, (parent, prompt) in self.spawn.items()]

    def duracion_ms(self):
        durations = [value for (thread, _), value in self.turns.items() if thread == self.root]
        if not durations or any(type(value) is not int or value < 0 for value in durations):
            raise ValueError("Falta durationMs de un turno principal")
        return sum(durations)

    def filas(self, nombre):
        missing = ({self.root} | self.spawn.keys()) - self.tokens.keys()
        if missing:
            if self.notes is None:
                raise ValueError("Faltan contadores nativos de una sesión o subagente")
            self.notes.append(f"{nombre}: faltan contadores nativos de {len(missing)} hilo(s)")
        for thread, counter in self.tokens.items():
            yield {"sesion": nombre, "hilo": thread,
                   "rol": self.roles.get(thread, "principal" if thread == self.root else "subagente"),
                   **asdict(counter)}
