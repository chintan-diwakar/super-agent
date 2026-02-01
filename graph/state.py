"""LangGraph State Definition for Super Agent."""

from typing import Annotated, Literal, Optional, TypedDict, Sequence
from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages


class AgentState(TypedDict):
    """State schema for the Super Agent graph."""

    # Conversation messages with automatic merging
    messages: Annotated[Sequence[BaseMessage], add_messages]

    # User context
    user_id: str
    user_name: str
    user_role: str
    slack_id: str
    channel_id: Optional[str]  # Channel ID if message from channel
    is_channel_message: Optional[bool]  # True if message is from a channel (not DM)

    # Routing information
    current_agent: Optional[Literal["hr", "product", "scheduler", "supervisor"]]
    intent: Optional[str]

    # Context from previous interactions
    last_task_id: Optional[int]
    last_project_id: Optional[int]

    # Action tracking
    action: Optional[str]
    action_result: Optional[dict]

    # Response to send back to user
    response: Optional[dict]

    # Error handling
    error: Optional[str]

    # For multi-step workflows
    pending_action: Optional[str]
    disambiguation_items: Optional[list]

    # Agent-to-Agent Communication
    handoff_to: Optional[Literal["hr", "product", "scheduler", "supervisor"]]
    handoff_message: Optional[str]
    collaboration_context: Optional[dict]  # Shared context between agents


class SupervisorDecision(TypedDict):
    """Output schema for supervisor routing decisions."""
    next_agent: Literal["hr", "product", "scheduler", "respond", "end"]
    reasoning: str


class ToolResult(TypedDict):
    """Standard result from tool execution."""
    success: bool
    data: Optional[dict]
    error: Optional[str]
    message: str
