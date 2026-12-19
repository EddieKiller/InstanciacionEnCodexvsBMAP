from __future__ import annotations

import json
import subprocess
import threading
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

RUN_DIR = ROOT / ".framework" / "runs" / "SMOKE-SUBAGENT"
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
    Preserve runtime evidence while avoiding persistence
    of reasoning bodies.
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

    with RAW_PATH.open("a", encoding="utf-8") as f:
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
            "title": "Core-V1 Subagent Trace Smoke",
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
# 2. root thread
# --------------------------------------------------

thread_result = request(
    2,
    "thread/start",
    {
        "cwd": str(ROOT),
        "ephemeral": True,
    },
)

root_thread_id = thread_result["thread"]["id"]

print("THREAD_START=PASS")
print("root_thread_id:", root_thread_id)


# --------------------------------------------------
# 3. turn requesting exactly one decomposer
# --------------------------------------------------

prompt = """
This is a Core-V1 multi-agent protocol smoke test.

Use the configured `decomposer` subagent exactly once.

Delegate exactly this task to the decomposer:

"This is a smoke test. Do not use tools, do not execute
commands, do not edit files, and do not access the network.
Reply exactly with: DECOMPOSER_CHILD_OK"

Wait until the decomposer finishes.

Do not create any other subagents.

After receiving its result, reply exactly:

ROOT_SUBAGENT_OK
""".strip()


turn_result = request(
    3,
    "turn/start",
    {
        "threadId": root_thread_id,
        "input": [
            {
                "type": "text",
                "text": prompt,
            }
        ],
    },
)

root_turn_id = turn_result["turn"]["id"]

print("TURN_START=PASS")
print("root_turn_id:", root_turn_id)


# --------------------------------------------------
# 4. wait for root turn completion
# --------------------------------------------------

root_turn_status = None

while True:
    payload = read_message()

    if payload.get("method") != "turn/completed":
        continue

    params = payload.get("params") or {}

    if params.get("threadId") != root_thread_id:
        continue

    root_turn_status = params["turn"]["status"]
    break


# --------------------------------------------------
# 5. shutdown
# --------------------------------------------------

process.stdin.close()

try:
    app_server_exit_code = process.wait(
        timeout=10,
    )
except subprocess.TimeoutExpired:
    process.terminate()

    app_server_exit_code = process.wait(
        timeout=10,
    )


# --------------------------------------------------
# 6. analyze persisted evidence
# --------------------------------------------------

rows = [
    json.loads(line)
    for line in RAW_PATH.read_text(
        encoding="utf-8",
    ).splitlines()
    if line.strip()
]

server_messages = [row["payload"] for row in rows if row["direction"] == "server_to_client"]


collab_items = []
subagent_activity_items = []
approval_requests = []

for payload in server_messages:
    method = payload.get("method")

    if method in {
        "item/commandExecution/requestApproval",
        "item/fileChange/requestApproval",
        "permissions/requestApproval",
    }:
        approval_requests.append(payload)

    params = payload.get("params")

    if not isinstance(params, dict):
        continue

    item = params.get("item")

    if not isinstance(item, dict):
        continue

    if item.get("type") == "collabAgentToolCall":
        collab_items.append(
            {
                "method": method,
                "item": item,
            }
        )

    if item.get("type") == "subAgentActivity":
        subagent_activity_items.append(
            {
                "method": method,
                "item": item,
            }
        )


spawn_started = [entry for entry in collab_items if (entry["method"] == "item/started" and entry["item"].get("tool") == "spawnAgent")]


spawn_completed = [entry for entry in collab_items if (entry["method"] == "item/completed" and entry["item"].get("tool") == "spawnAgent" and entry["item"].get("status") == "completed")]


child_thread_ids = set()

for entry in spawn_completed:
    for child_id in entry["item"].get(
        "receiverThreadIds",
        [],
    ):
        child_thread_ids.add(child_id)


spawn_models = {entry["item"].get("model") for entry in spawn_completed if entry["item"].get("model")}


spawn_reasoning_efforts = {entry["item"].get("reasoningEffort") for entry in spawn_completed if entry["item"].get("reasoningEffort")}


print()
print("=== SUBAGENT TRACE RESULT ===")

print(
    "root_turn_status:",
    root_turn_status,
)

print(
    "spawn_started:",
    len(spawn_started),
)

print(
    "spawn_completed:",
    len(spawn_completed),
)

print(
    "child_thread_ids:",
    sorted(child_thread_ids),
)

print(
    "spawn_models:",
    sorted(spawn_models),
)

print(
    "spawn_reasoning_efforts:",
    sorted(spawn_reasoning_efforts),
)

print(
    "subagent_activity_items:",
    len(subagent_activity_items),
)

print(
    "native_approval_requests:",
    len(approval_requests),
)

print(
    "app_server_exit_code:",
    app_server_exit_code,
)

print(
    "raw_trace:",
    RAW_PATH,
)


success = root_turn_status == "completed" and len(spawn_started) >= 1 and len(spawn_completed) >= 1 and len(child_thread_ids) == 1 and len(approval_requests) == 0 and app_server_exit_code == 0


print()

if success:
    print("SUBAGENT_TRACE_SMOKE=PASS")
else:
    print("SUBAGENT_TRACE_SMOKE=FAIL")


raise SystemExit(0 if success else 2)
