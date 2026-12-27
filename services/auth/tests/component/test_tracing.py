"""Component tests: a request's trace runs from the HTTP edge into the database."""

import io
import json
import logging
import sys

import httpx
import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import SpanKind

from src.adapters.persistence.database import DatabaseConfig
from src.adapters.persistence.models._sqlalchemy import Base
from src.application.app import create_application
from src.application.settings import get_settings

pytestmark = pytest.mark.integration

TRACE_ID = "0af7651916cd43dd8448eb211c80319c"
CALLER_SPAN_ID = "b7ad6b7169203331"
TRACEPARENT = f"00-{TRACE_ID}-{CALLER_SPAN_ID}-01"


@pytest.fixture(scope="module")
def exporter() -> InMemorySpanExporter:
    """Collect spans in memory (the global provider can only be set once)."""
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    trace.set_tracer_provider(provider)
    return exporter


@pytest.fixture
def stderr(monkeypatch) -> io.StringIO:
    """What the app logs. (capsys swaps its stream between setup and test.)"""
    stream = io.StringIO()
    monkeypatch.setattr(sys, "stderr", stream)
    return stream


@pytest.fixture
async def http(cockroach_url: str, monkeypatch, exporter):
    """The app as uvicorn runs it, lifespan included, on a real Cockroach."""
    db = DatabaseConfig(database_url=cockroach_url)
    async with db.engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    await db.close()

    monkeypatch.setenv("AUTH_DATABASE_URL", cockroach_url)
    get_settings.cache_clear()
    app = create_application()
    async with app.router.lifespan_context(app):
        exporter.clear()
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            yield c
    get_settings.cache_clear()


async def test_request_continues_the_callers_trace_into_the_database(http, exporter):
    res = await http.get(
        "/oauth2/authorize",
        params={
            "client_id": "nobody",
            "redirect_uri": "http://test/callback",
            "code_challenge": "x" * 43,
        },
        headers={"traceparent": TRACEPARENT},
    )
    assert res.status_code < 500

    spans = exporter.get_finished_spans()
    server = next(s for s in spans if s.kind is SpanKind.SERVER)
    selects = [
        s for s in spans if s.kind is SpanKind.CLIENT and s.name.startswith("SELECT")
    ]

    assert f"{server.context.trace_id:032x}" == TRACE_ID
    assert f"{server.parent.span_id:016x}" == CALLER_SPAN_ID
    assert selects, "expected a span for the client lookup"
    assert all(s.context.trace_id == server.context.trace_id for s in selects)


async def test_health_probes_are_not_traced(http, exporter):
    await http.get("/health/ready")
    assert exporter.get_finished_spans() == ()


async def test_log_lines_carry_the_trace_id(stderr, http):
    tracer = trace.get_tracer("test")
    with tracer.start_as_current_span("work") as span:
        logging.getLogger("uvicorn.error").warning("hello")

    line = json.loads(stderr.getvalue().splitlines()[-1])
    assert line["msg"] == "hello"
    assert line["level"] == "warning"
    assert line["trace_id"] == f"{span.get_span_context().trace_id:032x}"
