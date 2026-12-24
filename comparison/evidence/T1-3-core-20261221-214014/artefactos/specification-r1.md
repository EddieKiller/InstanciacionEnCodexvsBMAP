## Specification

### Objective

Expose a read-only `Webhook.secret` property in `/testbed/mlflow/entities/webhook.py`.

### Functional requirements

1. `Webhook` SHALL expose the exact interface:

   `secret -> str | None`

2. For a `Webhook` created directly with a secret, `Webhook.secret` SHALL return the supplied secret value.

3. For a `Webhook` created directly without a secret, `Webhook.secret` SHALL return `None`.

4. For a `Webhook` reconstructed from REST or protocol responses, `Webhook.secret` SHALL return `None`, even when the originating create request supplied a secret.

5. The behavior SHALL not invent, infer, recover, or otherwise expose secrets omitted from REST/protocol responses.

6. The property SHALL be read-only.

### Scope

- In scope: the `Webhook.secret` public property and its documented behavior for direct construction and REST/protocol reconstruction.
- In scope: tests or documentation necessary to verify the stated behavior.
- Out of scope: REST/API changes, persistence changes, secret recovery, secret generation, URL access, and unrelated Webhook behavior.

### Constraints

- Target repository: `/testbed`.
- The forbidden URL `https://github.com/mlflow/mlflow/` SHALL NOT be accessed.
- No implementation architecture is prescribed by this specification.

### Assumptions

- Existing `Webhook` construction and REST/protocol reconstruction paths remain otherwise unchanged.
- A missing secret is represented publicly as `None`.
- Existing project conventions define the appropriate test location and documentation style.

### Acceptance criteria

- `Webhook.secret` exists with the exact public type contract `str | None`.
- Direct construction with a secret returns that exact supplied value.
- Direct construction without a secret returns `None`.
- Reconstruction from a REST/protocol response returns `None`, regardless of any secret used by an earlier create request.
- No test or implementation behavior invents or recovers an omitted secret.
- The property cannot be used to assign or mutate the secret through the public property.
- Relevant tests pass, and no unrelated behavior is changed.

