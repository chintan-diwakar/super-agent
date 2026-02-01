"""Super Agent LangGraph Module.

This module provides the core LangGraph-based routing and agent orchestration
for Super Agent - the workplace superhero!

Components:
- AgentState: State schema for the graph
- SuperAgentRunner: Main runner class for processing messages
- SuperAgentVectorStore: ChromaDB-based semantic search
"""

from .state import AgentState, SupervisorDecision, ToolResult
from .graph import (
    create_super_agent_graph,
    SuperAgentRunner,
    get_super_agent,
    initialize_super_agent,
)
from .vector_store import (
    SuperAgentVectorStore,
    get_vector_store,
    initialize_vector_store,
)
from .tools import set_database, set_slack_client, HR_TOOLS, PRODUCT_TOOLS, SCHEDULER_TOOLS, ALL_TOOLS

__all__ = [
    # State
    "AgentState",
    "SupervisorDecision",
    "ToolResult",
    # Graph
    "create_super_agent_graph",
    "SuperAgentRunner",
    "get_super_agent",
    "initialize_super_agent",
    # Vector Store
    "SuperAgentVectorStore",
    "get_vector_store",
    "initialize_vector_store",
    # Tools
    "set_database",
    "set_slack_client",
    "HR_TOOLS",
    "PRODUCT_TOOLS",
    "SCHEDULER_TOOLS",
    "ALL_TOOLS",
]
