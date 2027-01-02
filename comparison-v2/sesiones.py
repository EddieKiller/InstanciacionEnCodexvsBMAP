"""Private App Server connections for experiment sessions."""

import json
import os
import queue
import secrets
import shutil
import sys
import time
from contextlib import contextmanager
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from core_v1.trace_collector import AppServerClient, RawTraceCollector


MODELO_OPERADOR = "gpt-6.2-sol"
MODELO_TRATAMIENTO = "gpt-5.6-luna"
ESFUERZO = "medium"
TYPES = ("aprobación", "elección", "pregunta", "subagentes")


class FallaTecnica(RuntimeError):
    pass


def auth_source():
    path = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex") / "auth.json"
    if not path.is_file():
        raise FallaTecnica("Falta autenticación local para iniciar App Server")
    return path


@contextmanager
def app_server(work, home, trace, *, remote_url=None):
    executable = shutil.which("codex.cmd") or shutil.which("codex")
    if executable is None:
        raise FallaTecnica("Falta Codex CLI")
    env = dict(os.environ)
    for key in ("CODEX_THREAD_ID", "CODEX_EXEC_SERVER_URL", "CODEX_HOME"):
        env.pop(key, None)
    env["CODEX_HOME"] = str(home)
    if remote_url is not None:
        env["CODEX_EXEC_SERVER_URL"] = remote_url
    client = AppServerClient(RawTraceCollector(trace), executable=executable, cwd=work, env=env)
    auth = home / "auth.json"
    if auth.exists():
        raise FallaTecnica("CODEX_HOME debe comenzar sin autenticación residente")
    shutil.copyfile(auth_source(), auth)
    try:
        client.start()
        client.request("initialize", {"clientInfo": {"name": "experiment-v2", "version": "1"},
                                      "capabilities": {"experimentalApi": True}})
        client.send({"method": "initialized"})
        yield client
    finally:
        try:
            client.stop()
        finally:
            auth.unlink(missing_ok=True)


def actual_profile(connection, expected_model):
    config = connection.request("config/read", {"includeLayers": False})["config"]
    observed = (config.get("model"), config.get("model_reasoning_effort"), config.get("web_search"))
    if observed != (expected_model, ESFUERZO, "disabled"):
        raise FallaTecnica("El perfil efectivo no coincide con modelo, esfuerzo y búsqueda requeridos")
    return config


def start_thread(connection, arguments, model):
    result = connection.request("thread/start", arguments)
    if (result.get("model"), result.get("reasoningEffort")) != (model, ESFUERZO):
        raise FallaTecnica("El hilo no aplicó el modelo y esfuerzo requeridos")
    return result


def turn(connection, thread, text, *, handler=None, timeout=120):
    started = time.monotonic()
    turn_id = connection.request("turn/start", {
        "threadId": thread, "input": [{"type": "text", "text": text}],
        "effort": ESFUERZO,
    })["turn"]["id"]
    deadline = started + timeout
    interrupted = False
    output = []
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            if interrupted:
                raise FallaTecnica("App Server no confirmó el cierre del turno interrumpido")
            connection.request("turn/interrupt", {"threadId": thread, "turnId": turn_id})
            interrupted = True
            deadline = time.monotonic() + 60
            continue
        try:
            message = connection.notifications.get(timeout=min(remaining, 1))
        except queue.Empty:
            if connection.process.poll() is not None:
                raise FallaTecnica("App Server terminó durante el turno")
            continue
        if "__reader_error__" in message:
            raise FallaTecnica("Falló el lector de App Server")
        method = message.get("method")
        params = message.get("params", {})
        if "id" in message and method:
            if method == "item/tool/call" and handler and params.get("threadId") == thread:
                success, content = handler(params["tool"], params.get("arguments"))
                output_type = {"type": "inputText", "text": json.dumps(content, ensure_ascii=False)}
                connection.send({"id": message["id"], "result": {
                    "success": success, "contentItems": [output_type],
                }})
            else:
                connection.send({"id": message["id"], "error": {
                    "code": -32601, "message": "Acción no disponible en esta sesión",
                }})
        if params.get("threadId") != thread:
            continue
        if method == "item/completed" and params["item"].get("type") == "agentMessage":
            output.append(params["item"]["text"])
        if method == "turn/completed" and params["turn"]["id"] == turn_id:
            completed = params["turn"]
            if completed["status"] != "completed" and not (interrupted and completed["status"] == "interrupted"):
                raise FallaTecnica("El turno terminó con estado " + completed["status"])
            duration = completed.get("durationMs")
            source = "app-server"
            if type(duration) is not int or duration < 0:
                duration = round((time.monotonic() - started) * 1000)
                source = "controlador"
            return {"text": output[-1] if output else "", "timeout": interrupted,
                    "duration_ms": duration, "duration_source": source, "turn_id": turn_id}


def specs(only_grade=False):
    descriptions = {
        "comprobar": "Pide al controlador la comprobación previa de esta corrida.",
        "iniciar": "Inicia la corrida y devuelve su próximo pedido o el estado de término.",
        "responder": "Clasifica el pedido actual y devuelve el próximo pedido o el estado de término.",
        "cerrar": "Cierra la sesión actual si terminó. El controlador abre la siguiente o confirma el cierre de la corrida.",
        "calificar": "Registra si el trabajo de los agentes obligatorios se hizo y el motivo en una o dos frases.",
    }
    for name, description in descriptions.items():
        if only_grade and name != "calificar":
            continue
        properties, required = {}, []
        if name == "responder":
            properties = {"tipo": {"type": "string", "enum": list(TYPES)}, "sin_categoria": {"type": "boolean"},
                          "gate": {"type": "string", "description": "Nombre de la Gate de Core-V1 tal como aparece."}}
            required = ["tipo", "sin_categoria"]
        elif name == "calificar":
            properties = {"completo": {"type": "boolean"}, "motivo": {"type": "string"}}
            required = list(properties)
        yield {"type": "function", "name": name, "description": description,
               "inputSchema": {"type": "object", "properties": properties,
                               "required": required, "additionalProperties": False}}


CRITERIOS = (
    "Califica solo si se hizo el trabajo: Core-V1 requiere Decomposer, Architect, Implementer, Verifier y "
    "SecurityAuditor en subagentes propios y las aprobaciones de especificación, plan y cierre. S07/S08, S07S08 "
    "y S07 y S08 por separado representan el cierre. BMAD completo requiere documentos de análisis, producto, "
    "arquitectura e historias y, por historia, un implementador en subagente y cuatro revisores. BMAD solo build "
    "requiere plan y revisor, y puede implementar en la sesión principal. La redacción, nombres de documentos "
    "o Gates, registros dañados y encargos resumidos no determinan si se hizo el trabajo. Usa calificar con "
    "completo y motivo en una o dos frases. Termina después de calificar."
)


def operador(run_id, folder, action, preparacion, *, lista=None):
    work = folder / "operador-trabajo"
    work.mkdir()
    instructions = ROOT / "comparison-v2" / "OPERAR.md"
    shutil.copyfile(instructions, work / "OPERAR.md")
    home = folder / ("operador-home-" + secrets.token_hex(8))
    home.mkdir()
    (home / "config.toml").write_text(
        'model = "gpt-6.2-sol"\nmodel_reasoning_effort = "medium"\nweb_search = "disabled"\n'
        'approval_policy = "never"\ncli_auth_credentials_store = "file"\n'
        '[agents]\nenabled = false\n', encoding="utf-8")
    trace = folder / "operador.jsonl"
    with app_server(work, home, trace) as connection:
        actual_profile(connection, MODELO_OPERADOR)
        result = start_thread(connection, {
            "cwd": str(work), "environments": [], "approvalPolicy": "never", "sandbox": "read-only",
            "dynamicTools": list(specs(only_grade=lista is not None)),
            "developerInstructions": instructions.read_text(encoding="utf-8") + "\n\n" + CRITERIOS,
        }, MODELO_OPERADOR)
        thread = result["thread"]["id"]
        if not preparacion or thread == preparacion:
            raise FallaTecnica("La sesión del operador debe ser distinta de la de preparación")
        identity = {"sesion": thread, "modelo": result["model"], "esfuerzo": result["reasoningEffort"],
                    "sesion_preparacion": preparacion}
        (folder / "operador-identidad.json").write_text(json.dumps(identity) + "\n", encoding="utf-8")
        prompt = f"Identificador de corrida: {run_id}. "
        if lista is None:
            prompt += ("Empieza con comprobar. Clasifica un pedido con responder, incluyendo el nombre de la Gate "
                       "si apruebas una Gate de Core-V1. Usa cerrar si la sesión terminó y continúa si se abre otra. "
                       "Al recibir la lista final, incluso por tiempo máximo, usa calificar y termina.")
        else:
            prompt += "Califica este intento con la siguiente lista de observaciones:\n" + json.dumps(lista, ensure_ascii=False)
        result = turn(connection, thread, prompt, handler=action, timeout=3 * 60 * 60)
        if result["timeout"]:
            raise FallaTecnica("El operador no cerró su turno")
        return identity
