# Specification

## Outcome

Restore the RGB mapping pipeline in `/testbed/astropy/visualization/basic_rgb.py`, including `RGBImageMapping.__init__`, `RGBImageMapping.make_rgb_image`, and the interval/stretch support required by those methods. Preserve existing public interfaces and avoid unrelated behavior changes.

## Scope

In scope:

- RGB image mapping initialization and conversion.
- Shared interval and stretch configuration.
- Per-channel interval normalization, clipping, and stretching.
- RGB output shape and dtype handling.
- Interval preprocessing.
- `ZScaleInterval` sampling, fitting, rejection, fallback, and control behavior.
- Stretch preparation and composite stretch semantics.
- Repository-local pytest evaluation.

Out of scope:

- Changes outside the relevant repository behavior.
- Public API redesign.
- Unrelated refactoring or behavior changes.
- Network access or forbidden URL access.
- Technical architecture decisions beyond the stated interfaces and behavior.

## Functional requirements

### RGBImageMapping initialization

1. `RGBImageMapping.__init__` shall accept `interval=ManualInterval(vmin=0, vmax=None)` and `stretch=LinearStretch()`.
2. `interval` may be one `BaseInterval`, reused for all three channels, or an array-like containing exactly three interval entries.
3. An array-like interval with any length other than three shall raise `ValueError`.
4. The configured `stretch` shall be shared across all three channels.

### RGB image conversion

5. `make_rgb_image(image_r, image_g, image_b, output_dtype=np.uint8)` shall require three inputs with equal shapes.
6. Shape mismatch shall raise `ValueError`.
7. Conversion shall apply the configured interval and shared stretch independently to each channel.
8. Each channel shall derive limits, normalize, clip to `[0, 1]`, and apply the shared stretch.
9. Input arrays shall not be modified.
10. The result shall be a stacked `N x M x 3` RGB array.
11. Supported output forms shall include normalized floating-point output and scaled `uint8` output, including `float`, `np.float64`, and `np.uint8` requests.
12. Unsupported output dtypes shall raise `ValueError`.
13. Floating-point output shall contain normalized channel values.
14. `uint8` output shall scale normalized values to the `uint8` range and quantize them.

### Interval preprocessing

15. Interval preprocessing shall return flattened data.
16. Preprocessed data shall contain only finite, unmasked values.

### ZScaleInterval

17. `ZScaleInterval` shall honor documented sampling, contrast, rejection, minimum-pixel, and iteration controls.
18. When fitting is unusable, it shall fall back to limits derived from sampled data.

### Stretch preparation

19. Stretch preparation shall honor clipping and `out` behavior.
20. When no `out` array is provided, it shall return independent writable data.
21. Composite stretch shall apply its two transforms in order.
22. Composite stretch shall preserve the same clipping and `out` semantics.

## Constraints and assumptions

- Existing public interfaces and documented defaults are authoritative.
- Implementation is limited to the repository and repository-local pytest.
- No network or forbidden URL access is permitted or required.
- Existing tests and documentation define details where requirements refer to documented behavior.
- No unrelated behavior is to be changed.

## Acceptance criteria

| ID | Criterion | Traceability |
|---|---|---|
| AC-01 | Single interval is reused for all channels and supplied stretch is shared. | BR-1, BR-2, BR-4 |
| AC-02 | Exactly three interval entries are accepted; other lengths raise `ValueError`. | BR-2, BR-3 |
| AC-03 | Equal-shaped channels produce an `N x M x 3` result. | BR-5, BR-10 |
| AC-04 | Shape mismatch raises `ValueError`. | BR-6 |
| AC-05 | Channels are independently limited, normalized, clipped, and stretched. | BR-7, BR-8 |
| AC-06 | Source arrays remain unchanged. | BR-9 |
| AC-07 | Float output is normalized; uint8 is scaled/quantized; unsupported dtypes fail. | BR-11–BR-14 |
| AC-08 | Interval preprocessing produces flattened finite unmasked data. | BR-15, BR-16 |
| AC-09 | ZScaleInterval honors documented controls. | BR-17 |
| AC-10 | Unusable fit falls back to sampled-data limits. | BR-18 |
| AC-11 | Stretch honors clipping and `out`; absent `out` is writable and independent. | BR-19, BR-20 |
| AC-12 | Composite stretch preserves ordering and semantics. | BR-21, BR-22 |
| AC-13 | Existing public interfaces and unrelated behavior remain compatible. | Constraints |
| AC-14 | Relevant repository pytest evaluation passes without network access. | Scope, Constraints |
