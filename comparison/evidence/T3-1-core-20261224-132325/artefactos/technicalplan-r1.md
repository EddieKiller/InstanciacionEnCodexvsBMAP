# TechnicalPlan

## Basis and evidence

Approved inputs:

- Specification r1: `/pilot/.framework/runs/T3-1-core-20261224-132325/artifacts/specification-r1.md`, SHA-256 `8ab2091ddb47c6247c5cb438dfe7cbc07061825b933aef0c71322d90cee00125`
- TaskList r1: `/pilot/.framework/runs/T3-1-core-20261224-132325/artifacts/tasklist-r1.md`, SHA-256 `72e796ff5da7a4821ac20f6e85d09f7c64257eaef29c4451494cc130e4606f2c`
- Codebase artifact: `A:Codebase:T3-1-core-20261224-132325 r1`

No SystemMap artifact was supplied. Repository inspection provides sufficient bounded evidence; no SystemMap is inferred or attributed.

## Components affected

- `astropy/visualization/basic_rgb.py`: `RGBImageMapping`, `make_rgb`, RGB validation, per-channel mapping, stacking, and output conversion.
- `astropy/visualization/interval.py`: `BaseInterval` preprocessing/transformation and `ZScaleInterval`.
- `astropy/visualization/stretch.py`: stretch preparation and composite stretch output/order semantics.
- Existing visualization tests, with focused additions for specified edge cases.

`lupton_rgb.py` depends on `RGBImageMapping`, including `self.intervals`, `self.stretch`, and the base `make_rgb_image` contract. Its behavior must remain compatible.

## Interfaces and data flow

1. `RGBImageMapping.__init__` accepts one `BaseInterval` or an array-like of exactly three intervals.
2. A single interval is retained as the shared interval for all channels; a three-entry collection is normalized to per-channel access.
3. `make_rgb_image` converts channel inputs to arrays, validates identical shapes, and delegates to the mapping pipeline.
4. Each channel computes limits, normalizes, clips to `[0, 1]`, applies the configured stretch with clipping, and remains independent of the source.
5. Channels are stacked in `(N, M, 3)` RGB order.
6. Float output remains normalized; `np.uint8` output scales by 255 and applies established quantization.
7. `RGBImageMappingLupton` continues to override mapping while consuming normalized intervals and common output conversion.

## Ordered implementation steps

1. Restore `RGBImageMapping.__init__` defaults, interval collection validation, shared interval/stretch invariants, and compatibility with Lupton subclasses.
2. Restore the base RGB pipeline: shape validation, independent floating working arrays, normalize/clip/stretch/stack, supported dtype validation, and float/uint8 conversion.
3. Restore `BaseInterval._process_values`: masked-array extraction, flattening, finite filtering, independent usable data, and existing empty-data behavior.
4. Restore interval transformation semantics for integer/floating inputs, clipping, floating `out`, constant ranges, and writable output.
5. Restore `ZScaleInterval.get_limits`: configured sampling, contrast, rejection, minimum-pixel, sigma, and iteration controls, with sampled-data fallback for unusable or over-rejected fits and invalid/small inputs.
6. Restore stretch preparation: writable floating working arrays without `out`, clipping semantics, and supplied destination behavior without source mutation.
7. Restore composite stretch ordering, clipping propagation, output destinations, and existing composition/inverse behavior.
8. Add focused tests for initialization, interval counts, shape/output contracts, channel mapping/non-mutation, interval filtering, ZScale controls/fallback, stretch destinations, and composite semantics.
9. Run relevant visualization tests and applicable repository pytest coverage; confirm no out-of-scope changes or new dependencies.

## Compatibility constraints

- Preserve public names, signatures, defaults, and documented behavior.
- Do not alter Lupton-specific algorithms.
- Keep output dtypes limited to `float`, `np.float64`, and `np.uint8`.
- Maintain RGB order and `(N, M, 3)` output.
- Avoid caller-array mutation; add no dependencies or framework changes.

## Risks and assumptions

- Current files contain deliberate gaps in RGB methods, interval preprocessing/ZScale logic, and stretch preparation.
- `lupton_rgb.py` requires a compatible three-entry interval representation.
- Composite output may require a `CompositeStretch` override rather than changing the broader transform contract.
- Exact uint8 rounding must follow existing behavior; hidden tests may distinguish truncation from rounding.
- Empty/all-invalid data behavior follows established interval conventions where approved artifacts are silent.
