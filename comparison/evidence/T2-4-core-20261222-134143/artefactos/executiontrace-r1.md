# ExecutionTrace

Specification: `A:Specification:T2-4-core-20261222-134143:r1` (sha256:d2678a93...b18459e)
ChangeSet: `A:ChangeSet:T2-4-core-20261222-134143:r1` (sha256:ca0cfe10...39795af), base SHA `729946cf84bf378885e26603cb89d8b6a929a5fc`
TestSuite: `A:TestSuite:T2-4-core-20261222-134143:r1` (sha256:5b73524c16c8c51388c971e3beddf5b3362b377d893d4e28f58dfd6f5708fc9b)

1. `git diff ... | diff -u changeset-r1.patch -` — exit 0; checkout exactly matches ChangeSet.
2. `git apply --reverse --check changeset-r1.patch` — exit 0.
3. `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest -q /tmp/verify_groupby_sample.py` — exit 0; `26 passed in 0.66s`.

Result: PASS. The suite covers grouping/order, result types, duplicate indexes, empty short-circuiting, sizing/replacement, weights and validation, random-state types, and shared random-state advancement.

Existing frame sampling tests were attempted but failed in unchanged `pandas/core/generic.py:5962` due an environment `typing.overload` `NotImplementedError`; this was unrelated and excluded from the verdict.
