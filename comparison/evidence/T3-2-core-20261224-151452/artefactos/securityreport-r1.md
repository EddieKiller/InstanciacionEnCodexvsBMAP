# SecurityReport

Audited revision: `A:ChangeSet:T3-2-core-20261224-151452@r1`  
SHA-256: `4b9a05554ca674c4df2ac8a04a6c5213c4036142e028ae7ac38d999fa7f93397`

Functional evidence is PASS: 6 verifier tests passed; 197 visualization tests passed.

## Findings

### F-1 — Masked input values are exposed in RGB output

- Severity: Medium
- Evidence: `basic_rgb.py:53` converts inputs with `np.asarray`, discarding `MaskedArray` masks. With fixed interval limits, masked underlying values are processed normally.
- Impact: Invalid or intentionally hidden pixel values can appear in rendered output, compromising data-integrity and potentially exposing values that callers expected to remain masked.
- Mitigation: Preserve masks through RGB mapping and explicitly map masked pixels to a defined safe output, such as masked/NaN or a documented background value. Add regression tests for masked RGB channels.
- Status: Residual; not mitigated by the candidate.

### F-2 — Non-finite RGB output is possible

- Severity: Medium
- Evidence: `ZScaleInterval.get_limits` returns `(nan, nan)` for all-invalid input (`interval.py:330–332`). `BaseInterval.__call__` and `RGBImageMapping.make_rgb_image` then propagate NaNs; observed output was `[[[nan, nan, nan]]]`.
- Impact: The stated normalized-output invariant is violated. Downstream consumers may receive NaNs, and `uint8` conversion silently converts them to implementation-dependent zero-like values with a warning.
- Mitigation: Define and enforce all-invalid behavior; reject or replace non-finite normalized values before output conversion, and test both floating and `uint8` outputs.
- Status: Residual; not mitigated by the candidate.

### F-3 — Invalid ZScale configuration can cause avoidable failures

- Severity: Low
- Evidence: `ZScaleInterval.get_limits` divides by `n_samples` (`interval.py:334–336`) without validating zero; `contrast=0` also reaches division at line 367. `n_samples=0` raises `ZeroDivisionError`.
- Impact: Configuration supplied from an untrusted or externally controlled source can cause denial of service or noisy/unstable output.
- Mitigation: Validate constructor parameters (`n_samples > 0`, positive finite contrast, bounded iteration/sample controls) and raise clear `ValueError`s.
- Status: Residual; not mitigated by the candidate.

## Mitigated security-relevant controls

- Input shape mismatches and unsupported output dtypes are rejected.
- Built-in mapping paths do not mutate ordinary source arrays; stretch preparation creates independent writable arrays when no output buffer is supplied.
- Composite stretch output-buffer handling avoids the tested aliasing case.
- No dependency, configuration, network, authentication, authorization, secret-handling, or unsafe-command changes were introduced.
- The exact TestSuite and ExecutionTrace hashes match the supplied evidence.

## Residual risks

- Large caller-controlled arrays and ZScale sampling parameters can consume substantial CPU and memory.
- Custom interval or stretch objects remain trusted extension points and may mutate inputs or return non-finite/out-of-range data.

## S07/S08 blocker status

Blockers present: Yes. F-1 and F-2 affect input confidentiality/integrity and output safety. S07/S08 should remain pending until these findings are remediated and the exact revised ChangeSet is functionally reverified and re-audited.
