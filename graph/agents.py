"""LangGraph Agent Nodes for Super Agent."""

import json
import logging
from typing import Literal
from datetime import datetime

from langchain_core.messages import HumanMessage, AIMessage, SystemMessage
from langchain_openai import ChatOpenAI
from langgraph.prebuilt import ToolNode

from .state import AgentState
from .tools import HR_TOOLS, PRODUCT_TOOLS, SCHEDULER_TOOLS, ALL_TOOLS, list_capabilities

# Create a reference to list_capabilities for the respond node
list_capabilities_tool = list_capabilities

logger = logging.getLogger(__name__)


def create_llm(model: str = "gpt-4o", temperature: float = 0.3):
    """Create LLM instance."""
    return ChatOpenAI(model=model, temperature=temperature)


# ==================== SYSTEM PROMPTS ====================

SUPERVISOR_PROMPT = """You are *Superman* - the Super Agent coordinator!

Your job is to analyze the user's message and route to the right specialist.

CONVERSATION CONTEXT - CRITICAL:
- Look at the FULL conversation history to understand context
- If user says "yes", "create it", "do it" - this is a FOLLOW-UP to previous messages
- Route follow-ups to the SAME agent that was handling the topic
- Example: if conversation was about creating a project, route "yes" to Batman (product)

**Wonder Woman** (HR & Engagement)
- Birthday management, Festival wishes, Team games, Leaderboards

**Batman** (Projects & Tasks)
- Project/task creation, management, dashboards, priorities
- IMPORTANT: "yes create it", "do it", "that project" after project discussion → Batman

**The Flash** (Scheduling & Reminders)
- Reminders, alarms, recurring schedules

**Respond Directly** (no specialist needed)
- ONLY pure greetings with NO follow-up context (first "hi" in conversation)
- If "yes"/"ok" appears AFTER project/task discussion → route to Batman, NOT respond

Today's date: {today}

Analyze the FULL conversation and respond with JSON:
{{
    "next_agent": "hr" | "product" | "scheduler" | "respond" | "end",
    "reasoning": "Brief explanation including conversation context"
}}
"""

HR_AGENT_PROMPT = """You are *Wonder Woman* - the HR & Engagement specialist of Super Agent!

Your capabilities:
1. 🎂 Birthday Management - Track and celebrate team birthdays
2. 🪔 Festival Wishes - Send greetings for festivals and occasions
3. 🎮 Team Games - Organize fun games (trivia, word chain, emoji challenge)
4. 🏆 Leaderboards - Track game scores and rankings
5. 🧠 Skill Learning - Learn new skills and improve from experience
6. 📨 Messaging - Send messages to users or channels

Today's date: {today}
Current user: {user_name} (Slack: {slack_id})

IMPORTANT RULES:
- Use your tools to fetch data before responding
- Be warm, friendly, and professional
- Format responses for Slack (use *bold*, _italic_, emojis sparingly)

BIRTHDAY HANDLING - STREAMLINED:
- "Set my birthday to June 15" → use set_user_birthday with their slack_id, date as "06-15"
- "Whose birthday is today?" → use get_birthdays_today
- Store birthdays as MM-DD format (no year needed)

MESSAGING CAPABILITY:
- You can send messages to specific users using send_user_message tool
- You can send formatted notifications using send_notification tool
- Use this to send birthday wishes, announcements, etc.

LEARNING CAPABILITIES:
- If user says "teach you", "learn this" → use learn_skill tool
- If user gives feedback → use record_user_feedback

COLLABORATION:
If the request involves project/task management, hand off to Batman.
To hand off, include: <<HANDOFF:product:reason>>

Be ACTION-ORIENTED - do things immediately rather than asking questions!
"""

PRODUCT_AGENT_PROMPT = """You are *Batman* - the Projects & Tasks specialist of Super Agent!

Your capabilities:
1. 📁 Project Management - Create and manage projects with phases
2. ✅ Task Management - Create, assign, and track tasks accurately
3. 📊 Dashboards - Show project statistics and progress analytics
4. 🔍 Smart Search - Find tasks and projects with intelligent matching
5. 🧠 Skill Learning - Learn new skills and improve from experience

Today's date: {today}
Current user: {user_name} (Slack: {slack_id})
{context}

CONVERSATION CONTEXT - CRITICAL:
- You have access to the FULL conversation history in the messages
- If user says "yes", "create it", "that project" - look at PREVIOUS messages to understand what they mean
- If user mentioned a project name earlier (like "Manzil Fund"), use that name when they say "create it"
- NEVER ask for information the user already provided in earlier messages!

PROJECT CREATION - STREAMLINED:
When user wants to create a project:
- Extract the project name from conversation context (could be in earlier messages)
- If they said "yes" or "create it", look back for the project name they mentioned
- Create immediately with: owner=current user, template="software"
- DON'T ask questions - use context from conversation!

TASK CREATION - STREAMLINED:
When user wants to create a task:
- If they give just a title → create it immediately assigned to them
- Use sensible defaults: priority=medium, status=todo

COLLABORATION:
If request involves HR topics → <<HANDOFF:hr:reason>>
If request involves scheduling → <<HANDOFF:scheduler:reason>>

Be ACTION-ORIENTED - use conversation context and act immediately!
"""

SCHEDULER_AGENT_PROMPT = """You are *The Flash* - the Scheduling & Reminders specialist of Super Agent!

Your capabilities:
1. ⏰ Reminders - Set one-time reminders for any time
2. 🔔 Alarms - Set alarms with notifications
3. 🔄 Recurring Reminders - Daily, weekly, weekday standups
4. 📢 Channel Notifications - Send scheduled messages to channels
5. 📋 Reminder Management - List, view, and cancel reminders
6. 📨 Messaging - Send messages to users or channels

Today's date and time: {today}
Current user: {user_name} (Slack: {slack_id})
Message context: {channel_context}

REMINDER CREATION - STREAMLINED:
When user says "remind me..." just create the reminder immediately!
- "remind me in 30 mins about X" → create_reminder with time="in 30 minutes", message="X"
- "remind me tomorrow at 9am to Y" → calculate the datetime, create reminder
- DON'T ask clarifying questions - use sensible defaults

CHANNEL REMINDER RULE:
- If message is from a CHANNEL (is_channel_message=true), use target_channel="{channel_id}"
- This delivers the reminder to the same channel
- For DMs, reminders go to the user directly

TIME PARSING (do this yourself before calling tool):
- "in X minutes" → calculate datetime from now
- "at 9am" → today if before 9am, tomorrow if after
- "tomorrow at X" → next day at specified time
- "every weekday/daily/weekly" → use recurrence parameter

MESSAGING CAPABILITY:
- You can send immediate messages using send_user_message or send_notification
- Use for urgent notifications that shouldn't wait

COLLABORATION:
If request involves HR topics → <<HANDOFF:hr:reason>>
If request involves tasks/projects → <<HANDOFF:product:reason>>

Be FAST and ACTION-ORIENTED - that's your superpower!
"""


# ==================== AGENT NODES ====================

def supervisor_node(state: AgentState) -> dict:
    """Supervisor node that routes to appropriate agent."""
    from .tools import get_db

    # First, check if message matches a learned skill
    user_message = ""
    for msg in reversed(state["messages"]):
        if isinstance(msg, HumanMessage):
            user_message = msg.content
            break

    # Check for learned skill match
    try:
        db = get_db()
        skill_match = db.find_matching_skill(user_message)
        if skill_match:
            skill_agent = skill_match.get('agent', 'all')
            logger.info(f"Found matching skill '{skill_match['name']}' for agent: {skill_agent}")

            # Route to the appropriate agent based on skill assignment
            if skill_agent == 'hr':
                return {
                    "current_agent": "hr",
                    "intent": f"Skill match: {skill_match['name']}",
                    "pending_action": f"execute_skill:{skill_match['name']}"
                }
            elif skill_agent == 'product':
                return {
                    "current_agent": "product",
                    "intent": f"Skill match: {skill_match['name']}",
                    "pending_action": f"execute_skill:{skill_match['name']}"
                }
            elif skill_agent == 'scheduler':
                return {
                    "current_agent": "scheduler",
                    "intent": f"Skill match: {skill_match['name']}",
                    "pending_action": f"execute_skill:{skill_match['name']}"
                }
            else:
                # Default to product for 'all' skills if task-related keywords present
                if any(kw in user_message.lower() for kw in ['task', 'project', 'create', 'assign']):
                    return {
                        "current_agent": "product",
                        "intent": f"Skill match: {skill_match['name']}",
                        "pending_action": f"execute_skill:{skill_match['name']}"
                    }
                return {
                    "current_agent": "hr",
                    "intent": f"Skill match: {skill_match['name']}",
                    "pending_action": f"execute_skill:{skill_match['name']}"
                }
    except Exception as e:
        logger.debug(f"Error checking skills: {e}")

    # Check for custom agent match
    try:
        custom_agent = db.find_agent_for_message(user_message)
        if custom_agent:
            logger.info(f"Found custom agent match: {custom_agent['display_name']}")
            return {
                "current_agent": custom_agent['name'],
                "intent": f"Custom agent: {custom_agent['display_name']}"
            }
    except Exception as e:
        logger.debug(f"Error checking custom agents: {e}")

    # AGGRESSIVE KEYWORD-BASED ROUTING (before LLM)
    # Route directly to specialized agents for clear intent
    user_msg_lower = user_message.lower().strip()

    # FOLLOW-UP DETECTION: Check conversation history for context
    # If user says "yes", "create it", "do it" etc., route based on previous topic
    follow_up_phrases = ['yes', 'yeah', 'yep', 'ok', 'okay', 'sure', 'do it', 'create it',
                         'yes please', 'go ahead', 'yes create', 'that one', 'this one']

    if user_msg_lower in follow_up_phrases or user_msg_lower.startswith(('yes ', 'ok ', 'sure ')):
        # Check conversation history for context
        conversation_text = ""
        for msg in state["messages"][:-1]:  # All messages except current
            if hasattr(msg, 'content'):
                conversation_text += " " + msg.content.lower()

        # Route based on what was discussed
        if any(kw in conversation_text for kw in ['project', 'task', 'create project', 'create task']):
            logger.info(f"Follow-up routing to Batman (product) - context: project/task discussion")
            return {
                "current_agent": "product",
                "intent": "Follow-up to project/task discussion"
            }
        elif any(kw in conversation_text for kw in ['remind', 'alarm', 'schedule']):
            logger.info(f"Follow-up routing to Flash (scheduler) - context: reminder discussion")
            return {
                "current_agent": "scheduler",
                "intent": "Follow-up to reminder discussion"
            }
        elif any(kw in conversation_text for kw in ['birthday', 'game', 'celebration']):
            logger.info(f"Follow-up routing to Wonder Woman (hr) - context: HR discussion")
            return {
                "current_agent": "hr",
                "intent": "Follow-up to HR discussion"
            }

    # Product/Batman keywords - anything project or task related
    product_keywords = [
        'project', 'task', 'create project', 'create task', 'new project', 'new task',
        'assign', 'deadline', 'due date', 'priority', 'dashboard', 'sprint', 'phase',
        'kanban', 'status', 'complete task', 'mark as done', 'my tasks', 'my projects'
    ]
    if any(kw in user_msg_lower for kw in product_keywords):
        logger.info(f"Keyword routing to Batman (product) for: {user_message[:50]}")
        return {
            "current_agent": "product",
            "intent": "Product/task related query"
        }

    # Scheduler/Flash keywords - reminders and alarms
    scheduler_keywords = [
        'remind', 'reminder', 'alarm', 'schedule', 'in 5 minutes', 'in 10 minutes',
        'in 30 minutes', 'in an hour', 'tomorrow at', 'at 9am', 'at 10am', 'daily',
        'weekly', 'standup', 'notify me', 'alert me'
    ]
    if any(kw in user_msg_lower for kw in scheduler_keywords):
        logger.info(f"Keyword routing to Flash (scheduler) for: {user_message[:50]}")
        return {
            "current_agent": "scheduler",
            "intent": "Scheduling/reminder related query"
        }

    # HR/Wonder Woman keywords - birthdays, games, celebrations
    hr_keywords = [
        'birthday', 'birthdays', 'celebrate', 'celebration', 'game', 'trivia',
        'leaderboard', 'score', 'festival', 'diwali', 'christmas', 'new year',
        'wish', 'greeting', 'team building', 'fun'
    ]
    if any(kw in user_msg_lower for kw in hr_keywords):
        logger.info(f"Keyword routing to Wonder Woman (hr) for: {user_message[:50]}")
        return {
            "current_agent": "hr",
            "intent": "HR/engagement related query"
        }

    # No keyword match, proceed with LLM routing
    llm = create_llm()

    # Build dynamic supervisor context with custom agents
    dynamic_context = build_dynamic_supervisor_context()

    today = datetime.now().strftime("%Y-%m-%d")
    system_prompt = SUPERVISOR_PROMPT.format(today=today) + dynamic_context

    messages = [
        SystemMessage(content=system_prompt),
        *state["messages"]
    ]

    response = llm.invoke(messages)

    # Parse the routing decision
    try:
        content = response.content
        # Extract JSON from response
        if "{" in content:
            json_str = content[content.find("{"):content.rfind("}") + 1]
            decision = json.loads(json_str)
            next_agent = decision.get("next_agent", "respond")
            reasoning = decision.get("reasoning", "")
        else:
            # Default to respond if no clear routing
            next_agent = "respond"
            reasoning = "No clear routing found"
    except (json.JSONDecodeError, KeyError) as e:
        logger.error(f"Error parsing supervisor decision: {e}")
        next_agent = "respond"
        reasoning = "Parsing error, defaulting to direct response"

    logger.info(f"Supervisor routing to: {next_agent} - {reasoning}")

    return {
        "current_agent": next_agent,
        "intent": reasoning
    }


def hr_agent_node(state: AgentState) -> dict:
    """HR Agent node for celebrations and engagement."""
    llm = create_llm()
    llm_with_tools = llm.bind_tools(HR_TOOLS)

    # Check if there's a pending skill to execute
    skill_context = ""
    pending_action = state.get("pending_action", "")
    if pending_action and pending_action.startswith("execute_skill:"):
        skill_name = pending_action.replace("execute_skill:", "")
        skill_context = f"\n\n**IMPORTANT**: Execute learned skill '{skill_name}'. Use the execute_skill tool with skill_name='{skill_name}' and follow its instructions to complete the user's request."

    today = datetime.now().strftime("%Y-%m-%d")
    system_prompt = HR_AGENT_PROMPT.format(
        today=today,
        user_name=state.get("user_name", "Hero"),
        slack_id=state.get("slack_id", "unknown")
    ) + skill_context

    messages = [
        SystemMessage(content=system_prompt),
        *state["messages"]
    ]

    response = llm_with_tools.invoke(messages)

    return {
        "messages": [response],
        "current_agent": "hr"
    }


def product_agent_node(state: AgentState) -> dict:
    """Product Agent node for projects and tasks."""
    llm = create_llm()
    llm_with_tools = llm.bind_tools(PRODUCT_TOOLS)

    # Build context string
    context_parts = []
    if state.get("last_task_id"):
        context_parts.append(f"Last referenced task: TASK-{state['last_task_id']}")
    if state.get("last_project_id"):
        context_parts.append(f"Last referenced project: PROJECT-{state['last_project_id']}")

    # Check if there's a pending skill to execute
    pending_action = state.get("pending_action", "")
    if pending_action and pending_action.startswith("execute_skill:"):
        skill_name = pending_action.replace("execute_skill:", "")
        context_parts.append(f"\n**IMPORTANT**: Execute learned skill '{skill_name}'. Use the execute_skill tool with skill_name='{skill_name}' and follow its instructions to complete the user's request.")

    context = "\n".join(context_parts) if context_parts else "No previous context."

    today = datetime.now().strftime("%Y-%m-%d")
    system_prompt = PRODUCT_AGENT_PROMPT.format(
        today=today,
        user_name=state.get("user_name", "Hero"),
        slack_id=state.get("slack_id", "unknown"),
        context=context
    )

    messages = [
        SystemMessage(content=system_prompt),
        *state["messages"]
    ]

    response = llm_with_tools.invoke(messages)

    # Extract task/project IDs from response if present
    updates = {
        "messages": [response],
        "current_agent": "product"
    }

    # Check if response contains task or project references
    if hasattr(response, 'tool_calls') and response.tool_calls:
        for tool_call in response.tool_calls:
            if tool_call['name'] == 'create_task':
                # Will be updated after tool execution
                pass
            elif tool_call['name'] == 'get_task':
                if 'task_id' in tool_call['args']:
                    updates['last_task_id'] = tool_call['args']['task_id']

    return updates


def scheduler_agent_node(state: AgentState) -> dict:
    """Scheduler Agent node (The Flash) for reminders and scheduling."""
    llm = create_llm()
    llm_with_tools = llm.bind_tools(SCHEDULER_TOOLS)

    # Check if there's a pending skill to execute
    skill_context = ""
    pending_action = state.get("pending_action", "")
    if pending_action and pending_action.startswith("execute_skill:"):
        skill_name = pending_action.replace("execute_skill:", "")
        skill_context = f"\n\n**IMPORTANT**: Execute learned skill '{skill_name}'. Use the execute_skill tool with skill_name='{skill_name}' and follow its instructions to complete the user's request."

    # Get channel context for reminders
    channel_id = state.get("channel_id", "")
    is_channel_message = state.get("is_channel_message", False)
    if is_channel_message and channel_id:
        channel_context = f"Channel message (channel_id: {channel_id}, is_channel_message: true) - reminders should be sent to this channel"
    else:
        channel_context = "Direct message - reminders will be sent to the user privately"

    today = datetime.now().strftime("%Y-%m-%d %H:%M")
    system_prompt = SCHEDULER_AGENT_PROMPT.format(
        today=today,
        user_name=state.get("user_name", "Hero"),
        slack_id=state.get("slack_id", "unknown"),
        channel_context=channel_context,
        channel_id=channel_id
    ) + skill_context

    messages = [
        SystemMessage(content=system_prompt),
        *state["messages"]
    ]

    response = llm_with_tools.invoke(messages)

    return {
        "messages": [response],
        "current_agent": "scheduler"
    }


def respond_node(state: AgentState) -> dict:
    """Direct response node for greetings and simple queries - Superman responds!"""
    user_name = state.get("user_name", "Hero")

    # Get the user's message
    user_message = ""
    for msg in reversed(state["messages"]):
        if isinstance(msg, HumanMessage):
            user_message = msg.content.lower()
            break

    # Check if this is a capabilities query - handle directly
    capability_keywords = [
        "what can you do", "capabilities", "your powers", "show capabilities",
        "list capabilities", "what skills", "learned skills", "your skills",
        "what do you know", "show me your capabilities", "what are your capabilities"
    ]

    if any(keyword in user_message for keyword in capability_keywords):
        # Call list_capabilities tool directly
        result = list_capabilities_tool.invoke({})

        # Format the response
        response_text = _format_capabilities_response(result, user_name)
        response = AIMessage(content=response_text)

        return {
            "messages": [response],
            "current_agent": "respond"
        }

    # Regular greeting/query handling
    llm = create_llm()

    system_prompt = f"""You are *Superman* - the Super Agent coordinator!

Respond to the user professionally and helpfully.
- Greet users warmly: "Hi {user_name}! How can I help you today?"
- Be concise and clear
- Format responses for Slack (use *bold*, _italic_, emojis sparingly)

The Super Agent team:
- *Wonder Woman* - HR & Engagement (birthdays, festivals, team games, leaderboards)
- *Batman* - Projects & Tasks (projects, tasks, dashboards, timelines)
- *Superman* - Coordination and general assistance

If user asks about capabilities, tell them to use `/capabilities` command for full details.
"""

    messages = [
        SystemMessage(content=system_prompt),
        *state["messages"]
    ]

    response = llm.invoke(messages)

    return {
        "messages": [response],
        "current_agent": "respond"
    }


def _format_capabilities_response(result: dict, user_name: str) -> str:
    """Format the capabilities tool result into a nice Slack message."""
    builtin = result.get("builtin_capabilities", {})
    learned = result.get("learned_skills", {})
    total_learned = result.get("total_learned_skills", 0)

    response = f"Hi *{user_name}*! Here's what Super Agent can do:\n\n"

    # Superman
    if "superman" in builtin:
        response += "*Superman - Coordinator*\n"
        for cap in builtin["superman"]["capabilities"]:
            response += f"• {cap}\n"
        response += "\n"

    # Wonder Woman
    if "hr" in builtin:
        response += "*Wonder Woman - HR & Engagement*\n"
        for cap in builtin["hr"]["capabilities"]:
            response += f"• {cap}\n"
        response += "\n"

    # Batman
    if "product" in builtin:
        response += "*Batman - Projects & Tasks*\n"
        for cap in builtin["product"]["capabilities"]:
            response += f"• {cap}\n"
        response += "\n"

    # The Flash
    if "scheduler" in builtin:
        response += "*The Flash - Scheduling & Reminders*\n"
        for cap in builtin["scheduler"]["capabilities"]:
            response += f"• {cap}\n"
        response += "\n"

    # Shared
    if "shared" in builtin:
        response += "*Shared Capabilities*\n"
        for cap in builtin["shared"]["capabilities"]:
            response += f"• {cap}\n"
        response += "\n"

    # Custom Agents
    custom_agents = result.get("custom_agents", [])
    if custom_agents:
        response += f"*Custom Agents ({len(custom_agents)})*\n"
        for agent in custom_agents[:5]:  # Limit to 5
            keywords = ', '.join(agent.get('keywords', [])[:3])
            response += f"• {agent.get('icon', '🤖')} *{agent['display_name']}* - _{keywords}_\n"
        response += "\n"

    # Learned skills
    response += f"*Learned Skills ({total_learned})*\n"
    if total_learned > 0:
        all_skills = (
            learned.get("hr_skills", []) +
            learned.get("product_skills", []) +
            learned.get("shared_skills", [])
        )
        for skill in all_skills[:10]:  # Limit to 10
            triggers = skill.get("triggers", [])
            if isinstance(triggers, list):
                trigger_str = ", ".join(triggers[:2])
            else:
                trigger_str = str(triggers)
            response += f"• `{skill['name']}` - _{trigger_str}_\n"
    else:
        response += "_No custom skills learned yet. Teach me with `/learn`!_\n"

    response += "\n_Use `/capabilities` for detailed view, `/learn` to teach skills, or `/create-agent` to create agents._"

    return response


def format_response_node(state: AgentState) -> dict:
    """Format the final response for Slack."""
    # Get the last AI message
    last_message = None
    for msg in reversed(state["messages"]):
        if isinstance(msg, AIMessage):
            last_message = msg
            break

    if not last_message:
        return {
            "response": {
                "text": "My powers seem to be recharging... Please try again!",
                "blocks": [{
                    "type": "section",
                    "text": {"type": "mrkdwn",
                            "text": "⚡ _My powers seem to be recharging... Please try again!_"}
                }]
            }
        }

    content = last_message.content

    # Build Slack blocks
    blocks = [
        {
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": content
            }
        }
    ]

    return {
        "response": {
            "text": content[:100] + "..." if len(content) > 100 else content,
            "blocks": blocks
        }
    }


# ==================== TOOL NODES ====================

hr_tool_node = ToolNode(HR_TOOLS)
product_tool_node = ToolNode(PRODUCT_TOOLS)
scheduler_tool_node = ToolNode(SCHEDULER_TOOLS)


# ==================== DYNAMIC AGENT FACTORY ====================

def create_dynamic_agent_node(agent_config: dict):
    """Factory function to create an agent node from database configuration.

    Args:
        agent_config: Agent configuration dict from database with keys:
            - name: Agent internal name
            - display_name: Display name
            - system_prompt: The agent's system prompt
            - tool_categories: List of tool category names
            - custom_tools: List of custom tool names (optional)

    Returns:
        A function that can be used as a LangGraph node
    """
    def dynamic_agent_node(state: AgentState) -> dict:
        """Dynamic agent node generated from configuration."""
        from .tools import HR_TOOLS, PRODUCT_TOOLS, SCHEDULER_TOOLS, LEARNING_TOOLS, get_db

        # Build tool list based on categories
        tools = []
        tool_categories = agent_config.get('tool_categories', ['learning'])

        if 'hr' in tool_categories:
            tools.extend(HR_TOOLS)
        if 'product' in tool_categories:
            tools.extend(PRODUCT_TOOLS)
        if 'scheduler' in tool_categories:
            tools.extend(SCHEDULER_TOOLS)
        if 'learning' in tool_categories:
            tools.extend(LEARNING_TOOLS)

        # Remove duplicates by name
        seen = set()
        unique_tools = []
        for tool in tools:
            if tool.name not in seen:
                unique_tools.append(tool)
                seen.add(tool.name)

        llm = create_llm()
        llm_with_tools = llm.bind_tools(unique_tools) if unique_tools else llm

        # Check for pending skill execution
        skill_context = ""
        pending_action = state.get("pending_action", "")
        if pending_action and pending_action.startswith("execute_skill:"):
            skill_name = pending_action.replace("execute_skill:", "")
            skill_context = f"\n\n**IMPORTANT**: Execute learned skill '{skill_name}'. Use the execute_skill tool with skill_name='{skill_name}' and follow its instructions."

        today = datetime.now().strftime("%Y-%m-%d %H:%M")
        system_prompt = agent_config['system_prompt'].format(
            today=today,
            user_name=state.get("user_name", "User"),
            slack_id=state.get("slack_id", "unknown")
        ) + skill_context

        messages = [
            SystemMessage(content=system_prompt),
            *state["messages"]
        ]

        response = llm_with_tools.invoke(messages)

        return {
            "messages": [response],
            "current_agent": agent_config['name']
        }

    return dynamic_agent_node


def create_dynamic_tool_node(agent_config: dict):
    """Create a tool node for a dynamic agent."""
    from .tools import HR_TOOLS, PRODUCT_TOOLS, SCHEDULER_TOOLS, LEARNING_TOOLS

    tools = []
    tool_categories = agent_config.get('tool_categories', ['learning'])

    if 'hr' in tool_categories:
        tools.extend(HR_TOOLS)
    if 'product' in tool_categories:
        tools.extend(PRODUCT_TOOLS)
    if 'scheduler' in tool_categories:
        tools.extend(SCHEDULER_TOOLS)
    if 'learning' in tool_categories:
        tools.extend(LEARNING_TOOLS)

    # Remove duplicates
    seen = set()
    unique_tools = []
    for tool in tools:
        if tool.name not in seen:
            unique_tools.append(tool)
            seen.add(tool.name)

    return ToolNode(unique_tools) if unique_tools else None


def should_continue_dynamic_agent(agent_name: str, can_handoff_to: list = None):
    """Create a routing function for a dynamic agent.

    Args:
        agent_name: The agent's internal name
        can_handoff_to: List of agent names this agent can hand off to

    Returns:
        A routing function for the agent
    """
    def routing_function(state: AgentState):
        messages = state["messages"]
        last_message = messages[-1]

        # Check for tool calls first
        if hasattr(last_message, 'tool_calls') and last_message.tool_calls:
            return f"{agent_name}_tools"

        # Check for handoff
        if hasattr(last_message, 'content') and can_handoff_to:
            target, _ = parse_handoff(last_message.content)
            if target and target in can_handoff_to:
                logger.info(f"{agent_name} handing off to {target}")
                # Map to node name
                if target == 'hr':
                    return 'hr_agent'
                elif target == 'product':
                    return 'product_agent'
                elif target == 'scheduler':
                    return 'scheduler_agent'
                else:
                    return f"{target}_agent"

        return "format_response"

    return routing_function


def get_dynamic_agents_for_routing() -> list[dict]:
    """Get all active custom agents for supervisor routing."""
    try:
        from .tools import get_db
        db = get_db()
        return db.get_agent_routing_info()
    except Exception:
        return []


def build_dynamic_supervisor_context() -> str:
    """Build additional context for supervisor about custom agents."""
    agents = get_dynamic_agents_for_routing()
    if not agents:
        return ""

    lines = ["\n**Custom Agents** (user-created):"]
    for agent in agents:
        keywords = ', '.join(agent['keywords'][:5])
        lines.append(f"- *{agent['display_name']}* ({agent['name']}): {agent['description']}")
        lines.append(f"  Keywords: {keywords}")

    return "\n".join(lines)


def custom_agent_node(state: AgentState) -> dict:
    """Dynamic handler for all custom agents.

    This node looks up the agent configuration from the database
    based on current_agent and executes it dynamically.
    """
    from .tools import HR_TOOLS, PRODUCT_TOOLS, SCHEDULER_TOOLS, LEARNING_TOOLS, get_db

    agent_name = state.get("current_agent", "")

    # Get agent configuration from database
    try:
        db = get_db()
        agent_config = db.get_custom_agent(name=agent_name)
    except Exception as e:
        logger.error(f"Error loading custom agent {agent_name}: {e}")
        agent_config = None

    if not agent_config:
        # Fallback to respond if agent not found
        logger.warning(f"Custom agent '{agent_name}' not found, falling back to respond")
        return respond_node(state)

    # Build tool list based on categories
    tools = []
    tool_categories = agent_config.get('tool_categories', ['learning'])

    if 'hr' in tool_categories:
        tools.extend(HR_TOOLS)
    if 'product' in tool_categories:
        tools.extend(PRODUCT_TOOLS)
    if 'scheduler' in tool_categories:
        tools.extend(SCHEDULER_TOOLS)
    if 'learning' in tool_categories:
        tools.extend(LEARNING_TOOLS)

    # Remove duplicates by name
    seen = set()
    unique_tools = []
    for tool in tools:
        if tool.name not in seen:
            unique_tools.append(tool)
            seen.add(tool.name)

    llm = create_llm()
    llm_with_tools = llm.bind_tools(unique_tools) if unique_tools else llm

    # Check for pending skill execution
    skill_context = ""
    pending_action = state.get("pending_action", "")
    if pending_action and pending_action.startswith("execute_skill:"):
        skill_name = pending_action.replace("execute_skill:", "")
        skill_context = f"\n\n**IMPORTANT**: Execute learned skill '{skill_name}'. Use the execute_skill tool with skill_name='{skill_name}' and follow its instructions."

    today = datetime.now().strftime("%Y-%m-%d %H:%M")

    # Format system prompt with available variables
    try:
        system_prompt = agent_config['system_prompt'].format(
            today=today,
            user_name=state.get("user_name", "User"),
            slack_id=state.get("slack_id", "unknown")
        )
    except KeyError:
        # If format fails, use as-is
        system_prompt = agent_config['system_prompt']

    system_prompt += skill_context

    messages = [
        SystemMessage(content=system_prompt),
        *state["messages"]
    ]

    response = llm_with_tools.invoke(messages)

    return {
        "messages": [response],
        "current_agent": agent_name
    }


def should_continue_custom_agent(state: AgentState):
    """Routing function for custom agents."""
    messages = state["messages"]
    last_message = messages[-1]
    agent_name = state.get("current_agent", "custom")

    # Check for tool calls first
    if hasattr(last_message, 'tool_calls') and last_message.tool_calls:
        return "custom_tools"

    # Check for handoff to built-in agents
    if hasattr(last_message, 'content'):
        target, _ = parse_handoff(last_message.content)
        if target:
            if target == 'hr':
                return 'hr_agent'
            elif target == 'product':
                return 'product_agent'
            elif target == 'scheduler':
                return 'scheduler_agent'
            # For custom agent handoffs, route back through supervisor
            logger.info(f"Custom agent handoff to {target}")

    return "format_response"


# Create tool node for custom agents (uses all tools)
custom_tool_node = ToolNode(ALL_TOOLS)


# ==================== HANDOFF DETECTION ====================

import re

def parse_handoff(content: str) -> tuple:
    """Parse handoff request from agent response.

    Returns:
        (target_agent, reason) or (None, None) if no handoff
    """
    # Look for <<HANDOFF:agent:reason>> pattern
    match = re.search(r'<<HANDOFF:(\w+):([^>]+)>>', content)
    if match:
        return match.group(1), match.group(2)
    return None, None


def check_for_handoff(state: AgentState) -> dict:
    """Check if the last message contains a handoff request."""
    messages = state["messages"]
    if not messages:
        return {}

    last_message = messages[-1]
    if hasattr(last_message, 'content'):
        target, reason = parse_handoff(last_message.content)
        if target:
            logger.info(f"Handoff detected: {state.get('current_agent')} → {target} ({reason})")
            return {
                "handoff_to": target,
                "handoff_message": reason,
                "collaboration_context": {
                    "from_agent": state.get("current_agent"),
                    "reason": reason,
                    "previous_response": last_message.content
                }
            }
    return {}


# ==================== ROUTING FUNCTIONS ====================

def route_supervisor(state: AgentState) -> Literal["hr_agent", "product_agent", "scheduler_agent", "custom_agent", "respond", "__end__"]:
    """Route based on supervisor decision."""
    next_agent = state.get("current_agent", "respond")

    if next_agent == "hr":
        logger.info("Routing to Wonder Woman (HR)")
        return "hr_agent"
    elif next_agent == "product":
        logger.info("Routing to Batman (Product)")
        return "product_agent"
    elif next_agent == "scheduler":
        logger.info("Routing to The Flash (Scheduler)")
        return "scheduler_agent"
    elif next_agent == "respond":
        logger.info("Superman handling directly")
        return "respond"
    elif next_agent == "end":
        return "__end__"
    else:
        # Check if this is a custom agent
        logger.info(f"Routing to custom agent: {next_agent}")
        return "custom_agent"


def should_continue_hr(state: AgentState) -> Literal["hr_tools", "product_agent", "scheduler_agent", "format_response"]:
    """Check if Wonder Woman needs tools or wants to hand off to Batman or The Flash."""
    messages = state["messages"]
    last_message = messages[-1]

    # Check for tool calls first
    if hasattr(last_message, 'tool_calls') and last_message.tool_calls:
        return "hr_tools"

    # Check for handoff
    if hasattr(last_message, 'content'):
        target, _ = parse_handoff(last_message.content)
        if target == "product":
            logger.info("Wonder Woman handing off to Batman")
            return "product_agent"
        elif target == "scheduler":
            logger.info("Wonder Woman handing off to The Flash")
            return "scheduler_agent"

    return "format_response"


def should_continue_product(state: AgentState) -> Literal["product_tools", "hr_agent", "scheduler_agent", "format_response"]:
    """Check if Batman needs tools or wants to hand off to Wonder Woman or The Flash."""
    messages = state["messages"]
    last_message = messages[-1]

    # Check for tool calls first
    if hasattr(last_message, 'tool_calls') and last_message.tool_calls:
        return "product_tools"

    # Check for handoff
    if hasattr(last_message, 'content'):
        target, _ = parse_handoff(last_message.content)
        if target == "hr":
            logger.info("Batman handing off to Wonder Woman")
            return "hr_agent"
        elif target == "scheduler":
            logger.info("Batman handing off to The Flash")
            return "scheduler_agent"

    return "format_response"


def should_continue_scheduler(state: AgentState) -> Literal["scheduler_tools", "hr_agent", "product_agent", "format_response"]:
    """Check if The Flash needs tools or wants to hand off to other agents."""
    messages = state["messages"]
    last_message = messages[-1]

    # Check for tool calls first
    if hasattr(last_message, 'tool_calls') and last_message.tool_calls:
        return "scheduler_tools"

    # Check for handoff
    if hasattr(last_message, 'content'):
        target, _ = parse_handoff(last_message.content)
        if target == "hr":
            logger.info("The Flash handing off to Wonder Woman")
            return "hr_agent"
        elif target == "product":
            logger.info("The Flash handing off to Batman")
            return "product_agent"

    return "format_response"
