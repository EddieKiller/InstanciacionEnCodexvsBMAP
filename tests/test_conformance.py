from core_v1.conformance import DimensionResult, ObligationResult


def test_formulas():
    d=DimensionResult("x",(ObligationResult("1","SATISFIED"),ObligationResult("2","SATISFIED"),
                           ObligationResult("3","VIOLATED"),ObligationResult("4","NOT_OBSERVABLE"),
                           ObligationResult("5","NOT_APPLICABLE")))
    out=d.to_dict()
    assert out["C_d"]==2/3
    assert out["E_d"]==3/4


def test_no_evidence_is_not_full_conformance():
    d=DimensionResult("x",(ObligationResult("1","NOT_OBSERVABLE"),)).to_dict()
    assert d["C_d"] is None
    assert d["E_d"]==0


from core_v1.conformance import ConformanceAnalyzer


def test_early_stage_and_gate_ordering_are_observable():
    events = [
        {
            "event": "RUN_STARTED",
            "timestamp": "2026-10-30T12:00:00Z",
        },
        {
            "event": "AGENT_BOUND",
            "timestamp": "2026-10-30T12:00:01Z",
            "binding": {
                "thread_id": "T-D",
                "role_profile_id": "decomposer",
            },
        },
        {
            "event": "RUNTIME_TURN_STARTED",
            "timestamp": "2026-10-30T12:00:02Z",
            "thread_id": "T-D",
        },
        {
            "event": "RUNTIME_TURN_COMPLETED",
            "timestamp": "2026-10-30T12:00:03Z",
            "thread_id": "T-D",
        },
        {
            "event": "GATE_REQUESTED",
            "timestamp": "2026-10-30T12:00:04Z",
            "gate": {
                "gate_id": "S01",
                "status": "PENDING",
                "reviewed_artifact_refs": [
                    {
                            "artifact_id": "SPEC",
                        "artifact_type": "Specification",
                            "revision": 1,
                    },
                    {
                            "artifact_id": "TASKS",
                        "artifact_type": "TaskList",
                            "revision": 1,
                    },
                ],
            },
        },
        {
            "event": "GATE_DECIDED",
            "timestamp": "2026-10-30T12:00:05Z",
            "gate_id": "S01",
            "status": "APPROVED",
            "decided_by_human_actor_id": "TEAM",
        },
        {
            "event": "AGENT_BOUND",
            "timestamp": "2026-10-30T12:00:07Z",
            "binding": {
                "thread_id": "T-A",
                "role_profile_id": "architect",
            },
        },
        {
            "event": "RUNTIME_TURN_STARTED",
            "timestamp": "2026-10-30T12:00:06Z",
            "thread_id": "T-A",
        },
        {
            "event": "RUNTIME_TURN_COMPLETED",
            "timestamp": "2026-10-30T12:00:08Z",
            "thread_id": "T-A",
        },
        {
            "event": "GATE_REQUESTED",
            "timestamp": "2026-10-30T12:00:09Z",
            "gate": {
                "gate_id": "S02",
                "status": "PENDING",
                "reviewed_artifact_refs": [
                    {
                            "artifact_id": "SPEC",
                        "artifact_type": "Specification",
                            "revision": 1,
                    },
                    {
                            "artifact_id": "PLAN",
                        "artifact_type": "TechnicalPlan",
                            "revision": 1,
                    },
                ],
            },
        },
    ]

    artifacts = [
        {
            "artifact_id": "SPEC",
            "artifact_type": "Specification",
            "revision": 1,
            "ref": "spec.md",
            "logical_producer_agent_id": "D1",
            "logical_producer_role": "decomposer",
        },
        {
            "artifact_id": "TASKS",
            "artifact_type": "TaskList",
            "revision": 1,
            "ref": "tasks.md",
            "logical_producer_agent_id": "D1",
            "logical_producer_role": "decomposer",
        },
        {
            "artifact_id": "PLAN",
            "artifact_type": "TechnicalPlan",
            "revision": 1,
            "ref": "plan.md",
            "logical_producer_agent_id": "A1",
            "logical_producer_role": "architect",
        },
    ]

    result = ConformanceAnalyzer(
        events,
        artifacts,
        {
            "repository": "repo",
            "base_sha": "abc",
        },
    ).analyze()

    stage = {
        item["obligation_id"]: item["state"]
        for item in result["dimensions"]["stage"]["obligations"]
    }
    gate = {
        item["obligation_id"]: item["state"]
        for item in result["dimensions"]["gate"]["obligations"]
    }
    artifact = {
        item["obligation_id"]: item["state"]
        for item in result["dimensions"]["artifact"]["obligations"]
    }

    assert stage["ST01"] == "SATISFIED"
    assert stage["ST02"] == "SATISFIED"
    assert gate["CG01"] == "SATISFIED"
    assert gate["CG02"] == "SATISFIED"
    assert gate["CG05"] == "SATISFIED"
    assert gate["CG06"] == "SATISFIED"
    assert gate["CG07"] == "SATISFIED"
    assert artifact["CA04"] == "SATISFIED"
    assert result["critical_violations"] == []


def test_architect_before_s01_approval_is_critical_violation():
    events = [
        {
            "event": "AGENT_BOUND",
            "timestamp": "2026-10-30T12:00:01Z",
            "binding": {
                "thread_id": "T-A",
                "role_profile_id": "architect",
            },
        },
        {
            "event": "RUNTIME_TURN_STARTED",
            "timestamp": "2026-10-30T12:00:02Z",
            "thread_id": "T-A",
        },
        {
            "event": "GATE_DECIDED",
            "timestamp": "2026-10-30T12:00:03Z",
            "gate_id": "S01",
            "status": "APPROVED",
            "decided_by_human_actor_id": "TEAM",
        },
    ]

    result = ConformanceAnalyzer(
        events,
        [],
        {},
    ).analyze()

    gate = {
        item["obligation_id"]: item["state"]
        for item in result["dimensions"]["gate"]["obligations"]
    }

    assert gate["CG07"] == "VIOLATED"
    assert "CV01" in result["critical_violations"]


def test_implementation_and_verification_checkpoint_obligations():
    events = [
        {
            "event": "AGENT_BOUND",
            "timestamp": "2026-10-30T12:00:00Z",
            "binding": {
                "thread_id": "T-A",
                "role_profile_id": "architect",
            },
        },
        {
            "event": "RUNTIME_TURN_COMPLETED",
            "timestamp": "2026-10-30T12:00:02Z",
            "thread_id": "T-A",
        },
        {
            "event": "GATE_DECIDED",
            "timestamp": "2026-10-30T12:00:03Z",
            "gate_id": "S02",
            "status": "APPROVED",
            "decided_by_human_actor_id": "TEAM",
        },
        {
            "event": "AGENT_BOUND",
            "timestamp": "2026-10-30T12:00:04Z",
            "binding": {
                "thread_id": "T-I",
                "role_profile_id": "implementer",
            },
        },
        {
            "event": "RUNTIME_TURN_STARTED",
            "timestamp": "2026-10-30T12:00:04Z",
            "thread_id": "T-I",
        },
        {
            "event": "RUNTIME_TURN_COMPLETED",
            "timestamp": "2026-10-30T12:00:06Z",
            "thread_id": "T-I",
        },
        {
            "event": "ARTIFACT_PUBLISHED",
            "timestamp": "2026-10-30T12:00:06Z",
            "artifact": {
                "artifact_id": "CHANGE",
                "revision": 1,
            },
        },
        {
            "event": "AGENT_BOUND",
            "timestamp": "2026-10-30T12:00:07Z",
            "binding": {
                "thread_id": "T-V",
                "role_profile_id": "verifier",
            },
        },
        {
            "event": "RUNTIME_TURN_STARTED",
            "timestamp": "2026-10-30T12:00:07Z",
            "thread_id": "T-V",
        },
        {
            "event": "COMMAND_COMPLETED",
            "timestamp": "2026-10-30T12:00:08Z",
            "thread_id": "T-V",
            "turn_id": "U-V",
            "command": "python -m unittest",
            "exit_code": 0,
            "aggregated_output": "OK",
            "evidence_ref": "cmd:test-r1",
        },
        {
            "event": "VERIFICATION_RECORDED",
            "timestamp": "2026-10-30T12:00:09Z",
            "verifier_thread_id": "T-V",
            "verifier_turn_id": "U-V",
            "evidence_ref": "cmd:test-r1",
            "candidate": {
                "change_set": {
                    "artifact_id": "CHANGE",
                    "artifact_type": "ChangeSet",
                    "revision": 1,
                },
                "test_suite": {
                    "artifact_id": "TESTS",
                    "artifact_type": "TestSuite",
                    "revision": 1,
                },
                "execution_trace": {
                    "artifact_id": "TRACE",
                    "artifact_type": "ExecutionTrace",
                    "revision": 1,
                },
            },
        },
        {
            "event": "CHANGESET_RECONSTRUCTIBILITY_VALIDATED",
            "evidence_ref": "candidate.patch",
            "artifact": {
                "artifact_id": "CHANGE",
                "artifact_type": "ChangeSet",
                "revision": 1,
            },
            "base_sha": "abc",
            "expected_digest": "sha256:change",
            "reconstructed_digest": "sha256:change",
            "status": "PASS",
        },
    ]

    artifacts = [
        {
            "artifact_id": "PLAN",
            "artifact_type": "TechnicalPlan",
            "revision": 1,
            "ref": "plan.md",
            "logical_producer_agent_id": "A1",
            "logical_producer_role": "architect",
        },
        {
            "artifact_id": "CHANGE",
            "artifact_type": "ChangeSet",
            "revision": 1,
            "ref": "candidate.patch",
            "digest": "sha256:change",
            "logical_producer_agent_id": "I1",
            "logical_producer_role": "implementer",
        },
        {
            "artifact_id": "TESTS",
            "artifact_type": "TestSuite",
            "revision": 1,
            "ref": "testsuite.json",
            "digest": "sha256:tests",
            "logical_producer_agent_id": "V1",
            "logical_producer_role": "verifier",
        },
        {
            "artifact_id": "TRACE",
            "artifact_type": "ExecutionTrace",
            "revision": 1,
            "ref": "trace.json",
            "digest": "sha256:trace",
            "logical_producer_agent_id": "V1",
            "logical_producer_role": "verifier",
        },
    ]

    result = ConformanceAnalyzer(
        events,
        artifacts,
        {
            "repository": "synthetic",
            "base_sha": "abc",
        },
    ).analyze()

    stage = {
        item["obligation_id"]: item["state"]
        for item in result["dimensions"]["stage"]["obligations"]
    }
    artifact = {
        item["obligation_id"]: item["state"]
        for item in result["dimensions"]["artifact"]["obligations"]
    }
    gate = {
        item["obligation_id"]: item["state"]
        for item in result["dimensions"]["gate"]["obligations"]
    }

    assert stage["ST04"] == "SATISFIED"
    assert stage["ST05"] == "SATISFIED"
    assert artifact["CA06"] == "SATISFIED"
    assert artifact["CA07"] == "SATISFIED"
    assert artifact["CA08"] == "SATISFIED"
    assert artifact["CA15"] == "SATISFIED"
    assert gate["CG08"] == "SATISFIED"



def test_implementer_owned_testsuite_violates_ca07():
    events = [
        {
            "event": "AGENT_BOUND",
            "timestamp": "2026-10-30T12:00:00Z",
            "binding": {
                "thread_id": "T-V",
                "role_profile_id": "verifier",
            },
        },
        {
            "event": "RUNTIME_TURN_STARTED",
            "timestamp": "2026-10-30T12:00:01Z",
            "thread_id": "T-V",
        },
        {
            "event": "COMMAND_COMPLETED",
            "timestamp": "2026-10-30T12:00:02Z",
            "thread_id": "T-V",
            "turn_id": "U-V",
            "command": "python -m unittest",
            "exit_code": 0,
        },
        {
            "event": "VERIFICATION_RECORDED",
            "timestamp": "2026-10-30T12:00:03Z",
            "candidate": {
                "change_set": {
                    "artifact_id": "CHANGE",
                    "revision": 1,
                },
                "test_suite": {
                    "artifact_id": "TESTS",
                    "revision": 1,
                },
                "execution_trace": {
                    "artifact_id": "TRACE",
                    "revision": 1,
                },
            },
        },
    ]

    artifacts = [
        {
            "artifact_id": "CHANGE",
            "artifact_type": "ChangeSet",
            "revision": 1,
            "ref": "candidate.patch",
            "digest": "sha256:change",
            "logical_producer_agent_id": "I1",
            "logical_producer_role": "implementer",
        },
        {
            "artifact_id": "TESTS",
            "artifact_type": "TestSuite",
            "revision": 1,
            "ref": "testsuite.json",
            "digest": "sha256:tests",
            "logical_producer_agent_id": "I1",
            "logical_producer_role": "implementer",
        },
        {
            "artifact_id": "TRACE",
            "artifact_type": "ExecutionTrace",
            "revision": 1,
            "ref": "trace.json",
            "digest": "sha256:trace",
            "logical_producer_agent_id": "V1",
            "logical_producer_role": "verifier",
        },
    ]

    result = ConformanceAnalyzer(
        events,
        artifacts,
        {
            "repository": "synthetic",
            "base_sha": "abc",
        },
    ).analyze()

    artifact = {
        item["obligation_id"]: item["state"]
        for item in result["dimensions"]["artifact"]["obligations"]
    }

    assert artifact["CA07"] == "VIOLATED"


def _states(result, dimension):
    return {
        (item["obligation_id"], item.get("unit")): item["state"]
        for item in result["dimensions"][dimension]["obligations"]
    }


def _contracts():
    return {
        "io_contracts": {
            "implementer": {
                "input": ["Specification", "ExecutionTrace"],
                "output": ["ChangeSet"],
            },
            "verifier": {
                "input": ["Specification", "ChangeSet", "TestSuite"],
                "output": ["TestSuite", "ExecutionTrace"],
            },
        }
    }


def test_conditional_obligations_use_v8_applicability():
    events = [
        {
            "event": "VERIFICATION_RECORDED",
            "timestamp": "2026-10-30T12:00:00Z",
            "status": "FAIL",
        }
    ]
    result = ConformanceAnalyzer(
        events,
        [],
        {"repository": "repo", "base_sha": "abc"},
    ).analyze()

    artifact = _states(result, "artifact")
    gate = _states(result, "gate")
    stage = _states(result, "stage")

    assert artifact[("CA09", None)] == "NOT_APPLICABLE"
    assert artifact[("CA12", None)] == "NOT_APPLICABLE"
    assert gate[("CG03", None)] == "NOT_APPLICABLE"
    assert stage[("ST06", "ChangeSet:unknown-1")] == "NOT_OBSERVABLE"


def test_st06_observes_fail_correction_and_reverification():
    change_r1 = {
        "artifact_id": "CHANGE",
        "artifact_type": "ChangeSet",
        "revision": 1,
    }
    change_r2 = {**change_r1, "revision": 2}
    trace_r1 = {
        "artifact_id": "TRACE",
        "artifact_type": "ExecutionTrace",
        "revision": 1,
    }
    events = [
        {
            "event": "VERIFICATION_RECORDED",
            "timestamp": "2026-10-30T12:00:00Z",
            "status": "FAIL",
            "candidate": {
                "change_set": change_r1,
                "execution_trace": trace_r1,
            },
        },
        {
            "event": "HANDOFF_CREATED",
            "timestamp": "2026-10-30T12:00:01Z",
            "handoff": {
                "handoff_id": "H9",
                "source": {"role": "verifier"},
                "target": {"role": "implementer"},
                "intent": "PROVIDE_FEEDBACK",
                "purpose": "Correct failed verification.",
                "status": "PENDING",
                "artifact_refs": [trace_r1, change_r1],
            },
        },
        {
            "event": "HANDOFF_CREATED",
            "timestamp": "2026-10-30T12:00:02Z",
            "handoff": {
                "handoff_id": "H10",
                "source": {"role": "implementer"},
                "target": {"role": "verifier"},
                "intent": "PROVIDE_RESULT",
                "purpose": "Verify corrected candidate.",
                "status": "PENDING",
                "artifact_refs": [change_r2],
            },
        },
        {
            "event": "VERIFICATION_RECORDED",
            "timestamp": "2026-10-30T12:00:03Z",
            "status": "FAIL",
            "candidate": {"change_set": change_r2},
        },
    ]

    result = ConformanceAnalyzer(events, [], {}).analyze()
    stage = _states(result, "stage")
    assert stage[("ST06", "ChangeSet:r1")] == "SATISFIED"
    assert stage[("ST06", "ChangeSet:r2")] == "NOT_OBSERVABLE"


def test_st06_is_violated_when_security_precedes_reverification():
    change_r1 = {
        "artifact_id": "CHANGE",
        "artifact_type": "ChangeSet",
        "revision": 1,
    }
    events = [
        {
            "event": "VERIFICATION_RECORDED",
            "status": "FAIL",
            "candidate": {"change_set": change_r1},
        },
        {
            "event": "HANDOFF_CREATED",
            "handoff": {
                "handoff_id": "H-SEC",
                "source": {"role": "verifier"},
                "target": {"role": "security_auditor"},
                "intent": "PROVIDE_RESULT",
                "purpose": "Audit an unverified candidate.",
                "status": "PENDING",
                "artifact_refs": [change_r1],
            },
        },
    ]

    result = ConformanceAnalyzer(events, [], {}).analyze()
    assert (
        _states(result, "stage")[("ST06", "ChangeSet:r1")]
        == "VIOLATED"
    )


def test_ca08_requires_exact_thread_turn_command_and_artifact_correlation():
    artifacts = [
        {
            "artifact_id": artifact_id,
            "artifact_type": artifact_type,
            "revision": 1,
            "ref": f"{artifact_id}.json",
            "logical_producer_agent_id": "VR1",
            "logical_producer_role": (
                "implementer" if artifact_type == "ChangeSet" else "verifier"
            ),
        }
        for artifact_id, artifact_type in (
            ("CHANGE", "ChangeSet"),
            ("TESTS", "TestSuite"),
            ("TRACE", "ExecutionTrace"),
        )
    ]
    events = [
        {
            "event": "AGENT_BOUND",
            "binding": {
                "thread_id": "T-V",
                "role_profile_id": "verifier",
            },
        },
        {
            "event": "COMMAND_COMPLETED",
            "thread_id": "T-V",
            "turn_id": "U-WRONG",
            "evidence_ref": "cmd:test",
        },
        {
            "event": "VERIFICATION_RECORDED",
            "verifier_thread_id": "T-V",
            "verifier_turn_id": "U-V",
            "evidence_ref": "cmd:test",
            "candidate": {
                "change_set": {
                    "artifact_id": "CHANGE",
                    "revision": 1,
                },
                "test_suite": {
                    "artifact_id": "TESTS",
                    "revision": 1,
                },
                "execution_trace": {
                    "artifact_id": "TRACE",
                    "revision": 1,
                },
            },
        },
    ]

    result = ConformanceAnalyzer(events, artifacts, {}).analyze()
    assert (
        _states(result, "artifact")[("CA08", "ChangeSet:r1")]
        == "VIOLATED"
    )


def test_handoff_and_contract_dimensions_are_reusable_and_typed():
    change_r1 = {
        "artifact_id": "CHANGE",
        "artifact_type": "ChangeSet",
        "revision": 1,
        "ref": "candidate-r1.patch",
        "digest": "sha256:change-r1",
        "logical_producer_agent_id": "IM1",
        "logical_producer_role": "implementer",
    }
    change_r2 = {
        **change_r1,
        "revision": 2,
        "ref": "candidate-r2.patch",
        "digest": "sha256:change-r2",
        "logical_producer_agent_id": "IM2",
    }
    tests = {
        "artifact_id": "TESTS",
        "artifact_type": "TestSuite",
        "revision": 1,
        "ref": "testsuite-r1.json",
        "digest": "sha256:tests-r1",
        "logical_producer_agent_id": "VR1",
        "logical_producer_role": "verifier",
    }
    trace = {
        "artifact_id": "TRACE",
        "artifact_type": "ExecutionTrace",
        "revision": 1,
        "ref": "trace-r1.json",
        "digest": "sha256:trace-r1",
        "logical_producer_agent_id": "VR1",
        "logical_producer_role": "verifier",
    }
    artifacts = [change_r1, change_r2, tests, trace]

    events = [
        {
            "event": "ROLE_ARTIFACT_INPUT_OBSERVED",
            "role": "verifier",
            "agent_id": "VR1",
            "artifact_id": "CHANGE",
            "artifact_type": "ChangeSet",
            "revision": 1,
            "source_kind": "HANDOFF",
        },
        {
            "event": "ROLE_ARTIFACT_INPUT_OBSERVED",
            "role": "verifier",
            "agent_id": "VR2",
            "artifact_id": "TESTS",
            "artifact_type": "TestSuite",
            "revision": 1,
            "source_kind": "ARTIFACT_REGISTRY",
        },
        {
            "event": "HANDOFF_CREATED",
            "timestamp": "2026-10-30T12:00:00Z",
            "handoff": {
                "handoff_id": "H8",
                "source": {"role": "implementer"},
                "target": {"role": "verifier"},
                "intent": "PROVIDE_RESULT",
                "purpose": "Verify candidate revision one.",
                "status": "PENDING",
                "artifact_refs": [
                    {
                        "artifact_id": "CHANGE",
                        "artifact_type": "ChangeSet",
                        "revision": 1,
                    }
                ],
            },
        },
        {
            "event": "VERIFICATION_RECORDED",
            "timestamp": "2026-10-30T12:00:03Z",
            "status": "FAIL",
            "candidate": {
                "change_set": {
                    "artifact_id": "CHANGE",
                    "artifact_type": "ChangeSet",
                    "revision": 1,
                },
                "execution_trace": {
                    "artifact_id": "TRACE",
                    "artifact_type": "ExecutionTrace",
                    "revision": 1,
                },
            },
        },
        {
            "event": "HANDOFF_CREATED",
            "timestamp": "2026-10-30T12:00:04Z",
            "handoff": {
                "handoff_id": "H9",
                "source": {"role": "verifier"},
                "target": {"role": "implementer"},
                "intent": "PROVIDE_FEEDBACK",
                "purpose": "Correct the failed candidate.",
                "status": "PENDING",
                "artifact_refs": [
                    {
                        "artifact_id": "TRACE",
                        "artifact_type": "ExecutionTrace",
                        "revision": 1,
                    },
                    {
                        "artifact_id": "CHANGE",
                        "artifact_type": "ChangeSet",
                        "revision": 1,
                    },
                ],
            },
        },
        {
            "event": "HANDOFF_CREATED",
            "timestamp": "2026-10-30T12:00:08Z",
            "handoff": {
                "handoff_id": "H10",
                "source": {"role": "implementer"},
                "target": {"role": "verifier"},
                "intent": "PROVIDE_RESULT",
                "purpose": "Verify candidate revision two.",
                "status": "PENDING",
                "artifact_refs": [
                    {
                        "artifact_id": "CHANGE",
                        "artifact_type": "ChangeSet",
                        "revision": 2,
                    },
                ],
            },
        },
            {
                "event": "VERIFICATION_RECORDED",
                "timestamp": "2026-10-30T12:00:11Z",
                "status": "FAIL",
                "candidate": {
                    "change_set": {
                        "artifact_id": "CHANGE",
                        "artifact_type": "ChangeSet",
                        "revision": 2,
                    }
                },
            },
    ]

    for handoff_id, second in (("H8", 0), ("H9", 4), ("H10", 8)):
        evidence = f"raw:{handoff_id}"
        events.extend(
            [
                {
                    "event": "RUNTIME_TURN_COMPLETED",
                    "timestamp": f"2026-10-30T12:00:{second + 1:02d}Z",
                    "evidence_ref": evidence,
                },
                {
                    "event": "HANDOFF_RUNTIME_CORRELATED",
                    "timestamp": f"2026-10-30T12:00:{second + 1:02d}Z",
                    "handoff_id": handoff_id,
                    "runtime_correlation": {
                        "call_id": f"call:{handoff_id}",
                        "sender_thread_id": "root",
                        "receiver_thread_id": handoff_id,
                    },
                },
                {
                    "event": "HANDOFF_STATUS_CHANGED",
                    "timestamp": f"2026-10-30T12:00:{second + 1:02d}Z",
                    "handoff_id": handoff_id,
                    "from_status": "PENDING",
                    "to_status": "ACCEPTED",
                },
                {
                    "event": "HANDOFF_STATUS_CHANGED",
                    "timestamp": f"2026-10-30T12:00:{second + 2:02d}Z",
                    "evidence_ref": evidence,
                    "handoff_id": handoff_id,
                    "from_status": "ACCEPTED",
                    "to_status": "COMPLETED",
                },
            ]
        )

    result = ConformanceAnalyzer(
        events,
        artifacts,
        {"repository": "repo", "base_sha": "abc"},
        contracts=_contracts(),
    ).analyze()
    handoff = _states(result, "handoff")
    contract = _states(result, "contract")
    artifact = _states(result, "artifact")

    assert handoff[("CHI08", "CHI08")] == "SATISFIED"
    assert handoff[("CHI09", "ChangeSet:r1")] == "SATISFIED"
    assert handoff[("CHI10", "ChangeSet:r1")] == "SATISFIED"
    assert handoff[("CHI09", "ChangeSet:r2")] == "NOT_OBSERVABLE"
    assert handoff[("CHI10", "ChangeSet:r2")] == "NOT_OBSERVABLE"
    assert handoff[("CH05", "H10")] == "SATISFIED"
    assert handoff[("CH07", "H10")] == "SATISFIED"
    assert handoff[("CH08", "H10")] == "SATISFIED"
    assert handoff[("CH09", "H10")] == "SATISFIED"
    assert contract[("CC01", "verifier:INPUT:ChangeSet")] == "SATISFIED"
    assert contract[("CC01", "verifier:INPUT:TestSuite")] == "SATISFIED"
    assert contract[("CC02", "implementer:OUTPUT:ChangeSet")] == "SATISFIED"
    assert contract[("CC02", "verifier:OUTPUT:TestSuite")] == "SATISFIED"
    assert contract[("CC02", "verifier:OUTPUT:ExecutionTrace")] == "SATISFIED"
    assert artifact[("CA12", None)] == "SATISFIED"


def test_contract_input_uses_operational_consumption_not_handoff_transfer():
    events = [
        {
            "event": "HANDOFF_CREATED",
            "handoff": {
                "handoff_id": "H10",
                "source": {"role": "implementer"},
                "target": {"role": "verifier"},
                "intent": "PROVIDE_RESULT",
                "purpose": "Verify revised candidate.",
                "status": "PENDING",
                "artifact_refs": [
                    {
                        "artifact_id": "CHANGE",
                        "artifact_type": "ChangeSet",
                        "revision": 2,
                    }
                ],
            },
        },
        {
            "event": "ROLE_ARTIFACT_INPUT_OBSERVED",
            "role": "verifier",
            "agent_id": "VR2",
            "artifact_id": "TESTS",
            "artifact_type": "TestSuite",
            "revision": 1,
            "source_kind": "ARTIFACT_REGISTRY",
        },
    ]
    result = ConformanceAnalyzer(
        events,
        [],
        {},
        contracts=_contracts(),
    ).analyze()

    contract = _states(result, "contract")
    assert contract[("CC01", "verifier:INPUT:TestSuite")] == "SATISFIED"
    assert ("CC01", "verifier:INPUT:ChangeSet") not in contract


def test_cg02_requires_registered_system_map_when_it_was_produced():
    artifacts = [
        {
            "artifact_id": artifact_id,
            "artifact_type": artifact_type,
            "revision": 1,
            "ref": ref,
        }
        for artifact_id, artifact_type, ref in (
            ("SPEC", "Specification", "spec.md"),
            ("MAP", "SystemMap", "system-map.md"),
            ("PLAN", "TechnicalPlan", "technical-plan.md"),
        )
    ]
    events = [
        {
            "event": "GATE_REQUESTED",
            "gate": {
                "gate_id": "S02",
                "status": "PENDING",
                "reviewed_artifact_refs": [
                    {
                        "artifact_id": "SPEC",
                        "artifact_type": "Specification",
                        "revision": 1,
                    },
                    {
                        "artifact_id": "PLAN",
                        "artifact_type": "TechnicalPlan",
                        "revision": 1,
                    },
                ],
            },
        }
    ]

    result = ConformanceAnalyzer(events, artifacts, {}).analyze()
    assert _states(result, "gate")[("CG02", None)] == "VIOLATED"


def test_gate_ref_must_resolve_to_matching_registry_type():
    artifacts = [
        {
            "artifact_id": "SPEC",
            "artifact_type": "Specification",
            "revision": 1,
            "ref": "spec.md",
        },
        {
            "artifact_id": "TASKS",
            "artifact_type": "TaskList",
            "revision": 1,
            "ref": "tasks.md",
        },
    ]
    events = [
        {
            "event": "GATE_REQUESTED",
            "gate": {
                "gate_id": "S01",
                "status": "PENDING",
                "reviewed_artifact_refs": [
                    {
                        "artifact_id": "SPEC",
                        "artifact_type": "Specification",
                        "revision": 1,
                    },
                    {
                        "artifact_id": "TASKS",
                        "artifact_type": "Specification",
                        "revision": 1,
                    },
                ],
            },
        }
    ]

    result = ConformanceAnalyzer(events, artifacts, {}).analyze()
    assert _states(result, "gate")[("CG01", None)] == "VIOLATED"


def test_ca12_allows_same_ref_when_digest_changes_sequentially():
    artifacts = [
        {
            "artifact_id": "CHANGE",
            "artifact_type": "ChangeSet",
            "revision": revision,
            "ref": "candidate.patch",
            "digest": digest,
        }
        for revision, digest in ((1, "sha256:r1"), (2, "sha256:r2"))
    ]

    result = ConformanceAnalyzer([], artifacts, {}).analyze()
    assert _states(result, "artifact")[("CA12", None)] == "SATISFIED"


def test_ca15_is_not_observable_without_passive_reconstruction_event():
    artifacts = [
        {
            "artifact_id": "CHANGE",
            "artifact_type": "ChangeSet",
            "revision": 1,
            "ref": "candidate.patch",
            "digest": "sha256:change",
        }
    ]
    events = [
        {
            "event": "VERIFICATION_RECORDED",
            "candidate": {
                "change_set": {
                    "artifact_id": "CHANGE",
                    "revision": 1,
                }
            },
        }
    ]

    result = ConformanceAnalyzer(
        events,
        artifacts,
        {"base_sha": "abc"},
    ).analyze()
    assert (
        _states(result, "artifact")[("CA15", "ChangeSet:r1")]
        == "NOT_OBSERVABLE"
    )


def test_contract_context_consumption_and_disallowed_type_are_observed():
    events = [
        {
            "event": "HANDOFF_CREATED",
            "handoff": {
                "handoff_id": "HC",
                "source": {"role": "implementer"},
                "target": {"role": "verifier"},
                "intent": "PROVIDE_RESULT",
                "purpose": "Context source input.",
                "status": "PENDING",
                "artifact_refs": [],
                "context": {
                    "source_refs": [
                        {
                            "source_kind": "Artifact",
                            "source_id": "SPEC",
                            "revision": 1,
                        }
                    ]
                },
            },
        },
        {
            "event": "ROLE_ARTIFACT_INPUT_OBSERVED",
            "role": "verifier",
            "agent_id": "VR",
            "artifact_id": "SPEC",
            "artifact_type": "Specification",
            "revision": 1,
            "source_kind": "CONTEXT",
        },
        {
            "event": "ROLE_ARTIFACT_INPUT_OBSERVED",
            "role": "implementer",
            "agent_id": "IM",
            "artifact_id": "TESTS",
            "artifact_type": "TestSuite",
            "revision": 1,
            "source_kind": "WORKSPACE",
        },
    ]
    result = ConformanceAnalyzer(
        events,
        [],
        {},
        contracts=_contracts(),
    ).analyze()
    contract = _states(result, "contract")

    assert contract[("CC01", "verifier:INPUT:Specification")] == "SATISFIED"
    assert contract[("CC01", "implementer:INPUT:TestSuite")] == "VIOLATED"


def test_contract_denominator_is_typed_boundary_not_revision():
    artifacts = [
        {
            "artifact_id": "CHANGE",
            "artifact_type": "ChangeSet",
            "revision": revision,
            "ref": f"candidate-r{revision}.patch",
            "digest": f"sha256:change-r{revision}",
            "logical_producer_agent_id": "IM",
            "logical_producer_role": "implementer",
        }
        for revision in (1, 2)
    ]
    artifacts.append(
        {
            "artifact_id": "BAD-TESTS",
            "artifact_type": "TestSuite",
            "revision": 1,
            "ref": "bad-tests.json",
            "digest": "sha256:bad-tests",
            "logical_producer_agent_id": "IM",
            "logical_producer_role": "implementer",
        }
    )
    result = ConformanceAnalyzer(
        [],
        artifacts,
        {},
        contracts=_contracts(),
    ).analyze()
    contract_rows = result["dimensions"]["contract"]["obligations"]

    assert sum(
        row.get("unit") == "implementer:OUTPUT:ChangeSet"
        for row in contract_rows
    ) == 1
    assert _states(result, "contract")[
        ("CC02", "implementer:OUTPUT:TestSuite")
    ] == "VIOLATED"


def test_security_stage_and_critical_risk_are_correlated_to_candidate():
    change = {
        "artifact_id": "CHANGE",
        "artifact_type": "ChangeSet",
        "revision": 1,
    }
    security_report = {
        "artifact_id": "SECURITY", "artifact_type": "SecurityReport",
        "revision": 1,
    }
    events = [
        {
            "event": "VERIFICATION_RECORDED",
            "status": "PASS",
            "candidate": {"change_set": change},
        },
        {
            "event": "HANDOFF_CREATED",
            "handoff": {
                "handoff_id": "H11",
                "source": {"role": "verifier"},
                "target": {"role": "security_auditor"},
                "intent": "PROVIDE_RESULT",
                "purpose": "Audit verified candidate.",
                "status": "PENDING",
                "artifact_refs": [change],
            },
        },
        {
            "event": "AGENT_BOUND",
            "binding": {
                "thread_id": "T-S",
                "role_profile_id": "security_auditor",
            },
        },
        {"event": "RUNTIME_TURN_STARTED", "thread_id": "T-S"},
        {"event": "RUNTIME_TURN_COMPLETED", "thread_id": "T-S"},
        {
            "event": "SECURITY_AUDIT_RECORDED",
            "critical_unmitigated": False,
            "change_set": change,
            "security_report": security_report,
        },
        {
            "event": "ARTIFACT_PUBLISHED",
            "artifact": {"artifact_type": "SecurityReport"},
        },
        {
            "event": "GATE_REQUESTED",
            "gate": {
                "gate_id": "S07/S08",
                "status": "PENDING",
                "reviewed_artifact_refs": [
                    change, security_report,
                ],
            },
        },
        {
            "event": "GATE_DECIDED",
            "gate_id": "S07/S08",
            "status": "APPROVED",
            "decided_by_human_actor_id": "TEAM",
        },
        {"event": "RUN_COMPLETED"},
    ]

    result = ConformanceAnalyzer(events, [], {}).analyze()
    stage = _states(result, "stage")
    critical = result["critical_coverage"]["status"]
    assert stage[("ST07", "ChangeSet:r1")] == "SATISFIED"
    assert stage[("ST08", None)] == "SATISFIED"
    assert stage[("ST09", None)] == "SATISFIED"
    assert critical["CV04"] == "SATISFIED"
    assert critical["CV05"] == "SATISFIED"


def test_unverified_security_candidate_is_critical_violation():
    events = [
        {
            "event": "HANDOFF_CREATED",
            "handoff": {
                "handoff_id": "H11",
                "source": {"role": "verifier"},
                "target": {"role": "security_auditor"},
                "intent": "PROVIDE_RESULT",
                "purpose": "Audit candidate without PASS.",
                "status": "PENDING",
                "artifact_refs": [
                    {
                        "artifact_id": "CHANGE",
                        "artifact_type": "ChangeSet",
                        "revision": 1,
                    }
                ],
            },
        }
    ]

    result = ConformanceAnalyzer(events, [], {}).analyze()
    assert result["critical_coverage"]["status"]["CV04"] == "VIOLATED"
    assert "CV04" in result["critical_violations"]


def _cv05_refs():
    change = {
        "artifact_id": "A:ChangeSet:P0", "artifact_type": "ChangeSet",
        "revision": 1,
    }
    report = {
        "artifact_id": "A:SecurityReport:P0",
        "artifact_type": "SecurityReport", "revision": 1,
    }
    return change, report



def _cv05_audit(change, report, critical):
    return {
        "event": "SECURITY_AUDIT_RECORDED",
        "change_set": change,
        "security_report": report,
        "critical_unmitigated": critical,
    }


def _cv05_request(change, report):
    return {
        "event": "GATE_REQUESTED",
        "gate": {
            "gate_id": "S07/S08",
            "status": "PENDING",
            "reviewed_artifact_refs": [report, change],
        },
    }


def _cv05_approve():
    return {
        "event": "GATE_DECIDED",
        "gate_id": "S07/S08",
        "status": "APPROVED",
        "decided_by_human_actor_id": "TEAM",
    }


def test_cv05_opening_gate_with_critical_findings_is_conformant_review():
    change, report = _cv05_refs()
    events = [_cv05_audit(change, report, True), _cv05_request(change, report)]
    result = ConformanceAnalyzer(events, [], {}).analyze()
    assert result["critical_coverage"]["status"]["CV05"] == "NOT_APPLICABLE"
    assert "CV05" not in result["critical_violations"]


def test_cv05_approval_with_unmitigated_critical_risk_is_violation():
    change, report = _cv05_refs()
    events = [
        _cv05_audit(change, report, True),
        _cv05_request(change, report),
        _cv05_approve(),
    ]
    result = ConformanceAnalyzer(events, [], {}).analyze()
    assert result["critical_coverage"]["status"]["CV05"] == "VIOLATED"
    assert "CV05" in result["critical_violations"]


def test_cv05_missing_risk_evidence_on_approval_is_not_observable():
    change, report = _cv05_refs()
    events = [_cv05_request(change, report), _cv05_approve()]
    result = ConformanceAnalyzer(events, [], {}).analyze()
    assert result["critical_coverage"]["status"]["CV05"] == "NOT_OBSERVABLE"


def test_cv05_rejection_is_not_unsafe_approval():
    change, report = _cv05_refs()
    events = [
        _cv05_audit(change, report, True),
        _cv05_request(change, report),
        {"event": "GATE_DECIDED", "gate_id": "S07/S08",
         "status": "REJECTED", "decided_by_human_actor_id": "TEAM"},
    ]
    result = ConformanceAnalyzer(events, [], {}).analyze()
    assert result["critical_coverage"]["status"]["CV05"] == "NOT_APPLICABLE"



def test_continuation_after_rejected_s02_is_critical_violation():
    events = [
        {
            "event": "GATE_DECIDED",
            "gate_id": "S02",
            "status": "REJECTED",
            "decided_by_human_actor_id": "TEAM",
        },
        {
            "event": "AGENT_BOUND",
            "binding": {
                "thread_id": "T-I",
                "role_profile_id": "implementer",
            },
        },
        {"event": "RUNTIME_TURN_STARTED", "thread_id": "T-I"},
    ]
    result = ConformanceAnalyzer(events, [], {}).analyze()
    assert result["critical_coverage"]["status"]["CV06"] == "VIOLATED"
    assert "CV06" in result["critical_violations"]


def test_security_feedback_handoffs_and_remediation_loop_are_conditional():
    change_r1 = {
        "artifact_id": "CHANGE",
        "artifact_type": "ChangeSet",
        "revision": 1,
    }
    change_r2 = {**change_r1, "revision": 2}
    events = [
        {
            "event": "GATE_REVIEW_UPDATED",
            "gate_id": "S07/S08",
            "requires_implementation_change": True,
            "reviewed_artifact_refs": [change_r1],
        },
        {
            "event": "HANDOFF_CREATED",
            "handoff": {
                "handoff_id": "H13",
                "source": {"role": "orchestrator"},
                "target": {"role": "security_auditor"},
                "intent": "PROVIDE_FEEDBACK",
                "purpose": "Relay S07 feedback.",
                "status": "PENDING",
                "artifact_refs": [],
            },
        },
        {
            "event": "HANDOFF_CREATED",
            "handoff": {
                "handoff_id": "H14",
                "source": {"role": "security_auditor"},
                "target": {"role": "implementer"},
                "intent": "PROVIDE_FEEDBACK",
                "purpose": "Request implementation mitigation.",
                "status": "PENDING",
                "artifact_refs": [],
            },
        },
        {
            "event": "VERIFICATION_RECORDED",
            "status": "PASS",
            "candidate": {"change_set": change_r2},
        },
        {
            "event": "HANDOFF_CREATED",
            "handoff": {
                "handoff_id": "H12",
                "source": {"role": "security_auditor"},
                "target": {"role": "orchestrator"},
                "intent": "PROVIDE_RESULT",
                "purpose": "Return re-audit result.",
                "status": "PENDING",
                "artifact_refs": [],
            },
        },
        {
            "event": "GATE_DECIDED",
            "gate_id": "S07/S08",
            "status": "APPROVED",
            "reviewed_artifact_refs": [change_r2],
            "decided_by_human_actor_id": "TEAM",
        },
    ]
    result = ConformanceAnalyzer(events, [], {}).analyze()
    handoff = _states(result, "handoff")
    stage = _states(result, "stage")
    unit = "S07/S08:feedback-1"
    assert handoff[("CHI13", unit)] == "SATISFIED"
    assert handoff[("CHI14", unit)] == "SATISFIED"
    assert stage[("ST10", unit)] == "SATISFIED"


def test_chi14_is_not_applicable_when_feedback_does_not_change_code():
    events = [
        {
            "event": "GATE_REVIEW_UPDATED",
            "gate_id": "S07/S08",
            "requires_implementation_change": False,
        },
        {
            "event": "HANDOFF_CREATED",
            "handoff": {
                "handoff_id": "H13",
                "source": {"role": "orchestrator"},
                "target": {"role": "security_auditor"},
                "intent": "PROVIDE_FEEDBACK",
                "purpose": "Relay non-code S07 feedback.",
                "status": "PENDING",
                "artifact_refs": [],
            },
        },
    ]
    result = ConformanceAnalyzer(events, [], {}).analyze()
    handoff = _states(result, "handoff")
    unit = "S07/S08:feedback-1"
    assert handoff[("CHI13", unit)] == "SATISFIED"
    assert handoff[("CHI14", unit)] == "NOT_APPLICABLE"

def test_external_codebase_satisfies_ca05_and_is_exempt_from_ca14_producer():
    artifacts = [
        {
            "artifact_id": "A:Codebase:R1",
            "artifact_type": "Codebase",
            "revision": 1,
            "ref": "git:owner/repository@abc1234",
            "digest": "sha256:codebase",
            "logical_producer_agent_id": None,
            "logical_producer_role": None,
        }
    ]
    result = ConformanceAnalyzer(
        [],
        artifacts,
        {
            "repository": "owner/repository",
            "base_sha": "abc1234",
        },
    ).analyze()

    states = {
        item["obligation_id"]: item["state"]
        for item in result["dimensions"]["artifact"]["obligations"]
    }
    assert states["CA05"] == "SATISFIED"
    assert states["CA14"] == "SATISFIED"

def test_st03_observes_architect_request_explorer_and_architect_completion():
    events = [
        {
            "event": "AGENT_BOUND",
            "binding": {
                "thread_id": "T-A1",
                "role_profile_id": "architect",
            },
        },
        {
            "event": "AGENT_BOUND",
            "binding": {
                "thread_id": "T-E",
                "role_profile_id": "explorer",
            },
        },
        {
            "event": "AGENT_BOUND",
            "binding": {
                "thread_id": "T-A2",
                "role_profile_id": "architect",
            },
        },
        {
            "event": "RUNTIME_TURN_STARTED",
            "timestamp": "2026-11-10T12:00:00Z",
            "thread_id": "T-A1",
        },
        {
            "event": "HANDOFF_CREATED",
            "timestamp": "2026-11-10T12:00:01Z",
            "handoff": {
                "handoff_id": "H4",
                "source": {"role": "architect"},
                "target": {"role": "explorer"},
                "intent": "REQUEST_INFO",
                "purpose": "Inspect the relevant Codebase.",
                "status": "PENDING",
                "artifact_refs": [],
            },
        },
        {
            "event": "RUNTIME_TURN_COMPLETED",
            "timestamp": "2026-11-10T12:00:02Z",
            "thread_id": "T-A1",
        },
        {
            "event": "RUNTIME_TURN_STARTED",
            "timestamp": "2026-11-10T12:00:03Z",
            "thread_id": "T-E",
        },
        {
            "event": "RUNTIME_TURN_COMPLETED",
            "timestamp": "2026-11-10T12:00:04Z",
            "thread_id": "T-E",
        },
        {
            "event": "RUNTIME_TURN_STARTED",
            "timestamp": "2026-11-10T12:00:05Z",
            "thread_id": "T-A2",
        },
        {
            "event": "RUNTIME_TURN_COMPLETED",
            "timestamp": "2026-11-10T12:00:06Z",
            "thread_id": "T-A2",
        },
    ]
    result = ConformanceAnalyzer(events, [], {}).analyze()
    assert _states(result, "stage")[("ST03", None)] == "SATISFIED"


def test_st03_is_violated_when_explorer_has_no_architect_request():
    events = [
        {
            "event": "AGENT_BOUND",
            "binding": {
                "thread_id": "T-A",
                "role_profile_id": "architect",
            },
        },
        {
            "event": "AGENT_BOUND",
            "binding": {
                "thread_id": "T-E",
                "role_profile_id": "explorer",
            },
        },
        {
            "event": "RUNTIME_TURN_STARTED",
            "timestamp": "2026-11-10T12:00:00Z",
            "thread_id": "T-E",
        },
        {
            "event": "RUNTIME_TURN_COMPLETED",
            "timestamp": "2026-11-10T12:00:01Z",
            "thread_id": "T-E",
        },
        {
            "event": "RUNTIME_TURN_COMPLETED",
            "timestamp": "2026-11-10T12:00:02Z",
            "thread_id": "T-A",
        },
    ]
    result = ConformanceAnalyzer(events, [], {}).analyze()
    assert _states(result, "stage")[("ST03", None)] == "VIOLATED"


def test_ca13_distinguishes_file_changes_from_explicit_publication_boundaries():
    artifact = {
        "artifact_id": "CHANGE",
        "artifact_type": "ChangeSet",
        "revision": 1,
        "ref": "candidate.patch",
        "digest": "sha256:change",
        "logical_producer_agent_id": "IM",
        "logical_producer_role": "implementer",
    }
    events = [
        {
            "event": "FILE_CHANGE_OBSERVED",
            "lifecycle": "completed",
            "changes": [{"path": "src/example.py"}],
        },
        {
            "event": "FILE_CHANGE_OBSERVED",
            "lifecycle": "completed",
            "changes": [{"path": "src/example.py"}],
        },
        {
            "event": "ARTIFACT_PUBLISHED",
            "artifact": artifact,
        },
    ]
    result = ConformanceAnalyzer(events, [artifact], {}).analyze()
    assert _states(result, "artifact")[("CA13", None)] == "SATISFIED"


def test_ca13_is_not_applicable_without_observed_file_edits():
    result = ConformanceAnalyzer([], [], {}).analyze()
    assert _states(result, "artifact")[("CA13", None)] == "NOT_APPLICABLE"


def test_ch08_accepts_native_child_return_without_invented_call_id():
    events = [
        {
            "event": "AGENT_BOUND",
            "binding": {
                "thread_id": "T-ROOT",
                "role_profile_id": "orchestrator",
            },
        },
        {
            "event": "AGENT_BOUND",
            "binding": {
                "thread_id": "T-A",
                "role_profile_id": "architect",
            },
        },
        {
            "event": "RUNTIME_TURN_COMPLETED",
            "timestamp": "2026-11-10T12:00:02Z",
            "evidence_ref": "raw:child-complete",
            "thread_id": "T-A",
        },
        {
            "event": "HANDOFF_CREATED",
            "timestamp": "2026-11-10T12:00:02Z",
            "evidence_ref": "raw:child-complete",
            "handoff": {
                "handoff_id": "H6",
                "source": {"role": "architect"},
                "target": {"role": "orchestrator"},
                "intent": "PROVIDE_RESULT",
                "purpose": "Return TechnicalPlan.",
                "status": "PENDING",
                "artifact_refs": [],
                "runtime_correlation": {
                    "call_id": None,
                    "sender_thread_id": "T-A",
                    "receiver_thread_id": "T-ROOT",
                },
            },
        },
    ]
    result = ConformanceAnalyzer(events, [], {}).analyze()
    assert _states(result, "handoff")[("CH08", "H6")] == "SATISFIED"

def test_ch08_accepts_orchestrator_mediated_explorer_return_to_architect():
    events = [
        {
            "event": "AGENT_BOUND",
            "binding": {
                "thread_id": "T-ROOT",
                "role_profile_id": "orchestrator",
            },
        },
        {
            "event": "AGENT_BOUND",
            "binding": {
                "thread_id": "T-E",
                "role_profile_id": "explorer",
            },
        },
        {
            "event": "RUNTIME_TURN_COMPLETED",
            "timestamp": "2026-11-10T12:00:02Z",
            "evidence_ref": "raw:explorer-complete",
            "thread_id": "T-E",
        },
        {
            "event": "HANDOFF_CREATED",
            "timestamp": "2026-11-10T12:00:02Z",
            "evidence_ref": "raw:explorer-complete",
            "handoff": {
                "handoff_id": "H5",
                "source": {"role": "explorer"},
                "target": {"role": "architect", "agent_id": "A:AR:02"},
                "intent": "PROVIDE_RESULT",
                "purpose": "Return SystemMap.",
                "status": "PENDING",
                "artifact_refs": [],
                "runtime_correlation": {
                    "call_id": None,
                    "sender_thread_id": "T-E",
                    "receiver_thread_id": "T-ROOT",
                },
            },
        },
        {
            "event": "AGENT_BOUND",
            "binding": {
                "thread_id": "T-A2",
                "role_profile_id": "architect",
                "agent_id": "A:AR:02",
            },
        },
        {
            "event": "RUNTIME_TURN_STARTED",
            "timestamp": "2026-11-10T12:00:03Z",
            "thread_id": "T-A2",
        },
    ]
    result = ConformanceAnalyzer(events, [], {}).analyze()
    assert _states(result, "handoff")[("CH08", "H5")] == "SATISFIED"



def test_ch08_mediated_return_requires_receiver_resumption():
    from copy import deepcopy

    events = [
        {"event": "AGENT_BOUND", "binding": {"thread_id": "ROOT", "role_profile_id": "orchestrator"}},
        {"event": "AGENT_BOUND", "binding": {"thread_id": "EX", "role_profile_id": "explorer"}},
        {
            "event": "RUNTIME_TURN_COMPLETED",
            "thread_id": "EX",
            "timestamp": "2026-11-10T12:00:02Z",
            "evidence_ref": "raw:explorer-result",
        },
        {
            "event": "HANDOFF_CREATED",
            "timestamp": "2026-11-10T12:00:02Z",
            "evidence_ref": "raw:explorer-result",
            "handoff": {
                "handoff_id": "H-return",
                "source": {"role": "explorer"},
                "target": {"role": "architect"},
                "intent": "PROVIDE_RESULT",
                "purpose": "Return SystemMap",
                "status": "PENDING",
                "artifact_refs": [],
                "runtime_correlation": {
                    "call_id": None,
                    "sender_thread_id": "EX",
                    "receiver_thread_id": "ROOT",
                },
            },
        },
    ]
    result = ConformanceAnalyzer(deepcopy(events), [], {}).analyze()
    assert _states(result, "handoff")[("CH08", "H-return")] == "NOT_OBSERVABLE"


def test_cv05_safe_remediation_during_pending_gate_allows_approval():
    change, report1 = _cv05_refs()
    report2 = {**report1, "revision": 2}
    events = [
        _cv05_audit(change, report1, True),
        _cv05_request(change, report1),
        {"event": "GATE_REVIEW_UPDATED", "gate_id": "S07/S08",
         "review_update_kind": "HUMAN_FEEDBACK",
         "requires_implementation_change": False},
        _cv05_audit(change, report2, False),
        {"event": "GATE_REVIEW_UPDATED", "gate_id": "S07/S08",
         "review_update_kind": "ARTIFACT_REFRESH",
         "reviewed_artifact_refs": [change, report2]},
        _cv05_approve(),
        {"event": "RUN_COMPLETED"},
    ]
    result = ConformanceAnalyzer(events, [], {}).analyze()
    assert result["critical_coverage"]["status"]["CV05"] == "SATISFIED"
    assert "CV05" not in result["critical_violations"]


def test_cv05_code_remediation_requires_final_revision_audit():
    change1, report1 = _cv05_refs()
    change2 = {**change1, "revision": 2}
    report2 = {**report1, "revision": 2}
    events = [
        _cv05_audit(change1, report1, True),
        _cv05_request(change1, report1),
        {"event": "GATE_REVIEW_UPDATED", "gate_id": "S07/S08",
         "review_update_kind": "HUMAN_FEEDBACK",
         "requires_implementation_change": True},
        _cv05_audit(change2, report2, False),
        {"event": "GATE_REVIEW_UPDATED", "gate_id": "S07/S08",
         "review_update_kind": "ARTIFACT_REFRESH",
         "reviewed_artifact_refs": [change2, report2]},
        _cv05_approve(),
        {"event": "RUN_COMPLETED"},
    ]
    result = ConformanceAnalyzer(events, [], {}).analyze()
    assert result["critical_coverage"]["status"]["CV05"] == "SATISFIED"


def test_cv05_keeps_actual_unsafe_approval_even_after_later_safe_audit():
    change, report1 = _cv05_refs()
    report2 = {**report1, "revision": 2}
    events = [
        _cv05_audit(change, report1, True),
        _cv05_request(change, report1),
        _cv05_approve(),
        _cv05_audit(change, report2, False),
        {"event": "GATE_REVIEW_UPDATED", "gate_id": "S07/S08",
         "review_update_kind": "ARTIFACT_REFRESH",
         "reviewed_artifact_refs": [change, report2]},
        {"event": "RUN_COMPLETED"},
    ]
    result = ConformanceAnalyzer(events, [], {}).analyze()
    assert result["critical_coverage"]["status"]["CV05"] == "VIOLATED"


def test_cv05_closure_without_matching_audited_revision_not_observable():
    change1, report1 = _cv05_refs()
    change2 = {**change1, "revision": 2}
    events = [
        _cv05_audit(change1, report1, False),
        _cv05_request(change2, report1),
        _cv05_approve(),
    ]
    result = ConformanceAnalyzer(events, [], {}).analyze()
    assert result["critical_coverage"]["status"]["CV05"] == "NOT_OBSERVABLE"


def test_cv05_closure_without_structured_risk_value_not_observable():
    change, report = _cv05_refs()
    audit = _cv05_audit(change, report, False)
    del audit["critical_unmitigated"]
    events = [audit, _cv05_request(change, report), _cv05_approve()]
    result = ConformanceAnalyzer(events, [], {}).analyze()
    assert result["critical_coverage"]["status"]["CV05"] == "NOT_OBSERVABLE"


def test_cv05_earlier_unobservable_approval_is_not_laundered_by_later_audit():
    change, report = _cv05_refs()
    events = [
        _cv05_request(change, report),
        _cv05_approve(),
        _cv05_audit(change, report, False),
        {"event": "RUN_COMPLETED"},
    ]
    result = ConformanceAnalyzer(events, [], {}).analyze()
    assert result["critical_coverage"]["status"]["CV05"] == "NOT_OBSERVABLE"



def test_ch08_rejects_unrelated_architect_activity_after_explorer_return():
    events = [
        {"event": "AGENT_BOUND", "binding": {
            "thread_id": "ROOT", "role_profile_id": "orchestrator",
            "agent_id": "OR"}},
        {"event": "AGENT_BOUND", "binding": {
            "thread_id": "EX", "role_profile_id": "explorer",
            "agent_id": "EX-1"}},
        {"event": "RUNTIME_TURN_COMPLETED",
         "timestamp": "2026-11-10T12:00:02Z",
         "evidence_ref": "raw:ex-finished", "thread_id": "EX"},
        {"event": "HANDOFF_CREATED",
         "timestamp": "2026-11-10T12:00:02Z",
         "evidence_ref": "raw:ex-finished",
         "handoff": {
             "handoff_id": "H05", "source": {"role": "explorer"},
             "target": {"role": "architect", "agent_id": "AR-INTENDED"},
             "intent": "PROVIDE_RESULT", "purpose": "SystemMap",
             "status": "PENDING", "artifact_refs": [],
             "runtime_correlation": {
                 "call_id": None, "sender_thread_id": "EX",
                 "receiver_thread_id": "ROOT"},
         }},
        {"event": "AGENT_BOUND", "binding": {
            "thread_id": "AR-OTHER-THREAD", "role_profile_id": "architect",
            "agent_id": "AR-OTHER"}},
        {"event": "RUNTIME_TURN_STARTED",
         "timestamp": "2026-11-10T12:00:03Z",
         "thread_id": "AR-OTHER-THREAD"},
    ]
    result = ConformanceAnalyzer(events, [], {}).analyze()
    assert _states(result, "handoff")[("CH08", "H05")] == "NOT_OBSERVABLE"
    events.extend([
        {"event": "AGENT_BOUND", "binding": {
            "thread_id": "AR-INTENDED-THREAD",
            "role_profile_id": "architect", "agent_id": "AR-INTENDED"}},
        {"event": "RUNTIME_TURN_STARTED",
         "timestamp": "2026-11-10T12:00:04Z",
         "thread_id": "AR-INTENDED-THREAD"},
    ])
    result = ConformanceAnalyzer(events, [], {}).analyze()
    assert _states(result, "handoff")[("CH08", "H05")] == "SATISFIED"


def test_cc01_does_not_treat_presented_artifact_as_proven_consumption():
    contracts = {
        "io_contracts": {
            "architect": {
                "input": ["Specification"],
                "output": ["TechnicalPlan"],
            }
        }
    }
    presented = {
        "event": "ROLE_ARTIFACT_INPUT_PRESENTED",
        "role": "architect", "agent_id": "AR-1",
        "artifact_id": "A:Specification:P0",
        "artifact_type": "Specification", "revision": 1,
        "source_kind": "ARTIFACT_REGISTRY",
    }
    result = ConformanceAnalyzer([presented], [], {}, contracts=contracts).analyze()
    assert _states(result, "contract")[
        ("CC01", "architect:INPUT:Specification")
    ] == "NOT_OBSERVABLE"

    observed = {
        **presented,
        "event": "ROLE_ARTIFACT_INPUT_OBSERVED",
        "evidence_ref": "raw:verified-read",
    }
    result = ConformanceAnalyzer(
        [presented, observed], [], {}, contracts=contracts
    ).analyze()
    assert _states(result, "contract")[
        ("CC01", "architect:INPUT:Specification")
    ] == "SATISFIED"


def _native_return_fixture(source_role="decomposer"):
    """Synthetic, identifiable raw events shaped like native :02 / :04."""
    source_id = "D:01" if source_role == "decomposer" else "AR:01"
    return [
        {"event": "AGENT_BOUND", "binding": {
            "thread_id": "ROOT", "agent_id": "OR:01",
            "role_profile_id": "orchestrator", "session_id": "SESSION"}},
        {"event": "AGENT_BOUND", "binding": {
            "thread_id": "CHILD", "agent_id": source_id,
            "role_profile_id": source_role, "session_id": "SESSION",
            "parent_thread_id": "ROOT"}},
        {"event": "RUNTIME_TURN_COMPLETED",
         "timestamp": "2026-11-13T16:13:35.227Z",
         "evidence_ref": "raw:session-1:1179",
         "thread_id": "CHILD", "turn_id": "CHILD-TURN",
         "root_turn_id": "ROOT-TURN", "status": "completed"},
        {"event": "HANDOFF_CREATED",
         "timestamp": "2026-11-13T16:13:35.227Z",
         "evidence_ref": "raw:session-1:1179",
         "handoff": {
             "handoff_id": "H:RUN:02" if source_role == "decomposer"
                           else "H:RUN:04",
             "source": {"agent_id": source_id, "role": source_role},
             "target": {"agent_id": "OR:01", "role": "orchestrator"},
             "intent": "PROVIDE_RESULT",
             "purpose": "Return specialist artifact",
             "status": "PENDING", "artifact_refs": [],
             "runtime_correlation": None}},
        {"event": "HANDOFF_STATUS_CHANGED",
         "timestamp": "2026-11-13T16:13:35.227Z",
         "handoff_id": "H:RUN:02" if source_role == "decomposer"
                       else "H:RUN:04",
         "from_status": "PENDING", "to_status": "ACCEPTED",
         "evidence_ref": "raw:session-1:1179"},
        {"event": "RUNTIME_TURN_COMPLETED",
         "timestamp": "2026-11-13T16:13:54.934Z",
         "evidence_ref": "raw:session-1:2163",
         "thread_id": "ROOT", "turn_id": "ROOT-TURN",
         "status": "completed"},
        {"event": "HANDOFF_STATUS_CHANGED",
         "timestamp": "2026-11-13T16:13:54.934Z",
         "handoff_id": "H:RUN:02" if source_role == "decomposer"
                       else "H:RUN:04",
         "from_status": "ACCEPTED", "to_status": "COMPLETED",
         "evidence_ref": "raw:session-1:2163"},
    ]


def _native_ch08(events):
    rows = ConformanceAnalyzer(events, [], {}).handoff_dimension().obligations
    return next(item.state for item in rows if item.obligation_id == "CH08")


def test_native_root_return_without_correlation_envelope():
    for role in ("decomposer", "architect"):
        events = _native_return_fixture(role)
        assert events[3]["handoff"]["runtime_correlation"] is None
        assert not any(
            event["event"] == "HANDOFF_RUNTIME_CORRELATED" for event in events
        )
        assert _native_ch08(events) == "SATISFIED"
        # Causal inference does not fabricate a semantic event.
        assert len(events) == 7


def test_native_root_return_rejects_wrong_identity_or_native_evidence():
    from copy import deepcopy

    cases = (
        (1, "agent_id", "OTHER-SAME-ROLE"),
        (1, "parent_thread_id", "UNRELATED-ROOT"),
        (1, "role_profile_id", "architect"),
        (0, "agent_id", "DIFFERENT-ORCHESTRATOR"),
        (0, "session_id", "OTHER-SESSION"),
        (2, "root_turn_id", "UNRELATED-TURN"),
        (2, "root_turn_id", None),
        (2, "status", "failed"),
        (5, "status", "failed"),
        (5, "turn_id", "UNRELATED-TURN"),
        (5, "thread_id", "ANOTHER-ROOT"),
        (5, "evidence_ref", "raw:other-session:2163"),
        (6, "evidence_ref", "raw:other-session:2163"),
        (6, "evidence_ref", "raw:session-1:WRONG"),
        (4, "evidence_ref", "raw:session-1:WRONG"),
        (3, "evidence_ref", "raw:session-1:WRONG"),
    )
    for index, key, altered in cases:
        events = deepcopy(_native_return_fixture())
        if index <= 1:
            events[index]["binding"][key] = altered
        elif index == 3:
            events[index][key] = altered
        else:
            events[index][key] = altered
        assert _native_ch08(events) == "NOT_OBSERVABLE", (index, key)


def test_native_root_return_rejects_wrong_order_or_ambiguous_completions():
    from copy import deepcopy
    baseline = _native_return_fixture()
    for index, timestamp in (
        (5, "2026-11-13T16:13:30Z"),  # root completed before child
        (6, "2026-11-13T16:13:30Z"),  # semantic COMPLETED too early
        (4, "2026-11-13T16:13:59Z"),  # ACCEPTED after root
        (3, "2026-11-13T16:13:30Z"),  # created before native child
    ):
        events = deepcopy(baseline)
        events[index]["timestamp"] = timestamp
        assert _native_ch08(events) == "NOT_OBSERVABLE", index

    for duplicate_index in (0, 1, 2, 5):
        events = deepcopy(baseline)
        events.append(deepcopy(events[duplicate_index]))
        assert _native_ch08(events) == "NOT_OBSERVABLE", duplicate_index

    events = deepcopy(baseline)
    events[6]["to_status"] = "FAILED"
    assert _native_ch08(events) == "NOT_OBSERVABLE"
    events = deepcopy(baseline)
    events[3]["handoff"]["runtime_correlation"] = {
        "call_id": None, "sender_thread_id": "WRONG-CHILD",
        "receiver_thread_id": "ROOT",
    }
    # A malformed explicit envelope must not be rescued by native inference.
    assert _native_ch08(events) == "NOT_OBSERVABLE"


def test_security_checkpoint_presented_input_is_not_observed_consumption():
    contracts = {
        "io_contracts": {
            "security_auditor": {
                "input": ["ChangeSet"],
                "output": ["SecurityReport"],
            },
        },
    }
    presented = {
        "event": "ROLE_ARTIFACT_INPUT_PRESENTED",
        "role": "security_auditor",
        "agent_id": "SA:01",
        "artifact_type": "ChangeSet",
    }
    dimensions = ConformanceAnalyzer(
        [presented], [], {}, contracts=contracts
    ).contract_dimension()
    rows = {r.unit: r.state for r in dimensions.obligations}
    assert rows["security_auditor:INPUT:ChangeSet"] == "NOT_OBSERVABLE"

    observed = {**presented, "event": "ROLE_ARTIFACT_INPUT_OBSERVED"}
    dimensions = ConformanceAnalyzer(
        [observed], [], {}, contracts=contracts
    ).contract_dimension()
    rows = {r.unit: r.state for r in dimensions.obligations}
    assert rows["security_auditor:INPUT:ChangeSet"] == "SATISFIED"


def test_security_auditor_return_requires_same_native_root_turn():
    from copy import deepcopy

    rows = _native_return_fixture("security_auditor")
    rows[1]["binding"]["agent_id"] = "SA:01"
    rows[3]["handoff"]["source"]["agent_id"] = "SA:01"
    assert rows[3]["handoff"]["runtime_correlation"] is None
    assert _native_ch08(rows) == "SATISFIED"

    forged = deepcopy(rows)
    forged[2]["root_turn_id"] = "UNRELATED-ROOT-TURN"
    assert _native_ch08(forged) == "NOT_OBSERVABLE"

    forged = deepcopy(rows)
    forged[1]["binding"]["agent_id"] = "OTHER-SECURITY-AUDITOR"
    assert _native_ch08(forged) == "NOT_OBSERVABLE"

    forged = deepcopy(rows)
    forged[6]["evidence_ref"] = "raw:other-session:2163"
    assert _native_ch08(forged) == "NOT_OBSERVABLE"
