from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker


class SchemaSet:
    def __init__(self, schema_dir: str | Path) -> None:
        self.schema_dir=Path(schema_dir)

    def validate(self, name: str, instance: Any) -> None:
        schema=json.loads((self.schema_dir/name).read_text(encoding="utf-8"))
        errors=sorted(Draft202012Validator(schema,format_checker=FormatChecker()).iter_errors(instance),
                      key=lambda e:list(e.path))
        if errors:
            raise ValueError("; ".join(f"{'/'.join(map(str,e.path)) or '<root>'}: {e.message}" for e in errors))
