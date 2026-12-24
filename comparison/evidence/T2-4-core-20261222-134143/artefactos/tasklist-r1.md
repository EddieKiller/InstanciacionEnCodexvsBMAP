# TaskList

## T1 — Define the requested callable behavior

Document and verify the required `GroupBy.sample` inputs, defaults, return behavior, validation order, and supported random-state types.

Traceability: Specification Outcome; Functional requirements 5–7, 15–16; Acceptance criteria 1, 4, 9.

## T2 — Implement empty-input short circuit

Ensure an empty selected object with the correct `Series`/`DataFrame` type and labels is returned before validating `n`, `frac`, `replace`, `weights`, or `random_state`.

Traceability: Functional requirement 5; Acceptance criterion 4.

## T3 — Implement per-group sample sizing and validation

Support default `n=1`, mutual exclusion of `n` and `frac`, nonnegative values, `n`/`frac` sizing semantics, replacement limits, and the `frac > 1` replacement requirement.

Traceability: Functional requirements 6–11; Acceptance criteria 1 and 5.

## T4 — Implement weight handling and validation

Support aligned list-like and `Series` weights, convert `NaN` weights to zero, and reject infinities, negative values, zero effective group sums, and invalid no-replacement probability/population requests.

Traceability: Functional requirements 12–14; Acceptance criterion 6.

## T5 — Implement random-state handling

Accept integer, `ndarray`, `BitGenerator`, `RandomState`, `Generator`, and `None`; reject lists; and maintain one advancing random-state sequence across all groups.

Traceability: Functional requirements 15–17; Acceptance criterion 7.

## T6 — Preserve result identity and ordering

Ensure independently sampled groups are combined in group iteration order while retaining original index labels and preserving `Series` versus `DataFrame` output type.

Traceability: Functional requirements 1–4; Acceptance criterion 2.

## T7 — Add or update focused behavioral coverage

Cover empty-input validation order, defaults, parameter exclusivity, sizing and replacement, weights, invalid-weight cases, random-state types and advancement, ordering, labels, and result types.

Traceability: All Functional requirements; all Acceptance criteria.

## T8 — Verify scope and repository constraints

Confirm that all changes are under `/testbed`, the exact callable interface remains usable, and no forbidden pandas GitHub URL is accessed.

Traceability: Functional requirements 18–19; Acceptance criteria 8–9.

