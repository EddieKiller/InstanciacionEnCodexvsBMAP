## (1) Specification

### Objective

Implement `GroupBy.sample` in `/testbed/pandas/core/groupby/groupby.py` so that each group is sampled independently while preserving selected rows, original index labels, group iteration order, and the input’s Series/DataFrame type.

### Scope

In scope:

- `GroupBy.sample(n=None, frac=None, replace=False, weights=None, random_state=None)`.
- Independent per-group sampling.
- Empty grouped-selected-object behavior.
- Validation and semantics for `n`, `frac`, `replace`, `weights`, and `random_state`.
- Result ordering, index preservation, and return type.
- A single random-state progression across the full operation.

Out of scope:

- Changes to unrelated grouping behavior.
- Changes to public APIs other than `GroupBy.sample`.
- Selection of implementation architecture.
- Changes to framework files.

### Functional requirements

#### SF-01 — Interface and result type

`GroupBy.sample` must expose:

```text
sample(n=None, frac=None, replace=False, weights=None, random_state=None)
```

It must return a Series when the grouped selected object is a Series and a DataFrame when it is a DataFrame.

#### SF-02 — Empty selected object

If the grouped selected object is empty, return the corresponding empty object immediately.

This early return must occur before validation of `n`, `frac`, `weights`, or `random_state`. Consequently, invalid values for those arguments must not be rejected when the selected object is empty.

#### SF-03 — Independent group sampling

Every group must be sampled independently.

The selected rows for each group must be drawn from that group only, using that group’s applicable sample size and normalized weights.

#### SF-04 — Default sample size

When both `n` and `frac` are omitted, select one row per group.

#### SF-05 — `n` validation and semantics

- Supplying both `n` and `frac` is invalid.
- `n` must be a non-negative integer.
- When `n` is supplied, every group’s sample size is `n`.
- Replacement rules and group-size feasibility must be enforced according to the sampling operation.

#### SF-06 — `frac` validation and semantics

- `frac` must be non-negative.
- Each group’s sample size is `round(frac * group_size)`.
- A `frac` greater than `1` requires `replace=True`.

#### SF-07 — Weights

`weights` may be list-like or a Series aligned to the selected object’s index.

Weights must:

- Have the same length as the selected object.
- Contain no infinities.
- Contain no negative values.
- Treat NaNs as zero.
- Be normalized independently within each group.
- Have a positive total for every group being sampled.

When sampling without replacement, reject a group if:

```text
sample_size * max(normalized group weights) > 1
```

#### SF-08 — Random state

`random_state` accepts:

- An integer.
- An ndarray.
- A BitGenerator.
- A RandomState.
- A Generator.
- `None`.

A Python list is not accepted.

One random state must advance across the complete operation; group sampling must not reset or independently reseed the state for each group.

#### SF-09 — Result rows, labels, and order

The result must:

- Contain exactly the selected rows.
- Preserve the original index labels of selected rows.
- Follow group iteration order.
- Preserve the Series/DataFrame type of the grouped selected object.

### Assumptions and bounded interpretation

- Existing `GroupBy` grouping and group iteration semantics define group membership and group iteration order.
- “Same length” for weights refers to the selected object before per-group partitioning.
- “Aligned” Series weights are aligned to the selected object’s index according to the existing API’s established alignment rules; no new alignment policy is introduced.
- The specified `round(frac * group_size)` behavior is preserved exactly; this specification does not choose an implementation mechanism.
- Existing project conventions define the precise exception classes/messages where the business requirements specify that an argument is invalid but do not prescribe wording.
- No behavior beyond the listed interface and constraints is required.

### Acceptance criteria

- AC-01: Calling `sample()` with neither `n` nor `frac` selects exactly one row from every group.
- AC-02: Both `n` and `frac` supplied is rejected for a non-empty selected object.
- AC-03: Negative `n` is rejected; non-negative integer `n` is accepted.
- AC-04: Negative `frac` is rejected.
- AC-05: `frac > 1` without replacement is rejected; `frac > 1` with replacement is permitted subject to other sampling constraints.
- AC-06: Each group is sampled independently, with the requested group-specific sample size.
- AC-07: The result contains selected rows with their original index labels and is ordered by group iteration order.
- AC-08: Series input produces a Series result; DataFrame input produces a DataFrame result.
- AC-09: For an empty selected object, invalid `n`, `frac`, `weights`, and `random_state` values do not raise and the appropriate empty object is returned immediately.
- AC-10: Valid list-like or aligned-Series weights are accepted, NaNs act as zero, and normalization occurs independently per group.
- AC-11: Infinite, negative, wrong-length, or zero-total group weights are rejected when the selected object is non-empty.
- AC-12: Without replacement, a group violating `sample_size * max(normalized group weights) <= 1` is rejected.
- AC-13: Integer, ndarray, BitGenerator, RandomState, Generator, and `None` random states are accepted; Python lists are rejected.
- AC-14: A supplied random state advances across all groups as one operation, without per-group reset or reseeding.
- AC-15: No behavior outside this specification is changed.

### Traceability

| Requirement | Covered by |
|---|---|
| Implement `GroupBy.sample` with stated interface | SF-01, AC-01–AC-15 |
| Independent sampling per group | SF-03, AC-06 |
| Original index labels | SF-09, AC-07 |
| Group iteration order | SF-09, AC-07 |
| Empty-object early return before validation | SF-02, AC-09 |
| `n`/`frac` interface and validation | SF-05–SF-06, AC-01–AC-05 |
| Weight forms, alignment, normalization, and constraints | SF-07, AC-10–AC-12 |
| Random-state accepted types and progression | SF-08, AC-13–AC-14 |
| Series/DataFrame return type | SF-01, SF-09, AC-08 |
| Exact scope and no architecture choice | Scope, assumptions, AC-15 |
