## (2) TaskList

### T-01 — Establish the bounded `GroupBy.sample` contract

Implement the specified public interface and ensure the operation returns the same Series/DataFrame type as the grouped selected object.

Traceability: SF-01, SF-09, AC-08.

### T-02 — Add empty-object short-circuit

Detect an empty grouped selected object and return its corresponding empty object before validating `n`, `frac`, `weights`, or `random_state`.

Traceability: SF-02, AC-09.

### T-03 — Determine per-group sample sizes

Implement the specified rules:

- Default to one row per group when both `n` and `frac` are omitted.
- Reject simultaneous `n` and `frac`.
- Validate non-negative integer `n`.
- Validate non-negative `frac`.
- Compute each group’s size as `round(frac * group_size)`.
- Require replacement when `frac > 1`.

Traceability: SF-04–SF-06, AC-01–AC-05.

### T-04 — Validate and prepare weights

Support list-like and aligned-Series weights, enforcing:

- Same length as the selected object.
- No infinities.
- No negatives.
- NaNs converted to zero.
- Positive total weight in every sampled group.
- Independent normalization per group.

Traceability: SF-07, AC-10–AC-12.

### T-05 — Enforce weighted sampling feasibility

For sampling without replacement, reject each group where:

```text
sample_size * max(normalized group weights) > 1
```

Traceability: SF-07, AC-12.

### T-06 — Validate and propagate random state

Accept the specified random-state types, reject Python lists, and ensure one random state progresses across all group samples without reset or reseeding between groups.

Traceability: SF-08, AC-13–AC-14.

### T-07 — Sample groups and assemble the result

Sample each group independently, select only rows belonging to that group, concatenate results in group iteration order, and preserve original index labels and Series/DataFrame type.

Traceability: SF-03, SF-09, AC-06–AC-08.

### T-08 — Verify the complete acceptance surface

Create or run verification covering:

- Default one-per-group behavior.
- `n` and `frac` validation and sizing.
- Empty-object early return with invalid arguments.
- Independent group sampling and output ordering.
- Index-label preservation and result type.
- Weight validation, NaN handling, per-group normalization, zero totals, and feasibility.
- Accepted and rejected random-state types.
- Single random-state progression across groups.
- No unrelated behavior changes.

Traceability: AC-01–AC-15.
