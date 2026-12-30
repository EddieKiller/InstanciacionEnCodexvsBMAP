# Specification

## Outcome

Restore the RGB mapping pipeline in `/testbed`, centered on `astropy/visualization/basic_rgb.py`, including `RGBImageMapping.__init__`, `make_rgb_image`, cropped interval/stretch support, and the documented behavior required by the supplied interface.

## Scope

In scope:

- `RGBImageMapping.__init__`
- `make_rgb_image`
- Cropped interval and stretch support used by RGB mapping
- Per-channel normalization, clipping, stretching, and output conversion
- Required validation and error behavior
- Z-scale interval sampling, fitting, rejection, and fallback behavior
- Stretch preparation and composite stretch behavior

Out of scope:

- Unrelated features or refactoring
- Changes outside the repository requirements needed for this pipeline
- Access to the forbidden GitHub URL
- New public features not required below
- Framework publication or code changes by this decomposition

## Functional requirements

### FR-1: RGB mapping configuration

`RGBImageMapping.__init__` shall accept `interval`, defaulting to `ManualInterval(vmin=0, vmax=None)`, and `stretch`, defaulting to `LinearStretch()`.

The configured interval and stretch shall be shared across all three RGB channels. A single interval object is reused for all channels; an array-like collection must contain exactly three interval entries, otherwise validation fails.

### FR-2: RGB input validation

RGB conversion shall require three channel arrays with identical shapes. Shape mismatches shall raise the required shape-related error.

### FR-3: Per-channel mapping

For each channel, conversion derives limits through the configured interval, normalizes values, clips normalized values to `[0, 1]`, and applies the configured shared stretch. Input arrays shall not be modified in place.

### FR-4: Output dtype behavior

`make_rgb_image` shall support Python `float`, `np.float64`, and `np.uint8`; unsupported output dtypes raise `ValueError`. Floating output contains stretched normalized values. `np.uint8` output scales and quantizes normalized values to the uint8 range.

### FR-5: RGB output shape

The returned RGB image preserves the input channel shape and adds a final dimension of length three.

### FR-6: Interval preprocessing

Interval preprocessing produces flattened, finite, unmasked data without modifying the source input.

### FR-7: ZScaleInterval behavior

`ZScaleInterval` honors sampling, contrast, rejection, minimum-pixel, and iteration controls. When its fit is unusable, it falls back to limits derived from sampled data.

### FR-8: Stretch preparation

Stretch preparation honors `clip` and `out`. Without `out`, it returns independent writable data and does not unintentionally alias or mutate input.

### FR-9: Composite stretch

A composite stretch applies its two transforms in declared order and preserves the same clipping and output-array semantics as individual stretch preparation.

### FR-10: Interface compatibility

The implementation matches the supplied interface, including `RGBImageMapping(interval=ManualInterval(vmin=0,vmax=None), stretch=LinearStretch())`, `make_rgb_image(..., output_dtype=np.uint8)`, supported output dtypes, required shape errors, and `ValueError` for invalid output dtypes.

## Constraints and assumptions

- Scope is limited to `/testbed` and the explicitly required behavior; preserve compatible behavior elsewhere.
- Do not access the forbidden GitHub URL or invent unrelated functionality.
- The configured stretch is shared across channels and a single interval object is reused across channels.
- Existing repository interfaces and tests are authoritative where not contradicted by this request.
- Python `float` and `np.float64` are accepted dtype requests; uint8 scale/quantize follows the repository convention.

## Acceptance criteria

- Defaults, interval reuse, three-entry interval collections, and invalid collection lengths behave as specified.
- Same-shaped inputs produce an `NxMx3`-style result; mismatches fail correctly.
- Channels are independently limited, normalized, clipped, stretched, and inputs remain unchanged.
- `float`, `np.float64`, and `np.uint8` outputs work; invalid dtypes raise `ValueError`; uint8 is scaled and quantized.
- Interval data is flattened finite unmasked data.
- Z-scale controls and sampled-data fallback work.
- Stretch `clip`/`out`, independent writable output, and composite transform order work.
- Relevant focused and existing tests pass without unrelated changes.
