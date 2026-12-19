from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import Enum
from typing import Any


class ArtifactType(str, Enum):
    SPECIFICATION="Specification"; CODEBASE="Codebase"; SYSTEM_MAP="SystemMap"
    TECHNICAL_PLAN="TechnicalPlan"; CHANGE_SET="ChangeSet"; TEST_SUITE="TestSuite"
    TASK_LIST="TaskList"; SECURITY_REPORT="SecurityReport"; EXECUTION_TRACE="ExecutionTrace"


class HandoffIntent(str, Enum):
    DELEGATE_TASK="DELEGATE_TASK"; PROVIDE_RESULT="PROVIDE_RESULT"
    PROVIDE_FEEDBACK="PROVIDE_FEEDBACK"; REQUEST_INFO="REQUEST_INFO"


class HandoffStatus(str, Enum):
    PENDING="PENDING"; ACCEPTED="ACCEPTED"; REJECTED="REJECTED"; COMPLETED="COMPLETED"; FAILED="FAILED"


class GateStatus(str, Enum):
    PENDING="PENDING"; APPROVED="APPROVED"; REJECTED="REJECTED"


class ObligationState(str, Enum):
    SATISFIED="SATISFIED"; VIOLATED="VIOLATED"; NOT_OBSERVABLE="NOT_OBSERVABLE"; NOT_APPLICABLE="NOT_APPLICABLE"


@dataclass(frozen=True)
class ArtifactRef:
    artifact_id: str
    artifact_type: str
    revision: int
    def __post_init__(self) -> None:
        if not self.artifact_id: raise ValueError("artifact_id is required")
        ArtifactType(self.artifact_type)
        if self.revision < 1: raise ValueError("revision must be >= 1")
    def to_dict(self) -> dict[str, Any]: return asdict(self)


@dataclass(frozen=True)
class ArtifactRecord:
    artifact_id: str; artifact_type: str; revision: int; ref: str; digest: str
    logical_producer_agent_id: str | None
    logical_producer_role: str | None
    def __post_init__(self) -> None:
        ArtifactRef(self.artifact_id, self.artifact_type, self.revision)
        if not self.ref or not self.digest:
            raise ValueError("ref and digest are required")
        producer_fields = (
            self.logical_producer_agent_id,
            self.logical_producer_role,
        )
        if (producer_fields[0] is None) != (producer_fields[1] is None):
            raise ValueError("logical producer identity must be fully specified or fully absent")
        if producer_fields == (None, None) and self.artifact_type != "Codebase":
            raise ValueError("only external Codebase artifacts may omit logical producer identity")
    def to_dict(self) -> dict[str, Any]: return asdict(self)
    def as_ref(self) -> ArtifactRef: return ArtifactRef(self.artifact_id,self.artifact_type,self.revision)


@dataclass(frozen=True)
class ParticipantRef:
    agent_id: str | None
    role: str
    def __post_init__(self) -> None:
        if not self.role: raise ValueError("role is required")
    def to_dict(self) -> dict[str, Any]: return asdict(self)


@dataclass(frozen=True)
class ThreadBinding:
    thread_id: str; session_id: str | None; agent_id: str; role_profile_id: str
    parent_thread_id: str | None; spawn_call_id: str | None; bound_at: str
    closed_at: str | None; evidence_ref: str | None
    def to_dict(self) -> dict[str, Any]: return asdict(self)
