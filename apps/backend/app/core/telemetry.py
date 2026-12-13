"""Lightweight OpenTelemetry GenAI semantic-convention span tracer and OTLP/HTTP JSON exporter.

Emits standard OTLP trace payloads when ``OTEL_TRACING_ENABLED`` and
``OTEL_EXPORTER_OTLP_ENDPOINT`` are configured, without adding external SDK attack surface.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import secrets
import time
from collections import deque
from collections.abc import AsyncIterator, Mapping
from contextvars import ContextVar
from dataclasses import dataclass, field

import httpx

from app.config import settings

logger = logging.getLogger("nexusagent.core.telemetry")

_CURRENT_TRACE_ID: ContextVar[str | None] = ContextVar("nexus_trace_id", default=None)
_CURRENT_SPAN_ID: ContextVar[str | None] = ContextVar("nexus_span_id", default=None)
_RECENT_SPANS: deque[dict[str, object]] = deque(maxlen=200)
_BACKGROUND_TASKS: set[asyncio.Task[None]] = set()


@dataclass
class SpanRecord:
    name: str
    trace_id: str
    span_id: str
    parent_span_id: str | None
    start_ns: int
    attributes: dict[str, object] = field(default_factory=dict)
    status_code: int = 1  # 1 = OK, 2 = ERROR

    def set_attribute(self, key: str, value: object) -> None:
        if value is not None:
            self.attributes[key] = value

    def mark_error(self, message: str) -> None:
        self.status_code = 2
        self.attributes["error.message"] = message[:200]


def _otlp_attribute(key: str, value: object) -> dict[str, object]:
    if isinstance(value, bool):
        return {"key": key, "value": {"boolValue": value}}
    if isinstance(value, int):
        return {"key": key, "value": {"intValue": str(value)}}
    if isinstance(value, float):
        return {"key": key, "value": {"doubleValue": value}}
    return {"key": key, "value": {"stringValue": str(value)}}


def _to_otlp_payload(span: SpanRecord, end_ns: int) -> dict[str, object]:
    return {
        "resourceSpans": [
            {
                "resource": {
                    "attributes": [
                        _otlp_attribute("service.name", settings.OTEL_SERVICE_NAME),
                        _otlp_attribute("service.version", settings.VERSION),
                    ]
                },
                "scopeSpans": [
                    {
                        "scope": {"name": "nexusagent.agent", "version": settings.VERSION},
                        "spans": [
                            {
                                "traceId": span.trace_id,
                                "spanId": span.span_id,
                                "parentSpanId": span.parent_span_id or "",
                                "name": span.name,
                                "kind": 1,
                                "startTimeUnixNano": str(span.start_ns),
                                "endTimeUnixNano": str(end_ns),
                                "attributes": [
                                    _otlp_attribute(k, v) for k, v in span.attributes.items()
                                ],
                                "status": {"code": span.status_code},
                            }
                        ],
                    }
                ],
            }
        ]
    }


async def _post_otlp(endpoint: str, payload: dict[str, object]) -> None:
    url = endpoint.rstrip("/")
    if not url.endswith("/v1/traces"):
        url = f"{url}/v1/traces"
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            _ = await client.post(url, json=payload)
    except (httpx.HTTPError, OSError) as exc:
        logger.debug("OTLP trace export failed (%s): %s", url, exc)


def recent_spans(limit: int = 50) -> list[dict[str, object]]:
    """Return up to ``limit`` most recent completed spans (for testing and local inspection)."""
    items = list(_RECENT_SPANS)
    return items[-limit:]


def clear_recent_spans() -> None:
    _RECENT_SPANS.clear()


@contextlib.asynccontextmanager
async def trace_span(
    name: str, attributes: Mapping[str, object] | None = None
) -> AsyncIterator[SpanRecord]:
    """Record a GenAI OpenTelemetry span and export it asynchronously when enabled."""
    parent_trace = _CURRENT_TRACE_ID.get()
    parent_span = _CURRENT_SPAN_ID.get()
    trace_id = parent_trace or secrets.token_hex(16)
    span_id = secrets.token_hex(8)
    span = SpanRecord(
        name=name,
        trace_id=trace_id,
        span_id=span_id,
        parent_span_id=parent_span,
        start_ns=time.time_ns(),
        attributes=dict(attributes or {}),
    )
    tok_trace = _CURRENT_TRACE_ID.set(trace_id)
    tok_span = _CURRENT_SPAN_ID.set(span_id)
    try:
        yield span
    except BaseException as exc:
        span.mark_error(str(exc))
        raise
    finally:
        end_ns = time.time_ns()
        _CURRENT_SPAN_ID.reset(tok_span)
        _CURRENT_TRACE_ID.reset(tok_trace)
        record = {
            "name": span.name,
            "traceId": span.trace_id,
            "spanId": span.span_id,
            "parentSpanId": span.parent_span_id,
            "durationMs": round((end_ns - span.start_ns) / 1_000_000, 2),
            "attributes": dict(span.attributes),
            "statusCode": span.status_code,
        }
        _RECENT_SPANS.append(record)
        if settings.OTEL_TRACING_ENABLED and settings.OTEL_EXPORTER_OTLP_ENDPOINT:
            payload = _to_otlp_payload(span, end_ns)
            task = asyncio.create_task(_post_otlp(settings.OTEL_EXPORTER_OTLP_ENDPOINT, payload))
            _BACKGROUND_TASKS.add(task)
            task.add_done_callback(_BACKGROUND_TASKS.discard)
