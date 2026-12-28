"""OpenTelemetry wiring: request + SQL spans, and logs that link to their trace.

FastAPI emits the request spans and metrics itself. Its OTLP exporter reads the
standard ``OTEL_*`` variables, so with no endpoint set nothing leaves the process.
"""

import json
import logging
from datetime import UTC, datetime

from fastapi.telemetry import TelemetryConfig
from opentelemetry import trace

TELEMETRY = TelemetryConfig(
    auto_configure=True,
    # Kubernetes probes every few seconds; they would bury the real traces.
    exclude=lambda scope: scope["path"].startswith("/health/"),
    # Logs go to stdout, where the collector picks them up like every service's.
    logs=False,
)


class JsonFormatter(logging.Formatter):
    """One JSON object per line, stamped with the active trace."""

    def format(self, record: logging.LogRecord) -> str:
        line = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname.lower(),
            "msg": record.getMessage(),
            "logger": record.name,
        }
        if record.exc_info:
            line["exception"] = self.formatException(record.exc_info)
        span = trace.get_current_span().get_span_context()
        if span.is_valid:
            line["trace_id"] = trace.format_trace_id(span.trace_id)
            line["span_id"] = trace.format_span_id(span.span_id)
        return json.dumps(line)


def configure_logging(level: str) -> None:
    """Send every logger, uvicorn's included, through the JSON formatter."""
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    logging.basicConfig(handlers=[handler], level=level.upper(), force=True)
    for name in ("uvicorn", "uvicorn.access"):
        logger = logging.getLogger(name)
        logger.handlers.clear()
        logger.propagate = True
