# Specification

## Objective

Restore the RGB mapping pipeline under `/testbed`, including `astropy/visualization/basic_rgb.py` functionality and the interval/stretch behavior required by it.

## Scope

In scope:

- `RGBImageMapping.__init__`
- `RGBImageMapping.make_rgb_image`
- Shared interval and stretch configuration
- Per-channel normalization, clipping, stretching, and stacking
- Interval preprocessing and cropped interval behavior
- `ZScaleInterval` sampling, contrast, rejection, minimum-pixel, iteration, and fallback behavior
- Stretch preparation, clipping, output handling, and composite stretch ordering
- Required supported input/output behavior under `/testbed`

Out of scope:

- Changes outside `/testbed`
- External URLs or new external dependencies
- Choosing or redesigning implementation architecture
- Unrelated visualization or image-processing behavior

## Functional requirements

### FR-1: RGB image mapping initialization

`RGBImageMapping.__init__` shall support `interval=ManualInterval(vmin=0, vmax=None)` and `stretch=LinearStretch()`. The configured interval and stretch shall be shared across all three RGB channels.

### FR-2: Input validation

`make_rgb_image(image_r, image_g, image_b, output_dtype=np.uint8)` shall require three channel inputs with identical shapes, raise `ValueError` when shapes differ, produce `N x M x 3` output for two-dimensional inputs, and accept `float`, `np.float64`, and `np.uint8` output types.

### FR-3: Interval configuration

The interval configuration shall support a single interval reused for all channels, or an array-like containing exactly three entries interpreted per channel. Other lengths shall be rejected.

### FR-4: Per-channel mapping

For each channel independently, mapping shall derive limits, normalize, clip to `[0, 1]`, apply the shared stretch, and avoid modifying source arrays.

### FR-5: RGB output conversion

Mapped channels shall be stacked in RGB order. Floating output remains normalized; `np.uint8` output scales to `[0, 255]` and quantizes consistently.

### FR-6: Interval preprocessing

Preprocessing shall return flattened, finite, unmasked data suitable for limit calculation without modifying the source.

### FR-7: Cropped interval/stretch support

The interval and stretch behavior required by the RGB pipeline shall support bounded/cropped processing while preserving clipping and output semantics.

### FR-8: ZScaleInterval behavior

`ZScaleInterval` shall honor sampling, contrast, rejection, minimum-pixel, and iteration controls. An unusable fit shall fall back to limits derived from sampled data.

### FR-9: Stretch preparation

Stretch preparation shall honor clipping and an optional output destination, and return independent writable data when no output destination is supplied.

### FR-10: Composite stretch

A composite stretch shall apply its two transforms in declared order and preserve clipping and output-destination semantics.

## Constraints and assumptions

- Implementation is limited to code under `/testbed`; no external URLs or dependencies may be introduced.
- Existing public interfaces and documented behavior must be preserved unless required above.
- Existing Astropy-compatible classes are the source of truth for names, signatures, and documented semantics.
- Supported floating output means explicitly accepted `float` and `np.float64`.
- Exact uint8 rounding follows existing/documented project behavior where available.
- Technical architecture is intentionally unspecified and must be selected later from repository evidence.

## Acceptance criteria

- Initialization works with the specified defaults, a single interval, and a three-entry interval collection; invalid collection lengths fail.
- Equal-shaped RGB inputs return RGB-last output; mismatched shapes fail.
- Float outputs are normalized and uint8 output spans the uint8 range as appropriate.
- Per-channel limits, clipping, shared stretch, and input non-mutation are correct.
- Interval preprocessing is flattened, finite, unmasked.
- ZScale controls and sampled-data fallback work.
- Stretch preparation and composite ordering preserve clipping/output semantics.
- Existing and hidden pytest coverage passes without changes outside `/testbed` or added dependencies.
