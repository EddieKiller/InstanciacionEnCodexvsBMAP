"""Trusted FeatureBench 0.3.0 Level 1 inference workspace preparation.

Only sanitized identities leave this module. The official row, mask patch and
test identifiers remain in this process and the disposable Docker container.
"""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import io
import inspect
import json
import logging
import os
from pathlib import Path, PurePosixPath
import shlex
import subprocess
import tarfile
import tempfile
from unittest.mock import patch

from core_v1.featurebench import load_task_descriptor
from experiment_isolation import agent_env, benchmark_env, private_cache_root, require_outside

ROOT = Path(__file__).resolve().parents[1]
DATASET_COMMIT = "76b4a4566e04f4bcc13c35125d4f301791efa736"
PREPARATION_VERSION = "featurebench-0.3.0-infer-level1-lf-v1"


def _git(repo: Path, *args: str) -> str:
    result = subprocess.run(["git", "-c", "core.longpaths=true", *args],
                            cwd=repo, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(f"prepared Git verification failed: {' '.join(args)}")
    return result.stdout.strip()


def sha(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def _copy_mask_to_linux(container, source: Path, destination: str) -> None:
    """Keep the official infer path POSIX on a Windows host."""
    path = PurePosixPath(destination)
    if not source.is_file() or not path.is_absolute() or path.parent != PurePosixPath("/tmp"):
        raise ValueError("unexpected FeatureBench mask transfer")
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w") as archive:
        archive.add(source, arcname=path.name)
    status, _ = container.exec_run(["mkdir", "-p", "/tmp"])
    if status != 0 or not container.put_archive("/tmp", stream.getvalue()):
        raise RuntimeError("cannot copy LF mask patch into Linux container")


def _evaluator_prepatch_tree(cm, image_name: str, instance, repository: str) -> str:
    """Verify the official eval setup only; never apply a prediction or run tests."""
    from featurebench.environment_fixes import apply_environment_fixes
    from featurebench.harness.runtime import _normalize_patch_content
    from featurebench.utils.identifiers import testbed_test_file

    container = cm.create_container(image_name,
                                    docker_runtime_config=instance.get_docker_runtime_config())
    try:
        def run(command: str) -> str:
            status, output = cm.exec_command(container, command)
            if status != 0:
                raise RuntimeError("official evaluator prepatch preparation failed")
            return output.strip()

        run("source /opt/miniconda3/etc/profile.d/conda.sh && "
            "conda activate testbed && rm -rf /testbed/* && cp -r /root/my_repo/* /testbed/")
        if instance.patch and instance.patch.strip():
            with tempfile.NamedTemporaryFile(mode="w", suffix=".patch", encoding="utf-8",
                                             newline="\n", delete=False) as stream:
                stream.write(_normalize_patch_content(instance.patch))
                path = Path(stream.name)
            try:
                _copy_mask_to_linux(container, path, "/tmp/mask_patch.diff")
                run("cd /testbed && git apply --whitespace=fix /tmp/mask_patch.diff")
            finally:
                path.unlink(missing_ok=True)
                run("rm -f -- /tmp/mask_patch.diff")
        for test_id in instance.fail_to_pass or []:
            run("rm -f -- " + shlex.quote(testbed_test_file(test_id)))
        if not apply_environment_fixes(repository, lambda command: cm.exec_command(container, command),
                                       logging.getLogger(__name__)):
            raise RuntimeError("official evaluator environment fix failed")
        run('cd /testbed && rm -rf .git && git init && '
            'git config user.email "fb@bench.com" && git config user.name "FeatureBench" && '
            'git add -A && git commit -m "Initial commit for FeatureBench evaluation" --allow-empty')
        tree = run("cd /testbed && git rev-parse HEAD^{tree}")
        if len(tree) != 40:
            raise ValueError("evaluator prepatch tree is invalid")
        return tree
    finally:
        cm.stop_container(container, force=True)


@contextmanager
def _lf_named_temporary_files():
    """Keep the official infer code; suppress Windows text-mode CRLF conversion."""
    import featurebench.infer.runtime as runtime

    original = runtime.tempfile.NamedTemporaryFile

    def lf_file(*args, **kwargs):
        mode = kwargs.get("mode", args[0] if args else "w+b")
        if "b" not in mode:
            kwargs.setdefault("encoding", "utf-8")
            kwargs.setdefault("newline", "\n")
        return original(*args, **kwargs)

    with patch.object(runtime.tempfile, "NamedTemporaryFile", lf_file):
        yield


def _extract_prepared(container, target: Path) -> dict[str, bool]:
    """Copy only the prepared /testbed tree; reject links and path escapes."""
    if target.exists():
        raise FileExistsError("prepared target must be new")
    target.mkdir(parents=True)
    executable: dict[str, bool] = {}
    with tempfile.SpooledTemporaryFile(max_size=16 * 1024 * 1024) as stream:
        chunks, _ = container.get_archive("/testbed")
        for chunk in chunks:
            stream.write(chunk)
        stream.seek(0)
        with tarfile.open(fileobj=stream, mode="r:") as archive:
            for item in archive:
                parts = PurePosixPath(item.name).parts
                if not parts or parts[0] != "testbed":
                    raise ValueError("unexpected Docker archive root")
                relative = parts[1:]
                if not relative or relative[0] == ".git":
                    continue
                if any(part in {"", ".", ".."} or ":" in part for part in relative):
                    raise ValueError("unsafe prepared archive member")
                destination = target.joinpath(*relative)
                if not destination.resolve().is_relative_to(target.resolve()):
                    raise ValueError("prepared archive escapes target")
                if item.isdir():
                    destination.mkdir(parents=True, exist_ok=True)
                elif item.isfile():
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    source = archive.extractfile(item)
                    if source is None:
                        raise ValueError("prepared archive file has no bytes")
                    with destination.open("xb") as output:
                        while data := source.read(1024 * 1024):
                            output.write(data)
                    executable[Path(*relative).as_posix()] = bool(item.mode & 0o111)
                else:
                    raise ValueError("prepared archive contains a link or special file")
    if not executable:
        raise ValueError("prepared archive is empty")
    return executable


def _fresh_git(target: Path, executable: dict[str, bool], expected_tree: str) -> tuple[str, str]:
    _git(target, "init")
    _git(target, "config", "core.autocrlf", "false")
    _git(target, "config", "core.longpaths", "true")
    _git(target, "config", "core.filemode", "false")
    _git(target, "config", "user.name", "FeatureBench")
    _git(target, "config", "user.email", "fb@bench.com")
    _git(target, "add", "-A")
    tracked = set(_git(target, "ls-files", "-z").split("\0"))
    for relative, is_executable in executable.items():
        if is_executable and relative in tracked:
            _git(target, "update-index", "--chmod=+x", "--", relative)
    tree = _git(target, "write-tree")
    if tree != expected_tree:
        raise ValueError("Windows prepared tree differs from official Linux tree")
    _git(target, "commit", "--allow-empty", "-m", "Initial commit for Core-V1 prepared FeatureBench workspace")
    head = _git(target, "rev-parse", "HEAD")
    if (_git(target, "status", "--porcelain") or _git(target, "rev-list", "--count", "HEAD") != "1"
            or _git(target, "remote")):
        raise ValueError("prepared workspace is dirty or retains source history")
    return head, tree


def verify_preparation(run_id: str, target: Path, *, root: Path = ROOT,
                       require_clean: bool = True) -> dict:
    location = root / "evaluation" / "featurebench" / "inputs" / run_id
    path = location / "preparation.json"
    digest_path = location / "preparation.sha256"
    if not path.is_file() or not digest_path.is_file() or sha(path) != digest_path.read_text(encoding="ascii").strip():
        raise ValueError("prepared workspace manifest is missing or changed")
    record = json.loads(path.read_text(encoding="utf-8"))
    task = load_task_descriptor(location / "task.json")
    if target.resolve().is_relative_to(root.resolve()) or target.resolve().is_relative_to(private_cache_root()):
        raise ValueError("prepared target overlaps framework or private cache")
    if (record.get("run_id") != run_id or record.get("instance_id") != task.instance_id
            or record.get("source_base_sha") != task.base_sha
            or record.get("dataset_commit") != DATASET_COMMIT
            or record.get("featurebench_version") != "0.3.0"
            or record.get("preparation_version") != PREPARATION_VERSION
            or record.get("target_repo") != str(target.resolve())
            or record.get("task_sha256") != sha(location / "task.md")
            or record.get("prepared_base_sha") != _git(target, "rev-parse", "HEAD")
            or record.get("prepared_tree_sha") != _git(target, "rev-parse", "HEAD^{tree}")
            or record.get("official_linux_tree_sha") != record.get("prepared_tree_sha")
            or (record.get("evaluator_prepatch_tree_sha") is not None
                and record["evaluator_prepatch_tree_sha"] != record.get("prepared_tree_sha"))
            or record.get("source_history_absent") is not True
            or record.get("hidden_test_paths_absent") is not True
            or (require_clean and _git(target, "status", "--porcelain"))
            or _git(target, "rev-list", "--count", "HEAD") != "1"
            or _git(target, "remote")):
        raise ValueError("prepared workspace identity or cleanliness mismatch")
    if record["source_base_sha"] == record["prepared_base_sha"]:
        raise ValueError("prepared workspace retained the source commit")
    if record.get("infer_runtime_sha256") or record.get("harness_runtime_sha256"):
        from featurebench.infer.runtime import RuntimeHandler
        from featurebench.harness import runtime as harness_runtime
        if (record.get("infer_runtime_sha256") != sha(Path(inspect.getfile(RuntimeHandler)))
                or record.get("harness_runtime_sha256") != sha(Path(inspect.getfile(harness_runtime)))):
            raise ValueError("FeatureBench preparation or evaluator implementation changed")
    old_object = subprocess.run(["git", "cat-file", "-e", record["source_base_sha"]],
                                cwd=target, capture_output=True)
    if old_object.returncode == 0:
        raise ValueError("prepared workspace can recover the original source commit")
    return {**record, "preparation_manifest_sha256": sha(path)}


def prepare(run_id: str, target: Path, *, root: Path = ROOT) -> dict:
    from importlib.metadata import version

    target = target.resolve()
    location = root / "evaluation" / "featurebench" / "inputs" / run_id
    if target.exists() or (location / "preparation.json").exists():
        raise FileExistsError("preparation requires a new target and no existing manifest")
    cache = private_cache_root()
    protected = [root.resolve(), cache, Path(agent_env(run_id, os.environ)["HF_HOME"]).resolve()]
    if os.environ.get("CODEX_HOME"):
        protected.append(Path(os.environ["CODEX_HOME"]).resolve())
    if any(target == path or target.is_relative_to(path) or path.is_relative_to(target)
           for path in protected):
        raise ValueError("prepared target overlaps a protected directory")
    surfaces = [root, target]
    if os.environ.get("CODEX_HOME"):
        surfaces.append(Path(os.environ["CODEX_HOME"]))
    require_outside(cache, *surfaces)
    if version("featurebench") != "0.3.0":
        raise ValueError("FeatureBench 0.3.0 is required")
    task = load_task_descriptor(location / "task.json")
    os.environ.update(benchmark_env(cache, os.environ))
    from datasets import load_dataset
    from featurebench.infer.container import ContainerManager
    from featurebench.infer.models import TaskInstance
    from featurebench.infer.runtime import RuntimeHandler
    from featurebench.harness import runtime as harness_runtime
    from featurebench.utils.docker_images import normalize_image_name
    from featurebench.utils.identifiers import testbed_test_file
    dataset = load_dataset("LiberCoders/FeatureBench", split="full", revision=DATASET_COMMIT)
    if not dataset.cache_files or any(
        DATASET_COMMIT not in entry.get("filename", "")
        or not Path(entry["filename"]).resolve().is_relative_to(cache)
        for entry in dataset.cache_files
    ):
        raise ValueError("official dataset revision cannot be proven")
    matches = [row for row in dataset if row["instance_id"] == task.instance_id]
    if len(matches) != 1:
        raise ValueError("official instance is missing or duplicated")
    row = matches[0]
    # FeatureBench's DatasetLoader derives this field from the instance suffix;
    # the published Hugging Face row has no ``level`` column.
    if not task.instance_id.endswith(".lv1"):
        raise ValueError("selected task is not an official Level 1 instance")
    instance = TaskInstance.from_dict({**row, "level": 1})
    if (instance.level != 1 or row.get("repo") != task.repository
            or row.get("base_commit") != task.base_sha
            or instance.problem_statement != task.problem_statement):
        raise ValueError("official Level 1 instance differs from staged descriptor")
    image_name = normalize_image_name(instance.image_name)
    cm = ContainerManager(logger=logging.getLogger(__name__))
    if not cm.pull_image(image_name):
        raise RuntimeError("official image unavailable")
    image = cm.client.images.get(image_name)
    image_digest = image.id
    container = cm.create_container(image_name,
                                    docker_runtime_config=instance.get_docker_runtime_config())
    try:
        cm.copy_to_container = _copy_mask_to_linux
        with tempfile.TemporaryDirectory(prefix="core-v1-fb-prep-") as private:
            log_path = Path(private) / "infer-preparation.log"
            with _lf_named_temporary_files():
                success = RuntimeHandler(cm).initialize_runtime(container, instance, log_path, white_box=False)
            if not success:
                raise RuntimeError("official FeatureBench infer preparation failed")
        status, linux_tree = cm.exec_command(container, "cd /testbed && git rev-parse HEAD^{tree}")
        if status != 0 or len(linux_tree.strip()) != 40:
            raise RuntimeError("official prepared tree unavailable")
        expected_tree = linux_tree.strip()
        executable = _extract_prepared(container, target)
        for test_id in instance.fail_to_pass or []:
            test_path = PurePosixPath(testbed_test_file(test_id))
            if test_path.parts[:2] != ("/", "testbed") or ".." in test_path.parts:
                raise ValueError("official hidden test path escapes prepared workspace")
            if target.joinpath(*test_path.parts[2:]).exists():
                raise ValueError("hidden test file remains in prepared workspace")
    finally:
        cm.stop_container(container, force=True)
    head, tree = _fresh_git(target, executable, expected_tree)
    evaluator_tree = _evaluator_prepatch_tree(cm, image_name, instance, task.repository)
    if evaluator_tree != tree:
        raise ValueError("official evaluator prepatch tree differs from inference prepared tree")
    record = {
        "run_id": run_id, "instance_id": task.instance_id, "repository": task.repository,
        "source_base_sha": task.base_sha, "prepared_base_sha": head,
        "prepared_tree_sha": tree, "official_linux_tree_sha": expected_tree,
        "evaluator_prepatch_tree_sha": evaluator_tree,
        "dataset_commit": DATASET_COMMIT, "dataset_split": "full",
        "image_name": image_name, "image_digest": image_digest,
        "featurebench_version": "0.3.0", "preparation_version": PREPARATION_VERSION,
        "infer_runtime_sha256": sha(Path(inspect.getfile(RuntimeHandler))),
        "harness_runtime_sha256": sha(Path(inspect.getfile(harness_runtime))),
        "task_sha256": sha(location / "task.md"), "target_repo": str(target),
        "source_history_absent": True, "hidden_test_paths_absent": True,
        "tree_equal": True, "workspace_clean": True,
    }
    path = location / "preparation.json"
    path.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (location / "preparation.sha256").write_text(sha(path) + "\n", encoding="ascii")
    return verify_preparation(run_id, target, root=root)
