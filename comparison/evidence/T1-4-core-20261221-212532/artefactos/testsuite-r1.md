# TestSuite

- revision: 1
- exact Specification: `A:Specification:T1-4-core-20261221-212532` revision 1
- exact ChangeSet: `A:ChangeSet:T1-4-core-20261221-212532` revision 1

## Executed tests

```text
pytest -q tests/entities/test_webhook.py
```

## Focused assertions

- Direct secret returns exactly the supplied value.
- Missing direct secret returns `None`.
- Protocol round-trip omits the secret.
- Reconstructed entities return `None`, including after secret-bearing construction.
- `secret` is read-only.
- Annotation is `str | None`.
- Required documentation is present.
- Secret is absent from `repr`.
- `git diff --check` passes.
