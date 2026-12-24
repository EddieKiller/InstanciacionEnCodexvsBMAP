# ChangeSet r1

- Base SHA: `729946cf84bf378885e26603cb89d8b6a929a5fc`
- Logical producer: Implementer `01a29e38-1f5e-73b2-9b71-e0e32ad6ad1e`
- Changed paths:
  - `pandas/core/common.py`
  - `pandas/core/groupby/groupby.py`
  - `pandas/core/sample.py`
- Diff summary: 145 insertions, 2 deletions.
- Tests modified: none.
- Framework publication files: untouched.

## Implementation summary

- Added `GroupBy.sample` with empty-object early return, independent per-group sampling, group-order preservation, positional selection, weight handling and validation, and one advancing random state.
- Restored the sampling helpers required by `NDFrame.sample`.
- Restored `common.random_state` support for the approved random-state forms.

## Reconstruction

The candidate is reconstructible from the declared base SHA and the working-tree diff for the three changed paths:

```text
git diff 729946cf84bf378885e26603cb89d8b6a929a5fc -- pandas/core/common.py pandas/core/groupby/groupby.py pandas/core/sample.py
```

## Implementer verification report

- `207 passed, 1 xfailed`
- Focused GroupBy acceptance checks passed.
- Python compilation passed.
- `git diff --check` passed.
- Limitation: none identified within the approved scope.
