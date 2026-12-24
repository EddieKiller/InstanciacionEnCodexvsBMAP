# TechnicalPlan

## Inputs consumed

- Specification: `A:Specification:T3-2-core-20261224-151452@r1`
  - SHA-256: `511d494278ca65f0750fd06de92fa56e49de09e6738f1cae0daf6da15af6ddfb`
- TaskList: `A:TaskList:T3-2-core-20261224-151452@r1`
  - SHA-256: `ad8bc28d8619443d8d5fa1bbdd39a73030ec2d7b2b7d220592d62313f0515646`
- S01: approved by HumanActor `EquipoDeDesarrollo`.
- No SystemMap was provided or consumed; repository evidence below is direct inspection.

## Repository findings

The requested behavior is substantially stubbed:

- `astropy/visualization/basic_rgb.py`
  - `RGBImageMapping` has no implementation.
  - `__all__` exports `make_rgb` but not `RGBImageMapping`.
  - `make_rgb` already delegates to the missing mapping implementation.
  - `lupton_rgb.py` subclasses `RGBImageMapping` and expects `self.intervals` to contain three interval objects.
- `astropy/visualization/interval.py`
  - `BaseInterval._process_values` is absent although all automatic interval classes call it.
  - `ZScaleInterval.get_limits` is absent.
  - Existing interval transformation logic establishes floating-point `out` requirements and clipping semantics.
- `astropy/visualization/stretch.py`
  - `_prepare` is absent although every stretch implementation calls it.
  - `CompositeStretch` is declared but has no implementation.
  - `CompositeTransform` currently supports only `values` and `clip`, so output-buffer behavior must be handled compatibly for stretches.
- Existing tests cover interval basics, ZScale expectations, stretch clipping/in-place behavior, and Lupton RGB behavior, but there is no dedicated basic RGB test module.

## Interfaces and compatibility constraints

1. Preserve the public signatures:
   - `RGBImageMapping(interval=ManualInterval(vmin=0, vmax=None), stretch=LinearStretch())`
   - `RGBImageMapping.make_rgb_image(image_r, image_g, image_b, output_dtype=np.uint8)`
   - Existing `make_rgb(...)` wrapper signature and filename behavior.
2. Keep `RGBImageMapping` compatible with `RGBImageMappingLupton`, especially its use of `self.intervals[i].get_limits(...)`.
3. Preserve existing interval and stretch public contracts outside the specified restoration.
4. Supported basic RGB output dtypes are exactly `float`, `np.float64`, and `np.uint8`; unsupported values raise `ValueError`.
5. Do not mutate source image arrays or introduce dependencies.

## Ordered implementation steps

### 1. Restore interval preprocessing

File: `astropy/visualization/interval.py`

Implement `BaseInterval._process_values(values)` to:

- Obtain data and masks through `get_data_and_mask`.
- Convert to an array and flatten it.
- Remove masked elements.
- Remove non-finite values.
- Return an independent one-dimensional numeric array suitable for `min`, `max`, percentile, and ZScale operations.

Retain existing behavior for manually specified limits where preprocessing is intentionally skipped.

Verification targets:

- Plain arrays, lists, 2-D arrays, NumPy masked arrays, and Astropy masked arrays.
- Returned values are one-dimensional, finite, and unmasked.
- Automatic intervals do not alter their inputs.

### 2. Restore `ZScaleInterval.get_limits`

File: `astropy/visualization/interval.py`

Implement the documented ZScale pipeline:

1. Preprocess values using `_process_values`.
2. Return sampled-data minimum and maximum when the available data is below the configured minimum-pixel threshold.
3. Sample at most `n_samples` values using the established deterministic/random behavior expected by existing tests.
4. Fit the sorted sampled data against pixel coordinates.
5. Apply iterative rejection using `krej`, `max_reject`, and `max_iterations`.
6. Reject unusable fits, excessive rejection, or insufficient surviving pixels.
7. Apply `contrast` to the fitted slope.
8. Fall back to sampled-data limits whenever the fitted interval is unusable.
9. Preserve expected handling of constant, small, masked, and non-finite data.

Verification targets:

- Existing ZScale numerical tests.
- Sampling count and parameter-specific behavior.
- Contrast changes the fitted limits.
- Rejection, minimum-pixel, and iteration controls affect the fit.
- Unusable fits return sampled-data limits.

### 3. Restore stretch preparation semantics

File: `astropy/visualization/stretch.py`

Implement `_prepare(values, clip, out)` as the common preparation path:

- Convert inputs to writable floating-point arrays.
- If `out` is absent, always return an independent writable result, leaving input data unchanged.
- If `out` is supplied, validate/use the caller’s writable floating output buffer according to existing transform conventions.
- Apply pre-transformation clipping only where the individual stretch expects it; preserve post-transformation clipping for classes such as `ContrastBiasStretch`.

Implement `CompositeStretch` so that:

- `stretch_1` executes before `stretch_2`.
- `clip` is propagated consistently.
- `out` is supported without mutating the caller’s input unexpectedly.
- Intermediate results remain writable and correctly typed.
- Inverse construction retains reverse transform order.

Verification targets:

- Existing stretch no-clip, clip, in-place, round-trip, and chaining tests.
- Explicit checks that no-`out` results are independent and writable.
- Explicit checks that supplied output buffers receive results.
- Composite ordering with distinct non-commutative transforms.

### 4. Restore `RGBImageMapping`

File: `astropy/visualization/basic_rgb.py`

Implement the constructor to:

- Store a single interval as three references to the same configured interval.
- Accept an array-like interval only when it has exactly three entries.
- Raise `ValueError` for invalid interval cardinality.
- Store one shared stretch object for all channels.
- Preserve the `self.intervals` structure required by `RGBImageMappingLupton`.

Implement `make_rgb_image` to:

1. Validate that all three channel shapes are identical; otherwise raise `ValueError`.
2. Select the corresponding interval for each channel.
3. Copy or calculate into independent floating arrays so input channels are preserved.
4. Obtain per-channel limits from the selected interval.
5. Normalize each channel against its limits with clipping to `[0, 1]`.
6. Apply the same configured stretch independently to each channel.
7. Assemble channels in RGB order with shape `image_shape + (3,)`.
8. For `float` and `np.float64`, return normalized floating values in `[0, 1]`.
9. For `np.uint8`, scale normalized values by 255 and quantize to the integer range `0..255`.
10. Raise `ValueError` for unsupported output dtypes.
11. Preserve the existing wrapper’s optional file output behavior.

Update `__all__` if necessary so the restored public class remains available through `astropy.visualization`.

Verification targets:

- Constructor defaults and method signature.
- Shared scalar interval and shared stretch identity/reuse.
- Exactly three per-channel intervals.
- Shape mismatch and invalid interval cardinality.
- RGB ordering and output shape.
- Floating normalization and uint8 scaling.
- Unsupported dtype rejection.
- Source-array immutability.
- Cropped/per-channel interval limit derivation.

### 5. Add focused regression coverage

Files:

- Add `astropy/visualization/tests/test_basic_rgb.py`.
- Extend `test_interval.py` for preprocessing and ZScale edge cases.
- Extend `test_stretch.py` for preparation and composite output-buffer semantics.

Tests should remain bounded to the approved requirements and should not alter unrelated visualization behavior.

## Risks and assumptions

- The exact upstream ZScale algorithm is not present in the checkout; implementation must follow the documented parameters and existing numerical tests without broadening the API.
- `RGBImageMappingLupton` is a compatibility consumer of `RGBImageMapping.intervals`; changing that representation would risk regressions.
- NumPy dtype identity and aliases require explicit validation so only the three approved output forms are accepted.
- Constant or degenerate intervals must preserve existing zero-normalization behavior rather than introduce divide-by-zero results.
- No production implementation or framework JSONL was modified during planning.

## Verification criteria

The implementation is ready for independent verification when:

- The existing visualization interval, stretch, and Lupton test suites pass.
- New basic RGB tests cover every Specification acceptance criterion.
- ZScale controls and sampled-limit fallback are independently exercised.
- Inputs remain byte-for-byte/value-for-value unchanged after mapping and stretching.
- No unsupported output dtype or invalid shape/cardinality is silently accepted.
- All changed files and tests remain under `/testbed`, with no external dependencies or URLs.
