# TaskList

## T1 — Restore RGBImageMapping interface

Traceability: Specification RGBImageMapping 1–2; BR-1, BR-2.

- Restore `RGBImageMapping.__init__` with the required interval and stretch defaults.
- Restore `make_rgb_image` with the required arguments and supported output dtype contract.
- Preserve the public class and method names under `/testbed/astropy/visualization/basic_rgb.py`.

Acceptance evidence:

- Constructor defaults match the Specification.
- The method accepts the three channel inputs and `output_dtype=np.uint8`.

## T2 — Restore interval selection and channel validation

Traceability: Specification RGBImageMapping 3–5; BR-3, BR-4.

- Implement reuse of one interval for all channels.
- Support an array-like interval only when it contains exactly three entries.
- Validate channel shape equality.
- Ensure invalid interval cardinality and shape mismatch use `ValueError`.

Acceptance evidence:

- Single-interval RGB conversion succeeds for all three channels.
- Three-entry interval conversion selects the corresponding entry per channel.
- Invalid interval cardinality and mismatched shapes are rejected.

## T3 — Restore per-channel mapping and output assembly

Traceability: Specification Per-channel mapping 3; RGBImageMapping 2; BR-4, BR-5.

- Derive limits independently for each channel through the selected interval.
- Normalize and clip each channel to `[0, 1]`.
- Apply the shared stretch to each channel.
- Preserve source channel contents.
- Assemble output in RGB channel order as `N x M x 3`.
- Produce supported floating output and `uint8` output with scaling and quantization.

Acceptance evidence:

- Output shape and channel order are correct.
- Floating results are normalized to `[0, 1]`.
- `uint8` results occupy the scaled `0..255` range.
- Source arrays are unchanged.
- Unsupported output dtype raises `ValueError`.

## T4 — Restore interval preprocessing and cropped interval support

Traceability: Specification Interval preprocessing and cropped interval behavior 6, 9; BR-6.

- Restore preprocessing that flattens interval data.
- Exclude non-finite and masked values.
- Restore the cropped interval behavior required by RGB mapping.
- Preserve normalized clipping and limit derivation semantics.

Acceptance evidence:

- Preprocessed data is one-dimensional, finite, and unmasked.
- Cropped interval mapping produces valid channel limits and normalized results.
- Input data is not mutated.

## T5 — Restore ZScaleInterval behavior

Traceability: Specification Interval preprocessing and cropped interval behavior 7–8; BR-7.

- Restore documented sampling behavior.
- Honor contrast, rejection, minimum-pixel, and iteration controls.
- Use sampled data limits when the ZScale fit is unusable.

Acceptance evidence:

- Each documented control affects behavior according to its contract.
- Usable fits produce ZScale-derived limits.
- Unusable fits fall back to sampled data limits.

## T6 — Restore stretch preparation semantics

Traceability: Specification Stretch behavior 10–12; BR-8.

- Restore `clip` handling.
- Restore `out` handling.
- Ensure calls without `out` return independent writable data.
- Restore composite stretch ordering and shared clipping/output semantics.

Acceptance evidence:

- Clip behavior is honored.
- Supplied output buffers are honored according to the existing contract.
- Results without `out` are writable and independent.
- Composite stretches apply transforms in the declared order.

## T7 — Verify bounded behavior

Traceability: All Specification acceptance criteria; BR-1 through BR-9.

- Verify constructor and conversion behavior.
- Verify interval cardinality, shape validation, per-channel mapping, output dtypes, and immutability.
- Verify preprocessing, cropped intervals, ZScale controls/fallback, stretch `clip`/`out`, and composite ordering.
- Confirm all work remains under `/testbed` and introduces no external dependency or URL.

Acceptance evidence:

- Every acceptance criterion in the Specification is demonstrably satisfied.
- No out-of-scope interface or architectural change is required.
