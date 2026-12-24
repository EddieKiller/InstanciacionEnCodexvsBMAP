# TestSuite: Webhook Secret Property

## Identity

- Revision: `1`
- Specification: `A:Specification:webhook-secret` revision `1`, `sha256:aba5e25df861d2d1253c1fa97fbcdb1ea8f1d7566dec9cbf825872e2f987c0c0`
- ChangeSet: `A:ChangeSet:webhook-secret` revision `1`, `sha256:96a58f77787097f43673885261250988883b64f0abfdbd5b74c9eb48add3a81f`
- ChangeSet base SHA: `6217a70b21b2949810f22caa29a0a19e22d02bb2`
- Verifier-created test: `/tmp/test_webhook_secret_verifier.py` (isolated; no repository test files modified)

## Scope and selected tests

1. `python -m pytest -q tests/entities/test_webhook.py`
   - Existing entity tests: direct construction, protocol conversion, repr/security, and unrelated Webhook entity behavior.
2. `python -m pytest -q /tmp/test_webhook_secret_verifier.py`
   - Direct construction with and without a secret.
   - Read-only property assignment rejection.
   - `to_proto()` schema/serialized-byte secret absence and `from_proto()` reconstruction returning `None`.
3. `python -m pytest -q tests/tracking/test_client_webhooks.py`
   - Existing REST/client integration coverage, including create with a secret and retrieval with `secret is None`.
   - This command is part of the exact suite but is expected to be environment-blocked if socket creation is denied.

## Coverage mapping

- Direct supplied secret: existing `test_webhook_proto_conversion`, existing `test_webhook_no_secret_in_repr`, verifier `test_direct_secret_and_absent_secret`.
- Direct absent secret: verifier `test_direct_secret_and_absent_secret`.
- Protocol/REST reconstruction: existing `test_webhook_proto_conversion`, verifier `test_protocol_serialization_and_reconstruction_are_secret_free`; REST store statically routes responses through `Webhook.from_proto`, and selected tracking tests exercise the live route when sockets are available.
- Read-only property: verifier `test_secret_is_read_only`.
- Secret-free protocol serialization: verifier `test_protocol_serialization_and_reconstruction_are_secret_free`, existing `test_webhook_no_secret_in_repr`.
- Internal behavior: all existing entity tests and selected tracking tests.

## Constraints

- No forbidden upstream URL was accessed.
- Production code and implementer-owned tests were not modified by the Verifier.
