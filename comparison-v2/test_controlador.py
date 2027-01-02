import json
import queue
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from contextlib import nullcontext
from unittest.mock import Mock, patch

import evidencia
from evaluacion import NEUTRAL_SHA, evaluate, is_product, prediction, reference, totals
from iniciar_operador import Acciones, check_github, execute, qualify_attempt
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

    def test_cerrar_avanza_entre_sesiones_y_entrega_lista_para_calificar(self):
        def simulated():
            action = yield {"mensaje": "Approval needed for S01"}
            self.assertEqual(action["accion"], "cerrar")
            yield {"mensaje": "Second session done"}
            return True

        listing = {"sesiones": ["one", "two"]}
        controller = Acciones(lambda: None, simulated(), lambda: listing)
        self.assertEqual(controller("comprobar", {})[1]["estado"], "listo")
        self.assertEqual(controller("iniciar", {})[1]["mensaje"], "Approval needed for S01")
        self.assertEqual(controller("cerrar", {})[1]["mensaje"], "Second session done")
        done, state = controller("cerrar", {})
        self.assertTrue(done)
        self.assertEqual(state, {"estado": "pendiente_calificacion", "tiempo_maximo": True, "lista": listing})
        self.assertFalse(controller("cerrar", {})[0])
        self.assertTrue(controller("calificar", {"completo": False, "motivo": "No hubo revisor."})[0])
        self.assertEqual(controller.grade.decision, {"completo": False, "motivo": "No hubo revisor."})

    def test_responder_transmite_el_nombre_opcional_de_la_gate(self):
        request = {"tipo": "aprobación", "sin_categoria": False, "gate": "S07S08"}
        def simulated():
            self.assertEqual((yield {}), {"accion": "responder", **request})
            return False
        controller = Acciones(lambda: None, simulated(), dict)
        controller("comprobar", {})
        controller("iniciar", {})
        self.assertTrue(controller("responder", request)[0])

    def test_calificacion_en_sesion_nueva_conserva_el_intento(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            (folder / "trazas").mkdir()
            evidencia.write_json(folder / "entorno.json", {})
            evidencia.write_json(folder / "intento-cerrado.json", {})
            lista = {"sesiones": ["01-analisis"]}
            process = {"completo": None, "motivo": None, "lista": lista, "tiempo_maximo": False}
            item = {"process": process, "folder": folder}

            def grade(run, operator_folder, handler, preparacion, *, lista):
                self.assertEqual(lista, process["lista"])
                self.assertEqual(operator_folder.name, "operador-calificacion-1")
                self.assertTrue(handler("calificar", {"completo": True, "motivo": "Proceso hecho."})[0])
                return {"sesion": "nueva"}

            with patch("iniciar_operador.operador", side_effect=grade) as opener:
                self.assertTrue(qualify_attempt("synthetic", item))
                self.assertTrue(qualify_attempt("synthetic", item))
            opener.assert_called_once()
            published = evidencia.read_json(folder / "proceso.json")
            self.assertEqual((published["lista"], published["sesion_calificadora"]), (lista, "nueva"))

    def test_testing_de_sympy_es_producto_y_gh_requiere_sesion(self):
        self.assertTrue(is_product("sympy/testing/pytest.py"))
        self.assertFalse(is_product("sympy/testing/tests/test_fixture.py"))
        with patch("iniciar_operador.shutil.which", return_value="gh"), \
                patch("iniciar_operador.subprocess.run", return_value=Mock(returncode=1)) as auth:
            with self.assertRaisesRegex(RuntimeError, "sesión de gh"):
                check_github()
        self.assertEqual(auth.call_args.args[0], ["gh", "auth", "status", "--hostname", "github.com"])

    def test_no_repite_el_tratamiento_si_la_calificacion_sigue_pendiente(self):
        with tempfile.TemporaryDirectory() as temp:
            raw = Path(temp) / "synthetic" / "intento-1"
            raw.mkdir(parents=True)
            evidencia.write_json(raw / "intento-cerrado.json", {"statement": str(raw / "task.md")})
            evidencia.write_json(raw / "proceso.json", {"completo": None, "lista": {}, "motivo": None})
            with patch("iniciar_operador.HOME", Path(temp)), \
                    patch("iniciar_operador.qualify_attempt", return_value=False) as qualify, \
                    patch("iniciar_operador.attempt") as treatment, patch("iniciar_operador.evaluate") as evaluate_mock:
                self.assertFalse(execute({"corrida": "synthetic"}, {}, None))
            qualify.assert_called_once()
            treatment.assert_not_called()
            evaluate_mock.assert_not_called()

    def test_tiempo_maximo_calificado_incompleto_no_abre_otro_intento(self):
        with tempfile.TemporaryDirectory() as temp:
            raw = Path(temp) / "synthetic" / "intento-1"
            raw.mkdir(parents=True)
            evidencia.write_json(raw / "intento-cerrado.json", {
                "statement": str(raw / "task.md"), "commit": "abc", "duration": {"activo_ms": 1000},
                "tokens": 12, "tokens_operador": 3,
            })
            evidencia.write_json(raw / "proceso.json", {"completo": None, "tiempo_maximo": True, "lista": {}})
            case = {"corrida": "synthetic", "tarea": "piloto", "instance_id": "demo", "tratamiento": "core"}
            def qualify(_run, record):
                record["process"]["completo"] = False
                return True
            counts = dict(f2p=0, f2p_total=1, p2p=1, p2p_total=1)
            with patch("iniciar_operador.HOME", Path(temp)), \
                    patch("iniciar_operador.no_suspension", return_value=nullcontext()), \
                    patch("iniciar_operador.qualify_attempt", side_effect=qualify), \
                    patch("iniciar_operador.attempt") as treatment, \
                    patch("iniciar_operador.evaluate", return_value=counts) as eval_mock, \
                    patch("iniciar_operador.publish"):
                self.assertTrue(execute(case, {}, None))
            treatment.assert_not_called()
            eval_mock.assert_called_once()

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
