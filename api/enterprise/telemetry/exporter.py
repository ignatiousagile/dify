"""Enterprise OTEL exporter — shared by EnterpriseDataTrace, event handlers, and direct instrumentation.

Uses its own TracerProvider (configurable sampling, separate from ext_otel.py infrastructure)
and the global MeterProvider (shared with ext_otel.py — both target the same collector).

Initialized once during Flask extension init (single-threaded via ext_enterprise_telemetry.py).
Accessed via ``ext_enterprise_telemetry.get_enterprise_exporter()`` from any thread/process.
"""

import logging
import random

from opentelemetry import metrics
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.sdk.trace.sampling import ParentBasedTraceIdRatio
from opentelemetry.semconv.resource import ResourceAttributes
from opentelemetry.trace import NonRecordingSpan, SpanContext, TraceFlags, set_span_in_context

from configs import dify_config
from enterprise.telemetry.entities import EnterpriseTelemetryCounter, EnterpriseTelemetryHistogram

logger = logging.getLogger(__name__)


def is_enterprise_telemetry_enabled() -> bool:
    return bool(dify_config.ENTERPRISE_ENABLED and dify_config.ENTERPRISE_TELEMETRY_ENABLED)


def _parse_otlp_headers(raw: str) -> dict[str, str]:
    """Parse ``key=value,key2=value2`` into a dict."""
    if not raw:
        return {}
    headers: dict[str, str] = {}
    for pair in raw.split(","):
        if "=" not in pair:
            continue
        k, v = pair.split("=", 1)
        headers[k.strip()] = v.strip()
    return headers


class EnterpriseExporter:
    """Shared OTEL exporter for all enterprise telemetry.

    ``export_span`` creates standalone point-in-time spans (not distributed traces).
    ``increment_counter`` / ``record_histogram`` emit OTEL metrics at 100% accuracy.
    """

    def __init__(self, config: object) -> None:
        endpoint: str = getattr(config, "ENTERPRISE_OTLP_ENDPOINT", "")
        headers_raw: str = getattr(config, "ENTERPRISE_OTLP_HEADERS", "")
        service_name: str = getattr(config, "ENTERPRISE_SERVICE_NAME", "dify")
        sampling_rate: float = getattr(config, "ENTERPRISE_OTEL_SAMPLING_RATE", 1.0)
        self.include_content: bool = getattr(config, "ENTERPRISE_INCLUDE_CONTENT", True)

        resource = Resource(
            attributes={
                ResourceAttributes.SERVICE_NAME: service_name,
            }
        )
        sampler = ParentBasedTraceIdRatio(sampling_rate)
        self._tracer_provider = TracerProvider(resource=resource, sampler=sampler)

        headers = _parse_otlp_headers(headers_raw)
        trace_endpoint = f"{endpoint}/v1/traces" if endpoint else ""
        self._tracer_provider.add_span_processor(
            BatchSpanProcessor(OTLPSpanExporter(endpoint=trace_endpoint, headers=headers))
        )
        self._tracer = self._tracer_provider.get_tracer("dify.enterprise")

        meter = metrics.get_meter("dify.enterprise")
        self._counters = {
            EnterpriseTelemetryCounter.TOKENS: meter.create_counter("dify.tokens.total", unit="{token}"),
            EnterpriseTelemetryCounter.REQUESTS: meter.create_counter("dify.requests.total", unit="{request}"),
            EnterpriseTelemetryCounter.ERRORS: meter.create_counter("dify.errors.total", unit="{error}"),
            EnterpriseTelemetryCounter.FEEDBACK: meter.create_counter("dify.feedback.total", unit="{feedback}"),
        }
        self._histograms = {
            EnterpriseTelemetryHistogram.WORKFLOW_DURATION: meter.create_histogram("dify.workflow.duration", unit="s"),
            EnterpriseTelemetryHistogram.NODE_DURATION: meter.create_histogram("dify.node.duration", unit="s"),
            EnterpriseTelemetryHistogram.MESSAGE_DURATION: meter.create_histogram("dify.message.duration", unit="s"),
            EnterpriseTelemetryHistogram.MESSAGE_TTFT: meter.create_histogram(
                "dify.message.time_to_first_token", unit="s"
            ),
            EnterpriseTelemetryHistogram.TOOL_DURATION: meter.create_histogram("dify.tool.duration", unit="s"),
        }

    def export_span(self, name: str, attributes: dict, dify_trace_id: str | None = None) -> None:
        """Export a span to OTLP endpoint.

        If dify_trace_id is provided, it will be used as the OpenTelemetry trace ID,
        ensuring all spans with the same dify_trace_id appear under one trace in Jaeger.
        """
        ctx = None

        if dify_trace_id:
            # Convert dify trace_id to OpenTelemetry trace_id
            try:
                # Handle both UUID format (with dashes) and hex format
                trace_id_hex = dify_trace_id.replace("-", "")
                trace_id_int = int(trace_id_hex[:32], 16)  # Take first 32 hex chars

                # Create a span context with this trace ID
                span_context = SpanContext(
                    trace_id=trace_id_int,
                    span_id=random.getrandbits(64),  # Generate random span ID
                    is_remote=False,
                    trace_flags=TraceFlags(0x01),
                )
                # Set this as parent context
                dummy_span = NonRecordingSpan(span_context)
                ctx = set_span_in_context(dummy_span)
            except (ValueError, AttributeError):
                pass  # Fall back to auto-generated trace ID

        with self._tracer.start_as_current_span(name, context=ctx) as span:
            for key, value in attributes.items():
                if value is not None:
                    span.set_attribute(key, value)

    def increment_counter(self, name: EnterpriseTelemetryCounter, value: int, labels: dict) -> None:
        counter = self._counters.get(name)
        if counter:
            counter.add(value, labels)

    def record_histogram(self, name: EnterpriseTelemetryHistogram, value: float, labels: dict) -> None:
        histogram = self._histograms.get(name)
        if histogram:
            histogram.record(value, labels)

    def shutdown(self) -> None:
        self._tracer_provider.shutdown()
