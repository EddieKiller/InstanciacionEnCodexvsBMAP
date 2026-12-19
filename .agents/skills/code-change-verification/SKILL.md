---
name: code-change-verification
description: Use when independently deriving and executing verification for a published ChangeSet candidate and producing TestSuite/ExecutionTrace evidence.
---

# Code change verification

1. Confirm the exact Specification and ChangeSet revision under verification.
2. Inspect the candidate and derive verification objectives from the Specification and affected behavior.
3. Build the TestSuite by selecting relevant existing tests, creating new verification tests, modifying prior verifier-owned tests, or combining these strategies.
4. Treat Codebase and ChangeSet as read-only while acting as Verifier.
5. Publish the exact TestSuite revision used for the candidate.
6. Execute that TestSuite against the exact candidate revision.
7. Capture commands, exit status, salient output, failures, and evidence refs in ExecutionTrace.
8. If verification fails, return actionable feedback tied to Specification, ChangeSet and ExecutionTrace.
9. If verification passes, report PASS and preserve exact references to ChangeSet, TestSuite and ExecutionTrace.
10. Never equate an unexecuted test with successful verification.
