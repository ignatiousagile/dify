"""Enterprise trace handler — duck-typed, NOT a BaseTraceInstance subclass.

Invoked directly in the Celery task, not through OpsTraceManager dispatch.
Only requires a matching ``trace(trace_info)`` method signature.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from core.ops.entities.trace_entity import (
    BaseTraceInfo,
    DatasetRetrievalTraceInfo,
    GenerateNameTraceInfo,
    MessageTraceInfo,
    ModerationTraceInfo,
    SuggestedQuestionTraceInfo,
    ToolTraceInfo,
    WorkflowNodeTraceInfo,
    WorkflowTraceInfo,
)
from enterprise.telemetry.entities import (
    EnterpriseTelemetryCounter,
    EnterpriseTelemetryHistogram,
    EnterpriseTelemetrySpan,
)

logger = logging.getLogger(__name__)


class EnterpriseDataTrace:
    """Duck-typed enterprise trace handler.

    Each ``*_trace`` method emits spans and metrics to the EnterpriseExporter.
    Content-gated attributes are only included when ``include_content`` is True.
    """

    def __init__(self) -> None:
        from extensions.ext_enterprise_telemetry import get_enterprise_exporter

        exporter = get_enterprise_exporter()
        if exporter is None:
            raise RuntimeError("EnterpriseDataTrace instantiated but exporter is not initialized")
        self._exporter = exporter

    def trace(self, trace_info: BaseTraceInfo) -> None:
        if isinstance(trace_info, WorkflowTraceInfo):
            self._workflow_trace(trace_info)
        elif isinstance(trace_info, MessageTraceInfo):
            self._message_trace(trace_info)
        elif isinstance(trace_info, ToolTraceInfo):
            self._tool_trace(trace_info)
        elif isinstance(trace_info, WorkflowNodeTraceInfo):
            self._node_execution_trace(trace_info)
        elif isinstance(trace_info, ModerationTraceInfo):
            self._moderation_trace(trace_info)
        elif isinstance(trace_info, SuggestedQuestionTraceInfo):
            self._suggested_question_trace(trace_info)
        elif isinstance(trace_info, DatasetRetrievalTraceInfo):
            self._dataset_retrieval_trace(trace_info)
        elif isinstance(trace_info, GenerateNameTraceInfo):
            self._generate_name_trace(trace_info)

    def _common_attrs(self, trace_info: BaseTraceInfo) -> dict[str, Any]:
        return {
            "dify.trace_id": trace_info.trace_id,
            "dify.tenant_id": trace_info.metadata.get("tenant_id"),
            "dify.app_id": trace_info.metadata.get("app_id"),
            "gen_ai.user.id": trace_info.metadata.get("user_id"),
            "dify.message.id": trace_info.message_id,
        }

    def _maybe_json(self, value: Any) -> str | None:
        if value is None:
            return None
        if isinstance(value, str):
            return value
        try:
            return json.dumps(value, default=str)
        except (TypeError, ValueError):
            return str(value)

    def _workflow_trace(self, info: WorkflowTraceInfo) -> None:
        attrs = self._common_attrs(info)
        attrs.update(
            {
                "dify.workflow.id": info.workflow_id,
                "dify.workflow.run_id": info.workflow_run_id,
                "dify.workflow.status": info.workflow_run_status,
                "dify.workflow.elapsed_time": info.workflow_run_elapsed_time,
                "dify.workflow.version": info.workflow_run_version,
                "dify.workflow.error": info.error,
                "gen_ai.usage.total_tokens": info.total_tokens,
                "dify.invoke_from": info.metadata.get("triggered_from"),
                "dify.conversation.id": info.conversation_id,
            }
        )

        trace_correlation_override: str | None = None
        parent_span_id_source: str | None = None

        parent_ctx = info.metadata.get("parent_trace_context")
        if parent_ctx and isinstance(parent_ctx, dict):
            attrs["dify.parent.trace_id"] = parent_ctx.get("trace_id")
            attrs["dify.parent.node.execution_id"] = parent_ctx.get("parent_node_execution_id")
            attrs["dify.parent.workflow.run_id"] = parent_ctx.get("parent_workflow_run_id")
            attrs["dify.parent.app.id"] = parent_ctx.get("parent_app_id")

            trace_correlation_override = parent_ctx.get("parent_workflow_run_id")
            parent_span_id_source = parent_ctx.get("parent_node_execution_id")

        if self._exporter.include_content:
            attrs["dify.workflow.inputs"] = self._maybe_json(info.workflow_run_inputs)
            attrs["dify.workflow.outputs"] = self._maybe_json(info.workflow_run_outputs)
            attrs["dify.workflow.query"] = info.query

        self._exporter.export_span(
            EnterpriseTelemetrySpan.WORKFLOW_RUN,
            attrs,
            correlation_id=info.workflow_run_id,
            span_id_source=info.workflow_run_id,
            start_time=info.start_time,
            end_time=info.end_time,
            trace_correlation_override=trace_correlation_override,
            parent_span_id_source=parent_span_id_source,
        )

        labels = {
            "tenant_id": info.tenant_id,
            "app_id": info.metadata.get("app_id", ""),
        }
        self._exporter.increment_counter(EnterpriseTelemetryCounter.TOKENS, info.total_tokens, labels)
        self._exporter.increment_counter(
            EnterpriseTelemetryCounter.REQUESTS,
            1,
            {**labels, "type": "workflow", "status": info.workflow_run_status},
        )
        self._exporter.record_histogram(
            EnterpriseTelemetryHistogram.WORKFLOW_DURATION,
            float(info.workflow_run_elapsed_time),
            {**labels, "status": info.workflow_run_status},
        )

        if info.error:
            self._exporter.increment_counter(EnterpriseTelemetryCounter.ERRORS, 1, {**labels, "type": "workflow"})

    def _message_trace(self, info: MessageTraceInfo) -> None:
        attrs = self._common_attrs(info)
        attrs.update(
            {
                "dify.conversation.id": info.metadata.get("conversation_id"),
                "dify.conversation.mode": info.conversation_mode,
                "gen_ai.provider.name": info.metadata.get("ls_provider"),
                "gen_ai.request.model": info.metadata.get("ls_model_name"),
                "gen_ai.usage.input_tokens": info.message_tokens,
                "gen_ai.usage.output_tokens": info.answer_tokens,
                "gen_ai.usage.total_tokens": info.total_tokens,
                "dify.message.status": info.metadata.get("status"),
                "dify.message.error": info.error,
                "dify.message.from_source": info.metadata.get("from_source"),
                "dify.message.from_end_user_id": info.metadata.get("from_end_user_id"),
                "dify.message.from_account_id": info.metadata.get("from_account_id"),
                "dify.streaming": info.is_streaming_request,
                "dify.message.time_to_first_token": info.gen_ai_server_time_to_first_token,
                "dify.message.streaming_duration": info.llm_streaming_time_to_generate,
            }
        )

        if self._exporter.include_content:
            attrs["dify.message.inputs"] = self._maybe_json(info.inputs)
            attrs["dify.message.outputs"] = self._maybe_json(info.outputs)

        self._exporter.export_span(EnterpriseTelemetrySpan.MESSAGE_RUN, attrs, correlation_id=info.message_id)

        labels = {
            "tenant_id": info.metadata.get("tenant_id", ""),
            "app_id": info.metadata.get("app_id", ""),
            "model_provider": info.metadata.get("ls_provider", ""),
            "model_name": info.metadata.get("ls_model_name", ""),
        }
        self._exporter.increment_counter(EnterpriseTelemetryCounter.TOKENS, info.total_tokens, labels)
        self._exporter.increment_counter(
            EnterpriseTelemetryCounter.REQUESTS,
            1,
            {**labels, "type": "message", "status": info.metadata.get("status", "")},
        )

        if info.start_time and info.end_time:
            duration = (info.end_time - info.start_time).total_seconds()
            self._exporter.record_histogram(EnterpriseTelemetryHistogram.MESSAGE_DURATION, duration, labels)

        if info.gen_ai_server_time_to_first_token is not None:
            self._exporter.record_histogram(
                EnterpriseTelemetryHistogram.MESSAGE_TTFT, info.gen_ai_server_time_to_first_token, labels
            )

        if info.error:
            self._exporter.increment_counter(EnterpriseTelemetryCounter.ERRORS, 1, {**labels, "type": "message"})

    def _node_execution_trace(self, info: WorkflowNodeTraceInfo) -> None:
        attrs = {
            "dify.trace_id": info.trace_id,
            "dify.tenant_id": info.tenant_id,
            "dify.workflow.id": info.workflow_id,
            "dify.workflow.run_id": info.workflow_run_id,
            "dify.node.execution_id": info.node_execution_id,
            "dify.node.id": info.node_id,
            "dify.node.type": info.node_type,
            "dify.node.title": info.title,
            "dify.node.status": info.status,
            "dify.node.error": info.error,
            "dify.node.elapsed_time": info.elapsed_time,
            "dify.node.index": info.index,
            "dify.node.predecessor_node_id": info.predecessor_node_id,
            "gen_ai.usage.total_tokens": info.total_tokens,
            "dify.node.total_price": info.total_price,
            "dify.node.currency": info.currency,
            "gen_ai.provider.name": info.model_provider,
            "gen_ai.request.model": info.model_name,
            "gen_ai.usage.input_tokens": info.prompt_tokens,
            "gen_ai.usage.output_tokens": info.completion_tokens,
            "gen_ai.tool.name": info.tool_name,
            "dify.node.iteration_id": info.iteration_id,
            "dify.node.iteration_index": info.iteration_index,
            "dify.node.loop_id": info.loop_id,
            "dify.node.loop_index": info.loop_index,
            "dify.node.parallel_id": info.parallel_id,
        }

        if self._exporter.include_content:
            attrs["dify.node.inputs"] = self._maybe_json(info.node_inputs)
            attrs["dify.node.outputs"] = self._maybe_json(info.node_outputs)
            attrs["dify.node.process_data"] = self._maybe_json(info.process_data)

        trace_correlation_override: str | None = None
        parent_ctx = info.metadata.get("parent_trace_context")
        if parent_ctx and isinstance(parent_ctx, dict):
            trace_correlation_override = parent_ctx.get("parent_workflow_run_id")

        self._exporter.export_span(
            EnterpriseTelemetrySpan.NODE_EXECUTION,
            attrs,
            correlation_id=info.workflow_run_id,
            span_id_source=info.node_execution_id,
            start_time=info.start_time,
            end_time=info.end_time,
            trace_correlation_override=trace_correlation_override,
        )

        labels = {
            "tenant_id": info.tenant_id,
            "app_id": info.metadata.get("app_id", ""),
            "node_type": info.node_type,
            "model_provider": info.model_provider or "",
        }
        if info.total_tokens:
            token_labels = {**labels, "model_name": info.model_name or ""}
            self._exporter.increment_counter(EnterpriseTelemetryCounter.TOKENS, info.total_tokens, token_labels)
        self._exporter.increment_counter(
            EnterpriseTelemetryCounter.REQUESTS, 1, {**labels, "type": "node", "status": info.status}
        )
        self._exporter.record_histogram(EnterpriseTelemetryHistogram.NODE_DURATION, info.elapsed_time, labels)

        if info.error:
            self._exporter.increment_counter(EnterpriseTelemetryCounter.ERRORS, 1, {**labels, "type": "node"})

    def _tool_trace(self, info: ToolTraceInfo) -> None:
        attrs = self._common_attrs(info)
        attrs.update(
            {
                "gen_ai.tool.name": info.tool_name,
                "dify.tool.time_cost": info.time_cost,
                "dify.tool.error": info.error,
            }
        )

        if self._exporter.include_content:
            attrs["dify.tool.inputs"] = self._maybe_json(info.tool_inputs)
            attrs["dify.tool.outputs"] = info.tool_outputs
            attrs["dify.tool.parameters"] = self._maybe_json(info.tool_parameters)
            attrs["dify.tool.config"] = self._maybe_json(info.tool_config)

        self._exporter.export_span(EnterpriseTelemetrySpan.TOOL_EXECUTION, attrs, correlation_id=info.message_id)

        labels = {
            "tenant_id": info.metadata.get("tenant_id", ""),
            "app_id": info.metadata.get("app_id", ""),
            "tool_name": info.tool_name,
        }
        self._exporter.increment_counter(EnterpriseTelemetryCounter.REQUESTS, 1, {**labels, "type": "tool"})
        self._exporter.record_histogram(EnterpriseTelemetryHistogram.TOOL_DURATION, float(info.time_cost), labels)

        if info.error:
            self._exporter.increment_counter(EnterpriseTelemetryCounter.ERRORS, 1, {**labels, "type": "tool"})

    def _moderation_trace(self, info: ModerationTraceInfo) -> None:
        attrs = self._common_attrs(info)
        attrs.update(
            {
                "dify.moderation.flagged": info.flagged,
                "dify.moderation.action": info.action,
                "dify.moderation.preset_response": info.preset_response,
            }
        )

        if self._exporter.include_content:
            attrs["dify.moderation.query"] = info.query

        self._exporter.export_span(EnterpriseTelemetrySpan.MODERATION_CHECK, attrs, correlation_id=info.message_id)

        labels = {"tenant_id": info.metadata.get("tenant_id", ""), "app_id": info.metadata.get("app_id", "")}
        self._exporter.increment_counter(EnterpriseTelemetryCounter.REQUESTS, 1, {**labels, "type": "moderation"})

    def _suggested_question_trace(self, info: SuggestedQuestionTraceInfo) -> None:
        attrs = self._common_attrs(info)
        attrs.update(
            {
                "gen_ai.usage.total_tokens": info.total_tokens,
                "dify.suggested_question.status": info.status,
                "dify.suggested_question.error": info.error,
                "gen_ai.provider.name": info.model_provider,
                "gen_ai.request.model": info.model_id,
                "dify.suggested_question.count": len(info.suggested_question),
            }
        )

        if self._exporter.include_content:
            attrs["dify.suggested_question.questions"] = self._maybe_json(info.suggested_question)

        self._exporter.export_span(
            EnterpriseTelemetrySpan.SUGGESTED_QUESTION_GENERATION, attrs, correlation_id=info.message_id
        )

        labels = {"tenant_id": info.metadata.get("tenant_id", ""), "app_id": info.metadata.get("app_id", "")}
        self._exporter.increment_counter(
            EnterpriseTelemetryCounter.REQUESTS, 1, {**labels, "type": "suggested_question"}
        )

    def _dataset_retrieval_trace(self, info: DatasetRetrievalTraceInfo) -> None:
        attrs = self._common_attrs(info)
        attrs["dify.dataset.error"] = info.error

        if self._exporter.include_content:
            attrs["dify.dataset.documents"] = self._maybe_json(info.documents)

        self._exporter.export_span(EnterpriseTelemetrySpan.DATASET_RETRIEVAL, attrs, correlation_id=info.message_id)

        labels = {"tenant_id": info.metadata.get("tenant_id", ""), "app_id": info.metadata.get("app_id", "")}
        self._exporter.increment_counter(
            EnterpriseTelemetryCounter.REQUESTS, 1, {**labels, "type": "dataset_retrieval"}
        )

    def _generate_name_trace(self, info: GenerateNameTraceInfo) -> None:
        attrs = self._common_attrs(info)
        attrs["dify.conversation.id"] = info.conversation_id

        if self._exporter.include_content:
            attrs["dify.generate_name.inputs"] = self._maybe_json(info.inputs)
            attrs["dify.generate_name.outputs"] = self._maybe_json(info.outputs)

        self._exporter.export_span(
            EnterpriseTelemetrySpan.GENERATE_NAME_EXECUTION, attrs, correlation_id=info.conversation_id
        )

        labels = {"tenant_id": info.tenant_id, "app_id": info.metadata.get("app_id", "")}
        self._exporter.increment_counter(EnterpriseTelemetryCounter.REQUESTS, 1, {**labels, "type": "generate_name"})
