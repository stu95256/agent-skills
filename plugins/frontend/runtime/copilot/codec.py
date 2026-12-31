"""Strict JSON for provider files, worker events and ACP."""
import hashlib
import json
import math
from typing import Any


def unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def reject_constant(value: str) -> None:
    raise ValueError(f"non-JSON constant: {value}")


def finite_number(text: str) -> float:
    number = float(text)
    if not math.isfinite(number):
        raise ValueError("non-finite JSON number")
    return number


def load_object(text: str) -> dict[str, Any]:
    value = json.loads(text, object_pairs_hook=unique_object, parse_constant=reject_constant, parse_float=finite_number)
    if not isinstance(value, dict):
        raise ValueError("expected one JSON object")
    return value


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical_json(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")
