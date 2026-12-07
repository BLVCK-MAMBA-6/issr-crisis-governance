"""Export Pydantic contracts as inspectable JSON Schema without new dependencies."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.schema import DecisionRecord, Policy, Post


def main() -> None:
    """Write schemas; include the input's model-level exclusive-score rule."""
    for name, model in [("audit_record", DecisionRecord), ("post", Post), ("policy", Policy)]:
        schema = model.model_json_schema()
        if model is Post:
            schema["oneOf"] = [
                {"required": ["primary_logit"], "properties": {"primary_logit": {"type": "number"}, "primary_prob": {"type": "null"}}},
                {"required": ["primary_prob"], "properties": {"primary_prob": {"type": "number"}, "primary_logit": {"type": "null"}}},
            ]
        (ROOT/"docs"/f"{name}.schema.json").write_text(json.dumps(schema, indent=2)+"\n", encoding="utf-8")


if __name__ == "__main__":
    main()
