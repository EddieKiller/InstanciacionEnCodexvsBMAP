# TaskList

### T1. Inspect existing interfaces and documented behavior

Review current interval, stretch, and RGB mapping code under `/testbed` for signatures, supported types, and documented semantics. Traceability: FR-1–FR-10.

### T2. Restore RGBImageMapping initialization

Restore `__init__` with the required default `ManualInterval` and `LinearStretch`, preserving shared interval/stretch behavior. Traceability: FR-1, FR-3.

### T3. Implement RGB input and output contract

Restore `make_rgb_image` with supported dtypes, matching-shape validation, RGB-last stacking, and float/uint8 conversion. Traceability: FR-2, FR-5.

### T4. Implement per-channel mapping

Ensure each channel independently derives limits, normalizes, clips, stretches, and leaves sources unchanged. Traceability: FR-3, FR-4, FR-10.

### T5. Implement interval preprocessing

Restore flattening, finite-value filtering, unmasking, and non-mutating preprocessing. Traceability: FR-6.

### T6. Restore cropped interval/stretch behavior

Restore bounded/cropped support consumed by RGB mapping while maintaining clipping/output semantics. Traceability: FR-7, FR-9, FR-10.

### T7. Restore ZScaleInterval controls and fallback

Implement sampling, contrast, rejection, minimum-pixel, and iteration handling, with sampled-data fallback for unusable fits. Traceability: FR-8.

### T8. Restore stretch preparation semantics

Ensure clipping and optional output destinations are honored, with independent writable data when no destination is supplied. Traceability: FR-9.

### T9. Restore composite stretch ordering and semantics

Ensure both transforms run in order and propagate clipping/output behavior consistently. Traceability: FR-10.

### T10. Verify non-mutation and edge behavior

Cover input non-mutation, invalid interval lengths, shape mismatch, empty/masked/non-finite/sampled data, unusable ZScale fits, output writability, composite ordering, and float/uint8 ranges. Traceability: FR-2, FR-4, FR-5, FR-6, FR-8–FR-10.

### T11. Run repository verification

Run relevant pytest coverage and confirm all acceptance criteria without changes outside the requested scope or added dependencies. Traceability: constraints and acceptance criteria.
