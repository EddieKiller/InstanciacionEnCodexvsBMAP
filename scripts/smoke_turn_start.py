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
    print("CLIENT -> SERVER")
    print(json.dumps(payload, ensure_ascii=False))

    process.stdin.write(json.dumps(payload, separators=(",", ":")) + "\n")
    process.stdin.flush()


def read_message() -> dict:
    while True:
        line = process.stdout.readline()

        if not line:
            raise RuntimeError("App Server terminó antes de completar la prueba.")

        line = line.strip()

        if not line:
            continue

        payload = json.loads(line)

        print("SERVER -> CLIENT")
        print(
            json.dumps(
                payload,
                indent=2,
                ensure_ascii=False,
            )
        )

        return payload


def request(
    request_id: int,
    method: str,
    params: dict,
) -> dict:
    send(
        {
            "id": request_id,
            "method": method,
            "params": params,
        }
    )

    while True:
        payload = read_message()

        if payload.get("id") != request_id:
            continue

        if "error" in payload:
            raise RuntimeError(payload["error"])

        return payload["result"]


# --------------------------------------------------
# 1. initialize
# --------------------------------------------------

request(
    1,
    "initialize",
    {
        "clientInfo": {
            "name": "agent_integration_framework_core_v1",
            "title": "Core-V1 Turn Smoke Test",
            "version": "0.1.0",
        }
    },
)

print()
print("INITIALIZE=PASS")


# --------------------------------------------------
# 2. initialized
# --------------------------------------------------

send(
    {
        "method": "initialized",
    }
)


# --------------------------------------------------
# 3. thread/start
# --------------------------------------------------

thread_result = request(
    2,
    "thread/start",
    {
        "cwd": str(ROOT),
        "ephemeral": True,
    },
)

thread_id = thread_result["thread"]["id"]

print()
print("THREAD_START=PASS")
print("thread_id:", thread_id)


# --------------------------------------------------
# 4. turn/start
# --------------------------------------------------

turn_result = request(
    3,
    "turn/start",
    {
        "threadId": thread_id,
        "input": [
            {
                "type": "text",
                "text": ("This is a protocol smoke test. " "Do not use tools, do not edit files, " "and do not execute commands. " "Reply exactly with: CORE_V1_TURN_OK"),
            }
        ],
    },
)

turn_id = turn_result["turn"]["id"]

print()
print("TURN_START=PASS")
print("turn_id:", turn_id)


# --------------------------------------------------
# 5. wait for turn/completed
# --------------------------------------------------

completed = None

while True:
    payload = read_message()

    if payload.get("method") != "turn/completed":
        continue

    params = payload.get("params") or {}

    if params.get("threadId") != thread_id:
        continue

    completed = params
    break


turn = completed["turn"]
status = turn["status"]

print()
print("=== TURN RESULT ===")
print("thread_id:", thread_id)
print("turn_id:", turn.get("id"))
print("status:", status)

success = status == "completed"

print()

if success:
    print("TURN_START_SMOKE=PASS")
else:
    print("TURN_START_SMOKE=FAIL")


# --------------------------------------------------
# 6. shutdown
# --------------------------------------------------

process.stdin.close()

try:
    process.wait(timeout=10)
except subprocess.TimeoutExpired:
    process.terminate()
    process.wait(timeout=10)

raise SystemExit(0 if success else 2)
