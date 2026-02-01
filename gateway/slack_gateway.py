"""Slack Gateway for handling incoming messages and routing to agents.

All messages are routed through LangGraph for intelligent agent orchestration.
Super Agent uses its superpowers to route requests to the appropriate hero team!
"""

import asyncio
import logging
import re
from typing import Optional

from slack_bolt import App
from slack_bolt.adapter.socket_mode import SocketModeHandler

# LangGraph imports - the core routing engine
from graph import (
    SuperAgentRunner,
    initialize_super_agent,
    get_super_agent,
    initialize_vector_store,
    get_vector_store,
    set_slack_client,
)

logger = logging.getLogger(__name__)


class SlackGateway:
    """Gateway for handling Slack interactions and routing to agents.

    All messages are processed through LangGraph for intelligent routing
    to the appropriate Super Agent team (HR Hero or Product Hero).
    """

    def __init__(self, config, db):
        """
        Initialize the Slack gateway with LangGraph routing.

        Args:
            config: Configuration object
            db: Database instance
        """
        self.config = config
        self.db = db

        # Initialize Slack app
        self.app = App(
            token=config.SLACK_BOT_TOKEN,
            signing_secret=config.SLACK_SIGNING_SECRET
        )

        # Set Slack client for tools to use (for sending messages)
        set_slack_client(self.app.client)
        logger.info("Slack client set for agent tools")

        # Initialize LangGraph Super Agent - the core routing engine
        logger.info("Initializing LangGraph Super Agent...")
        self.super_agent = initialize_super_agent(db)
        logger.info("Super Agent LangGraph initialized successfully!")

        # Initialize Vector Store for semantic search
        try:
            self.vector_store = initialize_vector_store()
            logger.info("ChromaDB Vector Store initialized!")
        except Exception as e:
            logger.warning(f"Vector store initialization failed (optional): {e}")
            self.vector_store = None

        # Register handlers
        self._register_handlers()

    def _register_handlers(self):
        """Register all Slack event handlers."""

        # Handle direct messages
        @self.app.event("message")
        def handle_message(event, say, client, logger):
            logger.info(f"Received message event: {event}")

            # Ignore bot messages and message edits
            if event.get("bot_id") or event.get("subtype"):
                logger.debug("Ignoring bot message or subtype")
                return

            # Handle DMs - check for channel_type "im" or channel starting with "D"
            channel = event.get("channel", "")
            channel_type = event.get("channel_type", "")

            if channel_type != "im" and not channel.startswith("D"):
                logger.debug(f"Ignoring non-DM message. channel_type: {channel_type}, channel: {channel}")
                return

            logger.info(f"Processing DM from user: {event.get('user')}")
            asyncio.run(self._process_message(event, say, client))

        # Handle app mentions in channels
        @self.app.event("app_mention")
        def handle_mention(event, say, client, logger):
            logger.info(f"Received app_mention event: {event}")
            asyncio.run(self._process_message(event, say, client))

        # Slash command: /tasks
        @self.app.command("/tasks")
        def handle_tasks_command(ack, command, respond, client):
            ack()
            asyncio.run(self._handle_tasks_command(command, respond, client))

        # Slash command: /projects
        @self.app.command("/projects")
        def handle_projects_command(ack, command, respond, client):
            ack()
            asyncio.run(self._handle_projects_command(command, respond, client))

        # Slash command: /birthday
        @self.app.command("/birthday")
        def handle_birthday_command(ack, command, respond, client):
            ack()
            asyncio.run(self._handle_birthday_command(command, respond, client))

        # Slash command: /game
        @self.app.command("/game")
        def handle_game_command(ack, command, respond, client):
            ack()
            asyncio.run(self._handle_game_command(command, respond, client))

        # Slash command: /help
        @self.app.command("/help")
        def handle_help_command(ack, command, respond):
            ack()
            respond(blocks=self._get_help_blocks())

        # Slash command: /onboard
        @self.app.command("/onboard")
        def handle_onboard_command(ack, command, respond, client):
            ack()
            asyncio.run(self._handle_onboard_command(command, respond, client))

        # Register onboarding and department action handlers
        self._register_action_handlers()

        # Slash command: /channel - Configure bot channels (admin only)
        @self.app.command("/channel")
        def handle_channel_command(ack, command, respond, client):
            ack()
            asyncio.run(self._handle_channel_command(command, respond, client))

        # Slash command: /announce - Make an announcement
        @self.app.command("/announce")
        def handle_announce_command(ack, command, respond, client):
            ack()
            asyncio.run(self._handle_announce_command(command, respond, client))

        # Slash command: /onboard-project - Create project with phases
        @self.app.command("/onboard-project")
        def handle_onboard_project_command(ack, command, respond, client):
            ack()
            asyncio.run(self._handle_onboard_project_command(command, respond, client))

        # Slash command: /dashboard - Show project dashboard
        @self.app.command("/dashboard")
        def handle_dashboard_command(ack, command, respond, client):
            ack()
            asyncio.run(self._handle_dashboard_command(command, respond, client))

        # Slash command: /leaderboard - Show game leaderboard
        @self.app.command("/leaderboard")
        def handle_leaderboard_command(ack, command, respond, client):
            ack()
            asyncio.run(self._handle_leaderboard_command(command, respond, client))

        # Slash command: /capabilities - Show all capabilities
        @self.app.command("/capabilities")
        def handle_capabilities_command(ack, command, respond, client):
            ack()
            asyncio.run(self._handle_capabilities_command(command, respond, client))

        # Slash command: /learn - Teach a new skill
        @self.app.command("/learn")
        def handle_learn_command(ack, command, respond, client):
            ack()
            asyncio.run(self._handle_learn_command(command, respond, client))

        # Slash command: /create-agent - Create a custom agent
        @self.app.command("/create-agent")
        def handle_create_agent_command(ack, command, respond, client):
            ack()
            asyncio.run(self._handle_create_agent_command(command, respond, client))

        # Slash command: /list-agents - List all agents
        @self.app.command("/list-agents")
        def handle_list_agents_command(ack, command, respond, client):
            ack()
            asyncio.run(self._handle_list_agents_command(command, respond, client))

        # Slash command: /edit-agent - Edit a custom agent
        @self.app.command("/edit-agent")
        def handle_edit_agent_command(ack, command, respond, client):
            ack()
            asyncio.run(self._handle_edit_agent_command(command, respond, client))

        # Slash command: /delete-agent - Delete a custom agent
        @self.app.command("/delete-agent")
        def handle_delete_agent_command(ack, command, respond, client):
            ack()
            asyncio.run(self._handle_delete_agent_command(command, respond, client))

    def _register_action_handlers(self):
        """Register all interactive action handlers."""
        gateway = self  # Capture self for closures

        def make_onboarding_handler(action_name):
            def handler(ack, body, client):
                ack()
                asyncio.run(gateway._handle_onboarding_action(body, client, action_name))
            return handler

        # Onboarding actions
        onboarding_actions = [
            "onboarding_start",
            "onboarding_skip_birthday",
            "onboarding_role_employee",
            "onboarding_role_manager",
            "onboarding_role_admin",
            "onboarding_complete",
        ]

        for action_id in onboarding_actions:
            action_name = action_id.replace("onboarding_", "")
            self.app.action(action_id)(make_onboarding_handler(action_name))

        # Department actions
        department_actions = [
            "dept_engineering",
            "dept_product",
            "dept_design",
            "dept_marketing",
            "dept_sales",
            "dept_hr",
            "dept_finance",
            "dept_operations",
        ]

        for action_id in department_actions:
            self.app.action(action_id)(make_onboarding_handler(action_id))

    async def _process_message(self, event, say, client):
        """Process incoming messages through LangGraph Super Agent.

        All messages are routed through the LangGraph workflow which:
        1. Supervisor analyzes the message and routes to appropriate agent
        2. HR Agent or Product Agent processes with their superpowers
        3. Tools are called as needed via LangChain tool nodes
        4. Response is formatted for Slack and returned
        """
        try:
            user_id = event.get("user")
            text = event.get("text", "").strip()
            thread_ts = event.get("thread_ts") or event.get("ts")
            channel_id = event.get("channel", "")
            channel_type = event.get("channel_type", "")

            # Determine if this is a channel message (not DM)
            is_channel_message = channel_type not in ("im",) and not channel_id.startswith("D")

            # Remove bot mention if present
            text = re.sub(r'<@[A-Z0-9]+>\s*', '', text).strip()

            if not text:
                return

            # Get user info from Slack
            user_info = await self._get_user_info(client, user_id)

            # Add channel context for reminders in channels
            user_info['channel_id'] = channel_id
            user_info['is_channel_message'] = is_channel_message

            # Get database user info if available
            db_user = self.db.get_user_by_slack_id(user_id)

            if db_user:
                user_info['db_id'] = db_user['id']

                # Check if onboarding is complete
                if not db_user.get('onboarding_completed'):
                    # User exists but hasn't completed onboarding - continue the flow
                    await self._continue_onboarding_flow(user_id, text, say, db_user)
                    return
            else:
                # New user - start onboarding
                logger.info(f"New user detected: {user_info['name']} ({user_id})")

                # Create user record and start onboarding
                new_user_id = self.db.start_onboarding(
                    slack_id=user_id,
                    name=user_info['name'],
                    email=user_info.get('email')
                )
                user_info['db_id'] = new_user_id

                # Show welcome and start onboarding
                say(blocks=self._get_onboarding_welcome_blocks(user_info['name']))
                return

            logger.info(f"Processing message through LangGraph: '{text}' from {user_info['name']}")

            # Route through LangGraph Super Agent
            # This is where the magic happens - the supervisor routes to the right hero!
            # Use consistent thread_id for conversation continuity:
            # - For DMs: use user_id + channel_id (stable for ongoing conversation)
            # - For threaded channel messages: use thread_ts
            # - For non-threaded channel mentions: use message ts
            if is_channel_message and thread_ts != event.get("ts"):
                # This is a threaded reply in a channel
                conversation_thread_id = f"slack_{channel_id}_{thread_ts}"
            elif is_channel_message:
                # Non-threaded channel mention - use channel + user for context
                conversation_thread_id = f"slack_{channel_id}_{user_id}"
            else:
                # DM - use just user_id for persistent conversation
                conversation_thread_id = f"slack_dm_{user_id}"

            response = self.super_agent.process_message(
                message=text,
                user_info=user_info,
                thread_id=conversation_thread_id
            )

            # Log interaction with detected agent from response
            agent_type = response.get('agent', 'super_agent')
            self.db.log_interaction(
                user_id=self._get_db_user_id(user_id),
                message=text,
                agent=agent_type,
                response=response.get('text', '')
            )

            # Learn from this interaction in vector store (semantic memory)
            if self.vector_store:
                try:
                    self.vector_store.learn_interaction(
                        user_id=user_id,
                        message=text,
                        intent=response.get('intent', 'unknown'),
                        response_type=agent_type
                    )
                except Exception as e:
                    logger.debug(f"Vector store learning skipped: {e}")

            # Send response
            say(
                blocks=response.get('blocks'),
                text=response.get('text', 'Message from Super Agent')
            )

            # Handle manager notifications
            if response.get('notify_manager'):
                await self._notify_manager(client, response['notify_manager'])

            # Handle user notifications (for approvals)
            if response.get('notify_user'):
                await self._notify_user(client, response['notify_user'])

        except Exception as e:
            logger.error(f"Error processing message through LangGraph: {e}", exc_info=True)
            say(text="⚡ My powers encountered a cosmic disturbance! Please try again, hero.")

    async def _handle_tasks_command(self, command, respond, client):
        """Handle /tasks slash command - routes through LangGraph."""
        user_id = command.get("user_id")

        # Check onboarding first
        if self._check_onboarding_required(user_id, respond):
            return

        text = command.get("text", "").strip()

        user_info = await self._get_user_info(client, user_id)

        if not text:
            text = "What are my tasks?"

        # Route through LangGraph Super Agent
        response = self.super_agent.process_message(text, user_info)
        respond(blocks=response.get('blocks'), text=response.get('text'))

    async def _handle_projects_command(self, command, respond, client):
        """Handle /projects slash command - routes through LangGraph."""
        user_id = command.get("user_id")

        # Check onboarding first
        if self._check_onboarding_required(user_id, respond):
            return

        text = command.get("text", "").strip()

        user_info = await self._get_user_info(client, user_id)

        if not text:
            text = "List projects"

        # Route through LangGraph Super Agent
        response = self.super_agent.process_message(text, user_info)
        respond(blocks=response.get('blocks'), text=response.get('text'))

    async def _handle_birthday_command(self, command, respond, client):
        """Handle /birthday slash command - routes through LangGraph."""
        user_id = command.get("user_id")

        # Check onboarding first
        if self._check_onboarding_required(user_id, respond):
            return

        text = command.get("text", "").strip()

        user_info = await self._get_user_info(client, user_id)

        if not text:
            text = "Show upcoming birthdays"

        # Route through LangGraph Super Agent
        response = self.super_agent.process_message(text, user_info)
        respond(blocks=response.get('blocks'), text=response.get('text'))

    async def _handle_game_command(self, command, respond, client):
        """Handle /game slash command - routes through LangGraph."""
        user_id = command.get("user_id")

        # Check onboarding first
        if self._check_onboarding_required(user_id, respond):
            return

        user_info = await self._get_user_info(client, user_id)

        # Route through LangGraph Super Agent
        response = self.super_agent.process_message("start a game", user_info)
        respond(blocks=response.get('blocks'), text=response.get('text'))

    async def _handle_onboard_command(self, command, respond, client):
        """Handle /onboard slash command for user onboarding."""
        user_id = command.get("user_id")
        text = command.get("text", "").strip()

        # Get user info from Slack
        try:
            result = client.users_info(user=user_id)
            slack_user = result["user"]
            slack_name = slack_user.get("real_name", slack_user.get("name", "Unknown"))
            slack_email = slack_user.get("profile", {}).get("email")
        except Exception as e:
            logger.error(f"Error getting user info: {e}")
            respond(text="Error getting your Slack info. Please try again.")
            return

        # Check if user already exists
        existing = self.db.get_user_by_slack_id(user_id)

        if not text:
            # Show onboarding form/status
            if existing:
                blocks = self._get_onboard_status_blocks(existing, slack_name)
            else:
                blocks = self._get_onboard_form_blocks(slack_name, slack_email)
            respond(blocks=blocks, text="User Onboarding")
            return

        # Parse onboarding command text
        # Format: /onboard [birthday:YYYY-MM-DD] [role:employee|manager|admin] [name:NewName]
        parts = text.split()
        birthday = None
        role = None
        custom_name = None

        for part in parts:
            if part.startswith("birthday:"):
                birthday = part.split(":", 1)[1]
            elif part.startswith("role:"):
                role = part.split(":", 1)[1].lower()
                if role not in ['employee', 'manager', 'admin']:
                    respond(text=f"Invalid role '{role}'. Use: employee, manager, or admin")
                    return
            elif part.startswith("name:"):
                custom_name = part.split(":", 1)[1]

        # Use custom name or Slack name
        final_name = custom_name or slack_name

        # For new users, default role to employee
        if not existing and not role:
            role = 'employee'

        # Onboard/update the user
        result = self.db.onboard_user(
            slack_id=user_id,
            name=final_name,
            email=slack_email,
            role=role,
            birthday=birthday
        )

        # Get updated user info
        updated_user = self.db.get_user_by_slack_id(user_id)

        if result['action'] == 'created':
            blocks = [
                {"type": "header", "text": {"type": "plain_text",
                    "text": "⚡ Welcome to the League of Heroes!", "emoji": True}},
                {"type": "divider"},
                {"type": "section", "text": {"type": "mrkdwn",
                    "text": f"🦸 *Welcome, {final_name}!* You've joined the superhero team!\n\n"
                           f"*Your Hero Profile:*\n"
                           f"• 🦸 Name: {final_name}\n"
                           f"• 📧 Email: {slack_email or 'Not set'}\n"
                           f"• 🎖️ Rank: {updated_user['role'].title()}\n"
                           f"• 🎂 Birthday: {updated_user.get('birthday') or 'Not set'}"}},
                {"type": "divider"},
                {"type": "section", "text": {"type": "mrkdwn",
                    "text": "*🚀 Your Powers Are Now Active:*\n"
                           "• `/onboard role:manager` - Level up your rank\n"
                           "• _my tasks_ - View your missions\n"
                           "• _create task [title]_ - Summon new quests\n"
                           "• _/dashboard_ - Access command center"}},
                {"type": "context", "elements": [{"type": "mrkdwn",
                    "text": "⚡ _Summon 'help' to see your full arsenal of superpowers!_"}]}
            ]
        else:
            # Build update summary
            updates = []
            if birthday:
                updates.append(f"• 🎂 Birthday: {birthday}")
            if role:
                updates.append(f"• 🎖️ Rank: {role.title()}")
            if custom_name:
                updates.append(f"• 🦸 Name: {custom_name}")

            if not updates:
                updates.append("_No changes detected in the hero database_")

            blocks = [
                {"type": "header", "text": {"type": "plain_text",
                    "text": "⚡ Hero Profile Upgraded!", "emoji": True}},
                {"type": "section", "text": {"type": "mrkdwn",
                    "text": f"🦸 *{updated_user['name']}*, your powers have been enhanced!\n\n"
                           f"*Power Upgrades:*\n" + "\n".join(updates)}},
                {"type": "divider"},
                {"type": "section", "text": {"type": "mrkdwn",
                    "text": f"*Current Hero Profile:*\n"
                           f"• 🦸 Name: {updated_user['name']}\n"
                           f"• 📧 Email: {updated_user.get('email') or 'Not set'}\n"
                           f"• 🎖️ Rank: {updated_user['role'].title()}\n"
                           f"• 🎂 Birthday: {updated_user.get('birthday') or 'Not set'}"}}
            ]

        respond(blocks=blocks, text="Hero profile upgraded!")

    async def _handle_onboard_project_command(self, command, respond, client):
        """Handle /onboard-project command for creating projects with phases."""
        user_id = command.get("user_id")

        # Check onboarding first
        if self._check_onboarding_required(user_id, respond):
            return

        text = command.get("text", "").strip()

        user = self.db.get_user_by_slack_id(user_id)
        if not user:
            respond(text="Please use `/onboard` first to set up your profile.")
            return

        if not text:
            # Show project onboarding help
            blocks = [
                {"type": "header", "text": {"type": "plain_text",
                    "text": "📁 Project Onboarding", "emoji": True}},
                {"type": "divider"},
                {"type": "section", "text": {"type": "mrkdwn",
                    "text": "*Create a project with phases:*\n\n"
                           "`/onboard-project [name] template:[type] start:[date]`\n\n"
                           "*Available templates:*\n"
                           "• `software` - Planning → Design → Development → Testing → Review → Deployment\n"
                           "• `marketing` - Research → Strategy → Content → Review → Launch\n"
                           "• `design` - Discovery → Wireframing → Visual Design → Prototyping → Handoff"}},
                {"type": "divider"},
                {"type": "section", "text": {"type": "mrkdwn",
                    "text": "*Examples:*\n"
                           "• `/onboard-project Website Redesign`\n"
                           "• `/onboard-project Mobile App template:software`\n"
                           "• `/onboard-project Q1 Campaign template:marketing start:2024-02-01`"}},
                {"type": "context", "elements": [{"type": "mrkdwn",
                    "text": "Default template is 'software'. Start date defaults to today."}]}
            ]
            respond(blocks=blocks, text="Project Onboarding Help")
            return

        # Parse command
        parts = text.split()
        template = 'software'
        start_date = None
        name_parts = []

        for part in parts:
            if part.startswith('template:'):
                template = part.split(':')[1].lower()
            elif part.startswith('start:'):
                start_date = part.split(':')[1]
            else:
                name_parts.append(part)

        project_name = ' '.join(name_parts)
        if not project_name:
            respond(text="Please provide a project name.")
            return

        if template not in ['software', 'marketing', 'design']:
            respond(text=f"Unknown template '{template}'. Use: software, marketing, or design")
            return

        # Create project with phases
        result = self.db.create_project_with_phases(
            name=project_name,
            owner_id=user['id'],
            template=template,
            start_date=start_date,
            methodology='kanban'
        )

        # Build response
        phases_text = ""
        for i, phase in enumerate(result['phases']):
            status_icon = "🔵" if i == 0 else "⚪"
            phases_text += f"{status_icon} *{phase['name']}* ({phase['start_date']} → {phase['end_date']})\n"

        blocks = [
            {"type": "header", "text": {"type": "plain_text",
                "text": "✅ Project Created!", "emoji": True}},
            {"type": "divider"},
            {"type": "section", "text": {"type": "mrkdwn",
                "text": f"*📁 PROJECT-{result['project_id']}*: {project_name}\n"
                       f"*Template:* {template.title()}\n"
                       f"*Est. Completion:* {result['end_date']}"}},
            {"type": "divider"},
            {"type": "section", "text": {"type": "mrkdwn",
                "text": f"*📊 Phases:*\n{phases_text}"}},
            {"type": "divider"},
            {"type": "section", "text": {"type": "mrkdwn",
                "text": "*Next steps:*\n"
                       f"• Add tasks: _create task [title] in {project_name}_\n"
                       f"• View dashboard: `/dashboard {project_name}`\n"
                       f"• Add team members: _add [name] to {project_name}_"}}
        ]

        respond(blocks=blocks, text=f"Project created: {project_name}")

    async def _handle_dashboard_command(self, command, respond, client):
        """Handle /dashboard command - Jira-like project dashboard."""
        user_id = command.get("user_id")

        # Check onboarding first
        if self._check_onboarding_required(user_id, respond):
            return

        text = command.get("text", "").strip()

        user = self.db.get_user_by_slack_id(user_id)
        if not user:
            respond(text="Please use `/onboard` first.")
            return

        if not text:
            # Show all projects dashboard
            projects = self.db.get_all_projects()
            if not projects:
                respond(text="No projects found. Create one with `/onboard-project [name]`")
                return

            blocks = [
                {"type": "header", "text": {"type": "plain_text",
                    "text": "📊 Projects Dashboard", "emoji": True}},
                {"type": "divider"}
            ]

            for p in projects[:5]:
                done = p.get('done_count', 0) or 0
                total = p.get('task_count', 0) or 0
                pct = int(done / total * 100) if total > 0 else 0
                bar_filled = int(pct / 10)
                progress_bar = '▓' * bar_filled + '░' * (10 - bar_filled)

                blocks.append({
                    "type": "section",
                    "text": {"type": "mrkdwn",
                        "text": f"*{p['name']}*\n"
                               f"`{progress_bar}` {pct}% ({done}/{total} tasks)\n"
                               f"Owner: {p['owner_name']}"}
                })

            blocks.append({"type": "context", "elements": [{"type": "mrkdwn",
                "text": "View details: `/dashboard [project name]`"}]})

            respond(blocks=blocks, text="Projects Dashboard")
            return

        # Find specific project
        projects = self.db.search_projects_by_name(text)
        if not projects:
            respond(text=f"No project found matching '{text}'")
            return

        project = projects[0]
        phases = self.db.get_project_phases(project['id'])
        stats = self.db.get_project_stats(project['id'])

        # Build Jira-like dashboard
        total_tasks = stats.get('total_tasks', 0) or 0
        done_tasks = stats.get('done_count', 0) or 0
        progress_pct = int(done_tasks / total_tasks * 100) if total_tasks > 0 else 0

        # Progress bar
        filled = int(progress_pct / 5)
        progress_bar = '🟩' * filled + '⬜' * (20 - filled)

        blocks = [
            {"type": "header", "text": {"type": "plain_text",
                "text": f"📊 {project['name']} Dashboard", "emoji": True}},
            {"type": "section", "text": {"type": "mrkdwn",
                "text": f"{progress_bar} *{progress_pct}%*\n"
                       f"_{done_tasks} of {total_tasks} tasks completed_"}},
            {"type": "divider"}
        ]

        # Phase swimlanes
        blocks.append({"type": "section", "text": {"type": "mrkdwn",
            "text": "*📋 PHASES*"}})

        current_phase_id = project.get('current_phase_id')

        for phase in phases:
            phase_done = phase.get('done_count', 0) or 0
            phase_total = phase.get('task_count', 0) or 0
            phase_pct = int(phase_done / phase_total * 100) if phase_total > 0 else 0

            # Status indicator
            if phase['id'] == current_phase_id:
                status_icon = "🔵"  # Current
                status_text = "IN PROGRESS"
            elif phase['status'] == 'completed':
                status_icon = "✅"
                status_text = "COMPLETED"
            else:
                status_icon = "⚪"
                status_text = "PENDING"

            phase_bar = '▓' * int(phase_pct / 20) + '░' * (5 - int(phase_pct / 20))

            blocks.append({
                "type": "section",
                "text": {"type": "mrkdwn",
                    "text": f"{status_icon} *{phase['name']}* - {status_text}\n"
                           f"`{phase_bar}` {phase_pct}% • {phase_done}/{phase_total} tasks\n"
                           f"📅 {phase['start_date']} → {phase['end_date']}"}
            })

        # Task summary by status
        blocks.append({"type": "divider"})
        blocks.append({"type": "section", "fields": [
            {"type": "mrkdwn", "text": f"*📋 To Do*\n{stats.get('todo_count', 0) or 0}"},
            {"type": "mrkdwn", "text": f"*⏳ In Progress*\n{stats.get('in_progress_count', 0) or 0}"},
            {"type": "mrkdwn", "text": f"*✅ Done*\n{done_tasks}"},
            {"type": "mrkdwn", "text": f"*🚫 Blocked*\n{stats.get('blocked_count', 0) or 0}"}
        ]})

        # High priority items
        if stats.get('high_priority_pending', 0):
            blocks.append({"type": "section", "text": {"type": "mrkdwn",
                "text": f"🔴 *{stats['high_priority_pending']} high priority tasks pending*"}})

        # Timeline
        completion_date = self.db.get_project_completion_estimate(project['id'])
        if completion_date:
            blocks.append({"type": "divider"})
            blocks.append({"type": "section", "text": {"type": "mrkdwn",
                "text": f"*📅 Timeline*\n"
                       f"Started: {project.get('start_date', 'N/A')}\n"
                       f"Target: {project.get('end_date', 'N/A')}\n"
                       f"Est. Completion: {completion_date}"}})

        blocks.append({"type": "context", "elements": [{"type": "mrkdwn",
            "text": f"💡 _'project overview for {project['name']}' for team workload_"}]})

        respond(blocks=blocks, text=f"Dashboard: {project['name']}")

    async def _handle_leaderboard_command(self, command, respond, client):
        """Handle /leaderboard command - Show game rankings."""
        user_id = command.get("user_id")

        # Check onboarding first
        if self._check_onboarding_required(user_id, respond):
            return

        leaders = self.db.get_leaderboard(limit=10)

        if not leaders:
            respond(text="No game scores yet! Start a game with `/game`")
            return

        rank_emojis = ["🥇", "🥈", "🥉", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣", "9️⃣", "🔟"]

        blocks = [
            {"type": "header", "text": {"type": "plain_text",
                "text": "🏆 Game Leaderboard", "emoji": True}},
            {"type": "divider"}
        ]

        for i, player in enumerate(leaders):
            rank_emoji = rank_emojis[i] if i < len(rank_emojis) else f"{i+1}."
            streak_text = f"🔥{player['current_streak']}" if player['current_streak'] > 2 else ""

            blocks.append({
                "type": "section",
                "text": {"type": "mrkdwn",
                    "text": f"{rank_emoji} *{player['name']}* - {player['rank_title']}\n"
                           f"Points: {player['total_points']} | "
                           f"Wins: {player['games_won']}/{player['total_games']} | "
                           f"Best Streak: {player['best_streak']} {streak_text}"}
            })

        blocks.append({"type": "context", "elements": [{"type": "mrkdwn",
            "text": "Play games with `/game` to climb the ranks!"}]})

        respond(blocks=blocks, text="Game Leaderboard")

    async def _handle_channel_command(self, command, respond, client):
        """Handle /channel command for configuring bot channels."""
        user_id = command.get("user_id")

        # Check onboarding first
        if self._check_onboarding_required(user_id, respond):
            return

        text = command.get("text", "").strip()
        channel_id = command.get("channel_id")

        # Check if user is admin/manager
        user = self.db.get_user_by_slack_id(user_id)
        if not user or user.get('role') not in ('admin', 'manager'):
            respond(text="Only admins and managers can configure channels.")
            return

        if not text:
            # Show current channel config
            channels = self.db.get_all_bot_channels()
            if not channels:
                blocks = [
                    {"type": "section", "text": {"type": "mrkdwn",
                        "text": "*No channels configured yet.*\n\n"
                               "Use `/channel add [type]` in the channel you want to configure.\n\n"
                               "*Available types:*\n"
                               "• `announcements` - Company announcements\n"
                               "• `birthdays` - Birthday celebrations\n"
                               "• `games` - Team games\n"
                               "• `tasks` - Task/project updates\n"
                               "• `general` - General bot messages"}}
                ]
            else:
                blocks = [
                    {"type": "header", "text": {"type": "plain_text",
                        "text": "📢 Configured Channels", "emoji": True}},
                    {"type": "divider"}
                ]
                for ch in channels:
                    blocks.append({"type": "section", "text": {"type": "mrkdwn",
                        "text": f"*{ch['channel_type'].title()}*: <#{ch['channel_id']}|{ch['channel_name']}>"}})

                blocks.append({"type": "divider"})
                blocks.append({"type": "context", "elements": [{"type": "mrkdwn",
                    "text": "Use `/channel add [type]` or `/channel remove [type]` to manage"}]})

            respond(blocks=blocks, text="Channel configuration")
            return

        parts = text.split()
        action = parts[0].lower()

        if action == 'add' and len(parts) >= 2:
            channel_type = parts[1].lower()
            valid_types = ['announcements', 'birthdays', 'games', 'tasks', 'general']

            if channel_type not in valid_types:
                respond(text=f"Invalid type. Use one of: {', '.join(valid_types)}")
                return

            # Get channel info
            try:
                channel_info = client.conversations_info(channel=channel_id)
                channel_name = channel_info['channel']['name']
            except:
                channel_name = "unknown"

            self.db.add_bot_channel(channel_id, channel_name, channel_type)
            respond(text=f"✅ This channel is now configured for *{channel_type}* messages!")

        elif action == 'remove' and len(parts) >= 2:
            channel_type = parts[1].lower()
            channel = self.db.get_channel_by_type(channel_type)
            if channel:
                self.db.remove_bot_channel(channel['channel_id'])
                respond(text=f"✅ Removed *{channel_type}* channel configuration.")
            else:
                respond(text=f"No channel configured for {channel_type}.")

        else:
            respond(text="Usage: `/channel`, `/channel add [type]`, `/channel remove [type]`")

    async def _handle_announce_command(self, command, respond, client):
        """Handle /announce command for making announcements."""
        user_id = command.get("user_id")

        # Check onboarding first
        if self._check_onboarding_required(user_id, respond):
            return

        text = command.get("text", "").strip()

        # Check if user has permission
        user = self.db.get_user_by_slack_id(user_id)
        if not user or user.get('role') not in ('admin', 'manager'):
            respond(text="Only admins and managers can make announcements.")
            return

        if not text:
            respond(text="Usage: `/announce Your announcement message here`")
            return

        # Get announcement channel
        channel = self.db.get_channel_by_type('announcements')
        if not channel:
            respond(text="No announcement channel configured. Use `/channel add announcements` in the target channel first.")
            return

        # Build announcement
        blocks = [
            {"type": "header", "text": {"type": "plain_text",
                "text": "📢 Announcement", "emoji": True}},
            {"type": "divider"},
            {"type": "section", "text": {"type": "mrkdwn", "text": text}},
            {"type": "context", "elements": [{"type": "mrkdwn",
                "text": f"Posted by {user['name']}"}]}
        ]

        try:
            client.chat_postMessage(
                channel=channel['channel_id'],
                blocks=blocks,
                text=f"Announcement: {text[:100]}..."
            )
            respond(text=f"✅ Announcement posted to <#{channel['channel_id']}>!")
        except Exception as e:
            logger.error(f"Error posting announcement: {e}")
            respond(text="Failed to post announcement. Make sure I'm added to the channel.")

    async def _handle_capabilities_command(self, command, respond, client):
        """Handle /capabilities command - Show all bot capabilities."""
        user_id = command.get("user_id")

        # Check onboarding first
        if self._check_onboarding_required(user_id, respond):
            return

        text = command.get("text", "").strip().lower()

        # Filter by agent if specified
        agent_filter = None
        if text in ('hr', 'wonder woman', 'wonderwoman'):
            agent_filter = 'hr'
        elif text in ('product', 'batman', 'tasks', 'projects'):
            agent_filter = 'product'

        # Get learned skills from database
        learned_skills = self.db.get_all_skills(agent=agent_filter)

        # Build the response blocks
        blocks = [
            {"type": "header", "text": {"type": "plain_text",
                "text": "Super Agent Capabilities", "emoji": True}},
            {"type": "divider"}
        ]

        # Superman (always show)
        if not agent_filter:
            blocks.append({"type": "section", "text": {"type": "mrkdwn",
                "text": "*Superman - Coordinator*\n"
                       "• Route requests to the right specialist\n"
                       "• Handle greetings and general queries\n"
                       "• Coordinate between agents"}})
            blocks.append({"type": "divider"})

        # Wonder Woman (HR)
        if not agent_filter or agent_filter == 'hr':
            blocks.append({"type": "section", "text": {"type": "mrkdwn",
                "text": "*Wonder Woman - HR & Engagement*\n"
                       "• 🎂 Birthday management\n"
                       "• 🪔 Festival wishes and occasions\n"
                       "• 🎮 Team games (trivia, word chain, emoji)\n"
                       "• 🏆 Leaderboards and rankings\n"
                       "• 👤 User profile management"}})
            blocks.append({"type": "divider"})

        # Batman (Product)
        if not agent_filter or agent_filter == 'product':
            blocks.append({"type": "section", "text": {"type": "mrkdwn",
                "text": "*Batman - Projects & Tasks*\n"
                       "• 📁 Project management with phases\n"
                       "• 📊 Dashboards and statistics\n"
                       "• ✅ Task management (create, assign, update)\n"
                       "• 🔄 Status tracking and priorities\n"
                       "• 📈 Timeline and history\n"
                       "• 🔍 Smart search with suggestions"}})
            blocks.append({"type": "divider"})

        # Shared capabilities
        blocks.append({"type": "section", "text": {"type": "mrkdwn",
            "text": "*Shared Capabilities*\n"
                   "• 🧠 Learn new skills from users (`/learn`)\n"
                   "• 📝 Improve from feedback\n"
                   "• 🔗 Agent collaboration\n"
                   "• 💬 Conversation memory"}})

        # Learned skills section
        if learned_skills:
            blocks.append({"type": "divider"})
            blocks.append({"type": "section", "text": {"type": "mrkdwn",
                "text": f"*Learned Skills ({len(learned_skills)})*"}})

            # Group skills by agent
            hr_skills = [s for s in learned_skills if s.get('agent') == 'hr']
            product_skills = [s for s in learned_skills if s.get('agent') == 'product']
            shared_skills = [s for s in learned_skills if s.get('agent') == 'all']

            skill_text = ""
            if hr_skills and (not agent_filter or agent_filter == 'hr'):
                skill_text += "*Wonder Woman Skills:*\n"
                for s in hr_skills[:5]:
                    triggers = s['trigger_phrases'][:2] if isinstance(s['trigger_phrases'], list) else [s['trigger_phrases']]
                    skill_text += f"• `{s['name']}` - _{', '.join(triggers)}_\n"

            if product_skills and (not agent_filter or agent_filter == 'product'):
                skill_text += "*Batman Skills:*\n"
                for s in product_skills[:5]:
                    triggers = s['trigger_phrases'][:2] if isinstance(s['trigger_phrases'], list) else [s['trigger_phrases']]
                    skill_text += f"• `{s['name']}` - _{', '.join(triggers)}_\n"

            if shared_skills:
                skill_text += "*Shared Skills:*\n"
                for s in shared_skills[:5]:
                    triggers = s['trigger_phrases'][:2] if isinstance(s['trigger_phrases'], list) else [s['trigger_phrases']]
                    skill_text += f"• `{s['name']}` - _{', '.join(triggers)}_\n"

            if skill_text:
                blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": skill_text}})
        else:
            blocks.append({"type": "divider"})
            blocks.append({"type": "section", "text": {"type": "mrkdwn",
                "text": "*Learned Skills*\n_No custom skills yet. Use `/learn` to teach new commands._"}})

        # Footer
        blocks.append({"type": "divider"})
        blocks.append({"type": "context", "elements": [{"type": "mrkdwn",
            "text": "💡 Filter: `/capabilities hr` or `/capabilities product` | Teach: `/learn`"}]})

        respond(blocks=blocks, text="Justice League Capabilities")

    async def _handle_learn_command(self, command, respond, client):
        """Handle /learn command - Teach the agent a new skill."""
        user_id = command.get("user_id")

        # Check onboarding first
        if self._check_onboarding_required(user_id, respond):
            return

        text = command.get("text", "").strip()

        user = self.db.get_user_by_slack_id(user_id)
        if not user:
            respond(text="Please use `/onboard` first to set up your profile.")
            return

        if not text:
            # Show help for learning
            blocks = [
                {"type": "header", "text": {"type": "plain_text",
                    "text": "🧠 Teach the Justice League", "emoji": True}},
                {"type": "divider"},
                {"type": "section", "text": {"type": "mrkdwn",
                    "text": "*Teach a new skill:*\n\n"
                           "`/learn name:skill_name triggers:phrase1,phrase2 do:instructions`\n\n"
                           "*Parameters:*\n"
                           "• `name:` - Unique skill name (no spaces)\n"
                           "• `triggers:` - Comma-separated trigger phrases\n"
                           "• `do:` - What the agent should do\n"
                           "• `agent:` - Optional: hr, product, or all (default)\n"
                           "• `example:` - Optional: Example response"}},
                {"type": "divider"},
                {"type": "section", "text": {"type": "mrkdwn",
                    "text": "*Examples:*\n"
                           "```/learn name:morning_standup triggers:standup,daily update do:List my tasks for today and any blockers```\n\n"
                           "```/learn name:quick_task triggers:qt,quick task do:Create a task with high priority due today agent:product```\n\n"
                           "```/learn name:celebrate triggers:party time,celebration do:Send confetti and celebration emojis agent:hr```"}},
                {"type": "context", "elements": [{"type": "mrkdwn",
                    "text": "View learned skills: `/capabilities` | List skills: _'what skills do you know?'_"}]}
            ]
            respond(blocks=blocks, text="Learn Command Help")
            return

        # Parse the learn command
        params = {}
        current_key = None
        current_value = []

        # Handle key:value parsing
        for part in text.split():
            if ':' in part and part.split(':')[0] in ['name', 'triggers', 'do', 'agent', 'example', 'type']:
                if current_key:
                    params[current_key] = ' '.join(current_value)
                key, _, value = part.partition(':')
                current_key = key
                current_value = [value] if value else []
            else:
                current_value.append(part)

        if current_key:
            params[current_key] = ' '.join(current_value)

        # Validate required parameters
        if 'name' not in params:
            respond(text="❌ Missing `name:` parameter. Example: `/learn name:my_skill triggers:hello do:say hi`")
            return
        if 'triggers' not in params:
            respond(text="❌ Missing `triggers:` parameter. Example: `/learn name:my_skill triggers:hello,hi do:say hi`")
            return
        if 'do' not in params:
            respond(text="❌ Missing `do:` parameter. Example: `/learn name:my_skill triggers:hello do:say hi`")
            return

        # Parse triggers
        triggers = [t.strip() for t in params['triggers'].split(',') if t.strip()]
        if not triggers:
            respond(text="❌ Please provide at least one trigger phrase.")
            return

        # Check if skill already exists
        existing = self.db.get_skill(name=params['name'])
        if existing:
            respond(text=f"❌ Skill `{params['name']}` already exists. Choose a different name.")
            return

        # Create the skill
        try:
            skill_id = self.db.create_skill(
                name=params['name'],
                description=params['do'][:100],  # First 100 chars as description
                trigger_phrases=triggers,
                skill_type=params.get('type', 'workflow'),
                instructions=params['do'],
                taught_by=user['id'],
                example_output=params.get('example'),
                agent=params.get('agent', 'all')
            )

            agent_name = {
                'hr': 'Wonder Woman 🦸‍♀️',
                'product': 'Batman 🦇',
                'all': 'All Heroes'
            }.get(params.get('agent', 'all'), 'All Heroes')

            blocks = [
                {"type": "header", "text": {"type": "plain_text",
                    "text": "✅ New Skill Learned!", "emoji": True}},
                {"type": "section", "text": {"type": "mrkdwn",
                    "text": f"*Skill:* `{params['name']}`\n"
                           f"*Triggers:* {', '.join([f'_{t}_' for t in triggers])}\n"
                           f"*Assigned to:* {agent_name}\n"
                           f"*Instructions:* {params['do'][:200]}{'...' if len(params['do']) > 200 else ''}"}},
                {"type": "context", "elements": [{"type": "mrkdwn",
                    "text": f"Taught by {user['name']} | Skill ID: {skill_id}"}]}
            ]

            respond(blocks=blocks, text=f"Skill '{params['name']}' learned!")

        except Exception as e:
            logger.error(f"Error creating skill: {e}")
            respond(text=f"❌ Error learning skill: {str(e)}")

    async def _handle_create_agent_command(self, command, respond, client):
        """Handle /create-agent command - Create a custom agent."""
        user_id = command.get("user_id")

        # Check onboarding first
        if self._check_onboarding_required(user_id, respond):
            return

        text = command.get("text", "").strip()

        user = self.db.get_user_by_slack_id(user_id)
        if not user:
            respond(text="Please use `/onboard` first to set up your profile.")
            return

        # Check permissions - only managers and admins can create agents
        if user.get('role') not in ('manager', 'admin'):
            respond(text="❌ Only managers and admins can create agents.")
            return

        if not text:
            # Show help for creating agents
            blocks = [
                {"type": "header", "text": {"type": "plain_text",
                    "text": "🤖 Create a Custom Agent", "emoji": True}},
                {"type": "divider"},
                {"type": "section", "text": {"type": "mrkdwn",
                    "text": "*Create a new agent:*\n\n"
                           "`/create-agent name:agent_name display:Display Name keywords:kw1,kw2 desc:What it does`\n\n"
                           "*Required Parameters:*\n"
                           "• `name:` - Unique internal name (no spaces)\n"
                           "• `display:` - Display name (shown to users)\n"
                           "• `keywords:` - Comma-separated routing keywords\n"
                           "• `desc:` - Description of what the agent does\n\n"
                           "*Optional Parameters:*\n"
                           "• `prompt:` - Custom system prompt\n"
                           "• `tools:` - Tool categories: hr,product,scheduler,learning\n"
                           "• `icon:` - Emoji icon (default: 🤖)\n"
                           "• `handoff:` - Agents it can hand off to: hr,product,scheduler"}},
                {"type": "divider"},
                {"type": "section", "text": {"type": "mrkdwn",
                    "text": "*Examples:*\n\n"
                           "```/create-agent name:aquaman display:Aquaman keywords:swim,ocean,water desc:Handles water-related queries icon:🌊```\n\n"
                           "```/create-agent name:support display:Support Bot keywords:help,support,issue,bug desc:Handles support tickets tools:product,learning```"}},
                {"type": "context", "elements": [{"type": "mrkdwn",
                    "text": "View agents: `/list-agents` | Edit: `/edit-agent name:changes` | Delete: `/delete-agent name`"}]}
            ]
            respond(blocks=blocks, text="Create Agent Help")
            return

        # Parse the command
        params = self._parse_key_value_params(text,
            ['name', 'display', 'keywords', 'desc', 'prompt', 'tools', 'icon', 'handoff'])

        # Validate required parameters
        if 'name' not in params:
            respond(text="❌ Missing `name:` parameter.")
            return
        if 'display' not in params:
            respond(text="❌ Missing `display:` parameter.")
            return
        if 'keywords' not in params:
            respond(text="❌ Missing `keywords:` parameter.")
            return
        if 'desc' not in params:
            respond(text="❌ Missing `desc:` parameter.")
            return

        # Parse keywords
        keywords = [k.strip().lower() for k in params['keywords'].split(',') if k.strip()]
        if not keywords:
            respond(text="❌ Please provide at least one keyword.")
            return

        # Check if agent already exists
        existing = self.db.get_custom_agent(name=params['name'])
        if existing:
            respond(text=f"❌ Agent `{params['name']}` already exists. Choose a different name.")
            return

        # Build system prompt
        if 'prompt' in params:
            system_prompt = params['prompt']
        else:
            # Generate default prompt
            system_prompt = f"""You are *{params['display']}* - a specialist agent for Super Agent!

Your role: {params['desc']}

Today's date: {{today}}
Current user: {{user_name}} (Slack: {{slack_id}})

IMPORTANT RULES:
- Be professional and helpful
- Use your tools to help the user
- Format responses for Slack (use *bold*, _italic_)
- If a request is outside your expertise, hand off to another agent

Keywords you handle: {', '.join(keywords)}

Provide helpful, professional responses!
"""

        # Parse tool categories
        tool_categories = ['learning']  # Always include learning
        if 'tools' in params:
            for tc in params['tools'].split(','):
                tc = tc.strip().lower()
                if tc in ('hr', 'product', 'scheduler'):
                    tool_categories.append(tc)

        # Parse handoff agents
        can_handoff_to = None
        if 'handoff' in params:
            can_handoff_to = [h.strip().lower() for h in params['handoff'].split(',') if h.strip()]

        # Create the agent
        try:
            agent_id = self.db.create_custom_agent(
                name=params['name'],
                display_name=params['display'],
                description=params['desc'],
                system_prompt=system_prompt,
                routing_keywords=keywords,
                tool_categories=tool_categories,
                icon=params.get('icon', '🤖'),
                can_handoff_to=can_handoff_to,
                created_by=user['id']
            )

            blocks = [
                {"type": "header", "text": {"type": "plain_text",
                    "text": f"{params.get('icon', '🤖')} New Agent Created!", "emoji": True}},
                {"type": "section", "text": {"type": "mrkdwn",
                    "text": f"*Name:* `{params['name']}`\n"
                           f"*Display:* {params['display']}\n"
                           f"*Description:* {params['desc'][:150]}{'...' if len(params['desc']) > 150 else ''}\n"
                           f"*Keywords:* {', '.join([f'`{k}`' for k in keywords[:5]])}{'...' if len(keywords) > 5 else ''}\n"
                           f"*Tools:* {', '.join(tool_categories)}"}},
                {"type": "context", "elements": [{"type": "mrkdwn",
                    "text": f"Created by {user['name']} | Agent ID: {agent_id}"}]}
            ]

            respond(blocks=blocks, text=f"Agent '{params['display']}' created!")
            logger.info(f"Custom agent '{params['name']}' created by {user['name']}")

        except Exception as e:
            logger.error(f"Error creating agent: {e}")
            respond(text=f"❌ Error creating agent: {str(e)}")

    async def _handle_list_agents_command(self, command, respond, client):
        """Handle /list-agents command - List all agents."""
        user_id = command.get("user_id")

        # Check onboarding first
        if self._check_onboarding_required(user_id, respond):
            return

        # Get built-in agents
        builtin_agents = [
            {"icon": "🦸‍♂️", "name": "Superman", "role": "Supervisor", "desc": "Routes requests to specialists"},
            {"icon": "🦸‍♀️", "name": "Wonder Woman", "role": "HR", "desc": "Birthdays, celebrations, games"},
            {"icon": "🦇", "name": "Batman", "role": "Product", "desc": "Projects, tasks, dashboards"},
            {"icon": "⚡", "name": "The Flash", "role": "Scheduler", "desc": "Reminders, alarms, scheduling"},
        ]

        # Get custom agents
        custom_agents = self.db.get_all_custom_agents(include_system=False, active_only=True)

        blocks = [
            {"type": "header", "text": {"type": "plain_text",
                "text": "🤖 Agent Directory", "emoji": True}},
            {"type": "divider"},
            {"type": "section", "text": {"type": "mrkdwn",
                "text": "*Built-in Agents (System):*"}}
        ]

        for agent in builtin_agents:
            blocks.append({
                "type": "section",
                "text": {"type": "mrkdwn",
                    "text": f"{agent['icon']} *{agent['name']}* - _{agent['role']}_\n{agent['desc']}"}
            })

        if custom_agents:
            blocks.append({"type": "divider"})
            blocks.append({
                "type": "section",
                "text": {"type": "mrkdwn", "text": f"*Custom Agents ({len(custom_agents)}):*"}
            })

            for agent in custom_agents:
                keywords_str = ', '.join(agent['routing_keywords'][:3])
                blocks.append({
                    "type": "section",
                    "text": {"type": "mrkdwn",
                        "text": f"{agent.get('icon', '🤖')} *{agent['display_name']}* (`{agent['name']}`)\n"
                               f"_{agent['description'][:100]}{'...' if len(agent['description']) > 100 else ''}_\n"
                               f"Keywords: {keywords_str}"}
                })
        else:
            blocks.append({"type": "divider"})
            blocks.append({
                "type": "section",
                "text": {"type": "mrkdwn",
                    "text": "*Custom Agents:* _None yet_\n\nCreate one with `/create-agent`"}
            })

        blocks.append({
            "type": "context",
            "elements": [{"type": "mrkdwn",
                "text": "Create: `/create-agent` | Edit: `/edit-agent` | Delete: `/delete-agent`"}]
        })

        respond(blocks=blocks, text="Agent Directory")

    async def _handle_edit_agent_command(self, command, respond, client):
        """Handle /edit-agent command - Edit a custom agent."""
        user_id = command.get("user_id")

        # Check onboarding first
        if self._check_onboarding_required(user_id, respond):
            return

        text = command.get("text", "").strip()

        user = self.db.get_user_by_slack_id(user_id)
        if not user:
            respond(text="Please use `/onboard` first to set up your profile.")
            return

        # Check permissions
        if user.get('role') not in ('manager', 'admin'):
            respond(text="❌ Only managers and admins can edit agents.")
            return

        if not text:
            respond(text="Usage: `/edit-agent agent_name field:new_value`\n\n"
                        "Fields: `display:`, `desc:`, `keywords:`, `prompt:`, `tools:`, `icon:`, `handoff:`\n\n"
                        "Example: `/edit-agent aquaman desc:Now handles all water and marine queries`")
            return

        # Parse agent name and updates
        parts = text.split(maxsplit=1)
        agent_name = parts[0]

        # Get agent
        agent = self.db.get_custom_agent(name=agent_name)
        if not agent:
            respond(text=f"❌ Agent `{agent_name}` not found. Use `/list-agents` to see available agents.")
            return

        if agent.get('is_system'):
            respond(text="❌ Cannot edit built-in system agents.")
            return

        if len(parts) < 2:
            # Show current config
            blocks = [
                {"type": "header", "text": {"type": "plain_text",
                    "text": f"{agent.get('icon', '🤖')} Agent: {agent['display_name']}", "emoji": True}},
                {"type": "section", "text": {"type": "mrkdwn",
                    "text": f"*Internal Name:* `{agent['name']}`\n"
                           f"*Description:* {agent['description']}\n"
                           f"*Keywords:* {', '.join(agent['routing_keywords'])}\n"
                           f"*Tools:* {', '.join(agent['tool_categories'])}\n"
                           f"*Can Handoff To:* {', '.join(agent.get('can_handoff_to') or ['none'])}"}},
                {"type": "context", "elements": [{"type": "mrkdwn",
                    "text": "Edit with: `/edit-agent " + agent['name'] + " field:new_value`"}]}
            ]
            respond(blocks=blocks, text=f"Agent: {agent['display_name']}")
            return

        # Parse updates
        params = self._parse_key_value_params(parts[1],
            ['display', 'desc', 'keywords', 'prompt', 'tools', 'icon', 'handoff'])

        if not params:
            respond(text="❌ No valid updates provided. Use `field:value` format.")
            return

        # Build update dict
        updates = {}
        if 'display' in params:
            updates['display_name'] = params['display']
        if 'desc' in params:
            updates['description'] = params['desc']
        if 'keywords' in params:
            updates['routing_keywords'] = [k.strip().lower() for k in params['keywords'].split(',')]
        if 'prompt' in params:
            updates['system_prompt'] = params['prompt']
        if 'tools' in params:
            updates['tool_categories'] = ['learning'] + [t.strip().lower() for t in params['tools'].split(',')
                                                         if t.strip().lower() in ('hr', 'product', 'scheduler')]
        if 'icon' in params:
            updates['icon'] = params['icon']
        if 'handoff' in params:
            updates['can_handoff_to'] = [h.strip().lower() for h in params['handoff'].split(',')]

        # Update agent
        try:
            self.db.update_custom_agent(agent['id'], **updates)
            respond(text=f"✅ Agent `{agent_name}` updated successfully!\n\nUpdated: {', '.join(updates.keys())}")
            logger.info(f"Agent '{agent_name}' updated by {user['name']}: {list(updates.keys())}")

        except Exception as e:
            logger.error(f"Error updating agent: {e}")
            respond(text=f"❌ Error updating agent: {str(e)}")

    async def _handle_delete_agent_command(self, command, respond, client):
        """Handle /delete-agent command - Delete a custom agent."""
        user_id = command.get("user_id")

        # Check onboarding first
        if self._check_onboarding_required(user_id, respond):
            return

        text = command.get("text", "").strip()

        user = self.db.get_user_by_slack_id(user_id)
        if not user:
            respond(text="Please use `/onboard` first to set up your profile.")
            return

        # Check permissions - only admins can delete agents
        if user.get('role') != 'admin':
            respond(text="❌ Only admins can delete agents.")
            return

        if not text:
            respond(text="Usage: `/delete-agent agent_name`\n\n"
                        "Use `/list-agents` to see available agents.")
            return

        agent_name = text.strip()

        # Get agent
        agent = self.db.get_custom_agent(name=agent_name)
        if not agent:
            respond(text=f"❌ Agent `{agent_name}` not found.")
            return

        if agent.get('is_system'):
            respond(text="❌ Cannot delete built-in system agents.")
            return

        # Delete agent
        try:
            self.db.delete_custom_agent(agent['id'])
            respond(text=f"✅ Agent `{agent_name}` ({agent['display_name']}) has been deleted.")
            logger.info(f"Agent '{agent_name}' deleted by {user['name']}")

        except Exception as e:
            logger.error(f"Error deleting agent: {e}")
            respond(text=f"❌ Error deleting agent: {str(e)}")

    def _parse_key_value_params(self, text: str, valid_keys: list) -> dict:
        """Parse key:value parameters from text."""
        params = {}
        current_key = None
        current_value = []

        for part in text.split():
            if ':' in part:
                potential_key = part.split(':')[0].lower()
                if potential_key in valid_keys:
                    if current_key:
                        params[current_key] = ' '.join(current_value)
                    key, _, value = part.partition(':')
                    current_key = key.lower()
                    current_value = [value] if value else []
                else:
                    current_value.append(part)
            else:
                current_value.append(part)

        if current_key:
            params[current_key] = ' '.join(current_value)

        return params

    def _get_onboard_status_blocks(self, user: dict, slack_name: str) -> list:
        """Get onboarding status blocks for existing user."""
        return [
            {"type": "header", "text": {"type": "plain_text",
                "text": "👤 Your Profile", "emoji": True}},
            {"type": "divider"},
            {"type": "section", "text": {"type": "mrkdwn",
                "text": f"Hi *{slack_name}*! You're already onboarded.\n\n"
                       f"*Current details:*\n"
                       f"• Name: {user['name']}\n"
                       f"• Email: {user.get('email') or 'Not set'}\n"
                       f"• Role: {user['role'].title()}\n"
                       f"• Birthday: {user.get('birthday') or 'Not set'}"}},
            {"type": "divider"},
            {"type": "section", "text": {"type": "mrkdwn",
                "text": "*Update your profile:*\n"
                       "• `/onboard role:manager` - Change role\n"
                       "• `/onboard birthday:1990-06-15` - Set birthday\n"
                       "• `/onboard name:John Doe` - Change display name\n"
                       "• Combine: `/onboard role:admin birthday:1990-01-15`\n\n"
                       "*Roles:* employee, manager, admin"}}
        ]

    def _get_onboard_form_blocks(self, slack_name: str, slack_email: str) -> list:
        """Get onboarding form blocks for new user."""
        return [
            {"type": "header", "text": {"type": "plain_text",
                "text": "👋 Welcome! Let's get you set up", "emoji": True}},
            {"type": "divider"},
            {"type": "section", "text": {"type": "mrkdwn",
                "text": f"Hi *{slack_name}*! You're not yet onboarded.\n\n"
                       f"*Detected from Slack:*\n"
                       f"• Name: {slack_name}\n"
                       f"• Email: {slack_email or 'Not available'}"}},
            {"type": "divider"},
            {"type": "section", "text": {"type": "mrkdwn",
                "text": "*Quick onboard:*\n"
                       "`/onboard` - Onboard with defaults\n"
                       "`/onboard birthday:1990-06-15` - With birthday\n\n"
                       "*Or just type:*\n"
                       "_set my birthday to June 15_ after onboarding"}},
            {"type": "context", "elements": [{"type": "mrkdwn",
                "text": "Your profile will be created automatically when you start interacting!"}]}
        ]

    async def _get_user_info(self, client, user_id: str) -> dict:
        """Get user information from Slack and database."""
        try:
            result = client.users_info(user=user_id)
            slack_user = result["user"]

            # Get or create user in database
            db_user = self.db.get_user_by_slack_id(user_id)

            return {
                "slack_id": user_id,
                "name": slack_user.get("real_name", slack_user.get("name", "Unknown")),
                "email": slack_user.get("profile", {}).get("email"),
                "role": db_user.get("role", "employee") if db_user else "employee",
                "db_id": db_user.get("id") if db_user else None
            }
        except Exception as e:
            logger.error(f"Error getting user info for {user_id}: {e}")
            return {
                "slack_id": user_id,
                "name": "Unknown User",
                "email": None,
                "role": "employee",
                "db_id": None
            }

    def _get_db_user_id(self, slack_id: str) -> Optional[int]:
        """Get database user ID from Slack ID."""
        user = self.db.get_user_by_slack_id(slack_id)
        return user["id"] if user else None

    # ==================== ONBOARDING FLOW ====================

    def _check_onboarding_required(self, user_id: str, respond) -> bool:
        """Check if user needs to complete onboarding. Returns True if blocked."""
        if not self.db.is_onboarding_complete(user_id):
            respond(
                text="Please complete onboarding first!",
                blocks=[
                    {
                        "type": "section",
                        "text": {
                            "type": "mrkdwn",
                            "text": "⚠️ *Onboarding Required*\n\n"
                                   "Please complete your profile setup first to access this feature.\n\n"
                                   "Use `/onboard` or just send me a message to get started!"
                        }
                    },
                    {
                        "type": "actions",
                        "elements": [
                            {
                                "type": "button",
                                "text": {"type": "plain_text", "text": "🚀 Start Onboarding", "emoji": True},
                                "style": "primary",
                                "action_id": "onboarding_start"
                            }
                        ]
                    }
                ]
            )
            return True
        return False

    def _get_onboarding_welcome_blocks(self, name: str) -> list:
        """Get welcome message with onboarding start button."""
        return [
            {
                "type": "header",
                "text": {"type": "plain_text", "text": "👋 Welcome to Super Agent!", "emoji": True}
            },
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"Hi *{name}*! I'm Super Agent - your workplace assistant powered by AI.\n\n"
                           f"Before we get started, let me set up your profile. This will only take a minute!"
                }
            },
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": "*What I can help you with:*\n"
                           "• 🦸‍♀️ *Wonder Woman* - Birthdays, celebrations, team games\n"
                           "• 🦇 *Batman* - Projects, tasks, dashboards\n"
                           "• ⚡ *The Flash* - Reminders, alarms, scheduling\n"
                           "• 🤖 *Custom Agents* - Create your own specialists!"
                }
            },
            {"type": "divider"},
            {
                "type": "actions",
                "elements": [
                    {
                        "type": "button",
                        "text": {"type": "plain_text", "text": "🚀 Let's Get Started!", "emoji": True},
                        "style": "primary",
                        "action_id": "onboarding_start"
                    }
                ]
            }
        ]

    async def _continue_onboarding_flow(self, user_id: str, text: str, say, db_user: dict):
        """Continue the onboarding flow based on current step."""
        step = db_user.get('onboarding_step', 0)

        # Step 0: Waiting to start (handled by button)
        if step == 0:
            say(blocks=self._get_onboarding_welcome_blocks(db_user['name']))
            return

        # Step 1: Collecting birthday
        if step == 1:
            # Try to parse birthday from text
            birthday = self._parse_date_from_text(text)
            if birthday:
                self.db.update_onboarding_step(db_user['id'], 2, birthday=birthday)
                say(blocks=self._get_onboarding_step2_blocks(db_user['name'], birthday))
            else:
                # Invalid date, ask again
                say(blocks=[
                    {"type": "section", "text": {"type": "mrkdwn",
                        "text": "I couldn't understand that date. Please enter just the day and month like:\n"
                               "• `15 June` or `June 15` or `15/06` or `06-15`\n\n"
                               "Or click *Skip* if you'd rather not share."}},
                    {"type": "actions", "elements": [
                        {"type": "button", "text": {"type": "plain_text", "text": "Skip Birthday"},
                         "action_id": "onboarding_skip_birthday"}
                    ]}
                ])
            return

        # Step 2: Collecting role
        if step == 2:
            role = text.lower().strip()
            if role in ['employee', 'manager', 'admin']:
                self.db.update_onboarding_step(db_user['id'], 3, role=role)
                say(blocks=self._get_onboarding_step3_blocks(db_user['name']))
            else:
                say(text="Please select your role using the buttons below:",
                    blocks=self._get_onboarding_role_blocks())
            return

        # Step 3: Collecting department
        if step == 3:
            department = text.strip()
            if department:
                self.db.update_onboarding_step(db_user['id'], 4, department=department)
                # Complete onboarding
                self.db.complete_onboarding(db_user['id'])
                say(blocks=self._get_onboarding_complete_blocks(db_user['name']))
            else:
                say(text="What department or team are you in? (e.g., Engineering, Marketing, HR)")
            return

    async def _handle_onboarding_action(self, body: dict, client, action: str):
        """Handle onboarding button actions."""
        user_id = body["user"]["id"]
        channel_id = body["channel"]["id"]

        db_user = self.db.get_user_by_slack_id(user_id)
        if not db_user:
            return

        if action == "start":
            # Move to step 1: Birthday
            self.db.update_onboarding_step(db_user['id'], 1)
            client.chat_postMessage(
                channel=channel_id,
                blocks=self._get_onboarding_step1_blocks(db_user['name'])
            )

        elif action == "skip_birthday":
            # Skip birthday, move to step 2: Role
            self.db.update_onboarding_step(db_user['id'], 2)
            client.chat_postMessage(
                channel=channel_id,
                blocks=self._get_onboarding_role_blocks()
            )

        elif action.startswith("role_"):
            role = action.replace("role_", "")
            self.db.update_onboarding_step(db_user['id'], 3, role=role)
            client.chat_postMessage(
                channel=channel_id,
                blocks=self._get_onboarding_step3_blocks(db_user['name'])
            )

        elif action == "complete":
            self.db.complete_onboarding(db_user['id'])
            client.chat_postMessage(
                channel=channel_id,
                blocks=self._get_onboarding_complete_blocks(db_user['name'])
            )

        elif action.startswith("dept_"):
            # Department selection
            department = action.replace("dept_", "").replace("_", " ").title()
            self.db.update_onboarding_step(db_user['id'], 4, department=department)
            self.db.complete_onboarding(db_user['id'])
            client.chat_postMessage(
                channel=channel_id,
                blocks=self._get_onboarding_complete_blocks(db_user['name'])
            )

    def _get_onboarding_step1_blocks(self, name: str) -> list:
        """Step 1: Ask for birthday (day and month only)."""
        return [
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"*Step 1 of 3: Birthday* 🎂\n\n"
                           f"When's your birthday, {name.split()[0]}? We'll make sure to celebrate!\n\n"
                           f"Just tell me the date and month (e.g., `15 June` or `June 15` or `15/06`)"
                }
            },
            {"type": "divider"},
            {
                "type": "actions",
                "elements": [
                    {
                        "type": "button",
                        "text": {"type": "plain_text", "text": "Skip This"},
                        "action_id": "onboarding_skip_birthday"
                    }
                ]
            }
        ]

    def _get_onboarding_step2_blocks(self, name: str, birthday: str = None) -> list:
        """Step 2: Ask for role."""
        birthday_text = f"✅ Birthday saved: {birthday}\n\n" if birthday else ""
        return self._get_onboarding_role_blocks(birthday_text)

    def _get_onboarding_role_blocks(self, prefix_text: str = "") -> list:
        """Role selection blocks."""
        return [
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"{prefix_text}*Step 2 of 3: Your Role* 👤\n\n"
                           f"What's your role in the organization?"
                }
            },
            {"type": "divider"},
            {
                "type": "actions",
                "elements": [
                    {
                        "type": "button",
                        "text": {"type": "plain_text", "text": "👤 Employee", "emoji": True},
                        "action_id": "onboarding_role_employee"
                    },
                    {
                        "type": "button",
                        "text": {"type": "plain_text", "text": "👔 Manager", "emoji": True},
                        "action_id": "onboarding_role_manager"
                    },
                    {
                        "type": "button",
                        "text": {"type": "plain_text", "text": "⚙️ Admin", "emoji": True},
                        "action_id": "onboarding_role_admin"
                    }
                ]
            }
        ]

    def _get_onboarding_step3_blocks(self, name: str) -> list:
        """Step 3: Ask for department with buttons."""
        return [
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"*Step 3 of 3: Department* 🏢\n\n"
                           f"What department or team are you in?"
                }
            },
            {
                "type": "actions",
                "elements": [
                    {"type": "button", "text": {"type": "plain_text", "text": "Engineering"}, "action_id": "dept_engineering"},
                    {"type": "button", "text": {"type": "plain_text", "text": "Product"}, "action_id": "dept_product"},
                    {"type": "button", "text": {"type": "plain_text", "text": "Design"}, "action_id": "dept_design"},
                    {"type": "button", "text": {"type": "plain_text", "text": "Marketing"}, "action_id": "dept_marketing"}
                ]
            },
            {
                "type": "actions",
                "elements": [
                    {"type": "button", "text": {"type": "plain_text", "text": "Sales"}, "action_id": "dept_sales"},
                    {"type": "button", "text": {"type": "plain_text", "text": "HR"}, "action_id": "dept_hr"},
                    {"type": "button", "text": {"type": "plain_text", "text": "Finance"}, "action_id": "dept_finance"},
                    {"type": "button", "text": {"type": "plain_text", "text": "Operations"}, "action_id": "dept_operations"}
                ]
            },
            {
                "type": "context",
                "elements": [{"type": "mrkdwn", "text": "Or just type your department name if not listed"}]
            }
        ]

    def _get_onboarding_complete_blocks(self, name: str) -> list:
        """Onboarding complete message."""
        first_name = name.split()[0]
        return [
            {
                "type": "header",
                "text": {"type": "plain_text", "text": "🎉 You're All Set!", "emoji": True}
            },
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"Welcome aboard, *{first_name}*! Your profile is now complete.\n\n"
                           f"You now have access to all Super Agent features!"
                }
            },
            {"type": "divider"},
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": "*Quick Start:*\n"
                           "• Say `hi` or `help` to see what I can do\n"
                           "• `/tasks` - View your tasks\n"
                           "• `/projects` - Browse projects\n"
                           "• `/capabilities` - See all features & skills\n"
                           "• `/help` - Full help guide"
                }
            },
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": "*Try asking me:*\n"
                           "• _\"Create a task to review the proposal\"_\n"
                           "• _\"Remind me in 30 minutes about the meeting\"_\n"
                           "• _\"Who has a birthday this week?\"_"
                }
            },
            {
                "type": "context",
                "elements": [{"type": "mrkdwn", "text": "Type `/help` anytime for the full guide!"}]
            }
        ]

    def _parse_date_from_text(self, text: str) -> Optional[str]:
        """Parse date from various formats and return MM-DD (without year for birthdays)."""
        text = text.strip()

        months = {
            'january': '01', 'february': '02', 'march': '03', 'april': '04',
            'may': '05', 'june': '06', 'july': '07', 'august': '08',
            'september': '09', 'october': '10', 'november': '11', 'december': '12',
            'jan': '01', 'feb': '02', 'mar': '03', 'apr': '04', 'jun': '06',
            'jul': '07', 'aug': '08', 'sep': '09', 'oct': '10', 'nov': '11', 'dec': '12'
        }

        # Try DD/MM or DD-MM format (day first, then month)
        match = re.match(r'^(\d{1,2})[/-](\d{1,2})$', text)
        if match:
            day, month = match.groups()
            day_int, month_int = int(day), int(month)
            if 1 <= day_int <= 31 and 1 <= month_int <= 12:
                return f"{month.zfill(2)}-{day.zfill(2)}"

        # Try natural formats: "June 15" or "15 June" or "June 15th"
        text_lower = text.lower().replace(',', ' ').replace('st', '').replace('nd', '').replace('rd', '').replace('th', '')
        for month_name, month_num in months.items():
            if month_name in text_lower:
                # Extract day
                numbers = re.findall(r'\d+', text)
                if numbers:
                    day = int(numbers[0])
                    if 1 <= day <= 31:
                        return f"{month_num}-{str(day).zfill(2)}"

        # Try ISO format: YYYY-MM-DD (extract just MM-DD)
        match = re.match(r'^\d{4}-(\d{2})-(\d{2})$', text)
        if match:
            month, day = match.groups()
            return f"{month}-{day}"

        # Try DD/MM/YYYY or DD-MM-YYYY (extract just MM-DD)
        match = re.match(r'^(\d{1,2})[/-](\d{1,2})[/-]\d{4}$', text)
        if match:
            day, month = match.groups()
            return f"{month.zfill(2)}-{day.zfill(2)}"

        return None

    def _get_onboard_prompt_blocks(self, name: str) -> list:
        """Get onboarding prompt blocks for new users."""
        return [
            {
                "type": "header",
                "text": {
                    "type": "plain_text",
                    "text": "Welcome to Super Agent!",
                    "emoji": True
                }
            },
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"Hi *{name}*! I don't have you in my system yet.\n\nTo get started, please onboard yourself using the `/onboard` command."
                }
            },
            {"type": "divider"},
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": "*How to onboard:*\n`/onboard` - Basic registration with your Slack profile\n`/onboard birthday:YYYY-MM-DD` - Include your birthday for celebrations"
                }
            },
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": "*Examples:*\n• `/onboard`\n• `/onboard birthday:1990-05-15`"
                }
            },
            {
                "type": "context",
                "elements": [
                    {
                        "type": "mrkdwn",
                        "text": "Once onboarded, you'll have access to all Super Agent features: tasks, projects, reminders, and more!"
                    }
                ]
            }
        ]

    def _get_help_blocks(self) -> list:
        """Get comprehensive help message blocks."""
        # Get dynamic data
        learned_skills = self.db.get_all_skills()
        custom_agents = self.db.get_all_custom_agents(include_system=False, active_only=True)

        blocks = [
            {
                "type": "header",
                "text": {"type": "plain_text", "text": "📚 Super Agent - Complete Guide", "emoji": True}
            },
            {"type": "divider"},

            # Overview
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": "*Super Agent* is your AI-powered workplace assistant with specialized agents:\n\n"
                           "🦸‍♂️ *Superman* - Coordinates everything, routes your requests\n"
                           "🦸‍♀️ *Wonder Woman* - HR, birthdays, celebrations, team games\n"
                           "🦇 *Batman* - Projects, tasks, deadlines, dashboards\n"
                           "⚡ *The Flash* - Reminders, alarms, scheduling"
                }
            },
            {"type": "divider"},

            # Wonder Woman Section
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": "*🦸‍♀️ WONDER WOMAN - HR & Engagement*\n\n"
                           "*Birthday Management:*\n"
                           "• _\"Set my birthday to June 15\"_\n"
                           "• _\"Whose birthday is today?\"_\n"
                           "• _\"Show upcoming birthdays this month\"_\n"
                           "• `/birthday` - Quick birthday check\n\n"
                           "*Celebrations & Festivals:*\n"
                           "• _\"What festivals are coming up?\"_\n"
                           "• _\"Send Diwali wishes\"_\n\n"
                           "*Team Games:*\n"
                           "• _\"Let's play a game\"_\n"
                           "• _\"Start trivia\"_\n"
                           "• _\"Show leaderboard\"_\n"
                           "• `/game` - Start a game\n"
                           "• `/leaderboard` - View rankings"
                }
            },
            {"type": "divider"},

            # Batman Section
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": "*🦇 BATMAN - Projects & Tasks*\n\n"
                           "*Project Management:*\n"
                           "• _\"Create project Mobile App\"_\n"
                           "• _\"List all projects\"_ or `/projects`\n"
                           "• _\"Show details for Website project\"_\n"
                           "• _\"Project dashboard for Mobile App\"_\n"
                           "• `/dashboard` - Project overview\n\n"
                           "*Task Management:*\n"
                           "• _\"Create task Fix login bug, assign to John, high priority, due tomorrow\"_\n"
                           "• _\"My tasks\"_ or `/tasks`\n"
                           "• _\"Mark task 5 as done\"_\n"
                           "• _\"Assign task 3 to Sarah\"_\n"
                           "• _\"Set task 2 priority to high\"_\n"
                           "• _\"Show timeline for task 5\"_"
                }
            },
            {"type": "divider"},

            # The Flash Section
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": "*⚡ THE FLASH - Scheduling & Reminders*\n\n"
                           "*One-time Reminders:*\n"
                           "• _\"Remind me in 30 minutes about the call\"_\n"
                           "• _\"Remind me at 3pm to check email\"_\n"
                           "• _\"Set alarm for 9am tomorrow\"_\n\n"
                           "*Recurring Reminders:*\n"
                           "• _\"Set daily standup reminder at 10am\"_\n"
                           "• _\"Remind me every Monday about reports\"_\n"
                           "• _\"Weekly reminder for team sync\"_\n\n"
                           "*Managing Reminders:*\n"
                           "• _\"List my reminders\"_\n"
                           "• _\"Cancel reminder 5\"_\n"
                           "• _\"Show upcoming reminders\"_"
                }
            },
            {"type": "divider"},

            # Skill Learning Section
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": "*🧠 SKILL LEARNING*\n\n"
                           "Teach Super Agent new skills with `/learn`:\n\n"
                           "*Creating Skills:*\n"
                           "```/learn name:quick_task triggers:qt,quick task do:Create a task with high priority due today agent:product```\n\n"
                           "*Parameters:*\n"
                           "• `name:` - Unique skill name\n"
                           "• `triggers:` - Phrases that activate it\n"
                           "• `do:` - What the agent should do\n"
                           "• `agent:` - hr, product, scheduler, or all"
                }
            },
        ]

        # Add learned skills if any
        if learned_skills:
            skills_text = "*📖 Learned Skills:*\n"
            for skill in learned_skills[:8]:
                triggers = skill.get('trigger_phrases', [])
                trigger_str = ', '.join([f'`{t}`' for t in triggers[:2]])
                skills_text += f"• *{skill['name']}* - {trigger_str}\n"
            if len(learned_skills) > 8:
                skills_text += f"_...and {len(learned_skills) - 8} more_\n"
            skills_text += "\nUse `/capabilities` to see all skills."

            blocks.append({
                "type": "section",
                "text": {"type": "mrkdwn", "text": skills_text}
            })

        blocks.append({"type": "divider"})

        # Custom Agents Section
        blocks.append({
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": "*🤖 CUSTOM AGENTS*\n\n"
                       "Create your own specialized agents!\n\n"
                       "*Commands:*\n"
                       "• `/create-agent` - Create a new agent\n"
                       "• `/list-agents` - View all agents\n"
                       "• `/edit-agent` - Modify an agent\n"
                       "• `/delete-agent` - Remove an agent\n\n"
                       "*Example:*\n"
                       "```/create-agent name:support display:Support Bot keywords:help,issue,bug desc:Handles support tickets```"
            }
        })

        # Add custom agents if any
        if custom_agents:
            agents_text = "*🤖 Active Custom Agents:*\n"
            for agent in custom_agents[:5]:
                keywords = ', '.join(agent['routing_keywords'][:3])
                agents_text += f"• {agent.get('icon', '🤖')} *{agent['display_name']}* - _{keywords}_\n"
            if len(custom_agents) > 5:
                agents_text += f"_...and {len(custom_agents) - 5} more_"

            blocks.append({
                "type": "section",
                "text": {"type": "mrkdwn", "text": agents_text}
            })

        blocks.append({"type": "divider"})

        # Quick Reference
        blocks.append({
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": "*⚡ QUICK COMMANDS*\n\n"
                       "| Command | Description |\n"
                       "|---------|-------------|\n"
                       "| `/help` | This guide |\n"
                       "| `/tasks` | Your tasks |\n"
                       "| `/projects` | List projects |\n"
                       "| `/birthday` | Upcoming birthdays |\n"
                       "| `/dashboard` | Project overview |\n"
                       "| `/capabilities` | All features |\n"
                       "| `/learn` | Teach new skill |\n"
                       "| `/list-agents` | View agents |"
            }
        })

        # Footer
        blocks.append({
            "type": "context",
            "elements": [{
                "type": "mrkdwn",
                "text": "💡 *Tip:* Just chat naturally! Say _\"help me with tasks\"_ or _\"what can you do?\"_ anytime."
            }]
        })

        return blocks

    def _get_greeting_response(self, name: str) -> dict:
        """Get a greeting response."""
        first_name = name.split()[0] if name else "there"
        return {
            "text": f"Hi {first_name}! Super Agent is here to help!",
            "blocks": [{
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"Hi *{first_name}*! I'm *Super Agent* - your workplace assistant.\n\n"
                           f"I can help you with:\n\n"
                           f"• *Wonder Woman* - Birthdays, festivals & team games\n"
                           f"• *Batman* - Projects, tasks & dashboards\n"
                           f"• *The Flash* - Reminders, alarms & scheduling\n\n"
                           f"Just tell me what you need, or say 'help' to see all capabilities."
                }
            }]
        }

    def _get_unknown_response(self) -> dict:
        """Get response for unknown intent."""
        return {
            "text": "I need a bit more information to help you.",
            "blocks": [{
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": "I'm not sure what you're looking for. Here's what I can help with:\n\n"
                           "*HR & Engagement (Wonder Woman)*\n"
                           "• _'upcoming birthdays'_ or `/birthday`\n"
                           "• _'play a game'_ or `/game`\n\n"
                           "*Projects & Tasks (Batman)*\n"
                           "• _'list projects'_ or `/dashboard`\n"
                           "• _'my tasks'_ or `/tasks`\n\n"
                           "_Say 'help' to see all capabilities._"
                }
            }]
        }

    async def _notify_manager(self, client, notification: dict):
        """Send notification to a manager."""
        try:
            manager_slack_id = notification.get('slack_id')
            message = notification.get('message', 'You have a notification')
            blocks = notification.get('blocks')

            if manager_slack_id:
                if blocks:
                    client.chat_postMessage(
                        channel=manager_slack_id,
                        blocks=blocks,
                        text=message
                    )
                else:
                    client.chat_postMessage(
                        channel=manager_slack_id,
                        text=message
                    )
                logger.info(f"Notification sent to manager: {manager_slack_id}")
        except Exception as e:
            logger.error(f"Error notifying manager: {e}")

    async def _notify_user(self, client, notification: dict):
        """Send notification to a user."""
        try:
            user_slack_id = notification.get('slack_id')
            message = notification.get('message', 'You have a notification')
            blocks = notification.get('blocks')

            if user_slack_id:
                if blocks:
                    client.chat_postMessage(
                        channel=user_slack_id,
                        blocks=blocks,
                        text=message
                    )
                else:
                    client.chat_postMessage(
                        channel=user_slack_id,
                        text=message
                    )
                logger.info(f"Notification sent to user: {user_slack_id}")
        except Exception as e:
            logger.error(f"Error notifying user: {e}")

    def broadcast_to_channel(self, channel_id: str, message: str, blocks: list = None):
        """Broadcast a message to a channel."""
        try:
            client = self.app.client
            if blocks:
                client.chat_postMessage(
                    channel=channel_id,
                    blocks=blocks,
                    text=message
                )
            else:
                client.chat_postMessage(
                    channel=channel_id,
                    text=message
                )
            logger.info(f"Message broadcast to channel: {channel_id}")
            return True
        except Exception as e:
            logger.error(f"Error broadcasting to channel: {e}")
            return False

    def get_all_users_in_workspace(self) -> list:
        """Get all users in the workspace for broadcasting."""
        try:
            result = self.app.client.users_list()
            users = []
            for member in result.get('members', []):
                if not member.get('is_bot') and not member.get('deleted'):
                    users.append({
                        'slack_id': member['id'],
                        'name': member.get('real_name', member.get('name', 'Unknown')),
                        'email': member.get('profile', {}).get('email')
                    })
            return users
        except Exception as e:
            logger.error(f"Error getting workspace users: {e}")
            return []

    def start(self, use_socket_mode: bool = True):
        """Start the Slack app."""
        if use_socket_mode:
            if not self.config.SLACK_APP_TOKEN:
                raise ValueError("SLACK_APP_TOKEN required for Socket Mode")

            handler = SocketModeHandler(self.app, self.config.SLACK_APP_TOKEN)
            logger.info("Starting Slack bot in Socket Mode...")
            handler.start()
        else:
            logger.info("Starting Slack bot in HTTP mode...")
            self.app.start(port=3000)
