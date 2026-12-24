# Specification

## Outcome

Implement `GroupBy.sample` in `/testbed/pandas/core/groupby/groupby.py` with the exact callable interface expected by pytest.

## Scope

The implementation shall:

- Sample rows independently within every group.
- Preserve original row index labels.
- Concatenate results in group iteration order.
- Preserve the input result type, including `Series` versus `DataFrame`.
- Return an empty selected object immediately when the grouped object has no selectable rows, before validating `n`, `frac`, `replace`, `weights`, or `random_state`.
- Support:
  - `n`, defaulting to `1`;
  - `frac`;
  - mutual exclusion of `n` and `frac`;
  - nonnegative `n` and `frac`;
  - replacement rules, including `frac > 1` requiring replacement;
  - aligned list-like and `Series` weights;
  - `NaN` weights treated as zero;
  - validation of invalid weights;
  - accepted random-state types;
  - one random state advanced across all independent group samples.

## Functional requirements

1. Each group is sampled independently.
2. The final output follows group iteration order, with rows within each group governed by the sampling operation.
3. Original index labels are retained, including duplicate labels where applicable.
4. The output remains a `Series` for `SeriesGroupBy` and a `DataFrame` for `DataFrameGroupBy`.
5. Empty input returns the appropriate empty selected object before any argument validation.
6. If neither `n` nor `frac` is supplied, the requested sample size defaults to one row per group.
7. Supplying both `n` and `frac` raises the expected argument error.
8. Negative `n` and negative `frac` are rejected.
9. `frac > 1` is rejected unless replacement is enabled.
10. Sampling without replacement cannot select more rows than are available in a group.
11. `n` and `frac` determine each group’s sample size according to their respective semantics.
12. Weights may be supplied as aligned list-like data or a `Series`.
13. `NaN` weights are interpreted as zero.
14. Invalid weights are rejected, including:
    - infinities;
    - negative values;
    - groups whose effective weight sum is zero;
    - no-replacement requests where the requested sample exceeds the valid positive-probability population.
15. Accepted `random_state` values are:
    - integer seeds;
    - `ndarray`;
    - `BitGenerator`;
    - `RandomState`;
    - `Generator`;
    - `None`.
16. A list supplied as `random_state` is rejected.
17. One random-state sequence is shared and advanced across independent group samples; a separate reset or reseeding per group is not allowed.
18. All implementation changes remain under `/testbed`.
19. The implementation must not access the forbidden pandas GitHub URL.

## Assumptions and boundaries

- Existing pandas conventions and the repository’s established exception types/messages define exact error behavior where the request does not prescribe wording.
- “Aligned” weights means weights correspond to the rows being sampled according to the existing callable’s supported alignment rules.
- Existing `GroupBy` behavior for excluded groups, grouping metadata, and result construction remains unchanged unless required to satisfy the requirements above.
- No new public API beyond `GroupBy.sample` is in scope.
- No architectural redesign, unrelated refactoring, or changes outside the requested sampling behavior are in scope.

## Acceptance criteria

- `GroupBy.sample()` samples one row per group by default.
- Independent sampling occurs for every group, and output order matches group iteration order.
- Original index labels and `Series`/`DataFrame` result types are preserved.
- Empty grouped input returns immediately without validating otherwise-invalid sampling arguments.
- `n`/`frac` exclusivity, nonnegative validation, sizing, and replacement rules behave as specified.
- Valid aligned weights work, with `NaN` treated as zero.
- Invalid weights and zero-effective-weight groups are rejected.
- No-replacement probability/population constraints are enforced.
- All listed random-state types are accepted; lists are rejected.
- A supplied random state advances continuously across groups.
- Tests can invoke the exact expected callable interface without requiring changes outside `/testbed`.
- No forbidden GitHub URL is accessed.

