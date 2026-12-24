## SPECIFICATION

### Objective

Implement `GroupBy.sample` in `/testbed/pandas/core/groupby/groupby.py` with the exact requested interface and behavior for independently sampling rows from each group.

### Scope

In scope:

- `GroupBy.sample(n=None, frac=None, replace=False, weights=None, random_state=None)`.
- Support for both SeriesGroupBy and DataFrameGroupBy, returning the same object type.
- Per-group sampling, original index-label preservation, and group iteration order.
- Parameter validation and the specified empty-object behavior.
- Supported weight formats and validation.
- Supported random-state formats and operation-wide state advancement.

Out of scope:

- Changes outside the requested `GroupBy.sample` behavior.
- API redesign, architecture selection, unrelated pandas functionality, or hidden-test assumptions.
- Changes to framework files.

### Functional requirements

1. The method signature must be exactly:

   `GroupBy.sample(n=None, frac=None, replace=False, weights=None, random_state=None)`

2. Each group must be sampled independently.

3. The result must contain the selected rows and retain their original index labels.

4. Result rows must follow group iteration order.

5. The returned object must have the same type as the grouped object: Series or DataFrame.

6. If the grouped selected object is empty, return the corresponding empty object immediately, before validating `n`, `frac`, `weights`, or `random_state`.

7. `n` and `frac` are mutually exclusive.

8. If both `n` and `frac` are omitted, select one row per group.

9. `n` must be a non-negative integer.

10. `frac` must be non-negative.

11. A `frac` greater than `1` requires sampling with replacement.

12. For fractional sampling, each group’s selected count is:

    `round(frac * group_size)`

13. `weights` may be list-like or a Series.

14. `weights` must have the same length as the selected object.

15. When `weights` is a Series, it must be aligned to the selected object’s index.

16. Infinite and negative weights must be rejected.

17. NaN weights must be treated as zero.

18. Weights must be normalized independently within each group.

19. Each group must have a strictly positive weight sum.

20. When sampling without replacement, reject any group for which:

    `sample_size * max(normalized_group_weights) > 1`

21. `random_state` must accept:

    - an integer;
    - a NumPy `ndarray`;
    - a `BitGenerator`;
    - a `RandomState`;
    - a `Generator`;
    - `None`.

22. A Python list is not an accepted `random_state`.

23. One random state must advance across the whole operation rather than being reset for each group.

24. Sampling without replacement is the default; replacement is allowed when requested and required by the fractional rules.

25. Relevant invalid-input cases must raise `ValueError` as required by the behavior above.

### Assumptions and boundaries

- “Group iteration order” means the order produced by the existing GroupBy iteration semantics.
- “Selected object” means the Series or DataFrame underlying the GroupBy operation.
- Existing pandas conventions determine the precise accepted integer and list-like distinctions where the requirements do not specify a message or subclass detail.
- No implementation architecture is prescribed by this Specification.

### Acceptance criteria

- The exact public signature is present.
- Non-empty Series and DataFrame groupings independently select the requested number or fraction from every group.
- Default arguments select one row per group.
- Results preserve original labels, result type, and group iteration order.
- `n`/`frac` exclusivity, non-negative constraints, replacement requirements, and fractional rounding behave as specified.
- Valid list-like and aligned-Series weights work; invalid length, alignment, infinite, negative, zero-sum, and excessive-probability cases raise `ValueError`.
- NaN weights behave as zero.
- Per-group weight normalization is applied.
- All accepted random-state forms work, Python lists are rejected, and a single state advances across all groups.
- An empty grouped selected object returns immediately even when otherwise-invalid `n`, `frac`, `weights`, or `random_state` values are supplied.
- No unrelated behavior or files are changed.

### Traceability

- FR-01–FR-02 → TL-01
- FR-03–FR-05 → TL-02
- FR-06 → TL-03
- FR-07–FR-13 → TL-04
- FR-14–FR-20 → TL-05
- FR-21–FR-24 → TL-06
- FR-25 → TL-07
- Acceptance criteria → TL-08
