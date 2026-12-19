from core_v1.run import RunWorkspace


def test_run_initialization_registers_external_codebase(tmp_path):
    workspace = RunWorkspace(tmp_path, "R1")
    workspace.initialize(
        {
            "run_id": "R1",
            "repository": "owner/repository",
            "base_sha": "abcdef1234567",
        }
    )

    codebase = workspace.artifacts.latest("A:Codebase:R1")

    assert codebase is not None
    assert codebase.artifact_type == "Codebase"
    assert codebase.revision == 1
    assert codebase.ref == "git:owner/repository@abcdef1234567"
    assert codebase.logical_producer_agent_id is None
    assert codebase.logical_producer_role is None
