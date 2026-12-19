from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path


def _git(root: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *args], cwd=root, text=True,
        capture_output=True, check=True,
    )
    return result.stdout.strip()


def framework_provenance(root: str | Path, *, base_commit: str | None = None,
                         configuration_variant: str | None = None) -> dict:
    """Capture reproducible control-plane provenance without secrets."""
    root = Path(root).resolve()
    status = _git(root, "status", "--porcelain=v1")
    diff = subprocess.run(
        ["git", "diff", "--binary", "HEAD"], cwd=root,
        capture_output=True, check=True,
    ).stdout
    relevant = subprocess.run(
        ["git", "diff", "--binary", "HEAD", "--",
         "AGENTS.md", ".codex", "src", "scripts"], cwd=root,
        capture_output=True, check=True,
    ).stdout
    files = {}
    for rel in ["AGENTS.md", ".codex/config.toml", ".framework/contracts.toml"]:
        path = root / rel
        if path.is_file():
            files[rel] = "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()
    return {
        "framework_base_commit": base_commit or _git(root, "rev-parse", "HEAD"),
        "framework_effective_head": _git(root, "rev-parse", "HEAD"),
        "framework_branch": _git(root, "branch", "--show-current"),
        "working_tree_clean_at_start": not bool(status),
        "working_tree_status_at_start": status,
        "working_tree_diff_sha256": "sha256:" + hashlib.sha256(diff).hexdigest(),
        "relevant_diff_sha256": "sha256:" + hashlib.sha256(relevant).hexdigest(),
        "configuration_variant": configuration_variant,
        "instruction_file_digests": files,
    }
