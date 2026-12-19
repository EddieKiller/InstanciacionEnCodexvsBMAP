from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

print("REPOSITORY ROOT:")
print(ROOT)
print()

process = subprocess.Popen(
    [
        "codex.cmd",
        "app-server",
        "--listen",
        "stdio://",
        "--strict-config",
    ],
    cwd=ROOT,
    stdin=subprocess.PIPE,
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
    text=True,
    encoding="utf-8",
    bufsize=1,
)

assert process.stdin is not None
assert process.stdout is not None


def send(payload: dict) -> None:
    line = json.dumps(payload, separators=(",", ":"))
    print("CLIENT -> SERVER")
    print(line)

    process.stdin.write(line + "\n")
    process.stdin.flush()


send(
    {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "clientInfo": {
                "name": "agent_integration_framework_core_v1",
                "title": "Core-V1 Smoke Test",
                "version": "0.1.0",
            }
        },
    }
)


while True:
    line = process.stdout.readline()

    if not line:
        raise RuntimeError("App Server terminó antes de responder.")

    line = line.strip()

    if not line:
        continue

    payload = json.loads(line)

    print("SERVER -> CLIENT")
    print(json.dumps(payload, indent=2, ensure_ascii=False))

    if payload.get("id") == 1:
        if "error" in payload:
            raise RuntimeError(payload["error"])

        break


send(
    {
        "jsonrpc": "2.0",
        "method": "initialized",
    }
)

print()
print("INITIALIZE_SMOKE=PASS")

process.stdin.close()
process.terminate()
process.wait(timeout=10)
