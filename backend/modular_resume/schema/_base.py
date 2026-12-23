"""The base every shared model builds on."""

from __future__ import annotations

from uuid import uuid4

from pydantic import BaseModel, ConfigDict


def new_id() -> str:
    return uuid4().hex


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid")
