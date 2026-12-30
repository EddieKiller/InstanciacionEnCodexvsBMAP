## Specification

### 1. Outcome

Restore the astropy visualization RGB mapping pipeline in `/testbed`, including:

- `RGBImageMapping.__init__`
- `RGBImageMapping.make_rgb_image`
- Cropped interval preprocessing and mapping support
- Z-scale interval behavior
- Stretch preparation and composite stretch behavior

The implementation scope is limited to the behaviors and acceptance criteria below. No implementation architecture is prescribed.

### 2. Functional requirements

#### FR-1: RGBImageMapping initialization

`astropy/visualization/basic_rgb.py` shall provide `RGBImageMapping` with:

```python
__init__(
    interval=ManualInterval(vmin=0, vmax=None),
    stretch=LinearStretch(),
)
```

Requirements:

- A single interval object may be supplied and is reused for all three channels.
- An array-like interval must contain exactly three entries, one per channel.
- The configured stretch is shared across all three channels.
- Malformed interval configuration must raise `ValueError`.

#### FR-2: RGB image conversion

`make_rgb_image(image_r, image_g, image_b, output_dtype=np.uint8)` shall:

- Accept exactly three input arrays.
- Require all three arrays to have identical shapes.
- Apply interval mapping independently to each channel.
- Apply the configured shared stretch to each channel.
- Return supported normalized output in one of:

  - `float`
  - `np.float64`
  - `np.uint8`

- Raise `ValueError` for unsupported output dtypes.
- Not modify any input array.

#### FR-3: Per-channel interval and stretch processing

For each channel, processing shall:

1. Derive the channel limits from the configured interval.
2. Normalize values using those limits.
3. Clip normalized values to `[0, 1]`.
4. Apply the shared stretch.
5. Preserve input arrays unchanged.

#### FR-4: Uint8 conversion

When `output_dtype=np.uint8`:

- The normalized RGB values shall be scaled to the uint8 range.
- Values shall be quantized to uint8 output.
- The returned array shall have dtype `np.uint8`.

#### FR-5: Supported normalized float output

When `output_dtype=float` or `output_dtype=np.float64`:

- The returned output shall be floating-point normalized RGB data.
- Values shall represent the processed RGB channels after interval mapping and stretching.
- Output values shall remain within the supported normalized range `[0, 1]`, subject to the defined stretch semantics.

#### FR-6: Interval preprocessing

Interval preprocessing shall:

- Return flattened data.
- Exclude non-finite values.
- Exclude masked values.
- Not mutate the source data.

#### FR-7: ZScaleInterval

`ZScaleInterval` shall honor its documented controls for:

- Sampling.
- Contrast.
- Rejection.
- Minimum pixel count.
- Iteration count.

If the Z-scale fit is unusable, it shall fall back to limits derived from the sampled data.

#### FR-8: Stretch preparation

Stretch preparation shall honor:

- Clipping behavior.
- The `out` parameter.

When `out` is not supplied, preparation shall return independent writable data rather than a view or read-only result.

#### FR-9: Composite stretch

Composite stretch shall apply its two component transforms in the declared order and preserve identical clipping and output-buffer semantics across the composed operation.

### 3. Constraints

- Scope is limited to the RGB mapping, interval preprocessing, Z-scale interval, stretch preparation, and composite stretch behaviors listed above.
- No new visualization features, public API expansion, unrelated bug fixes, or architectural redesign is included.
- Existing documented behavior and public interfaces should be preserved except where restoration of the stated behavior requires correction.
- The implementation must not mutate caller-provided input arrays.

### 4. Assumptions

- “Array-like interval” means a sequence accepted by the existing visualization API and indexed as three channel-specific interval objects.
- `float` means the Python floating-point output type requested by the existing API; it is treated as a supported floating output alongside `np.float64`.
- “Normalized” means RGB channel values are in `[0, 1]` before optional uint8 scaling.
- Existing astropy documentation and current public signatures define unspecified details such as exact rounding and clipping conventions.
- Existing tests and documented behavior are the source of truth for details not explicitly stated here.

### 5. Acceptance criteria

AC-1. `RGBImageMapping` can be constructed with the documented default interval and stretch.

AC-2. One interval object is reused for all three channels when a single interval is configured.

AC-3. A three-entry interval configuration maps entries to the red, green, and blue channels respectively.

AC-4. An interval configuration with any number other than three entries raises `ValueError`.

AC-5. RGB conversion rejects three input arrays with differing shapes by raising `ValueError`.

AC-6. RGB conversion independently derives and applies channel limits, then applies the same configured stretch to each channel.

AC-7. RGB conversion leaves all input arrays unchanged.

AC-8. `output_dtype=float` and `output_dtype=np.float64` return normalized floating-point output.

AC-9. `output_dtype=np.uint8` returns scaled and quantized `np.uint8` output.

AC-10. Unsupported output dtypes raise `ValueError`.

AC-11. Interval preprocessing returns flattened data containing neither masked values nor non-finite values.

AC-12. Z-scale processing honors sampling, contrast, rejection, minimum-pixel, and iteration controls.

AC-13. An unusable Z-scale fit falls back to sampled data limits.

AC-14. Stretch preparation honors clipping and `out`; without `out`, the result is independent and writable.

AC-15. Composite stretch applies its two transforms in order and preserves the same clipping and output-buffer semantics.

AC-16. The relevant existing or newly added tests demonstrate all applicable criteria without expanding scope.

### 6. Missing business information

No blocking business requirement is missing. The following details are intentionally delegated to existing astropy documented/API behavior rather than invented here:

- Exact uint8 rounding/quantization convention.
- Exact interpretation of Python `float` versus NumPy floating scalar/container types.
- Exact existing exception messages.
- Exact Z-scale fallback edge-case behavior beyond the stated sampled-data fallback.

---
