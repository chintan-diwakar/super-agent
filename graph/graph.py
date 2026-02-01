"""Main LangGraph Definition for Super Agent - Justice League Edition!

The Justice League of Super Agents:
- SUPERMAN 🦸‍♂️ (Supervisor) - Routes requests to the right hero
- WONDER WOMAN 🦸‍♀️ (HR Agent) - Birthdays, celebrations, games
- BATMAN 🦇 (Product Agent) - Projects, tasks, dashboards
- THE FLASH ⚡ (Scheduler Agent) - Reminders, alarms, scheduling

Agents can collaborate and hand off to each other for complex requests!
"""

import logging
from typing import Optional

from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import MemorySaver

from .state import AgentState
from .agents import (
    supervisor_node,
    hr_agent_node,
    product_agent_node,
    scheduler_agent_node,
    respond_node,
    format_response_node,
    hr_tool_node,
    product_tool_node,
    scheduler_tool_node,
    route_supervisor,
    should_continue_hr,
    should_continue_product,
    should_continue_scheduler,
    # Dynamic/custom agent support
    custom_agent_node,
    custom_tool_node,
    should_continue_custom_agent,
)
from .tools import set_database

logger = logging.getLogger(__name__)


def create_super_agent_graph(db, checkpointer=None):
    """
    Create the Super Agent LangGraph.

    Args:
        db: Database instance
        checkpointer: Optional checkpointer for state persistence

    Returns:
        Compiled LangGraph
    """
    # Set database for tools
    set_database(db)

    # Create the graph
    workflow = StateGraph(AgentState)

    # Add nodes
    workflow.add_node("supervisor", supervisor_node)
    workflow.add_node("hr_agent", hr_agent_node)
    workflow.add_node("product_agent", product_agent_node)
    workflow.add_node("scheduler_agent", scheduler_agent_node)
    workflow.add_node("custom_agent", custom_agent_node)  # Dynamic handler for all custom agents
    workflow.add_node("respond", respond_node)
    workflow.add_node("format_response", format_response_node)
    workflow.add_node("hr_tools", hr_tool_node)
    workflow.add_node("product_tools", product_tool_node)
    workflow.add_node("scheduler_tools", scheduler_tool_node)
    workflow.add_node("custom_tools", custom_tool_node)  # Tool node for custom agents

    # Set entry point
    workflow.add_edge(START, "supervisor")

    # Add conditional routing from supervisor
    workflow.add_conditional_edges(
        "supervisor",
        route_supervisor,
        {
            "hr_agent": "hr_agent",
            "product_agent": "product_agent",
            "scheduler_agent": "scheduler_agent",
            "custom_agent": "custom_agent",  # Route to dynamic custom agent handler
            "respond": "respond",
            "__end__": END
        }
    )

    # HR Agent (Wonder Woman) flow - can hand off to Batman or The Flash
    workflow.add_conditional_edges(
        "hr_agent",
        should_continue_hr,
        {
            "hr_tools": "hr_tools",
            "product_agent": "product_agent",  # Handoff to Batman
            "scheduler_agent": "scheduler_agent",  # Handoff to The Flash
            "format_response": "format_response"
        }
    )
    workflow.add_edge("hr_tools", "hr_agent")  # Loop back after tools

    # Product Agent (Batman) flow - can hand off to Wonder Woman or The Flash
    workflow.add_conditional_edges(
        "product_agent",
        should_continue_product,
        {
            "product_tools": "product_tools",
            "hr_agent": "hr_agent",  # Handoff to Wonder Woman
            "scheduler_agent": "scheduler_agent",  # Handoff to The Flash
            "format_response": "format_response"
        }
    )
    workflow.add_edge("product_tools", "product_agent")  # Loop back after tools

    # Scheduler Agent (The Flash) flow - can hand off to Wonder Woman or Batman
    workflow.add_conditional_edges(
        "scheduler_agent",
        should_continue_scheduler,
        {
            "scheduler_tools": "scheduler_tools",
            "hr_agent": "hr_agent",  # Handoff to Wonder Woman
            "product_agent": "product_agent",  # Handoff to Batman
            "format_response": "format_response"
        }
    )
    workflow.add_edge("scheduler_tools", "scheduler_agent")  # Loop back after tools

    # Custom Agent flow - dynamic handler for all user-created agents
    workflow.add_conditional_edges(
        "custom_agent",
        should_continue_custom_agent,
        {
            "custom_tools": "custom_tools",
            "hr_agent": "hr_agent",  # Handoff to Wonder Woman
            "product_agent": "product_agent",  # Handoff to Batman
            "scheduler_agent": "scheduler_agent",  # Handoff to The Flash
            "format_response": "format_response"
        }
    )
    workflow.add_edge("custom_tools", "custom_agent")  # Loop back after tools

    # Direct respond flow
    workflow.add_edge("respond", "format_response")

    # Final response
    workflow.add_edge("format_response", END)

    # Compile with optional checkpointer
    if checkpointer is None:
        checkpointer = MemorySaver()

    graph = workflow.compile(checkpointer=checkpointer)

    logger.info("Super Agent graph compiled successfully")
    return graph


class SuperAgentRunner:
    """Runner class for the Super Agent graph."""

    def __init__(self, db, checkpointer=None):
        """
        Initialize the Super Agent runner.

        Args:
            db: Database instance
            checkpointer: Optional checkpointer for persistence
        """
        self.db = db
        self.graph = create_super_agent_graph(db, checkpointer)
        self._thread_counter = 0

    def process_message(self, message: str, user_info: dict,
                       thread_id: str = None) -> dict:
        """
        Process a user message through the graph.

        Args:
            message: User's message text
            user_info: Dict with user info (slack_id, name, role)
            thread_id: Optional thread ID for conversation continuity

        Returns:
            Response dict with 'text' and 'blocks' for Slack
        """
        from langchain_core.messages import HumanMessage

        # Generate thread ID if not provided
        if thread_id is None:
            self._thread_counter += 1
            thread_id = f"thread_{user_info.get('slack_id', 'unknown')}_{self._thread_counter}"

        config = {"configurable": {"thread_id": thread_id}}

        # Check if there's existing state for this thread
        try:
            existing_state = self.graph.get_state(config)
            has_existing_conversation = existing_state and existing_state.values and existing_state.values.get("messages")
        except Exception:
            has_existing_conversation = False

        if has_existing_conversation:
            # Continue existing conversation - only pass new message
            # The add_messages reducer will append to existing messages
            input_state = {
                "messages": [HumanMessage(content=message)],
                # Update context that might have changed
                "user_name": user_info.get('name', 'Hero'),
                "slack_id": user_info.get('slack_id', ''),
                "channel_id": user_info.get('channel_id', ''),
                "is_channel_message": user_info.get('is_channel_message', False),
                # Reset action state for new turn
                "current_agent": None,
                "response": None,
                "error": None,
                "pending_action": None,
            }
            logger.info(f"Continuing conversation {thread_id} with {len(existing_state.values.get('messages', []))} previous messages")
        else:
            # New conversation - full initial state
            input_state = {
                "messages": [HumanMessage(content=message)],
                "user_id": str(user_info.get('db_id', '')),
                "user_name": user_info.get('name', 'Hero'),
                "user_role": user_info.get('role', 'employee'),
                "slack_id": user_info.get('slack_id', ''),
                "channel_id": user_info.get('channel_id', ''),
                "is_channel_message": user_info.get('is_channel_message', False),
                "current_agent": None,
                "intent": None,
                "last_task_id": user_info.get('last_task_id'),
                "last_project_id": user_info.get('last_project_id'),
                "action": None,
                "action_result": None,
                "response": None,
                "error": None,
                "pending_action": None,
                "disambiguation_items": None,
            }
            logger.info(f"Starting new conversation {thread_id}")

        try:
            result = self.graph.invoke(input_state, config)

            # Extract response
            response = result.get("response")
            if response:
                return response

            # Fallback response
            return {
                "text": "Super Agent processed your request!",
                "blocks": [{
                    "type": "section",
                    "text": {"type": "mrkdwn",
                            "text": "⚡ _Your request has been processed!_"}
                }]
            }

        except Exception as e:
            logger.error(f"Error processing message through graph: {e}", exc_info=True)
            return {
                "text": f"Super Agent encountered an error: {str(e)}",
                "blocks": [{
                    "type": "section",
                    "text": {"type": "mrkdwn",
                            "text": f"⚠️ *Even superheroes face challenges!*\n\n{str(e)}"}
                }]
            }

    def get_conversation_history(self, thread_id: str) -> list:
        """Get conversation history for a thread."""
        try:
            state = self.graph.get_state({"configurable": {"thread_id": thread_id}})
            return state.values.get("messages", [])
        except Exception:
            return []


# Singleton instance (initialized by gateway)
_super_agent: Optional[SuperAgentRunner] = None


def get_super_agent() -> Optional[SuperAgentRunner]:
    """Get the singleton Super Agent instance."""
    return _super_agent


def initialize_super_agent(db, checkpointer=None) -> SuperAgentRunner:
    """Initialize the singleton Super Agent."""
    global _super_agent
    # Use MemorySaver for conversation continuity if no checkpointer provided
    if checkpointer is None:
        checkpointer = MemorySaver()
        logger.info("Using MemorySaver for conversation memory")
    _super_agent = SuperAgentRunner(db, checkpointer)
    return _super_agent
