# TaskList

## T1 — Establish the bounded behavior baseline

Review existing RGB mapping, interval, stretch, and relevant test interfaces in `/testbed`; identify missing or broken behavior while preserving scope. Traceability: FR-1–FR-10.

## T2 — Restore RGB mapping configuration

Implement required defaults, single shared interval reuse, exactly-three validation for interval collections, and shared stretch behavior. Traceability: FR-1, FR-10.

## T3 — Restore RGB conversion validation and per-channel mapping

Implement identical-shape validation, per-channel limit derivation, normalization, `[0,1]` clipping, shared stretch application, and input preservation. Traceability: FR-2, FR-3, FR-5.

## T4 — Restore output dtype conversion

Implement `float`, `np.float64`, and `np.uint8`, invalid dtype `ValueError`, and uint8 scaling/quantization. Traceability: FR-4, FR-10.

## T5 — Restore interval preprocessing

Ensure interval data is flattened, finite, unmasked, independent of source input. Traceability: FR-6.

## T6 — Restore ZScaleInterval controls and fallback

Honor sampling, contrast, rejection, minimum-pixel, and iteration controls, with sampled-data-limit fallback for unusable fits. Traceability: FR-7.

## T7 — Restore stretch preparation semantics

Honor `clip` and `out`; with no `out`, return independent writable data without unintended aliasing or mutation. Traceability: FR-8.

## T8 — Restore composite stretch semantics

Apply transforms in declared order and preserve clipping and supplied/omitted output semantics. Traceability: FR-9.

## T9 — Add or update focused verification coverage

Cover defaults, interval reuse/length validation, shape validation, mapping, immutability, dtypes, uint8 quantization, interval preprocessing, ZScale controls/fallback, stretch semantics, and composite ordering. Traceability: FR-1–FR-10 and all acceptance criteria.

## T10 — Run relevant repository verification

Execute focused and relevant existing RGB/interval/stretch tests; resolve in-scope failures and report anything unresolved. Traceability: FR-1–FR-10, constraints, acceptance criteria.
