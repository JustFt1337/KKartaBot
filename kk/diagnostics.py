"""Offline compatibility subset of JustFt1337/MichaelSwarm@58567f3 kk_store.py.
No listener, credentials, data store or sender in S1.
"""

import hashlib
import json
import re

REPORT_SCHEMA = "kk.diagnostics.report/1"
REPORT_ID_RE = re.compile(r"[A-Za-z0-9_-]{16,64}")
REPORT_LIMIT = 2 * 1024 * 1024
REDACTED = "[REDACTED]"
SENSITIVE_FIELD_RE = re.compile(
    r"token|secret|passw|authorization|cookie|api[_-]?key|apikey|webhook|"
    r"credential|bearer|private[_-]?key|signature",
    re.IGNORECASE,
)
# These are diagnostic counters, not credential fields. The Karta report uses
# tracker-table names such as "tokens", "tokenlink" and "dupedtokens"; the
# broad key-name defense above would otherwise erase the evidence needed for
# the precision/token hypotheses. Only numeric/count-shaped values are exempt.
SAFE_DIAGNOSTIC_KEYS = frozenset({"tokens", "tokenlink", "dupedtokens"})


def _safe_diagnostic_counter(value):
    if isinstance(value, bool):
        return False
    if isinstance(value, (int, float)):
        return True
    return isinstance(value, str) and re.fullmatch(r"(?:>=)?[0-9]+", value) is not None


class KKError(Exception):
    """Expected refusal; the code is safe for the client, the text is not sent."""

    def __init__(self, code="invalid", message=""):
        self.code = code
        super().__init__(message or code)


def _sanitize(value, depth=0):
    if depth > 32:
        raise KKError("invalid_report", "Report nesting is too deep.")
    if isinstance(value, dict):
        cleaned = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise KKError("invalid_report", "Report key is not a string.")
            safe_counter = (
                key.lower() in SAFE_DIAGNOSTIC_KEYS and _safe_diagnostic_counter(item)
            )
            if not safe_counter and SENSITIVE_FIELD_RE.search(key):
                cleaned[key] = REDACTED
            else:
                cleaned[key] = _sanitize(item, depth + 1)
        return cleaned
    if isinstance(value, list):
        return [_sanitize(item, depth + 1) for item in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    raise KKError("invalid_report", "Unsupported report value.")


def prepare_report(report):
    """Validate the envelope and return (report_id, sanitized report)."""
    if not isinstance(report, dict) or report.get("schema") != REPORT_SCHEMA:
        raise KKError("invalid_report", "Unsupported report schema.")
    report_id = report.get("report_id")
    if not isinstance(report_id, str) or not REPORT_ID_RE.fullmatch(report_id):
        raise KKError("invalid_report", "Invalid report identifier.")
    return report_id, _sanitize(report)


def canonical_json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def content_hash(report):
    return hashlib.sha256(canonical_json(report).encode("utf-8")).hexdigest()
