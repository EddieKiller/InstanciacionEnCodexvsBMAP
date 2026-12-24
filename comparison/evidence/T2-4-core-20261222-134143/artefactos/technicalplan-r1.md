# TechnicalPlan

## Artifact basis

- Specification: `/pilot/.framework/runs/T2-4-core-20261222-134143/artifacts/specification-r1.md` (S01-approved, revision r1)
- TaskList: `/pilot/.framework/runs/T2-4-core-20261222-134143/artifacts/tasklist-r1.md` (revision r1)
- SystemMap: not provided; repository evidence was inspected directly.
- No code, artifact, or event files were modified.

## Affected components

Required:

- `pandas/core/groupby/groupby.py`
  - Add `GroupBy.sample`.
  - Reuse `self._selected_obj`, `self._grouper.indices`, and positional row selection.
  - Preserve the existing `Series`/`DataFrame` subtype through `_selected_obj.take(...)`.
- Focused groupby tests under `pandas/tests/groupby/`
  - Add coverage for the complete specified behavior.

Potentially affected only if implementation reuse is impossible:

- `pandas/core/sample.py`
  - Current checkout contains only module scaffolding and no sampling helpers.
  - Do not expand this file unless directed exploration confirms that the missing helpers are intentionally required for this task.

## Existing implementation points

- `GroupBy._selected_obj` provides the selected input object and preserves column selection semantics.
- `GroupBy.indices` exposes group names mapped to positional row indices.
- `GroupBy._grouper.get_iterator(...)` follows the established group iteration order.
- `NDFrame.sample` already defines the public sampling signature and documents the expected validation/error conventions.
- `pandas/core/generic.py` delegates sampling behavior to `pandas.core.sample`, but this checkout’s `pandas/core/sample.py` does not currently contain those helper implementations. Equivalent local logic may therefore be needed in `groupby.py`.

## Interface and control flow

Implement `GroupBy.sample` with this flow:

1. Inspect the selected object before argument validation.
2. If it has no selectable rows, immediately return a correctly typed empty copy of `_selected_obj`.
3. Normalize `random_state` exactly once.
4. Validate `n`/`frac` exclusivity and nonnegative values.
5. Resolve per-group sample sizes: default `n=1`; use each group’s own length for `frac`; require replacement for `frac > 1`; reject over-sized no-replacement requests.
6. Resolve and validate aligned weights, treating missing values as zero and rejecting infinities, negatives, zero-effective-weight groups, and invalid no-replacement populations.
7. Iterate groups in established grouper order.
8. For each group, sample local positional indices with the same normalized random-state object.
9. Select rows from `_selected_obj` by position to preserve original and duplicate labels and object type.
10. Concatenate sampled group objects in iteration order without adding group keys.

The random-state object must be created once outside the group loop and advanced across every group.

## Compatibility constraints

- Keep the exact callable interface compatible with `NDFrame.sample`.
- Do not alter grouping metadata, excluded columns, `as_index`, or `group_keys` behavior.
- Preserve original labels, duplicate labels, and Series/DataFrame output type.
- Match established pandas exception classes and messages where unspecified.
- Keep changes under `/testbed`; do not access the forbidden URL.
- Avoid label-based selection for sampled rows.

## Ordered implementation steps

1. Confirm available sampling-size, weight, random-state, and row-choice helpers.
2. Add the `GroupBy.sample` signature near row-selection methods.
3. Implement the empty-input early return before all validation.
4. Implement one-time random-state normalization and argument validation.
5. Implement per-group sizing and replacement constraints.
6. Implement aligned weight preparation and per-group validation.
7. Iterate groups with one advancing random-state object.
8. Select and concatenate sampled rows positionally.
9. Add focused behavioral tests covering T1–T8.
10. Run focused and relevant existing sampling/groupby tests.
11. Review diff and repository scope.

## Required changes

- `GroupBy.sample` in `pandas/core/groupby/groupby.py`.
- Focused tests for defaults, independent ordering, result types, labels, empty validation short circuit, n/frac rules, replacement, weights and invalid weights, random-state forms, list rejection, and state advancement.

## Optional changes

- Add shared helpers to `pandas/core/sample.py` only if directed exploration establishes that the empty module is an accidental omission.
- Add documentation or typing only if project conventions require it.

## Verification criteria

- One row per nonempty group by default, independently sampled in group order.
- Labels and duplicate labels are preserved; Series/DataFrame type is preserved.
- Empty input returns before invalid argument processing.
- Invalid combinations, negative values, replacement limits, invalid weights, and invalid random-state lists behave as specified.
- Accepted random-state forms work and advance continuously.
- No out-of-scope changes or forbidden URL access.

## Risks and assumptions

- No SystemMap was provided; direct repository evidence was used.
- `pandas/core/sample.py` appears incomplete while `NDFrame.sample` references it; this inconsistency must be confirmed before implementation.
- Weight alignment for duplicate indices must follow established conventions.
- Concatenation must avoid modes that add group keys or reindex sampled rows.

