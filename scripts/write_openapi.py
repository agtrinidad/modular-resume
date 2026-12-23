"""Writes the API schema that the frontend types are generated from."""

import json
from pathlib import Path

from modular_resume.api.app import create_app

target = Path(__file__).resolve().parents[1] / "frontend" / "openapi.json"
target.write_text(json.dumps(create_app().openapi(), indent=1) + "\n", encoding="utf-8")
print(target)
