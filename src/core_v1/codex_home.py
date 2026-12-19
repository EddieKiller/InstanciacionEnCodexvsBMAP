"""Provision an isolated, deterministic Codex home without installing into the target repo.

Transport/bootstrap only: this module never schedules roles, creates semantic
Handoffs, approves Gates, or interprets agent activity as conformance.
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import tomllib

from .storage import write_json


# Exact references used by the canonical root instructions / specialist contracts.
REFERENCE_FILES = (
    "docs/architecture/MANIFEST_CORE_V1_FINAL.md",
    "models/cim/goalModel_CIM_v4.txt",
    "models/pim/PIM_Dominio_Core_V1_v5.mmd",
    "models/pim/PIM_Sequence_Core_V1_v5.mmd",
    "models/psm/transformacion_PIM_PSM_Codex_Core_V1_frozen_v2.md",
    "docs/architecture/serializacion_operacional_core_v1_frozen_v3.md",
    ".framework/contracts.toml",
    ".framework/schemas/artifact.schema.json",
    ".framework/schemas/handoff.schema.json",
    ".framework/schemas/gate.schema.json",
    ".framework/schemas/framework-event.schema.json",
)


def _digest(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def _copy(source: Path, destination: Path) -> None:
    if not source.is_file() or source.is_symlink():
        raise ValueError(f"missing or unsafe canonical file: {source}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination)


def _create_run_dir(run_dir: Path) -> None:
    """Create evidence storage without breaking Windows sandbox ACL inheritance."""
    if os.name == "nt":
        # On Windows, mode=0o700 can produce a directory ACL that the
        # restricted Codex sandbox identity cannot write. Keep the inherited
        # parent ACL for the per-run evidence directory instead.
        run_dir.mkdir(parents=True)
    else:
        run_dir.mkdir(parents=True, mode=0o700)


def _sandbox_principal(run_dir: Path) -> str | None:
    """Discover the effective Windows command-token user, fail-closed."""
    result = subprocess.run(
        ["whoami", "/user", "/fo", "csv", "/nh"],
        text=True, capture_output=True, check=False,
    )
    if result.returncode != 0:
        return None
    try:
        row = next(csv.reader([result.stdout.strip()]))
    except (StopIteration, csv.Error):
        return None
    principal = row[0].strip() if row else ""
    if principal and "\\" in principal and len(row) > 1 and row[1].startswith("S-"):
        return principal
    # A generic unit-test or non-Codex parent may not expose a usable token.
    # Fail closed: provisioning remains private and the live probe will report
    # NOT_VERIFIED/FAIL instead of widening permissions heuristically.
    return None


def _grant_sandbox_read(path: Path, principal: str, *, recursive: bool = False) -> None:
    """Grant only read/execute to one materialized runtime surface."""
    args = ["icacls", str(path), "/grant:r", f"{principal}:(RX)"]
    if recursive:
        args.extend(["/t", "/c"])
    result = subprocess.run(args, text=True, capture_output=True, check=False)
    if result.returncode not in {0, 3}:
        raise RuntimeError(result.stderr.strip() or f"icacls could not protect {path}")


def provision_codex_home(
    *,
    framework_root: Path,
    run_dir: Path,
    observer_dir: Path | None = None,
    auth_file: Path | None = None,
    home_root: Path | None = None,
) -> dict[str, object]:
    """Create CODEX_HOME for one run; never touch the application checkout.

    Authentication is opt-in. A caller may provide an already authenticated
    environment or explicitly supply a credential file to copy; secrets are
    omitted from the installation manifest and all digest lists.
    """
    framework_root = framework_root.resolve(strict=True)
    run_dir = run_dir.resolve()
    observer_dir = (observer_dir or run_dir.parent.parent / "observer-runs" / run_dir.name).resolve()
    if observer_dir == run_dir or observer_dir.is_relative_to(run_dir):
        raise ValueError("observer_dir must be outside the writable publication directory")
    if run_dir.exists():
        raise FileExistsError(f"run evidence directory already exists: {run_dir}")
    # Keep credentials and Codex session state OUT of the archived evidence tree.
    # The run directory contains only the non-secret provenance manifest and trace.
    if home_root is None:
        home_root = (
            Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "core-v1-codex-homes"
            if os.name == "nt"
            else Path.home() / ".cache" / "core-v1-codex-homes"
        )
    home_root = home_root.expanduser().resolve()
    namespace = hashlib.sha256(str(framework_root).encode("utf-8")).hexdigest()[:12]
    home = home_root / namespace / run_dir.name
    if home.is_relative_to(run_dir) or run_dir.is_relative_to(home):
        raise ValueError("CODEX_HOME must be outside the run evidence directory")
    if home.exists():
        raise FileExistsError(f"isolated CODEX_HOME already exists: {home}")

    config_src = framework_root / ".codex" / "config.toml"
    root_agents_src = framework_root / "AGENTS.md"
    skills_src = framework_root / ".agents" / "skills"
    roles_src = framework_root / ".codex" / "agents"

    # Fail before creating any files when the canonical scaffold is incomplete.
    config = tomllib.loads(config_src.read_text(encoding="utf-8"))
    if not root_agents_src.is_file() or not skills_src.is_dir() or not roles_src.is_dir():
        raise ValueError("canonical AGENTS.md, Skills, or RoleProfiles missing")
    for relative in REFERENCE_FILES:
        source = framework_root / relative
        if not source.is_file() or source.is_symlink():
            raise ValueError(f"canonical reference unavailable: {relative}")
    role_references = [
        value["config_file"]
        for value in config.get("agents", {}).values()
        if isinstance(value, dict) and "config_file" in value
    ]
    if not role_references:
        raise ValueError("Codex configuration has no specialist RoleProfiles")
    for relative in role_references:
        candidate = (framework_root / ".codex" / relative).resolve()
        if not candidate.is_relative_to(roles_src.resolve()) or not candidate.is_file():
            raise ValueError(f"invalid specialist config reference: {relative}")

    skills = sorted(skills_src.glob("*/SKILL.md"))
    if not skills:
        raise ValueError("no canonical Skills to install")
    if auth_file is not None:
        auth_file = auth_file.resolve(strict=True)
        if not auth_file.is_file() or auth_file.name != "auth.json":
            raise ValueError("auth_file must reference an existing auth.json")

    _create_run_dir(run_dir)
    _create_run_dir(run_dir / "artifacts")
    _create_run_dir(observer_dir)
    home.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    home.mkdir(mode=0o700)
    sandbox_principal: str | None = None
    if os.name == "nt":
        sandbox_principal = _sandbox_principal(run_dir)
    try:
        # Per-run writable root for native agent publication. This is a
        # sandbox REQUEST, not proof that the host grants it; the effective
        # App Server policy must still be verified in the live smoke.
        source_config = config_src.read_text(encoding="utf-8")
        table = "[sandbox_workspace_write]"
        if source_config.count(table) != 1:
            raise ValueError("canonical config must declare sandbox_workspace_write once")
        section = source_config.split(table, 1)[1].split("\n[", 1)[0]
        if "writable_roots" in section:
            raise ValueError("canonical config must not predefine per-run writable_roots")
        runtime_roots = [str(run_dir)]
        publication_config = source_config.replace(
            table,
            table + "\nwritable_roots = " + json.dumps(runtime_roots, ensure_ascii=False),
            1,
        )
        tomllib.loads(publication_config)
        (home / "config.toml").write_text(publication_config, encoding="utf-8")
        for role_file in sorted(roles_src.glob("*.toml")):
            _copy(role_file, home / "agents" / role_file.name)

        for skill_file in sorted(skills_src.rglob("*")):
            if skill_file.is_symlink():
                raise ValueError(f"symlink not allowed in Skill: {skill_file}")
            if skill_file.is_file():
                _copy(skill_file, home / "skills" / skill_file.relative_to(skills_src))

        references = home / "core-v1-reference"
        for relative in REFERENCE_FILES:
            _copy(framework_root / relative, references / relative)

        # This header only maps paths; the canonical AGENTS.md is unchanged.
        # A global AGENTS.md applies even when the runtime cwd is a different repo.
        locator = (
            "# Core-V1 isolated runtime path mapping (generated, non-normative)\n\n"
            "The authoritative Core-V1 instructions follow below verbatim.\n"
            "Resolve every framework-relative model, contract or architecture "
            "reference in those instructions against this reference snapshot "
            "directory, not against the application repository:\n\n"
            f"{references.resolve()}\n\n"
            "The application checkout is the target supplied in the development "
            "request. Do not treat the target checkout as the location of Core-V1 "
            "models or contracts. Do not edit the framework snapshot.\n\n"
            "Core-V1 NATIVE PUBLICATION (agent-led, no MCP):\n"
            f"Run ID: {run_dir.name}\n"
            f"Framework root for artifact refs: {framework_root}\n"
        f"Absolute run publication directory: {run_dir}\n"
            f"Absolute published Artifacts directory: {run_dir / 'artifacts'}\n"
            f"Artifact registry file: {run_dir / 'artifacts.jsonl'}\n"
            f"Semantic event file: {run_dir / 'framework-events.jsonl'}\n"
            "Orchestrator directly writes agent-proposed artifact bytes and "
            "appends the declared JSONL entries using native filesystem/shell "
            "tools, in the exact PSM v3 format. Do not write inside the "
            "application checkout. Primary observer evidence is outside the publication "
            "directory and is not an agent-writable path. Never touch "
            "raw-appserver-events.jsonl. "
            "Treat write access as unavailable until actually confirmed. "
            "Do not call Python materializers or MCP publication tools.\n\n"
            "---\n\n"
        )
        (home / "AGENTS.md").write_text(
            locator + root_agents_src.read_text(encoding="utf-8"),
            encoding="utf-8",
        )

        # Check the copied config refers only to installed role files.
        for relative in role_references:
            installed = (home / relative).resolve()
            if not installed.is_relative_to((home / "agents").resolve()) or not installed.is_file():
                raise ValueError(f"RoleProfile not materialized: {relative}")

        if auth_file is not None:
            # Explicit request only; no accidental harvesting of ~/.codex.
            destination = home / "auth.json"
            descriptor = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(descriptor, "wb") as target, auth_file.open("rb") as origin:
                shutil.copyfileobj(origin, target)
            if os.name != "nt":
                destination.chmod(stat.S_IRUSR | stat.S_IWUSR)

        if os.name == "nt":
            # The home itself remains private. Only the path traversal needed
            # to reach this run's Skills, and the Skills tree itself, receive
            # read/execute for the actual inherited sandbox principal.
            sandbox_principal = _sandbox_principal(run_dir)
            if sandbox_principal:
                _grant_sandbox_read(home.parent, sandbox_principal)
                _grant_sandbox_read(home, sandbox_principal)
                _grant_sandbox_read(home / "skills", sandbox_principal, recursive=True)

        # Credentials and sessions NEVER enter manifest, provenance or digests.
        inventory = {
            path.relative_to(home).as_posix(): _digest(path)
            for path in sorted(home.rglob("*"))
            if path.is_file() and path.name != "auth.json"
        }
        digest = hashlib.sha256()
        for rel, value in sorted(inventory.items()):
            digest.update((rel + "\0" + value + "\n").encode("utf-8"))
        record: dict[str, object] = {
            "mode": "CODEX_HOME_ISOLATED",
        "location_policy": "USER_PRIVATE_OUTSIDE_REPOSITORY",
            "codex_home": str(home.resolve()),
            "reference_snapshot": str(references.resolve()),
            "framework_root": str(framework_root),
            "root_agents_source_sha256": _digest(root_agents_src),
            "config_source_sha256": _digest(config_src),
            "publication_mode": "NATIVE_AGENT_DECLARED_FILESYSTEM_JSONL",
            "publication_directory": str(run_dir),
            "observer_directory": str(observer_dir),
            "requested_additional_writable_root": str(run_dir),
            "sandbox_read_principal": sandbox_principal,
            "sandbox_skill_access": "READ_EXECUTE_ONLY" if sandbox_principal else "NOT_APPLICABLE",
            "skills_runtime_root": str(home / "skills") if sandbox_principal else None,
            "installed_files": inventory,
            "materialized_digest": "sha256:" + digest.hexdigest(),
            "authentication": "EXPLICIT_COPY" if auth_file is not None else "EXTERNAL_ENVIRONMENT",
        }
        write_json(observer_dir / "codex-home-provisioning.json", record)
        return record
    except Exception:
        # A failed setup must never look like an installable runtime.
        shutil.rmtree(home, ignore_errors=True)
        if run_dir.is_dir() and not any(run_dir.iterdir()):
            run_dir.rmdir()
        if observer_dir.is_dir() and not any(observer_dir.iterdir()):
            observer_dir.rmdir()
        raise
