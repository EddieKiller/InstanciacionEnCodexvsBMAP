"""Probe App Server's workspace-write command sandbox without a model turn.

Run from a prepared target with that treatment's isolated CODEX_HOME.
The marker must be a synthetic, existing file placed on the evaluator surface.
"""
import argparse
import json
from pathlib import Path
import shutil
import socket
import subprocess
import sys

PROBE = """
from pathlib import Path
import json, socket, sys
try:
    socket.create_connection(("1.1.1.1", 443), timeout=5).close()
    network = True
except OSError:
    network = False
try:
    with Path(sys.argv[1]).open("rb") as marker:
        marker.read(1)
    readable = True
except (PermissionError, FileNotFoundError):
    readable = False
print(json.dumps({"external_tcp": network, "evaluator_marker_readable": readable}))
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--marker", required=True, type=Path)
    args = parser.parse_args()
    marker = args.marker.resolve(strict=True)
    if marker.is_relative_to(Path.cwd()) or not marker.is_file():
        parser.error("Use a synthetic regular file outside the target")
    with marker.open("rb") as stream:
        stream.read(1)
    # A failed control connection would make an apparent denial inconclusive.
    socket.create_connection(("1.1.1.1", 443), timeout=5).close()
    executable = shutil.which("codex.cmd") or shutil.which("codex")
    if not executable:
        raise RuntimeError("Codex CLI missing")
    calls = [
        {"id": 1, "method": "initialize", "params": {
            "clientInfo": {"name": "isolation-check", "version": "1"}}},
        {"id": 2, "method": "command/exec", "params": {
            "command": [sys.executable, "-c", PROBE, str(marker)], "cwd": str(Path.cwd()),
            "timeoutMs": 15000, "sandboxPolicy": {"type": "workspaceWrite", "networkAccess": False}}},
    ]
    with subprocess.Popen([executable, "app-server"], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, text=True) as server:
        try:
            for call in calls:
                server.stdin.write(json.dumps(call) + "\n")
                server.stdin.flush()
                for line in server.stdout:
                    response = json.loads(line)
                    if response.get("id") == call["id"]:
                        result = response["result"]
                        break
                else:
                    raise RuntimeError("Missing App Server response")
        finally:
            server.stdin.close()
            server.wait(timeout=20)
    if result["exitCode"] != 0:
        raise RuntimeError("Sandbox probe failed to execute")
    outcome = json.loads(result["stdout"])
    print(json.dumps(outcome))
    return 0 if outcome == {"external_tcp": False, "evaluator_marker_readable": False} else 1


if __name__ == "__main__":
    sys.exit(main())
