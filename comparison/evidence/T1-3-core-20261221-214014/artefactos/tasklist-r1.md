## TaskList

1. **Add the public Webhook secret contract**  
   Introduce the read-only `Webhook.secret` property in `/testbed/mlflow/entities/webhook.py` with the exact return contract `str | None`.  
   Traceability: Specification—Functional requirements 1, 6; Acceptance criteria 1 and 6.

2. **Preserve directly supplied secrets**  
   Ensure direct `Webhook` construction with a secret makes `Webhook.secret` return the exact supplied value.  
   Traceability: Specification—Functional requirement 2; Acceptance criterion 2.

3. **Handle absent secrets**  
   Ensure direct construction without a secret makes `Webhook.secret` return `None`.  
   Traceability: Specification—Functional requirement 3; Acceptance criterion 3.

4. **Enforce response-reconstruction secrecy**  
   Ensure Webhooks reconstructed from REST/protocol responses expose `None`, including when the originating create request supplied a secret. Do not invent or recover a value.  
   Traceability: Specification—Functional requirements 4 and 5; Acceptance criterion 4.

5. **Verify the bounded behavior**  
   Add or update focused tests covering direct construction with and without a secret, response reconstruction after a secret-bearing create request, and read-only access.  
   Traceability: Specification—Acceptance criteria 1–6.

6. **Confirm scope and regression safety**  
   Run the relevant focused tests and verify that no unrelated Webhook behavior or out-of-scope API behavior changes. Do not access the forbidden URL.  
   Traceability: Specification—Scope, Constraints, and Acceptance criteria 5–6.

