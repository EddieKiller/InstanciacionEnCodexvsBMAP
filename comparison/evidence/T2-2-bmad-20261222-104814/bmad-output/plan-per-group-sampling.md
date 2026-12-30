---
title: 'Implement per-group sampling'
type: feature
ticket: ''
created: '2026-12-22'
status: built
baseline_revision: '9d9104e56f4b8dd96f0289b171a8f1fa0b4b00ab'
route: oneshot
route_source: auto
risk: medium
review: quick
review_source: pinned
lenses_ran: []
review_loop_iteration: 0
context: []
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** `GroupBy.sample` is missing, so grouped Series and DataFrame objects cannot independently sample rows while retaining original labels.

**Approach:** Add the public method to `GroupBy`, sampling each group through the existing NDFrame sampling machinery and concatenating positional selections in group iteration order. Return an empty selected object before processing any sampling arguments.

## Boundaries & Constraints

**Always:** Preserve the selected object's type and original index labels; use one random state advanced across groups; validate and normalize weights per group; preserve group iteration order.

**Never:** Change unrelated sampling behavior or reset result labels.

## I/O & Edge-Case Matrix

| ID | Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----|----------|--------------|---------------------------|----------------|
| R1 | HAPPY_PATH | Non-empty grouped Series/DataFrame, `n` or `frac` | One independent sample per group, original labels, group iteration order | No error expected |
| R2 | EMPTY | Selected object has zero rows and invalid sampling arguments | Corresponding empty object returned immediately | Invalid arguments are not rejected |
| R3 | VALIDATION | Both `n` and `frac`, invalid counts/fractions, replacement violations, invalid weights/state | Match NDFrame sampling validation semantics, independently per group | Raise `ValueError` or type errors as appropriate |
| R4 | WEIGHTS | Full-length list-like or index-aligned Series weights | Weights are subset and normalized independently within each group; NaN is zero | Reject invalid length, negative/infinite/all-zero group weights |

</frozen-after-approval>

## Implementation Notes

Oneshot route selected because the expected implementation is confined to one method and under 100 lines. Existing `NDFrame.sample` is the intended validation and sampling primitive; grouped sampling must pass each group's local weights and then take original positions from the selected object.

Implementation used the grouper's integer ids rather than its label-index mapping because the checkout's mapping helper is unavailable; this also correctly handles duplicate original labels.

## Verification

**Commands:**
- `python - <<'PY' ...` -- expected: grouped DataFrame and Series samples, empty early return, weights, replacement, and invalid arguments behave as specified.
- `python -m pytest pandas/tests/groupby -k sample` -- expected: relevant grouped sampling tests pass when present.

## Review Triage Log

- No external lens launched: subagent capability was unavailable; local diff review, compile check, and manual behavior checks passed. The pytest command is blocked by the environment's missing `libgthread-2.0.so.0` Qt library.
