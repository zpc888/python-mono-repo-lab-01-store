import contextvars
import logging
import re
from typing import Any

# Async-safe context variables for per-request correlation
trace_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar("trace_id", default=None)
span_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar("span_id", default=None)

# Matches 13-19 digit card numbers (with optional spaces or dashes)
_CARD_PATTERN = re.compile(r"\b(?:\d[ -]*?){13,19}\b")
# Matches SSN/SIN formats (e.g., 123-45-6789 or 123-456-789)
_GOV_ID_PATTERN = re.compile(r"\b\d{3}[- ]?\d{2,3}[- ]?\d{3,4}\b")
_SENSITIVE_KEYS = {"card_number", "pan", "cvv", "ssn", "sin", "password", "token", "secret"}


def _mask_string(value: str) -> str:
    def _mask_card(match: re.Match[str]) -> str:
        digits = re.sub(r"\D", "", match.group(0))
        return f"****-****-****-{digits[-4:]}" if len(digits) >= 13 else match.group(0)

    masked = _CARD_PATTERN.sub(_mask_card, value)
    return _GOV_ID_PATTERN.sub("***-**-****", masked)


def _scrub_data(obj: Any) -> Any:
    if isinstance(obj, str):
        return _mask_string(obj)
    if isinstance(obj, dict):
        return {
            k: ("***REDACTED***" if str(k).lower() in _SENSITIVE_KEYS else _scrub_data(v))
            for k, v in obj.items()
        }
    if isinstance(obj, list):
        return [_scrub_data(item) for item in obj]
    return obj


class GKEContextAndMaskingFilter(logging.Filter):
    def __init__(self, service_name: str, gcp_project_id: str | None = None) -> None:
        super().__init__()
        self.service_name = service_name
        self.gcp_project_id = gcp_project_id

    def filter(self, record: logging.LogRecord) -> bool:
        # 1. Scrub formatting arguments before masking the rendered message
        if isinstance(record.args, dict):
            record.args = _scrub_data(record.args)
        elif record.args:
            record.args = tuple(_scrub_data(arg) for arg in record.args)
        if isinstance(record.msg, str):
            record.msg = _mask_string(record.getMessage())
            record.args = ()
        else:
            record.msg = _scrub_data(record.msg)

        # 2. Scrub structured json_fields if provided via extra={"json_fields": {...}}
        json_fields: dict[str, Any] = getattr(record, "json_fields", {})
        if not isinstance(json_fields, dict):
            json_fields = {}
        scrubbed_fields = _scrub_data(json_fields)
        scrubbed_fields["service"] = self.service_name
        record.json_fields = scrubbed_fields

        # 3. Inject Google Cloud Trace headers for request grouping in Cloud Logging
        trace_id = trace_id_var.get()
        if trace_id and self.gcp_project_id:
            # StructuredLogHandler automatically maps 'trace' to https://googleapis.com
            record.trace = f"projects/{self.gcp_project_id}/traces/{trace_id}"
        span_id = span_id_var.get()
        if span_id:
            record.span_id = span_id

        return True
