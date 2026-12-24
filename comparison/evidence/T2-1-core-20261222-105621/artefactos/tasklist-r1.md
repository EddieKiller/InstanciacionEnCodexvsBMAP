## TASKLIST

### TL-01 — Establish the public method contract

Implement the requested `GroupBy.sample` signature and keep the behavior scoped to SeriesGroupBy and DataFrameGroupBy sampling.

Traceability: FR-01–FR-02.

### TL-02 — Implement result construction semantics

Ensure sampling is performed independently for each group and that the combined result:

- preserves original index labels;
- retains Series or DataFrame type;
- follows GroupBy iteration order.

Traceability: FR-02–FR-05.

### TL-03 — Handle empty grouped objects first

Add the early-return behavior for an empty grouped selected object. The return must occur before validation of `n`, `frac`, `weights`, or `random_state`.

Traceability: FR-06.

### TL-04 — Handle sample-size arguments

Implement and verify:

- mutual exclusion of `n` and `frac`;
- default one-row-per-group behavior;
- non-negative integer validation for `n`;
- non-negative validation for `frac`;
- `round(frac * group_size)` count calculation;
- replacement requirement when `frac > 1`.

Traceability: FR-07–FR-13.

### TL-05 — Handle weights

Implement and verify:

- list-like and Series inputs;
- required length;
- Series index alignment;
- rejection of infinities and negatives;
- NaN-as-zero behavior;
- independent per-group normalization;
- positive weight sum per group;
- without-replacement rejection when `sample_size * max(normalized_weights) > 1`.

Traceability: FR-14–FR-20.

### TL-06 — Handle replacement and random state

Implement and verify:

- default sampling without replacement;
- explicit replacement behavior;
- all accepted random-state forms;
- rejection of Python lists as `random_state`;
- one random-state progression across the complete multi-group operation.

Traceability: FR-21–FR-24.

### TL-07 — Preserve required error behavior

Ensure relevant invalid inputs raise `ValueError`, while respecting the empty-object early-return rule and avoiding validation that contradicts the specified behavior.

Traceability: FR-25; Acceptance criteria.

### TL-08 — Verify the complete acceptance matrix

Create or update focused tests covering:

- Series and DataFrame results;
- independent per-group sampling;
- labels and group order;
- default, `n`, and `frac` counts;
- replacement rules;
- all weight validation and normalization cases;
- random-state inputs and cross-group state advancement;
- empty-object early return before all listed validations;
- relevant `ValueError` cases.

Traceability: All acceptance criteria.
