"""Integration tests for enterprise telemetry end-to-end flow."""

from unittest.mock import MagicMock, patch

from core.ops.entities.trace_entity import TraceTaskName, WorkflowNodeTraceInfo, WorkflowTraceInfo
from core.ops.ops_trace_manager import TraceTask


class TestTraceTaskExecution:
    @patch("extensions.ext_enterprise_telemetry.get_enterprise_exporter")
    def test_node_execution_trace_construction(self, mock_get_exporter):
        exporter = MagicMock()
        mock_get_exporter.return_value = exporter

        node_data = {
            "tenant_id": "tenant-1",
            "app_id": "app-1",
            "workflow_id": "wf-1",
            "workflow_execution_id": "run-1",
            "node_execution_id": "ne-1",
            "node_id": "node-1",
            "node_type": "llm",
            "title": "LLM Node",
            "status": "succeeded",
            "error": None,
            "elapsed_time": 0.5,
            "index": 1,
            "predecessor_node_id": None,
            "total_tokens": 100,
            "total_price": 0.002,
            "currency": "USD",
            "model_provider": "openai",
            "model_name": "gpt-4",
            "prompt_tokens": 60,
            "completion_tokens": 40,
            "tool_name": None,
            "iteration_id": None,
            "iteration_index": None,
            "loop_id": None,
            "loop_index": None,
            "parallel_id": None,
            "node_inputs": {"prompt": "test"},
            "node_outputs": {"response": "result"},
            "process_data": {"usage": {"total": 100}},
        }

        trace_task = TraceTask(
            trace_type=TraceTaskName.NODE_EXECUTION_TRACE,
            node_execution_data=node_data,
        )

        trace_info = trace_task.execute()

        assert isinstance(trace_info, WorkflowNodeTraceInfo)
        assert trace_info.node_id == "node-1"
        assert trace_info.node_type == "llm"
        assert trace_info.total_tokens == 100
        assert trace_info.model_provider == "openai"


class TestHierarchyPropagation:
    @patch("extensions.ext_enterprise_telemetry.get_enterprise_exporter")
    def test_parent_context_included_in_workflow_trace(self, mock_get_exporter):
        exporter = MagicMock()
        mock_get_exporter.return_value = exporter

        parent_context = {
            "trace_id": "parent-trace-1",
            "parent_node_execution_id": "parent-ne-1",
            "parent_workflow_run_id": "parent-run-1",
            "parent_app_id": "parent-app-1",
        }

        workflow_trace_info = WorkflowTraceInfo(
            trace_id="child-trace-1",
            workflow_id="child-wf-1",
            workflow_run_id="child-run-1",
            tenant_id="tenant-1",
            workflow_run_elapsed_time=1.0,
            workflow_run_status="succeeded",
            workflow_run_inputs={},
            workflow_run_outputs={},
            workflow_run_version="1.0",
            total_tokens=50,
            file_list=[],
            query="",
            metadata={
                "tenant_id": "tenant-1",
                "app_id": "child-app-1",
                "parent_trace_context": parent_context,
            },
        )

        assert workflow_trace_info.metadata["parent_trace_context"] == parent_context
        assert workflow_trace_info.metadata["parent_trace_context"]["trace_id"] == "parent-trace-1"

    @patch("extensions.ext_enterprise_telemetry.get_enterprise_exporter")
    def test_enterprise_trace_emits_parent_attributes(self, mock_get_exporter):
        from enterprise.telemetry.enterprise_trace import EnterpriseDataTrace

        exporter = MagicMock()
        exporter.include_content = True
        mock_get_exporter.return_value = exporter

        parent_context = {
            "trace_id": "parent-trace-2",
            "parent_node_execution_id": "parent-ne-2",
            "parent_workflow_run_id": "parent-run-2",
            "parent_app_id": "parent-app-2",
        }

        workflow_trace_info = WorkflowTraceInfo(
            trace_id="child-trace-2",
            workflow_id="child-wf-2",
            workflow_run_id="child-run-2",
            tenant_id="tenant-2",
            workflow_run_elapsed_time=0.8,
            workflow_run_status="succeeded",
            workflow_run_inputs={},
            workflow_run_outputs={},
            workflow_run_version="1.0",
            total_tokens=30,
            file_list=[],
            query="",
            metadata={
                "tenant_id": "tenant-2",
                "app_id": "child-app-2",
                "parent_trace_context": parent_context,
            },
        )

        trace = EnterpriseDataTrace()
        trace.trace(workflow_trace_info)

        exporter.export_span.assert_called_once()
        _, span_attrs = exporter.export_span.call_args[0]

        assert span_attrs["dify.parent.trace_id"] == "parent-trace-2"
        assert span_attrs["dify.parent.node.execution_id"] == "parent-ne-2"
        assert span_attrs["dify.parent.workflow.run_id"] == "parent-run-2"
        assert span_attrs["dify.parent.app.id"] == "parent-app-2"
