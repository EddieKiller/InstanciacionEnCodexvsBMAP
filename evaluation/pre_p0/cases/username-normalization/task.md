Normalize usernames consistently.

Preserve the public function `normalize_username(value: str)`. Remove leading
and trailing whitespace, collapse every internal run of whitespace (including
spaces, tabs, and newlines) to one ASCII space, and lowercase the result.
Preserve all non-whitespace characters and their order. Add focused tests for
ordinary spaces, tabs, newlines, mixed whitespace, and mixed case. Do not
change unrelated behavior.
