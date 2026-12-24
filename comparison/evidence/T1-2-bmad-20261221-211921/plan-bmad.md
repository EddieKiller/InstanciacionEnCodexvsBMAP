---
title: 'Expose the Optional Secret on an MLflow Webhook Entity'
type: feature
ticket: ''
created: '2026-12-21'
status: built
baseline_revision: '5e046b2'
route: oneshot
route_source: auto
risk: low
review: quick
review_source: pinned
lenses_ran: [quick]
review_loop_iteration: 0
context: []
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** Directly constructed `Webhook` entities retain an optional secret internally but do not expose it through the required read-only interface.

**Approach:** Add a `secret` property returning the value retained by direct construction. Keep `from_proto` unchanged so protocol/REST-reconstructed entities continue to report `None` because the protocol representation omits the secret.

</frozen-after-approval>

## Code Map

- `mlflow/entities/webhook.py` -- `Webhook.__init__` already stores the constructor argument in `_secret`; `Webhook.from_proto` intentionally does not pass a secret, preserving the REST/protocol security boundary. Add the read-only property alongside the existing entity properties.
- `tests/entities/test_webhook.py` -- existing webhook entity tests cover proto round-tripping and secret omission from `repr`; extend coverage for direct access and protocol reconstruction.

## Implementation Notes

The implementation should expose `_secret` without adding secret serialization or changing `from_proto`/`to_proto` behavior.

## Verification

**Commands:**
- `pytest -q tests/entities/test_webhook.py` -- expected: all webhook entity tests pass.
