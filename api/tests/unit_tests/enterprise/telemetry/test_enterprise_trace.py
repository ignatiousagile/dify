from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

from core.ops.entities.trace_entity import WorkflowNodeTraceInfo, WorkflowTraceInfo
from enterprise.telemetry.enterprise_trace import EnterpriseDataTrace


def _make_exporter_mock(include_content: bool = True) -> MagicMock:
    exporter = MagicMock()
    exporter.include_content = include_content
    return exporter


class TestEnterpriseDataTrace:
    @patch("extensions.ext_enterprise_telemetry.get_enterprise_exporter")
    def test_workflow_trace_emits_span_and_metrics(self, mock_get_exporter):
        exporter = _make_exporter_mock()
        mock_get_exporter.return_value = exporter

        info = WorkflowTraceInfo(
            trace_id="trace-1",
            workflow_id="wf-1",
            workflow_run_id="run-1",
            tenant_id="tenant-1",
            workflow_run_elapsed_time=1.5,
            workflow_run_status="succeeded",
            workflow_run_inputs={"q": "hello"},
            workflow_run_outputs={"a": "world"},
            workflow_run_version="1.0",
            total_tokens=100,
            file_list=[],
            query="hello",
            error=None,
            start_time=datetime(2026, 1, 1, 0, 0, 0, tzinfo=UTC),
            end_time=datetime(2026, 1, 1, 0, 0, 2, tzinfo=UTC),
            metadata={"tenant_id": "tenant-1", "app_id": "app-1", "triggered_from": "api", "user_id": "u1"},
        )

        trace = EnterpriseDataTrace()
        trace.trace(info)

        exporter.export_span.assert_called_once()
        span_name, span_attrs = exporter.export_span.call_args[0]
        assert span_name == "dify.workflow.run"
        assert span_attrs["dify.workflow.id"] == "wf-1"
        assert span_attrs["dify.workflow.status"] == "succeeded"
        assert span_attrs["gen_ai.usage.total_tokens"] == 100

        call_kwargs = exporter.export_span.call_args[1]
        assert call_kwargs["correlation_id"] == info.workflow_run_id
        assert call_kwargs["span_id_source"] == info.workflow_run_id
        assert call_kwargs["start_time"] == info.start_time
        assert call_kwargs["end_time"] == info.end_time

        assert exporter.increment_counter.call_count >= 2
        assert exporter.record_histogram.call_count >= 1

    @patch("extensions.ext_enterprise_telemetry.get_enterprise_exporter")
    def test_workflow_trace_privacy_gating(self, mock_get_exporter):
        exporter = _make_exporter_mock(include_content=False)
        mock_get_exporter.return_value = exporter

        info = WorkflowTraceInfo(
            trace_id="trace-2",
            workflow_id="wf-2",
            workflow_run_id="run-2",
            tenant_id="t-2",
            workflow_run_elapsed_time=0.5,
            workflow_run_status="succeeded",
            workflow_run_inputs={"secret": "data"},
            workflow_run_outputs={"answer": "hidden"},
            workflow_run_version="1.0",
            total_tokens=50,
            file_list=[],
            query="secret query",
            metadata={"tenant_id": "t-2", "app_id": "a-2"},
        )

        trace = EnterpriseDataTrace()
        trace.trace(info)

        _, span_attrs = exporter.export_span.call_args[0]
        assert "dify.workflow.inputs" not in span_attrs
        assert "dify.workflow.outputs" not in span_attrs
        assert "dify.workflow.query" not in span_attrs

    @patch("extensions.ext_enterprise_telemetry.get_enterprise_exporter")
    def test_node_execution_trace(self, mock_get_exporter):
        exporter = _make_exporter_mock()
        mock_get_exporter.return_value = exporter

        info = WorkflowNodeTraceInfo(
            trace_id="trace-3",
            metadata={"app_id": "app-1"},
            workflow_id="wf-1",
            workflow_run_id="run-1",
            tenant_id="t-1",
            node_execution_id="ne-1",
            node_id="n-1",
            node_type="llm",
            title="LLM Node",
            status="succeeded",
            elapsed_time=0.3,
            index=1,
            total_tokens=50,
            model_provider="openai",
            model_name="gpt-4",
            prompt_tokens=30,
            completion_tokens=20,
            start_time=datetime(2026, 1, 1, 0, 0, 0, tzinfo=UTC),
            end_time=datetime(2026, 1, 1, 0, 0, 1, tzinfo=UTC),
        )

        trace = EnterpriseDataTrace()
        trace.trace(info)

        exporter.export_span.assert_called_once()
        span_name, span_attrs = exporter.export_span.call_args[0]
        assert span_name == "dify.node.execution"
        assert span_attrs["dify.node.type"] == "llm"
        assert span_attrs["gen_ai.provider.name"] == "openai"

        call_kwargs = exporter.export_span.call_args[1]
        assert call_kwargs["correlation_id"] == info.workflow_run_id
        assert call_kwargs["span_id_source"] == info.node_execution_id
        assert call_kwargs["start_time"] == info.start_time
        assert call_kwargs["end_time"] == info.end_time

    @patch("extensions.ext_enterprise_telemetry.get_enterprise_exporter")
    def test_workflow_trace_with_parent_context(self, mock_get_exporter):
        exporter = _make_exporter_mock()
        mock_get_exporter.return_value = exporter

        parent_ctx = {
            "trace_id": "parent-trace",
            "parent_node_execution_id": "parent-ne",
            "parent_workflow_run_id": "parent-run",
            "parent_app_id": "parent-app",
        }

        info = WorkflowTraceInfo(
            trace_id="child-trace",
            workflow_id="child-wf",
            workflow_run_id="child-run",
            tenant_id="t-1",
            workflow_run_elapsed_time=0.5,
            workflow_run_status="succeeded",
            workflow_run_inputs={},
            workflow_run_outputs={},
            workflow_run_version="1.0",
            total_tokens=10,
            file_list=[],
            query="",
            metadata={
                "tenant_id": "t-1",
                "app_id": "child-app",
                "parent_trace_context": parent_ctx,
            },
        )

        trace = EnterpriseDataTrace()
        trace.trace(info)

        _, span_attrs = exporter.export_span.call_args[0]
        assert span_attrs["dify.parent.trace_id"] == "parent-trace"
        assert span_attrs["dify.parent.node.execution_id"] == "parent-ne"
        assert span_attrs["dify.parent.workflow.run_id"] == "parent-run"
        assert span_attrs["dify.parent.app.id"] == "parent-app"

        call_kwargs = exporter.export_span.call_args[1]
        assert call_kwargs["trace_correlation_override"] == "parent-run"
        assert call_kwargs["parent_span_id_source"] == "parent-ne"
        assert call_kwargs["correlation_id"] == "child-run"
        assert call_kwargs["span_id_source"] == "child-run"

    @patch("extensions.ext_enterprise_telemetry.get_enterprise_exporter")
    def test_workflow_and_node_share_correlation_id(self, mock_get_exporter):
        exporter = _make_exporter_mock()
        mock_get_exporter.return_value = exporter

        shared_workflow_run_id = "wfrun-shared-123"

        workflow_info = WorkflowTraceInfo(
            trace_id="trace-1",
            workflow_id="wf-1",
            workflow_run_id=shared_workflow_run_id,
            tenant_id="tenant-1",
            workflow_run_elapsed_time=1.5,
            workflow_run_status="succeeded",
            workflow_run_inputs={"q": "hello"},
            workflow_run_outputs={"a": "world"},
            workflow_run_version="1.0",
            total_tokens=100,
            file_list=[],
            query="hello",
            error=None,
            metadata={"tenant_id": "tenant-1", "app_id": "app-1", "triggered_from": "api", "user_id": "u1"},
        )

        node_info = WorkflowNodeTraceInfo(
            trace_id="trace-2",
            metadata={"app_id": "app-1"},
            workflow_id="wf-1",
            workflow_run_id=shared_workflow_run_id,
            tenant_id="tenant-1",
            node_execution_id="ne-1",
            node_id="n-1",
            node_type="llm",
            title="LLM Node",
            status="succeeded",
            elapsed_time=0.3,
            index=1,
            total_tokens=50,
            model_provider="openai",
            model_name="gpt-4",
            prompt_tokens=30,
            completion_tokens=20,
        )

        trace = EnterpriseDataTrace()
        trace.trace(workflow_info)
        trace.trace(node_info)

        assert exporter.export_span.call_count == 2

        workflow_call = exporter.export_span.call_args_list[0]
        node_call = exporter.export_span.call_args_list[1]

        workflow_correlation = workflow_call[1]["correlation_id"]
        node_correlation = node_call[1]["correlation_id"]

        assert workflow_correlation == shared_workflow_run_id
        assert node_correlation == shared_workflow_run_id
        assert workflow_correlation == node_correlation

    @patch("extensions.ext_enterprise_telemetry.get_enterprise_exporter")
    def test_node_trace_with_parent_context_gets_trace_override(self, mock_get_exporter):
        exporter = _make_exporter_mock()
        mock_get_exporter.return_value = exporter

        parent_ctx = {
            "trace_id": "outer-trace",
            "parent_node_execution_id": "outer-tool-ne",
            "parent_workflow_run_id": "outer-wf-run",
            "parent_app_id": "outer-app",
        }

        info = WorkflowNodeTraceInfo(
            trace_id="inner-trace",
            metadata={"app_id": "inner-app", "parent_trace_context": parent_ctx},
            workflow_id="inner-wf",
            workflow_run_id="inner-wf-run",
            tenant_id="t-1",
            node_execution_id="inner-ne-1",
            node_id="n-1",
            node_type="start",
            title="Start",
            status="succeeded",
            elapsed_time=0.01,
            index=1,
        )

        trace = EnterpriseDataTrace()
        trace.trace(info)

        call_kwargs = exporter.export_span.call_args[1]
        assert call_kwargs["trace_correlation_override"] == "outer-wf-run"
        assert call_kwargs["correlation_id"] == "inner-wf-run"
        assert call_kwargs["span_id_source"] == "inner-ne-1"

    @patch("extensions.ext_enterprise_telemetry.get_enterprise_exporter")
    def test_node_trace_without_parent_context_has_no_override(self, mock_get_exporter):
        exporter = _make_exporter_mock()
        mock_get_exporter.return_value = exporter

        info = WorkflowNodeTraceInfo(
            trace_id="trace-1",
            metadata={"app_id": "app-1"},
            workflow_id="wf-1",
            workflow_run_id="run-1",
            tenant_id="t-1",
            node_execution_id="ne-1",
            node_id="n-1",
            node_type="llm",
            title="LLM Node",
            status="succeeded",
            elapsed_time=0.3,
            index=1,
        )

        trace = EnterpriseDataTrace()
        trace.trace(info)

        call_kwargs = exporter.export_span.call_args[1]
        assert call_kwargs.get("trace_correlation_override") is None
        assert call_kwargs["correlation_id"] == "run-1"
        assert call_kwargs["span_id_source"] == "ne-1"
