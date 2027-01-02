import json
import tempfile
import unittest
from pathlib import Path

from medicion import Sesion, proceso_core, records


EVIDENCE = Path(__file__).resolve().parents[1] / "comparison/evidence"
VALIDAS = (
    "T1-3-core-20261221-214014", "T1-4-core-20261221-212532",
    "T2-1-core-20261222-105621", "T2-4-core-20261222-134143",
    "T3-1-core-20261224-132325", "T3-2-core-20261224-151452",
)
OMITIDAS = ("T1-3-core-20261221-212228", "T2-1-core-20261222-104814")


class MedicionTests(unittest.TestCase):
    def test_proceso_en_trazas_del_primer_experimento(self):
        for runs, complete, base in [(VALIDAS, True, EVIDENCE),
                                     (OMITIDAS, False, EVIDENCE / "descartados")]:
            for name in runs:
                with self.subTest(corrida=name):
                    run = base / name
                    session = Sesion(run / "traza/principal.jsonl.gz")
                    process = proceso_core(session, records(run / "framework-events.jsonl"))
                    self.assertEqual(process["completo"], complete)
                    if complete:
                        self.assertEqual(len({ids[0] for ids in process["agentes"].values()}), 5)
                    else:
                        self.assertFalse(any(process["agentes"].values()))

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
