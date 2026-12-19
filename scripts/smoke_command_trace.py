from __future__ import annotations

import json
import subprocess
import threading
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

RUN_DIR = ROOT / ".framework" / "runs" / "SMOKE-COMMAND"
RAW_PATH = RUN_DIR / "raw-appserver-events.jsonl"
STDERR_PATH = RUN_DIR / "app-server.stderr.log"

RUN_DIR.mkdir(parents=True, exist_ok=True)

RAW_PATH.unlink(missing_ok=True)
STDERR_PATH.unlink(missing_ok=True)


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


counter = 0


def safe_payload(payload: dict) -> dict:
    """
    Preserve runtime evidence but do not persist reasoning bodies.
    """
    method = payload.get("method")

    if isinstance(method, str) and "reasoning" in method.lower():
        params = payload.get("params") or {}

        return {
            "method": method,
            "params": {
                "threadId": params.get("threadId"),
                "turnId": params.get("turnId"),
                "redacted": True,
            },
        }

    params = payload.get("params")

    if isinstance(params, dict) and isinstance(params.get("item"), dict) and params["item"].get("type") == "reasoning":
        return {
            "method": method,
            "params": {
                "threadId": params.get("threadId"),
                "turnId": params.get("turnId"),
                "item": {
                    "id": params["item"].get("id"),
                    "type": "reasoning",
                    "redacted": True,
                },
            },
        }

    return payload


def capture(direction: str, payload: dict) -> None:
    global counter

    counter += 1

    row = {
        "captured_at": now(),
        "direction": direction,
        "evidence_ref": f"raw:{counter}",
        "payload": safe_payload(payload),
    }

    with RAW_PATH.open(
        "a",
        encoding="utf-8",
    ) as f:
        f.write(
            json.dumps(
                row,
                ensure_ascii=False,
            )
            + "\n"
        )


print("REPOSITORY ROOT:")
print(ROOT)
print()

print("RAW TRACE:")
print(RAW_PATH)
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
assert process.stderr is not None


def read_stderr() -> None:
    with STDERR_PATH.open(
        "a",
        encoding="utf-8",
    ) as f:
        for line in process.stderr:
            f.write(line)
            f.flush()


threading.Thread(
    target=read_stderr,
    daemon=True,
).start()


def send(payload: dict) -> None:
    capture(
        "client_to_server",
        payload,
    )

    process.stdin.write(
        json.dumps(
            payload,
            separators=(",", ":"),
        )
        + "\n"
    )

    process.stdin.flush()


def read_message() -> dict:
    while True:
        line = process.stdout.readline()

        if not line:
            raise RuntimeError("App Server terminó inesperadamente.")

        line = line.strip()

        if not line:
            continue

        payload = json.loads(line)

        capture(
            "server_to_client",
            payload,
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
            "title": "Core-V1 Command Trace Smoke",
            "version": "0.1.0",
        }
    },
)

send(
    {
        "method": "initialized",
    }
)

print("INITIALIZE=PASS")


# --------------------------------------------------
# 2. thread/start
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

print("THREAD_START=PASS")
print("thread_id:", thread_id)


# --------------------------------------------------
# 3. turn/start
# --------------------------------------------------

prompt = """
This is a Core-V1 command execution smoke test.

Do not edit any files.
Do not use network access.
Do not create or use subagents.

Execute exactly one shell command:

python -c "print('CORE_V1_COMMAND_OK')"

After the command finishes successfully, reply exactly:

CORE_V1_COMMAND_TURN_OK
""".strip()


turn_result = request(
    3,
    "turn/start",
    {
        "threadId": thread_id,
        "input": [
            {
                "type": "text",
                "text": prompt,
            }
        ],
    },
)

turn_id = turn_result["turn"]["id"]

print("TURN_START=PASS")
print("turn_id:", turn_id)


# --------------------------------------------------
# 4. Wait for completion
# --------------------------------------------------

turn_status = None

while True:
    payload = read_message()

    if payload.get("method") != "turn/completed":
        continue

    params = payload.get("params") or {}

    if params.get("threadId") != thread_id:
        continue

    turn_status = params["turn"]["status"]
    break


# --------------------------------------------------
# 5. Shutdown
# --------------------------------------------------

process.stdin.close()

try:
    exit_code = process.wait(
        timeout=10,
    )
except subprocess.TimeoutExpired:
    process.terminate()

    exit_code = process.wait(
        timeout=10,
    )


# --------------------------------------------------
# 6. Analyze raw evidence
# --------------------------------------------------

rows = [
    json.loads(line)
    for line in RAW_PATH.read_text(
        encoding="utf-8",
    ).splitlines()
    if line.strip()
]

server_messages = [row["payload"] for row in rows if row["direction"] == "server_to_client"]


command_items = []

approval_requests = []

for payload in server_messages:
    method = payload.get("method")

    if method == "item/commandExecution/requestApproval":
        approval_requests.append(payload)

    params = payload.get("params")

    if not isinstance(params, dict):
        continue

    item = params.get("item")

    if not isinstance(item, dict):
        continue

    if item.get("type") == "commandExecution":
        command_items.append(
            {
                "method": method,
                "item": item,
            }
        )


completed_commands = [entry for entry in command_items if (entry["method"] == "item/completed" and entry["item"].get("status") == "completed")]


successful_commands = [entry for entry in completed_commands if (entry["item"].get("exitCode") == 0 and "CORE_V1_COMMAND_OK" in (entry["item"].get("aggregatedOutput") or ""))]


print()
print("=== COMMAND TRACE RESULT ===")

print(
    "turn_status:",
    turn_status,
)

print(
    "command_items:",
    len(command_items),
)

print(
    "completed_commands:",
    len(completed_commands),
)

print(
    "successful_commands:",
    len(successful_commands),
)

print(
    "native_approval_requests:",
    len(approval_requests),
)

print(
    "app_server_exit_code:",
    exit_code,
)

print(
    "raw_trace:",
    RAW_PATH,
)


success = turn_status == "completed" and len(successful_commands) >= 1 and len(approval_requests) == 0 and exit_code == 0


print()

if success:
    print("COMMAND_TRACE_SMOKE=PASS")
else:
    print("COMMAND_TRACE_SMOKE=FAIL")


raise SystemExit(0 if success else 2)
