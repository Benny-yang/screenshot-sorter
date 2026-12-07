"""Validate the model's JSON answer into a Recognition."""

import json
from dataclasses import dataclass, field

from sorter.categories import (
    CATEGORY_BY_CODE,
    FALLBACK_CATEGORY_CODE,
    NAMED_CATEGORY_CODES,
    Category,
)

class InvalidModelResponse(ValueError):
    """The model's answer is not usable JSON for our schema."""


@dataclass(frozen=True)
class Recognition:
    category: str
    fields: dict[str, str]
    is_confident: bool
    is_deletable: bool = False
    delete_reason: str = ""
    error: str = field(default="")


def parse_model_response(raw_text: str) -> Recognition:
    payload = _load_json_object(raw_text)

    category_code = payload.get("category")
    category = CATEGORY_BY_CODE.get(category_code) if isinstance(category_code, str) else None
    if category is None:
        raise InvalidModelResponse(f"unknown category: {category_code!r}")

    raw_fields = payload.get("fields") or {}
    if not isinstance(raw_fields, dict):
        raise InvalidModelResponse(f"fields must be an object, got {type(raw_fields).__name__}")

    fields = {spec.key: _normalise_value(raw_fields.get(spec.key)) for spec in category.fields}
    is_deletable, delete_reason = _decide_deletable(category, fields, payload)
    return Recognition(
        category=category.code,
        fields=fields,
        is_confident=payload.get("is_confident") is True,
        is_deletable=is_deletable,
        delete_reason=delete_reason,
    )


def _decide_deletable(category: Category, fields: dict[str, str], payload: dict) -> tuple[bool, str]:
    """Named content is deletable once its name is in the list; otherwise trust the model."""
    if category.code in NAMED_CATEGORY_CODES:
        has_name = bool(fields[category.fields[0].key])
        return (True, f"已記到「{category.label}」清單") if has_name else (False, "")
    if payload.get("is_deletable") is True:
        return True, _normalise_value(payload.get("delete_reason"))
    return False, ""


def fallback_recognition(reason: str) -> Recognition:
    """Result used when an image could not be recognised; it lands in the review section."""
    category = CATEGORY_BY_CODE[FALLBACK_CATEGORY_CODE]
    return Recognition(
        category=category.code,
        fields={spec.key: "" for spec in category.fields},
        is_confident=False,
        error=reason,
    )


def _load_json_object(raw_text: str) -> dict:
    try:
        payload = json.loads(raw_text)
    except json.JSONDecodeError as error:
        raise InvalidModelResponse(f"not JSON: {error}") from error
    if not isinstance(payload, dict):
        raise InvalidModelResponse(f"expected a JSON object, got {type(payload).__name__}")
    return payload


def _normalise_value(value: object) -> str:
    if value is None:
        return ""
    return str(value).strip()
