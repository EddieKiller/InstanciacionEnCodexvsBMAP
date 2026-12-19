---
name: security-review
description: Use after functional verification to assess the exact candidate for security risks and produce a SecurityReport.
---

# Security review

1. Confirm that the candidate revision has functional PASS evidence.
2. Review the ChangeSet in the context of the Specification, Codebase, TestSuite, and ExecutionTrace.
3. Inspect affected trust boundaries, untrusted inputs, authorization/authentication, secrets, dependency/configuration changes, exposure, unsafe defaults, and misuse-prone behavior as applicable.
4. For each finding record evidence, severity, impact, and a concrete mitigation.
5. Separate mitigated findings from residual risks.
6. Produce SecurityReport only; never edit production code or accept risk on behalf of the HumanActor.
