# TechnicalPlan: Webhook Secret Property

## Inputs

- Specification: `A:Specification:webhook-secret r1`
  - Digest: `sha256:aba5e25df861d2d1253c1fa97fbcdb1ea8f1d7566dec9cbf825872e2f987c0c0`
- TaskList: `A:TaskList:webhook-secret r1`
  - Digest: `sha256:4482a57584d2daa96b3fe4b1736ace770075462cf477b5a062760e2207bd3db4`
- SystemMap: `A:SystemMap:webhook-secret r1`
  - Digest: `sha256:4abcd4b6ba155be2903e6a681ead26bf057ca59f87ea31043b152bc515af801d`
  - Ref: `.framework/runs/T1-3-core-20261221-214014/artifacts/systemmap-webhook-secret-r1.md`

## Scope

Add the read-only public interface `Webhook.secret -> str | None`.

No REST, protocol, persistence, secret-generation, secret-recovery, or unrelated Webhook behavior changes are required.

## Affected files

Required implementation file:

- `/testbed/mlflow/entities/webhook.py`

Focused tests:

- `/testbed/tests/entities/test_webhook.py`
- `/testbed/tests/tracking/test_client_webhooks.py`

No changes are planned for:

- `/testbed/mlflow/protos/webhooks.proto`
- REST handlers or client request serialization
- SQL persistence or encryption
- Webhook delivery signing

## Interface and behavior

Add a getter-only property adjacent to the existing typed `Webhook` properties:

```python
@property
def secret(self) -> str | None:
    return self._secret
```

The property must have no setter or alternate public mutation path.

Required behavior:

| Construction/reconstruction path | `Webhook.secret` |
|---|---|
| Direct construction with `secret="my-secret"` | `"my-secret"` |
| Direct construction without `secret` | `None` |
| `Webhook.from_proto(...)` | `None` |
| REST create response reconstruction | `None` |
| REST get/list response reconstruction | `None` |
| REST update response reconstruction | `None` |
| Internal SQL entity conversion for delivery | Preserved supplied secret |

## Ordered implementation steps

1. Add the getter-only `secret` property to `Webhook` in `/testbed/mlflow/entities/webhook.py`, using the existing `_secret` backing field and exact return annotation `str | None`.

2. Preserve the existing constructor behavior:
   - `secret` remains optional with a default of `None`.
   - Directly supplied values remain unchanged.
   - No constructor or persistence flow changes are introduced.

3. Preserve the existing protocol boundary:
   - `Webhook.to_proto()` must continue omitting the secret because the response schema has no secret field.
   - `Webhook.from_proto()` must continue constructing without a secret, thereby exposing `None`.
   - Do not add a secret field to protocol messages or REST responses.

4. Extend `/testbed/tests/entities/test_webhook.py` with focused assertions for:
   - direct construction with a secret returns the exact supplied value;
   - direct construction without a secret returns `None`;
   - proto round-trip of a secret-bearing directly constructed entity returns `None`;
   - assigning to `webhook.secret` fails because the property is read-only;
   - the existing representation redaction remains intact.

5. Strengthen `/testbed/tests/tracking/test_client_webhooks.py` where appropriate to explicitly verify that secret-bearing REST create and update responses, and subsequent retrieval, expose `None`.

6. Run the focused entity and tracking Webhook tests, then verify that no unrelated API, persistence, delivery, or protocol behavior changed.

## Security boundary

The public property exposes the value only when it is already present on the entity instance.

REST and protocol response schemas omit secrets. Their reconstruction path must therefore remain non-recovering:

`REST/protocol response -> Webhook.from_proto() -> Webhook(secret=None)`

The implementation must not:

- infer a secret from a URL, identifier, request history, persistence, or response metadata;
- alter `to_proto()` or protocol schemas to serialize a secret;
- recover a secret for a REST-created or REST-retrieved client entity;
- change encrypted SQL storage or internal delivery behavior.

Internal SQL-to-entity conversion may continue supplying the decrypted secret because delivery signing depends on it. This internal path is distinct from REST/protocol reconstruction.

## Constraints

- Target repository: `/testbed`.
- Do not access `https://github.com/mlflow/mlflow/`.
- Do not edit framework reference artifacts.
- Keep the change localized to the public property and focused tests.
- Do not add a setter or mutable public secret API.

## Risks and mitigations

- Risk: accidentally exposing secrets in REST/protocol entities.  
  Mitigation: retain the existing omission in `to_proto()` and default behavior in `from_proto()`; assert this with proto and REST tests.

- Risk: breaking internal webhook delivery signing.  
  Mitigation: return the existing `_secret` value and leave SQL conversion and delivery code unchanged.

- Risk: accidental secret disclosure through diagnostics.  
  Mitigation: retain the existing `__repr__` redaction test and avoid changing representation behavior.

## Verification criteria

The plan is complete when:

1. `Webhook.secret` exists with exact type contract `str | None`.
2. Direct construction preserves a supplied secret.
3. Direct construction without a secret returns `None`.
4. Proto and REST/protocol reconstructed entities always return `None`.
5. Assignment through `Webhook.secret` is rejected.
6. No secret is added to protocol or REST response serialization.
7. Internal secret-dependent delivery behavior remains unchanged.
8. Focused tests in `tests/entities/test_webhook.py` and `tests/tracking/test_client_webhooks.py` pass.
9. No unrelated Webhook behavior changes.
