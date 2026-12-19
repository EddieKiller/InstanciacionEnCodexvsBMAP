import pytest

from core_v1.artifact_registry import ArtifactRegistry, validate_role_output


def test_publication_revision_semantics(tmp_path):
    r=ArtifactRegistry(tmp_path/"artifacts.jsonl")
    a=r.publish(artifact_id="A:Specification:F1",artifact_type="Specification",ref="spec.md",
                digest="sha256:1",logical_producer_agent_id="D1",logical_producer_role="decomposer")
    b=r.publish(artifact_id="A:Specification:F1",artifact_type="Specification",ref="spec.md",
                digest="sha256:1",logical_producer_agent_id="D1",logical_producer_role="decomposer")
    c=r.publish(artifact_id="A:Specification:F1",artifact_type="Specification",ref="spec.md",
                digest="sha256:2",logical_producer_agent_id="D1",logical_producer_role="decomposer")
    assert (a.revision,b.revision,c.revision)==(1,1,2)
    assert len(r.revisions("A:Specification:F1"))==2

def test_external_codebase_may_omit_logical_producer(tmp_path):
    registry = ArtifactRegistry(tmp_path / "artifacts.jsonl")
    codebase = registry.publish(
        artifact_id="A:Codebase:R1",
        artifact_type="Codebase",
        ref="git:owner/repo@abc1234",
        digest="sha256:codebase",
    )
    assert codebase.revision == 1
    assert codebase.logical_producer_agent_id is None
    assert codebase.logical_producer_role is None


def test_non_external_artifact_requires_logical_producer(tmp_path):
    registry = ArtifactRegistry(tmp_path / "artifacts.jsonl")
    with pytest.raises(ValueError, match="only external Codebase"):
        registry.publish(
            artifact_id="A:Specification:F1",
            artifact_type="Specification",
            ref="spec.md",
            digest="sha256:spec",
        )


def test_role_output_allowlist_accepts_declared_outputs():
    validate_role_output("architect", "TechnicalPlan")
    validate_role_output("explorer", "SystemMap")


def test_role_output_allowlist_rejects_architect_system_map():
    with pytest.raises(ValueError, match="cannot publish"):
        validate_role_output("architect", "SystemMap")


def test_registry_rejects_unauthorized_role_output(tmp_path):
    registry = ArtifactRegistry(tmp_path / "artifacts.jsonl")
    with pytest.raises(ValueError, match="cannot publish"):
        registry.publish(
            artifact_id="A:SystemMap:bad",
            artifact_type="SystemMap",
            ref="system-map.md",
            digest="sha256:bad",
            logical_producer_agent_id="A:ARCH",
            logical_producer_role="architect",
        )

