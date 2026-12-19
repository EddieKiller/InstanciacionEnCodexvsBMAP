from __future__ import annotations

from .events import FrameworkEventStore
from .models import ArtifactRef


def observe_role_artifact_input(
    events: FrameworkEventStore,
    *,
    role: str,
    agent_id: str,
    artifact: ArtifactRef,
    source_kind: str,
    evidence_ref: str | None = None,
    thread_id: str | None = None,
    turn_id: str | None = None,
    observed_consumption: bool = False,
    observation_method: str | None = None,
) -> None:
    """Record declared input presentation separately from observed consumption.

    An agent's thread start proves it was dispatched, not that it read an
    Artifact. Only callers with independent read/use evidence should set
    observed_consumption=True.
    """
    if not role or not agent_id:
        raise ValueError("role and agent_id are required")
    if source_kind not in {
        "HANDOFF",
        "CONTEXT",
        "WORKSPACE",
        "ARTIFACT_REGISTRY",
        "PRIOR_ROLE_OUTPUT",
    }:
        raise ValueError(f"unsupported source_kind: {source_kind}")
    if observed_consumption and (
        not evidence_ref
        or observation_method not in {
            "NATIVE_CHILD_INPUT_EXACT_ARTIFACT",
            "NATIVE_CHILD_INPUT_SPEC_LINE_EDGE_EQUIVALENT",
            "NATIVE_COMPLETED_ARTIFACT_READ",
            "NATIVE_COMPLETED_REPOSITORY_READ",
        }
    ):
        raise ValueError(
            "observed consumption requires an attributed native proof"
        )
    events.append(
        (
            "ROLE_ARTIFACT_INPUT_OBSERVED"
            if observed_consumption
            else "ROLE_ARTIFACT_INPUT_PRESENTED"
        ),
        layer="semantic",
        evidence_ref=evidence_ref,
        role=role,
        agent_id=agent_id,
        artifact_id=artifact.artifact_id,
        artifact_type=artifact.artifact_type,
        revision=artifact.revision,
        source_kind=source_kind,
        thread_id=thread_id,
        turn_id=turn_id,
        observation_method=observation_method,
    )


def observe_changeset_reconstructibility(
    events: FrameworkEventStore,
    *,
    artifact: ArtifactRef,
    base_sha: str,
    expected_digest: str,
    reconstructed_digest: str,
    status: str,
    evidence_ref: str,
) -> None:
    """Persist passive evidence from an attempted ChangeSet reconstruction."""
    if artifact.artifact_type != "ChangeSet":
        raise ValueError("artifact must be a ChangeSet")
    if status not in {"PASS", "FAIL"}:
        raise ValueError("status must be PASS or FAIL")
    if not all(
        (base_sha, expected_digest, reconstructed_digest, evidence_ref)
    ):
        raise ValueError("reconstruction evidence fields are required")
    events.append(
        "CHANGESET_RECONSTRUCTIBILITY_VALIDATED",
        layer="semantic",
        evidence_ref=evidence_ref,
        artifact=artifact.to_dict(),
        base_sha=base_sha,
        expected_digest=expected_digest,
        reconstructed_digest=reconstructed_digest,
        status=status,
    )


def observe_security_audit_result(
    events: FrameworkEventStore,
    *,
    change_set: ArtifactRef,
    security_report: ArtifactRef,
    critical_unmitigated: bool,
    evidence_ref: str,
) -> None:
    """Persist the structured risk outcome needed for critical analysis."""
    if change_set.artifact_type != "ChangeSet":
        raise ValueError("change_set must be a ChangeSet")
    if security_report.artifact_type != "SecurityReport":
        raise ValueError("security_report must be a SecurityReport")
    if not evidence_ref:
        raise ValueError("evidence_ref is required")
    events.append(
        "SECURITY_AUDIT_RECORDED",
        layer="semantic",
        evidence_ref=evidence_ref,
        change_set=change_set.to_dict(),
        security_report=security_report.to_dict(),
        critical_unmitigated=critical_unmitigated,
    )


def observe_verifier_source_assessment(
    events: FrameworkEventStore,
    *,
    change_set: ArtifactRef,
    agent_id: str,
    thread_id: str,
    turn_id: str | None,
    proof,
) -> None:
    """Supplementary observability; not an INPUT contract or C1-C9 gate."""
    if change_set.artifact_type != "ChangeSet" or not agent_id or not thread_id:
        raise ValueError("source assessment requires ChangeSet and Verifier identity")
    events.append(
        "VERIFIER_SOURCE_CONTENT_ASSESSED",
        layer="semantic",
        evidence_ref=proof.evidence_ref if proof else None,
        status="SATISFIED" if proof else "NOT_OBSERVABLE",
        role="verifier",
        agent_id=agent_id,
        thread_id=thread_id,
        turn_id=turn_id,
        change_set=change_set.to_dict(),
        source_path=proof.source_path if proof else None,
        observation_method=(
            "NATIVE_VERIFIER_FULL_SOURCE_READ" if proof else None
        ),
    )
