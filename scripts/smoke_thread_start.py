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
    encoding="utf-8",
    text=True,
    bufsize=1,
)

assert process.stdin is not None
assert process.stdout is not None


def send(payload: dict) -> None:
    print("CLIENT -> SERVER")
    print(json.dumps(payload, ensure_ascii=False))

    process.stdin.write(json.dumps(payload, separators=(",", ":")) + "\n")
    process.stdin.flush()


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
        line = process.stdout.readline()

        if not line:
            raise RuntimeError("App Server terminó antes de responder.")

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

        if payload.get("id") != request_id:
            continue

        if "error" in payload:
            raise RuntimeError(payload["error"])

        return payload["result"]


# 1. initialize
initialize_result = request(
    1,
    "initialize",
    {
        "clientInfo": {
            "name": "agent_integration_framework_core_v1",
            "title": "Core-V1 Thread Smoke Test",
            "version": "0.1.0",
        }
    },
)

print()
print("INITIALIZE=PASS")


# 2. initialized
send(
    {
        "method": "initialized",
    }
)


# 3. thread/start
#
# Deliberadamente NO enviamos:
# - model
# - approvalPolicy
# - sandbox
# - reasoningEffort
#
# Queremos observar la configuración efectiva heredada
# desde .codex/config.toml.
thread_result = request(
    2,
    "thread/start",
    {
        "cwd": str(ROOT),
        "ephemeral": True,
    },
)

thread = thread_result["thread"]

print()
print("=== EFFECTIVE THREAD CONFIG ===")

print(
    "thread_id:",
    thread.get("id"),
)

print(
    "model:",
    thread_result.get("model"),
)

print(
    "approvalPolicy:",
    thread_result.get("approvalPolicy"),
)

print(
    "reasoningEffort:",
    thread_result.get("reasoningEffort"),
)

print(
    "sandbox:",
    json.dumps(
        thread_result.get("sandbox"),
        indent=2,
        ensure_ascii=False,
    ),
)

print(
    "cwd:",
    thread_result.get("cwd"),
)

print(
    "instructionSources:",
    json.dumps(
        thread_result.get("instructionSources"),
        indent=2,
        ensure_ascii=False,
    ),
)


expected_model = thread_result.get("model") == "gpt-5.6-luna"

expected_approval = thread_result.get("approvalPolicy") == "never"

expected_reasoning = thread_result.get("reasoningEffort") == "medium"

sandbox = thread_result.get("sandbox") or {}

expected_sandbox = sandbox.get("type") == "workspaceWrite" and sandbox.get("networkAccess") is False


print()
print("=== EXPECTATIONS ===")

print(
    "model gpt-5.6-luna:",
    expected_model,
)

print(
    "approval never:",
    expected_approval,
)

print(
    "reasoning medium:",
    expected_reasoning,
)

print(
    "workspaceWrite + network=false:",
    expected_sandbox,
)


success = all(
    [
        thread.get("id"),
        expected_model,
        expected_approval,
        expected_reasoning,
        expected_sandbox,
    ]
)

print()

if success:
    print("THREAD_START_SMOKE=PASS")
else:
    print("THREAD_START_SMOKE=FAIL")


process.stdin.close()
process.terminate()
process.wait(timeout=10)

raise SystemExit(0 if success else 2)
