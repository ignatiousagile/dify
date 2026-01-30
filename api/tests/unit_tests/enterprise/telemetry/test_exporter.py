from unittest.mock import MagicMock, patch

from enterprise.telemetry.exporter import EnterpriseExporter, _parse_otlp_headers, is_enterprise_telemetry_enabled


class _FakeConfig:
    ENTERPRISE_OTLP_ENDPOINT = "http://localhost:4318"
    ENTERPRISE_OTLP_HEADERS = "Authorization=Bearer tok,X-Org=acme"
    ENTERPRISE_SERVICE_NAME = "dify-test"
    ENTERPRISE_OTEL_SAMPLING_RATE = 1.0
    ENTERPRISE_INCLUDE_CONTENT = True


class TestParseOtlpHeaders:
    def test_empty_string(self):
        assert _parse_otlp_headers("") == {}

    def test_single_header(self):
        assert _parse_otlp_headers("Authorization=Bearer tok") == {"Authorization": "Bearer tok"}

    def test_multiple_headers(self):
        result = _parse_otlp_headers("Authorization=Bearer tok,X-Org=acme")
        assert result == {"Authorization": "Bearer tok", "X-Org": "acme"}

    def test_malformed_pair_skipped(self):
        result = _parse_otlp_headers("good=value,bad_no_equals")
        assert result == {"good": "value"}


class TestIsEnterpriseTelemetryEnabled:
    def test_disabled_when_enterprise_off(self, monkeypatch):
        monkeypatch.setattr(
            "enterprise.telemetry.exporter.dify_config",
            MagicMock(ENTERPRISE_ENABLED=False, ENTERPRISE_TELEMETRY_ENABLED=True),
        )
        assert is_enterprise_telemetry_enabled() is False

    def test_disabled_when_telemetry_off(self, monkeypatch):
        monkeypatch.setattr(
            "enterprise.telemetry.exporter.dify_config",
            MagicMock(ENTERPRISE_ENABLED=True, ENTERPRISE_TELEMETRY_ENABLED=False),
        )
        assert is_enterprise_telemetry_enabled() is False

    def test_enabled_when_both_on(self, monkeypatch):
        monkeypatch.setattr(
            "enterprise.telemetry.exporter.dify_config",
            MagicMock(ENTERPRISE_ENABLED=True, ENTERPRISE_TELEMETRY_ENABLED=True),
        )
        assert is_enterprise_telemetry_enabled() is True


class TestEnterpriseExporter:
    @patch("enterprise.telemetry.exporter.BatchSpanProcessor")
    @patch("enterprise.telemetry.exporter.OTLPSpanExporter")
    @patch("enterprise.telemetry.exporter.metrics")
    def test_init_creates_counters_and_histograms(self, mock_metrics, mock_otlp_exporter, mock_processor):
        mock_meter = MagicMock()
        mock_metrics.get_meter.return_value = mock_meter

        exporter = EnterpriseExporter(_FakeConfig())

        assert exporter.include_content is True
        mock_meter.create_counter.assert_any_call("dify.tokens.total", unit="{token}")
        mock_meter.create_counter.assert_any_call("dify.requests.total", unit="{request}")
        mock_meter.create_histogram.assert_any_call("dify.workflow.duration", unit="s")
        mock_meter.create_histogram.assert_any_call("dify.node.duration", unit="s")

    @patch("enterprise.telemetry.exporter.BatchSpanProcessor")
    @patch("enterprise.telemetry.exporter.OTLPSpanExporter")
    @patch("enterprise.telemetry.exporter.metrics")
    def test_export_span_sets_attributes(self, mock_metrics, mock_otlp_exporter, mock_processor):
        mock_metrics.get_meter.return_value = MagicMock()
        exporter = EnterpriseExporter(_FakeConfig())

        exporter.export_span("test.span", {"key1": "val1", "key2": None})

    @patch("enterprise.telemetry.exporter.BatchSpanProcessor")
    @patch("enterprise.telemetry.exporter.OTLPSpanExporter")
    @patch("enterprise.telemetry.exporter.metrics")
    def test_increment_counter_unknown_name_is_noop(self, mock_metrics, mock_otlp_exporter, mock_processor):
        mock_metrics.get_meter.return_value = MagicMock()
        exporter = EnterpriseExporter(_FakeConfig())
        exporter.increment_counter("nonexistent_counter", 1, {})

    @patch("enterprise.telemetry.exporter.BatchSpanProcessor")
    @patch("enterprise.telemetry.exporter.OTLPSpanExporter")
    @patch("enterprise.telemetry.exporter.metrics")
    def test_record_histogram_unknown_name_is_noop(self, mock_metrics, mock_otlp_exporter, mock_processor):
        mock_metrics.get_meter.return_value = MagicMock()
        exporter = EnterpriseExporter(_FakeConfig())
        exporter.record_histogram("nonexistent_histogram", 1.0, {})

    @patch("enterprise.telemetry.exporter.BatchSpanProcessor")
    @patch("enterprise.telemetry.exporter.OTLPSpanExporter")
    @patch("enterprise.telemetry.exporter.metrics")
    def test_increment_known_counter(self, mock_metrics, mock_otlp_exporter, mock_processor):
        mock_counter = MagicMock()
        mock_meter = MagicMock()
        mock_meter.create_counter.return_value = mock_counter
        mock_metrics.get_meter.return_value = mock_meter

        exporter = EnterpriseExporter(_FakeConfig())
        exporter.increment_counter("tokens", 100, {"tenant_id": "t1"})
        mock_counter.add.assert_called_with(100, {"tenant_id": "t1"})

    @patch("enterprise.telemetry.exporter.BatchSpanProcessor")
    @patch("enterprise.telemetry.exporter.OTLPSpanExporter")
    @patch("enterprise.telemetry.exporter.metrics")
    @patch("enterprise.telemetry.exporter.TracerProvider")
    def test_export_span_with_correlation_id_creates_parent_context(
        self, mock_tracer_provider, mock_metrics, mock_otlp_exporter, mock_processor
    ):
        mock_metrics.get_meter.return_value = MagicMock()
        mock_tracer = MagicMock()
        mock_tracer_provider.return_value.get_tracer.return_value = mock_tracer

        exporter = EnterpriseExporter(_FakeConfig())

        correlation_id = "550e8400-e29b-41d4-a716-446655440000"
        exporter.export_span("test.span", {"attr": "value"}, correlation_id=correlation_id)

        mock_tracer.start_as_current_span.assert_called_once()
        call_kwargs = mock_tracer.start_as_current_span.call_args[1]

        assert "context" in call_kwargs
        assert call_kwargs["context"] is not None

    @patch("enterprise.telemetry.exporter.BatchSpanProcessor")
    @patch("enterprise.telemetry.exporter.OTLPSpanExporter")
    @patch("enterprise.telemetry.exporter.metrics")
    @patch("enterprise.telemetry.exporter.TracerProvider")
    def test_export_span_without_correlation_id_has_no_parent(
        self, mock_tracer_provider, mock_metrics, mock_otlp_exporter, mock_processor
    ):
        mock_metrics.get_meter.return_value = MagicMock()
        mock_tracer = MagicMock()
        mock_tracer_provider.return_value.get_tracer.return_value = mock_tracer

        exporter = EnterpriseExporter(_FakeConfig())

        exporter.export_span("test.span", {"attr": "value"})

        mock_tracer.start_as_current_span.assert_called_once()
        call_kwargs = mock_tracer.start_as_current_span.call_args[1]

        assert "context" not in call_kwargs or call_kwargs.get("context") is None

    @patch("enterprise.telemetry.exporter.BatchSpanProcessor")
    @patch("enterprise.telemetry.exporter.OTLPSpanExporter")
    @patch("enterprise.telemetry.exporter.metrics")
    def test_correlation_id_uuid_conversion_no_error(self, mock_metrics, mock_otlp_exporter, mock_processor):
        mock_metrics.get_meter.return_value = MagicMock()
        exporter = EnterpriseExporter(_FakeConfig())

        exporter.export_span("test.span", {}, correlation_id="550e8400-e29b-41d4-a716-446655440000")

    @patch("enterprise.telemetry.exporter.BatchSpanProcessor")
    @patch("enterprise.telemetry.exporter.OTLPSpanExporter")
    @patch("enterprise.telemetry.exporter.metrics")
    def test_correlation_id_invalid_falls_back(self, mock_metrics, mock_otlp_exporter, mock_processor):
        mock_metrics.get_meter.return_value = MagicMock()
        exporter = EnterpriseExporter(_FakeConfig())

        for invalid_id in ["not-a-uuid", "", "12345", None]:
            exporter.export_span("test.span", {}, correlation_id=invalid_id)
