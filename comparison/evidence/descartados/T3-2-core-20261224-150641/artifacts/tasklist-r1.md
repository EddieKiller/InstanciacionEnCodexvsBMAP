## TaskList

### T1. Establish the bounded RGB restoration test scope

Description: Identify the existing public tests and documented expectations covering `RGBImageMapping`, interval handling, stretches, Z-scale behavior, dtype handling, and shape validation.

Traceability: FR-1–FR-9, AC-1–AC-16.

Done when:

- Relevant existing tests are identified.
- Required coverage gaps are listed.
- No unrelated behavior is added to scope.

### T2. Restore `RGBImageMapping` initialization behavior

Description: Restore constructor behavior for the documented default interval and stretch, single shared interval objects, three-entry channel interval configurations, shared stretch configuration, and malformed interval validation.

Traceability: FR-1; AC-1–AC-4.

Done when:

- Default construction works.
- Single intervals apply to all channels.
- Three interval entries are accepted and channel-specific.
- Other interval lengths raise `ValueError`.

### T3. Restore RGB shape and dtype validation

Description: Restore validation performed by `make_rgb_image` for three channel arrays, identical shapes, and supported output dtypes.

Traceability: FR-2; AC-5, AC-8–AC-10.

Done when:

- Shape mismatches raise `ValueError`.
- `float`, `np.float64`, and `np.uint8` are accepted.
- Unsupported dtypes raise `ValueError`.

### T4. Restore per-channel RGB processing

Description: Restore independent interval limit derivation and normalization for red, green, and blue channels, followed by shared stretch application.

Traceability: FR-2–FR-3; AC-6.

Done when:

- Each channel uses its own interval limits where configured.
- A single interval is reused across all channels where configured.
- The same configured stretch is applied to every channel.
- Normalized channel values are clipped according to the defined semantics.

### T5. Preserve input immutability

Description: Ensure interval mapping, clipping, stretching, and RGB composition do not modify any caller-provided input arrays.

Traceability: FR-3; AC-7.

Done when:

- Tests compare all input arrays before and after conversion.
- Inputs remain unchanged for float and uint8 output paths.

### T6. Restore normalized float output

Description: Restore floating-point RGB output for `float` and `np.float64`.

Traceability: FR-2, FR-5; AC-8.

Done when:

- Both supported floating output requests produce normalized RGB data.
- Output values conform to the documented `[0, 1]` range and stretch semantics.
- Output type is compatible with the requested supported format.

### T7. Restore uint8 scaling and quantization

Description: Restore conversion from normalized processed RGB values to scaled and quantized uint8 output.

Traceability: FR-4; AC-9.

Done when:

- Values are scaled from normalized RGB to the uint8 range.
- Quantization follows the existing documented/API convention.
- Result dtype is exactly `np.uint8`.

### T8. Restore interval preprocessing

Description: Restore preprocessing that flattens interval input data and removes masked and non-finite values without mutating the source.

Traceability: FR-6; AC-11.

Done when:

- Output is flattened.
- Masked values are absent.
- NaN and infinite values are absent.
- Source data is unchanged.

### T9. Restore ZScaleInterval controls and fallback

Description: Restore documented sampling, contrast, rejection, minimum-pixel, and iteration controls, including fallback to sampled data limits when the fit is unusable.

Traceability: FR-7; AC-12–AC-13.

Done when:

- Each documented control affects or constrains behavior as specified.
- Sampling is honored.
- Rejection and iteration behavior are honored.
- Minimum-pixel handling is honored.
- Unusable fits use sampled data limits.

### T10. Restore stretch preparation semantics

Description: Restore clipping and `out` handling for stretch preparation, including independent writable results when `out` is omitted.

Traceability: FR-8; AC-14.

Done when:

- Clip behavior is honored.
- Caller-provided `out` is honored according to existing API semantics.
- No-`out` results are independent and writable.

### T11. Restore composite stretch ordering and output semantics

Description: Restore composite stretch behavior so its two transforms execute in order and use the same clipping and output-buffer semantics as individual stretches.

Traceability: FR-9; AC-15.

Done when:

- The first transform’s result is passed to the second transform.
- Transform order is observable in tests.
- Clip and `out` behavior matches the required semantics.

### T12. Add or update focused regression tests

Description: Add or update tests for all restored behavior, using existing test conventions and avoiding unrelated coverage.

Traceability: AC-1–AC-16.

Done when:

- Constructor, interval validation, shape validation, dtype validation, channel mapping, immutability, float output, uint8 output, preprocessing, Z-scale controls/fallback, stretch preparation, and composite stretch are covered.
- Tests clearly map to the acceptance criteria.
- No test requires architecture-specific implementation details.

### T13. Perform bounded acceptance verification

Description: Run the focused relevant test suite and confirm the implementation satisfies the Specification.

Traceability: AC-1–AC-16.

Done when:

- All focused tests pass.
- Any failure is documented against its acceptance criterion.
- No claims are made for behavior outside the bounded scope.
