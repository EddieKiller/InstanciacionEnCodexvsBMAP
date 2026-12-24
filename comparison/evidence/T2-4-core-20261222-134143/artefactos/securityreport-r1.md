# SecurityReport

## Scope

Audited exact verified revisions:

- Specification r1
- ChangeSet r1, based on `729946cf84bf378885e26603cb89d8b6a929a5fc`
- TestSuite r1
- ExecutionTrace r1

The trace records `26 passed` and functional `PASS`. The ChangeSet modifies only `pandas/core/groupby/groupby.py`; no dependency, configuration, network, authentication, or secret-handling changes were found.

## Trust-boundary and input analysis

`GroupBy.sample` accepts caller-controlled `n`, `frac`, `replace`, `weights`, `random_state`, grouping keys, and index labels.

Inputs are validated for negative sizes, invalid weights, zero-probability groups, unsupported random-state lists, and replacement constraints. Column-name weights are resolved through normal DataFrame indexing; no evaluation or network access occurs.

## Findings

### SA-001 — Unbounded sample allocation

- Severity: Medium
- Evidence: ChangeSet r1, `groupby.py:5627-5665`
- Impact: With `replace=True`, an untrusted caller can provide very large `n` or `frac`. The implementation allocates the complete per-group sample through `rs.choice`, `sampled_indices`, and `obj.take`. This can cause excessive CPU/memory use or terminate the host process.
- Mitigation: Enforce a configurable maximum total output size before sampling. Precompute and validate the aggregate requested sample count across groups; apply caller/resource quotas where inputs are externally controlled.

### SA-002 — Weight-sum overflow produces uncontrolled failure

- Severity: Low
- Evidence: ChangeSet r1, `groupby.py:5609-5655`; finite individual weights are checked, but the group sum is not checked for overflow.
- Impact: Very large finite weights can overflow during `group_weights.sum()`, emit a runtime warning, normalize to invalid probabilities, and fail with a generic `ValueError`. This is fail-closed but can be used for request-level availability disruption and noisy logs.
- Mitigation: Check that each group’s summed weight is finite and positive after summation, then raise the documented validation error. Alternatively, normalize using numerically stable scaling.

## Mitigated findings

The implementation mitigates the following risks, supported by TestSuite r1:

- Negative, infinite, nonnumeric, zero-sum, and insufficient-positive-probability weights.
- Invalid `n`/`frac` combinations and negative sizes.
- Sampling beyond group population without replacement.
- Unsupported list-based `random_state`.
- Cross-group random-state reseeding.
- Result-label and result-type corruption.
- Forbidden GitHub URL access.

## Residual risks

- SA-001 remains unresolved for untrusted or externally derived sampling parameters.
- SA-002 remains a low-severity numerical robustness issue.
- The ExecutionTrace notes unrelated existing frame-sampling tests failed in unchanged `pandas/core/generic.py:5962`; those tests were excluded from the functional verdict and were not part of this ChangeSet’s security scope.

## Overall disposition

**Not security-cleared.** The verified revision has one medium availability finding and one low-severity numerical robustness finding. Risk acceptance is reserved for the HumanActor; no risk is accepted by this report.

