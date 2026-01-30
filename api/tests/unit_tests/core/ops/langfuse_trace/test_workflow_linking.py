from datetime import datetime
from unittest.mock import MagicMock, Mock, patch

import pytest

from core.ops.entities.trace_entity import TraceTaskName, WorkflowTraceInfo
from core.ops.langfuse_trace.langfuse_trace import LangFuseDataTrace


@pytest.fixture
def langfuse_trace():
    config = Mock()
    config.public_key = "test_public_key"
    config.secret_key = "test_secret_key"
    config.host = "http://localhost:8000"

    with patch("core.ops.langfuse_trace.langfuse_trace.Langfuse"):
        trace = LangFuseDataTrace(config)
        trace.add_trace = Mock()
        trace.add_span = Mock()
        trace.add_generation = Mock()
        trace.get_service_account_with_tenant = Mock(return_value=Mock())

    return trace


@pytest.fixture
def base_workflow_trace_info():
    return WorkflowTraceInfo(
        workflow_id="workflow-1",
        tenant_id="tenant-1",
        workflow_run_id="workflow-run-1",
        workflow_run_elapsed_time=1.0,
        workflow_run_status="succeeded",
        workflow_run_inputs={"input": "test"},
        workflow_run_outputs={"output": "result"},
        workflow_run_version="1.0",
        error="",
        total_tokens=100,
        file_list=[],
        query="test query",
        metadata={"app_id": "app-1", "user_id": "user-1"},
        start_time=datetime.now(),
        end_time=datetime.now(),
    )


def test_chatbot_mode_with_parent_trace_context(langfuse_trace, base_workflow_trace_info):
    """Test nested workflow in chatbot mode (conversation_id → message_id lookup)."""
    parent_trace_context = {
        "trace_id": "parent-trace-1",
        "parent_node_execution_id": "parent-node-1",
        "parent_workflow_run_id": "parent-workflow-1",
        "parent_conversation_id": "conversation-1",
        "parent_app_id": "parent-app-1",
    }

    base_workflow_trace_info.metadata["parent_trace_context"] = parent_trace_context
    base_workflow_trace_info.conversation_id = "conversation-1"

    with (
        patch("core.ops.langfuse_trace.langfuse_trace.DifyCoreRepositoryFactory") as mock_factory,
        patch("core.ops.langfuse_trace.langfuse_trace.sessionmaker") as mock_sessionmaker,
        patch("core.ops.langfuse_trace.langfuse_trace.db") as mock_db,
    ):
        mock_engine = Mock()
        mock_db.engine = mock_engine

        mock_session = Mock()
        mock_session.scalar.return_value = "message-id-1"

        mock_session_instance = MagicMock()
        mock_session_instance.__enter__ = Mock(return_value=mock_session)
        mock_session_instance.__exit__ = Mock(return_value=None)

        mock_sessionmaker.return_value = Mock(return_value=mock_session_instance)

        mock_repo = Mock()
        mock_repo.get_by_workflow_run.return_value = []
        mock_factory.create_workflow_node_execution_repository.return_value = mock_repo

        langfuse_trace.workflow_trace(base_workflow_trace_info)

        langfuse_trace.add_trace.assert_not_called()
        langfuse_trace.add_span.assert_called_once()

        span_call = langfuse_trace.add_span.call_args[1]["langfuse_span_data"]
        assert span_call.id == "workflow-run-1"
        assert span_call.name == TraceTaskName.WORKFLOW_TRACE
        assert span_call.trace_id == "message-id-1"
        assert span_call.parent_observation_id == "parent-node-1"


def test_completion_mode_with_parent_trace_context(langfuse_trace, base_workflow_trace_info):
    """Test nested workflow in completion mode (no conversation_id, use workflow_run_id)."""
    parent_trace_context = {
        "trace_id": "parent-trace-1",
        "parent_node_execution_id": "parent-node-1",
        "parent_workflow_run_id": "parent-workflow-1",
        "parent_conversation_id": None,
        "parent_app_id": "parent-app-1",
    }

    base_workflow_trace_info.metadata["parent_trace_context"] = parent_trace_context
    base_workflow_trace_info.conversation_id = None

    with (
        patch("core.ops.langfuse_trace.langfuse_trace.DifyCoreRepositoryFactory") as mock_factory,
        patch("core.ops.langfuse_trace.langfuse_trace.db") as mock_db,
    ):
        mock_engine = Mock()
        mock_db.engine = mock_engine

        mock_repo = Mock()
        mock_repo.get_by_workflow_run.return_value = []
        mock_factory.create_workflow_node_execution_repository.return_value = mock_repo

        langfuse_trace.workflow_trace(base_workflow_trace_info)

        langfuse_trace.add_trace.assert_not_called()
        langfuse_trace.add_span.assert_called_once()

        span_call = langfuse_trace.add_span.call_args[1]["langfuse_span_data"]
        assert span_call.id == "workflow-run-1"
        assert span_call.name == TraceTaskName.WORKFLOW_TRACE
        assert span_call.trace_id == "parent-workflow-1"
        assert span_call.parent_observation_id == "parent-node-1"


def test_chatbot_mode_message_id_lookup_returns_none(langfuse_trace, base_workflow_trace_info):
    """Test nested workflow in chatbot mode but DB returns None (fallback to workflow_run_id)."""
    parent_trace_context = {
        "trace_id": "parent-trace-1",
        "parent_node_execution_id": "parent-node-1",
        "parent_workflow_run_id": "parent-workflow-1",
        "parent_conversation_id": "conversation-1",
        "parent_app_id": "parent-app-1",
    }

    base_workflow_trace_info.metadata["parent_trace_context"] = parent_trace_context
    base_workflow_trace_info.conversation_id = "conversation-1"

    with (
        patch("core.ops.langfuse_trace.langfuse_trace.DifyCoreRepositoryFactory") as mock_factory,
        patch("core.ops.langfuse_trace.langfuse_trace.sessionmaker") as mock_sessionmaker,
        patch("core.ops.langfuse_trace.langfuse_trace.db") as mock_db,
    ):
        mock_engine = Mock()
        mock_db.engine = mock_engine

        mock_session = Mock()
        mock_session.scalar.return_value = None

        mock_session_instance = MagicMock()
        mock_session_instance.__enter__ = Mock(return_value=mock_session)
        mock_session_instance.__exit__ = Mock(return_value=None)

        mock_sessionmaker.return_value = Mock(return_value=mock_session_instance)

        mock_repo = Mock()
        mock_repo.get_by_workflow_run.return_value = []
        mock_factory.create_workflow_node_execution_repository.return_value = mock_repo

        langfuse_trace.workflow_trace(base_workflow_trace_info)

        langfuse_trace.add_trace.assert_not_called()
        langfuse_trace.add_span.assert_called_once()

        span_call = langfuse_trace.add_span.call_args[1]["langfuse_span_data"]
        assert span_call.id == "workflow-run-1"
        assert span_call.name == TraceTaskName.WORKFLOW_TRACE
        assert span_call.trace_id == "parent-workflow-1"
        assert span_call.parent_observation_id == "parent-node-1"


def test_no_parent_trace_context_creates_top_level_trace(langfuse_trace, base_workflow_trace_info):
    """Test existing behavior when no parent_trace_context (creates top-level trace)."""
    base_workflow_trace_info.metadata.pop("parent_trace_context", None)
    base_workflow_trace_info.message_id = None
    base_workflow_trace_info.conversation_id = None

    with (
        patch("core.ops.langfuse_trace.langfuse_trace.DifyCoreRepositoryFactory") as mock_factory,
        patch("core.ops.langfuse_trace.langfuse_trace.db") as mock_db,
    ):
        mock_engine = Mock()
        mock_db.engine = mock_engine

        mock_repo = Mock()
        mock_repo.get_by_workflow_run.return_value = []
        mock_factory.create_workflow_node_execution_repository.return_value = mock_repo

        langfuse_trace.workflow_trace(base_workflow_trace_info)

        langfuse_trace.add_trace.assert_called_once()
        langfuse_trace.add_span.assert_not_called()

        trace_call = langfuse_trace.add_trace.call_args[1]["langfuse_trace_data"]
        assert trace_call.id == "workflow-run-1"
        assert trace_call.name == TraceTaskName.WORKFLOW_TRACE
        assert trace_call.tags == ["workflow"]
