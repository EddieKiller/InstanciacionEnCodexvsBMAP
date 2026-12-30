# TaskList

## T1 — Establish affected behavior and existing contract

- Review public interfaces, defaults, documentation, and relevant tests for `basic_rgb.py`, interval preprocessing, `ZScaleInterval`, stretch preparation, and composite stretch.
- Identify behavior that must be preserved.
- Do not alter code in this task.

Traceability: Specification outcome, Scope, Constraints, AC-13.

## T2 — Restore RGBImageMapping initialization

- Implement or restore `RGBImageMapping.__init__`.
- Support one interval reused for all channels and exactly three interval entries.
- Raise `ValueError` for other lengths.
- Preserve defaults and one shared stretch.

Traceability: Requirements 1–4; AC-01, AC-02.

## T3 — Restore per-channel RGB conversion

- Implement or restore `make_rgb_image`.
- Validate equal channel shapes and raise `ValueError` on mismatch.
- Apply per-channel limits, normalization, clipping, and shared stretch.
- Preserve source inputs and stack an `N x M x 3` result.

Traceability: Requirements 5–10; AC-03–AC-06.

## T4 — Restore RGB output dtype behavior

- Implement supported floating-point and uint8 handling.
- Return normalized float values and scaled/quantized uint8 values.
- Raise `ValueError` for unsupported dtypes.
- Verify the uint8 default.

Traceability: Requirements 11–14; AC-07.

## T5 — Restore interval preprocessing

- Flatten interval input data.
- Exclude masked and non-finite values.
- Preserve downstream interval-limit behavior.

Traceability: Requirements 15–16; AC-08.

## T6 — Restore and verify ZScaleInterval controls and fallback

- Honor sampling, contrast, rejection, minimum-pixel, and iteration controls.
- Fall back to sampled-data limits when fitting is unusable.
- Cover ordinary, sparse, rejected, non-finite, and unusable-fit cases.

Traceability: Requirements 17–18; AC-09, AC-10.

## T7 — Restore stretch preparation semantics

- Honor clipping and supplied `out`.
- Return independent writable data when `out` is omitted.
- Preserve public stretch interfaces.

Traceability: Requirements 19–20; AC-11.

## T8 — Restore composite stretch ordering and semantics

- Execute the two transforms in declared order.
- Preserve clipping and `out` behavior for supplied and omitted output arrays.

Traceability: Requirements 21–22; AC-12.

## T9 — Add or update focused pytest coverage

- Cover intervals, shared stretch, shape validation, per-channel mapping, immutability, float/uint8 output, unsupported dtypes, preprocessing, ZScale controls/fallback, stretch clipping/output, and composite ordering.
- Keep tests limited to requested behavior and repository-local execution.

Traceability: AC-01 through AC-12, AC-14.

## T10 — Run repository-local verification and regression checks

- Run focused pytest tests and the relevant existing visualization suite.
- Confirm no network or forbidden URL access.
- Confirm unrelated behavior is unchanged.

Traceability: Scope, Constraints, AC-13, AC-14.
