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
        )

        trace = EnterpriseDataTrace()
        trace.trace(info)

        exporter.export_span.assert_called_once()
        span_name, span_attrs = exporter.export_span.call_args[0]
        assert span_name == "dify.node.execution"
        assert span_attrs["dify.node.type"] == "llm"
        assert span_attrs["gen_ai.provider.name"] == "openai"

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
