"""Redaction helpers applied to span inputs and outputs before export."""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from typing import Any

Redactor = Callable[[Any], Any]

_SECRET_KEYS = {
    "authorization",
    "api_key",
    "apikey",
    "password",
    "secret",
    "token",
    "access_token",
    "refresh_token",
    "openai_api_key",
    "x-api-key",
    "cookie",
    "set-cookie",
    "ssn",
    "credit_card",
}

_EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_BEARER = re.compile(r"(?i)bearer\s+[A-Za-z0-9._\-]+")
_JWT = re.compile(r"\beyJ[A-Za-z0-9_\-]+=*\.[A-Za-z0-9_\-]+=*\.[A-Za-z0-9_\-]+=*\b")
_PHONE = re.compile(r"\b(?:\+?\d{1,3}[-.\s]?)?(?:\(?\d{3}\)?[-.\s]?)\d{3}[-.\s]?\d{4}\b")
_CARD = re.compile(r"\b(?:\d[ -]*?){13,19}\b")
_AWS = re.compile(r"\bAKIA[0-9A-Z]{16}\b")


def default_redactor(value: Any) -> Any:
    """Strip common secrets and PII from nested span payloads."""
    return _redact(value)


def _redact(value: Any) -> Any:
    if isinstance(value, Mapping):
        redacted: dict[str, Any] = {}
        for key, item in value.items():
            if str(key).lower() in _SECRET_KEYS:
                redacted[str(key)] = "[redacted]"
            else:
                redacted[str(key)] = _redact(item)
        return redacted
    if isinstance(value, str):
        text = _BEARER.sub("Bearer [redacted]", value)
        text = _JWT.sub("[redacted-jwt]", text)
        text = _AWS.sub("[redacted-aws-key]", text)
        text = _EMAIL.sub("[redacted-email]", text)
        text = _PHONE.sub("[redacted-phone]", text)
        text = _CARD.sub("[redacted-card]", text)
        return text
    if isinstance(value, Sequence) and not isinstance(value, (bytes, bytearray)):
        return [_redact(item) for item in value]
    return value
