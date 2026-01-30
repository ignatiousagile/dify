"""Tests for enterprise telemetry event handlers."""

from unittest.mock import MagicMock, patch

from events.app_event import app_was_created, app_was_deleted, app_was_updated
from events.feedback_event import feedback_was_created


class TestAppEventHandlers:
    @patch("extensions.ext_enterprise_telemetry.get_enterprise_exporter")
    def test_app_created_handler_emits_span_and_counter(self, mock_get_exporter):
        exporter = MagicMock()
        mock_get_exporter.return_value = exporter

        app = MagicMock(id="app-1", tenant_id="tenant-1", mode="chat")
        app_was_created.send(app)

        exporter.export_span.assert_called_once()
        span_name, span_attrs = exporter.export_span.call_args[0]
        assert span_name == "dify.app.created"
        assert span_attrs["dify.app.id"] == "app-1"
        assert span_attrs["dify.tenant_id"] == "tenant-1"
        assert span_attrs["dify.app.mode"] == "chat"

        exporter.increment_counter.assert_called_once()
        counter_name, value, labels = exporter.increment_counter.call_args[0]
        assert counter_name == "requests"
        assert value == 1
        assert labels["type"] == "app.created"

    @patch("extensions.ext_enterprise_telemetry.get_enterprise_exporter")
    def test_app_deleted_handler_emits_span_and_counter(self, mock_get_exporter):
        exporter = MagicMock()
        mock_get_exporter.return_value = exporter

        app = MagicMock(id="app-2", tenant_id="tenant-2")
        app_was_deleted.send(app)

        exporter.export_span.assert_called_once()
        span_name, span_attrs = exporter.export_span.call_args[0]
        assert span_name == "dify.app.deleted"
        assert span_attrs["dify.app.id"] == "app-2"

        exporter.increment_counter.assert_called_once()

    @patch("extensions.ext_enterprise_telemetry.get_enterprise_exporter")
    def test_app_updated_handler_emits_span(self, mock_get_exporter):
        exporter = MagicMock()
        mock_get_exporter.return_value = exporter

        app = MagicMock(id="app-3", tenant_id="tenant-3")
        app_was_updated.send(app)

        exporter.export_span.assert_called_once()
        span_name, span_attrs = exporter.export_span.call_args[0]
        assert span_name == "dify.app.updated"

    @patch("extensions.ext_enterprise_telemetry.get_enterprise_exporter")
    def test_handler_no_op_when_exporter_none(self, mock_get_exporter):
        mock_get_exporter.return_value = None

        app = MagicMock(id="app-4", tenant_id="tenant-4", mode="workflow")
        app_was_created.send(app)


class TestFeedbackEventHandler:
    @patch("extensions.ext_enterprise_telemetry.get_enterprise_exporter")
    def test_feedback_created_handler_with_content(self, mock_get_exporter):
        exporter = MagicMock()
        exporter.include_content = True
        mock_get_exporter.return_value = exporter

        feedback = MagicMock(
            message_id="msg-1",
            rating="like",
            from_source="web",
            content="Great response!",
            app_id="app-1",
        )
        feedback_was_created.send(feedback, tenant_id="tenant-1")

        exporter.export_span.assert_called_once()
        _, span_attrs = exporter.export_span.call_args[0]
        assert span_attrs["dify.message.id"] == "msg-1"
        assert span_attrs["dify.feedback.rating"] == "like"
        assert span_attrs["dify.feedback.content"] == "Great response!"

        exporter.increment_counter.assert_called_once()
        counter_name, value, labels = exporter.increment_counter.call_args[0]
        assert counter_name == "feedback"
        assert labels["rating"] == "like"

    @patch("extensions.ext_enterprise_telemetry.get_enterprise_exporter")
    def test_feedback_created_handler_privacy_gating(self, mock_get_exporter):
        exporter = MagicMock()
        exporter.include_content = False
        mock_get_exporter.return_value = exporter

        feedback = MagicMock(
            message_id="msg-2",
            rating="dislike",
            from_source="api",
            content="Sensitive feedback",
            app_id="app-2",
        )
        feedback_was_created.send(feedback, tenant_id="tenant-2")

        exporter.export_span.assert_called_once()
        _, span_attrs = exporter.export_span.call_args[0]
        assert "dify.feedback.content" not in span_attrs
