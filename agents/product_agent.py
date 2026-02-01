"""Product Agent for handling tasks, projects, and followups with conversation memory."""

import json
import logging
import re
from datetime import datetime, timedelta
from typing import Optional

from .base_agent import BaseAgent

logger = logging.getLogger(__name__)


class ProductAgent(BaseAgent):
    """Agent for handling task and project management with context awareness."""

    def get_system_prompt(self) -> str:
        return """You are a project and task management assistant with memory and smart understanding.

Your capabilities:
1. Create and manage projects
2. Create tasks (individual or under a project)
3. Assign tasks to team members
4. Track task timelines and status
5. Set up followups and reminders
6. Understand natural language queries about tasks and projects

IMPORTANT: Today's date is {today}.

CONTEXT AWARENESS - VERY IMPORTANT:
- You have access to conversation history. Use it to understand context.
- When user says "it", "that", "this task", "the task", refer to the last mentioned task ID
- When user says "assign it to X", "mark it done", "update it", refer to the last task
- Remember project and task IDs from previous messages
- If user creates a task and then says "set high priority", apply to the just-created task

NATURAL LANGUAGE UNDERSTANDING:
- "timeline for the login task in Website project" -> search task by name in project
- "what tasks are in Website project" -> list tasks in project
- "show project Website details" -> project_details action with stats
- "when will Website project complete" -> project_details for completion estimate
- If user mentions a task/project by name instead of ID, search for it
- If multiple matches found, ASK USER to choose (disambiguation)

When parsing requests, respond with valid JSON:
{{
  "action": "create_project" | "list_projects" | "view_project" | "project_overview" | "project_details" |
            "create_task" | "list_tasks" | "update_task" | "mark_done" | "assign_task" |
            "set_priority" | "add_followup" | "view_timeline" | "my_assigned_tasks" |
            "search_task" | "search_project" | "help" | "clarify",
  "data": {{
    "title": "task/project title",
    "description": "description",
    "project_name": "project to add task to or search",
    "project_id": number,
    "task_id": number,
    "task_name": "task name to search",
    "assignee_name": "person to assign to",
    "priority": "low" | "medium" | "high",
    "due_date": "YYYY-MM-DD",
    "start_date": "YYYY-MM-DD",
    "status": "todo" | "in_progress" | "done" | "blocked",
    "followup_date": "YYYY-MM-DD",
    "followup_frequency": "none" | "daily" | "weekly",
    "use_last_task": true (if referring to previously mentioned task),
    "search_in_project": "project name when searching tasks"
  }},
  "message": "Clarification message if needed"
}}

Examples:
- "create project Website Redesign" -> action: create_project, title: "Website Redesign"
- "create task Fix login bug" -> action: create_task, title: "Fix login bug"
- [After creating task] "assign it to Rahul" -> action: assign_task, use_last_task: true, assignee_name: "Rahul"
- "timeline for login bug task" -> action: search_task, task_name: "login bug"
- "timeline for task in Website project" -> action: search_task, search_in_project: "Website"
- "project details for Website" -> action: project_details, project_name: "Website"
- "when will project X complete" -> action: project_details, project_name: "X"
- "what tasks are in Mobile App project" -> action: list_tasks, project_name: "Mobile App"
- "project overview for Website" -> action: project_overview, project_name: "Website\""""

    async def process(self, message: str, user_info: dict,
                      context: dict = None) -> dict:
        """Process task-related messages with conversation context."""
        try:
            today = datetime.now().strftime("%Y-%m-%d")
            system_prompt = self.get_system_prompt().format(today=today)

            user_id = user_info.get('slack_id', 'unknown')

            # Use the base agent's OpenAI call with memory
            response_text = self.call_openai(
                user_id=user_id,
                system_prompt=system_prompt,
                user_message=message,
                user_info=user_info
            )

            parsed = self._parse_response(response_text)

            action = parsed.get('action', 'help')
            data = parsed.get('data', {})

            # Handle context references (e.g., "it", "that task")
            if data.get('use_last_task') or not data.get('task_id'):
                last_task_id = self.get_context(user_id, 'last_task_id')
                if last_task_id and action in ['assign_task', 'set_priority', 'mark_done', 'update_task', 'add_followup', 'view_timeline']:
                    if not data.get('task_id'):
                        data['task_id'] = last_task_id

            # Store current action in context
            self.set_context(user_id, 'current_action', action)

            if action == 'clarify':
                return {"text": parsed.get('message', "Could you clarify?"),
                        "blocks": [{"type": "section", "text": {"type": "mrkdwn",
                                   "text": f":question: {parsed.get('message', 'Could you please clarify?')}"}}]}

            elif action == 'create_project':
                return await self._handle_create_project(data, user_info)

            elif action == 'list_projects':
                return await self._handle_list_projects(user_info)

            elif action == 'view_project':
                return await self._handle_view_project(data, user_info)

            elif action == 'project_overview':
                return await self._handle_project_overview(data, user_info)

            elif action == 'project_details':
                return await self._handle_project_details(data, user_info)

            elif action == 'search_project':
                return await self._handle_search_project(data, user_info)

            elif action == 'search_task':
                return await self._handle_search_task(data, user_info)

            elif action == 'create_task':
                result = await self._handle_create_task(data, user_info)
                # Store created task ID in context for follow-up commands
                if result.get('task_id'):
                    self.set_context(user_id, 'last_task_id', result['task_id'])
                return result

            elif action == 'list_tasks':
                return await self._handle_list_tasks(data, user_info)

            elif action == 'my_assigned_tasks':
                return await self._handle_my_assigned_tasks(user_info)

            elif action == 'update_task':
                return await self._handle_update_task(data, user_info)

            elif action == 'mark_done':
                return await self._handle_mark_done(data, user_info)

            elif action == 'assign_task':
                return await self._handle_assign_task(data, user_info)

            elif action == 'set_priority':
                return await self._handle_set_priority(data, user_info)

            elif action == 'add_followup':
                return await self._handle_add_followup(data, user_info)

            elif action == 'view_timeline':
                return await self._handle_view_timeline(data, user_info)

            else:
                return self._get_help_response()

        except Exception as e:
            logger.error(f"Error processing Product message: {e}")
            return self.build_error_response(str(e))

    def _parse_response(self, response: str) -> dict:
        """Parse JSON response from OpenAI."""
        try:
            json_match = re.search(r'\{.*\}', response, re.DOTALL)
            if json_match:
                return json.loads(json_match.group())
        except json.JSONDecodeError:
            pass

        # Fallback detection
        response_lower = response.lower()
        if 'list' in response_lower and 'project' in response_lower:
            return {'action': 'list_projects', 'data': {}}
        elif 'create' in response_lower and 'project' in response_lower:
            return {'action': 'create_project', 'data': {}}
        elif 'my tasks' in response_lower or 'list tasks' in response_lower:
            return {'action': 'list_tasks', 'data': {}}

        return {'action': 'help', 'data': {}}

    # ==================== PROJECT HANDLERS ====================

    async def _handle_create_project(self, data: dict, user_info: dict) -> dict:
        """Create a new project."""
        title = data.get('title') or data.get('name')
        if not title:
            return {"text": "Please provide a project name",
                    "blocks": [{"type": "section", "text": {"type": "mrkdwn",
                               "text": ":clipboard: Please provide a project name.\n\nExample: _Create project Website Redesign_"}}]}

        user = self.db.get_user_by_slack_id(user_info['slack_id'])
        if not user:
            return self.build_error_response("User not found.")

        project_id = self.db.create_project(
            name=title,
            description=data.get('description'),
            owner_id=user['id'],
            start_date=data.get('start_date', datetime.now().strftime('%Y-%m-%d')),
            end_date=data.get('end_date')
        )

        # Store in context
        self.set_context(user_info['slack_id'], 'last_project_id', project_id)

        return {
            "text": f"Project created: {title}",
            "blocks": [
                {"type": "header", "text": {"type": "plain_text", "text": "✅ Project Created!", "emoji": True}},
                {"type": "divider"},
                {"type": "section", "text": {"type": "mrkdwn",
                    "text": f"*📁 PROJECT-{project_id}*: {title}\n"
                           f"*Owner:* {user['name']}\n"
                           f"*Status:* Active"}},
                {"type": "context", "elements": [{"type": "mrkdwn",
                    "text": "Add tasks: _create task [title] in [project name]_"}]}
            ],
            "project_id": project_id
        }

    async def _handle_list_projects(self, user_info: dict) -> dict:
        """List user's projects."""
        user = self.db.get_user_by_slack_id(user_info['slack_id'])
        if not user:
            return self.build_error_response("User not found.")

        projects = self.db.get_user_projects(user['id'])

        if not projects:
            all_projects = self.db.get_all_projects()
            if all_projects:
                projects = all_projects
            else:
                return {"text": "No projects found",
                        "blocks": [{"type": "section", "text": {"type": "mrkdwn",
                                   "text": ":clipboard: No projects yet.\n\n_Create one: 'create project [name]'_"}}]}

        blocks = [
            {"type": "header", "text": {"type": "plain_text", "text": "📁 Projects", "emoji": True}},
            {"type": "divider"}
        ]

        for p in projects:
            progress = f"{p.get('done_count', 0)}/{p.get('task_count', 0)} tasks done"
            role = p.get('member_role', 'member')
            role_emoji = "👑" if role == 'owner' else "👤"

            blocks.append({
                "type": "section",
                "text": {"type": "mrkdwn",
                    "text": f"*PROJECT-{p['id']}*: {p['name']} {role_emoji}\n"
                           f"Owner: {p['owner_name']} | {progress}"}
            })

        blocks.append({"type": "context", "elements": [{"type": "mrkdwn",
            "text": "View details: _show project [name]_"}]})

        return {"text": f"{len(projects)} projects", "blocks": blocks}

    async def _handle_view_project(self, data: dict, user_info: dict) -> dict:
        """View project details and tasks."""
        project_name = data.get('project_name') or data.get('title')
        project_id = data.get('project_id')

        # Try to get from context if not specified
        if not project_id and not project_name:
            project_id = self.get_context(user_info['slack_id'], 'last_project_id')

        if project_id:
            project = self.db.get_project(project_id)
        elif project_name:
            project = self.db.get_project_by_name(project_name)
        else:
            return {"text": "Please specify a project",
                    "blocks": [{"type": "section", "text": {"type": "mrkdwn",
                               "text": ":question: Which project would you like to view?"}}]}

        if not project:
            return self.build_error_response("Project not found.")

        # Store in context
        self.set_context(user_info['slack_id'], 'last_project_id', project['id'])

        tasks = self.db.get_project_tasks(project['id'])
        members = self.db.get_project_members(project['id'])

        todo = len([t for t in tasks if t['status'] == 'todo'])
        in_progress = len([t for t in tasks if t['status'] == 'in_progress'])
        done = len([t for t in tasks if t['status'] == 'done'])

        blocks = [
            {"type": "header", "text": {"type": "plain_text", "text": f"📁 {project['name']}", "emoji": True}},
            {"type": "divider"},
            {"type": "section", "fields": [
                {"type": "mrkdwn", "text": f"*Owner:*\n{project['owner_name']}"},
                {"type": "mrkdwn", "text": f"*Status:*\n{project['status'].title()}"},
                {"type": "mrkdwn", "text": f"*Members:*\n{len(members)}"},
                {"type": "mrkdwn", "text": f"*Tasks:*\n📋 {todo} | ⏳ {in_progress} | ✅ {done}"}
            ]}
        ]

        if project.get('description'):
            blocks.append({"type": "section", "text": {"type": "mrkdwn",
                "text": f"*Description:*\n{project['description']}"}})

        if tasks:
            blocks.append({"type": "divider"})
            blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": "*Recent Tasks:*"}})

            for task in tasks[:5]:
                priority_emoji = {'high': '🔴', 'medium': '🟡', 'low': '🟢'}.get(task['priority'], '⚪')
                status_emoji = {'todo': '📋', 'in_progress': '⏳', 'done': '✅', 'blocked': '🚫'}.get(task['status'], '❓')

                blocks.append({"type": "section", "text": {"type": "mrkdwn",
                    "text": f"{priority_emoji} *TASK-{task['id']}*: {task['title']}\n"
                           f"{status_emoji} {task['status'].replace('_', ' ').title()} | 👤 {task['assignee_name']}"}})

        return {"text": f"Project: {project['name']}", "blocks": blocks}

    async def _handle_project_overview(self, data: dict, user_info: dict) -> dict:
        """Show project overview with team workload."""
        project_name = data.get('project_name') or data.get('title')
        project_id = data.get('project_id')

        if not project_id and not project_name:
            project_id = self.get_context(user_info['slack_id'], 'last_project_id')

        if project_id:
            project = self.db.get_project(project_id)
        elif project_name:
            project = self.db.get_project_by_name(project_name)
        else:
            return {"text": "Please specify a project",
                    "blocks": [{"type": "section", "text": {"type": "mrkdwn",
                               "text": ":question: Which project's overview would you like?"}}]}

        if not project:
            return self.build_error_response("Project not found.")

        self.set_context(user_info['slack_id'], 'last_project_id', project['id'])

        tasks = self.db.get_project_tasks(project['id'])

        total = len(tasks)
        todo = len([t for t in tasks if t['status'] == 'todo'])
        in_progress = len([t for t in tasks if t['status'] == 'in_progress'])
        done = len([t for t in tasks if t['status'] == 'done'])
        blocked = len([t for t in tasks if t['status'] == 'blocked'])

        # Group tasks by assignee
        assignee_tasks = {}
        for task in tasks:
            assignee = task['assignee_name']
            if assignee not in assignee_tasks:
                assignee_tasks[assignee] = {'total': 0, 'done': 0, 'in_progress': 0, 'tasks': []}
            assignee_tasks[assignee]['total'] += 1
            if task['status'] == 'done':
                assignee_tasks[assignee]['done'] += 1
            elif task['status'] == 'in_progress':
                assignee_tasks[assignee]['in_progress'] += 1
            assignee_tasks[assignee]['tasks'].append(task)

        progress_pct = int((done / total * 100)) if total > 0 else 0
        filled = int(progress_pct / 10)
        progress_bar = '█' * filled + '░' * (10 - filled)

        blocks = [
            {"type": "header", "text": {"type": "plain_text",
                "text": f"📊 Project Overview: {project['name']}", "emoji": True}},
            {"type": "divider"},
            {"type": "section", "text": {"type": "mrkdwn",
                "text": f"*Progress:* {progress_bar} {progress_pct}%\n"
                       f"*Status:* {project['status'].title()}"}},
            {"type": "section", "fields": [
                {"type": "mrkdwn", "text": f"*📋 To Do:* {todo}"},
                {"type": "mrkdwn", "text": f"*⏳ In Progress:* {in_progress}"},
                {"type": "mrkdwn", "text": f"*✅ Done:* {done}"},
                {"type": "mrkdwn", "text": f"*🚫 Blocked:* {blocked}"}
            ]},
            {"type": "divider"},
            {"type": "section", "text": {"type": "mrkdwn", "text": "*👥 Team Workload:*"}}
        ]

        for assignee, d in assignee_tasks.items():
            member_progress = int((d['done'] / d['total'] * 100)) if d['total'] > 0 else 0
            current_tasks = [t for t in d['tasks'] if t['status'] == 'in_progress']
            current_text = ""
            if current_tasks:
                current_text = f"\n_Working on:_ {current_tasks[0]['title']}"
                if len(current_tasks) > 1:
                    current_text += f" (+{len(current_tasks)-1} more)"

            blocks.append({
                "type": "section",
                "text": {"type": "mrkdwn",
                    "text": f"👤 *{assignee}*\n"
                           f"Tasks: {d['done']}/{d['total']} done ({member_progress}%){current_text}"}
            })

        high_priority = [t for t in tasks if t['priority'] == 'high' and t['status'] != 'done']
        if high_priority:
            blocks.append({"type": "divider"})
            blocks.append({"type": "section", "text": {"type": "mrkdwn",
                "text": f"*🔴 High Priority Tasks ({len(high_priority)}):*"}})
            for t in high_priority[:3]:
                blocks.append({"type": "section", "text": {"type": "mrkdwn",
                    "text": f"• TASK-{t['id']}: {t['title']} (👤 {t['assignee_name']})"}})

        return {"text": f"Overview: {project['name']}", "blocks": blocks}

    async def _handle_project_details(self, data: dict, user_info: dict) -> dict:
        """Show detailed project stats with percentage tracker and completion estimate."""
        project_name = data.get('project_name') or data.get('title')
        project_id = data.get('project_id')

        if not project_id and not project_name:
            project_id = self.get_context(user_info['slack_id'], 'last_project_id')

        # Handle disambiguation if project name is provided
        if project_name and not project_id:
            projects = self.db.search_projects_by_name(project_name)
            if not projects:
                return self.build_error_response(f"No project found matching '{project_name}'.")
            elif len(projects) > 1:
                return self._build_disambiguation_response('project', projects, user_info)
            project = projects[0]
        elif project_id:
            project = self.db.get_project(project_id)
        else:
            return {"text": "Please specify a project",
                    "blocks": [{"type": "section", "text": {"type": "mrkdwn",
                               "text": ":question: Which project's details would you like?"}}]}

        if not project:
            return self.build_error_response("Project not found.")

        self.set_context(user_info['slack_id'], 'last_project_id', project['id'])

        # Get detailed stats
        stats = self.db.get_project_stats(project['id'])
        completion_date = self.db.get_project_completion_estimate(project['id'])
        members = self.db.get_project_members(project['id'])

        total = stats.get('total_tasks', 0) or 0
        done = stats.get('done_count', 0) or 0
        in_progress = stats.get('in_progress_count', 0) or 0
        todo = stats.get('todo_count', 0) or 0
        blocked = stats.get('blocked_count', 0) or 0

        # Calculate percentage
        progress_pct = int((done / total * 100)) if total > 0 else 0

        # Build progress bar with color coding
        filled = int(progress_pct / 5)
        progress_bar = '🟩' * filled + '⬜' * (20 - filled)

        # Status indicator based on progress
        if progress_pct >= 80:
            status_icon = "🚀"
            status_text = "Almost there!"
        elif progress_pct >= 50:
            status_icon = "📈"
            status_text = "Good progress"
        elif progress_pct >= 25:
            status_icon = "🔄"
            status_text = "In progress"
        else:
            status_icon = "🏁"
            status_text = "Getting started"

        blocks = [
            {"type": "header", "text": {"type": "plain_text",
                "text": f"📊 {project['name']} - Project Details", "emoji": True}},
            {"type": "divider"},
            {"type": "section", "text": {"type": "mrkdwn",
                "text": f"*{status_icon} Progress:* {progress_pct}% Complete\n"
                       f"{progress_bar}\n\n"
                       f"*Status:* {status_text}"}},
            {"type": "divider"},
            {"type": "section", "text": {"type": "mrkdwn",
                "text": "*📋 Task Breakdown:*"}},
            {"type": "section", "fields": [
                {"type": "mrkdwn", "text": f"*Total Tasks:*\n{total}"},
                {"type": "mrkdwn", "text": f"*Completed:*\n✅ {done} ({int(done/total*100) if total > 0 else 0}%)"},
                {"type": "mrkdwn", "text": f"*In Progress:*\n⏳ {in_progress}"},
                {"type": "mrkdwn", "text": f"*To Do:*\n📋 {todo}"},
                {"type": "mrkdwn", "text": f"*Blocked:*\n🚫 {blocked}"},
                {"type": "mrkdwn", "text": f"*High Priority Pending:*\n🔴 {stats.get('high_priority_pending', 0) or 0}"}
            ]},
            {"type": "divider"}
        ]

        # Project timeline section
        timeline_text = f"*📅 Timeline:*\n"
        if project.get('start_date'):
            timeline_text += f"• Started: {project['start_date']}\n"
        if project.get('end_date'):
            timeline_text += f"• Target End: {project['end_date']}\n"
        if completion_date:
            timeline_text += f"• Estimated Completion: {completion_date}\n"
            # Calculate if on track
            if project.get('end_date'):
                from datetime import datetime
                target = datetime.strptime(project['end_date'], '%Y-%m-%d')
                estimated = datetime.strptime(completion_date, '%Y-%m-%d')
                if estimated <= target:
                    timeline_text += "• Status: ✅ *On Track*"
                else:
                    days_behind = (estimated - target).days
                    timeline_text += f"• Status: ⚠️ *{days_behind} days behind schedule*"
        else:
            timeline_text += "• No pending tasks with due dates"

        blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": timeline_text}})

        # Hours tracking if available
        if stats.get('total_estimated_hours') or stats.get('total_actual_hours'):
            hours_text = "*⏱️ Hours:*\n"
            if stats.get('total_estimated_hours'):
                hours_text += f"• Estimated: {stats['total_estimated_hours']}h\n"
            if stats.get('total_actual_hours'):
                hours_text += f"• Actual: {stats['total_actual_hours']}h"
            blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": hours_text}})

        # Team section
        blocks.append({"type": "divider"})
        team_text = f"*👥 Team ({len(members)} members):*\n"
        for m in members[:5]:
            role_emoji = "👑" if m.get('role') == 'owner' else "👤"
            team_text += f"{role_emoji} {m['name']}"
            if m.get('role') == 'owner':
                team_text += " (Owner)"
            team_text += "\n"
        if len(members) > 5:
            team_text += f"_+{len(members) - 5} more..._"

        blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": team_text}})

        blocks.append({"type": "context", "elements": [{"type": "mrkdwn",
            "text": "💡 Try: _project overview for [name]_ for team workload view"}]})

        return {"text": f"Project details: {project['name']}", "blocks": blocks}

    async def _handle_search_project(self, data: dict, user_info: dict) -> dict:
        """Search projects by name with disambiguation."""
        project_name = data.get('project_name') or data.get('title')

        if not project_name:
            return {"text": "Please specify a project name",
                    "blocks": [{"type": "section", "text": {"type": "mrkdwn",
                               "text": ":question: Which project are you looking for?"}}]}

        projects = self.db.search_projects_by_name(project_name)

        if not projects:
            return self.build_error_response(f"No projects found matching '{project_name}'.")

        if len(projects) == 1:
            self.set_context(user_info['slack_id'], 'last_project_id', projects[0]['id'])
            return await self._handle_view_project({'project_id': projects[0]['id']}, user_info)

        return self._build_disambiguation_response('project', projects, user_info)

    async def _handle_search_task(self, data: dict, user_info: dict) -> dict:
        """Search tasks by name with disambiguation, optionally within a project."""
        task_name = data.get('task_name') or data.get('title')
        project_name = data.get('search_in_project') or data.get('project_name')
        user_id = user_info['slack_id']

        # If searching in a project, first resolve the project
        project_id = None
        if project_name:
            projects = self.db.search_projects_by_name(project_name)
            if not projects:
                return self.build_error_response(f"No project found matching '{project_name}'.")
            elif len(projects) > 1:
                # Store pending task search context
                self.set_context(user_id, 'pending_task_search', task_name)
                return self._build_disambiguation_response('project', projects, user_info,
                    "Multiple projects found. Which project do you mean?")
            project_id = projects[0]['id']
            self.set_context(user_id, 'last_project_id', project_id)

        # If no task name but project found, list tasks in project
        if not task_name and project_id:
            return await self._handle_list_tasks({'project_id': project_id}, user_info)

        if not task_name:
            return {"text": "Please specify a task name",
                    "blocks": [{"type": "section", "text": {"type": "mrkdwn",
                               "text": ":question: Which task are you looking for?"}}]}

        # Search for tasks
        tasks = self.db.search_tasks_by_title(task_name, project_id)

        if not tasks:
            search_in = f" in '{project_name}'" if project_name else ""
            return self.build_error_response(f"No tasks found matching '{task_name}'{search_in}.")

        if len(tasks) == 1:
            self.set_context(user_id, 'last_task_id', tasks[0]['id'])
            # If user was asking for timeline, show timeline
            return await self._handle_view_timeline({'task_id': tasks[0]['id']}, user_info)

        return self._build_task_disambiguation_response(tasks, user_info)

    def _build_disambiguation_response(self, entity_type: str, items: list, user_info: dict, message: str = None) -> dict:
        """Build a disambiguation response when multiple items match."""
        if not message:
            message = f"Found {len(items)} {entity_type}s matching your search. Which one do you mean?"

        blocks = [
            {"type": "section", "text": {"type": "mrkdwn", "text": f":thinking_face: {message}"}},
            {"type": "divider"}
        ]

        if entity_type == 'project':
            for i, p in enumerate(items[:5], 1):
                done = p.get('done_count', 0) or 0
                total = p.get('task_count', 0) or 0
                progress = f"{int(done/total*100)}%" if total > 0 else "No tasks"
                blocks.append({
                    "type": "section",
                    "text": {"type": "mrkdwn",
                        "text": f"*{i}. PROJECT-{p['id']}*: {p['name']}\n"
                               f"Owner: {p['owner_name']} | Progress: {progress}"}
                })

        blocks.append({"type": "context", "elements": [{"type": "mrkdwn",
            "text": f"💡 Reply with the number (e.g., '1') or the exact {entity_type} ID (e.g., '{entity_type.upper()}-{items[0]['id']}')"}]})

        # Store disambiguation state
        self.set_context(user_info['slack_id'], 'disambiguation_type', entity_type)
        self.set_context(user_info['slack_id'], 'disambiguation_items',
                        [{'id': i['id'], 'name': i.get('name', i.get('title', ''))} for i in items[:5]])

        return {"text": message, "blocks": blocks}

    def _build_task_disambiguation_response(self, tasks: list, user_info: dict) -> dict:
        """Build disambiguation response for tasks."""
        blocks = [
            {"type": "section", "text": {"type": "mrkdwn",
                "text": f":thinking_face: Found {len(tasks)} tasks matching your search. Which one do you mean?"}},
            {"type": "divider"}
        ]

        priority_emoji = {'high': '🔴', 'medium': '🟡', 'low': '🟢'}
        status_emoji = {'todo': '📋', 'in_progress': '⏳', 'done': '✅', 'blocked': '🚫'}

        for i, t in enumerate(tasks[:5], 1):
            project_text = f" | 📁 {t['project_name']}" if t.get('project_name') else ""
            blocks.append({
                "type": "section",
                "text": {"type": "mrkdwn",
                    "text": f"*{i}. TASK-{t['id']}*: {t['title']}\n"
                           f"{priority_emoji.get(t['priority'], '⚪')} {t['priority'].title()} | "
                           f"{status_emoji.get(t['status'], '❓')} {t['status'].replace('_', ' ').title()} | "
                           f"👤 {t['assignee_name']}{project_text}"}
            })

        blocks.append({"type": "context", "elements": [{"type": "mrkdwn",
            "text": "💡 Reply with the number (e.g., '1') or task ID (e.g., 'TASK-5')"}]})

        # Store disambiguation state
        self.set_context(user_info['slack_id'], 'disambiguation_type', 'task')
        self.set_context(user_info['slack_id'], 'disambiguation_items',
                        [{'id': t['id'], 'title': t['title']} for t in tasks[:5]])

        return {"text": f"Found {len(tasks)} tasks", "blocks": blocks}

    # ==================== TASK HANDLERS ====================

    async def _handle_create_task(self, data: dict, user_info: dict) -> dict:
        """Create a new task."""
        title = data.get('title')
        if not title:
            return {"text": "Please provide a task title",
                    "blocks": [{"type": "section", "text": {"type": "mrkdwn",
                               "text": ":memo: Please provide a task title.\n\nExample: _Create task: Review API docs_"}}]}

        user = self.db.get_user_by_slack_id(user_info['slack_id'])
        if not user:
            return self.build_error_response("User not found.")

        # Find project if specified
        project_id = data.get('project_id')
        project_name = data.get('project_name') or data.get('project')
        if not project_id and project_name:
            project = self.db.get_project_by_name(project_name)
            if project:
                project_id = project['id']

        # Find assignee
        assigned_to = user['id']
        assignee_name = data.get('assignee_name') or data.get('assignee')
        if assignee_name:
            assignees = self.db.search_user_by_name(assignee_name)
            if assignees:
                assigned_to = assignees[0]['id']

        task_id = self.db.create_task(
            title=title,
            description=data.get('description'),
            created_by=user['id'],
            assigned_to=assigned_to,
            project_id=project_id,
            priority=data.get('priority', 'medium'),
            due_date=data.get('due_date'),
            start_date=data.get('start_date'),
            followup_frequency=data.get('followup_frequency', 'none')
        )

        task = self.db.get_task(task_id)
        priority_emoji = {'high': '🔴', 'medium': '🟡', 'low': '🟢'}.get(task['priority'], '⚪')

        blocks = [
            {"type": "header", "text": {"type": "plain_text", "text": "✅ Task Created!", "emoji": True}},
            {"type": "divider"},
            {"type": "section", "text": {"type": "mrkdwn",
                "text": f"*📝 TASK-{task_id}*: {title}"}},
            {"type": "section", "fields": [
                {"type": "mrkdwn", "text": f"*Priority:*\n{priority_emoji} {task['priority'].title()}"},
                {"type": "mrkdwn", "text": f"*Assigned to:*\n👤 {task['assignee_name']}"},
                {"type": "mrkdwn", "text": f"*Created by:*\n{task['creator_name']}"},
                {"type": "mrkdwn", "text": f"*Status:*\n📋 To Do"}
            ]}
        ]

        if project_id:
            project = self.db.get_project(project_id)
            blocks.append({"type": "section", "text": {"type": "mrkdwn",
                "text": f"*Project:*\n📁 {project['name']}"}})

        if task.get('due_date'):
            blocks.append({"type": "section", "text": {"type": "mrkdwn",
                "text": f"*Due Date:*\n📅 {task['due_date']}"}})

        blocks.append({"type": "context", "elements": [{"type": "mrkdwn",
            "text": "You can say 'assign it to X' or 'set high priority' to update this task"}]})

        return {"text": f"Task created: TASK-{task_id}", "blocks": blocks, "task_id": task_id}

    async def _handle_list_tasks(self, data: dict, user_info: dict) -> dict:
        """List user's tasks or tasks in a project."""
        user = self.db.get_user_by_slack_id(user_info['slack_id'])
        if not user:
            return self.build_error_response("User not found.")

        # Check if filtering by project
        project_name = data.get('project_name')
        project_id = data.get('project_id')

        if project_name and not project_id:
            projects = self.db.search_projects_by_name(project_name)
            if not projects:
                return self.build_error_response(f"No project found matching '{project_name}'.")
            elif len(projects) > 1:
                return self._build_disambiguation_response('project', projects, user_info)
            project_id = projects[0]['id']

        if project_id:
            # List tasks in project
            tasks = self.db.get_project_tasks(project_id)
            project = self.db.get_project(project_id)
            self.set_context(user_info['slack_id'], 'last_project_id', project_id)

            if not tasks:
                return {"text": f"No tasks in {project['name']}",
                        "blocks": [{"type": "section", "text": {"type": "mrkdwn",
                                   "text": f":clipboard: No tasks in *{project['name']}* yet.\n\n_Create one: 'create task [title] in {project['name']}'_"}}]}

            return self._format_project_tasks(tasks, project)

        # Regular user tasks listing
        filters = data.get('filter', {})
        tasks = self.db.get_user_tasks(user['id'],
                                       status=filters.get('status'),
                                       priority=filters.get('priority'))

        if not tasks:
            return {"text": "No tasks found",
                    "blocks": [{"type": "section", "text": {"type": "mrkdwn",
                               "text": ":clipboard: You don't have any tasks.\n\n_Create one: 'create task [title]'_"}}]}

        active_tasks = [t for t in tasks if t['status'] != 'done']
        done_tasks = [t for t in tasks if t['status'] == 'done']

        blocks = [
            {"type": "header", "text": {"type": "plain_text",
                "text": f"📋 Your Tasks ({len(active_tasks)} active)", "emoji": True}},
            {"type": "divider"}
        ]

        priority_emoji = {'high': '🔴', 'medium': '🟡', 'low': '🟢'}
        status_emoji = {'todo': '📋', 'in_progress': '⏳', 'done': '✅', 'blocked': '🚫'}

        for prio in ['high', 'medium', 'low']:
            prio_tasks = [t for t in active_tasks if t['priority'] == prio]
            if prio_tasks:
                blocks.append({"type": "section", "text": {"type": "mrkdwn",
                    "text": f"*{priority_emoji.get(prio, '⚪')} {prio.upper()} Priority*"}})

                for task in prio_tasks:
                    # Store last task ID for context
                    self.set_context(user_info['slack_id'], 'last_task_id', task['id'])

                    due_text = ""
                    if task.get('due_date'):
                        due_date = datetime.strptime(task['due_date'], '%Y-%m-%d')
                        days_left = (due_date - datetime.now()).days
                        if days_left < 0:
                            due_text = " ⚠️ _OVERDUE_"
                        elif days_left == 0:
                            due_text = " ⏰ _Due today_"
                        elif days_left == 1:
                            due_text = " 📅 _Due tomorrow_"
                        else:
                            due_text = f" 📅 _{task['due_date']}_"

                    blocks.append({"type": "section", "text": {"type": "mrkdwn",
                        "text": f"*TASK-{task['id']}*: {task['title']}\n"
                               f"{status_emoji.get(task['status'], '❓')} {task['status'].replace('_', ' ').title()}{due_text}"}})

        if done_tasks:
            blocks.append({"type": "context", "elements": [{"type": "mrkdwn",
                "text": f"✅ {len(done_tasks)} completed task(s)"}]})

        return {"text": f"{len(active_tasks)} active tasks", "blocks": blocks}

    def _format_project_tasks(self, tasks: list, project: dict) -> dict:
        """Format tasks list for a project with better UI."""
        priority_emoji = {'high': '🔴', 'medium': '🟡', 'low': '🟢'}
        status_emoji = {'todo': '📋', 'in_progress': '⏳', 'done': '✅', 'blocked': '🚫'}

        active_tasks = [t for t in tasks if t['status'] != 'done']
        done_tasks = [t for t in tasks if t['status'] == 'done']

        # Calculate progress
        total = len(tasks)
        done_count = len(done_tasks)
        progress_pct = int((done_count / total * 100)) if total > 0 else 0

        blocks = [
            {"type": "header", "text": {"type": "plain_text",
                "text": f"📁 Tasks in {project['name']}", "emoji": True}},
            {"type": "section", "text": {"type": "mrkdwn",
                "text": f"*Progress:* {progress_pct}% ({done_count}/{total} done)"}},
            {"type": "divider"}
        ]

        # Group by status for better visualization
        for status in ['in_progress', 'todo', 'blocked']:
            status_tasks = [t for t in tasks if t['status'] == status]
            if status_tasks:
                status_title = status.replace('_', ' ').title()
                blocks.append({"type": "section", "text": {"type": "mrkdwn",
                    "text": f"*{status_emoji.get(status, '❓')} {status_title} ({len(status_tasks)}):*"}})

                for task in status_tasks:
                    due_text = f" | 📅 {task['due_date']}" if task.get('due_date') else ""
                    blocks.append({"type": "section", "text": {"type": "mrkdwn",
                        "text": f"  {priority_emoji.get(task['priority'], '⚪')} *TASK-{task['id']}*: {task['title']}\n"
                               f"      👤 {task['assignee_name']}{due_text}"}})

        if done_tasks:
            blocks.append({"type": "context", "elements": [{"type": "mrkdwn",
                "text": f"✅ {len(done_tasks)} completed task(s) - _say 'show completed tasks in {project['name']}' to view_"}]})

        blocks.append({"type": "context", "elements": [{"type": "mrkdwn",
            "text": f"💡 Say 'project details for {project['name']}' for full statistics"}]})

        return {"text": f"{len(active_tasks)} active tasks in {project['name']}", "blocks": blocks}

    async def _handle_my_assigned_tasks(self, user_info: dict) -> dict:
        """Show tasks the user assigned to others."""
        user = self.db.get_user_by_slack_id(user_info['slack_id'])
        if not user:
            return self.build_error_response("User not found.")

        tasks = self.db.get_tasks_created_by(user['id'])

        if not tasks:
            return {"text": "No assigned tasks",
                    "blocks": [{"type": "section", "text": {"type": "mrkdwn",
                               "text": ":clipboard: You haven't assigned any tasks to others yet."}}]}

        blocks = [
            {"type": "header", "text": {"type": "plain_text",
                "text": f"📤 Tasks You Assigned ({len(tasks)})", "emoji": True}},
            {"type": "divider"}
        ]

        status_emoji = {'todo': '📋', 'in_progress': '⏳', 'done': '✅', 'blocked': '🚫'}

        for task in tasks:
            blocks.append({"type": "section", "text": {"type": "mrkdwn",
                "text": f"*TASK-{task['id']}*: {task['title']}\n"
                       f"👤 Assigned to: {task['assignee_name']}\n"
                       f"{status_emoji.get(task['status'], '❓')} {task['status'].replace('_', ' ').title()}"
                       + (f" | 📅 Due: {task['due_date']}" if task.get('due_date') else "")}})

        return {"text": f"{len(tasks)} tasks assigned", "blocks": blocks}

    async def _handle_update_task(self, data: dict, user_info: dict) -> dict:
        """Update task status or details."""
        task_id = data.get('task_id')
        user_id = user_info['slack_id']

        if not task_id:
            task_id = self.get_context(user_id, 'last_task_id')

        if not task_id:
            return {"text": "Please specify task ID",
                    "blocks": [{"type": "section", "text": {"type": "mrkdwn",
                               "text": ":question: Which task would you like to update?"}}]}

        task = self.db.get_task(task_id)
        if not task:
            return self.build_error_response(f"Task TASK-{task_id} not found.")

        user = self.db.get_user_by_slack_id(user_id)
        new_status = data.get('status')

        if new_status:
            self.db.update_task_status(task_id, new_status, user['id'])

        self.set_context(user_id, 'last_task_id', task_id)
        status_emoji = {'todo': '📋', 'in_progress': '⏳', 'done': '✅', 'blocked': '🚫'}

        return {
            "text": f"Task TASK-{task_id} updated",
            "blocks": [{"type": "section", "text": {"type": "mrkdwn",
                "text": f"✏️ *Task Updated*\n\n*TASK-{task_id}*: {task['title']}\n"
                       f"Status: {status_emoji.get(new_status or task['status'], '❓')} "
                       f"{(new_status or task['status']).replace('_', ' ').title()}"}}]
        }

    async def _handle_mark_done(self, data: dict, user_info: dict) -> dict:
        """Mark task as done."""
        task_id = data.get('task_id')
        user_id = user_info['slack_id']

        if not task_id:
            task_id = self.get_context(user_id, 'last_task_id')

        if not task_id:
            return {"text": "Please specify task ID",
                    "blocks": [{"type": "section", "text": {"type": "mrkdwn",
                               "text": ":question: Which task would you like to mark as done?"}}]}

        task = self.db.get_task(task_id)
        if not task:
            return self.build_error_response(f"Task TASK-{task_id} not found.")

        user = self.db.get_user_by_slack_id(user_id)
        self.db.update_task_status(task_id, 'done', user['id'])

        return {
            "text": f"Task TASK-{task_id} completed!",
            "blocks": [
                {"type": "section", "text": {"type": "mrkdwn",
                    "text": f"🎉 *Task Completed!*\n\n*TASK-{task_id}*: {task['title']}\nStatus: ✅ Done"}},
                {"type": "context", "elements": [{"type": "mrkdwn",
                    "text": "Great job! Type 'my tasks' to see remaining tasks."}]}
            ]
        }

    async def _handle_assign_task(self, data: dict, user_info: dict) -> dict:
        """Assign or reassign task to someone."""
        task_id = data.get('task_id')
        user_id = user_info['slack_id']
        assignee_name = data.get('assignee_name') or data.get('assignee')

        if not task_id:
            task_id = self.get_context(user_id, 'last_task_id')

        if not task_id:
            return {"text": "Please specify task ID",
                    "blocks": [{"type": "section", "text": {"type": "mrkdwn",
                               "text": ":question: Which task would you like to assign?"}}]}

        if not assignee_name:
            return {"text": "Please specify assignee",
                    "blocks": [{"type": "section", "text": {"type": "mrkdwn",
                               "text": ":question: Who should this task be assigned to?"}}]}

        task = self.db.get_task(task_id)
        if not task:
            return self.build_error_response(f"Task TASK-{task_id} not found.")

        assignees = self.db.search_user_by_name(assignee_name)
        if not assignees:
            return self.build_error_response(f"User '{assignee_name}' not found.")

        new_assignee = assignees[0]
        user = self.db.get_user_by_slack_id(user_id)

        self.db.assign_task(task_id, new_assignee['id'], user['id'])
        self.set_context(user_id, 'last_task_id', task_id)

        return {
            "text": f"Task assigned to {new_assignee['name']}",
            "blocks": [{"type": "section", "text": {"type": "mrkdwn",
                "text": f"✅ *Task Reassigned*\n\n*TASK-{task_id}*: {task['title']}\n"
                       f"Now assigned to: 👤 {new_assignee['name']}"}}]
        }

    async def _handle_set_priority(self, data: dict, user_info: dict) -> dict:
        """Set task priority."""
        task_id = data.get('task_id')
        user_id = user_info['slack_id']
        priority = data.get('priority')

        if not task_id:
            task_id = self.get_context(user_id, 'last_task_id')

        if not task_id:
            return {"text": "Please specify task ID",
                    "blocks": [{"type": "section", "text": {"type": "mrkdwn",
                               "text": ":question: Which task would you like to set priority for?"}}]}

        if not priority or priority not in ['low', 'medium', 'high']:
            return {"text": "Please specify priority",
                    "blocks": [{"type": "section", "text": {"type": "mrkdwn",
                               "text": ":question: What priority? (low, medium, high)"}}]}

        task = self.db.get_task(task_id)
        if not task:
            return self.build_error_response(f"Task TASK-{task_id} not found.")

        user = self.db.get_user_by_slack_id(user_id)
        self.db.update_task(task_id, user['id'], priority=priority)
        self.set_context(user_id, 'last_task_id', task_id)

        priority_emoji = {'high': '🔴', 'medium': '🟡', 'low': '🟢'}

        return {
            "text": f"Priority updated for TASK-{task_id}",
            "blocks": [{"type": "section", "text": {"type": "mrkdwn",
                "text": f"✅ *Priority Updated*\n\n*TASK-{task_id}*: {task['title']}\n"
                       f"Priority: {priority_emoji.get(priority, '⚪')} {priority.title()}"}}]
        }

    async def _handle_add_followup(self, data: dict, user_info: dict) -> dict:
        """Add followup to a task."""
        task_id = data.get('task_id')
        user_id = user_info['slack_id']

        if not task_id:
            task_id = self.get_context(user_id, 'last_task_id')

        if not task_id:
            return {"text": "Please specify task ID",
                    "blocks": [{"type": "section", "text": {"type": "mrkdwn",
                               "text": ":question: Which task would you like to add a followup to?"}}]}

        task = self.db.get_task(task_id)
        if not task:
            return self.build_error_response(f"Task TASK-{task_id} not found.")

        user = self.db.get_user_by_slack_id(user_id)
        freq = data.get('followup_frequency', 'daily')
        followup_date = data.get('followup_date')

        if not followup_date:
            if freq == 'daily':
                followup_date = (datetime.now() + timedelta(days=1)).strftime('%Y-%m-%d')
            else:
                followup_date = (datetime.now() + timedelta(days=7)).strftime('%Y-%m-%d')

        self.db.update_task(task_id, user['id'],
                           followup_frequency=freq,
                           next_followup_date=followup_date)

        self.set_context(user_id, 'last_task_id', task_id)

        return {
            "text": f"Followup set for TASK-{task_id}",
            "blocks": [{"type": "section", "text": {"type": "mrkdwn",
                "text": f"🔔 *Followup Scheduled*\n\n*TASK-{task_id}*: {task['title']}\n"
                       f"Frequency: {freq.title()}\n"
                       f"Next followup: {followup_date}"}}]
        }

    async def _handle_view_timeline(self, data: dict, user_info: dict) -> dict:
        """View task timeline/history."""
        task_id = data.get('task_id')
        user_id = user_info['slack_id']

        if not task_id:
            task_id = self.get_context(user_id, 'last_task_id')

        if not task_id:
            return {"text": "Please specify task ID",
                    "blocks": [{"type": "section", "text": {"type": "mrkdwn",
                               "text": ":question: Which task's timeline would you like to view?"}}]}

        task = self.db.get_task(task_id)
        if not task:
            return self.build_error_response(f"Task TASK-{task_id} not found.")

        self.set_context(user_id, 'last_task_id', task_id)
        timeline = self.db.get_task_timeline(task_id)

        blocks = [
            {"type": "header", "text": {"type": "plain_text",
                "text": f"📜 Timeline: TASK-{task_id}", "emoji": True}},
            {"type": "section", "text": {"type": "mrkdwn", "text": f"*{task['title']}*"}},
            {"type": "divider"}
        ]

        action_emoji = {
            'created': '🆕',
            'assigned': '👤',
            'status_changed': '🔄',
            'comment': '💬',
            'followup': '🔔'
        }

        for entry in timeline[:10]:
            emoji = action_emoji.get(entry['action'], '📌')
            timestamp = entry['created_at'][:16]

            text = f"{emoji} *{entry['action'].replace('_', ' ').title()}* by {entry['user_name']}"
            if entry.get('old_value') and entry.get('new_value'):
                text += f"\n_{entry['old_value']}_ → _{entry['new_value']}_"
            elif entry.get('comment'):
                text += f"\n_{entry['comment']}_"

            blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": text}})
            blocks.append({"type": "context", "elements": [{"type": "mrkdwn", "text": timestamp}]})

        return {"text": f"Timeline for TASK-{task_id}", "blocks": blocks}

    def _get_help_response(self) -> dict:
        """Return help message."""
        return {
            "text": "Super Agent - Project Powers",
            "blocks": [
                {"type": "header", "text": {"type": "plain_text", "text": "⚡ Super Agent - Project & Task Powers!", "emoji": True}},
                {"type": "divider"},
                {"type": "section", "text": {"type": "mrkdwn",
                    "text": "*🦸 Let me unleash my project superpowers!*"}},
                {"type": "section", "text": {"type": "mrkdwn",
                    "text": "*📁 Project Vision Powers:*\n"
                           "• _Create project [name]_ - Forge a new mission\n"
                           "• _List projects_ - Survey your empire\n"
                           "• _/dashboard [name]_ - Jira-like command center\n"
                           "• _/onboard-project [name]_ - Full project setup with phases\n\n"
                           "*✅ Task Strength Powers:*\n"
                           "• _Create task [title]_ - Summon a new quest\n"
                           "• _My tasks_ - View your missions\n"
                           "• _Mark it done_ - Crush tasks with one command!\n\n"
                           "*🔍 Super Intelligence:*\n"
                           "• _Timeline for login bug task_ - I'll find it!\n"
                           "• My super-senses detect context - say 'assign it to Rahul' after creating a task\n"
                           "• Multiple matches? I'll ask you to choose!\n\n"
                           "*🔔 Alert Powers:*\n"
                           "• _Set daily followup_ - Never miss a deadline\n"
                           "• _Show timeline_ - See the full history"
                }}
            ]
        }
