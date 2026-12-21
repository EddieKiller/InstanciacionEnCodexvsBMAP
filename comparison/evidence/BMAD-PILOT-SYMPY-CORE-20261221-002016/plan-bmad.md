---
title: 'Approximate comparison and DomainMatrix inversion helpers'
type: feature
ticket: ''
created: '2026-12-21'
status: built
baseline_revision: '458a54a'
route: oneshot
route_source: auto
risk: medium
review: quick
review_source: pinned
lenses_ran: []
review_loop_iteration: 0
context: []
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** The requested recursive approximate comparison and DomainMatrix low-level operations are absent or incomplete in the prepared SymPy subset.

**Approach:** Implement the specified public helpers by composing existing DDM/SDM conversion and arithmetic primitives, while preserving domains, shapes, representations, in-place behavior, and the established matrix exceptions.

</frozen-after-approval>

## Code Map

- `sympy/core/numbers.py` -- numeric primitives and existing `comp` helper; add `all_close` near numeric comparison utilities.
- `sympy/polys/matrices/domainmatrix.py` -- DomainMatrix operator and conversion surface; implement requested wrappers using `rep` methods and existing solve/determinant primitives.
- `sympy/polys/matrices/dense.py` -- low-level list-of-lists algorithms and matrix exceptions; add `ddm_iinv` with output-list replacement semantics.
- `sympy/polys/matrices/ddm.py` -- imports and DDM delegation; ensure required dense helpers used by existing DDM methods are available without changing unrelated APIs.

## Implementation Notes

Oneshot route: this is a focused compatibility implementation. Existing lower-level representations are reused rather than introducing a parallel matrix implementation; only missing dependencies needed by the requested interfaces will be repaired.

Implemented recursive expression/container matching, representation-preserving DomainMatrix helpers, fraction-free adjugate construction, and in-place Gauss-Jordan inversion. The prepared repository's broad suites also expose unrelated pre-existing missing symbols; focused contract checks pass.

## Review Triage Log

- No review subagent was available in this session; manual diff and contract review found no in-scope findings.

## Verification

**Commands:**
- `python -m pytest sympy/core/tests/test_numbers.py sympy/polys/matrices/tests -q` -- expected: targeted comparison and matrix tests pass.
- `python -m pytest -q` -- expected: no regressions in the prepared repository.
