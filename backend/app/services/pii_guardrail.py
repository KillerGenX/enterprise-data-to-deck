"""Pre-LLM PII Detection & Redaction Guardrail."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.schemas.deck import PIIRedactionReport

PII_PATTERNS: list[tuple[str, str, re.Pattern[str]]] = [
    ("EMAIL", "[REDACTED_EMAIL]", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    ("TAX_OR_NATIONAL_ID", "[REDACTED_ID]", re.compile(r"\b(?:\d{2}\.\d{3}\.\d{3}\.\d-\d{3}\.\d{3}|\d{16})\b")),
    ("IPV4", "[REDACTED_IP]", re.compile(r"\b(?:(?:25[0-5]|2[0-4]\d|[01]?\d\d?)\.){3}(?:25[0-5]|2[0-4]\d|[01]?\d\d?)\b")),
    ("PHONE", "[REDACTED_PHONE]", re.compile(r"(?<!\w)(?:\+\d{1,3}[\s-]?|0\d{2,3}[\s-])(?:\(?\d{2,4}\)?[\s-])?\d{3,4}[\s-]\d{3,5}(?!\w)")),
]


@dataclass(frozen=True)
class SanitizationResult:
    sanitized_text: str
    report: PIIRedactionReport


def redact_pii(text: str) -> SanitizationResult:
    sanitized = text or ""
    counts: dict[str, int] = {}
    for pii_type, placeholder, pattern in PII_PATTERNS:
        matches = pattern.findall(sanitized)
        if matches:
            counts[pii_type] = len(matches)
            sanitized = pattern.sub(placeholder, sanitized)
    total = sum(counts.values())
    preview = sanitized.strip().replace("\n", " ")[:220]
    if len(sanitized.strip()) > 220:
        preview += "..."
    return SanitizationResult(
        sanitized_text=sanitized,
        report=PIIRedactionReport(
            pii_detected=total > 0,
            total_redactions=total,
            redactions_by_type=counts,
            sanitized_preview=preview,
        ),
    )
