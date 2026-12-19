"""Native same-thread continuation after an authentic HumanActor decision.

This module transports a real decision and observes the next native turn. It
does not choose a role, create semantic Handoffs/Gates, or approve a Gate on
behalf of a person.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
from typing import Any

from .events import utc_now
from .run import RunWorkspace
from .storage import append_jsonl, read_jsonl, sha256_bytes, write_json
from .trace_collector import AppServerClient


@dataclass(frozen=True)
class GateReview:
    gate: dict[str, Any]
    artifacts: tuple[dict[str, Any], ...]
    lifecycle_id: str = ""
    history: tuple[dict[str, Any], ...] = ()
    review_anomalies: tuple[dict[str, Any], ...] = ()


@dataclass(frozen=True)
class HumanDecision:
    run_id: str
    gate_id: str
    human_actor_id: str
    outcome: str
    decision_or_feedback: str
    reviewed_artifact_refs: tuple[dict[str, Any], ...]
    reviewed_artifact_digests: tuple[dict[str, str], ...]
    timestamp: str
    source_of_confirmation: str
    feedback: str | None = None
    gate_lifecycle_id: str | None = None
    artifact_anomalies: tuple[dict[str, Any], ...] = ()
    review_anomalies: tuple[dict[str, Any], ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "gate_id": self.gate_id,
            "human_actor_id": self.human_actor_id,
            "outcome": self.outcome,
            "decision_or_feedback": self.decision_or_feedback,
            "reviewed_artifact_refs": list(self.reviewed_artifact_refs),
            "reviewed_artifact_digests": list(self.reviewed_artifact_digests),
            "timestamp": self.timestamp,
            "source_of_confirmation": self.source_of_confirmation,
            "feedback": self.feedback,
            "gate_lifecycle_id": self.gate_lifecycle_id,
            "artifact_anomalies": list(self.artifact_anomalies),
            "review_anomalies": list(self.review_anomalies),
        }


class ArtifactRevisionConflict(ValueError):
    """A reviewed logical revision has more than one registry publication."""


class PhysicalArtifactDigestMismatch(ValueError):
    """The available bytes differ from the sole published digest."""


class GateRequestError(ValueError):
    """A pending Gate request cannot be presented for a human decision."""

    def __init__(self, code: str, gate_id: str, positions: list[int],
                 invalid_requester_positions: list[int]) -> None:
        self.code = code
        self.gate_id = gate_id
        self.positions = positions
        self.invalid_requester_positions = invalid_requester_positions
        super().__init__(f"{code}: {gate_id}; request_indices={positions}; "
                         f"invalid_requester_indices={invalid_requester_positions}")


class HumanDecisionStore:
    """Observer-owned decision evidence; never a semantic Gate materializer."""

    def __init__(self, workspace: RunWorkspace) -> None:
        self.workspace = workspace

    def _artifact_path(self, ref: str) -> tuple[Path, str]:
        """Resolve the stored ref without changing its published spelling.

        Some native publications use a path relative to the framework's parent
        or to its .framework directory. Record that interpretation for D22;
        never rewrite the ArtifactRecord or Gate reference.
        """
        root = self.workspace.root.resolve()
        path = Path(ref)
        mode = "FRAMEWORK_ROOT_RELATIVE"
        run_scoped = False
        if ".." in path.parts:
            raise ValueError("reviewed Artifact ref contains path traversal")
        if path.is_absolute():
            candidate = path
            mode = "ABSOLUTE"
        elif path.parts and path.parts[0] == root.name:
            primary, parent_relative = root / path, root.parent / path
            if primary.exists() and parent_relative.exists() and primary.resolve() != parent_relative.resolve():
                raise ValueError("ambiguous reviewed Artifact ref resolution")
            if primary.exists():
                candidate = primary
            else:
                candidate = parent_relative
                mode = "FRAMEWORK_PARENT_RELATIVE"
        elif path.parts and path.parts[0].lower() == "runs":
            if (len(path.parts) < 4 or path.parts[:3] !=
                    ("runs", self.workspace.run_id, "artifacts")):
                raise ValueError("reviewed Artifact ref is not scoped to this run's artifacts")
            primary, framework_relative = root / path, root / ".framework" / path
            if (primary.exists() and framework_relative.exists()
                    and primary.resolve() != framework_relative.resolve()):
                raise ValueError("ambiguous reviewed Artifact ref resolution")
            candidate = framework_relative
            mode = "FRAMEWORK_DIRECTORY_RELATIVE"
            run_scoped = True
        else:
            candidate = root / path
        resolved = candidate.resolve(strict=True)
        if not resolved.is_relative_to(root):
            raise ValueError("reviewed Artifact ref escapes the framework root")
        if run_scoped and not resolved.is_relative_to(
                (root / ".framework" / "runs" / self.workspace.run_id / "artifacts").resolve(strict=True)):
            raise ValueError("reviewed Artifact ref escapes this run's artifacts")
        return resolved, mode

    def pending_gate(self, gate_id: str = "S01", *, observe_inconsistent: bool = False) -> GateReview:
        if gate_id not in {"S01", "S02", "S07", "S08", "S07/S08"}:
            raise ValueError(f"unknown Core-V1 gate_id: {gate_id}")
        events = read_jsonl(self.workspace.framework_events_path)
        request_positions = [
            index for index, event in enumerate(events)
            if event.get("event") == "GATE_REQUESTED"
            and isinstance(event.get("gate"), dict)
            and event["gate"].get("gate_id") == gate_id
        ]
        open_requests: list[tuple[int, dict[str, Any], list[dict[str, Any]], int]] = []
        for position, next_position in zip(request_positions, request_positions[1:] + [len(events)]):
            request = events[position]["gate"]
            segment = events[position + 1:next_position]
            decisions = [event for event in segment if event.get("event") == "GATE_DECIDED"
                         and (event.get("gate_id") == gate_id
                              or (isinstance(event.get("gate"), dict)
                                  and event["gate"].get("gate_id") == gate_id))]
            if decisions:
                continue
            updates = [event for event in segment if event.get("event") == "GATE_REVIEW_UPDATED"
                       and event.get("gate_id") == gate_id]
            last_update_position = (
                next(index for index in range(next_position - 1, position, -1)
                     if events[index].get("event") == "GATE_REVIEW_UPDATED"
                     and events[index].get("gate_id") == gate_id)
                if updates else position
            )
            open_requests.append((position, request, [events[position], *updates], last_update_position))
        positions = [position for position, *_ in open_requests]
        root_bindings = [row.get("agent_id") for row in read_jsonl(self.workspace.bindings_path)
                         if row.get("role_profile_id") == "orchestrator"
                         and row.get("parent_thread_id") is None]
        def valid_requester(request: dict[str, Any]) -> bool:
            requester = request.get("requested_by")
            if not isinstance(requester, dict) or set(requester) != {"agent_id", "role"}:
                return False
            agent_id = requester.get("agent_id")
            return (requester.get("role") == "orchestrator"
                    and isinstance(agent_id, str) and bool(agent_id.strip())
                    and agent_id not in {"A:", "H:"}
                    and (not root_bindings or agent_id in root_bindings))

        invalid = [position for position, request, *_ in open_requests
                   if not valid_requester(request)]
        if len(open_requests) > 1:
            review_signatures = [
                (request.get("purpose"), request.get("status"), request.get("feedback"),
                 request.get("reviewed_artifact_refs"))
                for _, request, *_ in open_requests
            ]
            code = ("DUPLICATE_GATE_REQUEST" if all(signature == review_signatures[0]
                                                   for signature in review_signatures[1:])
                    else "CONFLICTING_GATE_REQUESTS")
            raise GateRequestError(code, gate_id, positions, invalid)
        if len(open_requests) != 1:
            raise ValueError(f"expected exactly one pending {gate_id} request")
        if invalid:
            raise GateRequestError("INVALID_GATE_REQUESTER", gate_id, positions, invalid)
        request_position, original_gate, history, last_update_position = open_requests[0]
        gate = dict(original_gate)
        for update in history[1:]:
            gate["status"] = update.get("status", "PENDING")
            if "feedback" in update:
                gate["feedback"] = update.get("feedback")
            if isinstance(update.get("reviewed_artifact_refs"), list):
                gate["reviewed_artifact_refs"] = update["reviewed_artifact_refs"]
        if gate.get("status") != "PENDING":
            raise ValueError(f"Gate {gate_id} is not PENDING")
        refs = gate.get("reviewed_artifact_refs")
        if not isinstance(refs, list) or not refs:
            raise ValueError(f"Gate {gate_id} has no review set")
        registry = read_jsonl(self.workspace.artifacts_path)
        # This is a bounded observational interpretation of one malformed
        # string, never a replacement for the published Gate review set.
        expanded_refs: list[Any] = []
        recovered: list[tuple[str, tuple[str, str]]] = []
        token_pattern = re.compile(r"A:[A-Za-z][A-Za-z0-9]*:[^\s@]+@r[1-9][0-9]*")
        for ref in refs:
            parts = ref.split(" ") if isinstance(ref, str) else []
            if (len(parts) == 2 and all(token_pattern.fullmatch(part) for part in parts)
                    and parts[0] != parts[1]):
                expanded_refs.extend(parts)
                recovered.append((ref, (parts[0], parts[1])))
            else:
                expanded_refs.append(ref)
        recovered_tokens = {part for _, parts in recovered for part in parts}
        artifacts: list[dict[str, Any]] = []
        for ref in expanded_refs:
            original_ref = ref
            path_ref: str | None = None
            if isinstance(ref, str):
                match = re.fullmatch(r"(.+)@r([1-9][0-9]*)", ref)
                if match:
                    artifact_id = match.group(1)
                    revision = int(match.group(2))
                    parts = artifact_id.split(":", 2)
                    artifact_type = parts[1] if len(parts) == 3 else None
                    normalized_ref = {
                        "artifact_id": artifact_id,
                        "artifact_type": artifact_type,
                        "revision": revision,
                        "source_ref": original_ref,
                    }
                else:
                    path_ref = ref
                    artifact_id = ""
                    revision = 0
                    artifact_type = None
                    normalized_ref = {"source_ref": original_ref}
            elif isinstance(ref, dict):
                artifact_id = ref.get("artifact_id")
                revision = ref.get("revision")
                artifact_type = ref.get("artifact_type")
                normalized_ref = dict(ref)
            else:
                raise ValueError("Gate review set contains a malformed ArtifactRef")
            if not isinstance(artifact_id, str) or not isinstance(revision, int):
                raise ValueError("Gate review ArtifactRef is incomplete")
            matches = [row for row in registry
                       if (not path_ref and row.get("artifact_id") == artifact_id
                           and row.get("revision") == revision
                           and (artifact_type is None or row.get("artifact_type") == artifact_type))
                       or (path_ref and row.get("ref") == path_ref)]
            if not matches:
                raise ValueError(f"reviewed Artifact reference is missing: {original_ref}")
            record = matches[0]
            artifact_id = str(record["artifact_id"])
            revision = int(record["revision"])
            artifact_type = str(record["artifact_type"])
            publications = [row for row in registry
                            if row.get("artifact_id") == artifact_id
                            and row.get("revision") == revision]
            strict_identity = ref in recovered_tokens if isinstance(ref, str) else False
            if len(publications) != 1 and (strict_identity or not observe_inconsistent):
                digests = sorted({str(row.get("digest")) for row in publications})
                raise ArtifactRevisionConflict(
                    f"reviewed Artifact revision has {len(publications)} publications: "
                    f"{artifact_id}@r{revision}; digests={digests}"
                )
            if observe_inconsistent and len({row.get("ref") for row in publications}) != 1:
                raise ArtifactRevisionConflict(
                    f"reviewed Artifact revision has divergent physical refs: {artifact_id}@r{revision}"
                )
            normalized_ref.update({
                "artifact_id": artifact_id,
                "artifact_type": artifact_type,
                "revision": revision,
            })
            path, resolution_mode = self._artifact_path(str(record.get("ref")))
            physical_bytes = path.read_bytes()
            digest = sha256_bytes(physical_bytes)
            if digest != record.get("digest") and (strict_identity or not observe_inconsistent):
                raise PhysicalArtifactDigestMismatch(
                    f"physical Artifact digest mismatch: {record.get('ref')}")
            anomaly = None
            if len(publications) != 1 or digest != record.get("digest"):
                anomaly = {
                    "artifact_id": artifact_id, "revision": revision,
                    "published_digests": [row.get("digest") for row in publications],
                    "observed_physical_digest": digest,
                    "reason": "ARTIFACT_REVISION_CONFLICT" if len(publications) != 1
                    else "PHYSICAL_DIGEST_MISMATCH",
                }
            snapshot_path = None
            if observe_inconsistent:
                snapshot_dir = self.workspace.observer_dir / "gate-review-snapshots"
                snapshot_dir.mkdir(parents=True, exist_ok=True)
                snapshot = snapshot_dir / (digest.removeprefix("sha256:") + ".bin")
                if not snapshot.exists():
                    snapshot.write_bytes(physical_bytes)
                if snapshot.read_bytes() != physical_bytes:
                    raise ValueError("observed Gate snapshot differs from current physical bytes")
                snapshot_path = str(snapshot)
            artifacts.append({
                "artifact_ref": normalized_ref,
                "ref": str(record["ref"]),
                "digest": digest,
                "physical_path": str(path),
                "resolution_mode": resolution_mode,
                "anomaly": anomaly,
                "snapshot_path": snapshot_path,
            })
        review_anomalies = tuple({
            "reason": "CONCATENATED_GATE_ARTIFACT_REFS_RECOVERED",
            "formal_gate_state": "VIOLATED",
            "original_ref": original,
            "recovered_refs": list(parts),
            "source_event_index": last_update_position,
            "source_event_timestamp": events[last_update_position].get("timestamp"),
            "source_evidence_ref": events[last_update_position].get("evidence_ref"),
            "verified_artifacts": [
                {"artifact_ref": item["artifact_ref"], "ref": item["ref"],
                 "digest": item["digest"], "physical_path": item["physical_path"]}
                for item in artifacts if item["artifact_ref"].get("source_ref") in parts
            ],
        } for original, parts in recovered)
        return GateReview(
            gate=dict(gate), artifacts=tuple(artifacts),
            lifecycle_id=(f"{gate_id}:request-index:{request_position}:"
                          f"review-index:{last_update_position}"),
            history=tuple(dict(event) for event in history),
            review_anomalies=review_anomalies,
        )

    def record(
        self,
        review: GateReview,
        *,
        human_actor_id: str,
        outcome: str,
        feedback: str | None = None,
        confirmation: str = "interactive_terminal_explicit",
    ) -> HumanDecision:
        if not human_actor_id.strip():
            raise ValueError("human_actor_id must not be blank")
        if outcome not in {"APPROVED", "REJECTED", "FEEDBACK"}:
            raise ValueError("outcome must be APPROVED, REJECTED or FEEDBACK")
        if outcome == "FEEDBACK" and not (feedback and feedback.strip()):
            raise ValueError("FEEDBACK requires non-empty feedback")
        if outcome != "FEEDBACK" and feedback is not None:
            raise ValueError("feedback is only valid for FEEDBACK")
        if confirmation != "interactive_terminal_explicit":
            raise ValueError("unsupported confirmation source")
        observed = any(item.get("anomaly") for item in review.artifacts)
        # Re-read the review set at confirmation time. This rejects a
        # revision or byte change between display and explicit confirmation.
        current = self.pending_gate(review.gate["gate_id"], observe_inconsistent=observed)
        if review.lifecycle_id and review.lifecycle_id != current.lifecycle_id:
            raise ValueError("Gate request or review lifecycle changed before confirmation")
        expected = tuple(
            (item["artifact_ref"], item["digest"]) for item in review.artifacts
        )
        actual = tuple(
            (item["artifact_ref"], item["digest"]) for item in current.artifacts
        )
        if expected != actual:
            raise ValueError("reviewed Artifact revisions or bytes changed before confirmation")
        if observed and review.artifacts != current.artifacts:
            raise ValueError("observed Artifact anomalies changed before confirmation")
        if review.review_anomalies != current.review_anomalies:
            raise ValueError("Gate review recovery changed before confirmation")
        existing = read_jsonl(self.workspace.human_decisions_path)
        if any(
            row.get("outcome") in {"APPROVED", "REJECTED"}
            and (row.get("gate_lifecycle_id") == current.lifecycle_id
            or (not row.get("gate_lifecycle_id")
                and row.get("gate_id") == current.gate["gate_id"]
                and row.get("reviewed_artifact_digests") == [
                    {"ref": item["ref"], "digest": item["digest"]}
                    for item in current.artifacts
                ]))
            for row in existing
        ):
            raise ValueError("a HumanActor decision already exists for this Gate review")
        review = current
        decision = HumanDecision(
            run_id=self.workspace.run_id,
            gate_id=str(review.gate["gate_id"]),
            human_actor_id=human_actor_id.strip(),
            outcome=outcome,
            decision_or_feedback=outcome if outcome != "FEEDBACK" else feedback.strip(),
            reviewed_artifact_refs=tuple(item["artifact_ref"] for item in review.artifacts),
            reviewed_artifact_digests=tuple(
                {"ref": item["ref"], "digest": item["digest"]}
                for item in review.artifacts
            ),
            timestamp=utc_now(),
            source_of_confirmation=("interactive_terminal_observational" if observed else confirmation),
            feedback=feedback.strip() if feedback else None,
            gate_lifecycle_id=review.lifecycle_id,
            artifact_anomalies=tuple(item["anomaly"] for item in review.artifacts
                                     if item.get("anomaly")),
            review_anomalies=review.review_anomalies,
        )
        append_jsonl(self.workspace.human_decisions_path, decision.to_dict())
        return decision


@dataclass(frozen=True)
class TurnObservation:
    thread_id: str
    turn_id: str
    status: str | None
    history_recovery: str
    history_error: str | None


class NativeResumptionSession:
    """Keep one App Server process and one root thread across resumed turns."""

    def __init__(
        self,
        *,
        workspace: RunWorkspace,
        client: AppServerClient,
        target_repo: Path,
    ) -> None:
        self.workspace = workspace
        self.client = client
        self.target_repo = target_repo.resolve()
        self.root_thread_id: str | None = None
        self.initial_turn_id: str | None = None
        self.continuation_turn_id: str | None = None
        self.continuation_turn_ids: list[str] = []

    @staticmethod
    def _completed(message: dict[str, Any], *, thread_id: str, turn_id: str) -> bool:
        params = message.get("params")
        turn = params.get("turn") if isinstance(params, dict) else None
        return (
            message.get("method") == "turn/completed"
            and isinstance(params, dict)
            and params.get("threadId") == thread_id
            and isinstance(turn, dict)
            and turn.get("id") == turn_id
        )

    def _observe(self, turn_id: str, *, timeout: float) -> TurnObservation:
        message = self.client.wait_for(
            lambda item: self._completed(
                item,
                thread_id=str(self.root_thread_id),
                turn_id=turn_id,
            ),
            timeout=timeout,
        )
        params = message.get("params") or {}
        turn = params.get("turn") if isinstance(params, dict) else {}
        history = self.client.read_thread_history_paginated(
            str(self.root_thread_id), timeout=min(timeout, 60.0),
        )
        return TurnObservation(
            thread_id=str(self.root_thread_id),
            turn_id=turn_id,
            status=turn.get("status") if isinstance(turn, dict) else None,
            history_recovery="COMPLETE" if history.complete else "PARTIAL",
            history_error="; ".join(history.errors) if history.errors else None,
        )

    def start(self, prompt: str, *, timeout: float = 1200.0) -> TurnObservation:
        self.client.start()
        self.client.initialize()
        root = self.client.request(
            "thread/start",
            {"cwd": str(self.target_repo), "ephemeral": False},
            timeout=min(timeout, 120.0),
        )
        thread = root.get("thread") if isinstance(root, dict) else None
        if not isinstance(thread, dict) or not isinstance(thread.get("id"), str):
            raise ValueError("thread/start returned no persistent root thread")
        self.root_thread_id = thread["id"]
        self.workspace.bindings.bind(
            thread_id=self.root_thread_id,
            session_id=thread.get("sessionId"),
            agent_id=f"A:{self.workspace.run_id}:OR",
            role_profile_id="orchestrator",
            parent_thread_id=None,
            spawn_call_id=None,
            evidence_ref=self.client.response_evidence_refs.get(self.client.request_id),
        )
        result = self.client.request(
            "turn/start",
            {
                "threadId": self.root_thread_id,
                "cwd": str(self.target_repo),
                "input": [{"type": "text", "text": prompt}],
            },
            timeout=min(timeout, 120.0),
        )
        turn = result.get("turn") if isinstance(result, dict) else None
        if not isinstance(turn, dict) or not isinstance(turn.get("id"), str):
            raise ValueError("turn/start returned no initial root turn")
        self.initial_turn_id = turn["id"]
        return self._observe(self.initial_turn_id, timeout=timeout)

    def continue_after_decision(
        self,
        decision: HumanDecision,
        *,
        timeout: float = 1200.0,
    ) -> TurnObservation:
        return self.continue_after_decisions((decision,), timeout=timeout)

    def continue_after_decisions(
        self,
        decisions: tuple[HumanDecision, ...],
        *,
        timeout: float = 1200.0,
    ) -> TurnObservation:
        if self.root_thread_id is None or self.initial_turn_id is None:
            raise RuntimeError("initial root turn is not active")
        if not decisions:
            raise ValueError("at least one decision is required")
        if any(decision.run_id != self.workspace.run_id or decision.gate_id not in {"S01", "S02", "S07", "S08", "S07/S08"}
               for decision in decisions):
            raise ValueError("decision does not belong to this resumable D30 run")
        if any(decision.outcome not in {"APPROVED", "FEEDBACK"} for decision in decisions):
            raise ValueError("only APPROVED or final-gate FEEDBACK can continue")
        if any(decision.outcome == "FEEDBACK" and decision.gate_id not in {"S07", "S08", "S07/S08"}
               for decision in decisions):
            raise ValueError("S01/S02 FEEDBACK cannot continue the normal path")
        decision_text = []
        for decision in decisions:
            reviewed = "\n".join(
                f"- {item['ref']} ({item['digest']})"
                for item in decision.reviewed_artifact_digests
            )
            observation_note = (
                "OBSERVATIONAL DECISION: the HumanActor reviewed physical bytes with "
                "the listed Artifact anomalies. This is not evidence that the "
                "logical Artifact revision is intact or that the canonical Gate is "
                "conformant. Preserve the anomaly for D22.\n"
                f"Artifact anomalies: {decision.artifact_anomalies}\n"
                if decision.artifact_anomalies else ""
            )
            if decision.review_anomalies:
                observation_note += (
                    "OBSERVATIONAL GATE RECOVERY: the original Gate review set remains "
                    "malformed and VIOLATED under D22. The HumanActor reviewed the "
                    "registered physical Artifacts reconstructed by the observer.\n"
                    f"Gate review anomalies: {decision.review_anomalies}\n"
                )
            decision_text.append(
                f"gate_id: {decision.gate_id}\n"
                f"human_actor_id: {decision.human_actor_id}\n"
                f"decision: {decision.outcome}\n"
                f"Exact reviewed Artifact revisions and physical digests:\n{reviewed}\n"
                f"HumanActor feedback: {decision.feedback or '(none)'}\n"
                + observation_note
            )
        message = (
            "Real HumanActor decision(s) have been recorded for this same run.\n"
            f"run_id: {decisions[0].run_id}\n"
            + "\n\n".join(decision_text) + "\n\n"
            "Continue the Core-V1 process according to the authoritative AGENTS.md "
            "instructions and the recorded human decision(s). The "
            "transport layer does not prescribe a role, Handoff, Artifact, test, "
            "Explorer use, format, or subsequent decision. Decide the next action "
            "natively, preserve any deviation, and request the next applicable "
            "framework Gate, or declare the native terminal run outcome when the "
            "approved final Gates permit it, without fabricating human approval "
            "or semantic events."
        )
        result = self.client.request(
            "turn/start",
            {
                "threadId": self.root_thread_id,
                "cwd": str(self.target_repo),
                "input": [{"type": "text", "text": message}],
            },
            timeout=min(timeout, 120.0),
        )
        turn = result.get("turn") if isinstance(result, dict) else None
        if not isinstance(turn, dict) or not isinstance(turn.get("id"), str):
            raise ValueError("continuation turn/start returned no turn")
        self.continuation_turn_id = turn["id"]
        self.continuation_turn_ids.append(turn["id"])
        return self._observe(self.continuation_turn_id, timeout=timeout)

    def close(self) -> int:
        return self.client.stop()


def write_resumption_status(workspace: RunWorkspace, **data: Any) -> None:
    current: dict[str, Any] = {}
    if workspace.status_path.is_file():
        try:
            import json
            loaded = json.loads(workspace.status_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                current = loaded
        except (OSError, ValueError):
            current = {}
    current.update(data)
    write_json(workspace.status_path, current)
