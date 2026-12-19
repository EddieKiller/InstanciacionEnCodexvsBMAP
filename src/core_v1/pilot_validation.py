from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any

from .event_normalizer import CodexEventNormalizer
from .input_observability import (
    completed_child_input_texts, observe_artifact_input,
    repository_workspace_bindings,
)
from .models import ArtifactRecord
from .validation import SchemaSet


EXPECTED_OBLIGATIONS = {
    "stage": {f"ST{i:02}" for i in range(1, 11)},
    "handoff": {f"CH{i:02}" for i in range(1, 10)},
    "artifact": {f"CA{i:02}" for i in range(1, 16)},
    "gate": {f"CG{i:02}" for i in range(1, 10)},
    "contract": {"CC01", "CC02"},
}
CRITICAL_IDS = {f"CV{i:02}" for i in range(1, 7)}
STATES = {"SATISFIED", "VIOLATED", "NOT_OBSERVABLE", "NOT_APPLICABLE"}


def _schema_ok(schemas: SchemaSet, name: str, data: Any) -> bool:
    try:
        schemas.validate(name, data)
        return True
    except (ValueError, TypeError, OSError):
        return False


def _ref_key(ref: Any) -> tuple[Any, Any, Any]:
    if not isinstance(ref, dict):
        return (None, None, None)
    return (ref.get("artifact_id"), ref.get("revision"), ref.get("artifact_type"))


def observed_inputs_have_native_proofs(
    *,
    events: list[dict[str, Any]],
    raw: list[dict[str, Any]],
    artifacts: list[dict[str, Any]],
    manifest: dict[str, Any],
    framework_root: Path,
    bindings: dict[str, dict[str, Any]],
) -> bool:
    """Recompute INPUT evidence from persisted raw RPC/command records.

    A semantic ROLE_ARTIFACT_INPUT_OBSERVED alone is not proof. Never
    accept a forged method flag, an unrelated thread/turn, or stale
    Artifact content as evidence for C4 / C6.
    """
    observed = [
        event for event in events
        if event.get("event") == "ROLE_ARTIFACT_INPUT_OBSERVED"
    ]
    if not observed:
        return True
    index = {
        (artifact.get("artifact_id"), artifact.get("revision")): artifact
        for artifact in artifacts if isinstance(artifact, dict)
    }
    raw_by_ref = {
        row.get("evidence_ref"): row
        for row in raw
        if isinstance(row.get("evidence_ref"), str)
    }
    target = manifest.get("target_repo_path")
    target_repo = Path(target) if isinstance(target, str) and target else None
    for event in observed:
        thread_id, turn_id = event.get("thread_id"), event.get("turn_id")
        ref = event.get("evidence_ref")
        method = event.get("observation_method")
        if (
            not isinstance(thread_id, str) or not isinstance(turn_id, str)
            or not isinstance(ref, str)
            or method not in {
                "NATIVE_CHILD_INPUT_EXACT_ARTIFACT",
                "NATIVE_CHILD_INPUT_SPEC_LINE_EDGE_EQUIVALENT",
                "NATIVE_COMPLETED_REPOSITORY_READ",
                "NATIVE_COMPLETED_ARTIFACT_READ",
            }
        ):
            return False
        binding = bindings.get(thread_id)
        if (
            not binding
            or binding.get("agent_id") != event.get("agent_id")
            or binding.get("role_profile_id") != event.get("role")
        ):
            return False
        artifact_row = index.get((event.get("artifact_id"), event.get("revision")))
        if (
            not isinstance(artifact_row, dict)
            or artifact_row.get("artifact_type") != event.get("artifact_type")
        ):
            return False
        try:
            artifact = ArtifactRecord(**artifact_row)
        except (ValueError, TypeError):
            return False
        raw_event = raw_by_ref.get(ref)
        if (
            not isinstance(raw_event, dict)
            or raw_event.get("direction") != "server_to_client"
        ):
            return False
        payload = raw_event.get("payload")
        if not isinstance(payload, dict):
            return False

        texts: tuple[str, ...] = ()
        runtime_events = []
        if method in {
            "NATIVE_CHILD_INPUT_EXACT_ARTIFACT",
            "NATIVE_CHILD_INPUT_SPEC_LINE_EDGE_EQUIVALENT",
        }:
            result = payload.get("result")
            if not isinstance(result, dict) or not isinstance(payload.get("id"), int):
                return False
            texts = completed_child_input_texts(
                result, thread_id=thread_id, turn_id=turn_id
            )
            # Same RPC id and session as a previously issued native read.
            prefix = ref.rsplit(":", 1)[0] + ":"
            raw_index = raw.index(raw_event)
            issued = any(
                earlier.get("direction") == "client_to_server"
                and isinstance(earlier.get("evidence_ref"), str)
                and earlier["evidence_ref"].startswith(prefix)
                and isinstance(earlier.get("payload"), dict)
                and earlier["payload"].get("id") == payload["id"]
                and earlier["payload"].get("method") == "thread/read"
                and isinstance(earlier["payload"].get("params"), dict)
                and earlier["payload"]["params"].get("threadId") == thread_id
                and earlier["payload"]["params"].get("includeTurns") is True
                for earlier in raw[:raw_index]
            )
            if not issued:
                return False
        else:
            if payload.get("method") != "item/completed":
                return False
            runtime_events = CodexEventNormalizer().normalize(raw_event)

        authorized = ()
        if artifact.artifact_type == "Codebase":
            try:
                published_records = [
                    ArtifactRecord(**row) for row in artifacts
                ]
            except (TypeError, ValueError):
                return False
            # A Verifier must inspect the ChangeSet revision recorded for
            # *its own native thread*, not whichever revision is latest
            # when an independent validator replays the full run.
            revision = None
            if event.get("role") == "verifier":
                verified = [
                    row for row in events
                    if row.get("event") == "VERIFICATION_RECORDED"
                    and row.get("verifier_thread_id") == thread_id
                    and row.get("verifier_turn_id") == turn_id
                ]
                revisions = {
                    row.get("candidate", {}).get("change_set", {}).get("revision")
                    for row in verified
                    if isinstance(row.get("candidate"), dict)
                    and isinstance(row["candidate"].get("change_set"), dict)
                    and row["candidate"]["change_set"].get("artifact_type") == "ChangeSet"
                }
                published_families = {
                    row.get("artifact_id") for row in artifacts
                    if row.get("artifact_type") == "ChangeSet"
                }
                if (
                    len(revisions) == 1
                    and all(
                        isinstance(row.get("candidate"), dict)
                        and isinstance(row["candidate"].get("change_set"), dict)
                        and row["candidate"]["change_set"].get("artifact_id")
                        in published_families
                        and row["candidate"].get("base_sha")
                        == manifest.get("base_sha")
                        for row in verified
                    )
                ):
                    revision = next(iter(revisions))
                # If missing/ambiguous, no workspace copy can be certified.
                if not isinstance(revision, int) or revision < 1:
                    revision = None
                    verified = []
                if verified:
                    authorized = repository_workspace_bindings(
                        framework_root=framework_root, manifest=manifest,
                        artifacts=published_records,
                        codebase=artifact, change_set_revision=revision,
                    )
            else:
                authorized = repository_workspace_bindings(
                    framework_root=framework_root, manifest=manifest,
                    artifacts=published_records,
                    codebase=artifact,
                )

        proof = observe_artifact_input(
            artifact,
            framework_root=framework_root,
            child_thread_id=thread_id, child_turn_id=turn_id,
            child_input_texts=texts,
            child_input_evidence_ref=(
                ref if method in {
                    "NATIVE_CHILD_INPUT_EXACT_ARTIFACT",
                    "NATIVE_CHILD_INPUT_SPEC_LINE_EDGE_EQUIVALENT",
                } else None
            ),
            runtime_events=runtime_events,
            target_repo=target_repo,
            authorized_repository_bindings=authorized,
        )
        if proof is None or proof.evidence_ref != ref or proof.method != method:
            return False
    return True


def validate_pilot_evidence(
    *,
    raw: list[dict[str, Any]],
    bindings: list[dict[str, Any]],
    events: list[dict[str, Any]],
    artifacts: list[dict[str, Any]],
    manifest: dict[str, Any],
    conformance: dict[str, Any],
    schema_dir: Path,
) -> dict[str, bool]:
    """Compute C1-C7 from checked evidence, not just nonempty containers."""
    schemas = SchemaSet(schema_dir)
    raw_refs = [row.get("evidence_ref") for row in raw]
    raw_set = set(ref for ref in raw_refs if isinstance(ref, str))
    directions = {row.get("direction") for row in raw}
    c1 = (
        bool(raw)
        and len(raw_set) == len(raw)
        and {"server_to_client", "client_to_server"}.issubset(directions)
        and all(
            _schema_ok(schemas, "raw-event.schema.json", row)
            and isinstance(row.get("evidence_ref"), str)
            and bool(row["evidence_ref"])
            and isinstance(row.get("payload"), dict)
            for row in raw
        )
    )

    binding_map: dict[str, dict[str, Any]] = {}
    c2 = bool(bindings)
    for binding in bindings:
        if not _schema_ok(schemas, "thread-binding.schema.json", binding):
            c2 = False
            continue
        thread_id = binding["thread_id"]
        previous = binding_map.get(thread_id)
        if previous and any(
            previous[key] != binding[key]
            for key in ("agent_id", "role_profile_id", "parent_thread_id", "spawn_call_id")
        ):
            c2 = False
        binding_map[thread_id] = binding
    bound = [
        row.get("binding")
        for row in events
        if row.get("event") == "AGENT_BOUND"
    ]
    runtime_threads = {
        event.get("thread_id")
        for event in events
        if event.get("event") == "RUNTIME_TURN_STARTED"
    }
    c2 = bool(
        c2 and bound
        and any(b.get("role_profile_id") == "orchestrator" for b in binding_map.values())
        and any(b.get("role_profile_id") != "orchestrator" for b in binding_map.values())
        and runtime_threads
        and runtime_threads.issubset(binding_map)
        and all(
            isinstance(row, dict)
            and row.get("thread_id") in binding_map
            and row.get("agent_id") == binding_map[row["thread_id"]].get("agent_id")
            and row.get("role_profile_id") == binding_map[row["thread_id"]].get("role_profile_id")
            for row in bound
        )
        and all(
            b.get("parent_thread_id") is None
            or b["parent_thread_id"] in binding_map
            for b in binding_map.values()
        )
    )

    artifact_index = {_ref_key(a): a for a in artifacts}
    handoffs = [
        e.get("handoff") for e in events if e.get("event") == "HANDOFF_CREATED"
    ]
    gates = [
        e.get("gate") for e in events if e.get("event") == "GATE_REQUESTED"
    ]
    review_updates = [
        e.get("reviewed_artifact_refs")
        for e in events
        if e.get("event") == "GATE_REVIEW_UPDATED"
    ]
    referenced: list[Any] = []
    for handoff in handoffs:
        if not isinstance(handoff, dict):
            continue
        referenced.extend(handoff.get("artifact_refs", []))
        context = handoff.get("context")
        if isinstance(context, dict):
            for source in context.get("source_refs", []):
                if isinstance(source, dict) and source.get("source_kind") == "Artifact":
                    artifact_id, revision = source.get("source_id"), source.get("revision")
                    matching = [
                        key for key in artifact_index
                        if key[0] == artifact_id and key[1] == revision
                    ]
                    if not matching:
                        referenced.append(None)
    for gate in gates:
        if isinstance(gate, dict):
            referenced.extend(gate.get("reviewed_artifact_refs", []))
    for refs in review_updates:
        if isinstance(refs, list):
            referenced.extend(refs)
        else:
            referenced.append(None)

    c3 = (
        bool(artifacts) and bool(handoffs) and bool(gates)
        and {gate.get("gate_id") for gate in gates if isinstance(gate, dict)}
        == {"S01", "S02", "S07/S08"}
        and all(_schema_ok(schemas, "artifact.schema.json", a) for a in artifacts)
        and all(_schema_ok(schemas, "handoff.schema.json", h) for h in handoffs)
        and all(_schema_ok(schemas, "gate.schema.json", g) for g in gates)
        and all(_ref_key(ref) in artifact_index for ref in referenced)
        and all(
            _schema_ok(schemas, "framework-event.schema.json", event)
            for event in events
        )
        and _schema_ok(schemas, "run-manifest.schema.json", manifest)
    )

    runtime = [e for e in events if e.get("layer") == "runtime"]
    names = {e.get("event") for e in runtime}
    c4 = (
        bool(runtime)
        and {"RUNTIME_TURN_STARTED", "RUNTIME_TURN_COMPLETED"}.issubset(names)
        and all(
            isinstance(e.get("evidence_ref"), str)
            and e["evidence_ref"] in raw_set
            for e in runtime
        )
        and observed_inputs_have_native_proofs(
            events=events, raw=raw, artifacts=artifacts,
            manifest=manifest, framework_root=schema_dir.parents[1],
            bindings=binding_map,
        )
    )

    dimensions = conformance.get("dimensions")
    c5 = isinstance(dimensions, dict) and set(dimensions) == set(EXPECTED_OBLIGATIONS)
    if c5:
        for name, expected in EXPECTED_OBLIGATIONS.items():
            value = dimensions.get(name)
            rows = value.get("obligations") if isinstance(value, dict) else None
            if (
                not isinstance(rows, list) or not rows
                or value.get("dimension") != name
                or {x.get("obligation_id") for x in rows if isinstance(x, dict)} != expected
                or any(
                    not isinstance(x, dict)
                    or x.get("state") not in STATES
                    for x in rows
                )
            ):
                c5 = False

    c6 = bool(c5 and all(
        value["counts"].get("not_observable") == 0
        for value in dimensions.values()
        if isinstance(value, dict) and isinstance(value.get("counts"), dict)
    ))
    c7 = bool(c5)
    if c7:
        for value in dimensions.values():
            counts = value.get("counts")
            if not isinstance(counts, dict):
                c7 = False
                break
            observed = Counter(row["state"].lower() for row in value["obligations"])
            expected_counts = {
                "satisfied": observed["satisfied"],
                "violated": observed["violated"],
                "not_observable": observed["not_observable"],
                "not_applicable": observed["not_applicable"],
            }
            if (
                set(counts) != set(expected_counts)
                or any(type(counts.get(key)) is not int or counts[key] != expected_counts[key]
                       for key in expected_counts)
            ):
                c7 = False
                break
            decided = counts["satisfied"] + counts["violated"]
            applicable = decided + counts["not_observable"]
            expected_c = counts["satisfied"] / decided if decided else None
            expected_e = decided / applicable if applicable else None
            for key, expected_value in (("C_d", expected_c), ("E_d", expected_e)):
                observed_value = value.get(key)
                if expected_value is None:
                    if observed_value is not None:
                        c7 = False
                elif (
                    type(observed_value) not in (int, float)
                    or abs(observed_value - expected_value) > 1e-9
                ):
                    c7 = False
        coverage = conformance.get("critical_coverage")
        reported = conformance.get("critical_violations")
        if (
            not isinstance(coverage, dict)
            or not isinstance(coverage.get("status"), dict)
            or set(coverage["status"]) != CRITICAL_IDS
            or set(coverage.get("implemented", [])) != CRITICAL_IDS
            or not isinstance(reported, list)
            or set(reported) != {
                key for key, value in coverage["status"].items()
                if value == "VIOLATED"
            }
            or any(value not in STATES for value in coverage["status"].values())
        ):
            c7 = False

    return {
        "C1_raw_trace_persistible": bool(c1),
        "C2_thread_bindings_present": bool(c2),
        "C3_structured_handoff_artifact_gate": bool(c3),
        "C4_normalized_framework_events_present": bool(c4),
        "C5_all_dimensions_classified": bool(c5),
        "C6_no_applicable_not_observable": bool(c6),
        "C7_metrics_and_critical_coverage_present": bool(c7),
    }
