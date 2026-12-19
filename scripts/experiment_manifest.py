"""Build and verify the immutable, committed Core-V1 experimental surface."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "core-v1-experiment-manifest/v1"
# Include every tracked file unless it is run evidence. This covers models,
# tests, CI, project metadata, architecture decisions and future additions.
EXCLUDED_PREFIXES = (".framework/runs/", ".framework/observer-runs/", "evaluation/runs/")


def git(root: Path, *args: str) -> bytes:
    result = subprocess.run(["git", *args], cwd=root, capture_output=True, check=True)
    return result.stdout.strip(b"\n\r")


def sha(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def committed_bytes(root: Path, relative: str) -> bytes:
    """Use Git blob bytes so CRLF checkout policy cannot change a baseline digest."""
    return subprocess.run(["git", "show", f"HEAD:{relative}"], cwd=root,
                          capture_output=True, check=True).stdout


def manifest_bytes(path: Path) -> str:
    return sha(path.read_bytes())


def build(root: Path = ROOT) -> dict:
    root = root.resolve(strict=True)
    if git(root, "status", "--porcelain"):
        raise RuntimeError("experimental manifest requires a clean working tree")
    head = git(root, "rev-parse", "--verify", "HEAD^{commit}").decode("ascii")
    names = git(root, "ls-files", "--cached", "-z").split(b"\0")
    files = {}
    for encoded in names:
        if not encoded:
            continue
        relative = encoded.decode("utf-8")
        if relative.startswith(EXCLUDED_PREFIXES):
            continue
        path = (root / relative).resolve(strict=True)
        if not path.is_relative_to(root) or not path.is_file():
            raise ValueError(f"unsafe tracked file: {relative}")
        files[relative] = sha(committed_bytes(root, relative))
    if not files or "AGENTS.md" not in files or "pyproject.toml" not in files:
        raise ValueError("required experimental source files are missing")
    return {"schema_version": SCHEMA, "framework_head": head,
            "scope": "all tracked files except protected and curated run evidence",
            "files": dict(sorted(files.items()))}


def validate(path: Path, *, root: Path = ROOT) -> dict:
    observed = json.loads(path.resolve(strict=True).read_text(encoding="utf-8"))
    expected = build(root)
    if observed != expected:
        raise ValueError("experimental manifest differs from the clean committed checkout")
    return observed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--verify", type=Path)
    args = parser.parse_args()
    if (args.output is None) == (args.verify is None):
        parser.error("choose exactly one of --output or --verify")
    if args.verify:
        validate(args.verify)
        print("MANIFEST_VERIFIED")
        return 0
    output = args.output.resolve()
    if output.exists():
        raise FileExistsError(output)
    value = build(ROOT)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, indent=2, ensure_ascii=False)
        stream.write("\n")
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
