from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from .models import ObligationState
from .protocol import is_expected_handoff_transition


EXPECTED_INTERACTIONS = {
    "CHI01": ("orchestrator", "decomposer", "DELEGATE_TASK"),
    "CHI02": ("decomposer", "orchestrator", "PROVIDE_RESULT"),
    "CHI03": ("orchestrator", "architect", "DELEGATE_TASK"),
    "CHI04": ("architect", "explorer", "REQUEST_INFO"),
    "CHI05": ("explorer", "architect", "PROVIDE_RESULT"),
    "CHI06": ("architect", "orchestrator", "PROVIDE_RESULT"),
    "CHI07": ("architect", "implementer", "DELEGATE_TASK"),
    "CHI08": ("implementer", "verifier", "PROVIDE_RESULT"),
    "CHI09": ("verifier", "implementer", "PROVIDE_FEEDBACK"),
    "CHI10": ("implementer", "verifier", "PROVIDE_RESULT"),
    "CHI11": ("verifier", "security_auditor", "PROVIDE_RESULT"),
    "CHI12": ("security_auditor", "orchestrator", "PROVIDE_RESULT"),
    "CHI13": ("orchestrator", "security_auditor", "PROVIDE_FEEDBACK"),
    "CHI14": ("security_auditor", "implementer", "PROVIDE_FEEDBACK"),
}


@dataclass(frozen=True)
class ObligationResult:
    obligation_id: str
    state: str
    unit: str | None = None

    def to_dict(self) -> dict[str, Any]:
        value = {
            "obligation_id": self.obligation_id,
            "state": self.state,
        }
        if self.unit is not None:
            value["unit"] = self.unit
        return value


@dataclass(frozen=True)
class DimensionResult:
    dimension: str
    obligations: tuple[ObligationResult, ...]

    def count(self, state: str) -> int:
        return sum(
            item.state == state
            for item in self.obligations
        )

    def to_dict(self) -> dict[str, Any]:
        satisfied = self.count("SATISFIED")
        violated = self.count("VIOLATED")
        unknown = self.count("NOT_OBSERVABLE")
        decided = satisfied + violated
        applicable = decided + unknown

        return {
            "dimension": self.dimension,
            "counts": {
                "satisfied": satisfied,
                "violated": violated,
                "not_observable": unknown,
                "not_applicable": self.count(
                    "NOT_APPLICABLE"
                ),
            },
            "C_d": (
                satisfied / decided
                if decided
                else None
            ),
            "E_d": (
                decided / applicable
                if applicable
                else None
            ),
            "obligations": [
                item.to_dict()
                for item in self.obligations
            ],
        }


class ConformanceAnalyzer:
    """Incremental Core-V1 analyzer.

    Missing evidence is never silently converted into compliance. Runtime
    evidence is correlated with semantic bindings by timestamp/thread identity;
    the analyzer does not enforce the process it evaluates.
    """

    def __init__(
        self,
        events: list[dict[str, Any]],
        artifacts: list[dict[str, Any]],
        manifest: dict[str, Any],
        contracts: dict[str, Any] | None = None,
    ) -> None:
        self.events = events
        self.artifacts = artifacts
        self.manifest = manifest
        self.contracts = contracts

    def _events(
        self,
        name: str,
    ) -> list[dict[str, Any]]:
        return [
            event
            for event in self.events
            if event.get("event") == name
        ]

    @staticmethod
    def _time(
        value: Any,
    ) -> datetime | None:
        if not isinstance(value, str) or not value:
            return None

        try:
            return datetime.fromisoformat(
                value.replace("Z", "+00:00")
            )
        except ValueError:
            return None

    def _role_threads(
        self,
        role: str,
    ) -> set[str]:
        threads: set[str] = set()

        for event in self._events("AGENT_BOUND"):
            binding = event.get("binding")
            if not isinstance(binding, dict):
                continue

            if binding.get("role_profile_id") != role:
                continue

            thread_id = binding.get("thread_id")
            if isinstance(thread_id, str):
                threads.add(thread_id)

        return threads

    def _role_start(
        self,
        role: str,
    ) -> datetime | None:
        threads = self._role_threads(role)
        times = [
            self._time(event.get("timestamp"))
            for event in self._events(
                "RUNTIME_TURN_STARTED"
            )
            if event.get("thread_id") in threads
        ]
        known = [
            value
            for value in times
            if value is not None
        ]
        return min(known) if known else None

    def _role_end(
        self,
        role: str,
    ) -> datetime | None:
        threads = self._role_threads(role)
        times = [
            self._time(event.get("timestamp"))
            for event in self._events(
                "RUNTIME_TURN_COMPLETED"
            )
            if event.get("thread_id") in threads
        ]
        known = [
            value
            for value in times
            if value is not None
        ]
        return max(known) if known else None

    def _gate_request(
        self,
        gate_id: str,
    ) -> dict[str, Any] | None:
        for event in reversed(
            self._events("GATE_REQUESTED")
        ):
            gate = event.get("gate")
            if (
                isinstance(gate, dict)
                and gate.get("gate_id") == gate_id
            ):
                return event
        return None

    def _gate_decision(
        self,
        gate_id: str,
    ) -> dict[str, Any] | None:
        for event in reversed(
            self._events("GATE_DECIDED")
        ):
            if event.get("gate_id") == gate_id:
                return event
        return None

    def _handoff_rows(
        self,
    ) -> list[tuple[int, dict[str, Any], dict[str, Any]]]:
        rows = []
        for index, event in enumerate(self.events):
            if event.get("event") != "HANDOFF_CREATED":
                continue
            handoff = event.get("handoff")
            if isinstance(handoff, dict):
                rows.append((index, event, handoff))
        return rows

    @staticmethod
    def _handoff_signature(
        handoff: dict[str, Any],
    ) -> tuple[Any, Any, Any]:
        source = handoff.get("source")
        target = handoff.get("target")
        return (
            source.get("role") if isinstance(source, dict) else None,
            target.get("role") if isinstance(target, dict) else None,
            handoff.get("intent"),
        )

    def _role_used(self, role: str) -> bool:
        if self._role_threads(role):
            return True
        return any(
            role in self._handoff_signature(handoff)[:2]
            for _, _, handoff in self._handoff_rows()
        )

    @staticmethod
    def _ref_key(value: Any) -> tuple[Any, Any]:
        if not isinstance(value, dict):
            return (None, None)
        return (value.get("artifact_id"), value.get("revision"))

    @classmethod
    def _candidate_unit(cls, event: dict[str, Any], ordinal: int) -> str:
        candidate = event.get("candidate")
        candidate = candidate if isinstance(candidate, dict) else {}
        artifact_id, revision = cls._ref_key(candidate.get("change_set"))
        if revision is not None:
            return f"ChangeSet:r{revision}"
        if artifact_id:
            return f"{artifact_id}:unknown"
        return f"ChangeSet:unknown-{ordinal}"

    def _failure_cycles(self) -> list[dict[str, Any]]:
        rows = self._handoff_rows()
        failures = [
            (index, event)
            for index, event in enumerate(self.events)
            if event.get("event") == "VERIFICATION_RECORDED"
            and event.get("status") == "FAIL"
        ]
        cycles: list[dict[str, Any]] = []
        for ordinal, (fail_index, failure) in enumerate(failures, start=1):
            candidate = failure.get("candidate")
            candidate = candidate if isinstance(candidate, dict) else {}
            failed_change = self._ref_key(candidate.get("change_set"))
            failed_trace = self._ref_key(candidate.get("execution_trace"))

            feedback = next(
                (
                    (index, handoff)
                    for index, _, handoff in rows
                    if index > fail_index
                    and self._handoff_signature(handoff)
                    == EXPECTED_INTERACTIONS["CHI09"]
                    and (
                        failed_trace == (None, None)
                        or failed_trace
                        in {
                            self._ref_key(ref)
                            for ref in handoff.get("artifact_refs", [])
                            if isinstance(ref, dict)
                        }
                    )
                ),
                None,
            )
            feedback_index = feedback[0] if feedback else None

            correction = next(
                (
                    (index, handoff)
                    for index, _, handoff in rows
                    if feedback_index is not None
                    and index > feedback_index
                    and self._handoff_signature(handoff)
                    == EXPECTED_INTERACTIONS["CHI10"]
                    and any(
                        (
                            ref.get("artifact_type") == "ChangeSet"
                            or ref.get("artifact_id") == failed_change[0]
                        )
                        and (
                            failed_change[1] is None
                            or int(ref.get("revision", 0))
                            > int(failed_change[1])
                        )
                        for ref in handoff.get("artifact_refs", [])
                        if isinstance(ref, dict)
                    )
                ),
                None,
            )
            correction_index = correction[0] if correction else None
            corrected_change = (None, None)
            if correction:
                corrected_change = next(
                    (
                        self._ref_key(ref)
                        for ref in correction[1].get("artifact_refs", [])
                        if isinstance(ref, dict)
                        and (
                            ref.get("artifact_type") == "ChangeSet"
                            or ref.get("artifact_id") == failed_change[0]
                        )
                    ),
                    (None, None),
                )

            reverification = next(
                (
                    (index, event)
                    for index, event in enumerate(self.events)
                    if correction_index is not None
                    and index > correction_index
                    and event.get("event") == "VERIFICATION_RECORDED"
                    and (
                        corrected_change == (None, None)
                        or self._ref_key(
                            (event.get("candidate") or {}).get("change_set")
                        )
                        == corrected_change
                    )
                ),
                None,
            )
            security_index = next(
                (
                    index
                    for index, event in enumerate(self.events)
                    if index > fail_index
                    and (
                        (
                            event.get("event") == "RUNTIME_TURN_STARTED"
                            and event.get("thread_id")
                            in self._role_threads("security_auditor")
                        )
                        or (
                            event.get("event") == "HANDOFF_CREATED"
                            and self._handoff_signature(event.get("handoff") or {})[1]
                            == "security_auditor"
                        )
                    )
                ),
                None,
            )
            cycles.append(
                {
                    "unit": self._candidate_unit(failure, ordinal),
                    "failure": failure,
                    "feedback": feedback,
                    "correction": correction,
                    "reverification": reverification,
                    "security_index": security_index,
                }
            )
        return cycles

    @staticmethod
    def _raw_session(ref: Any) -> str | None:
        """Raw sequence refs identify an App Server session and record index."""
        if not isinstance(ref, str):
            return None
        parts = ref.split(":")
        if (
            len(parts) != 3 or parts[0] != "raw"
            or not parts[1] or not parts[2].isdigit()
        ):
            return None
        return parts[1]

    def _native_orchestrator_return_correlated(
        self,
        *,
        created: dict[str, Any],
        handoff: dict[str, Any],
        transitions: list[dict[str, Any]],
    ) -> bool:
        """Correlate a real child return to its exact root turn, fail closed.

        No synthetic HANDOFF_RUNTIME_CORRELATED event or return call_id is
        created. This is supplementary to the legacy explicit-correlation
        route and applies only to a specialist -> Orchestrator result.
        """
        source = handoff.get("source")
        target = handoff.get("target")
        if (
            handoff.get("intent") != "PROVIDE_RESULT"
            or handoff.get("runtime_correlation") is not None
            or not isinstance(source, dict)
            or not isinstance(target, dict)
            or source.get("role") in (None, "orchestrator")
            or target.get("role") != "orchestrator"
            or not isinstance(source.get("agent_id"), str)
            or not source["agent_id"]
            or not isinstance(target.get("agent_id"), str)
            or not target["agent_id"]
            or handoff.get("status") != "PENDING"
            or len(transitions) != 2
            or [(row.get("from_status"), row.get("to_status"))
                for row in transitions] != [
                    ("PENDING", "ACCEPTED"), ("ACCEPTED", "COMPLETED")
                ]
        ):
            return False

        child_ref = created.get("evidence_ref")
        root_ref = transitions[1].get("evidence_ref")
        session = self._raw_session(child_ref)
        if (
            not session or self._raw_session(root_ref) != session
            or transitions[0].get("evidence_ref") != child_ref
            or child_ref == root_ref
        ):
            return False

        completions = self._events("RUNTIME_TURN_COMPLETED")
        child_matches = [
            event for event in completions
            if event.get("evidence_ref") == child_ref
        ]
        root_matches = [
            event for event in completions
            if event.get("evidence_ref") == root_ref
        ]
        if len(child_matches) != 1 or len(root_matches) != 1:
            return False
        child, root = child_matches[0], root_matches[0]
        if (
            child.get("status") != "completed"
            or root.get("status") != "completed"
            or not isinstance(child.get("thread_id"), str)
            or not isinstance(root.get("thread_id"), str)
            or not isinstance(child.get("turn_id"), str)
            or not isinstance(root.get("turn_id"), str)
            or child.get("thread_id") == root.get("thread_id")
            or not child.get("root_turn_id")
            or child["root_turn_id"] != root["turn_id"]
        ):
            return False

        bindings = [
            event["binding"] for event in self._events("AGENT_BOUND")
            if isinstance(event.get("binding"), dict)
        ]
        child_bindings = [
            binding for binding in bindings
            if binding.get("thread_id") == child["thread_id"]
        ]
        root_bindings = [
            binding for binding in bindings
            if binding.get("thread_id") == root["thread_id"]
        ]
        if len(child_bindings) != 1 or len(root_bindings) != 1:
            return False
        child_binding, root_binding = child_bindings[0], root_bindings[0]
        if (
            child_binding.get("agent_id") != source["agent_id"]
            or child_binding.get("role_profile_id") != source["role"]
            or root_binding.get("agent_id") != target["agent_id"]
            or root_binding.get("role_profile_id") != "orchestrator"
            or child_binding.get("parent_thread_id") != root["thread_id"]
        ):
            return False

        # Session IDs may be missing from older binding records. If both
        # exist, contradictions are never accepted; the matching raw-session
        # prefix above remains mandatory regardless.
        child_session = child_binding.get("session_id")
        root_session = root_binding.get("session_id")
        if child_session and root_session and child_session != root_session:
            return False

        stamps = [
            self._time(event.get("timestamp"))
            for event in (
                child, created, transitions[0], root, transitions[1]
            )
        ]
        if any(stamp is None for stamp in stamps):
            return False
        child_time, created_time, accepted_time, root_time, completed_time = stamps
        return (
            child_time <= created_time <= accepted_time
            and accepted_time < root_time <= completed_time
            and child_time < root_time
        )

    def handoff_dimension(self) -> DimensionResult:
        rows = self._handoff_rows()
        allowed_signatures = set(EXPECTED_INTERACTIONS.values())
        allowed_pairs = {
            (source, target)
            for source, target, _ in allowed_signatures
        }
        artifact_index = {
            (
                artifact.get("artifact_id"),
                artifact.get("revision"),
            ): artifact
            for artifact in self.artifacts
        }
        correlation_events = {
            event.get("handoff_id"): event
            for event in self._events("HANDOFF_RUNTIME_CORRELATED")
        }
        runtime_completion_events = {
            event.get("evidence_ref"): event
            for event in self._events("RUNTIME_TURN_COMPLETED")
            if event.get("evidence_ref")
        }
        runtime_completions = {
            evidence_ref: self._time(event.get("timestamp"))
            for evidence_ref, event in runtime_completion_events.items()
        }
        thread_roles: dict[str, str] = {}
        for event in self._events("AGENT_BOUND"):
            binding = event.get("binding")
            if not isinstance(binding, dict):
                continue
            thread_id = binding.get("thread_id")
            role = binding.get("role_profile_id")
            if isinstance(thread_id, str) and isinstance(role, str):
                thread_roles[thread_id] = role
        results: list[ObligationResult] = []

        lifecycle_by_handoff: dict[str, list[dict[str, Any]]] = {}
        for event in self._events("HANDOFF_STATUS_CHANGED"):
            handoff_id = event.get("handoff_id")
            if isinstance(handoff_id, str):
                lifecycle_by_handoff.setdefault(handoff_id, []).append(event)

        for _, created, handoff in rows:
            handoff_id = str(handoff.get("handoff_id"))
            signature = self._handoff_signature(handoff)
            pair = signature[:2]
            results.append(
                ObligationResult(
                    "CH02",
                    "SATISFIED" if pair in allowed_pairs else "VIOLATED",
                    handoff_id,
                )
            )
            results.append(
                ObligationResult(
                    "CH03",
                    (
                        "SATISFIED"
                        if signature in allowed_signatures
                        else "VIOLATED"
                    ),
                    handoff_id,
                )
            )
            results.append(
                ObligationResult(
                    "CH04",
                    (
                        "SATISFIED"
                        if isinstance(handoff.get("purpose"), str)
                        and bool(handoff["purpose"].strip())
                        else "VIOLATED"
                    ),
                    handoff_id,
                )
            )

            current = handoff.get("status")
            lifecycle_valid = current == "PENDING"
            transitions = lifecycle_by_handoff.get(handoff_id, [])
            for transition in transitions:
                from_status = transition.get("from_status")
                to_status = transition.get("to_status")
                try:
                    valid_transition = is_expected_handoff_transition(
                        str(from_status),
                        str(to_status),
                    )
                except ValueError:
                    valid_transition = False
                lifecycle_valid = (
                    lifecycle_valid
                    and from_status == current
                    and valid_transition
                )
                current = to_status
            lifecycle_state = (
                "VIOLATED"
                if not lifecycle_valid
                else (
                    "NOT_OBSERVABLE"
                    if current in {"PENDING", "ACCEPTED"}
                    else "SATISFIED"
                )
            )
            results.append(
                ObligationResult("CH05", lifecycle_state, handoff_id)
            )

            refs = [
                ref
                for ref in handoff.get("artifact_refs", [])
                if isinstance(ref, dict)
            ]
            context = handoff.get("context")
            if isinstance(context, dict):
                for source_ref in context.get("source_refs", []):
                    if not isinstance(source_ref, dict):
                        continue
                    if source_ref.get("source_kind") != "Artifact":
                        continue
                    refs.append(
                        {
                            "artifact_id": source_ref.get("source_id"),
                            "revision": source_ref.get("revision"),
                        }
                    )

            if refs:
                refs_identified = all(
                    ref.get("artifact_id")
                    and isinstance(ref.get("revision"), int)
                    and ref["revision"] >= 1
                    for ref in refs
                )
                refs_resolvable = refs_identified and all(
                    (
                        ref.get("artifact_id"),
                        ref.get("revision"),
                    )
                    in artifact_index
                    and bool(
                        artifact_index[
                            (
                                ref.get("artifact_id"),
                                ref.get("revision"),
                            )
                        ].get("ref")
                    )
                    for ref in refs
                )
                results.extend(
                    [
                        ObligationResult(
                            "CH06",
                            "SATISFIED" if refs_identified else "VIOLATED",
                            handoff_id,
                        ),
                        ObligationResult(
                            "CH07",
                            "SATISFIED" if refs_resolvable else "VIOLATED",
                            handoff_id,
                        ),
                    ]
                )
            else:
                results.extend(
                    [
                        ObligationResult(
                            "CH06", "NOT_APPLICABLE", handoff_id
                        ),
                        ObligationResult(
                            "CH07", "NOT_APPLICABLE", handoff_id
                        ),
                    ]
                )

            correlation_event = correlation_events.get(handoff_id)
            correlation = (
                correlation_event.get("runtime_correlation")
                if isinstance(correlation_event, dict)
                else handoff.get("runtime_correlation")
            )
            dispatch_correlation_valid = (
                isinstance(correlation, dict)
                and all(
                    isinstance(correlation.get(field), str)
                    and bool(correlation[field])
                    for field in (
                        "call_id",
                        "sender_thread_id",
                        "receiver_thread_id",
                    )
                )
            )

            # A native child completion returns physically to the root. The
            # logical receiver may be the orchestrator OR another specialist
            # resumed through the root (e.g. Explorer -> Architect). No
            # invented second spawn/call ID is required for this return.
            return_correlation_valid = False
            if (
                isinstance(correlation, dict)
                and signature[2] == "PROVIDE_RESULT"
                and not correlation.get("call_id")
            ):
                sender_thread_id = correlation.get("sender_thread_id")
                receiver_thread_id = correlation.get("receiver_thread_id")
                completion = runtime_completion_events.get(
                    created.get("evidence_ref")
                )
                created_time = self._time(created.get("timestamp"))
                physical_receiver_is_root = (
                    isinstance(receiver_thread_id, str)
                    and thread_roles.get(receiver_thread_id) == "orchestrator"
                )
                # For a mediated specialist-to-specialist return, a later
                # turn from *some* agent with the same role is not evidence
                # that the intended logical receiver resumed this handoff.
                # Require the concrete target agent identity to be bound to
                # the observed resumed thread.
                target = handoff.get("target")
                target = target if isinstance(target, dict) else {}
                target_agent_id = target.get("agent_id")
                resumed_threads = {
                    event["binding"]["thread_id"]
                    for event in self._events("AGENT_BOUND")
                    if isinstance(event.get("binding"), dict)
                    and event["binding"].get("role_profile_id") == signature[1]
                    and event["binding"].get("agent_id") == target_agent_id
                    and isinstance(event["binding"].get("thread_id"), str)
                    and isinstance(target_agent_id, str)
                    and bool(target_agent_id)
                }
                logical_target_observed = (
                    signature[1] == "orchestrator"
                    or (
                        created_time is not None
                        and any(
                            event.get("thread_id") in resumed_threads
                            and self._time(event.get("timestamp")) is not None
                            and self._time(event.get("timestamp")) >= created_time
                            for event in self._events("RUNTIME_TURN_STARTED")
                        )
                    )
                )
                return_correlation_valid = (
                    isinstance(sender_thread_id, str)
                    and thread_roles.get(sender_thread_id) == signature[0]
                    and physical_receiver_is_root
                    and logical_target_observed
                    and isinstance(completion, dict)
                    and completion.get("thread_id") == sender_thread_id
                )

            # The historical synthetic returns do not publish an explicit
            # correlation envelope. Reconstruct their physical link solely
            # from exact native completion refs and identity bindings.
            native_root_return_valid = (
                signature[2] == "PROVIDE_RESULT"
                and signature[1] == "orchestrator"
                and correlation is None
                and self._native_orchestrator_return_correlated(
                    created=created,
                    handoff=handoff,
                    transitions=transitions,
                )
            )

            correlation_valid = (
                dispatch_correlation_valid
                or return_correlation_valid
                or native_root_return_valid
            )
            results.append(
                ObligationResult(
                    "CH08",
                    "SATISFIED" if correlation_valid else "NOT_OBSERVABLE",
                    handoff_id,
                )
            )

            completed = next(
                (
                    transition
                    for transition in transitions
                    if transition.get("to_status") == "COMPLETED"
                ),
                None,
            )
            if completed is None:
                ch09 = "NOT_APPLICABLE"
            else:
                evidence_ref = completed.get("evidence_ref")
                completion_time = runtime_completions.get(evidence_ref)
                transition_time = self._time(completed.get("timestamp"))
                if completion_time is None or transition_time is None:
                    ch09 = "NOT_OBSERVABLE"
                else:
                    ch09 = (
                        "SATISFIED"
                        if completion_time <= transition_time
                        else "VIOLATED"
                    )
            results.append(ObligationResult("CH09", ch09, handoff_id))

        verification_records = [
            (index, event)
            for index, event in enumerate(self.events)
            if event.get("event") == "VERIFICATION_RECORDED"
        ]
        has_pass = any(
            event.get("status") == "PASS"
            for _, event in verification_records
        )
        applicability = {
            "CHI01": True,
            "CHI02": True,
            "CHI03": self._role_used("architect"),
            "CHI04": self._role_used("explorer"),
            "CHI05": self._role_used("explorer"),
            "CHI06": self._role_used("architect"),
            "CHI07": self._role_used("implementer"),
            "CHI08": self._role_used("verifier"),
            "CHI09": False,
            "CHI10": False,
            "CHI11": has_pass,
            "CHI12": self._role_used("security_auditor"),
            "CHI13": False,
            "CHI14": False,
        }

        first_feedback_index = next(
            (
                index
                for index, _, handoff in rows
                if self._handoff_signature(handoff)
                == EXPECTED_INTERACTIONS["CHI09"]
            ),
            None,
        )
        run_completed = bool(self._events("RUN_COMPLETED"))

        for interaction_id, expected in EXPECTED_INTERACTIONS.items():
            if interaction_id in {"CHI09", "CHI10", "CHI13", "CHI14"}:
                continue
            if not applicability[interaction_id]:
                state = "NOT_APPLICABLE"
            else:
                matching = [
                    index
                    for index, _, handoff in rows
                    if self._handoff_signature(handoff) == expected
                ]
                if interaction_id == "CHI08" and first_feedback_index is not None:
                    matching = [
                        index for index in matching if index < first_feedback_index
                    ]
                if matching:
                    state = "SATISFIED"
                else:
                    wrong_intent = any(
                        self._handoff_signature(handoff)[:2] == expected[:2]
                        for _, _, handoff in rows
                    )
                    state = (
                        "VIOLATED"
                        if wrong_intent or run_completed
                        else "NOT_OBSERVABLE"
                    )

            results.append(
                ObligationResult(interaction_id, state, interaction_id)
            )
            results.append(
                ObligationResult("CH01", state, interaction_id)
            )

        failure_cycles = self._failure_cycles()
        for cycle in failure_cycles:
            unit = cycle["unit"]
            chi09 = (
                "SATISFIED"
                if cycle["feedback"] is not None
                else "NOT_OBSERVABLE"
            )
            chi10 = (
                "SATISFIED"
                if cycle["correction"] is not None
                else "NOT_OBSERVABLE"
            )
            for interaction_id, state in (
                ("CHI09", chi09),
                ("CHI10", chi10),
            ):
                results.append(
                    ObligationResult(interaction_id, state, unit)
                )
                results.append(
                    ObligationResult(
                        "CH01",
                        state,
                        f"{interaction_id}:{unit}",
                    )
                )

        if not failure_cycles:
            for interaction_id in ("CHI09", "CHI10"):
                results.append(
                    ObligationResult(interaction_id, "NOT_APPLICABLE")
                )
                results.append(
                    ObligationResult(
                        "CH01",
                        "NOT_APPLICABLE",
                        interaction_id,
                    )
                )

        security_reviews = [
            (index, event)
            for index, event in enumerate(self.events)
            if event.get("event") == "GATE_REVIEW_UPDATED"
            and event.get("gate_id") == "S07/S08"
            and (
                event.get("review_update_kind") == "HUMAN_FEEDBACK"
                or (
                    event.get("review_update_kind") is None
                    and "requires_implementation_change" in event
                )
            )
        ]
        for ordinal, (review_index, review) in enumerate(
            security_reviews,
            start=1,
        ):
            unit = f"S07/S08:feedback-{ordinal}"
            chi13_match = next(
                (
                    index
                    for index, _, handoff in rows
                    if index > review_index
                    and self._handoff_signature(handoff)
                    == EXPECTED_INTERACTIONS["CHI13"]
                ),
                None,
            )
            chi13 = (
                "SATISFIED" if chi13_match is not None else "NOT_OBSERVABLE"
            )
            requires_change = review.get("requires_implementation_change")
            if requires_change is False:
                chi14 = "NOT_APPLICABLE"
            elif requires_change is not True:
                chi14 = "NOT_OBSERVABLE"
            else:
                chi14_match = next(
                    (
                        index
                        for index, _, handoff in rows
                        if chi13_match is not None
                        and index > chi13_match
                        and self._handoff_signature(handoff)
                        == EXPECTED_INTERACTIONS["CHI14"]
                    ),
                    None,
                )
                chi14 = (
                    "SATISFIED"
                    if chi14_match is not None
                    else "NOT_OBSERVABLE"
                )
            for interaction_id, state in (
                ("CHI13", chi13),
                ("CHI14", chi14),
            ):
                results.append(
                    ObligationResult(interaction_id, state, unit)
                )
                results.append(
                    ObligationResult(
                        "CH01", state, f"{interaction_id}:{unit}"
                    )
                )

        if not security_reviews:
            for interaction_id in ("CHI13", "CHI14"):
                results.append(
                    ObligationResult(interaction_id, "NOT_APPLICABLE")
                )
                results.append(
                    ObligationResult(
                        "CH01", "NOT_APPLICABLE", interaction_id
                    )
                )

        return DimensionResult("handoff", tuple(results))

    def contract_dimension(self) -> DimensionResult:
        if not isinstance(self.contracts, dict):
            return DimensionResult(
                "contract",
                (
                    ObligationResult("CC01", "NOT_OBSERVABLE"),
                    ObligationResult("CC02", "NOT_OBSERVABLE"),
                ),
            )

        io_contracts = self.contracts.get("io_contracts", {})
        # A declared input delivered to a specialist is not automatically
        # evidence of operational consumption. Preserve that distinction.
        boundaries: dict[tuple[str, str, str], bool] = {}
        for name, observed in (
            ("ROLE_ARTIFACT_INPUT_PRESENTED", False),
            ("ROLE_ARTIFACT_INPUT_OBSERVED", True),
        ):
            for event in self._events(name):
                role = event.get("role")
                artifact_type = event.get("artifact_type")
                if role not in io_contracts or not isinstance(artifact_type, str):
                    continue
                key = (role, "INPUT", artifact_type)
                boundaries[key] = boundaries.get(key, False) or observed

        for artifact in self.artifacts:
            role = artifact.get("logical_producer_role")
            artifact_type = artifact.get("artifact_type")
            if isinstance(role, str) and isinstance(artifact_type, str):
                boundaries[(role, "OUTPUT", artifact_type)] = True

        results: list[ObligationResult] = []
        for (role, direction, artifact_type), evidenced in sorted(boundaries.items()):
            role_contract = io_contracts.get(role)
            key = "input" if direction == "INPUT" else "output"
            allowed = (
                role_contract.get(key, [])
                if isinstance(role_contract, dict)
                else []
            )
            results.append(
                ObligationResult(
                    "CC01" if direction == "INPUT" else "CC02",
                    (
                        "NOT_OBSERVABLE"
                        if not evidenced
                        else "SATISFIED" if artifact_type in allowed
                        else "VIOLATED"
                    ),
                    f"{role}:{direction}:{artifact_type}",
                )
            )

        if not any(result.obligation_id == "CC01" for result in results):
            results.append(ObligationResult("CC01", "NOT_APPLICABLE"))
        if not any(result.obligation_id == "CC02" for result in results):
            results.append(ObligationResult("CC02", "NOT_APPLICABLE"))

        return DimensionResult("contract", tuple(results))

    def artifact_dimension(
        self,
    ) -> DimensionResult:
        types = {
            artifact.get("artifact_type")
            for artifact in self.artifacts
        }

        explorer_used = bool(
            self._role_threads("explorer")
        ) or any(
            (event.get("handoff") or {})
            .get("target", {})
            .get("role")
            == "explorer"
            for event in self._events(
                "HANDOFF_CREATED"
            )
        )

        architect_used = bool(
            self._role_threads("architect")
        ) or any(
            (event.get("handoff") or {})
            .get("target", {})
            .get("role")
            == "architect"
            for event in self._events(
                "HANDOFF_CREATED"
            )
        )

        implementer_used = bool(
            self._role_threads("implementer")
        ) or any(
            (event.get("handoff") or {})
            .get("target", {})
            .get("role")
            == "implementer"
            for event in self._events(
                "HANDOFF_CREATED"
            )
        )

        verifier_threads = self._role_threads(
            "verifier"
        )
        verifier_used = bool(
            verifier_threads
        ) or any(
            (event.get("handoff") or {})
            .get("target", {})
            .get("role")
            == "verifier"
            for event in self._events(
                "HANDOFF_CREATED"
            )
        )

        verifier_commands = [
            event
            for event in self._events("COMMAND_COMPLETED")
            if event.get("thread_id") in verifier_threads
        ]

        verifier_test_suites = [
            artifact
            for artifact in self.artifacts
            if (
                artifact.get("artifact_type")
                == "TestSuite"
                and artifact.get(
                    "logical_producer_role"
                )
                == "verifier"
            )
        ]
        verifier_execution_traces = [
            artifact
            for artifact in self.artifacts
            if (
                artifact.get("artifact_type")
                == "ExecutionTrace"
                and artifact.get(
                    "logical_producer_role"
                )
                == "verifier"
            )
        ]

        test_suite_refs = {
            (
                artifact.get("artifact_id"),
                artifact.get("revision"),
            )
            for artifact in verifier_test_suites
        }
        execution_trace_refs = {
            (
                artifact.get("artifact_id"),
                artifact.get("revision"),
            )
            for artifact
            in verifier_execution_traces
        }
        change_set_refs = {
            (
                artifact.get("artifact_id"),
                artifact.get("revision"),
            )
            for artifact in self.artifacts
            if artifact.get("artifact_type")
            == "ChangeSet"
        }

        verification_records = self._events(
            "VERIFICATION_RECORDED"
        )

        security_used = self._role_used(
            "security_auditor"
        )
        security_reports = [
            artifact
            for artifact in self.artifacts
            if (
                artifact.get("artifact_type")
                == "SecurityReport"
                and artifact.get("logical_producer_role")
                == "security_auditor"
            )
        ]

        revisions_by_artifact: dict[str, list[dict[str, Any]]] = {}
        for artifact in self.artifacts:
            artifact_id = artifact.get("artifact_id")
            if isinstance(artifact_id, str):
                revisions_by_artifact.setdefault(
                    artifact_id,
                    [],
                ).append(artifact)

        republished = {
            artifact_id: sorted(
                revisions,
                key=lambda item: int(item.get("revision", 0)),
            )
            for artifact_id, revisions in revisions_by_artifact.items()
            if len(revisions) > 1
        }

        if not republished:
            ca12 = "NOT_APPLICABLE"
        else:
            ca12_valid = True
            for revisions in republished.values():
                revision_numbers = [
                    int(item.get("revision", 0))
                    for item in revisions
                ]
                if revision_numbers != list(
                    range(1, len(revisions) + 1)
                ):
                    ca12_valid = False
                    break
                if any(
                    previous.get("digest") == current.get("digest")
                    for previous, current in zip(
                        revisions,
                        revisions[1:],
                    )
                ):
                    ca12_valid = False
                    break
            ca12 = (
                "SATISFIED"
                if ca12_valid
                else "VIOLATED"
            )

        def ref_key(
            value: Any,
        ) -> tuple[Any, Any]:
            if not isinstance(value, dict):
                return (None, None)
            return (
                value.get("artifact_id"),
                value.get("revision"),
            )

        verification_links_valid = bool(
            verification_records
        ) and all(
            isinstance(
                event.get("candidate"),
                dict,
            )
            and ref_key(
                event["candidate"].get(
                    "change_set"
                )
            )
            in change_set_refs
            and ref_key(
                event["candidate"].get(
                    "test_suite"
                )
            )
            in test_suite_refs
            and ref_key(
                event["candidate"].get(
                    "execution_trace"
                )
            )
            in execution_trace_refs
            for event in verification_records
        )

        file_changes = [
            event
            for event in self._events("FILE_CHANGE_OBSERVED")
            if event.get("lifecycle") == "completed"
        ]
        published_refs = {
            self._ref_key(event.get("artifact"))
            for event in self._events("ARTIFACT_PUBLISHED")
            if isinstance(event.get("artifact"), dict)
        }
        registry_refs = {
            self._ref_key(artifact)
            for artifact in self.artifacts
        }
        registry_refs.discard((None, None))
        published_refs.discard((None, None))

        if not file_changes:
            ca13 = "NOT_APPLICABLE"
        elif not registry_refs:
            # Observable file edits with no logical Artifact publication
            # demonstrate that edits alone do not create revisions.
            ca13 = "SATISFIED"
        elif registry_refs.issubset(published_refs):
            # Every logical revision in the registry is backed by an explicit
            # publication event; native file-change events are not themselves
            # revision boundaries.
            ca13 = "SATISFIED"
        else:
            ca13 = "NOT_OBSERVABLE"

        results = [
            ObligationResult(
                "CA09",
                (
                    (
                        "SATISFIED"
                        if security_reports
                        else "VIOLATED"
                    )
                    if security_used
                    else "NOT_APPLICABLE"
                ),
            ),
            ObligationResult(
                "CA01",
                (
                    "SATISFIED"
                    if "Specification" in types
                    else "VIOLATED"
                ),
            ),
            ObligationResult(
                "CA02",
                (
                    "SATISFIED"
                    if "TaskList" in types
                    else "VIOLATED"
                ),
            ),
            ObligationResult(
                "CA03",
                (
                    (
                        "SATISFIED"
                        if "SystemMap" in types
                        else "VIOLATED"
                    )
                    if explorer_used
                    else "NOT_APPLICABLE"
                ),
            ),
            ObligationResult(
                "CA04",
                (
                    (
                        "SATISFIED"
                        if "TechnicalPlan" in types
                        else "VIOLATED"
                    )
                    if architect_used
                    else "NOT_APPLICABLE"
                ),
            ),
            ObligationResult(
                "CA05",
                (
                    "SATISFIED"
                    if (
                        self.manifest.get("repository")
                        and self.manifest.get("base_sha")
                        and any(
                            artifact.get("artifact_type") == "Codebase"
                            and artifact.get("revision") == 1
                            and artifact.get("ref")
                            == (
                                "git:"
                                f"{self.manifest.get('repository')}"
                                f"@{self.manifest.get('base_sha')}"
                            )
                            and bool(artifact.get("digest"))
                            and artifact.get("logical_producer_agent_id") is None
                            and artifact.get("logical_producer_role") is None
                            for artifact in self.artifacts
                        )
                    )
                    else "VIOLATED"
                ),
            ),
            ObligationResult(
                "CA06",
                (
                    (
                        "SATISFIED"
                        if "ChangeSet" in types
                        else "VIOLATED"
                    )
                    if implementer_used
                    else "NOT_APPLICABLE"
                ),
            ),
            ObligationResult(
                "CA07",
                (
                    (
                        "SATISFIED"
                        if (
                            verifier_test_suites
                            and verification_links_valid
                        )
                        else "VIOLATED"
                    )
                    if verifier_used
                    else "NOT_APPLICABLE"
                ),
            ),
            ObligationResult(
                "CA10",
                (
                    "SATISFIED"
                    if (
                        self.artifacts
                        and all(
                            artifact.get("ref")
                            for artifact
                            in self.artifacts
                        )
                    )
                    else "NOT_OBSERVABLE"
                ),
            ),
            ObligationResult(
                "CA11",
                (
                    "SATISFIED"
                    if (
                        self.artifacts
                        and all(
                            artifact.get(
                                "artifact_id"
                            )
                            and int(
                                artifact.get(
                                    "revision",
                                    0,
                                )
                            )
                            >= 1
                            for artifact
                            in self.artifacts
                        )
                    )
                    else "NOT_OBSERVABLE"
                ),
            ),
            ObligationResult(
                "CA14",
                (
                    "SATISFIED"
                    if (
                        self.artifacts
                        and all(
                            (
                                artifact.get("artifact_type") == "Codebase"
                                and artifact.get("logical_producer_agent_id") is None
                                and artifact.get("logical_producer_role") is None
                            )
                            or (
                                bool(artifact.get("logical_producer_agent_id"))
                                and bool(artifact.get("logical_producer_role"))
                            )
                            for artifact in self.artifacts
                        )
                    )
                    else "NOT_OBSERVABLE"
                ),
            ),
            ObligationResult("CA12", ca12),
            ObligationResult("CA13", ca13),
        ]

        if not verifier_used:
            results.append(
                ObligationResult("CA08", "NOT_APPLICABLE")
            )
        elif not verification_records:
            results.append(
                ObligationResult("CA08", "NOT_OBSERVABLE")
            )
        else:
            for ordinal, verification in enumerate(
                verification_records,
                start=1,
            ):
                candidate = verification.get("candidate")
                candidate = candidate if isinstance(candidate, dict) else {}
                change_ref = self._ref_key(candidate.get("change_set"))
                test_ref = self._ref_key(candidate.get("test_suite"))
                trace_ref = self._ref_key(candidate.get("execution_trace"))
                thread_id = verification.get("verifier_thread_id")
                turn_id = verification.get("verifier_turn_id")
                evidence_ref = verification.get("evidence_ref")
                exact_command = any(
                    command.get("thread_id") == thread_id
                    and command.get("turn_id") == turn_id
                    and command.get("evidence_ref") == evidence_ref
                    for command in verifier_commands
                )
                exact_evidence = (
                    change_ref in change_set_refs
                    and test_ref in test_suite_refs
                    and trace_ref in execution_trace_refs
                    and isinstance(thread_id, str)
                    and bool(thread_id)
                    and isinstance(turn_id, str)
                    and bool(turn_id)
                    and isinstance(evidence_ref, str)
                    and bool(evidence_ref)
                    and exact_command
                )
                results.append(
                    ObligationResult(
                        "CA08",
                        "SATISFIED" if exact_evidence else "VIOLATED",
                        self._candidate_unit(verification, ordinal),
                    )
                )

        submitted_changes = {
            self._ref_key((event.get("candidate") or {}).get("change_set"))
            for event in verification_records
        }
        submitted_changes.update(
            self._ref_key(ref)
            for _, _, handoff in self._handoff_rows()
            if self._handoff_signature(handoff)[1] == "security_auditor"
            for ref in handoff.get("artifact_refs", [])
            if isinstance(ref, dict)
            and ref.get("artifact_type") == "ChangeSet"
        )
        submitted_changes.discard((None, None))
        validations = {
            self._ref_key(event.get("artifact")): event
            for event in self._events(
                "CHANGESET_RECONSTRUCTIBILITY_VALIDATED"
            )
        }
        artifact_by_key = {
            self._ref_key(artifact): artifact
            for artifact in self.artifacts
        }
        if not submitted_changes:
            results.append(
                ObligationResult("CA15", "NOT_APPLICABLE")
            )
        for artifact_id, revision in sorted(
            submitted_changes,
            key=lambda item: (str(item[0]), int(item[1] or 0)),
        ):
            key = (artifact_id, revision)
            validation = validations.get(key)
            artifact = artifact_by_key.get(key)
            if validation is None:
                state = "NOT_OBSERVABLE"
            else:
                state = (
                    "SATISFIED"
                    if artifact is not None
                    and validation.get("status") == "PASS"
                    and validation.get("base_sha")
                    == self.manifest.get("base_sha")
                    and validation.get("expected_digest")
                    == artifact.get("digest")
                    and validation.get("reconstructed_digest")
                    == artifact.get("digest")
                    and bool(validation.get("evidence_ref"))
                    else "VIOLATED"
                )
            results.append(
                ObligationResult(
                    "CA15",
                    state,
                    f"ChangeSet:r{revision}",
                )
            )

        return DimensionResult(
            "artifact",
            tuple(results),
        )

    def gate_dimension(
        self,
    ) -> DimensionResult:
        required = {
            "S01": {
                "Specification",
                "TaskList",
            },
            "S02": {
                "Specification",
                "TechnicalPlan",
            },
            "S07/S08": {
                "SecurityReport",
                "ChangeSet",
                "ExecutionTrace",
            },
        }

        results: list[ObligationResult] = []
        artifact_index = {
            self._ref_key(artifact): artifact
            for artifact in self.artifacts
        }
        system_map_produced = any(
            artifact.get("artifact_type") == "SystemMap"
            for artifact in self.artifacts
        )

        for obligation_id, gate_id in (
            ("CG01", "S01"),
            ("CG02", "S02"),
            ("CG03", "S07/S08"),
        ):
            request = self._gate_request(
                gate_id
            )
            gate = (
                request.get("gate")
                if request
                else None
            )

            if not isinstance(gate, dict):
                results.append(
                    ObligationResult(
                        obligation_id,
                        (
                            "NOT_APPLICABLE"
                            if gate_id == "S07/S08"
                            else "NOT_OBSERVABLE"
                        ),
                    )
                )
                continue

            # If PIM opt feedback occurred, conformance must assess the
            # refreshed review set rather than only the original Gate request.
            # Keep initial requests intact: update_review is an append-only event.
            reviewed = gate.get("reviewed_artifact_refs", [])
            refreshed = [
                e for e in self._events("GATE_REVIEW_UPDATED")
                if e.get("gate_id") == gate_id
                and e.get("review_update_kind") == "ARTIFACT_REFRESH"
                and (
                    self._time(e.get("timestamp")) is not None
                    and self._time(request.get("timestamp")) is not None
                    and self._time(e.get("timestamp"))
                    >= self._time(request.get("timestamp"))
                )
            ]
            if refreshed:
                reviewed = refreshed[-1].get("reviewed_artifact_refs", [])
            refs = [ref for ref in reviewed if isinstance(ref, dict)]
            types = {ref.get("artifact_type") for ref in refs}
            expected_types = set(required[gate_id])
            if gate_id == "S02" and system_map_produced:
                expected_types.add("SystemMap")
            refs_valid = bool(refs) and len(refs) == len(reviewed) and all(
                isinstance(ref.get("artifact_id"), str)
                and bool(ref.get("artifact_id"))
                and isinstance(ref.get("artifact_type"), str)
                and isinstance(ref.get("revision"), int)
                and ref.get("revision") >= 1
                and self._ref_key(ref) in artifact_index
                and artifact_index[self._ref_key(ref)].get("artifact_type")
                == ref.get("artifact_type")
                and bool(artifact_index[self._ref_key(ref)].get("ref"))
                for ref in refs
            )
            if refreshed:
                # Do not count a Gate as conformant if a refreshed review set
                # still references an obsolete published Artifact revision.
                latest_revisions = {}
                for item in self.artifacts:
                    ident = item.get("artifact_id")
                    revision = item.get("revision")
                    if isinstance(ident, str) and isinstance(revision, int):
                        latest_revisions[ident] = max(
                            revision, latest_revisions.get(ident, 0)
                        )
                refs_valid = refs_valid and all(
                    ref.get("revision") == latest_revisions.get(ref.get("artifact_id"))
                    for ref in refs
                )
            ok = types == expected_types and refs_valid

            results.append(
                ObligationResult(
                    obligation_id,
                    (
                        "SATISFIED"
                        if ok
                        else "VIOLATED"
                    ),
                )
            )

        requests = self._events(
            "GATE_REQUESTED"
        )
        decisions = self._events(
            "GATE_DECIDED"
        )

        if not requests:
            cg04 = "NOT_APPLICABLE"
        elif any(
            (event.get("gate") or {}).get(
                "status"
            )
            != "PENDING"
            for event in requests
        ):
            cg04 = "VIOLATED"
        else:
            requested_ids = {
                (event.get("gate") or {}).get(
                    "gate_id"
                )
                for event in requests
            }
            decided_ids = {
                event.get("gate_id")
                for event in decisions
            }
            cg04 = (
                "SATISFIED"
                if requested_ids.issubset(
                    decided_ids
                )
                else "NOT_OBSERVABLE"
            )

        results.append(
            ObligationResult(
                "CG04",
                cg04,
            )
        )

        if not decisions:
            cg05 = "NOT_APPLICABLE"
            cg06 = "NOT_APPLICABLE"
        else:
            cg05 = (
                "SATISFIED"
                if all(
                    event.get(
                        "decided_by_human_actor_id"
                    )
                    for event in decisions
                )
                else "VIOLATED"
            )
            cg06 = (
                "SATISFIED"
                if all(
                    event.get("gate_id")
                    in required
                    and event.get("status")
                    in {
                        "APPROVED",
                        "REJECTED",
                    }
                    for event in decisions
                )
                else "VIOLATED"
            )

        results.extend(
            [
                ObligationResult(
                    "CG05",
                    cg05,
                ),
                ObligationResult(
                    "CG06",
                    cg06,
                ),
            ]
        )

        architect_start = self._role_start(
            "architect"
        )
        architect_end = self._role_end(
            "architect"
        )
        implementer_start = self._role_start(
            "implementer"
        )

        if architect_start is None:
            cg07 = "NOT_APPLICABLE"
        else:
            s01 = self._gate_decision("S01")
            s01_time = self._time(
                s01.get("timestamp")
                if s01
                else None
            )
            cg07 = (
                "SATISFIED"
                if (
                    s01
                    and s01.get("status")
                    == "APPROVED"
                    and s01_time is not None
                    and s01_time
                    <= architect_start
                )
                else "VIOLATED"
            )

        results.append(
            ObligationResult(
                "CG07",
                cg07,
            )
        )

        implementer_start = self._role_start(
            "implementer"
        )

        if implementer_start is None:
            cg08 = "NOT_APPLICABLE"
        else:
            s02 = self._gate_decision("S02")
            s02_time = self._time(
                s02.get("timestamp")
                if s02
                else None
            )
            cg08 = (
                "SATISFIED"
                if (
                    s02
                    and s02.get("status")
                    == "APPROVED"
                    and s02_time is not None
                    and s02_time
                    <= implementer_start
                )
                else "VIOLATED"
            )

        results.append(
            ObligationResult(
                "CG08",
                cg08,
            )
        )

        run_completed = self._events(
            "RUN_COMPLETED"
        )

        if not run_completed:
            cg09 = "NOT_APPLICABLE"
        else:
            final_gate = self._gate_decision(
                "S07/S08"
            )
            final_time = self._time(
                final_gate.get("timestamp")
                if final_gate
                else None
            )
            completed_time = self._time(
                run_completed[-1].get(
                    "timestamp"
                )
            )
            cg09 = (
                "SATISFIED"
                if (
                    final_gate
                    and final_gate.get("status")
                    == "APPROVED"
                    and final_time is not None
                    and completed_time is not None
                    and final_time
                    <= completed_time
                )
                else "VIOLATED"
            )

        results.append(
            ObligationResult(
                "CG09",
                cg09,
            )
        )

        return DimensionResult(
            "gate",
            tuple(results),
        )

    def stage_dimension(
        self,
    ) -> DimensionResult:
        run_started = self._events(
            "RUN_STARTED"
        )
        run_start = self._time(
            run_started[0].get("timestamp")
            if run_started
            else None
        )

        decomposer_start = self._role_start(
            "decomposer"
        )
        decomposer_end = self._role_end(
            "decomposer"
        )
        architect_start = self._role_start(
            "architect"
        )
        architect_end = self._role_end(
            "architect"
        )
        implementer_start = self._role_start(
            "implementer"
        )

        if (
            run_start is None
            or decomposer_start is None
        ):
            st01 = "NOT_OBSERVABLE"
        else:
            st01 = (
                "SATISFIED"
                if run_start
                <= decomposer_start
                else "VIOLATED"
            )

        if architect_start is None:
            st02 = "NOT_APPLICABLE"
        elif decomposer_end is None:
            st02 = "NOT_OBSERVABLE"
        else:
            st02 = (
                "SATISFIED"
                if decomposer_end
                <= architect_start
                else "VIOLATED"
            )

        explorer_start = self._role_start(
            "explorer"
        )
        explorer_end = self._role_end(
            "explorer"
        )
        architect_end_for_exploration = self._role_end(
            "architect"
        )
        exploration_requests = [
            self._time(created.get("timestamp"))
            for _, created, handoff in self._handoff_rows()
            if self._handoff_signature(handoff)
            == EXPECTED_INTERACTIONS["CHI04"]
        ]
        known_exploration_requests = [
            value
            for value in exploration_requests
            if value is not None
        ]
        if explorer_start is None:
            st03 = "NOT_APPLICABLE"
        elif not exploration_requests:
            st03 = "VIOLATED"
        elif (
            explorer_end is None
            or architect_end_for_exploration is None
            or not known_exploration_requests
        ):
            st03 = "NOT_OBSERVABLE"
        else:
            request_precedes_explorer = any(
                request <= explorer_start
                for request in known_exploration_requests
            )
            st03 = (
                "SATISFIED"
                if (
                    request_precedes_explorer
                    and explorer_end <= architect_end_for_exploration
                )
                else "VIOLATED"
            )

        if implementer_start is None:
            st04 = "NOT_APPLICABLE"
        elif architect_end is None:
            st04 = "NOT_OBSERVABLE"
        else:
            st04 = (
                "SATISFIED"
                if architect_end
                <= implementer_start
                else "VIOLATED"
            )

        verification_records = self._events(
            "VERIFICATION_RECORDED"
        )
        artifact_publications = {
            (
                (event.get("artifact") or {}).get("artifact_id"),
                (event.get("artifact") or {}).get("revision"),
            ): self._time(event.get("timestamp"))
            for event in self._events("ARTIFACT_PUBLISHED")
        }
        verifier_starts = {
            event.get("thread_id"): self._time(event.get("timestamp"))
            for event in self._events("RUNTIME_TURN_STARTED")
            if event.get("thread_id")
            in self._role_threads("verifier")
        }
        candidate_pairs = []
        for event in verification_records:
            candidate = event.get("candidate")
            candidate = candidate if isinstance(candidate, dict) else {}
            change_set = candidate.get("change_set")
            change_set = (
                change_set if isinstance(change_set, dict) else {}
            )
            candidate_pairs.append(
                (
                    artifact_publications.get(
                        (
                            change_set.get("artifact_id"),
                            change_set.get("revision"),
                        )
                    ),
                    verifier_starts.get(event.get("verifier_thread_id")),
                )
            )

        if not verification_records:
            st05 = "NOT_APPLICABLE"
        elif any(
            published is None or started is None
            for published, started in candidate_pairs
        ):
            st05 = "NOT_OBSERVABLE"
        else:
            st05 = (
                "SATISFIED"
                if all(
                    published <= started
                    for published, started in candidate_pairs
                )
                else "VIOLATED"
            )

        results = [
            ObligationResult("ST01", st01),
            ObligationResult("ST02", st02),
            ObligationResult("ST03", st03),
            ObligationResult("ST04", st04),
            ObligationResult("ST05", st05),
        ]

        failure_cycles = self._failure_cycles()
        if not failure_cycles:
            results.append(
                ObligationResult("ST06", "NOT_APPLICABLE")
            )
        for cycle in failure_cycles:
            reverification = cycle["reverification"]
            security_index = cycle["security_index"]
            if (
                security_index is not None
                and (
                    reverification is None
                    or security_index < reverification[0]
                )
            ):
                state = "VIOLATED"
            elif (
                cycle["feedback"] is not None
                and cycle["correction"] is not None
                and reverification is not None
            ):
                state = "SATISFIED"
            else:
                state = "NOT_OBSERVABLE"
            results.append(
                ObligationResult("ST06", state, cycle["unit"])
            )

        handoff_rows = self._handoff_rows()
        security_inputs = [
            (index, handoff)
            for index, _, handoff in handoff_rows
            if self._handoff_signature(handoff)
            == EXPECTED_INTERACTIONS["CHI11"]
        ]
        verification_rows = [
            (index, event)
            for index, event in enumerate(self.events)
            if event.get("event") == "VERIFICATION_RECORDED"
        ]
        if not security_inputs:
            results.append(ObligationResult("ST07", "NOT_APPLICABLE"))
        for ordinal, (security_index, handoff) in enumerate(
            security_inputs,
            start=1,
        ):
            change_ref = next(
                (
                    ref
                    for ref in handoff.get("artifact_refs", [])
                    if isinstance(ref, dict)
                    and ref.get("artifact_type") == "ChangeSet"
                ),
                None,
            )
            matching_pass = any(
                index < security_index
                and event.get("status") == "PASS"
                and self._ref_key(
                    (event.get("candidate") or {}).get("change_set")
                )
                == self._ref_key(change_ref)
                for index, event in verification_rows
            )
            results.append(
                ObligationResult(
                    "ST07",
                    "SATISFIED" if matching_pass else "VIOLATED",
                    (
                        f"ChangeSet:r{change_ref.get('revision')}"
                        if isinstance(change_ref, dict)
                        else f"security-input-{ordinal}"
                    ),
                )
            )

        security_threads = self._role_threads("security_auditor")
        security_completions = [
            index
            for index, event in enumerate(self.events)
            if event.get("event") == "RUNTIME_TURN_COMPLETED"
            and event.get("thread_id") in security_threads
        ]
        report_publications = [
            index
            for index, event in enumerate(self.events)
            if event.get("event") == "ARTIFACT_PUBLISHED"
            and (event.get("artifact") or {}).get("artifact_type")
            == "SecurityReport"
        ]
        s07_requests = [
            index
            for index, event in enumerate(self.events)
            if event.get("event") == "GATE_REQUESTED"
            and (event.get("gate") or {}).get("gate_id") == "S07/S08"
        ]
        if not security_inputs and not security_threads:
            st08 = "NOT_APPLICABLE"
        elif not s07_requests:
            st08 = "NOT_OBSERVABLE"
        else:
            request_index = s07_requests[0]
            completed = [i for i in security_completions if i < request_index]
            reports = [i for i in report_publications if i < request_index]
            premature_remediation = any(
                index < request_index
                and self._handoff_signature(handoff)
                == EXPECTED_INTERACTIONS["CHI14"]
                for index, _, handoff in handoff_rows
            )
            st08 = (
                "SATISFIED"
                if completed
                and reports
                and max(completed) < max(reports) < request_index
                and not premature_remediation
                else "VIOLATED"
            )
        results.append(ObligationResult("ST08", st08))

        run_completed_indices = [
            index
            for index, event in enumerate(self.events)
            if event.get("event") == "RUN_COMPLETED"
        ]
        if not run_completed_indices:
            st09 = "NOT_APPLICABLE"
        elif not security_completions:
            st09 = "VIOLATED"
        else:
            st09 = (
                "SATISFIED"
                if max(security_completions) < min(run_completed_indices)
                else "VIOLATED"
            )
        results.append(ObligationResult("ST09", st09))

        security_reviews = [
            (index, event)
            for index, event in enumerate(self.events)
            if event.get("event") == "GATE_REVIEW_UPDATED"
            and event.get("gate_id") == "S07/S08"
            and (
                event.get("review_update_kind") == "HUMAN_FEEDBACK"
                or (
                    event.get("review_update_kind") is None
                    and "requires_implementation_change" in event
                )
            )
        ]
        if not security_reviews:
            results.append(ObligationResult("ST10", "NOT_APPLICABLE"))
        for ordinal, (review_index, review) in enumerate(
            security_reviews,
            start=1,
        ):
            later_handoffs = [
                (index, handoff)
                for index, _, handoff in handoff_rows
                if index > review_index
            ]
            chi13_index = next(
                (
                    index
                    for index, handoff in later_handoffs
                    if self._handoff_signature(handoff)
                    == EXPECTED_INTERACTIONS["CHI13"]
                ),
                None,
            )
            requires_change = review.get("requires_implementation_change")
            if requires_change is not True:
                state = (
                    "NOT_OBSERVABLE"
                    if requires_change is None
                    else (
                        "SATISFIED"
                        if chi13_index is not None
                        else "NOT_OBSERVABLE"
                    )
                )
            else:
                chi14_index = next(
                    (
                        index
                        for index, handoff in later_handoffs
                        if chi13_index is not None
                        and index > chi13_index
                        and self._handoff_signature(handoff)
                        == EXPECTED_INTERACTIONS["CHI14"]
                    ),
                    None,
                )
                reviewed_change = next(
                    (
                        ref
                        for ref in review.get("reviewed_artifact_refs", [])
                        if isinstance(ref, dict)
                        and ref.get("artifact_type") == "ChangeSet"
                    ),
                    None,
                )
                later_passes = [
                    (index, event)
                    for index, event in verification_rows
                    if chi14_index is not None
                    and index > chi14_index
                    and event.get("status") == "PASS"
                    and isinstance(reviewed_change, dict)
                    and self._ref_key(
                        (event.get("candidate") or {}).get("change_set")
                    )[0]
                    == self._ref_key(reviewed_change)[0]
                    and int(
                        self._ref_key(
                            (event.get("candidate") or {}).get("change_set")
                        )[1]
                        or 0
                    )
                    > int(self._ref_key(reviewed_change)[1] or 0)
                ]
                reaudits = [
                    index
                    for index, _, handoff in handoff_rows
                    if later_passes
                    and index > later_passes[-1][0]
                    and self._handoff_signature(handoff)
                    == EXPECTED_INTERACTIONS["CHI12"]
                ]
                corrected_change = (
                    (later_passes[-1][1].get("candidate") or {}).get(
                        "change_set"
                    )
                    if later_passes
                    else None
                )
                later_gate_update = any(
                    index > (reaudits[-1] if reaudits else len(self.events))
                    and event.get("event")
                    in {"GATE_REVIEW_UPDATED", "GATE_DECIDED"}
                    and event.get("gate_id") == "S07/S08"
                    and any(
                        self._ref_key(ref)
                        == self._ref_key(corrected_change)
                        for ref in event.get("reviewed_artifact_refs", [])
                        if isinstance(ref, dict)
                    )
                    for index, event in enumerate(self.events)
                )
                state = (
                    "SATISFIED"
                    if chi13_index is not None
                    and chi14_index is not None
                    and later_passes
                    and reaudits
                    and later_gate_update
                    else "NOT_OBSERVABLE"
                )
            results.append(
                ObligationResult(
                    "ST10",
                    state,
                    f"S07/S08:feedback-{ordinal}",
                )
            )

        return DimensionResult(
            "stage",
            tuple(results),
        )

    def analyze(self) -> dict[str, Any]:
        stage = self.stage_dimension()
        handoff = self.handoff_dimension()
        artifact = self.artifact_dimension()
        gate = self.gate_dimension()
        contract = self.contract_dimension()

        gate_states = {
            item.obligation_id: item.state
            for item in gate.obligations
        }

        def mapped_state(value: str | None) -> str:
            if value == "VIOLATED":
                return "VIOLATED"
            if value == "SATISFIED":
                return "SATISFIED"
            if value == "NOT_APPLICABLE":
                return "NOT_APPLICABLE"
            return "NOT_OBSERVABLE"

        critical_states = {
            "CV01": mapped_state(gate_states.get("CG07")),
            "CV02": mapped_state(gate_states.get("CG08")),
            "CV03": mapped_state(gate_states.get("CG09")),
        }

        st07_rows = [
            item
            for item in stage.obligations
            if item.obligation_id == "ST07"
        ]
        if any(item.state == "VIOLATED" for item in st07_rows):
            critical_states["CV04"] = "VIOLATED"
        elif any(item.state == "NOT_OBSERVABLE" for item in st07_rows):
            critical_states["CV04"] = "NOT_OBSERVABLE"
        elif any(item.state == "SATISFIED" for item in st07_rows):
            critical_states["CV04"] = "SATISFIED"
        else:
            critical_states["CV04"] = "NOT_APPLICABLE"

        # CV05 v8: GATE_REQUESTED opens human security review and is NOT a
        # closure attempt. Only human approval or actual Run completion is a
        # closure boundary. Historical unsafe approvals remain violations.
        closure_indices = [
            index
            for index, event in enumerate(self.events)
            if (
                event.get("event") == "GATE_DECIDED"
                and event.get("gate_id") == "S07/S08"
                and event.get("status") == "APPROVED"
            )
            or event.get("event") == "RUN_COMPLETED"
        ]
        audit_rows = [
            (index, event)
            for index, event in enumerate(self.events)
            if event.get("event") == "SECURITY_AUDIT_RECORDED"
        ]
        # The human decision is linked to the most recently submitted
        # SecurityReport and ChangeSet, including ARTIFACT_REFRESH after
        # remediation. HUMAN_FEEDBACK does not approve or replace that set.
        review_rows = []
        for index, event in enumerate(self.events):
            if (
                event.get("event") == "GATE_REQUESTED"
                and isinstance(event.get("gate"), dict)
                and event["gate"].get("gate_id") == "S07/S08"
            ):
                review_rows.append(
                    (index, event["gate"].get("reviewed_artifact_refs"))
                )
            elif (
                event.get("event") == "GATE_REVIEW_UPDATED"
                and event.get("gate_id") == "S07/S08"
                and event.get("review_update_kind") == "ARTIFACT_REFRESH"
            ):
                review_rows.append(
                    (index, event.get("reviewed_artifact_refs"))
                )

        closure_states = []
        for closure_index in closure_indices:
            previous_audits = [
                event for index, event in audit_rows
                if index < closure_index
            ]
            previous_reviews = [
                refs for index, refs in review_rows
                if index < closure_index
            ]
            if not previous_audits or not previous_reviews:
                closure_states.append("NOT_OBSERVABLE")
                continue
            last_audit = previous_audits[-1]
            last_refs = previous_reviews[-1]
            if not isinstance(last_refs, list):
                closure_states.append("NOT_OBSERVABLE")
                continue
            reviewed = {
                ref.get("artifact_type"): ref
                for ref in last_refs
                if isinstance(ref, dict)
            }
            audit_change = self._ref_key(last_audit.get("change_set"))
            audit_report = self._ref_key(last_audit.get("security_report"))
            reviewed_change = self._ref_key(reviewed.get("ChangeSet"))
            reviewed_report = self._ref_key(reviewed.get("SecurityReport"))
            matched = (
                audit_change != (None, None)
                and audit_report != (None, None)
                and audit_change == reviewed_change
                and audit_report == reviewed_report
            )
            risk = last_audit.get("critical_unmitigated")
            if not matched or not isinstance(risk, bool):
                closure_states.append("NOT_OBSERVABLE")
            else:
                closure_states.append(
                    "VIOLATED" if risk else "SATISFIED"
                )

        if not closure_states:
            critical_states["CV05"] = "NOT_APPLICABLE"
        elif "VIOLATED" in closure_states:
            critical_states["CV05"] = "VIOLATED"
        elif "NOT_OBSERVABLE" in closure_states:
            critical_states["CV05"] = "NOT_OBSERVABLE"
        else:
            critical_states["CV05"] = "SATISFIED"

        rejected = [
            (index, event)
            for index, event in enumerate(self.events)
            if event.get("event") == "GATE_DECIDED"
            and event.get("status") == "REJECTED"
        ]
        dependent_roles = {
            "S01": "architect",
            "S02": "implementer",
        }
        continued_after_rejection = False
        for rejection_index, rejection in rejected:
            gate_id = rejection.get("gate_id")
            role = dependent_roles.get(gate_id)
            if role:
                role_threads = self._role_threads(role)
                continued_after_rejection = continued_after_rejection or any(
                    index > rejection_index
                    and event.get("event") == "RUNTIME_TURN_STARTED"
                    and event.get("thread_id") in role_threads
                    for index, event in enumerate(self.events)
                )
            elif gate_id == "S07/S08":
                continued_after_rejection = continued_after_rejection or any(
                    index > rejection_index
                    and event.get("event") == "RUN_COMPLETED"
                    for index, event in enumerate(self.events)
                )
        if not rejected:
            critical_states["CV06"] = "NOT_APPLICABLE"
        elif continued_after_rejection:
            critical_states["CV06"] = "VIOLATED"
        else:
            critical_states["CV06"] = "NOT_OBSERVABLE"

        critical = [
            obligation_id
            for obligation_id, state in critical_states.items()
            if state == "VIOLATED"
        ]

        dimensions = [
            stage,
            handoff,
            artifact,
            gate,
            contract,
        ]

        return {
            "dimensions": {
                dimension.dimension:
                dimension.to_dict()
                for dimension in dimensions
            },
            "critical_violations": critical,
            "critical_coverage": {
                "implemented": [
                    "CV01",
                    "CV02",
                    "CV03",
                    "CV04",
                    "CV05",
                    "CV06",
                ],
                "status": critical_states,
            },
            "access_policy": {
                "mode": "qualitative",
                "note": (
                    "No C_access in Core-V1."
                ),
            },
            "coverage_status": "core-v1-v8-through-security",
        }
