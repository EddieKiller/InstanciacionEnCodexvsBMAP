---
title: 'Restore RGB image mapping and conversion'
type: feature
ticket: ''
created: '2026-12-24'
status: built
baseline_revision: 'b46b4a4'
route: full
route_source: auto
risk: medium
review: quick
review_source: pinned
lenses_ran: [manual]
review_loop_iteration: 0
context: []
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** The RGB mapping class and supporting interval/stretch pieces are incomplete, so RGB conversion, cropped intervals, zscale handling, and composed stretches cannot provide the documented behavior.

**Approach:** Restore the missing normalization pipeline across the RGB mapper, interval preprocessing/zscale algorithm, and stretch preparation/composition while preserving existing public APIs.

## Boundaries & Constraints

**Always:** A scalar interval is shared by all channels; an array-like interval has exactly three entries; all channels share one stretch; inputs remain unchanged; output is normalized float or scaled/quantized uint8.

**Never:** Do not change Lupton-specific mapping semantics or add unsupported output formats/dependencies.

## I/O & Edge-Case Matrix

| ID | Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----|----------|---------------|----------------------------|----------------|
| R1 | RGB happy path | Three same-shaped arrays, valid interval/stretch | Per-channel interval normalization, clipping, shared stretch, stacked `NxMx3` result | No error |
| R2 | RGB validation | Mismatched shapes or unsupported dtype | Conversion rejects invalid request | `ValueError` |
| R3 | Interval preprocessing | Finite, NaN, inf, masked, multidimensional values | Flattened finite unmasked values drive limits | Invalid data is excluded |
| R4 | ZScale fallback | Sampling/rejection leaves unusable fit or too few pixels | Sampled data limits are returned | No error |
| R5 | Stretch preparation | `clip` and optional writable `out` | Independent writable copy without `out`; supplied output is honored | Invalid output handling follows existing API |

</frozen-after-approval>

## Code Map

- `astropy/visualization/basic_rgb.py` -- `RGBImageMapping` is currently skeletal; implement interval expansion, per-channel mapping, dtype validation, stacking, and uint8 quantization. Reuse `make_rgb` as the public convenience wrapper.
- `astropy/visualization/interval.py` -- `BaseInterval` consumers call missing `_process_values`; `ZScaleInterval` has constructor only. Add finite/unmasked flattening and the documented sampled zscale rejection/fallback algorithm without changing existing interval classes.
- `astropy/visualization/stretch.py` -- stretch classes call missing `_prepare`; `CompositeStretch` is incomplete. Add copy/output preparation and ordered two-stage transform with shared clipping/output semantics.
- `astropy/visualization/transform.py` -- existing composite transform ordering/inverse conventions are the compatibility reference; avoid broad changes here.
- `astropy/visualization/lupton_rgb.py` -- subclass relies on `RGBImageMapping.intervals`; preserve its override and only supply the base facilities it needs.

## Tasks & Acceptance

**Execution:**
- [x] `astropy/visualization/interval.py` -- restore value preprocessing and ZScaleInterval limits -- interval-driven mappings need robust finite data and documented fallback behavior.
- [x] `astropy/visualization/stretch.py` -- restore `_prepare` and composite stretch calls -- every stretch must honor writable copies, `clip`, and `out`.
- [x] `astropy/visualization/basic_rgb.py` -- implement `RGBImageMapping` -- convert three independent channels to supported normalized or uint8 RGB output.
- [x] `astropy/visualization/tests/test_interval.py`, `test_stretch.py`, and focused RGB tests -- verify edge cases and regression behavior -- prove the observable contract.

**Acceptance Criteria:**
- R1: WHEN three same-shaped images are converted, the system shall return a stacked RGB array whose channels use their configured intervals and shared stretch.
- R2: WHEN shapes differ or `output_dtype` is not `float`, `np.float64`, or `np.uint8`, the system shall raise `ValueError`.
- R3: WHEN interval limits are computed, the system shall use flattened finite unmasked values without mutating input arrays.
- R4: WHEN zscale fitting is unusable, undersampled, over-rejected, or exhausted by iteration controls, the system shall return sampled data limits.
- R5: WHEN a stretch is called without `out`, the system shall operate on independent writable data; when `out` is provided, it shall write there and preserve ordered composite semantics.

## Implementation Notes

- Restored `RGBImageMapping`, interval preprocessing/ZScale limits, stretch preparation, and composite stretch output handling.
- Lupton stretches now reuse the shared writable stretch preparation helper.
- Focused visualization tests: 195 passed, 3 skipped; `compileall` passed.

## Plan Change Log

## Review Triage Log

## Design Notes

Use NumPy operations with explicit float conversion for interval/stretches so integer inputs are never modified in place. RGB conversion should normalize each channel independently, apply the common stretch, then use `np.dstack`; uint8 output is obtained by multiplying normalized values by 255 and casting after quantization. Zscale should sample deterministically by evenly spaced indices, fit/reject iteratively, and fall back to the sampled finite limits whenever rejection or fit constraints make the computed slope unusable.

## Verification

**Commands:**
- `pytest -q astropy/visualization/tests/test_interval.py astropy/visualization/tests/test_stretch.py astropy/visualization/tests/test_lupton_rgb.py` -- expected: all existing visualization tests pass.
- `python -m compileall -q astropy/visualization` -- expected: compilation succeeds.

