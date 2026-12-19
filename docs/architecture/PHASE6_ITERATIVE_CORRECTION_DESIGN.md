# Core V1 — Iterative correction, bounded verification and security eligibility

Status: implementation design for the post-6.7 improvement of the synthetic PSM. Native runs remain blocked until a new baseline, Windows preflight and explicit authorization.

## Scope and traceability
The prior run `SMOKE-CORE-V1-SECURITY-20261114-01` at SHA `4f8066639e36d0cfdfca92ac756f4996a1dec2b1` ended with Verifier r1=FAIL, Verifier r2=FAIL and preserved ZIPs. Those outcomes remain immutable and are NOT retroactively reclassified. New results belong to a new run ID and a new Git SHA. Repeated use of the same synthetic task is development validation, not an independent experimental sample.

## Model
A single generalized correction implementation handles the next revision `n` from a verified failed revision `n-1`. Set `MAX_VERIFICATIONS = 3` before execution (r1, r2, r3). `n` is permitted only for 2 or 3. The orchestrator performs no recovery beyond r3 in this protocol; any change of budget is a new frozen baseline.

For each iteration:
1. Verify the predecessor event `VERIFICATION_RECORDED` is a **native command-corroborated FAIL**, its `candidate` points exactly to the latest ChangeSet, TestSuite and ExecutionTrace revisions, and its `base_sha` agrees with the RunManifest.
2. Observe the native Verifier feedback; publish `CHI09 PROVIDE_FEEDBACK`, referencing the preceding ExecutionTrace revision.
3. Authorize exactly one Implementer to modify production in the isolated target workspace; do not allow test writes or commits. Publish a materially different cumulative patch from the same immutable base, and independently check reconstructibility.
4. Publish `CHI10 PROVIDE_RESULT` referencing Specification and the new ChangeSet revision.
5. Materialize a distinct verifier workspace for revision `n`, copying the prior verifier-owned tests, with the same Windows inherited-ACL directory rules.
6. Observe native test commands in the actual Verifier turn; require the agent's `verification_status` to match the recorded command exit status; preserve TestSuite revision if unchanged, else explicitly publish a new revision.
7. Publish ExecutionTrace revision `n` and the exact `VERIFICATION_RECORDED.candidate` triplet. Do not assume completion from merely publishing a ChangeSet.
8. Emit a separately evaluated process verdict and functional verdict; if FAIL at r3, `budget_exhausted=true`, and SecurityAuditor stays blocked.

## Semantics
- `PROCESS_CONFORMANT`: observed handoffs, artifacts, native test results, allowed writes, reconstruction and normative conformance are consistent.
- `FUNCTIONAL_CLOSED`: the latest `VERIFICATION_RECORDED` has `status=PASS`, `expected_status_from_command=PASS`, a matching immutable triplet, and reconstructed latest ChangeSet.
- `SECURITY_ELIGIBLE`: functional closed, no critical violations, unique latest candidate identity; SecurityAuditor may run **only after independent approval**.
- `BUDGET_EXHAUSTED`: r3 FAIL with no fourth verification permitted. A valid open loop may have `PROCESS_CONFORMANT=true` but `FUNCTIONAL_CLOSED=false`.

## Security checkpoint
The Security checkpoint now evaluates the exact latest PASS event and verifies the latest published ChangeSet and ExecutionTrace revisions agree with that candidate revision (r2 or r3). TestSuite may be reused and thus have another revision, but its exact `artifact_id/revision` must match the PASS verification. `CA15` and cumulative patch digest are checked for the selected ChangeSet. Security prompt and SecurityReport always cite that exact verified revision; never infer or repair missing inputs.

## Methodological safeguards
- Do not encode the known `PermissionError` or directory-specific fix into correction prompts. Give only the real Specification and the latest ExecutionTrace.
- No changes to CIM/PIM v5, obligations v8, IOContracts or AccessPolicies.
- Do not mutate historical runs, retroactively turn FAIL into PASS, change Git HEAD during execution or claim that CI simulated tests establish native behavior.
- Each stage uses the explicit isolated launcher with `--preflight` and `--execute` gates; distinct checkpoints must be archived independently by Codex VS Code.
- Keep fixed the budget, agent model, Python environment evidence, sandbox and task statement for a new run.


## Operational stages (one authorized action at a time)

The launcher is `scripts/run_core_v1_synthetic_stage.py`. It accepts
`--stage candidate`, `--stage correction`, `--stage correction-r3`,
and `--stage security`. Every stage has a read-only `--preflight`
and an independent `--execute` action. The historical
`smoke_core_v1_correction_loop.py` is retained for prior-run traceability
and test helpers; new executions use
`smoke_core_v1_iterative_correction.py`.

- Stage candidate: initial native implementation and Verifier r1 (expected FAIL).
- Stage correction: one generalized revision-2 iteration. If it returns a
  conformant FAIL, do **not** confuse `CORRECTION_PROCESS=PASS` with
  `FUNCTIONAL_CLOSED=PASS`; preserve the r2 checkpoint.
- Stage correction-r3: available only if r2 was a command-corroborated
  FAIL with a matched immutable triplet and completed previous feedback.
  The same implementation routine runs for r3; on r3 FAIL it reports
  `BUDGET_EXHAUSTED=true` and must not be retried in the same run.
- Stage security: available only after a final native command-corroborated
  r2 or r3 PASS, independent evidence review, and separate user approval.
  The latest ChangeSet revision and ExecutionTrace revision must agree,
  and the exact persisted TestSuite revision must match the verification.

Every run manifest records `max_verifications=3`; the preflight rejects
a changed budget or a changed instrumentation SHA.

## Native Windows preflight example (no agents launched)

From a clean checkout on `build/core-v1-runtime`, use **the exact
SHA approved by the independent reviewer**, not an automatically chosen
new HEAD, with a new unused identifier:

```powershell
$expectedSha = "<FROZEN_SHA_FROM_REVIEW>"
$runId = "SMOKE-CORE-V1-SECURITY-20261114-02"
if ((git rev-parse HEAD).Trim() -ne $expectedSha) { throw "Wrong SHA" }
if (@(git status --porcelain).Count -ne 0) { throw "Dirty tree" }
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe scripts\run_core_v1_synthetic_stage.py `
  --run-id $runId --expected-sha $expectedSha `
  --stage candidate --preflight
```

No stage is authorized for execution by this documentation. Use a new,
never reused run ID and preserve ZIPs for candidate, r2 and r3 (if used).
The previously failed `SMOKE-CORE-V1-SECURITY-20261114-01` and original
phase-5 evidence must never be overwritten, mutated or mislabeled.
