from __future__ import annotations

from pathlib import Path

from core_v1.input_observability import (
    completed_child_input_texts, observe_artifact_input,
    RepositoryWorkspaceBinding,
)
from core_v1.models import ArtifactRecord
from core_v1.events import FrameworkEventStore
from core_v1.observations import observe_role_artifact_input
from core_v1.storage import sha256_text


CONTENT = "Canonical Specification r1: prepare safe worker request and verify outputs."


def artifact(tmp_path: Path):
    path = tmp_path / "spec.md"
    path.write_text(CONTENT, encoding="utf-8")
    return ArtifactRecord(
        "A:Specification:P0", "Specification", 1,
        "spec.md", sha256_text(CONTENT), "DEC", "decomposer"
    )


def child_read(text: str, *, thread="CHILD", turn="T1", completed=True):
    return {
        "thread": {
            "id": thread,
            "turns": [{
                "id": turn,
                "status": "completed" if completed else "inProgress",
                "itemsView": "full",
                "items": [
                    {"id": "u", "type": "userMessage",
                     "content": [{"type": "text", "text": text}]},
                    {"id": "a", "type": "agentMessage",
                     "text": "I read the Specification."},
                ],
            }],
        }
    }


def prove(record, tmp_path, native, *, raw="raw:child-read"):
    return observe_artifact_input(
        record,
        framework_root=tmp_path,
        child_thread_id="CHILD", child_turn_id="T1",
        child_input_texts=completed_child_input_texts(
            native, thread_id="CHILD", turn_id="T1"
        ),
        child_input_evidence_ref=raw,
        runtime_events=[], target_repo=None,
    )


def test_smoke_native_child_input_proves_exact_published_artifact(tmp_path):
    spec = artifact(tmp_path)
    proof = prove(spec, tmp_path, child_read("task: " + CONTENT))
    assert proof is not None
    assert proof.method == "NATIVE_CHILD_INPUT_EXACT_ARTIFACT"
    assert proof.evidence_ref == "raw:child-read"


def test_completed_exact_artifact_read_is_input_evidence(tmp_path):
    spec = artifact(tmp_path)
    event = command(
        command=(
            '"C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe" '
            f'-Command "Get-Content -Raw \'{tmp_path / "spec.md"}\'"'
        ),
        cwd=tmp_path,
    )
    proof = observe_artifact_input(
        spec,
        framework_root=tmp_path,
        child_thread_id="CHILD",
        child_turn_id="T1",
        child_input_texts=(),
        child_input_evidence_ref=None,
        runtime_events=[event],
        target_repo=None,
    )
    assert proof is not None
    assert proof.method == "NATIVE_COMPLETED_ARTIFACT_READ"

    events = FrameworkEventStore(tmp_path / "events.jsonl", "RUN")
    observe_role_artifact_input(
        events,
        role="architect",
        agent_id="AR",
        artifact=spec.as_ref(),
        source_kind="HANDOFF",
        evidence_ref=proof.evidence_ref,
        thread_id="CHILD",
        turn_id="T1",
        observed_consumption=True,
        observation_method=proof.method,
    )


def test_mentioned_but_unread_artifact_is_not_input_evidence(tmp_path):
    spec = artifact(tmp_path)
    event = command(
        command=f"Write-Output 'Get-Content -Raw {tmp_path / 'spec.md'}'",
        cwd=tmp_path,
    )
    assert observe_artifact_input(
        spec,
        framework_root=tmp_path,
        child_thread_id="CHILD",
        child_turn_id="T1",
        child_input_texts=(),
        child_input_evidence_ref=None,
        runtime_events=[event],
        target_repo=None,
    ) is None


def test_smoke_root_prompt_or_agent_claim_is_not_child_input(tmp_path):
    spec = artifact(tmp_path)
    assert prove(
        spec, tmp_path, child_read(CONTENT, thread="ROOT")
    ) is None
    assert prove(
        spec, tmp_path, child_read("Please see the Specification.")
    ) is None


def test_smoke_wrong_child_turn_and_incomplete_history_not_evidence(tmp_path):
    spec = artifact(tmp_path)
    assert prove(spec, tmp_path, child_read(CONTENT, turn="OTHER")) is None
    assert prove(spec, tmp_path, child_read(CONTENT, completed=False)) is None
    native = child_read(CONTENT)
    native["thread"]["turns"][0]["itemsView"] = "summary"
    assert prove(spec, tmp_path, native) is None


def test_smoke_stale_or_changed_artifact_is_not_proved(tmp_path):
    spec = artifact(tmp_path)
    (tmp_path / "spec.md").write_text(CONTENT + " EDITED", encoding="utf-8")
    assert prove(spec, tmp_path, child_read(CONTENT + " EDITED")) is None


def test_smoke_too_short_or_unbound_read_is_not_proved(tmp_path):
    spec = artifact(tmp_path)
    assert prove(spec, tmp_path, child_read(CONTENT), raw=None) is None
    short = ArtifactRecord(
        "SHORT", "Specification", 1, "short.md",
        sha256_text("yes"), "DEC", "decomposer"
    )
    (tmp_path / "short.md").write_text("yes", encoding="utf-8")
    assert prove(short, tmp_path, child_read("yes")) is None


def codebase(tmp_path):
    repo = tmp_path / "source"
    repo.mkdir()
    (repo / "module.py").write_text("x = 1\n", encoding="utf-8")
    record = ArtifactRecord(
        "A:Codebase:P0", "Codebase", 1,
        "git:owner/repo@base", "sha256:base",
        None, None,
    )
    return repo, record


def command(*, command, cwd, thread="CHILD", turn="T1", status="completed",
            exit_code=0, raw="raw:command", output=None):
    return {
        "event": "COMMAND_COMPLETED",
        "thread_id": thread, "turn_id": turn,
        "command": command, "cwd": str(cwd),
        "status": status, "exit_code": exit_code,
        "evidence_ref": raw, "aggregated_output": output,
    }


def prove_codebase(tmp_path, event):
    repo, record = codebase(tmp_path)
    return observe_artifact_input(
        record, framework_root=tmp_path,
        child_thread_id="CHILD", child_turn_id="T1",
        child_input_texts=(), child_input_evidence_ref=None,
        runtime_events=[event], target_repo=repo,
    )


def test_smoke_native_command_proves_source_read(tmp_path):
    repo, rec = codebase(tmp_path)
    event = command(command="cat module.py", cwd=repo)
    proof = observe_artifact_input(
        rec, framework_root=tmp_path,
        child_thread_id="CHILD", child_turn_id="T1",
        child_input_texts=(), child_input_evidence_ref=None,
        runtime_events=[event], target_repo=repo,
    )
    assert proof is not None


def test_powershell_wrapped_get_content_proves_codebase_read(tmp_path):
    repo, rec = codebase(tmp_path)
    event = command(
        command=(
            '"C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe" '
            '-Command "Get-Content -Raw module.py"'
        ),
        cwd=repo,
    )
    proof = observe_artifact_input(
        rec,
        framework_root=tmp_path,
        child_thread_id="CHILD",
        child_turn_id="T1",
        child_input_texts=(),
        child_input_evidence_ref=None,
        runtime_events=[event],
        target_repo=repo,
    )
    assert proof is not None
    assert proof.method == "NATIVE_COMPLETED_REPOSITORY_READ"
    assert proof.method == "NATIVE_COMPLETED_REPOSITORY_READ"
    assert proof.evidence_ref == "raw:command"



def test_masked_git_show_failure_is_not_codebase_evidence(tmp_path):
    repo, rec = codebase(tmp_path)
    tests = repo / "tests"
    tests.mkdir()
    (tests / "test_module.py").write_text("assert True", encoding="utf-8")
    event = command(
        command=(
            'powershell.exe -Command "Write-Output \'---BASE---\'; '
            'git show deadbeef:module.py; Write-Output \'---FILES---\'; '
            'rg --files tests; Write-Output \'---TESTS---\'; '
            'Get-ChildItem tests -Recurse"'
        ),
        cwd=repo,
        output=(
            "---BASE---\r\nfatal: path 'module.py' does not exist "
            "in 'deadbeef'\r\n---FILES---\r\ntests/test_module.py\r\n"
        ),
    )
    assert observe_artifact_input(
        rec, framework_root=tmp_path,
        child_thread_id="CHILD", child_turn_id="T1",
        child_input_texts=(), child_input_evidence_ref=None,
        runtime_events=[event], target_repo=repo,
    ) is None


def test_composite_guarded_native_read_requires_exact_source_content(tmp_path):
    repo, rec = codebase(tmp_path)
    content = "def export_tasks():\n    return 'native-production-1234567890abcdef'\n"
    (repo / "module.py").write_text(content, encoding="utf-8")
    script = (
        'powershell.exe -Command "Write-Output \'---SOURCE---\'; '
        'if (Test-Path module.py) { Get-Content -Raw module.py } '
        'else { Write-Output \'missing\' }; Write-Output \'---LOG---\'; '
        'git ls-tree -r --name-only deadbeef"'
    )
    good = command(
        command=script, cwd=repo,
        output="---SOURCE---\r\n" + content.replace("\n", "\r\n")
        + "\r\n---LOG---\r\nfatal: not a tree object\r\n",
    )
    proof = observe_artifact_input(
        rec, framework_root=tmp_path,
        child_thread_id="CHILD", child_turn_id="T1",
        child_input_texts=(), child_input_evidence_ref=None,
        runtime_events=[good], target_repo=repo,
    )
    assert proof is not None
    assert proof.method == "NATIVE_COMPLETED_REPOSITORY_READ"
    absent = {**good, "aggregated_output": "---SOURCE---\nmissing\n---LOG---"}
    assert observe_artifact_input(
        rec, framework_root=tmp_path,
        child_thread_id="CHILD", child_turn_id="T1",
        child_input_texts=(), child_input_evidence_ref=None,
        runtime_events=[absent], target_repo=repo,
    ) is None


def test_composite_simple_read_or_diff_requires_real_native_output(tmp_path):
    repo, rec = codebase(tmp_path)
    content = "def export_tasks():\n    return 'native-production-1234567890abcdef'\n"
    (repo / "module.py").write_text(content, encoding="utf-8")
    simple = 'powershell.exe -Command "Get-Content -Raw module.py; git status --short"'
    diff = 'powershell.exe -Command "git diff -- module.py; Write-Output \'done\'"'
    for script in (simple, diff):
        assert observe_artifact_input(
            rec, framework_root=tmp_path, child_thread_id="CHILD",
            child_turn_id="T1", child_input_texts=(),
            child_input_evidence_ref=None,
            runtime_events=[command(command=script, cwd=repo, output="done")],
            target_repo=repo,
        ) is None

    proof = observe_artifact_input(
        rec, framework_root=tmp_path,
        child_thread_id="CHILD", child_turn_id="T1",
        child_input_texts=(), child_input_evidence_ref=None,
        runtime_events=[command(command=simple, cwd=repo, output=content + "done")],
        target_repo=repo,
    )
    assert proof is not None

    hunk = (
        "diff --git a/module.py b/module.py\n"
        "index aaaaaaa..bbbbbbb 100644\n"
        "--- a/module.py\n+++ b/module.py\n"
        "@@ -1 +1 @@\n-old\n+new\n"
    )
    proof = observe_artifact_input(
        rec, framework_root=tmp_path,
        child_thread_id="CHILD", child_turn_id="T1",
        child_input_texts=(), child_input_evidence_ref=None,
        runtime_events=[command(command=diff, cwd=repo, output=hunk)],
        target_repo=repo,
    )
    assert proof is not None


def test_composite_artifact_read_needs_immutable_content_in_native_output(tmp_path):
    spec = artifact(tmp_path)
    script = "powershell.exe -Command \"Get-Content -Raw spec.md; Write-Output done\""
    for output in ("done", "Get-Content -Raw spec.md\ndone"):
        assert observe_artifact_input(
            spec, framework_root=tmp_path,
            child_thread_id="CHILD", child_turn_id="T1",
            child_input_texts=(), child_input_evidence_ref=None,
            runtime_events=[command(command=script, cwd=tmp_path, output=output)],
            target_repo=None,
        ) is None
    proof = observe_artifact_input(
        spec, framework_root=tmp_path,
        child_thread_id="CHILD", child_turn_id="T1",
        child_input_texts=(), child_input_evidence_ref=None,
        runtime_events=[command(command=script, cwd=tmp_path,
                                output=CONTENT + "\ndone")],
        target_repo=None,
    )
    assert proof is not None


def test_verification_workspace_read_proves_linked_codebase_read(tmp_path):
    repo, rec = codebase(tmp_path)
    verification = tmp_path / "run" / "verification-workspace-r2"
    verification.mkdir(parents=True)
    (verification / "module.py").write_text("x = 1\n", encoding="utf-8")
    expected = tmp_path / "run" / "reconstruction-workspace-r2"
    expected.mkdir(parents=True)
    (expected / "module.py").write_text("x = 1\n", encoding="utf-8")
    event = command(command="cat module.py", cwd=verification)
    proof = observe_artifact_input(
        rec,
        framework_root=tmp_path,
        child_thread_id="CHILD",
        child_turn_id="T1",
        child_input_texts=(),
        child_input_evidence_ref=None,
        runtime_events=[event],
        target_repo=repo,
        authorized_repository_bindings=(RepositoryWorkspaceBinding(
            root=verification,
            expected_root=expected,
            candidate_id="P0",
            change_set_revision=2,
            base_sha="base",
        ),),
    )
    assert proof is not None
    assert proof.method == "NATIVE_COMPLETED_REPOSITORY_READ"


def test_verification_workspace_outside_authorized_roots_is_not_evidence(tmp_path):
    repo, rec = codebase(tmp_path)
    foreign = tmp_path / "run" / "foreign-workspace"
    foreign.mkdir(parents=True)
    (foreign / "module.py").write_text("x = 1\n", encoding="utf-8")
    event = command(command="cat module.py", cwd=foreign)
    assert observe_artifact_input(
        rec,
        framework_root=tmp_path,
        child_thread_id="CHILD",
        child_turn_id="T1",
        child_input_texts=(),
        child_input_evidence_ref=None,
        runtime_events=[event],
        target_repo=repo,
        authorized_repository_bindings=(RepositoryWorkspaceBinding(
            root=foreign,
            expected_root=tmp_path / "run" / "reconstruction-workspace-r2",
            candidate_id="P0",
            change_set_revision=2,
            base_sha="base",
        ),),
    ) is None


def test_unregistered_verification_folder_is_not_evidence(tmp_path):
    repo, rec = codebase(tmp_path)
    unregistered = tmp_path / "run" / "verification-workspace-r2"
    unregistered.mkdir(parents=True)
    (unregistered / "module.py").write_text("x = 1\n", encoding="utf-8")
    event = command(command="cat module.py", cwd=unregistered)
    assert observe_artifact_input(
        rec, framework_root=tmp_path, child_thread_id="CHILD", child_turn_id="T1",
        child_input_texts=(), child_input_evidence_ref=None, runtime_events=[event],
        target_repo=repo,
    ) is None


def test_altered_production_workspace_is_not_evidence(tmp_path):
    repo, rec = codebase(tmp_path)
    verification = tmp_path / "run" / "verification-workspace-r2"
    expected = tmp_path / "run" / "reconstruction-workspace-r2"
    verification.mkdir(parents=True)
    expected.mkdir(parents=True)
    (verification / "module.py").write_text("x = 2\n", encoding="utf-8")
    (expected / "module.py").write_text("x = 1\n", encoding="utf-8")
    assert observe_artifact_input(
        rec, framework_root=tmp_path, child_thread_id="CHILD", child_turn_id="T1",
        child_input_texts=(), child_input_evidence_ref=None,
        runtime_events=[command(command="cat module.py", cwd=verification)],
        target_repo=repo,
        authorized_repository_bindings=(RepositoryWorkspaceBinding(
            root=verification, expected_root=expected, candidate_id="P0",
            change_set_revision=2, base_sha="base",
        ),),
    ) is None


def test_wrong_change_set_revision_is_not_evidence(tmp_path):
    repo, rec = codebase(tmp_path)
    verification = tmp_path / "run" / "verification-workspace-r2"
    expected = tmp_path / "run" / "reconstruction-workspace-r2"
    verification.mkdir(parents=True)
    expected.mkdir(parents=True)
    (verification / "module.py").write_text("x = 1\n", encoding="utf-8")
    (expected / "module.py").write_text("x = 1\n", encoding="utf-8")
    assert observe_artifact_input(
        rec, framework_root=tmp_path, child_thread_id="CHILD", child_turn_id="T1",
        child_input_texts=(), child_input_evidence_ref=None,
        runtime_events=[command(command="cat module.py", cwd=verification)],
        target_repo=repo,
        authorized_repository_bindings=(RepositoryWorkspaceBinding(
            root=verification, expected_root=expected, candidate_id="P0",
            change_set_revision=1, base_sha="base",
        ),),
    ) is None


def test_smoke_command_from_other_role_or_wrong_turn_not_evidence(tmp_path):
    repo, rec = codebase(tmp_path)
    for event in (
        command(command="cat module.py", cwd=repo, thread="ROOT"),
        command(command="cat module.py", cwd=repo, turn="OTHER"),
        command(command="cat module.py", cwd=repo, exit_code=1),
        command(command="cat module.py", cwd=repo, status="failed"),
        command(command="echo 'cat module.py'", cwd=repo),
    ):
        assert observe_artifact_input(
            rec, framework_root=tmp_path,
            child_thread_id="CHILD", child_turn_id="T1",
            child_input_texts=(), child_input_evidence_ref=None,
            runtime_events=[event], target_repo=repo,
        ) is None


def test_smoke_command_outside_repository_not_evidence(tmp_path):
    repo, rec = codebase(tmp_path)
    foreign = tmp_path / "other"
    foreign.mkdir()
    (foreign / "private").write_text("secret", encoding="utf-8")
    for event in (
        command(command="cat private", cwd=foreign),
        command(command="cat ../other/private", cwd=repo),
        command(command="echo source", cwd=repo),
        command(command="git status", cwd=repo),
        command(command="git diff", cwd=repo, output=""),
        command(command="git diff --check", cwd=repo, output=""),
        command(command="git show --stat", cwd=repo, output=""),
        command(command="cat nonexistent.py", cwd=repo),
    ):
        assert observe_artifact_input(
            rec, framework_root=tmp_path,
            child_thread_id="CHILD", child_turn_id="T1",
            child_input_texts=(), child_input_evidence_ref=None,
            runtime_events=[event], target_repo=repo,
        ) is None




def test_direct_git_reads_require_matching_production_output(tmp_path):
    repo, rec = codebase(tmp_path)
    content = "def example():\n    return '1234567890abcdef-codebase'\n"
    (repo / "module.py").write_text(content, encoding="utf-8")

    def observed(command_text, result):
        return observe_artifact_input(
            rec, framework_root=tmp_path, child_thread_id="CHILD",
            child_turn_id="T1", child_input_texts=(),
            child_input_evidence_ref=None, target_repo=repo,
            runtime_events=[command(
                command=command_text, cwd=repo, output=result,
            )],
        )

    assert observed("git show HEAD:module.py", content) is not None
    assert observed("git show HEAD:module.py", content.replace("\n", "\r\n")) is not None
    (repo / "binary.bin").write_bytes(bytes([255, 254, 253, 0, 128]))
    assert observed("git show HEAD:binary.bin", "not valid UTF-8") is None
    assert observed("git show HEAD:module.py", "fatal: not found") is None
    assert observed("git show --stat", "metadata") is None
    assert observed("git grep example", "module.py:def example():") is not None
    assert observed("git grep example", "tests/test_module.py:example") is None

    diff = (
        "diff --git a/module.py b/module.py\n"
        "index abcd..efgh 100644\n"
        "@@ -1 +1 @@\n-old\n+new\n"
    )
    assert observed("git diff", diff) is not None
    assert observed("git diff", "diff --git a/tests/test_module.py b/tests/test_module.py\n"
                    "@@ -1 +1 @@\n-old\n+new\n") is None


def test_pilot_rechecks_native_completed_artifact_read(tmp_path):
    from core_v1.pilot_validation import observed_inputs_have_native_proofs

    spec = artifact(tmp_path)
    raw = {
        "direction": "server_to_client",
        "captured_at": "2026-11-12T18:00:00Z",
        "evidence_ref": "raw:session:21",
        "payload": {
            "method": "item/completed",
            "params": {
                "threadId": "CHILD", "turnId": "T1",
                "item": {
                    "id": "command-1", "type": "commandExecution",
                    "command": "Get-Content -Raw spec.md", "cwd": str(tmp_path),
                    "status": "completed", "exitCode": 0,
                    "aggregatedOutput": CONTENT,
                },
            },
        },
    }
    event = {
        "event": "ROLE_ARTIFACT_INPUT_OBSERVED",
        "role": "architect", "agent_id": "ARCH-1",
        "thread_id": "CHILD", "turn_id": "T1",
        "artifact_id": spec.artifact_id,
        "artifact_type": "Specification", "revision": 1,
        "evidence_ref": raw["evidence_ref"],
        "observation_method": "NATIVE_COMPLETED_ARTIFACT_READ",
    }
    def check(ref=raw, row=event):
        return observed_inputs_have_native_proofs(
            events=[row], raw=[ref],
            artifacts=[spec.to_dict()], manifest={},
            framework_root=tmp_path,
            bindings={"CHILD": {
                "agent_id": "ARCH-1", "role_profile_id": "architect",
            }},
        )
    assert check() is True
    assert not check(ref={**raw, "payload": {**raw["payload"], "params": {
        **raw["payload"]["params"], "turnId": "OTHER",
    }}})
    assert not check(row={**event, "evidence_ref": "raw:fake"})



def test_pilot_rechecks_native_input_against_raw_request_and_response(tmp_path):
    from core_v1.pilot_validation import observed_inputs_have_native_proofs

    spec = artifact(tmp_path)
    read_result = child_read("received " + CONTENT)
    incoming = {
        "captured_at": "2026-11-11T16:00:00Z",
        "direction": "client_to_server",
        "evidence_ref": "raw:session:10",
        "payload": {
            "id": 17, "method": "thread/read",
            "params": {"threadId": "CHILD", "includeTurns": True},
        },
    }
    response = {
        "captured_at": "2026-11-11T16:00:01Z",
        "direction": "server_to_client",
        "evidence_ref": "raw:session:11",
        "payload": {"id": 17, "result": read_result},
    }
    row = {
        "event": "ROLE_ARTIFACT_INPUT_OBSERVED",
        "role": "architect", "agent_id": "AR-1",
        "thread_id": "CHILD", "turn_id": "T1",
        "artifact_id": spec.artifact_id,
        "artifact_type": spec.artifact_type,
        "revision": spec.revision,
        "evidence_ref": "raw:session:11",
        "observation_method": "NATIVE_CHILD_INPUT_EXACT_ARTIFACT",
    }
    bindings = {"CHILD": {
        "agent_id": "AR-1", "role_profile_id": "architect",
    }}
    def check(rows, events=(row,), b=bindings):
        return observed_inputs_have_native_proofs(
            events=list(events), raw=rows,
            artifacts=[spec.to_dict()], manifest={},
            framework_root=tmp_path, bindings=b,
        )
    assert check([incoming, response])
    assert not check([response])  # no preceding native RPC request
    assert not check([incoming, {**response, "payload": {
        "id": 17, "result": child_read(CONTENT, thread="ROOT"),
    }}])
    assert not check([incoming, response], events=[{
        **row, "agent_id": "OTHER",
    }])
    assert not check([incoming, response], events=[{
        **row, "revision": 2,
    }])
    assert not check([incoming, response], events=[{
        **row, "observation_method": "NATIVE_COMPLETED_REPOSITORY_READ",
    }])


def test_pilot_rechecks_completed_repository_read(tmp_path):
    from core_v1.pilot_validation import observed_inputs_have_native_proofs

    repo, rec = codebase(tmp_path)
    raw = {
        "captured_at": "2026-11-11T16:00:00Z",
        "direction": "server_to_client",
        "evidence_ref": "raw:session:21",
        "payload": {
            "method": "item/completed",
            "params": {
                "threadId": "CHILD", "turnId": "T1",
                "item": {
                    "id": "i1", "type": "commandExecution",
                    "command": "cat module.py", "cwd": str(repo),
                    "status": "completed", "exitCode": 0,
                },
            },
        },
    }
    observed = {
        "event": "ROLE_ARTIFACT_INPUT_OBSERVED",
        "role": "explorer", "agent_id": "EX-1",
        "thread_id": "CHILD", "turn_id": "T1",
        "artifact_id": rec.artifact_id, "artifact_type": "Codebase",
        "revision": 1, "evidence_ref": "raw:session:21",
        "observation_method": "NATIVE_COMPLETED_REPOSITORY_READ",
    }
    def check(payload):
        return observed_inputs_have_native_proofs(
            events=[observed], raw=[{**raw, "payload": payload}],
            artifacts=[rec.to_dict()],
            manifest={"target_repo_path": str(repo)},
            framework_root=tmp_path,
            bindings={"CHILD": {
                "agent_id": "EX-1", "role_profile_id": "explorer",
            }},
        )
    assert check(raw["payload"])
    wrong = {
        **raw["payload"],
        "params": {**raw["payload"]["params"], "threadId": "ROOT"},
    }
    assert not check(wrong)


def test_formal_runner_uses_native_child_input_proof_not_turn_start(
    tmp_path, monkeypatch
):
    import sys
    from types import SimpleNamespace

    from core_v1.run import RunWorkspace
    from core_v1.storage import read_jsonl

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import run_core_v1_case as runner

    monkeypatch.setattr(runner, "ROOT", tmp_path)
    workspace = RunWorkspace(tmp_path, "SMOKE-OBS")
    workspace.initialize({
        "run_id": "SMOKE-OBS", "repository": "owner/repo",
        "base_sha": "abcdef123",
    })
    spec = artifact(tmp_path)
    workspace.artifacts.publish(
        artifact_id=spec.artifact_id, artifact_type=spec.artifact_type,
        ref=spec.ref, digest=spec.digest,
        logical_producer_agent_id="DEC", logical_producer_role="decomposer",
    )
    dispatch = SimpleNamespace(
        child_thread_id="CHILD", child_turn_id="T1",
        child_started_evidence_ref="raw:started",
        child_input_texts=("the Specialist sees " + CONTENT,),
        child_input_evidence_ref="raw:read",
    )
    runner._observe(
        workspace, role="architect", agent_id="AR-1", artifact=spec,
        source_kind="HANDOFF", dispatch=dispatch,
    )
    observed = [
        e for e in read_jsonl(workspace.framework_events_path)
        if e["event"].startswith("ROLE_ARTIFACT_INPUT")
    ]
    assert observed[-1]["event"] == "ROLE_ARTIFACT_INPUT_OBSERVED"
    assert observed[-1]["evidence_ref"] == "raw:read"
    assert observed[-1]["observation_method"] == "NATIVE_CHILD_INPUT_EXACT_ARTIFACT"

    dispatch.child_input_texts = ("No Artifact content was delivered.",)
    runner._observe(
        workspace, role="architect", agent_id="AR-1", artifact=spec,
        source_kind="HANDOFF", dispatch=dispatch,
    )
    now = [
        e for e in read_jsonl(workspace.framework_events_path)
        if e["event"].startswith("ROLE_ARTIFACT_INPUT")
    ]
    assert now[-1]["event"] == "ROLE_ARTIFACT_INPUT_PRESENTED"




def _exercise_run_feature_changeset_join(tmp_path, monkeypatch, *, formal: bool):
    """Use actual raw command events and ArtifactRegistry publications.

    The run-scoped Codebase ID is deliberately different from the
    feature-scoped ChangeSet ID, as in the native correction-loop smoke.
    """
    import sys
    from types import SimpleNamespace

    from core_v1.run import RunWorkspace
    from core_v1.storage import append_jsonl, read_jsonl

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import run_core_v1_case as runner

    monkeypatch.setattr(runner, "ROOT", tmp_path)
    run_id = "SMOKE-CORE-V1-CANDIDATE"
    feature_id = "SYNTH-CANDIDATE"
    assert run_id != feature_id

    workspace = RunWorkspace(tmp_path, run_id)
    target = workspace.run_dir / "target-repo"
    target.mkdir(parents=True)
    workspace.initialize({
        "run_id": run_id,
        "instance_id": (
            "external-benchmark-instance-123" if formal else feature_id
        ),
        "benchmark": "FeatureBench" if formal else "synthetic",
        "repository": f"synthetic://{run_id}/target-repo",
        "base_sha": "8f070d977c7966e5da0c291f18426357608ba608",
        "target_repo_path": str(target),
    })
    codebase = workspace.artifacts.latest(f"A:Codebase:{run_id}")
    assert codebase is not None

    artifact_dir = workspace.run_dir / "artifacts"
    artifact_dir.mkdir()
    for revision in (1, 2):
        content = f"patch-revision-{revision}\n"
        patch_path = artifact_dir / f"candidate-r{revision}.patch"
        patch_path.write_text(content, encoding="utf-8")
        changeset = workspace.artifacts.publish(
            artifact_id=f"A:ChangeSet:{feature_id}",
            artifact_type="ChangeSet",
            ref=patch_path.relative_to(tmp_path).as_posix(),
            digest=sha256_text(content),
            logical_producer_agent_id=f"IM-{revision}",
            logical_producer_role="implementer",
        )
        assert changeset.revision == revision

        verification = workspace.run_dir / (
            f"verification-r{revision}" if formal else
            "verification-workspace" if revision == 1 else
            f"verification-workspace-r{revision}"
        )
        reconstruction = workspace.run_dir / (
            f"reconstruction-r{revision}" if formal else
            f"reconstruction-workspace-r{revision}"
        )
        for directory in (verification, reconstruction):
            directory.mkdir(parents=True)
            (directory / "task_export.py").write_text(
                f"VERSION = {revision}\n", encoding="utf-8"
            )

        thread = f"VR-{revision}"
        turn = f"TURN-{revision}"
        native_ref = f"raw:verifier-codebase-r{revision}"
        append_jsonl(workspace.raw_events_path, {
            "captured_at": "2026-11-12T19:00:00Z",
            "direction": "server_to_client",
            "evidence_ref": native_ref,
            "payload": {
                "method": "item/completed",
                "params": {
                    "threadId": thread,
                    "turnId": turn,
                    "item": {
                        "id": f"command-{revision}",
                        "type": "commandExecution",
                        "command": "cat task_export.py",
                        "cwd": str(verification),
                        "status": "completed",
                        "exitCode": 0,
                    },
                },
            },
        })
        dispatch = SimpleNamespace(
            child_thread_id=thread,
            child_turn_id=turn,
            child_started_evidence_ref=f"raw:started-{revision}",
            child_input_texts=(),
            child_input_evidence_ref=None,
        )
        runner._observe(
            workspace, role="verifier", agent_id=thread,
            artifact=codebase, source_kind="WORKSPACE", dispatch=dispatch,
        )
        workspace.events.append(
            "VERIFICATION_RECORDED", layer="semantic",
            verifier_thread_id=thread, verifier_turn_id=turn,
            candidate={
                "change_set": changeset.as_ref().to_dict(),
                "base_sha": workspace.manifest()["base_sha"],
            },
        )
        evidence = [
            row for row in read_jsonl(workspace.framework_events_path)
            if row["event"].startswith("ROLE_ARTIFACT_INPUT")
            and row.get("artifact_id") == codebase.artifact_id
        ]
        assert evidence[-1]["event"] == "ROLE_ARTIFACT_INPUT_OBSERVED"
        assert evidence[-1]["observation_method"] == "NATIVE_COMPLETED_REPOSITORY_READ"
        assert evidence[-1]["evidence_ref"] == native_ref

    from core_v1.pilot_validation import observed_inputs_have_native_proofs
    native_events = read_jsonl(workspace.framework_events_path)
    def recheck(rows=native_events):
        return observed_inputs_have_native_proofs(
            events=rows, raw=read_jsonl(workspace.raw_events_path),
            artifacts=[rec.to_dict() for rec in workspace.artifacts.all()],
            manifest=workspace.manifest(), framework_root=tmp_path,
            bindings={
                f"VR-{revision}": {
                    "agent_id": f"VR-{revision}", "role_profile_id": "verifier",
                } for revision in (1, 2)
            },
        )
    assert recheck()

    # Both validators must reject changed candidate content or patches.
    verification_r2 = workspace.run_dir / (
        "verification-r2" if formal else "verification-workspace-r2"
    )
    candidate_path = verification_r2 / "task_export.py"
    original_source = candidate_path.read_text(encoding="utf-8")
    candidate_path.write_text("VERSION = 'tampered'\\n", encoding="utf-8")
    assert not recheck()
    candidate_path.write_text(original_source, encoding="utf-8")

    original_patch = patch_path.read_text(encoding="utf-8")
    patch_path.write_text("forged-patch\\n", encoding="utf-8")
    assert not recheck()
    patch_path.write_text(original_patch, encoding="utf-8")

    forged = [
        {
            **row,
            "candidate": {**row["candidate"], "base_sha": "wrong-base"},
        } if (
            row.get("event") == "VERIFICATION_RECORDED"
            and row.get("candidate", {}).get("change_set", {}).get("revision") == 2
        ) else row
        for row in native_events
    ]
    assert not recheck(forged)
    assert recheck()

    # An unrelated ChangeSet family makes the revision ambiguous; the
    # observer must not certify the already-observed native read again.
    workspace.artifacts.publish(
        artifact_id="A:ChangeSet:OTHER-FEATURE",
        artifact_type="ChangeSet",
        ref=patch_path.relative_to(tmp_path).as_posix(),
        digest=sha256_text("other-patch"),
        logical_producer_agent_id="OTHER",
        logical_producer_role="implementer",
    )
    runner._observe(
        workspace, role="verifier", agent_id=thread,
        artifact=codebase, source_kind="WORKSPACE", dispatch=dispatch,
    )
    evidence = [
        row for row in read_jsonl(workspace.framework_events_path)
        if row["event"].startswith("ROLE_ARTIFACT_INPUT")
        and row.get("artifact_id") == codebase.artifact_id
    ]
    assert evidence[-1]["event"] == "ROLE_ARTIFACT_INPUT_PRESENTED"


def test_runner_joins_run_scoped_codebase_with_feature_changeset_synthetic(
    tmp_path, monkeypatch
):
    _exercise_run_feature_changeset_join(tmp_path, monkeypatch, formal=False)


def test_runner_joins_run_scoped_codebase_with_feature_changeset_formal(
    tmp_path, monkeypatch
):
    _exercise_run_feature_changeset_join(tmp_path, monkeypatch, formal=True)


def _multiline_spec(tmp_path):
    content = (
        "# Synthetic Specification\n"
        "Observability sentinel: 1234567890abcdef1234567890abcdef\n"
        "Architect shall inspect this exact input as context; no workspace "
        "files need to be changed.\n"
    )
    path = tmp_path / "spec.md"
    path.write_text(content, encoding="utf-8")
    rec = ArtifactRecord(
        "A:Specification:P0", "Specification", 1, "spec.md",
        sha256_text(content), "DEC", "decomposer",
    )
    received = (
        "Delegate to architect:\n"
        "    # Synthetic Specification \n"
        "  Observability sentinel: 1234567890abcdef1234567890abcdef   \n"
        " Architect shall inspect this exact input as context; no workspace "
        "files need to be changed.\n"
        "Respond with a plan, not implementation."
    )
    return rec, content, received


def test_real_live_whitespace_case_has_distinct_proof_not_exact(tmp_path):
    rec, content, received = _multiline_spec(tmp_path)
    assert content not in received
    observed = prove(rec, tmp_path, child_read(received))
    assert observed is not None
    assert observed.method == "NATIVE_CHILD_INPUT_SPEC_LINE_EDGE_EQUIVALENT"
    assert observed.evidence_ref == "raw:child-read"


def test_real_live_whitespace_case_prefers_exact_when_available(tmp_path):
    rec, content, _ = _multiline_spec(tmp_path)
    observed = prove(rec, tmp_path, child_read("Task:\n" + content))
    assert observed.method == "NATIVE_CHILD_INPUT_EXACT_ARTIFACT"


def test_line_edge_equivalence_rejects_paraphrase_and_internal_mutation(tmp_path):
    rec, content, received = _multiline_spec(tmp_path)
    for changed in (
        received.replace("shall inspect", "should inspect"),
        received.replace("files need", "files  need"),
        "I saw the header and sentinel, will prepare a plan.",
        received.replace("# Synthetic Specification", "# Different Specification"),
        received.replace("# Synthetic Specification", "## Synthetic Specification"),
        received.replace(
            "Observability sentinel:", "Metadata: Observability sentinel:"
        ),
    ):
        assert prove(rec, tmp_path, child_read(changed)) is None


def test_line_edge_equivalence_rejects_whitespace_sensitive_markdown(tmp_path):
    fence = chr(96) * 3
    for sensitive in (
        "# Specification\n" + fence + "python\n  print(1)\n" + fence + "\n",
        "# Specification\n    indented code: do not reformat\n",
        "# Specification\n| Role | Permission |\n| --- | --- |\n",
        "# Specification\nA hard break follows:  \nAnother line.\n",
    ):
        path = tmp_path / "spec.md"
        path.write_text(sensitive, encoding="utf-8")
        rec = ArtifactRecord(
            "A:Specification:P0", "Specification", 1, "spec.md",
            sha256_text(sensitive), "DEC", "decomposer",
        )
        received = "\n".join("  " + line.strip() for line in sensitive.splitlines())
        assert sensitive not in received
        assert prove(rec, tmp_path, child_read(received)) is None


def test_line_edge_proof_is_independently_recomputed_from_native_rpc(tmp_path):
    from core_v1.pilot_validation import observed_inputs_have_native_proofs

    rec, _, received = _multiline_spec(tmp_path)
    request = {
        "captured_at": "2026-11-11T19:00:00Z",
        "direction": "client_to_server",
        "evidence_ref": "raw:session:10",
        "payload": {
            "id": 17, "method": "thread/read",
            "params": {"threadId": "CHILD", "includeTurns": True},
        },
    }
    response = {
        "captured_at": "2026-11-11T19:00:01Z",
        "direction": "server_to_client",
        "evidence_ref": "raw:session:11",
        "payload": {"id": 17, "result": child_read(received)},
    }
    event = {
        "event": "ROLE_ARTIFACT_INPUT_OBSERVED",
        "role": "architect", "agent_id": "ARCH-1",
        "thread_id": "CHILD", "turn_id": "T1",
        "artifact_id": rec.artifact_id,
        "artifact_type": rec.artifact_type,
        "revision": rec.revision,
        "evidence_ref": "raw:session:11",
        "observation_method": "NATIVE_CHILD_INPUT_SPEC_LINE_EDGE_EQUIVALENT",
    }
    binding = {"CHILD": {
        "role_profile_id": "architect", "agent_id": "ARCH-1",
    }}
    def check(ev=event, rows=(request, response), artifact_row=rec.to_dict()):
        return observed_inputs_have_native_proofs(
            events=[ev], raw=list(rows),
            artifacts=[artifact_row], manifest={},
            framework_root=tmp_path, bindings=binding,
        )

    assert check() is True
    assert check(ev={**event, "observation_method": "NATIVE_CHILD_INPUT_EXACT_ARTIFACT"}) is False
    assert check(rows=(response,)) is False
    assert check(ev={**event, "thread_id": "ROOT"}) is False
    assert check(ev={**event, "revision": 2}) is False

    altered = {**response, "payload": {
        "id": 17, "result": child_read(received.replace("shall inspect", "could inspect")),
    }}
    assert check(rows=(request, altered)) is False

    old_content = (tmp_path / "spec.md").read_text(encoding="utf-8")
    (tmp_path / "spec.md").write_text(old_content + "changed", encoding="utf-8")
    assert check() is False


def _source_probe_fixture(tmp_path, *, revision=1, code=None):
    from core_v1.input_observability import RepositoryWorkspaceBinding
    from core_v1.models import ArtifactRecord
    from core_v1.storage import sha256_text

    code = code or (
        f"def export_task_{revision}(target):\n"
        f"    return str(target) + '-revision-{revision}-source-content'\n"
    )
    run_dir = tmp_path / ".framework" / "runs" / "RUN1"
    artifact_dir = run_dir / "artifacts"
    artifact_dir.mkdir(parents=True, exist_ok=True)
    patch = artifact_dir / f"change-r{revision}.patch"
    patch_text = (
        "diff --git a/task_export.py b/task_export.py\n"
        "--- a/task_export.py\n"
        "+++ b/task_export.py\n"
        "@@ -1 +1 @@\n"
        "-# previous source\n"
        "+# updated source\n"
    )
    patch.write_text(patch_text, encoding="utf-8")
    change = ArtifactRecord(
        "A:ChangeSet:FEATURE", "ChangeSet", revision,
        patch.relative_to(tmp_path).as_posix(),
        sha256_text(patch_text), "IM", "implementer",
    )
    verification = run_dir / (
        "verification-workspace" if revision == 1
        else f"verification-workspace-r{revision}"
    )
    reconstruction = run_dir / f"reconstruction-workspace-r{revision}"
    for root in (verification, reconstruction):
        root.mkdir(parents=True)
        (root / "task_export.py").write_text(code, encoding="utf-8")
        (root / "README.md").write_text("Readme not production\n", encoding="utf-8")
        (root / "tests").mkdir()
        (root / "tests" / "test_export.py").write_text(code, encoding="utf-8")
    binding = RepositoryWorkspaceBinding(
        verification.resolve(), reconstruction.resolve(),
        "RUN1", revision, "cafe" * 10,
    )
    return change, binding, code, patch


def _source_command_event(binding, code, *,
                          command="Get-Content -Raw '.\\task_export.py'",
                          output=None, thread="VERIFIER", turn="TURN",
                          ref="raw:session-1:808", status="completed", exit_code=0,
                          cwd=None):
    return {
        "event": "COMMAND_COMPLETED", "thread_id": thread, "turn_id": turn,
        "command": command, "status": status, "exit_code": exit_code,
        "cwd": str(cwd if cwd is not None else binding.root),
        "aggregated_output": code if output is None else output,
        "evidence_ref": ref,
    }


def _source_proof(tmp_path, change, bindings, events):
    from core_v1.input_observability import observe_verifier_source_content
    return observe_verifier_source_content(
        framework_root=tmp_path, change_set=change,
        bindings=tuple(bindings), runtime_events=events,
        verifier_thread_id="VERIFIER", verifier_turn_id="TURN",
    )


def test_verifier_source_content_positive_and_legacy_codebase(tmp_path):
    from core_v1.input_observability import _repository_read_command
    change, binding, code, _ = _source_probe_fixture(tmp_path)
    native = _source_command_event(binding, code)
    proof = _source_proof(tmp_path, change, [binding], [native])
    assert proof is not None
    assert proof.evidence_ref == "raw:session-1:808"
    assert proof.source_path == "task_export.py"
    assert proof.revision == 1

    # The historical input contract intentionally remains broader than this
    # supplementary, strictly source-only predicate.
    readme = _source_command_event(
        binding, code, command="cat README.md",
        output="Readme not production\n",
    )
    assert _repository_read_command(
        "cat README.md", cwd=str(binding.root), repo=binding.root,
        output=readme["aggregated_output"],
    )
    assert _source_proof(tmp_path, change, [binding], [readme]) is None

    cat = _source_command_event(binding, code, command="cat task_export.py")
    assert _source_proof(tmp_path, change, [binding], [cat]) is not None


def test_verifier_source_content_rejects_non_source_and_unattributed_reads(tmp_path):
    change, binding, code, patch = _source_probe_fixture(tmp_path)
    cases = [
        {"command": "cat tests/test_export.py"},
        {"command": "cat README.md"},
        {"command": "python -m unittest"},
        {"command": "git diff task_export.py"},
        {"command": "git status"},
        {"command": "Get-Content task_export.py"},
        {"command": "Get-Content -Raw 'task_export.py'; Write-Output 'ok'"},
        {"command": "git show bad:task_export.py; cat task_export.py"},
        {"command": "Get-Content -Raw 'missing.py'; Write-Output 'ok'"},
        {"output": code[:-12]},
        {"output": "No file contents returned"},
        {"thread": "OTHER-VERIFIER"},
        {"turn": "OTHER-TURN"},
        {"status": "failed"},
        {"exit_code": 1},
        {"cwd": tmp_path},
        {"ref": ""},
    ]
    for changes in cases:
        native = _source_command_event(binding, code, **changes)
        assert _source_proof(tmp_path, change, [binding], [native]) is None, changes

    patch.write_text("tampered patch\n", encoding="utf-8")
    assert _source_proof(
        tmp_path, change, [binding], [_source_command_event(binding, code)]
    ) is None


def test_verifier_source_content_rejects_wrong_candidate_or_tampered_tree(tmp_path):
    change_r1, bind_r1, code_r1, _ = _source_probe_fixture(tmp_path, revision=1)
    change_r2, bind_r2, code_r2, _ = _source_probe_fixture(tmp_path, revision=2)
    assert _source_proof(
        tmp_path, change_r2, [bind_r1],
        [_source_command_event(bind_r1, code_r1)]
    ) is None
    assert _source_proof(
        tmp_path, change_r2, [bind_r2],
        [_source_command_event(bind_r2, code_r1)]
    ) is None
    assert _source_proof(
        tmp_path, change_r2, [bind_r2],
        [_source_command_event(bind_r2, code_r2)]
    ) is not None

    (bind_r2.root / "task_export.py").write_text(
        code_r2 + "# uncommitted workspace mutation\n", encoding="utf-8"
    )
    assert _source_proof(
        tmp_path, change_r2, [bind_r2],
        [_source_command_event(bind_r2, code_r2)]
    ) is None

    # A path escaping the authorized workspace must be rejected on every
    # platform, including Windows without SeCreateSymbolicLinkPrivilege.
    import os
    outside = tmp_path / "outside.py"
    outside.write_text(code_r1, encoding="utf-8")
    escape = os.path.relpath(outside, bind_r1.root)
    assert _source_proof(
        tmp_path, change_r1, [bind_r1],
        [_source_command_event(
            bind_r1, code_r1, command=f"Get-Content -Raw '{escape}'"
        )]
    ) is None

    # On POSIX, exercise a real symlink escape. On Windows, use a directory
    # junction (mklink /J) where supported: creating file symlinks requires
    # a separate Windows privilege, but junctions generally do not.
    outside_dir = tmp_path / "outside-directory"
    outside_dir.mkdir()
    (outside_dir / "task_export.py").write_text(code_r1, encoding="utf-8")
    linked = bind_r1.root / "external"
    if os.name == "nt":
        import subprocess
        result = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(linked), str(outside_dir)],
            capture_output=True, text=True, check=False,
        )
        linked_available = result.returncode == 0
    else:
        linked.symlink_to(outside_dir, target_is_directory=True)
        linked_available = True

    if linked_available:
        from core_v1.input_observability import _inside
        assert not _inside(linked / "task_export.py", bind_r1.root)
        assert _source_proof(
            tmp_path, change_r1, [bind_r1],
            [_source_command_event(
                bind_r1, code_r1,
                command="Get-Content -Raw 'external/task_export.py'",
            )]
        ) is None
    # If junction creation is disabled by Windows policy, the independent
    # relative-path escape assertion above remains mandatory and executed.



def test_verifier_source_content_requires_changeset_source_path(tmp_path):
    change, binding, code, patch = _source_probe_fixture(tmp_path)
    from core_v1.models import ArtifactRecord
    from core_v1.storage import sha256_text

    for relative in (
        "README.md", "tests/test_export.py", "docs/design.md",
        "test_export.py", "task_test.py", "src/app.spec.js",
        "src/__tests__/app.js",
    ):
        text = (
            f"diff --git a/{relative} b/{relative}\n"
            f"--- a/{relative}\n+++ b/{relative}\n"
            "@@ -1 +1 @@\n-old\n+new\n"
        )
        patch.write_text(text, encoding="utf-8")
        altered = ArtifactRecord(
            change.artifact_id, change.artifact_type, change.revision,
            change.ref, sha256_text(text), "IM", "implementer",
        )
        assert _source_proof(
            tmp_path, altered, [binding],
            [_source_command_event(binding, code)]
        ) is None


def test_runner_source_assessment_is_supplementary_and_fail_closed(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import sys
    from core_v1.run import RunWorkspace
    from core_v1.storage import read_jsonl

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import run_core_v1_case as runner

    monkeypatch.setattr(runner, "ROOT", tmp_path)
    change, binding, code, _ = _source_probe_fixture(tmp_path)
    workspace = RunWorkspace(tmp_path, "RUN1")
    workspace.initialize({
        "run_id": "RUN1", "benchmark": "synthetic",
        "instance_id": "FEATURE",
        "repository": "synthetic://RUN1/target",
        "base_sha": "cafe" * 10,
    })
    change = workspace.artifacts.publish(
        artifact_id=change.artifact_id, artifact_type=change.artifact_type,
        ref=change.ref, digest=change.digest,
        logical_producer_agent_id="IM", logical_producer_role="implementer",
    )
    codebase = workspace.artifacts.latest("A:Codebase:RUN1")
    dispatch = SimpleNamespace(child_thread_id="VERIFIER", child_turn_id="TURN")
    native = _source_command_event(binding, code)
    runtime = SimpleNamespace(normalized_runtime_events=lambda: [native])

    runner._assess_verifier_source(
        workspace, runtime=runtime, dispatch=dispatch,
        change_set=change, codebase=codebase, agent_id="VR1",
    )
    events = read_jsonl(workspace.framework_events_path)
    assessment = events[-1]
    assert assessment["event"] == "VERIFIER_SOURCE_CONTENT_ASSESSED"
    assert assessment["status"] == "SATISFIED"
    assert assessment["source_path"] == "task_export.py"
    assert assessment["change_set"]["revision"] == 1
    assert assessment["evidence_ref"] == native["evidence_ref"]

    native["aggregated_output"] = "README is not source"
    runner._assess_verifier_source(
        workspace, runtime=runtime, dispatch=dispatch,
        change_set=change, codebase=codebase, agent_id="VR1",
    )
    events = read_jsonl(workspace.framework_events_path)
    assert events[-1]["event"] == "VERIFIER_SOURCE_CONTENT_ASSESSED"
    assert events[-1]["status"] == "NOT_OBSERVABLE"
    assert events[-1]["evidence_ref"] is None
    # An absence of source proof cannot rewrite legacy INPUT observations.
    assert not any(e["event"] == "ROLE_ARTIFACT_INPUT_OBSERVED" for e in events)
