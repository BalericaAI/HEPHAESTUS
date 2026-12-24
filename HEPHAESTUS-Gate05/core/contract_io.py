"""Single strict JSON boundary. Never echo rejected input or unknown keys."""
import hashlib
import json
from typing import TypeVar
from pydantic import ValidationError
from schemas.common import Contract

T = TypeVar("T", bound=Contract)
MAX_BYTES = 512 * 1024
MAX_DEPTH = 32

class ContractRejected(ValueError):
    """Stable error code only, suitable for a redacted local diagnostic."""

def _pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ContractRejected("DUPLICATE_KEY")
        result[key] = value
    return result

def _constant(_):
    raise ContractRejected("NONFINITE_NUMBER")

def _depth(node, depth=0):
    if depth > MAX_DEPTH:
        raise ContractRejected("MAX_DEPTH")
    if isinstance(node, dict):
        for value in node.values():
            _depth(value, depth + 1)
    elif isinstance(node, list):
        for value in node:
            _depth(value, depth + 1)

def parse_contract(model: type[T], raw: bytes) -> T:
    """Machine wire format only: bounded UTF-8 JSON object, no repairs/coercion."""
    if not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_BYTES:
        raise ContractRejected("INPUT_SIZE")
    try:
        decoded = raw.decode("utf-8", errors="strict")
        parsed = json.loads(decoded, object_pairs_hook=_pairs, parse_constant=_constant)
        if not isinstance(parsed, dict):
            raise ContractRejected("EXPECTED_OBJECT")
        _depth(parsed)
        # Pydantic strict JSON mode accepts arrays for immutable tuples.
        return model.model_validate_json(raw, strict=True)
    except ContractRejected:
        raise
    except ValidationError:
        raise ContractRejected("SCHEMA_INVALID") from None
    except (ValueError, RecursionError, OverflowError):
        raise ContractRejected("INVALID_JSON") from None

def canonical_bytes(model: Contract) -> bytes:
    # HEPH JSON v1: deterministic local encoding, not a cross-language signing standard.
    validated = type(model).model_validate(model, strict=True)
    return json.dumps(validated.model_dump(mode="json"), sort_keys=True,
                      separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False).encode("ascii")

def digest(model: Contract) -> str:
    return hashlib.sha256(canonical_bytes(model)).hexdigest()
