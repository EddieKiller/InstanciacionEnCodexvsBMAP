"""Keep benchmark preparation paths out of the native agent runtime."""
from __future__ import annotations

import os
from pathlib import Path


def private_cache_root() -> Path:
    selected = os.environ.get("CORE_V1_BENCH_CACHE_ROOT")
    base = Path(selected) if selected else (
        Path(os.environ.get("LOCALAPPDATA", str(Path.home() / ".cache")))
        / "core-v1-featurebench-private"
    )
    return base.expanduser().resolve()


def require_no_known_hidden_copies(active_cache: Path) -> None:
    """Block agent startup while known local FeatureBench dataset copies remain."""
    local = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / ".cache")))
    candidates = [active_cache, Path.home() / ".cache" / "huggingface",
                  local / "huggingface", local / "core-v1-featurebench-private",
                  *local.glob("core-v1-*cache*")]
    seen: set[Path] = set()
    for root in candidates:
        root = root.resolve()
        if root in seen or not root.is_dir():
            continue
        seen.add(root)
        if root == active_cache.resolve():
            if any(root.iterdir()):
                raise ValueError("active private preparation cache is not empty")
            continue
        files = root.rglob("*")
        if any(path.is_file() and path.suffix.lower() in {".arrow", ".parquet"}
               and ("featurebench" in str(path).lower().replace("_", "")
                    or root.name.lower().startswith("core-v1-"))
               for path in files):
            raise ValueError(f"known FeatureBench dataset cache remains: {root}")


def require_outside(cache: Path, *surfaces: Path) -> None:
    cache = cache.resolve()
    for surface in surfaces:
        surface = surface.resolve()
        if cache == surface or cache.is_relative_to(surface) or surface.is_relative_to(cache):
            raise ValueError("benchmark cache overlaps an agent-accessible surface")


def benchmark_env(cache: Path, source: dict[str, str]) -> dict[str, str]:
    env = dict(source)
    env["HF_HOME"] = str(cache)
    env["HF_DATASETS_CACHE"] = str(cache / "datasets")
    env["HF_HUB_CACHE"] = str(cache / "hub")
    return env


def agent_env(run_id: str, source: dict[str, str]) -> dict[str, str]:
    env = dict(source)
    for key in list(env):
        if key.upper().startswith("HF_") or key.upper() in {
            "HUGGING_FACE_HUB_TOKEN", "HUGGINGFACE_HUB_TOKEN", "CORE_V1_BENCH_CACHE_ROOT"
        }:
            env.pop(key)
    empty = Path(env.get("LOCALAPPDATA", str(Path.home() / ".cache"))) / "core-v1-agent-empty-cache" / run_id
    env.update(benchmark_env(empty, env))
    env["HF_HUB_OFFLINE"] = "1"
    env["HF_DATASETS_OFFLINE"] = "1"
    return env
