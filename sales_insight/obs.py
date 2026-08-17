"""OpenTelemetry setup and span helpers, written to the OpenInference contract.

Every span this module opens declares an `openinference.span.kind`. A span without one is
skipped by every kind-filtering reader — silently, with no error — so the kind is a required
argument here rather than something a call site can forget.

Where spans go is decided by the environment: `LANGFUSE_*` sends them to Langfuse over OTLP
HTTP, `OTEL_EXPORTER_OTLP_ENDPOINT` sends them to any collector over gRPC, and neither means
tracing is off. Every helper below is a no-op in that last case, so the app runs the same with
and without a collector.
"""

from __future__ import annotations

import base64
import json
import os
from contextlib import contextmanager
from typing import Any

from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode

OI_KIND = "openinference.span.kind"
_TRACER = "sales_insight"
_initialized = False


def _exporter() -> object | None:
    """The span exporter this environment asks for, or None when tracing is off.

    Langfuse wins when its three variables are set: it speaks OTLP over **HTTP** with basic
    auth on the full signal URL, which the gRPC exporter cannot do. Otherwise fall back to a
    generic `OTEL_EXPORTER_OTLP_ENDPOINT` over gRPC — a local collector, Phoenix, anything.
    Neither configured means no export at all, and the app behaves the same either way.
    """
    host = os.environ.get("LANGFUSE_HOST", "").strip().rstrip("/")
    public = os.environ.get("LANGFUSE_PUBLIC_KEY", "").strip()
    secret = os.environ.get("LANGFUSE_SECRET_KEY", "").strip()
    if host and public and secret:
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
            OTLPSpanExporter as HttpExporter,
        )

        token = base64.b64encode(f"{public}:{secret}".encode()).decode()
        return HttpExporter(
            endpoint=f"{host}/api/public/otel/v1/traces",
            headers={"Authorization": f"Basic {token}"},
        )

    endpoint = os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT", "").strip()
    if not endpoint:
        return None
    from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import (
        OTLPSpanExporter as GrpcExporter,
    )

    return GrpcExporter(endpoint=endpoint, insecure=not endpoint.startswith("https://"))


def setup_tracing() -> bool:
    """Install the global TracerProvider. No-op (False) when nothing is configured."""
    global _initialized
    if _initialized:
        return True
    exporter = _exporter()
    if exporter is None:
        return False

    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    project = os.environ.get("OTEL_PROJECT_NAME", "sales-insight")
    provider = TracerProvider(
        resource=Resource.create(
            {"service.name": "sales-insight", "openinference.project.name": project}
        )
    )
    provider.add_span_processor(BatchSpanProcessor(exporter))
    trace.set_tracer_provider(provider)
    _initialized = True
    return True


def shutdown() -> None:
    """Flush pending spans. A short CLI run exits before the batch processor's timer fires."""
    provider = trace.get_tracer_provider()
    if hasattr(provider, "shutdown"):
        provider.shutdown()


def as_text(value: Any) -> str:
    """A span attribute must be a scalar, so anything structured is serialised here."""
    if isinstance(value, str):
        return value
    try:
        return json.dumps(value, ensure_ascii=False, default=str)
    except (TypeError, ValueError):
        return str(value)


@contextmanager
def span(name: str, kind: str, **attributes: Any):
    """One span of `kind`, with its attributes set at creation.

    Set at creation rather than after, so a span that raises before its first `set` still
    carries the kind — an errored span with no kind is invisible to the readers that would
    otherwise show you the error.
    """
    tracer = trace.get_tracer(_TRACER)
    attrs = {OI_KIND: kind}
    attrs.update({k: as_text(v) for k, v in attributes.items() if v is not None})
    with tracer.start_as_current_span(name, attributes=attrs) as sp:
        try:
            yield sp
        except Exception as exc:
            # ERROR status is the deterministic error channel. Without it a failed step reads
            # as a successful one that happened to return nothing.
            sp.set_status(Status(StatusCode.ERROR, str(exc)))
            sp.set_attribute("status_message", f"{type(exc).__name__}: {exc}")
            raise


def set_output(sp: Any, value: Any) -> None:
    sp.set_attribute("output.value", as_text(value))


def set_documents(sp: Any, documents: list[dict[str, Any]]) -> None:
    """Stamp retrieved documents in the flat OpenInference layout, contiguous from 0."""
    for i, doc in enumerate(documents):
        base = f"retrieval.documents.{i}.document"
        sp.set_attribute(f"{base}.id", str(doc.get("id", "")))
        sp.set_attribute(f"{base}.content", as_text(doc.get("content", "")))
        if doc.get("score") is not None:
            sp.set_attribute(f"{base}.score", float(doc["score"]))


def set_messages(sp: Any, prefix: str, messages: list[dict[str, str]]) -> None:
    """Stamp `llm.input_messages` / `llm.output_messages` in the flat layout."""
    for i, message in enumerate(messages):
        sp.set_attribute(f"{prefix}.{i}.message.role", message.get("role", "user"))
        sp.set_attribute(f"{prefix}.{i}.message.content", as_text(message.get("content", "")))
