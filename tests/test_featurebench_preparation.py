from __future__ import annotations

import io
import importlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
from types import ModuleType

import pytest

from core_v1.evaluation_patch import reproduce, snapshot
from core_v1.featurebench import FeatureBenchTask, write_task_descriptor
from featurebench_preparation import (
    DATASET_COMMIT, PREPARATION_VERSION, _extract_prepared, _fresh_git,
    _lf_named_temporary_files, _copy_mask_to_linux, sha, verify_preparation,
)
from experiment_isolation import require_no_known_hidden_copies
import featurebench_preparation
import featurebench_eval_lf


@pytest.fixture
def featurebench_modules(monkeypatch):
    if importlib.util.find_spec("featurebench") is not None:
        return (importlib.import_module("featurebench.infer.runtime"),
                importlib.import_module("featurebench.harness.run_evaluation"),
                importlib.import_module("featurebench.cli"))

    package = ModuleType("featurebench")
    infer = ModuleType("featurebench.infer")
    harness = ModuleType("featurebench.harness")
    runtime = ModuleType("featurebench.infer.runtime")
    evaluation = ModuleType("featurebench.harness.run_evaluation")
    cli = ModuleType("featurebench.cli")
    package.__path__ = []
    infer.__path__ = []
    harness.__path__ = []
    package.infer = infer
    package.harness = harness
    package.cli = cli
    infer.runtime = runtime
    harness.run_evaluation = evaluation
    runtime.tempfile = tempfile
    cli.main = lambda: 0
    for module in (package, infer, harness, runtime, evaluation, cli):
        monkeypatch.setitem(sys.modules, module.__name__, module)
    return runtime, evaluation, cli


def git(root: Path, *args: str) -> str:
    result = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


def new_repo(root: Path, source: str) -> str:
    root.mkdir()
    git(root, "init")
    git(root, "config", "core.autocrlf", "false")
    git(root, "config", "user.name", "Synthetic")
    git(root, "config", "user.email", "synthetic@example.invalid")
    (root / "module.py").write_bytes(source.encode())
    git(root, "add", "-A")
    git(root, "commit", "-m", "synthetic base")
    return git(root, "rev-parse", "HEAD")


class FakeContainer:
    def __init__(self, tar_bytes: bytes):
        self.tar_bytes = tar_bytes

    def get_archive(self, path: str):
        assert path == "/testbed"
        return iter([self.tar_bytes]), {}


def archive_bytes(files: dict[str, bytes]) -> bytes:
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w") as archive:
        root = tarfile.TarInfo("testbed")
        root.type = tarfile.DIRTYPE
        archive.addfile(root)
        for relative, data in files.items():
            item = tarfile.TarInfo("testbed/" + relative)
            item.size = len(data)
            item.mode = 0o644
            archive.addfile(item, io.BytesIO(data))
    return output.getvalue()


def test_prepared_base_differs_and_reproduces_without_source_history(tmp_path: Path):
    original = tmp_path / "original"
    source_sha = new_repo(original, "def answer():\n    return 42\n")
    git(original, "config", "core.autocrlf", "false")
    (original / "module.py").write_bytes(b"def answer():\n    return 43\n")
    source_patch = subprocess.run(["git", "diff", "--binary"], cwd=original,
                                  capture_output=True, check=True).stdout

    masked = tmp_path / "masked"
    new_repo(masked, "def answer():\n    ...\n")
    expected_tree = git(masked, "rev-parse", "HEAD^{tree}")
    target = tmp_path / "prepared"
    fake = FakeContainer(archive_bytes({
        "module.py": b"def answer():\n    ...\n",
        ".git/objects/pristine": b"unmasked implementation",
    }))
    executable = _extract_prepared(fake, target)
    prepared_sha, tree = _fresh_git(target, executable, expected_tree)
    assert tree == expected_tree
    assert prepared_sha != source_sha
    assert not (target / ".git/objects/pristine").exists()
    assert git(target, "rev-list", "--count", "HEAD") == "1"
    assert git(target, "remote") == ""
    assert subprocess.run(["git", "apply", "--check", "-"], cwd=target,
                          input=source_patch, capture_output=True).returncode != 0

    (target / "module.py").write_bytes(b"def answer():\n    return 43\n")
    shot = snapshot(target, prepared_sha)
    replay = reproduce(target, prepared_sha, shot["patch"], shot["tree"], shot["files"])
    assert replay["tree"] == shot["tree"]

    run_id = "P0-SYNTHETIC-123"
    framework = tmp_path / "framework"
    location = framework / "evaluation/featurebench/inputs" / run_id
    location.mkdir(parents=True)
    task = FeatureBenchTask(label="P0", instance_id="owner__repo.1234.case.1234.lv1",
                            repository="owner/repo", base_sha=source_sha,
                            problem_statement="synthetic task", dataset_version="V1.1", split="full")
    write_task_descriptor(location / "task.json", task)
    (location / "task.md").write_bytes(b"synthetic task")
    # Validation requires the pristine prepared checkout, not the candidate.
    git(target, "checkout", "--", "module.py")
    record = {"run_id": run_id, "instance_id": task.instance_id,
              "repository": task.repository, "source_base_sha": source_sha,
              "prepared_base_sha": prepared_sha, "prepared_tree_sha": tree,
              "official_linux_tree_sha": tree, "dataset_commit": DATASET_COMMIT,
              "featurebench_version": "0.3.0", "preparation_version": PREPARATION_VERSION,
              "target_repo": str(target.resolve()), "task_sha256": sha(location / "task.md"),
              "source_history_absent": True, "hidden_test_paths_absent": True}
    manifest = location / "preparation.json"
    manifest.write_text(json.dumps(record), encoding="utf-8")
    (location / "preparation.sha256").write_text(sha(manifest), encoding="ascii")
    assert verify_preparation(run_id, target, root=framework)["prepared_base_sha"] == prepared_sha
    (target / "module.py").write_bytes(b"tampered\n")
    with pytest.raises(ValueError, match="identity or cleanliness"):
        verify_preparation(run_id, target, root=framework)
    assert verify_preparation(run_id, target, root=framework, require_clean=False)["prepared_base_sha"] == prepared_sha


def test_prepared_archive_rejects_links_and_escapes(tmp_path: Path):
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w") as archive:
        item = tarfile.TarInfo("testbed/unsafe")
        item.type = tarfile.SYMTYPE
        item.linkname = "../outside"
        archive.addfile(item)
    with pytest.raises(ValueError, match="link or special"):
        _extract_prepared(FakeContainer(output.getvalue()), tmp_path / "linked")
    with pytest.raises(ValueError, match="unsafe"):
        _extract_prepared(FakeContainer(archive_bytes({"../outside": b"leak"})), tmp_path / "escaped")


def test_official_infer_adapter_writes_lf_only(featurebench_modules):
    runtime, _, _ = featurebench_modules

    with _lf_named_temporary_files():
        with runtime.tempfile.NamedTemporaryFile(mode="w", delete=False, suffix=".patch") as stream:
            path = Path(stream.name)
            stream.write("line one\nline two\n")
    try:
        assert path.read_bytes() == b"line one\nline two\n"
    finally:
        path.unlink()


def test_windows_mask_transfer_uses_posix_destination_and_exact_bytes(tmp_path: Path):
    class Container:
        def exec_run(self, argv):
            assert argv == ["mkdir", "-p", "/tmp"]
            return 0, b""

        def put_archive(self, destination, data):
            assert destination == "/tmp"
            with tarfile.open(fileobj=io.BytesIO(data)) as archive:
                items = archive.getmembers()
                assert len(items) == 1
                assert items[0].name == "mask.patch"
                assert archive.extractfile(items[0]).read() == b"line\n"
            return True

    mask = tmp_path / "private.patch"
    mask.write_bytes(b"line\n")
    _copy_mask_to_linux(Container(), mask, "/tmp/mask.patch")
    with pytest.raises(ValueError, match="unexpected"):
        _copy_mask_to_linux(Container(), mask, "\\tmp\\mask.patch")


def test_known_hidden_cache_blocks_agent_controls(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    active = tmp_path / "core-v1-active-cache"
    active.mkdir()
    other = tmp_path / "core-v1-prior-cache"
    other.mkdir()
    (other / "full.arrow").write_bytes(b"synthetic hidden dataset")
    with pytest.raises(ValueError, match="known FeatureBench dataset cache"):
        require_no_known_hidden_copies(active)


@pytest.mark.parametrize("protected", ["framework", "cache", "codex_home"])
def test_prepare_rejects_protected_target_before_writing(tmp_path: Path, monkeypatch, protected: str):
    framework = tmp_path / "framework"
    framework.mkdir()
    cache = tmp_path / "cache"
    codex_home = tmp_path / "codex-home"
    monkeypatch.setattr(featurebench_preparation, "private_cache_root", lambda: cache)
    monkeypatch.setenv("CODEX_HOME", str(codex_home))
    target = {"framework": framework, "cache": cache,
              "codex_home": codex_home}[protected] / "new-workspace"
    with pytest.raises(ValueError, match="protected directory"):
        featurebench_preparation.prepare("P0-SYNTHETIC-123", target, root=framework)
    assert not target.exists()
    assert list(framework.iterdir()) == []
    assert not cache.exists()
    assert not codex_home.exists()


def test_eval_lf_adapter_propagates_exit_code(monkeypatch, featurebench_modules):
    _, _, cli = featurebench_modules

    monkeypatch.setattr(featurebench_eval_lf, "version", lambda name: "0.3.0")
    monkeypatch.setattr(cli, "main", lambda: 7)
    with pytest.raises(SystemExit) as exited:
        featurebench_eval_lf.main()
    assert exited.value.code == 7


def test_eval_lf_adapter_preserves_temporary_and_saved_patch_bytes(
        tmp_path: Path, monkeypatch, featurebench_modules):
    _, evaluation, cli = featurebench_modules

    content = "diff --git a/a b/a\n+área\n"
    expected = content.encode("utf-8")
    saved = tmp_path / "patch.diff"
    temporary = None

    def fake_cli():
        nonlocal temporary
        with tempfile.NamedTemporaryFile(mode="w", suffix=".diff", delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(content)
        with evaluation.open(saved, "w", encoding="utf-8") as stream:
            stream.write(content)
        return 0

    monkeypatch.setattr(featurebench_eval_lf, "version", lambda name: "0.3.0")
    monkeypatch.setattr(cli, "main", fake_cli)
    try:
        with pytest.raises(SystemExit) as exited:
            featurebench_eval_lf.main()
        assert exited.value.code == 0
        assert temporary.read_bytes() == expected
        assert saved.read_bytes() == expected
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
