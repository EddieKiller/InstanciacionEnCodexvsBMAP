import json
import queue
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import evidencia
from evaluacion import NEUTRAL_SHA, evaluate, prediction, product_patch, reference, totals
from iniciar_operador import Acciones
from sesiones import turn
from tratamientos import mensaje_operador


class OperacionTests(unittest.TestCase):
    def test_pedido_bmad_con_opciones_sin_signo_de_pregunta(self):
        message = "Choose the approved route\n\n1. Implement the story\n2. Split the story\n\n```python\nx = 1\n```"
        self.assertEqual(mensaje_operador(message), "Choose the approved route\n\n1. Implement the story\n2. Split the story")

    def test_tiempo_maximo_espera_cierre_y_cuenta_la_duracion(self):
        connection = Mock()
        connection.request.side_effect = [{"turn": {"id": "turn"}}, {}]
        connection.notifications = queue.Queue()
        connection.notifications.put({"method": "turn/completed", "params": {"threadId": "root", "turn": {
            "id": "turn", "status": "interrupted", "durationMs": 1250,
        }}})
        with patch("sesiones.time.monotonic", side_effect=[0, 1, 1, 1]):
            result = turn(connection, "root", "neutral", timeout=1)
        self.assertTrue(result["timeout"])
        self.assertEqual((result["duration_ms"], result["duration_source"]), (1250, "app-server"))
        self.assertEqual(connection.request.call_args.args,
                         ("turn/interrupt", {"threadId": "root", "turnId": "turn"}))
        self.assertTrue(connection.notifications.empty())

    def test_tiempo_maximo_sin_duracion_nativa(self):
        connection = Mock()
        connection.request.side_effect = [{"turn": {"id": "t"}}, {}]
        connection.notifications = queue.Queue()
        connection.notifications.put({"method": "turn/completed", "params": {
            "threadId": "root", "turn": {"id": "t", "status": "interrupted"},
        }})
        with patch("sesiones.time.monotonic", side_effect=[0, 1, 1, 1.1, 1.4]):
            result = turn(connection, "root", "neutral", timeout=1)
        self.assertEqual((result["duration_ms"], result["duration_source"]), (1400, "controlador"))

    def test_parche_vacio_se_conserva_y_el_neutro_se_aplica(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            patch_file = folder / "product.patch"
            patch_file.write_bytes(b"")
            report = {"patch_successfully_applied": True, "featurebench_eval_completed": True}
            with patch("evaluacion.featurebench", return_value=report) as harness:
                outcome = evaluate(folder / "eval", patch_file, "synthetic", {"f2p": ["one"], "p2p": []})
            submitted = harness.call_args.args[-1]
            subprocess.run(["git", "apply", "--check", "-"], input=submitted, cwd=folder, check=True)
            self.assertEqual(patch_file.read_bytes(), b"")
            self.assertEqual(outcome["parche_neutro_sha256"], NEUTRAL_SHA)
            self.assertTrue(outcome["sin_cambios"])
            self.assertEqual(prediction(b"product patch"), (b"product patch", {"sin_cambios": False}))

    def test_importacion_fallida_no_reduce_el_denominador(self):
        with tempfile.TemporaryDirectory() as temp:
            module = Path(temp) / "test_synthetic_missing.py"
            module.write_text("raise ImportError('synthetic collection error')\n", encoding="utf-8")
            imported = subprocess.run([sys.executable, "-B", str(module)], capture_output=True)
            self.assertNotEqual(imported.returncode, 0)
            self.assertIn(b"ImportError", imported.stderr)
        approved = reference({"resolved": True, "featurebench_eval_completed": True, "tests_status": {
            "FAIL_TO_PASS": {"success": ["available", "missing"]},
            "PASS_TO_PASS": {"success": ["regression"]},
        }})
        observed = totals({"tests_status": {"FAIL_TO_PASS": {"success": ["available", "extra"]}}}, approved)
        self.assertEqual(observed, dict(f2p=1, f2p_total=2, p2p=0, p2p_total=1, resuelto=False))

    def test_cerrar_avanza_entre_sesiones_y_rechaza_una_gate(self):
        def simulated():
            action = yield {"mensaje": "Approval needed", "gate_pendiente": "S01"}
            if action["accion"] == "cerrar":
                action = yield {"mensaje": "Approval needed", "gate_pendiente": "S01"}
            self.assertEqual(action["tipo"], "aprobación")
            yield {"mensaje": "First session done"}
            yield {"mensaje": "Second session done"}
            return False

        controller = Acciones(lambda: None, simulated())
        self.assertEqual(controller("comprobar", {})[1]["estado"], "listo")
        self.assertEqual(controller("iniciar", {})[1]["gate_pendiente"], "S01")
        self.assertEqual(controller("cerrar", {})[1]["gate_pendiente"], "S01")
        self.assertEqual(controller("responder", {"tipo": "aprobación", "sin_categoria": False})[1]["mensaje"],
                         "First session done")
        self.assertEqual(controller("cerrar", {})[1]["mensaje"], "Second session done")
        self.assertEqual(controller("cerrar", {})[1]["estado"], "cerrado")

    def test_publicacion_de_dos_intentos_y_una_falla(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            controller, remote, raw = (root / name for name in ("control", "remote.git", "raw"))
            subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
            subprocess.run(["git", "init", "-q", "-b", "main", str(controller)], check=True)
            (controller / "comparison").mkdir()
            shutil.copyfile(evidencia.ROOT / "comparison/publicar_trazas.py", controller / "comparison/publicar_trazas.py")
            evidencia.git(controller, "config", "user.name", "Evidence Test")
            evidencia.git(controller, "config", "user.email", "example@invalid")
            evidencia.git(controller, "add", ".")
            evidencia.git(controller, "commit", "-m", "Fixture")
            evidencia.git(controller, "remote", "add", "origin", str(remote))
            evidencia.git(controller, "push", "origin", "main")
            original_main = evidencia.git(remote, "rev-parse", "refs/heads/main")
            raw.mkdir()
            forbidden = root / "prohibidos.txt"
            forbidden.write_text("privado_sintetico\n", encoding="utf-8")
            manifest = {"corrida": "v2-piloto-1-core", "tarea": "piloto", "estado": "proceso completo"}
            for number in (1, 2):
                attempt = raw / f"intento-{number}"
                (attempt / "trazas").mkdir(parents=True)
                for name in evidencia.REQUIRED - {"trazas", "tokens.csv"}:
                    target = attempt / name
                    if name in {"entradas", "documentos"}:
                        target.mkdir()
                    else:
                        target.write_text("{}\n", encoding="utf-8")
                row = {"payload": {"method": "thread/tokenUsage/updated", "params": {
                    "threadId": "root", "tokenUsage": {"total": {
                        "inputTokens": 5, "cachedInputTokens": 1, "outputTokens": 2, "totalTokens": 7,
                    }},
                }}}
                (attempt / "trazas/01-orquestador.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")
                (attempt / "tokens.csv").write_text("sesion,hilo,entrada,cache,salida,total\n01-orquestador,root,5,1,2,7\n",
                                                     encoding="utf-8")
            failure = raw / "falla-1"
            failure.mkdir()
            (failure / "motivo.json").write_text('{"motivo":"falla sintética"}\n', encoding="utf-8")
            with patch("evidencia.ROOT", controller):
                evidencia.publish(raw, manifest, forbidden, {}, [])
            self.assertEqual(evidencia.git(remote, "rev-parse", "refs/heads/main"), original_main)
            files = evidencia.git(remote, "ls-tree", "-r", "--name-only", "refs/heads/evidencia-v2-piloto")
            for name in ("intento-1/trazas/01-orquestador.jsonl.gz", "intento-2/trazas/01-orquestador.jsonl.gz",
                         "falla-1/motivo.json", "corrida.json"):
                self.assertIn("comparison-v2/evidence/piloto/v2-piloto-1-core/" + name, files)
