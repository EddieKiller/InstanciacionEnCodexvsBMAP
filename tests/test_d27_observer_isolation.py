from pathlib import Path

from core_v1.run import RunWorkspace


def test_d27_primary_observer_paths_are_outside_agent_publication_root(tmp_path: Path) -> None:
    workspace = RunWorkspace(tmp_path, "D27")

    assert workspace.publication_dir == workspace.run_dir
    assert workspace.raw_events_path.parent == workspace.observer_dir
    assert workspace.manifest_path.parent == workspace.observer_dir
    assert workspace.status_path.parent == workspace.observer_dir
    assert workspace.provisioning_path.parent == workspace.observer_dir
    assert not workspace.observer_dir.is_relative_to(workspace.publication_dir)
    assert workspace.framework_events_path.parent == workspace.publication_dir
    assert workspace.artifacts_path.parent == workspace.publication_dir
    assert workspace.bindings_path.parent == workspace.publication_dir
