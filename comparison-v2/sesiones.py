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


def specs():
    descriptions = {
        "comprobar": "Pide al controlador la comprobación previa de esta corrida.",
        "iniciar": "Inicia la corrida y devuelve su próximo pedido o el estado de término.",
        "responder": "Clasifica el pedido actual y devuelve el próximo pedido o el estado de término.",
        "cerrar": "Cierra la sesión actual si terminó. El controlador abre la siguiente o confirma el cierre de la corrida.",
    }
    for name, description in descriptions.items():
        properties = {"tipo": {"type": "string", "enum": list(TYPES)},
                      "sin_categoria": {"type": "boolean"}} if name == "responder" else {}
        yield {"type": "function", "name": name, "description": description,
               "inputSchema": {"type": "object", "properties": properties,
                               "required": list(properties), "additionalProperties": False}}


def operador(run_id, folder, action, preparacion):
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
            "dynamicTools": list(specs()), "developerInstructions": instructions.read_text(encoding="utf-8"),
        }, MODELO_OPERADOR)
        thread = result["thread"]["id"]
        if not preparacion or thread == preparacion:
            raise FallaTecnica("La sesión del operador debe ser distinta de la de preparación")
        identity = {"sesion": thread, "modelo": result["model"], "esfuerzo": result["reasoningEffort"],
                    "sesion_preparacion": preparacion}
        (folder / "operador-identidad.json").write_text(json.dumps(identity) + "\n", encoding="utf-8")
        result = turn(connection, thread,
                      f"Identificador de corrida: {run_id}. Empieza con comprobar. Tras cada mensaje del "
                      "tratamiento, clasifica el pedido con responder o usa cerrar si terminó. Si cerrar "
                      "devuelve otro mensaje tienes una sesión siguiente. Continúa hasta estado cerrado.",
                      handler=action, timeout=3 * 60 * 60)
        if result["timeout"]:
            raise FallaTecnica("El operador no cerró su turno")
        return identity
