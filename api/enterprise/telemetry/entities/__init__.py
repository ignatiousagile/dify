from enum import StrEnum


class EnterpriseTelemetrySpan(StrEnum):
    WORKFLOW_RUN = "dify.workflow.run"
    NODE_EXECUTION = "dify.node.execution"
    MESSAGE_RUN = "dify.message.run"
    TOOL_EXECUTION = "dify.tool.execution"
    DATASET_RETRIEVAL = "dify.dataset.retrieval"
    MODERATION_CHECK = "dify.moderation.check"
    SUGGESTED_QUESTION_GENERATION = "dify.suggested_question.generation"
    GENERATE_NAME_EXECUTION = "dify.generate_name.execution"
    APP_CREATED = "dify.app.created"
    APP_DELETED = "dify.app.deleted"
    APP_UPDATED = "dify.app.updated"
    FEEDBACK_CREATED = "dify.feedback.created"


class EnterpriseTelemetryCounter(StrEnum):
    TOKENS = "tokens"
    REQUESTS = "requests"
    ERRORS = "errors"
    FEEDBACK = "feedback"


class EnterpriseTelemetryHistogram(StrEnum):
    WORKFLOW_DURATION = "workflow_duration"
    NODE_DURATION = "node_duration"
    MESSAGE_DURATION = "message_duration"
    MESSAGE_TTFT = "message_ttft"
    TOOL_DURATION = "tool_duration"


__all__ = [
    "EnterpriseTelemetryCounter",
    "EnterpriseTelemetryHistogram",
    "EnterpriseTelemetrySpan",
]
