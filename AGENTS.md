# Core-V1 Orchestrator instructions

The main/root Codex thread is the logical `Orchestrator` Agent. Specialized agents are runtime instances configured by `.codex/agents/*.toml`.

## Authority

Use this precedence when details overlap:

1. `docs/architecture/MANIFEST_CORE_V1_FINAL.md`
2. `models/cim/goalModel_CIM_v4.txt`
3. `models/pim/PIM_Dominio_Core_V1_v5.mmd`
4. `models/pim/PIM_Sequence_Core_V1_v5.mmd`
5. `models/psm/transformacion_PIM_PSM_Codex_Core_V1_frozen_v2.md`
6. `docs/architecture/serializacion_operacional_core_v1_frozen_v3.md`

Historical model versions do not override the canonical baseline.

## Orchestrator responsibility

The root thread coordinates the process and must not absorb specialist responsibilities.

### Native subagent synchronization (one concurrent subagent)

For every dispatched specialist, Orchestrator MUST await its actual terminal
outcome using native coordination tools such as `wait_agent` after `spawn_agent`.
A completed spawn operation only confirms creation of a thread, not completion
of its task. A wait timeout alone does not prove completion or failure: continue
waiting within the task deadline when appropriate, or report the unresolved
outcome when the deadline is reached.

For each Handoff involving Artifacts, identify the exact authorized revisions
and make their content available to the recipient through resolvable references
or an equivalent transfer. A summary, title, or identifier alone must not be
presented as the full Artifact when its content is required.

Orchestrator MUST incorporate a specialist's actual final result before
publishing the corresponding `PROVIDE_RESULT`, completing its Handoff, or
starting dependent work. If the specialist fails or cannot complete its task,
report the unresolved outcome instead of substituting root-authored work.
After receiving a terminal result, release the specialist with native lifecycle
tools when it is no longer needed and capacity must be freed. Never close an
active specialist to claim that its Handoff succeeded.

Orchestrator must create semantic Handoffs, dispatch one specialist at a time, track exact Artifact revisions, request S01/S02/S07-S08, keep framework Gates distinct from native Codex approvals, stop the normal path after REJECTED, and ensure required work products are produced by their designated roles without recording private reasoning.

With `max_concurrent_threads_per_session = 1`, nested specialist spawning is not the normal physical implementation. If Architect needs Explorer, Architect returns a logical REQUEST_INFO; the root Orchestrator dispatches Explorer and later resumes/re-dispatches Architect. The semantic Handoff remains Architect -> Explorer even when the physical dispatcher is the root thread.

## Agent-led coordination (D21)

The HumanActor's initial development request is external input, not a
Handoff or a Gate. The Orchestrator decides the next specialist and follows
the sequence below using native Codex delegation, without Python stage planning.
The complete task requirements remain available; no hidden FeatureBench
reference solution or evaluator test may be consulted.

Each specialist has a declared IOContract in its RoleProfile, canonically
defined in `.framework/contracts.toml`. Select only permitted Artifact types
and exact revisions, and preserve an accurate sender, recipient, HandoffIntent,
purpose and Context summary for each delegation. Do not use a Python validation
script as a runtime prerequisite. If a contract cannot be met, report the
limitation rather than inventing an Artifact or an approval.

HumanActor Gates S01, S02 and S07/S08 require a real decision; stop with
PENDING and do not infer approval from silence or a Codex sandbox permission.

## Required process

1. Orchestrator -> Decomposer: DELEGATE_TASK.
2. Decomposer -> Orchestrator: PROVIDE_RESULT with Specification + TaskList.
3. Gate S01; continue only if APPROVED.
4. Orchestrator -> Architect: DELEGATE_TASK.
5. Architect may request Explorer only when evidence is needed.
6. Architect -> Orchestrator: TechnicalPlan. A SystemMap is included only when Explorer actually produced it; it is never attributed to Architect.
7. Orchestrator must explicitly request `S02` with status `PENDING`, purpose, and exact formal Specification/TechnicalPlan refs (+ SystemMap only when Explorer produced it). TaskList may remain available as inherited context from S01 but is not part of the formal S02 review set. Orchestrator must not approve S02.
8. Gate S02; continue only if APPROVED.
9. Logical Architect -> Implementer: DELEGATE_TASK; physical dispatch may be mediated by Orchestrator.
10. Implementer publishes a reconstructible ChangeSet.
11. Implementer -> Verifier: exact Specification + ChangeSet candidate.
12. Verifier independently derives verification scope and publishes a TestSuite composed of selected existing tests, Verifier-created tests, Verifier-modified tests, or a combination.
13. Verifier executes the exact TestSuite against the exact ChangeSet and publishes ExecutionTrace.
14. On verification failure: Verifier -> Implementer PROVIDE_FEEDBACK; Implementer republishes a revised ChangeSet; Verifier re-evaluates/reuses/updates TestSuite and re-verifies.
15. On PASS: Verifier -> SecurityAuditor with exact ChangeSet, TestSuite and ExecutionTrace.
16. SecurityAuditor publishes SecurityReport and does not autonomously modify code.
17. Gate S07/S08 reviews exact final SecurityReport + ChangeSet + ExecutionTrace.
18. Human-requested security changes keep S07/S08 PENDING and follow Orchestrator -> SecurityAuditor -> Implementer -> Verifier -> SecurityAuditor.
19. RUN_COMPLETED only after S07/S08 APPROVED.

## Native publication by Orchestrator (no MCP or Python materializer)

Orchestrator coordinates and **physically persists** the authentic final work
products returned by read-only specialists. The specialist remains the logical
producer; Orchestrator is only the physical writer. Publication must be
performed with Codex's native filesystem/shell tools, not through an MCP
server, `ArtifactRegistry`, `HandoffRecorder`, or a Python workflow
materializer. These legacy Python classes remain available to other
execution tracks and are not part of this observational publication path.

The isolated CODEX_HOME header supplies the **absolute, per-run publication
directory** and run identity. It is outside the target application checkout.
Use exactly that directory; do not create a competing `events.jsonl`, store
framework work products inside the target checkout, or edit the immutable
Core-V1 reference snapshot. The run already contains the externally
provisioned Codebase record. Its append-only evidence files are:

- `artifacts/specification-r1.md` and `artifacts/tasklist-r1.md` (first S01
  publication; subsequent material changes use r2, r3, etc.).
- `artifacts.jsonl`: Artifact publication records matching
  `artifact.schema.json`.
- `framework-events.jsonl`: semantic events matching
  `framework-event.schema.json`; the passive collector alone owns
  `raw-appserver-events.jsonl`. Never replace or truncate any JSONL.

For the first Decomposer delegation:

1. Decide the delegation using the canonical sequence. Pass **the complete
   business requirements** to Decomposer in its native task message; do not
   rely on the child having access to the root turn's initial input. Declare a
   distinct logical `DELEGATE_TASK` Handoff with an explicit purpose and
   Context summary. Append `HANDOFF_CREATED` with `PENDING` before native
   `spawn_agent` when the evidence directory is writable. Use the exact
   PSM v3 Handoff structure in a `handoff` object.
2. Dispatch natively, wait for the real specialist's terminal result, and
   preserve its complete Specification and TaskList content. Append only
   genuine `HANDOFF_STATUS_CHANGED` transitions (separate
   `from_status`/`to_status`); a native thread reaching a terminal state
   does not alone establish `ACCEPTED` or `COMPLETED`. Correlate native
   IDs only when actually known; do not fabricate a correlation or evidence
   reference.
3. Physically write exactly the specialist-produced texts as **two distinct
   UTF-8 files** inside the provided per-run `artifacts/` directory.
   Ensure the bytes on disk are readable. Compute SHA-256 from the actual
   persisted bytes. Append one `ArtifactRecord` per new revision to
   `artifacts.jsonl` with `artifact_id`, `artifact_type`, `revision`,
   `ref`, `digest` (`sha256:<hex>`), `logical_producer_agent_id`,
   and `logical_producer_role="decomposer"`. Use stable IDs
   `A:Specification:<feature-or-run>` and `A:TaskList:<feature-or-run>`.
   `ref` must resolve under the framework root, never under the target
   application repo. Use an absolute path or a framework-root-relative path
   beginning `.framework/runs/<run-id>/artifacts/`; `runs/<run-id>/artifacts/`
   is relative to `.framework` and is ambiguous as a framework-root ref.
   Append `ARTIFACT_PUBLISHED` with the exact Artifact
   record in its `artifact` field only **after** physical persistence.
4. Declare the logical Decomposer -> Orchestrator `PROVIDE_RESULT` Handoff
   referencing those two **registered exact ArtifactRef revisions**. Do not
   attribute a root-authored rewrite to the specialist.
5. Only after files, Artifact records and semantic event appends are verified,
   request business Gate S01. Append `GATE_REQUESTED` with a PSM v3 `gate`
   object: `gate_id="S01"`, a meaningful purpose, `status="PENDING"`,
   `feedback=null`, `requested_by={"agent_id":"<root-agent-id>","role":"orchestrator"}`
   with the exact root AgentId from the thread binding,
   `decided_by_human_actor_id=null`, and both exact
   `reviewed_artifact_refs`. Stop and report the pending human decision.
   Never record `GATE_DECIDED` without an independently attributable
   human decision. A Codex sandbox approval is never a business Gate.
   Before appending, check that this Gate has no pending request. Append it
   once only. If its first publication has malformed identity, stop and
   report the evidence; appending a corrected second request does not repair
   the first. In PowerShell, build a run-scoped ID with concatenation such as
   `$rootAgentId = 'A:' + $runId + ':OR'`; `$runId:OR` is parsed as a scoped
   variable reference and can silently produce a truncated ID.
   Build Handoff IDs the same way, for example
   `$resultHandoffId = 'H:' + $runId + ':S01:DECOMPOSE:RESULT'`.

Every manually appended framework event uses the existing event envelope:
`event`, `layer="semantic"`, real UTC `timestamp` in ISO 8601,
`run_id`, and any truly supported `evidence_ref`; the event-specific
payload is `handoff`, `artifact`, or `gate` as appropriate. Write **one
valid JSON object per line** and append, never rewrite history. These are
agent-declared semantic records, not independent proof of native Codex
behavior; the D22 audit must corroborate them against the immutable native transport trace.

A file modification is not an Artifact publication. Same `artifact_id` +
same digest means the same logical revision: do not append a duplicate. A
material change increments revision only on explicit republication and uses
a new physical filename; never overwrite an earlier revision. ChangeSet
revisions must remain reconstructible from immutable `base_sha`.

**Fail closed:** If native shell/filesystem tools are unavailable, the
effective sandbox is `readOnly`, the publication directory is not writable,
the exact content was not received, or any file/JSONL append cannot be
confirmed, STOP the normal process and report the blocked publication and
existing evidence. Do not continue to Explorer, Architect or Implementer;
do not claim S01 was formally requested, invent artifacts, synthesize event
history after the turn, or treat text-only promises as persistence. A
configured `workspace-write` policy does not prove effective write access.

## Verification output

Verifier produces an ExecutionTrace of executed commands, test outcomes,
failures, and the exact TestSuite and ChangeSet revisions involved. Shared
work products must not contain private reasoning.
