from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any


FROZEN_FIELDS = (
    "framework_head",
    "contracts_digest",
    "role_profiles_digest",
    "skills_digest",
    "codex_version_observed",
    "featurebench_version_observed",
    "experimental_config_sha256",
    "codex_config_sha256",
)


def digest_paths(root: Path, paths: list[Path]) -> str:
    digest = hashlib.sha256()
    for path in sorted(paths):
        digest.update(path.relative_to(root).as_posix().encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return "sha256:" + digest.hexdigest()


def sha256_file(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def scaffolding_digests(root: Path) -> dict[str, str]:
    role_files = [
        root / "AGENTS.md",
        *(root / ".codex" / "agents").glob("*.toml"),
    ]
    skills = [
        path for path in (root / ".agents" / "skills").rglob("*")
        if path.is_file()
    ]
    return {
        "contracts_digest": digest_paths(root, [root / ".framework" / "contracts.toml"]),
        "role_profiles_digest": digest_paths(root, role_files),
        "skills_digest": digest_paths(root, skills),
    }


def baseline_matches(frozen: Any, observed: dict[str, Any]) -> bool:
    return (
        isinstance(frozen, dict)
        and all(
            isinstance(frozen.get(key), str) and bool(frozen[key])
            and frozen[key] == observed.get(key)
            for key in FROZEN_FIELDS
        )
    )
