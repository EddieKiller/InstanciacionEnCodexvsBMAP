# TechnicalPlan

## Basis and scope

- Approved Specification: `A:Specification:T3-2-core-20261224-132433`, revision 1, SHA-256 `c059d7eb2501a40be5eede985eb24e2b6019117425c4add22f821993dd2c0542`.
- Inherited TaskList: `A:TaskList:T3-2-core-20261224-132433`, revision 1, SHA-256 `f7660b61d8dc029899d92dee6b4704e1bb4bbb802cfefd419c01a1d8ade4a971`.
- No Explorer-produced SystemMap was supplied. Direct repository evidence is sufficient for this bounded change.

## Affected components

- `astropy/visualization/basic_rgb.py`: restore `RGBImageMapping`; preserve `make_rgb` delegation and supported output formats.
- `astropy/visualization/interval.py`: restore `BaseInterval._process_values` and `ZScaleInterval.get_limits`.
- `astropy/visualization/stretch.py`: restore the absent `_prepare` helper.
- `astropy/visualization/transform.py`: add only the required `out` propagation for `CompositeTransform.__call__`.
- `astropy/visualization/lupton_rgb.py`: preserve subclass compatibility with `self.intervals` and `self.stretch`.

## Interfaces and data flow

`RGBImageMapping.__init__` detects a single `BaseInterval` versus array-like input, expands one interval to three entries, requires exactly three entries otherwise, and stores the supplied stretch instance for all channels. `make_rgb_image` validates equal shapes, maps each channel with its interval and the shared stretch, stacks `(N, M, 3)`, returns normalized `float`/`np.float64`, scales and quantizes `np.uint8`, and rejects unsupported dtypes.

`BaseInterval._process_values` uses `get_data_and_mask`, flattens data, removes masked entries and non-finite values, and returns finite unmasked values. `ZScaleInterval.get_limits` samples according to `n_samples`, preserves sampled min/max as fallback, performs documented fitting and iterative rejection using `contrast`, `max_reject`, `min_npixels`, `krej`, and `max_iterations`, and falls back when the fit is unusable.

`stretch._prepare` creates floating working data, copies when `out` is omitted, validates supplied floating `out`, honors clipping, and preserves existing non-floating-output errors. Composite stretch applies transforms in order, propagates `clip`, avoids input mutation, and writes correctly to supplied `out`.

## Ordered implementation steps

1. Identify or add focused tests for all specified behaviors.
2. Restore `_prepare` in `stretch.py` with independent no-`out`, clipping, validation, and supplied-`out` behavior.
3. Restore `BaseInterval._process_values` and verify masked, non-finite, multidimensional, and list inputs.
4. Restore `ZScaleInterval.get_limits` sampling, fit, rejection, fallback, and controls.
5. Restore `RGBImageMapping.__init__`, one-interval expansion, and exact-three validation.
6. Restore RGB channel mapping and output conversion without mutating inputs.
7. Extend the composition path for ordered transforms and `out` semantics without unrelated changes.
8. Run focused visualization tests covering RGB, intervals, ZScale, stretches, and Lupton compatibility.
9. Run the broader repository-local visualization suite without network-dependent tests.

## Compatibility constraints

- Preserve public signatures and defaults.
- Preserve `RGBImageMappingLupton` behavior and `self.intervals`/`self.stretch`.
- Preserve existing exception types except where `ValueError` is specified.
- Do not mutate caller-owned arrays or add dependencies/network access.
- Preserve red, green, blue ordering; normalized float output; and uint8 `[0,255]` output.

## Verification criteria

- Single intervals are reused; exactly three entries are accepted; other lengths fail.
- Shared stretch identity is preserved.
- Equal shapes produce `(N, M, 3)`; mismatches fail.
- Per-channel mapping is independent and inputs remain unchanged.
- Float outputs normalize; uint8 outputs scale/quantize; unsupported dtypes fail.
- Preprocessing returns one-dimensional finite unmasked data.
- ZScale controls and sampled fallback work as documented.
- Stretch and composite calls honor clipping, output arrays, ordering, writability, and independence.
- Existing interval, stretch, and Lupton tests pass locally without network access.

## Risks and assumptions

- Empty method bodies indicate restoration of documented behavior; current tests and docs govern details.
- `transform.py` may need a minimal backward-compatible `out` adjustment.
- Empty/invalid interval data must follow existing interval conventions.
- Lupton compatibility is a blocker if restored base state is inconsistent.

## Required versus optional changes

Required: restore RGB mapping, interval preprocessing, ZScale fitting/fallback, stretch preparation, composite ordering/output semantics, focused regression tests, and local verification.

Optional: no public API additions, unrelated refactoring, or documentation changes unless tests expose a contradiction.
