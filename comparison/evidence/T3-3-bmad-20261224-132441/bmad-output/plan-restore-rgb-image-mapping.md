---
title: 'Restore RGB image mapping and conversion'
type: bugfix
ticket: ''
created: '2026-12-24'
status: built
baseline_revision: '4f50582af24c990cd8eeb0d112b5abd0f5c2823a'
route: full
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

**Problem:** The visualization RGB mapping pipeline is missing its constructor and conversion logic, and supporting interval/stretch primitives are incomplete. This prevents channel-wise normalization, shared stretching, and reliable normalized or uint8 RGB output.

**Approach:** Restore the existing Astropy-style interval preprocessing, zscale fitting/rejection fallback, stretch buffer semantics, composite stretch ordering, and `RGBImageMapping` channel validation/mapping while preserving public interfaces and input arrays.

## Boundaries & Constraints

**Always:** Use one interval for all channels when a single interval is supplied; require exactly three interval objects for array-like input; use one configured stretch for all channels; normalize and clip each channel independently; preserve inputs; support only `float`, `np.float64`, and `np.uint8` outputs, with uint8 scaling/quantization.

**Never:** Change unrelated visualization modules, add dependencies, fetch upstream code, or alter the public signatures described by the task.

## I/O & Edge-Case Matrix

| ID | Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----|----------|--------------|----------------------------|----------------|
| RGB-01 | Shared interval | One interval and three same-shaped arrays | Same interval object is reused and each channel is mapped independently | No error |
| RGB-02 | Per-channel intervals | Array-like interval with exactly three entries | Each channel uses its corresponding interval | Wrong length raises `ValueError` |
| RGB-03 | Conversion | Three same-shaped arrays and supported output dtype | Stacked `N x M x 3` normalized float or uint8 image | Shape mismatch or unsupported dtype raises `ValueError` |
| INT-01 | Preprocessing | finite, masked, multidimensional values | Flattened finite unmasked data drives limits | Masked/nonfinite values excluded |
| INT-02 | Z-scale fallback | Sampling/rejection leaves an unusable fit | Sampled data limits are returned | No invalid fitted limits escape |
| STR-01 | Buffer semantics | Stretch with `clip` and optional `out` | Clipping is honored; no-output result is independent and writable; output buffer is filled | Existing dtype/output contract is preserved |
| STR-02 | Composite order | Two stretches | First transform then second, with shared clip/output semantics | No error |

</frozen-after-approval>

## Code Map

- `astropy/visualization/basic_rgb.py` -- restore `RGBImageMapping.__init__` and `make_rgb_image`; reuse `BaseInterval`/`BaseStretch` call contracts and keep `make_rgb` as the public wrapper.
- `astropy/visualization/interval.py` -- add `BaseInterval._process_values` and complete `ZScaleInterval.get_limits`; existing interval subclasses already delegate to the shared preprocessing helper.
- `astropy/visualization/stretch.py` -- complete `_prepare` and `CompositeStretch`; individual stretch implementations rely on `_prepare` for writable float buffers and clipping.
- `astropy/visualization/tests/test_interval.py`, `astropy/visualization/tests/test_stretch.py` -- existing regression coverage for interval and stretch contracts; add or run focused RGB coverage as needed.

## Tasks & Acceptance

**Execution:**
- [x] `astropy/visualization/interval.py` -- restore finite/unmasked flattening and zscale sampling, linear fit, rejection iteration, and fallback behavior -- all interval subclasses need consistent data preparation.
- [x] `astropy/visualization/stretch.py` -- restore writable preparation and composite transform delegation -- all stretch classes must honor clip and out without aliasing surprises.
- [x] `astropy/visualization/basic_rgb.py` -- implement constructor expansion, per-channel mapping, shape/dtype validation, stacking, and uint8 conversion -- restore the requested RGB pipeline.
- [x] Focused visualization tests -- verify RGB, interval, and stretch edge cases -- prove the matrix and avoid regressions.

**Acceptance Criteria:**
- RGB-01: WHEN a single interval is supplied, the system shall store the same interval object for all three channels.
- RGB-02: WHEN an array-like interval is supplied, the system shall accept exactly three entries and reject all other lengths.
- RGB-03: WHEN three same-shaped images are converted, the system shall map, stretch, stack, and return the requested supported dtype; uint8 output shall scale normalized values to 0–255 and quantize.
- INT-01: WHEN interval limits are computed, the system shall use flattened finite unmasked values without modifying source data.
- INT-02: WHEN zscale fitting is unusable under configured sampling/rejection controls, the system shall return sampled data limits.
- STR-01: WHEN a stretch is called, the system shall honor clipping and an optional output buffer, and produce independent writable data without `out`.
- STR-02: WHEN a composite stretch is called, the system shall apply its transforms in order with the same clipping/output semantics.

## Implementation Notes

## Plan Change Log

## Review Triage Log

- medium / patch -- ZScaleInterval could return a degenerate or nonfinite fit instead of sampled limits; now falls back on zero/nonfinite sigma, fit errors, nonfinite coefficients, and invalid ordering.
- medium / patch -- scalar-false masked arrays were indexed with a one-element mask; scalar masks are now handled explicitly.
- medium / patch -- equivalent NumPy dtype objects were rejected; validation now normalizes through `np.dtype` while preserving the supported dtype set.
- low / patch -- custom mapping results could fail inside `moveaxis`; mapped channel shapes are now checked and raise `ValueError`.

## Design Notes

Keep the restoration localized to the three incomplete visualization modules. Use NumPy operations and existing `get_data_and_mask` support rather than introducing alternate abstractions. For uint8 conversion, normalized values are multiplied by 255 and converted using NumPy's established integer conversion behavior.

## Verification

**Commands:**
- `python -m pytest astropy/visualization/tests/test_interval.py astropy/visualization/tests/test_stretch.py astropy/visualization/tests/test_lupton_rgb.py` -- expected: all focused visualization tests pass.
- `python -m pytest astropy/visualization/tests` -- expected: visualization suite passes.
