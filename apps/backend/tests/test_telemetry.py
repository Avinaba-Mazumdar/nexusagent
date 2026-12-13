"""Tests for OpenTelemetry GenAI span recording and OTLP payload generation."""

import pytest

from app.core.telemetry import (
    _to_otlp_payload,
    clear_recent_spans,
    recent_spans,
    trace_span,
)


@pytest.mark.asyncio
async def test_trace_span_records_parent_child_hierarchy_and_otlp_shape():
    clear_recent_spans()
    async with trace_span("nexus.preload", {"nexus.session_id": "s1"}) as parent:
        parent.set_attribute("nexus.retrieval.chunks", 5)
        async with trace_span("gen_ai.chat", {"gen_ai.system": "google_genai"}) as child:
            child.set_attribute("gen_ai.usage.input_tokens", 120)

    spans = recent_spans(10)
    assert len(spans) == 2
    child_span, parent_span = spans[0], spans[1]
    assert child_span["name"] == "gen_ai.chat"
    assert parent_span["name"] == "nexus.preload"
    assert child_span["traceId"] == parent_span["traceId"]
    assert child_span["parentSpanId"] == parent_span["spanId"]
    assert child_span["attributes"]["gen_ai.usage.input_tokens"] == 120
    assert parent_span["attributes"]["nexus.retrieval.chunks"] == 5

    # Verify OTLP JSON payload structure
    from app.core.telemetry import SpanRecord

    rec = SpanRecord(
        name="gen_ai.chat",
        trace_id=str(child_span["traceId"]),
        span_id=str(child_span["spanId"]),
        parent_span_id=str(parent_span["spanId"]),
        start_ns=1_000_000,
        attributes={"gen_ai.usage.input_tokens": 120, "nexus.cache_hit": False},
    )
    otlp = _to_otlp_payload(rec, 2_000_000)
    resource_spans = otlp["resourceSpans"]
    assert isinstance(resource_spans, list) and len(resource_spans) == 1
