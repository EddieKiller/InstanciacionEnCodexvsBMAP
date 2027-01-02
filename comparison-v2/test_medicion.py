import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from medicion import Sesion
from tratamientos import Treatment, lista_sesiones
from sesiones import ROOT
from core_v1.run import RunWorkspace


EVIDENCE = Path(__file__).resolve().parents[1] / "comparison/evidence"
VALIDAS = (
    "T1-3-core-20261221-214014", "T1-4-core-20261221-212532",
    "T2-1-core-20261222-105621", "T2-4-core-20261222-134143",
    "T3-1-core-20261224-132325", "T3-2-core-20261224-151452",
)
OMITIDAS = ("T1-3-core-20261221-212228", "T2-1-core-20261222-104814")
BMAD = ("T1-2-bmad-20261221-211921", "T2-3-bmad-20261222-104955")
DANADAS = {"T2-4-core-20261222-105009": "S01", "T3-2-core-20261224-132433": "S02",
           "T3-2-core-20261224-151045": "S01"}


class MedicionTests(unittest.TestCase):
    def test_lista_en_trazas_del_primer_experimento(self):
        for name in (*VALIDAS, *OMITIDAS, *BMAD):
            with self.subTest(corrida=name):
                base = EVIDENCE / "descartados" if name in OMITIDAS else EVIDENCE
                [session] = lista_sesiones({"principal": base / name / "traza/principal.jsonl.gz"})
                agents = session["subagentes"]
                prompt = " ".join(line for agent in agents for line in agent["encargo"]).casefold()
                if name in VALIDAS:
                    for label in ("decomposer", "architect", "implementer", "verifier", "securityauditor"):
                        self.assertIn(label, prompt)
                elif name in OMITIDAS:
                    self.assertEqual(agents, [])
                else:
                    self.assertIn("review", prompt)
                self.assertNotIn("completo", session)

    def test_jsonl_historicos_danados_no_interrumpen_el_tratamiento(self):
        from contextlib import nullcontext
        from types import SimpleNamespace

        for name, gate in DANADAS.items():
            with self.subTest(corrida=name), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                workspace = RunWorkspace(root, name)
                fixture = EVIDENCE / "descartados" / name
                shutil.copytree(fixture, workspace.run_dir, ignore=shutil.ignore_patterns("traza"))
                (root / "entradas").mkdir()
                (root / "trazas").mkdir()
                statement = root / "task.md"
                statement.write_text("Synthetic replay", encoding="utf-8")
                conn = SimpleNamespace(request_id=1, response_evidence_refs={1: "raw:1"})
                treatment = Treatment("core", root, ROOT, statement, lambda _: nullcontext(conn), {}, workspace)
                turns = [{"text": "Confirm", "timeout": False, "duration_ms": 1, "turn_id": "t",
                          "duration_source": "app-server"}] * 2
                with patch("tratamientos.start_thread", return_value={"thread": {"id": "root"}}), \
                        patch("tratamientos.turn", side_effect=turns) as execute:
                    stream = treatment.run()
                    next(stream)
                    stream.send({"accion": "responder", "tipo": "aprobación", "sin_categoria": False, "gate": gate})
                    with self.assertRaises(StopIteration) as finish:
                        stream.send({"accion": "cerrar"})
                    self.assertFalse(finish.exception.value)
                self.assertIn(f"approve. {gate}", execute.call_args.args[2])
                self.assertIn("las publicadas para esta Gate", execute.call_args.args[2])
                self.assertTrue(any("JSONL ilegible" in message for message in treatment.observations()["anotaciones"]))

    def test_tokens_acumulados_y_duracion_del_hilo_principal(self):
        def event(method, params):
            return {"payload": {"method": method, "params": params}}

        def tokens(thread, read, cached, output):
            return event("thread/tokenUsage/updated", {
                "threadId": thread, "tokenUsage": {"total": {
                    "inputTokens": read, "cachedInputTokens": cached,
                    "outputTokens": output, "totalTokens": read + output,
                }}})

        def finish(thread, turn, duration):
            return event("turn/completed", {"threadId": thread, "turn": {
                "id": turn, "durationMs": duration,
            }})

        messages = [event("thread/started", {"thread": {"id": "root"}}),
                    tokens("root", 100, 30, 5), tokens("child", 40, 20, 10),
                    tokens("root", 120, 50, 12), finish("root", "1", 130),
                    finish("root", "2", 70), finish("child", "3", 85)]
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "trace.jsonl"
            path.write_text("\n".join(map(json.dumps, messages)), encoding="utf-8")
            session = Sesion(path)
        rows = list(session.filas("01-build"))
        self.assertEqual([sum(row[key] for row in rows) for key in
                          ("entrada", "cache", "salida", "total")], [160, 70, 22, 182])
        self.assertEqual(session.duracion_ms(), 200)
