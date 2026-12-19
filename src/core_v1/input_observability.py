"""Passive, native-evidence-based Artifact INPUT observation.

This layer observes a *data interface*, not whether an LLM understood
or internally reasoned about the data. Absence of proof is NOT_OBSERVABLE.
"""
from __future__ import annotations

import shlex
import re
import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .models import ArtifactRecord
from .storage import sha256_text


@dataclass(frozen=True)
class InputEvidence:
    evidence_ref: str
    method: str


@dataclass(frozen=True)
class RepositoryWorkspaceBinding:
    """Authenticated link between a verification copy and a candidate revision."""

    root: Path
    expected_root: Path
    candidate_id: str
    change_set_revision: int
    base_sha: str


def completed_child_input_texts(
    read_result: Any, *, thread_id: str, turn_id: str
) -> tuple[str, ...]:
    """Extract only the matching child's completed turn's *user* input.

    Codex App Server rust-v0.166.0 returns Thread.turns and each Turn.items
    when thread/read(includeTurns=true) loads full history. Do not inspect
    agentMessage, reasoning, root-thread turns or summary-only items.
    """
    if not isinstance(read_result, dict):
        return ()
    thread = read_result.get("thread")
    if not isinstance(thread, dict) or thread.get("id") != thread_id:
        return ()
    turns = thread.get("turns")
    if not isinstance(turns, list):
        return ()
    texts: list[str] = []
    for turn in turns:
        if not isinstance(turn, dict) or turn.get("id") != turn_id:
            continue
        if turn.get("status") != "completed":
            continue
        if turn.get("itemsView", "full") != "full":
            continue
        for item in turn.get("items", []):
            if not isinstance(item, dict) or item.get("type") != "userMessage":
                continue
            for part in item.get("content", []):
                if (
                    isinstance(part, dict)
                    and part.get("type") == "text"
                    and isinstance(part.get("text"), str)
                ):
                    texts.append(part["text"])
    return tuple(texts)


def _inside(path: Path, directory: Path) -> bool:
    return path.resolve().is_relative_to(directory.resolve())


def _production_tree_digest(root: Path) -> str | None:
    """Digest production files only, independent of filesystem location."""
    if not root.is_dir():
        return None
    rows: list[bytes] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(root)
        parts = set(relative.parts)
        stem = "".join(ch for ch in path.stem.lower() if ch.isalnum())
        verifier_file = path.suffix.lower() in {".json", ".md"} and (
            stem.startswith("executiontrace")
            or stem.startswith("verificationexecutiontrace")
            or stem.startswith("testsuite")
        )
        if (
            ".git" in parts
            or "tests" in parts
            or "__pycache__" in parts
            or ".pytest_cache" in parts
            or path.suffix.lower() == ".pyc"
            or any(part.startswith(".verifier-") for part in relative.parts)
            or verifier_file
        ):
            continue
        rows.append(relative.as_posix().encode("utf-8") + b"\0" + hashlib.sha256(path.read_bytes()).digest())
    digest = hashlib.sha256()
    for row in rows:
        digest.update(row)
    return digest.hexdigest()


def _workspace_revision_matches(binding: RepositoryWorkspaceBinding) -> bool:
    name = binding.root.name.lower()
    if binding.change_set_revision == 1:
        return name in {"verification-workspace", "verification-r1"}
    return name in {
        f"verification-workspace-r{binding.change_set_revision}",
        f"verification-r{binding.change_set_revision}",
    }


def repository_workspace_bindings(
    *, framework_root: Path, manifest: dict[str, Any],
    artifacts: list[ArtifactRecord], codebase: ArtifactRecord,
    change_set_revision: int | None = None,
) -> tuple[RepositoryWorkspaceBinding, ...]:
    """Resolve only this run's published ChangeSet to its reconstructed copy.

    The Codebase ID is run-scoped; ChangeSet IDs are feature-scoped.
    Both the smoke observer and independent pilot validator use this rule.
    """
    run_id = manifest.get("run_id")
    base_sha = manifest.get("base_sha")
    repository = manifest.get("repository")
    if (
        not isinstance(run_id, str) or not run_id
        or Path(run_id).name != run_id
        or not isinstance(base_sha, str) or not base_sha
        or not isinstance(repository, str) or not repository
        or codebase.artifact_type != "Codebase"
        or codebase.artifact_id != f"A:Codebase:{run_id}"
        or codebase.ref != f"git:{repository}@{base_sha}"
        or codebase.digest != sha256_text(f"{repository}\n{base_sha}")
    ):
        return ()

    changesets = [
        record for record in artifacts if record.artifact_type == "ChangeSet"
    ]
    families = {record.artifact_id for record in changesets}
    # Ambiguous or unrelated families must not authorize workspaces.
    if len(families) != 1:
        return ()
    feature = manifest.get("instance_id")
    changeset_id = next(iter(families))
    if (
        not changeset_id.startswith("A:ChangeSet:")
        or (
            # A synthetic manifest uses instance_id as its feature ID.
            # FeatureBench instance_id is a dataset identifier and must
            # never be assumed equal to the Core-V1 ChangeSet ID.
            manifest.get("benchmark") == "synthetic"
            and isinstance(feature, str) and feature
            and changeset_id != f"A:ChangeSet:{feature}"
        )
    ):
        return ()

    selected_revision = (
        change_set_revision if change_set_revision is not None
        else max(record.revision for record in changesets)
    )
    selected = [
        record for record in changesets
        if record.revision == selected_revision
    ]
    if len(selected) != 1:
        return ()
    latest = selected[0]
    # The source must be a published immutable patch, not a naked filename.
    patch = (framework_root / latest.ref).resolve()
    run_dir = (framework_root / ".framework" / "runs" / run_id).resolve()
    if (
        not _inside(patch, run_dir)
        or not patch.is_file()
        or sha256_text(patch.read_text(encoding="utf-8")) != latest.digest
    ):
        return ()

    revision = latest.revision
    pairs = (
        (
            run_dir / (
                "verification-workspace" if revision == 1
                else f"verification-workspace-r{revision}"
            ),
            run_dir / f"reconstruction-workspace-r{revision}",
        ),
        (
            run_dir / f"verification-r{revision}",
            run_dir / f"reconstruction-r{revision}",
        ),
    )
    return tuple(
        RepositoryWorkspaceBinding(
            root=verification.resolve(),
            expected_root=reconstruction.resolve(),
            candidate_id=run_id,
            change_set_revision=revision,
            base_sha=base_sha,
        )
        for verification, reconstruction in pairs
        if verification.is_dir() and reconstruction.is_dir()
        and _production_tree_digest(verification)
        == _production_tree_digest(reconstruction)
    )


def _production_file(path: Path, repositories: tuple[Path, ...]) -> bool:
    """An actual production file, not tests, generated traces or caches."""
    if not path.is_file():
        return False
    for repo in repositories:
        if not _inside(path, repo):
            continue
        relative = path.resolve().relative_to(repo.resolve())
        parts = set(relative.parts)
        name = path.stem.lower().replace("_", "").replace("-", "")
        if (
            "tests" not in parts and ".git" not in parts
            and "__pycache__" not in parts and ".pytest_cache" not in parts
            and not any(part.startswith(".verifier-") for part in parts)
            and name not in {"testsuite", "executiontrace", "verificationexecutiontrace"}
            and path.suffix.lower() != ".pyc"
        ):
            return True
    return False


def _verified_composite_repository_read(
    command: str, *, cwd: Path, repositories: tuple[Path, ...],
    output: Any,
) -> bool:
    """Accept a compound shell only with attributable source in native output.

    A global exit code of zero says nothing about an earlier subcommand.
    Confine the exception to literal production-file reads or a Git diff
    with an actual source-file hunk. No general shell interpretation.
    """
    if not isinstance(output, str) or not output.strip():
        return False
    normalized_output = output.replace("\r\n", "\n").replace("\r", "\n")
    for segment in _command_segments(command):
        # Deliberately recognize only simple literal forms, never eval,
        # variables, pipelines or arbitrary PowerShell conditions.
        simple = re.fullmatch(
            r"""(?is)Get-Content\s+-Raw\s+(?P<file>'[^']+'|"[^"]+"|[^\s{};|&<>]+)""",
            segment,
        )
        guarded = re.fullmatch(
            r"""(?is)if\s*\(\s*Test-Path\s+(?P<probe>[^\s){};|&<>]+)\s*\)\s*
                \{\s*Get-Content\s+-Raw\s+(?P<file>[^\s{};|&<>]+)\s*\}
                \s*else\s*\{\s*Write-Output\s+['"][^'"]+['"]\s*\}""",
            segment, re.VERBOSE,
        )
        match = simple or guarded
        if match is not None:
            literal = match.group("file").strip(chr(39) + chr(34))
            if guarded is not None:
                probe = guarded.group("probe").strip(chr(39) + chr(34))
                if probe != literal:
                    continue
            if "$" in literal or "`" in literal:
                continue
            path = (cwd / literal).resolve()
            if not _production_file(path, repositories):
                continue
            try:
                source = path.read_text(encoding="utf-8").replace(
                    "\r\n", "\n"
                ).replace("\r", "\n")
            except (OSError, UnicodeError):
                continue
            if len(source.strip()) >= 32 and source in normalized_output:
                return True

        diff = re.fullmatch(
            r"(?is)git\s+diff\s+(?:--cached\s+)?--\s+(?P<file>[^\s;|&<>]+)",
            segment,
        )
        if diff is not None:
            literal = diff.group("file").strip(chr(39) + chr(34))
            if any(ch in literal for ch in "$*?[]"):
                continue
            path = (cwd / literal).resolve()
            if not _production_file(path, repositories):
                continue
            relative = path.relative_to(cwd.resolve()).as_posix()
            header = f"diff --git a/{relative} b/{relative}"
            if header in normalized_output and re.search(
                r"(?m)^@@\s+-\d+(?:,\d+)?\s+\+\d+(?:,\d+)?\s+@@",
                normalized_output.split(header, 1)[1],
            ):
                return True
    return False


def _plain_spec_line_edge_equivalent(
    published: str,
    native_text: str,
) -> bool:
    """Evidence of full plain-prose Specification with line-edge reformatting.

    Do not collapse internal whitespace, tokenize, reorder, summarize, or
    remove lines. Reject Markdown where indentation or trailing spaces can
    materially change meaning (code fences, indented code, tables, hard
    line breaks). This is NOT evidence of byte-exact transfer and must be
    assigned a distinct observation_method. In particular, it must not
    be used on other ArtifactSubtypes without explicit review.
    """
    if len(published.strip()) < 32 or not native_text:
        return False
    lines = published.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if any(
        (line and line[0].isspace())
        or line.lstrip(" \t").startswith(("\x60\x60\x60", "~~~"))
        or line.endswith(("  ", "\t"))
        or "|" in line
        for line in lines
    ):
        return False

    def normalize(value: str) -> str:
        return "\n".join(
            line.strip()
            for line in value.replace("\r\n", "\n").replace("\r", "\n").strip().split("\n")
        )

    source_lines = normalize(published).split("\n")
    native_lines = normalize(native_text).split("\n")
    if not source_lines or not source_lines[0] or len(source_lines) > len(native_lines):
        return False
    # Compare FULL consecutive lines, never arbitrary substrings inside
    # a Markdown heading, identifier, code token or altered prose line.
    return any(
        native_lines[i:i + len(source_lines)] == source_lines
        for i in range(len(native_lines) - len(source_lines) + 1)
    )


def _repository_read_command(
    command: Any, *, cwd: Any, repo: Path | tuple[Path, ...],
    output: Any = None,
) -> bool:
    """Bounded native source-read recognition; fail closed on composites."""
    if not isinstance(command, str) or not command.strip():
        return False
    if not isinstance(cwd, str) or not cwd.strip():
        return False
    repositories = (repo,) if isinstance(repo, Path) else repo
    current = Path(cwd)
    if not any(_inside(current, candidate) for candidate in repositories):
        return False

    scripts = _command_segments(command)
    # Wrapped PowerShell -Command with a single simple read is acceptable.
    # Every multi-statement command needs independent proof in its output:
    # exit_code=0 alone cannot authenticate an earlier subcommand.
    if len(scripts) != 1 or scripts[0] != command.strip():
        if len(scripts) == 1:
            return _repository_read_command(
                scripts[0], cwd=cwd, repo=repo, output=output
            )
        return _verified_composite_repository_read(
            command, cwd=current, repositories=repositories, output=output
        )
    try:
        tokens = shlex.split(command, posix=True)
    except ValueError:
        return False
    if not tokens or any(x in tokens for x in ("|", ";", "&&", "||", ">", "<")):
        return False
    executable = Path(tokens[0].replace("\\", "/")).name.lower()
    args = tokens[1:]
    if executable in ("cat", "head", "tail", "get-content", "type"):
        files = [token for token in args if not token.startswith("-")]
        return bool(files) and all(
            token not in ("-", ".")
            and not any(ch in token for ch in "*?[]$")
            and _production_file(current / token, repositories)
            for token in files
        )
    if executable == "git":
        if not args:
            return False
        action = args[0].lower()
        if action == "diff":
            # Empty diffs, metadata-only output and test-only changes are
            # not evidence of reading production Codebase content.
            if (
                any(flag in args for flag in ("--name-only", "--stat", "--check"))
                or not isinstance(output, str)
                or not ("@@ " in output or "GIT binary patch" in output)
            ):
                return False
            files = [
                line.split(" b/", 1)[0].split("diff --git a/", 1)[1]
                for line in output.splitlines()
                if line.startswith("diff --git a/") and " b/" in line
            ]
            return any(
                _production_file(current / name, repositories) for name in files
            )
        if action == "show":
            spec = next(
                (arg for arg in args[1:] if ":" in arg and not arg.startswith("-")),
                None,
            )
            if spec is None or not isinstance(output, str):
                return False
            source_path = current / spec.split(":", 1)[1]
            if not _production_file(source_path, repositories):
                return False
            try:
                source = source_path.read_text(encoding="utf-8").replace(
                    "\r\n", "\n"
                )
            except (OSError, UnicodeError):
                return False
            return len(source.strip()) >= 32 and source in output.replace(
                "\r\n", "\n"
            )
        if action == "grep":
            if not isinstance(output, str) or any(
                flag in args for flag in ("-l", "--files-with-matches")
            ):
                return False
            return any(
                _production_file(
                    current / line.split(":", 1)[0], repositories
                )
                for line in output.splitlines()
                if ":" in line
            )
        return False
    if executable in ("rg", "grep"):
        if not args or any(flag in args for flag in ("--files", "-l", "--files-with-matches")):
            return False
        # Explicit test-only queries are not proof of production reads.
        paths = [a for a in args if not a.startswith("-") and (current / a).exists()]
        return bool(paths) and any(
            _production_file(current / item, repositories) for item in paths
        )
    return False


def _command_segments(command: str) -> list[str]:
    """Expose simple commands inside Codex's observed PowerShell wrapper."""
    value = command.strip()
    match = re.search(r"(?is)\s-(?:command|c)\s+(.+)$", value)
    if match and "powershell" in value[:match.start()].lower():
        value = match.group(1).strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
    return [part.strip() for part in value.split(";") if part.strip()]



@dataclass(frozen=True)
class SourceContentEvidence:
    """Additional proof, never a replacement for the Codebase contract."""
    evidence_ref: str
    source_path: str
    revision: int


_SOURCE_SUFFIXES = frozenset({
    ".py", ".pyi", ".js", ".jsx", ".ts", ".tsx", ".mjs",
    ".go", ".rs", ".java", ".kt", ".cs", ".c", ".cpp",
    ".h", ".hpp", ".rb", ".php", ".swift", ".scala",
    ".sh", ".ps1",
})
_SOURCE_EXCLUDED_DIRS = frozenset({
    "test", "tests", "testing", "docs", "doc", "documentation",
    "__pycache__", ".git", ".framework", ".github", ".pytest_cache",
    "fixtures", "__tests__", "__mocks__", "node_modules", "vendor",
})


def _changed_source_paths(patch_text: str) -> frozenset[str]:
    """Select source paths from the published patch, not arbitrary filenames."""
    changed: set[str] = set()
    for line in patch_text.splitlines():
        if not line.startswith("diff --git "):
            continue
        match = re.fullmatch(r"diff --git a/([^\s]+) b/([^\s]+)", line)
        if match is None or match.group(1) != match.group(2):
            return frozenset()
        path = Path(match.group(1))
        basename = path.name.lower()
        test_filename = (
            basename.startswith(("test_", "spec_", "conftest."))
            or basename.endswith((
                "_test.py", "_spec.py", ".test.js", ".spec.js",
                ".test.jsx", ".spec.jsx", ".test.ts", ".spec.ts",
                ".test.tsx", ".spec.tsx",
            ))
        )
        if (
            path.is_absolute() or ".." in path.parts
            or path.suffix.lower() not in _SOURCE_SUFFIXES
            or any(part.lower() in _SOURCE_EXCLUDED_DIRS for part in path.parts)
            or test_filename
        ):
            continue
        changed.add(path.as_posix())
    return frozenset(changed)


def _literal_full_source_command(command: Any) -> str | None:
    """Allow one atomic full-file read; never trust a composed shell exit."""
    if not isinstance(command, str) or not command.strip():
        return None
    parts = _command_segments(command)
    if len(parts) != 1:
        return None
    match = re.fullmatch(
        r"""(?is)(?:Get-Content\s+-Raw|cat)\s+
            (?P<path>'[^']+'|"[^"]+"|[^\s;|&<>{}]+)\s*""",
        parts[0], re.VERBOSE,
    )
    if match is None:
        return None
    literal = match.group("path").strip("'\"")
    if not literal or any(c in literal for c in ("$", "\x60", "*", "?", "[", "]")):
        return None
    return literal


def observe_verifier_source_content(
    *,
    framework_root: Path,
    change_set: ArtifactRecord,
    bindings: tuple[RepositoryWorkspaceBinding, ...],
    runtime_events: list[dict[str, Any]],
    verifier_thread_id: str,
    verifier_turn_id: str | None,
) -> SourceContentEvidence | None:
    """Attribute an exact source read to a Verifier and candidate revision.

    The caller supplies revision-specific RepositoryWorkspaceBindings from
    the existing immutable ChangeSet reconstruction machinery. This result
    is a supplementary observation, NOT a C1-C9 gate or IOContract.
    """
    if (
        change_set.artifact_type != "ChangeSet"
        or not verifier_thread_id or not verifier_turn_id
        or not isinstance(change_set.revision, int)
    ):
        return None
    patch = (framework_root / change_set.ref).resolve()
    runs_root = (framework_root / ".framework" / "runs").resolve()
    if not _inside(patch, runs_root) or not patch.is_file():
        return None
    try:
        patch_text = patch.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return None
    if sha256_text(patch_text) != change_set.digest:
        return None
    sources = _changed_source_paths(patch_text)
    if not sources:
        return None

    def normalized(value: str) -> str:
        return value.replace("\r\n", "\n").replace("\r", "\n")

    for binding in bindings:
        if (
            binding.change_set_revision != change_set.revision
            or not binding.base_sha
            or not _workspace_revision_matches(binding)
            or not _inside(patch, binding.root.parent)
            or binding.root.parent != binding.expected_root.parent
            or _production_tree_digest(binding.root) is None
            or _production_tree_digest(binding.root)
               != _production_tree_digest(binding.expected_root)
        ):
            continue
        for event in runtime_events:
            if (
                event.get("event") != "COMMAND_COMPLETED"
                or event.get("thread_id") != verifier_thread_id
                or event.get("turn_id") != verifier_turn_id
                or event.get("status") != "completed"
                or event.get("exit_code") != 0
                or not isinstance(event.get("evidence_ref"), str)
                or not event["evidence_ref"].startswith("raw:")
                or not isinstance(event.get("cwd"), str)
                or not _inside(Path(event["cwd"]), binding.root)
            ):
                continue
            literal = _literal_full_source_command(event.get("command"))
            if literal is None:
                continue
            path = (Path(event["cwd"]) / literal.replace("\\", "/")).resolve()
            if not _inside(path, binding.root) or not path.is_file():
                continue
            relative = path.relative_to(binding.root.resolve()).as_posix()
            if relative not in sources:
                continue
            expected = (binding.expected_root / relative).resolve()
            if not _inside(expected, binding.expected_root) or not expected.is_file():
                continue
            try:
                source = expected.read_text(encoding="utf-8")
                actual = path.read_text(encoding="utf-8")
            except (OSError, UnicodeError):
                continue
            if source != actual or len(source.strip()) < 32:
                continue
            output = event.get("aggregated_output")
            if not isinstance(output, str) or normalized(source) not in normalized(output):
                continue
            return SourceContentEvidence(event["evidence_ref"], relative, change_set.revision)
    return None


def _artifact_read_command(
    command: Any, *, cwd: Any, path: Path, output: Any = None,
) -> bool:
    """Recognize a native read of the exact, unmodified published Artifact."""
    if not isinstance(command, str) or not isinstance(cwd, str):
        return False
    segments = _command_segments(command)
    if len(segments) > 1:
        # A later successful statement can mask a failed Get-Content.
        # Require the full published content in the native output.
        if not isinstance(output, str) or not path.is_file():
            return False
        content = path.read_text(encoding="utf-8").replace("\r\n", "\n")
        produced = output.replace("\r\n", "\n")
        if len(content.strip()) < 32 or content not in produced:
            return False
    for segment in segments:
        match = re.match(r"(?is)^get-content\b(.*)$", segment)
        if not match:
            continue
        try:
            tokens = shlex.split(match.group(1), posix=False)
        except ValueError:
            continue
        candidates: list[str] = []
        skip_value = False
        for token in tokens:
            cleaned = token.strip("\"'")
            if skip_value:
                candidates.append(cleaned)
                skip_value = False
                continue
            if cleaned.lower() in ("-literalpath", "-path"):
                skip_value = True
            elif not cleaned.startswith("-"):
                candidates.append(cleaned)
        for candidate in candidates:
            resolved = Path(candidate)
            if not resolved.is_absolute():
                resolved = Path(cwd) / resolved
            if resolved.resolve() == path.resolve() and path.is_file():
                return True
    return False


def observe_artifact_input(
    artifact: ArtifactRecord,
    *,
    framework_root: Path,
    child_thread_id: str,
    child_turn_id: str | None,
    child_input_texts: tuple[str, ...],
    child_input_evidence_ref: str | None,
    runtime_events: list[dict[str, Any]],
    target_repo: Path | None,
    authorized_repository_bindings: tuple[RepositoryWorkspaceBinding, ...] = (),
) -> InputEvidence | None:
    """Return proof only for exactly attributable input or source access."""
    if not child_turn_id or not child_thread_id:
        return None

    if artifact.artifact_type != "Codebase":
        path = (framework_root / artifact.ref).resolve()
        if (
            child_input_evidence_ref
            and _inside(path, framework_root)
            and path.is_file()
        ):
            content = path.read_text(encoding="utf-8")
            # Preserve immutable published revision/digest. Byte-exact
            # transfer always wins and keeps its existing proof method.
            if (
                len(content.strip()) >= 32
                and sha256_text(content) == artifact.digest
            ):
                if any(content in text for text in child_input_texts):
                    return InputEvidence(
                        child_input_evidence_ref,
                        "NATIVE_CHILD_INPUT_EXACT_ARTIFACT",
                    )
                # Observed in authenticated JOIN-04: the entire plain-prose
                # Specification is present, with only line-edge whitespace
                # changed by Orchestrator. A distinct method avoids
                # mislabelling such evidence as exact.
                if (
                    artifact.artifact_type == "Specification"
                    and any(
                        _plain_spec_line_edge_equivalent(content, text)
                        for text in child_input_texts
                    )
                ):
                    return InputEvidence(
                        child_input_evidence_ref,
                        "NATIVE_CHILD_INPUT_SPEC_LINE_EDGE_EQUIVALENT",
                    )

        if path.is_file() and sha256_text(
            path.read_text(encoding="utf-8")
        ) == artifact.digest:
            for event in runtime_events:
                if (
                    event.get("event") == "COMMAND_COMPLETED"
                    and event.get("thread_id") == child_thread_id
                    and event.get("turn_id") == child_turn_id
                    and event.get("exit_code") == 0
                    and event.get("status") == "completed"
                    and isinstance(event.get("evidence_ref"), str)
                    and _artifact_read_command(
                        event.get("command"), cwd=event.get("cwd"), path=path,
                        output=event.get("aggregated_output"),
                    )
                ):
                    return InputEvidence(
                        event["evidence_ref"],
                        "NATIVE_COMPLETED_ARTIFACT_READ",
                    )

    if artifact.artifact_type != "Codebase" or target_repo is None:
        return None
    for event in runtime_events:
        if (
            event.get("event") != "COMMAND_COMPLETED"
            or event.get("thread_id") != child_thread_id
            or event.get("turn_id") != child_turn_id
            or event.get("exit_code") != 0
            or event.get("status") != "completed"
            or not isinstance(event.get("evidence_ref"), str)
        ):
            continue
        if _repository_read_command(
            event.get("command"), cwd=event.get("cwd"), repo=target_repo,
            output=event.get("aggregated_output"),
        ):
            return InputEvidence(
                event["evidence_ref"],
                "NATIVE_COMPLETED_REPOSITORY_READ",
            )
        matching = [
            binding
            for binding in authorized_repository_bindings
            if _inside(Path(event.get("cwd", "")), binding.root)
            and binding.candidate_id == artifact.artifact_id.split(":", 2)[-1]
            and _workspace_revision_matches(binding)
            and bool(binding.base_sha)
            and binding.root.parent == binding.expected_root.parent
            and binding.expected_root.is_dir()
            and _production_tree_digest(binding.root)
            == _production_tree_digest(binding.expected_root)
        ]
        if matching and _repository_read_command(
            event.get("command"), cwd=event.get("cwd"), repo=tuple(
                [target_repo, *(binding.root for binding in matching)]
            ), output=event.get("aggregated_output"),
        ):
            return InputEvidence(
                event["evidence_ref"],
                "NATIVE_COMPLETED_REPOSITORY_READ",
            )
    return None
