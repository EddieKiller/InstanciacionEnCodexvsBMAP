# TechnicalPlan

## Inputs and evidence

- Approved Specification: `A:Specification:T2-1-core-20261222-105621` revision `r1`, [specification-r1.md](/pilot/.framework/runs/T2-1-core-20261222-105621/artifacts/specification-r1.md)
- Approved TaskList: `A:TaskList:T2-1-core-20261222-105621` revision `r1`, [tasklist-r1.md](/pilot/.framework/runs/T2-1-core-20261222-105621/artifacts/tasklist-r1.md)
- Explorer SystemMap evidence: supplied in the request, covering `pandas/core/sample.py`, `pandas/core/common.py`, `pandas/core/generic.py`, `pandas/core/groupby/groupby.py`, `pandas/core/groupby/ops.py`, and relevant tests. No independent SystemMap artifact revision or reference was supplied.

## Objective

Implement `GroupBy.sample(n=None, frac=None, replace=False, weights=None, random_state=None)` for `SeriesGroupBy` and `DataFrameGroupBy`, while restoring only the missing sampling helpers required by both the new GroupBy path and the existing `NDFrame.sample` path.

## Planned file scope

Required production files:

- `pandas/core/groupby/groupby.py`: Add the public `GroupBy.sample` implementation.
- `pandas/core/sample.py`: Restore `process_sampling_size`, `preprocess_weights`, and `sample`.
- `pandas/core/common.py`: Restore the runtime `random_state` implementation represented by the existing overloads.

Required test files:

- Existing `pandas/tests/frame/methods/test_sample.py`: Verify that restoring the helpers preserves the existing NDFrame sampling contract.
- A focused GroupBy sampling test module in the repository’s existing GroupBy test location: Add SeriesGroupBy and DataFrameGroupBy coverage for the approved acceptance matrix.

No framework files, unrelated pandas modules, or API surfaces are in scope.

## Required helper-restoration boundary

The helper restoration is explicitly bounded to the runtime symbols absent from the supplied SystemMap:

- `common.random_state`
- `sample.process_sampling_size`
- `sample.preprocess_weights`
- `sample.sample`

These helpers are necessary because `NDFrame.sample` already calls them through the existing flow:

`NDFrame.sample → common.random_state → sample.process_sampling_size → sample.preprocess_weights → sample.sample → NDFrame.take`

They are also the safest shared primitives for GroupBy sampling, ensuring consistent validation, weight handling, and random-state behavior. This does not expand the feature into a general sampling refactor: helper behavior must remain limited to the contracts exercised by existing `NDFrame.sample` and the approved `GroupBy.sample` requirements.

## Interfaces and behavior

### `GroupBy.sample`

Implement the exact public signature:

```python
sample(self, n=None, frac=None, replace=False, weights=None, random_state=None)
```

The method must:

- operate on `self._selected_obj`;
- support both SeriesGroupBy and DataFrameGroupBy;
- return the corresponding Series or DataFrame type;
- preserve original index labels;
- concatenate results in existing GroupBy iteration order;
- use positional row locations so duplicate index labels remain unambiguous.

### Empty-object handling

Check whether the grouped selected object is empty before validating `n`, `frac`, `weights`, or `random_state`. Return an empty object of the corresponding type immediately.

### Sample-size processing

Use one shared size-validation path for GroupBy and NDFrame sampling:

- reject simultaneous `n` and `frac`;
- default to one row per group when both are omitted;
- require non-negative integer `n`;
- require non-negative `frac`;
- compute fractional group sizes as `round(frac * group_size)`;
- require replacement when `frac > 1`.

The implementation must account for zero-sized groups without attempting invalid sampling.

### Weight processing

`preprocess_weights` must support the approved list-like and Series forms, including:

- length equal to the selected object;
- Series alignment to the selected object’s index;
- rejection of negative and infinite values;
- conversion of NaN values to zero.

GroupBy must derive each group’s positional weight slice from the full selected-object weights, then normalize and validate independently per group:

- every group must have a strictly positive weight sum;
- without replacement, reject a group where `sample_size * max(normalized_weights) > 1`;
- preserve the specified `ValueError` behavior.

### Random-state processing

`common.random_state` must accept integer seeds, `numpy.ndarray` state, `numpy.random.BitGenerator`, `RandomState`, `Generator`, and `None`. Python lists must be rejected.

The method must normalize the state once before group iteration and pass the same state object to each group’s sampling call. It must not recreate or reseed state per group.

## Data and control flow

1. `GroupBy.sample` obtains `self._selected_obj`.
2. If it is empty, return immediately.
3. Resolve and validate the shared random state once.
4. Resolve the full-object weights once, retaining positional alignment.
5. Iterate using the existing GroupBy grouper iterator and its positional group indices.
6. For each group, obtain positional indices from `self._grouper.indices`, compute the group sample size, select and validate that group’s positional weights, call the shared sampling primitive with the already-advanced state, and retain selected positional locations.
7. Build the result from positional locations against `self._selected_obj`, preserving labels and object type.
8. Return rows in group iteration order, including within-group order produced by the sampling primitive.

The implementation must not reconstruct groups by label-based lookup because duplicate labels require positional selection.

## Ordered implementation steps

1. Confirm existing GroupBy inheritance and public-method placement around `groupby.py:975`, using existing grouping infrastructure.
2. Restore `common.random_state` according to its overload contract and accepted/rejected input types.
3. Restore the three missing sampling helpers in `pandas/core/sample.py`, compatible with current `NDFrame.sample` callers.
4. Add `GroupBy.sample` using `_selected_obj`, `_grouper.indices`, and existing group iteration semantics.
5. Implement per-group size, weight, and replacement handling while preserving one-operation random-state advancement.
6. Construct the final Series/DataFrame through positional selection and existing pandas concatenation/index behavior.
7. Add focused regression tests for helper and GroupBy behavior.
8. Run existing frame sampling tests plus the new GroupBy sampling suite against the acceptance criteria.

## Compatibility constraints

- The public signature must be exact.
- Existing `NDFrame.sample` behavior must remain compatible.
- Preserve NumPy compatibility conventions for integer types, `RandomState`, `Generator`, `BitGenerator`, and ndarray state.
- Do not accept Python lists as `random_state`.
- Preserve original index labels, including duplicate labels.
- Do not use label-based indexing where positional indices are required.
- Do not alter unrelated GroupBy behavior, grouping order, or framework artifacts.
- Empty-object early return takes precedence over all listed input validation.
- Required invalid inputs raise `ValueError`.

## Verification criteria

- Exact `GroupBy.sample` signature exists.
- SeriesGroupBy and DataFrameGroupBy return the correct type.
- Default, explicit `n`, and rounded `frac` counts work per group.
- `frac > 1` requires replacement.
- Sampling is independent, follows group iteration order, and preserves original labels including duplicates.
- Empty selected objects return before invalid argument validation.
- Size, weight, replacement, and random-state validation match the Specification.
- Per-group weight normalization, NaN-as-zero, and probability constraints work.
- All accepted random-state forms work and Python lists are rejected.
- One random state advances across all groups.
- Existing `NDFrame.sample` frame tests pass after helper restoration.
- No files outside the bounded production and test scope are changed.

## Risks and mitigations

- Duplicate labels can cause incorrect selection if labels are identifiers. Use positional group indices and final selection.
- Reinitializing random state per group can repeat samples. Normalize once and pass the same state through the operation.
- Shared helper changes can regress NDFrame sampling. Run existing frame sampling tests.
- Global rather than per-group weight normalization is incorrect. Slice and normalize inside each group.
- Empty-object validation order can drift. Return before all argument processing.
- Fractional rounding or replacement can differ across groups. Calculate independently using the approved formula.

## Assumptions

- Explorer evidence accurately reflects the checkout.
- Existing GroupBy iteration semantics define required group order.
- Existing result-construction conventions preserve type and labels.
- New GroupBy tests follow the repository’s current GroupBy test organization.
- No formal SystemMap artifact revision was available beyond the Explorer evidence embedded in the request.
