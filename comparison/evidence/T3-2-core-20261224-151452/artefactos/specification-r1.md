# Specification

## Objective

Restore the RGB mapping pipeline under `/testbed`, including `RGBImageMapping.__init__`, `RGBImageMapping.make_rgb_image`, and the cropped interval/stretch behavior required by the pipeline.

## Scope

- Implement the public `RGBImageMapping` interface in `/testbed/astropy/visualization/basic_rgb.py`.
- Restore interval preprocessing, cropped interval behavior, stretch preparation, composite stretch behavior, and ZScale interval behavior used by RGB mapping.
- Preserve input arrays.
- Keep all work under `/testbed`; add no external URLs or dependencies.
- Do not expand beyond the specified RGB, interval, and stretch behavior.

## Functional requirements

### RGBImageMapping

1. `RGBImageMapping.__init__` shall expose:

   ```python
   RGBImageMapping(
       interval=ManualInterval(vmin=0, vmax=None),
       stretch=LinearStretch(),
   )
   ```

2. `make_rgb_image(image_r, image_g, image_b, output_dtype=np.uint8)` shall:

   - Require all three inputs to have identical shapes.
   - Apply interval mapping independently to each channel.
   - Reuse one configured interval for all three channels.
   - Reuse one configured stretch for all three channels.
   - Return an `N x M x 3` result with channel order RGB.
   - Return normalized floating-point values in `[0, 1]` for supported floating output.
   - Convert normalized values to `uint8` by scaling and quantizing to `0..255`.
   - Support exactly `float`, `np.float64`, and `np.uint8` output dtypes.
   - Raise `ValueError` for unsupported output dtypes.
   - Raise `ValueError` when channel shapes differ.

### Per-channel mapping

3. Each channel shall:

   - Derive its limits through the configured interval.
   - Normalize using those limits.
   - Clip normalized values to `[0, 1]`.
   - Apply the shared stretch.
   - Leave the source channel array unmodified.

4. A scalar/single interval shall be reused for all channels.

5. An array-like interval shall contain exactly three entries, one per channel; any other length is invalid.

### Interval preprocessing and cropped interval behavior

6. Interval preprocessing shall return flattened, finite, unmasked data.

7. `ZScaleInterval` shall honor its documented:

   - Sampling controls.
   - Contrast control.
   - Rejection controls.
   - Minimum-pixel controls.
   - Iteration controls.

8. `ZScaleInterval` shall fall back to limits from sampled data when its fit is unusable.

9. Cropped interval behavior used by RGB mapping shall preserve the specified per-channel limit derivation and normalized clipping semantics.

### Stretch behavior

10. Stretch preparation shall honor `clip` and `out`.

11. When no `out` is supplied, stretch preparation shall return independent writable data.

12. A composite stretch shall apply its two transforms in declared order while preserving the same clipping and output-buffer semantics.

## Constraints and assumptions

- Existing public interval and stretch contracts remain authoritative where not explicitly changed here.
- “Supported floating output” is limited to the explicitly supported `float` and `np.float64` dtypes.
- Invalid interval-array cardinality is treated as invalid input and must fail through the applicable public validation behavior.
- No implementation architecture, dependency, or API beyond the stated interface is prescribed.

## Acceptance criteria

- `RGBImageMapping` exposes the required constructor defaults and `make_rgb_image` signature.
- Three same-shaped channels produce an `N x M x 3` RGB result.
- A single interval and shared stretch are reused across all channels.
- An interval array with exactly three entries maps channels independently; other lengths are rejected.
- Floating output is normalized to `[0, 1]`.
- `uint8` output is scaled and quantized to `0..255`.
- Unsupported output dtype and shape mismatch each raise `ValueError`.
- Input channel arrays remain unchanged.
- Preprocessed interval data is flattened, finite, and unmasked.
- ZScale sampling, contrast, rejection, minimum-pixel, iteration, and unusable-fit fallback behavior are honored.
- Stretch `clip`, `out`, writable-output, and composite ordering semantics are honored.
- All changes and tests remain under `/testbed`, with no external dependencies or URLs.

## Traceability

- BR-1: Restore RGB pipeline → Objective; Scope; RGBImageMapping requirements.
- BR-2: Restore constructor and conversion methods → RGBImageMapping 1–2; Acceptance criteria 1.
- BR-3: Shared single interval / three-entry array-like interval / shared stretch → RGBImageMapping 3–5; Per-channel mapping 4–5.
- BR-4: Same-shape RGB conversion and output types → RGBImageMapping 2; Acceptance criteria 2–6.
- BR-5: Per-channel limits, normalization, clipping, stretch, immutability → Per-channel mapping 3; Acceptance criteria 7.
- BR-6: Flattened finite unmasked interval preprocessing → Interval requirements 6; Acceptance criteria 8.
- BR-7: ZScale controls and fallback → Interval requirements 7–8; Acceptance criteria 9.
- BR-8: Stretch preparation and composite semantics → Stretch requirements 10–12; Acceptance criteria 10.
- BR-9: Scope and repository constraints → Scope; Constraints; Acceptance criteria 11.
