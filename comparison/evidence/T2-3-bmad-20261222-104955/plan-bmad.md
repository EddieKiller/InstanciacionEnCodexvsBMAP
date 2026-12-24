---
title: 'Implement Per-Group Sampling'
type: feature
ticket: ''
created: '2026-12-22'
status: built
baseline_revision: 'bba0290'
route: oneshot
route_source: auto
risk: low
review: quick
review_source: pinned
lenses_ran: [quick]
review_loop_iteration: 0
context: []
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** `GroupBy.sample` is missing, so grouped objects cannot independently sample rows while preserving their original labels.

**Approach:** Add the group-wise sampling method using the existing NDFrame sampling utilities and group positional indices, concatenating selections in group iteration order.

</frozen-after-approval>

## Code Map

- `pandas/core/groupby/groupby.py` -- `GroupBy.sample` belongs on the shared groupby base and can use `_selected_obj`, `indices`, and `take` to preserve Series/DataFrame shape and labels.
- `pandas/core/generic.py` -- `NDFrame.sample` defines the established sampling-size, weight preprocessing, random-state, and positional sampling conventions to reuse.
- `pandas/core/sample.py` -- sampling helper module used by `NDFrame.sample`; currently contains the target helper surface to call or complete if required by execution.

## Tasks & Acceptance

**Execution:**
- [x] `pandas/core/groupby/groupby.py` -- implement `GroupBy.sample` with early empty return, shared random state, per-group sizes/weights, and original positional labels.
- [x] `pandas/core/sample.py` -- provide only any missing sampling helper behavior needed by the groupby implementation and existing NDFrame conventions.

**Acceptance Criteria:**
- WHEN a non-empty grouped Series or DataFrame is sampled, the system shall sample each group independently and return the selected rows in group iteration order with original index labels.
- WHEN the selected object is empty, the system shall return the corresponding empty object before validating sampling arguments.
- WHEN `n`, `frac`, `replace`, `weights`, or `random_state` are supplied, the system shall apply the same validation and random sampling semantics as object sampling within each group, including independently normalized weights.

## Implementation Notes

Implemented `GroupBy.sample` in `pandas/core/groupby/groupby.py`. Because this checkout had empty sampling utility stubs, added the minimal shared sampling-size, weight, and choice helpers in `pandas/core/sample.py`, plus the missing random-state conversion in `pandas/core/common.py`. Group positions are derived from grouper ids so the method does not depend on the unavailable `get_indexer_dict` helper.

Quick review fixes: restored pandas random-state defaults and BitGenerator conversion, aligned sampling error messages with existing tests, and skipped unobserved categorical groups with no rows.

## Verification

**Commands:**
- `python -m pytest pandas/tests/groupby -q` -- expected: grouped tests pass.
- `python -m pytest pandas/tests/frame/methods/test_sample.py -q` -- expected: sampling helper compatibility remains intact.

## Review Triage Log

- Quick review found four issues; all were patched and verified. The repository pytest commands remain blocked during normal plugin initialization by missing `libgthread-2.0.so.0`, while focused sampling/common tests pass (65 passed).
- `patch` -- `pandas/core/common.py:431-446` -- restored `None`, BitGenerator, and invalid-state behavior to the existing random-state contract; focused common tests pass.
- `patch` -- `pandas/core/groupby/groupby.py:1064-1075` -- skipped empty unobserved categorical groups so populated groups sample successfully; categorical runtime check passes.

