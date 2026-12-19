"""Run unmodified FeatureBench 0.3.0 CLI with LF text tempfiles on Windows."""
from __future__ import annotations

import builtins
from importlib.metadata import version
from pathlib import Path
import tempfile


def main() -> None:
    if version("featurebench") != "0.3.0":
        raise RuntimeError("FeatureBench 0.3.0 required for LF adapter")
    original = tempfile.NamedTemporaryFile

    def lf_file(*args, **kwargs):
        mode = kwargs.get("mode", args[0] if args else "w+b")
        if "b" not in mode:
            kwargs.setdefault("encoding", "utf-8")
            kwargs.setdefault("newline", "\n")
        return original(*args, **kwargs)

    from featurebench.harness import run_evaluation
    original_open = run_evaluation.__dict__.get("open")

    def lf_patch_open(file, mode="r", *args, **kwargs):
        if "w" in mode and "b" not in mode and Path(file).name == "patch.diff":
            kwargs.setdefault("newline", "\n")
        return builtins.open(file, mode, *args, **kwargs)

    tempfile.NamedTemporaryFile = lf_file
    run_evaluation.open = lf_patch_open
    try:
        from featurebench.cli import main as featurebench_main
        raise SystemExit(featurebench_main())
    finally:
        tempfile.NamedTemporaryFile = original
        if original_open is None:
            del run_evaluation.open
        else:
            run_evaluation.open = original_open


if __name__ == "__main__":
    main()
