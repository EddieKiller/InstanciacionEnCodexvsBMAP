from __future__ import annotations

from pathlib import Path

from .events import FrameworkEventStore
from .models import ArtifactRecord, ArtifactType
from .storage import append_jsonl, read_jsonl


ROLE_OUTPUT_ALLOWLIST = {
    "decomposer": {"Specification", "TaskList"},
    "explorer": {"SystemMap"},
    "architect": {"TechnicalPlan"},
    "implementer": {"ChangeSet"},
    "verifier": {"TestSuite", "ExecutionTrace"},
    "securityauditor": {"SecurityReport"},
}


def validate_role_output(role: str | None, artifact_type: str) -> None:
    """Validate declared role outputs while leaving unknown roles observable."""
    if role is None:
        return
    allowed = ROLE_OUTPUT_ALLOWLIST.get(role.lower())
    if allowed is not None and artifact_type not in allowed:
        raise ValueError(f"role {role!r} cannot publish Artifact output {artifact_type!r}")


class ArtifactRegistry:
    def __init__(self, path: str | Path, *, event_store: FrameworkEventStore | None = None) -> None:
        self.path = Path(path)
        self.event_store = event_store

    def all(self) -> list[ArtifactRecord]:
        return [ArtifactRecord(**row) for row in read_jsonl(self.path)]

    def revisions(self, artifact_id: str) -> list[ArtifactRecord]:
        return [x for x in self.all() if x.artifact_id == artifact_id]

    def latest(self, artifact_id: str) -> ArtifactRecord | None:
        rows = self.revisions(artifact_id)
        return max(rows, key=lambda x: x.revision) if rows else None

    def publish(self, *, artifact_id: str, artifact_type: str, ref: str, digest: str,
                logical_producer_agent_id: str | None = None,
                logical_producer_role: str | None = None,
                explicit_republication: bool = True) -> ArtifactRecord:
        ArtifactType(artifact_type)
        validate_role_output(logical_producer_role, artifact_type)
        latest = self.latest(artifact_id)
        if latest is not None:
            if latest.artifact_type != artifact_type:
                raise ValueError("artifact_type cannot change for an existing artifact_id")
            if latest.digest == digest:
                return latest
            if not explicit_republication:
                raise ValueError("material change requires explicit republication")
            revision = latest.revision + 1
        else:
            revision = 1
        record = ArtifactRecord(artifact_id, artifact_type, revision, ref, digest,
                                logical_producer_agent_id, logical_producer_role)
        append_jsonl(self.path, record.to_dict())
        if self.event_store:
            self.event_store.append("ARTIFACT_PUBLISHED", layer="semantic", artifact=record.to_dict())
        return record
