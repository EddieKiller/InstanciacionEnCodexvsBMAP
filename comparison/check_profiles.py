"""Read the effective treatment profiles without starting a model turn."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def check(arm, source):
    codex = shutil.which("codex.cmd") or shutil.which("codex")
    if not codex:
        raise RuntimeError("Codex CLI missing")
    version = subprocess.check_output([codex, "--version"], text=True).strip()
    if version != "codex-cli 0.166.0":
        raise RuntimeError(f"Unexpected CLI version: {version}")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        home = Path(tmp) / "home"
        home.mkdir()
        shutil.copyfile(source, home / "config.toml")
        if arm == "Core-V1":
            shutil.copytree(source.parent / "agents", home / "agents")
        calls = [
            {"id": 1, "method": "initialize", "params": {
                "clientInfo": {"name": "profile-check", "version": "1"}}},
            {"id": 2, "method": "config/read", "params": {"cwd": tmp, "includeLayers": False}},
        ]
        with subprocess.Popen(
            [codex, "app-server"], text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            cwd=tmp, env={**os.environ, "CODEX_HOME": str(home)},
        ) as server:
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
                        raise RuntimeError("App Server closed before replying")
            finally:
                server.stdin.close()
                server.wait(timeout=15)
        config = result["config"]
        expected = {"model": "gpt-5.6-luna", "web_search": "disabled",
                    "model_reasoning_effort": "medium", "approval_policy": "never",
                    "sandbox_mode": "workspace-write"}
        if any(config.get(key) != value for key, value in expected.items()):
            raise RuntimeError(f"{arm} effective profile mismatch")
        if config["sandbox_workspace_write"]["network_access"] is not False:
            raise RuntimeError(f"{arm} network enabled")
        if config["agents"]["max_concurrent_threads_per_session"] != 1:
            raise RuntimeError(f"{arm} concurrency mismatch")
        print(json.dumps({"arm": arm, "version": version, **expected,
                          "network_access": False, "max_concurrent_threads_per_session": 1}))


if __name__ == "__main__":
    check("Core-V1", ROOT / ".codex/config.toml")
    check("BMAD", ROOT / "comparison/bmad/config.toml")
