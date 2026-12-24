"""Identifiers are created by deterministic trusted producers, not the LLM."""
from typing import Literal
from uuid import uuid4

def new_id(kind: Literal["req", "trace", "inv", "plan", "evt"]) -> str:
    if kind not in {"req", "trace", "inv", "plan", "evt"}:
        raise ValueError("invalid identifier kind")
    return f"{kind}-{uuid4().hex}"
