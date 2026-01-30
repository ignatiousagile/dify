"""
Unit tests for LangSmith workflow linking with parent_trace_context.

This module tests cross-workflow trace linking functionality:
- Inner workflow creation with parent_trace_context
- Trace ID resolution from conversation_id
- Fallback behavior when message_id lookup returns None
- Backward compatibility when parent_trace_context is absent
"""

from datetime import datetime
from unittest.mock import MagicMock, patch

import pytest

from core.ops.entities.config_entity import LangSmithConfig
from core.ops.entities.trace_entity import TraceTaskName, WorkflowTraceInfo
from core.ops.langsmith_trace.langsmith_trace import LangSmithDataTrace


class TestWorkflowLinking:
    """Test cross-workflow trace linking with parent_trace_context."""

    @pytest.fixture
    def langsmith_config(self):
        """Create a mock LangSmith configuration."""
        return LangSmithConfig(
            api_key="test_key",
            project="test_project",
            endpoint="https://api.smith.langchain.com",
        )

    @pytest.fixture
    def langsmith_trace(self, langsmith_config):
        """Create a LangSmithDataTrace instance with mocked client."""
        with patch("core.ops.langsmith_trace.langsmith_trace.Client"):
            trace = LangSmithDataTrace(langsmith_config)
            trace.add_run = MagicMock()
            return trace

    @pytest.fixture
    def base_workflow_trace_info(self):
        """Create base WorkflowTraceInfo for testing."""
        return WorkflowTraceInfo(
            workflow_id="test_workflow_id",
            tenant_id="test_tenant_id",
            workflow_run_id="inner_workflow_run_id",
            workflow_run_elapsed_time=1.5,
            workflow_run_status="success",
            workflow_run_inputs={"input": "test"},
            workflow_run_outputs={"output": "result"},
            workflow_run_version="1.0",
            total_tokens=100,
            file_list=[],
            query="test query",
            metadata={},
            workflow_data=MagicMock(
                created_at=datetime.now(),
                finished_at=datetime.now(),
            ),
        )

    def test_chatbot_mode_with_parent_trace_context(self, langsmith_trace, base_workflow_trace_info):
        """Test inner workflow creation with parent_trace_context in chatbot mode.

        Asserts:
        - Inner workflow run created with outer message_id as trace_id
        - parent_run_id set to outer tool node execution ID
        - Message run NOT created (inner workflow only)
        """
        # Arrange
        outer_message_id = "outer_message_id"
        outer_node_execution_id = "outer_node_execution_id"
        parent_conversation_id = "parent_conversation_id"
        parent_workflow_run_id = "parent_workflow_run_id"

        base_workflow_trace_info.metadata = {
            "parent_trace_context": {
                "parent_conversation_id": parent_conversation_id,
                "parent_workflow_run_id": parent_workflow_run_id,
                "parent_node_execution_id": outer_node_execution_id,
            },
            "app_id": "test_app_id",
        }

        with patch("core.ops.langsmith_trace.langsmith_trace.db") as mock_db:
            mock_session = MagicMock()
            mock_db.engine = MagicMock()

            with patch("core.ops.langsmith_trace.langsmith_trace.sessionmaker") as mock_sessionmaker:
                mock_sessionmaker.return_value.return_value.__enter__.return_value = mock_session
                mock_session.scalar.return_value = outer_message_id

                with patch("core.ops.langsmith_trace.langsmith_trace.DifyCoreRepositoryFactory"):
                    with patch("core.ops.langsmith_trace.langsmith_trace.select"):
                        with patch.object(langsmith_trace, "get_service_account_with_tenant"):
                            # Act
                            langsmith_trace.workflow_trace(base_workflow_trace_info)

        # Assert
        assert langsmith_trace.add_run.call_count == 1
        workflow_run_call = langsmith_trace.add_run.call_args_list[0]
        workflow_run = workflow_run_call[0][0]

        assert workflow_run.trace_id == outer_message_id
        assert workflow_run.parent_run_id == outer_node_execution_id
        assert workflow_run.id == "inner_workflow_run_id"
        assert workflow_run.name == TraceTaskName.WORKFLOW_TRACE

    def test_completion_mode_with_parent_trace_context(self, langsmith_trace, base_workflow_trace_info):
        """Test inner workflow creation with parent_trace_context in completion mode.

        Asserts:
        - Inner workflow run created with outer workflow_run_id as trace_id
        - parent_run_id set to outer tool node execution ID
        - No database query attempted (no parent_conversation_id)
        """
        # Arrange
        outer_node_execution_id = "outer_node_execution_id"
        parent_workflow_run_id = "parent_workflow_run_id"

        base_workflow_trace_info.metadata = {
            "parent_trace_context": {
                "parent_workflow_run_id": parent_workflow_run_id,
                "parent_node_execution_id": outer_node_execution_id,
            },
            "app_id": "test_app_id",
        }

        with patch("core.ops.langsmith_trace.langsmith_trace.db"):
            with patch("core.ops.langsmith_trace.langsmith_trace.DifyCoreRepositoryFactory"):
                with patch.object(langsmith_trace, "get_service_account_with_tenant"):
                    # Act
                    langsmith_trace.workflow_trace(base_workflow_trace_info)

        # Assert
        assert langsmith_trace.add_run.call_count == 1
        workflow_run_call = langsmith_trace.add_run.call_args_list[0]
        workflow_run = workflow_run_call[0][0]

        assert workflow_run.trace_id == parent_workflow_run_id
        assert workflow_run.parent_run_id == outer_node_execution_id
        assert workflow_run.id == "inner_workflow_run_id"

    def test_chatbot_mode_db_returns_none_fallback(self, langsmith_trace, base_workflow_trace_info):
        """Test fallback to workflow_run_id when message_id lookup returns None.

        Asserts:
        - When DB query returns None, trace_id falls back to parent_workflow_run_id
        - parent_run_id still set to outer tool node execution ID
        """
        # Arrange
        outer_node_execution_id = "outer_node_execution_id"
        parent_workflow_run_id = "parent_workflow_run_id"
        parent_conversation_id = "parent_conversation_id"

        base_workflow_trace_info.metadata = {
            "parent_trace_context": {
                "parent_conversation_id": parent_conversation_id,
                "parent_workflow_run_id": parent_workflow_run_id,
                "parent_node_execution_id": outer_node_execution_id,
            },
            "app_id": "test_app_id",
        }

        with patch("core.ops.langsmith_trace.langsmith_trace.db") as mock_db:
            mock_session = MagicMock()
            mock_db.engine = MagicMock()

            with patch("core.ops.langsmith_trace.langsmith_trace.sessionmaker") as mock_sessionmaker:
                mock_sessionmaker.return_value.return_value.__enter__.return_value = mock_session
                mock_session.scalar.return_value = None

                with patch("core.ops.langsmith_trace.langsmith_trace.DifyCoreRepositoryFactory"):
                    with patch("core.ops.langsmith_trace.langsmith_trace.select"):
                        with patch.object(langsmith_trace, "get_service_account_with_tenant"):
                            # Act
                            langsmith_trace.workflow_trace(base_workflow_trace_info)

        # Assert
        assert langsmith_trace.add_run.call_count == 1
        workflow_run_call = langsmith_trace.add_run.call_args_list[0]
        workflow_run = workflow_run_call[0][0]

        assert workflow_run.trace_id == parent_workflow_run_id
        assert workflow_run.parent_run_id == outer_node_execution_id

    def test_no_parent_trace_context_backward_compat(self, langsmith_trace, base_workflow_trace_info):
        """Test backward compatibility when parent_trace_context is absent.

        Asserts:
        - Message run created if message_id exists
        - Workflow run created with message_id as parent_run_id
        - Existing behavior unchanged
        """
        # Arrange
        message_id = "test_message_id"
        base_workflow_trace_info.message_id = message_id
        base_workflow_trace_info.metadata = {"app_id": "test_app_id"}

        with patch("core.ops.langsmith_trace.langsmith_trace.db"):
            with patch("core.ops.langsmith_trace.langsmith_trace.DifyCoreRepositoryFactory"):
                with patch.object(langsmith_trace, "get_service_account_with_tenant"):
                    # Act
                    langsmith_trace.workflow_trace(base_workflow_trace_info)

        # Assert - should create both message_run and workflow_run
        assert langsmith_trace.add_run.call_count == 2

        message_run_call = langsmith_trace.add_run.call_args_list[0]
        message_run = message_run_call[0][0]
        assert message_run.id == message_id
        assert message_run.name == TraceTaskName.MESSAGE_TRACE
        assert message_run.parent_run_id is None

        workflow_run_call = langsmith_trace.add_run.call_args_list[1]
        workflow_run = workflow_run_call[0][0]
        assert workflow_run.parent_run_id == message_id
        assert workflow_run.id == "inner_workflow_run_id"
