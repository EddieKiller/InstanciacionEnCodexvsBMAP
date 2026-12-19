"""Install the frozen BMAD scaffold in a clean disposable application checkout."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import zipfile

HERE = Path(__file__).resolve().parent
ARCHIVE = HERE / "bmad/runtime.zip"
SHA256 = "4b77ebc6522bd20dbcd2ceb47f26aaf63fdd5685dcb9da13afe9d155c9073075"


def git(target, *args):
    return subprocess.check_output(["git", "-C", str(target), *args], text=True).strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", type=Path, required=True)
    parser.add_argument("--home", type=Path, required=True)
    args = parser.parse_args()
    target = args.target.resolve(strict=True)
    home = args.home.resolve()
    controller = HERE.parent
    if (home.exists() or home.is_relative_to(target) or home.is_relative_to(controller)
            or target.is_relative_to(controller)):
        parser.error("Use a disposable application and a new external CODEX_HOME")
    if Path(git(target, "rev-parse", "--show-toplevel")).resolve() != target or git(target, "status", "--porcelain"):
        parser.error("Expected the root of a clean Git checkout")
    if any((target / folder).exists() for folder in ("_bmad", ".agents", "_bmad-output")):
        parser.error("Existing project agent configuration overlaps this treatment")
    base = git(target, "rev-parse", "HEAD")
    if hashlib.sha256(ARCHIVE.read_bytes()).hexdigest() != SHA256:
        raise ValueError("BMAD archive digest mismatch")
    with zipfile.ZipFile(ARCHIVE) as archive:
        archive.extractall(target)
    # Give the workflow a clean starting commit. Use base for application identity
    # and scaffold_head as the parent of the participant's changes.
    git(target, "add", "--force", "--", ".agents", "_bmad")
    git(target, "-c", "user.name=Experiment setup", "-c", "user.email=setup@localhost",
        "-c", "commit.gpgsign=false", "commit", "-qm", "Install frozen BMAD treatment")
    home.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(HERE / "bmad/config.toml", home / "config.toml")
    print(json.dumps({"application_base": base, "scaffold_head": git(target, "rev-parse", "HEAD"),
                      "codex_home": str(home), "package_sha256": SHA256}))


if __name__ == "__main__":
    main()
