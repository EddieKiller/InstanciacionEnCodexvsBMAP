"""Place treatment commands in a Linux worker with no external network."""

import shutil
import os
import socketserver
import subprocess
import threading
from contextlib import contextmanager
from uuid import uuid4

from sesiones import FallaTecnica


REMOTE_PORT = 31892
BRIDGE = '''
import shutil, socket, sys, threading
with socket.create_connection(("127.0.0.1", 31892), timeout=5) as connection:
    connection.settimeout(None)
    def upload():
        with connection.makefile("wb", buffering=0) as outbound:
            shutil.copyfileobj(sys.stdin.buffer.raw, outbound)
        connection.shutdown(socket.SHUT_WR)
    sender = threading.Thread(target=upload, daemon=True)
    sender.start()
    with connection.makefile("rb", buffering=0) as inbound:
        while chunk := inbound.read(65536):
            sys.stdout.buffer.write(chunk)
            sys.stdout.buffer.flush()
'''


class Relay(socketserver.BaseRequestHandler):
    def handle(self):
        with subprocess.Popen(["docker", "exec", "-i", self.server.worker, "/usr/local/bin/python3.12",
                               "-c", BRIDGE], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, bufsize=0) as process:
            def upload():
                try:
                    with self.request.makefile("rb", buffering=0) as reader:
                        shutil.copyfileobj(reader, process.stdin)
                except (OSError, ValueError):
                    pass
                finally:
                    process.stdin.close()

            sender = threading.Thread(target=upload, daemon=True)
            sender.start()
            try:
                while chunk := process.stdout.read(65536):
                    self.request.sendall(chunk)
            except OSError:
                pass
            finally:
                if process.poll() is None:
                    process.terminate()


class BridgeServer(socketserver.ThreadingTCPServer):
    daemon_threads = True


class Worker:
    def __init__(self, name, url):
        self.name = name
        self.url = url

    def command(self, *argv):
        result = subprocess.run(["docker", "exec", self.name, *argv], capture_output=True,
                                check=False, timeout=120)
        if result.returncode:
            raise FallaTecnica(f"Falló un comando de preflight o preparación Linux ({result.returncode})")
        return result.stdout


def mount(source, target, *, read_only=False):
    return ["--mount", f"type=bind,source={source.resolve()},target={target}"
            + (",readonly" if read_only else "")]


@contextmanager
def worker(image, checkout, *, reference=None, publication=None):
    name = "experimento-v2-" + uuid4().hex
    # Docker's default seccomp profile blocks the unprivileged user namespace used by bwrap.
    args = ["docker", "run", "--detach", "--pull", "never", "--network", "none", "--name", name,
            "--security-opt", "seccomp=unconfined", "--security-opt", "no-new-privileges", "--cap-drop", "ALL",
            "--workdir", "/testbed", *mount(checkout, "/testbed")]
    if reference is not None:
        args.extend(mount(reference, "/framework-reference", read_only=True))
    if publication is not None:
        source, target = publication
        args.extend(mount(source, target))
    args.extend(["--entrypoint", "/usr/local/bin/codex", image, "exec-server", "--listen",
                 f"ws://127.0.0.1:{REMOTE_PORT}", "--concurrent-requests", "16"])
    subprocess.run(args, check=True, capture_output=True, timeout=120)
    try:
        with BridgeServer(("127.0.0.1", 0), Relay) as server:
            server.worker = name
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                yield Worker(name, f"ws://127.0.0.1:{server.server_address[1]}")
            finally:
                server.shutdown()
                thread.join()
    finally:
        subprocess.run(["docker", "rm", "-f", name], check=True, capture_output=True, timeout=60)


def runtime_checks(machine):
    if machine.command("/usr/local/bin/codex", "--version").strip() != b"codex-cli 0.166.0":
        raise FallaTecnica("Versión de Codex Linux incorrecta")
    if machine.command("ls", "/sys/class/net").split() != [b"lo"]:
        raise FallaTecnica("El ejecutor de tratamiento tiene una interfaz de red externa")
    if machine.command("/usr/local/bin/python3.12", "-c",
                       "import os; print(int(os.path.exists('/var/run/docker.sock') or "
                       "os.path.exists(os.path.expanduser('~/.codex/auth.json'))))").strip() != b"0":
        raise FallaTecnica("El ejecutor puede ver el socket Docker o un archivo de autenticación")


@contextmanager
def no_suspension():
    if os.name != "nt":
        raise FallaTecnica("La comprobación de suspensión requiere el controlador Windows")
    import ctypes

    kernel = ctypes.windll.kernel32
    kernel.GetTickCount64.restype = ctypes.c_uint64
    system_required = 0x80000001
    if not kernel.SetThreadExecutionState(ctypes.c_uint(system_required)):
        raise FallaTecnica("Windows rechazó mantener el equipo despierto")

    def difference():
        active = ctypes.c_uint64()
        if not kernel.QueryUnbiasedInterruptTime(ctypes.byref(active)):
            raise FallaTecnica("No se pudo medir suspensión de Windows")
        return kernel.GetTickCount64() - active.value / 10_000

    initial = difference()

    def check():
        if abs(difference() - initial) > 1000:
            raise FallaTecnica("Windows registró una suspensión durante el intento")

    try:
        yield check
    finally:
        kernel.SetThreadExecutionState(ctypes.c_uint(0x80000000))
