from __future__ import annotations

import hashlib
import shutil
import subprocess
from pathlib import Path

from .storage import remove_tree, sha256_text


def run_command(command: list[str], *, cwd: Path) -> str:
    completed = subprocess.run(
        command,
        cwd=cwd,
        text=True,
        capture_output=True,
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(
            f"command failed ({completed.returncode}): {' '.join(command)}\n"
            f"{completed.stderr.strip()}"
        )
    return completed.stdout


def stage_changeset(candidate_repo: Path) -> None:
    run_command(
        [
            "git",
            "add",
            "-A",
            "--",
            ".",
            ":(exclude)**/__pycache__/**",
            ":(exclude)**/*.pyc",
        ],
        cwd=candidate_repo,
    )


def staged_patch(candidate_repo: Path, *, base_sha: str) -> str:
    patch = run_command(
        ["git", "diff", "--cached", "--binary", base_sha],
        cwd=candidate_repo,
    )
    if not patch.strip():
        raise RuntimeError("candidate ChangeSet patch is empty")
    # Preserve trailing blank lines: binary patches may require
    # a final blank separator after the last literal block.
    return patch


def validate_changeset_reconstructibility(
    *,
    candidate_repo: Path,
    reconstruction_workspace: Path,
    patch_path: Path,
    base_sha: str,
    expected_digest: str,
) -> str:
    if reconstruction_workspace.exists():
        remove_tree(reconstruction_workspace)

    run_command(
        [
            "git",
            "clone",
            "--no-hardlinks",
            str(candidate_repo),
            str(reconstruction_workspace),
        ],
        cwd=candidate_repo.parent,
    )
    run_command(
        ["git", "checkout", "--detach", base_sha],
        cwd=reconstruction_workspace,
    )
    # Patches produced by Git are LF-delimited. On Windows, writing
    # their text with Path.write_text() can convert LF to CRLF; Git
    # rejects such patches (especially binary hunks / no-newline lines).
    # Restore Git patch line delimiters before replay, without mutating
    # the published patch, and pass bytes via stdin to avoid text-mode
    # newline transformations in another subprocess.
    patch_bytes = patch_path.read_bytes().replace(b"\r\n", b"\n")
    apply_result = subprocess.run(
        ["git", "apply", "--index", "--binary", "-"],
        cwd=reconstruction_workspace,
        input=patch_bytes,
        capture_output=True,
        check=False,
    )
    if apply_result.returncode != 0:
        raise RuntimeError(
            "git apply --index --binary failed "
            f"({apply_result.returncode}): "
            + apply_result.stderr.decode("utf-8", errors="replace").strip()
        )
    replayed = run_command(
        ["git", "diff", "--cached", "--binary", base_sha],
        cwd=reconstruction_workspace,
    )
    digest = sha256_text(replayed)
    if digest != expected_digest:
        raise RuntimeError("ChangeSet reconstruction digest mismatch")
    return digest


def copy_candidate_workspace(
    candidate_repo: Path,
    verification_workspace: Path,
) -> None:
    if verification_workspace.exists():
        remove_tree(verification_workspace)
    shutil.copytree(
        candidate_repo,
        verification_workspace,
        ignore=shutil.ignore_patterns(
            ".git",
            "__pycache__",
            "*.pyc",
            ".pytest_cache",
        ),
    )


def file_digest(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def tree_snapshot(root: Path) -> dict[str, str]:
    rows: dict[str, str] = {}
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        relative = path.relative_to(root)
        if (
            ".git" in relative.parts
            or "__pycache__" in relative.parts
            or ".pytest_cache" in relative.parts
            or path.suffix == ".pyc"
        ):
            continue
        rows[relative.as_posix()] = file_digest(path)
    return rows
