"""LangChain Tools for Super Agent - Database and action tools."""

import json
import logging
from datetime import datetime, timedelta
from typing import Optional, List
from langchain_core.tools import tool

logger = logging.getLogger(__name__)

# Global database reference (set by graph initialization)
_db = None
# Global Slack client reference (set by gateway initialization)
_slack_client = None


def set_database(db):
    """Set the database instance for tools to use."""
    global _db
    _db = db


def get_db():
    """Get the database instance."""
    if _db is None:
        raise RuntimeError("Database not initialized. Call set_database() first.")
    return _db


def set_slack_client(client):
    """Set the Slack client for tools to use."""
    global _slack_client
    _slack_client = client


def get_slack_client():
    """Get the Slack client instance."""
    return _slack_client


# ==================== USER TOOLS ====================

@tool
def get_user_info(slack_id: str) -> dict:
    """Get user information by Slack ID.

    Args:
        slack_id: The user's Slack ID

    Returns:
        User information dict or error
    """
    db = get_db()
    user = db.get_user_by_slack_id(slack_id)
    if user:
        return {"success": True, "user": user}
    return {"success": False, "error": "User not found"}


@tool
def search_user(name: str) -> dict:
    """Search for a user by name (partial match).

    Args:
        name: Name to search for

    Returns:
        List of matching users
    """
    db = get_db()
    users = db.search_user_by_name(name)
    return {"success": True, "users": users, "count": len(users)}


@tool
def set_user_birthday(slack_id: str, birthday: str) -> dict:
    """Set a user's birthday.

    Args:
        slack_id: User's Slack ID
        birthday: Birthday in YYYY-MM-DD format

    Returns:
        Success status
    """
    db = get_db()
    user = db.get_user_by_slack_id(slack_id)
    if not user:
        return {"success": False, "error": "User not found"}

    db.update_user_birthday(user['id'], birthday)
    return {"success": True, "message": f"Birthday set to {birthday}"}


# ==================== MESSAGING TOOLS ====================

@tool
def send_user_message(target: str, message: str, is_channel: bool = False,
                      blocks: list = None) -> dict:
    """Send a message to a specific user or channel from SuperBot.

    Use this tool when you need to proactively send a message to someone,
    notify a user about something, or post to a channel.

    Args:
        target: Slack ID of the user (e.g., "U12345") OR channel ID (e.g., "C12345" or "#general")
        message: The message text to send
        is_channel: Set to True if target is a channel, False for user DM
        blocks: Optional Slack blocks for rich formatting

    Returns:
        Success status with message timestamp
    """
    client = get_slack_client()
    if not client:
        return {"success": False, "error": "Slack client not available"}

    try:
        # For channels, we can use the channel ID directly
        # For users, we need to open a DM first
        if is_channel:
            channel_id = target
        else:
            # Open a DM with the user
            dm_response = client.conversations_open(users=[target])
            if not dm_response.get("ok"):
                return {"success": False, "error": f"Could not open DM with user: {dm_response.get('error')}"}
            channel_id = dm_response["channel"]["id"]

        # Send the message
        if blocks:
            response = client.chat_postMessage(
                channel=channel_id,
                text=message,
                blocks=blocks
            )
        else:
            response = client.chat_postMessage(
                channel=channel_id,
                text=message
            )

        if response.get("ok"):
            return {
                "success": True,
                "message": f"Message sent successfully",
                "channel": channel_id,
                "ts": response.get("ts")
            }
        else:
            return {"success": False, "error": response.get("error", "Unknown error")}

    except Exception as e:
        logger.error(f"Error sending message: {e}")
        return {"success": False, "error": str(e)}


@tool
def send_notification(target_slack_id: str, title: str, body: str,
                      notification_type: str = "info") -> dict:
    """Send a formatted notification to a user.

    Args:
        target_slack_id: Slack ID of the user to notify
        title: Notification title
        body: Notification body/details
        notification_type: Type of notification - "info", "warning", "success", "error"

    Returns:
        Success status
    """
    client = get_slack_client()
    if not client:
        return {"success": False, "error": "Slack client not available"}

    # Choose emoji based on type
    type_icons = {
        "info": "ℹ️",
        "warning": "⚠️",
        "success": "✅",
        "error": "❌",
        "reminder": "⏰",
        "task": "📋",
        "birthday": "🎂",
    }
    icon = type_icons.get(notification_type, "📢")

    blocks = [
        {
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": f"{icon} *{title}*\n\n{body}"
            }
        },
        {
            "type": "context",
            "elements": [
                {
                    "type": "mrkdwn",
                    "text": f"_Sent by Super Agent • {datetime.now().strftime('%I:%M %p')}_"
                }
            ]
        }
    ]

    try:
        # Open DM with user
        dm_response = client.conversations_open(users=[target_slack_id])
        if not dm_response.get("ok"):
            return {"success": False, "error": f"Could not open DM: {dm_response.get('error')}"}

        channel_id = dm_response["channel"]["id"]

        response = client.chat_postMessage(
            channel=channel_id,
            text=f"{icon} {title}: {body}",
            blocks=blocks
        )

        if response.get("ok"):
            return {"success": True, "message": "Notification sent"}
        else:
            return {"success": False, "error": response.get("error")}

    except Exception as e:
        logger.error(f"Error sending notification: {e}")
        return {"success": False, "error": str(e)}


# ==================== PROJECT TOOLS ====================

@tool
def create_project(name: str, owner_slack_id: str, description: str = None,
                  template: str = "software") -> dict:
    """Create a new project with phases.

    Args:
        name: Project name
        owner_slack_id: Slack ID of the project owner
        description: Optional project description
        template: Phase template (software, marketing, design)

    Returns:
        Created project info
    """
    db = get_db()
    user = db.get_user_by_slack_id(owner_slack_id)
    if not user:
        return {"success": False, "error": "User not found"}

    result = db.create_project_with_phases(
        name=name,
        owner_id=user['id'],
        template=template,
        description=description,
        start_date=datetime.now().strftime('%Y-%m-%d')
    )

    return {
        "success": True,
        "project_id": result['project_id'],
        "name": name,
        "phases": result['phases'],
        "end_date": result['end_date']
    }


@tool
def list_projects(status: str = "active") -> dict:
    """List all projects with optional status filter.

    Args:
        status: Project status filter (active, completed, on_hold)

    Returns:
        List of projects
    """
    db = get_db()
    projects = db.get_all_projects(status)
    return {"success": True, "projects": projects, "count": len(projects)}


@tool
def get_project(project_id: int = None, project_name: str = None) -> dict:
    """Get project details by ID or name with fuzzy matching.

    Args:
        project_id: Project ID (optional)
        project_name: Project name to search (optional)

    Returns:
        Project details, disambiguation list, or fuzzy match suggestions
    """
    db = get_db()

    if project_id:
        project = db.get_project(project_id)
        if project:
            return {"success": True, "project": project}
        return {"success": False, "error": f"Project ID {project_id} not found"}

    if project_name:
        projects = db.search_projects_by_name(project_name, include_fuzzy=True)
        if not projects:
            return {"success": False, "error": f"No project matching '{project_name}'"}

        # Check if we have fuzzy matches (no exact match found)
        if projects[0].get('is_fuzzy_match'):
            # High confidence single match - suggest it
            if len(projects) == 1 and projects[0]['match_confidence'] >= 0.5:
                return {
                    "success": True,
                    "project": projects[0],
                    "fuzzy_match": True,
                    "message": f"No exact match for '{project_name}'. Did you mean '{projects[0]['name']}'? (confidence: {int(projects[0]['match_confidence']*100)}%)"
                }
            # Multiple fuzzy matches - ask user to choose
            return {
                "success": True,
                "needs_disambiguation": True,
                "fuzzy_match": True,
                "matches": projects,
                "message": f"No exact match for '{project_name}'. Did you mean one of these?\n" +
                          "\n".join([f"• {p['name']} ({int(p['match_confidence']*100)}% match)" for p in projects])
            }

        # Exact/partial matches
        if len(projects) == 1:
            return {"success": True, "project": projects[0]}
        return {
            "success": True,
            "needs_disambiguation": True,
            "matches": projects,
            "message": f"Found {len(projects)} projects matching '{project_name}'"
        }

    return {"success": False, "error": "Provide project_id or project_name"}


@tool
def get_project_stats(project_id: int) -> dict:
    """Get detailed project statistics.

    Args:
        project_id: Project ID

    Returns:
        Project stats including task counts, progress, phases
    """
    db = get_db()
    project = db.get_project(project_id)
    if not project:
        return {"success": False, "error": "Project not found"}

    stats = db.get_project_stats(project_id)
    phases = db.get_project_phases(project_id)
    completion = db.get_project_completion_estimate(project_id)

    return {
        "success": True,
        "project": project,
        "stats": stats,
        "phases": phases,
        "estimated_completion": completion
    }


@tool
def get_project_phases(project_id: int) -> dict:
    """Get phases for a project.

    Args:
        project_id: Project ID

    Returns:
        List of project phases
    """
    db = get_db()
    phases = db.get_project_phases(project_id)
    return {"success": True, "phases": phases}


# ==================== TASK TOOLS ====================

@tool
def create_task(title: str, creator_slack_id: str,
                assignee_name: str = None, project_name: str = None,
                priority: str = "medium", due_date: str = None,
                description: str = None) -> dict:
    """Create a new task.

    Args:
        title: Task title
        creator_slack_id: Slack ID of task creator
        assignee_name: Name of person to assign to (optional, defaults to creator)
        project_name: Project name to add task to (optional)
        priority: Priority level (low, medium, high)
        due_date: Due date in YYYY-MM-DD format (optional)
        description: Task description (optional)

    Returns:
        Created task info
    """
    db = get_db()
    creator = db.get_user_by_slack_id(creator_slack_id)
    if not creator:
        return {"success": False, "error": "Creator not found"}

    # Find assignee
    assigned_to = creator['id']
    if assignee_name:
        assignees = db.search_user_by_name(assignee_name)
        if assignees:
            assigned_to = assignees[0]['id']
        else:
            return {"success": False, "error": f"User '{assignee_name}' not found"}

    # Find project
    project_id = None
    if project_name:
        projects = db.search_projects_by_name(project_name)
        if projects:
            if len(projects) > 1:
                return {
                    "success": False,
                    "needs_disambiguation": True,
                    "matches": projects,
                    "error": f"Multiple projects match '{project_name}'"
                }
            project_id = projects[0]['id']

    task_id = db.create_task(
        title=title,
        description=description,
        created_by=creator['id'],
        assigned_to=assigned_to,
        project_id=project_id,
        priority=priority,
        due_date=due_date
    )

    task = db.get_task(task_id)
    return {
        "success": True,
        "task_id": task_id,
        "task": task
    }


@tool
def get_user_tasks(slack_id: str, status: str = None) -> dict:
    """Get tasks assigned to a user.

    Args:
        slack_id: User's Slack ID
        status: Filter by status (todo, in_progress, done, blocked)

    Returns:
        List of tasks
    """
    db = get_db()
    user = db.get_user_by_slack_id(slack_id)
    if not user:
        return {"success": False, "error": "User not found"}

    tasks = db.get_user_tasks(user['id'], status=status)
    return {"success": True, "tasks": tasks, "count": len(tasks)}


@tool
def get_task(task_id: int = None, task_name: str = None,
             project_name: str = None) -> dict:
    """Get task by ID or search by name with fuzzy matching.

    Args:
        task_id: Task ID (optional)
        task_name: Task title to search (optional)
        project_name: Limit search to project (optional)

    Returns:
        Task details, disambiguation list, or fuzzy match suggestions
    """
    db = get_db()

    if task_id:
        task = db.get_task(task_id)
        if task:
            return {"success": True, "task": task}
        return {"success": False, "error": f"Task ID {task_id} not found"}

    if task_name:
        # Get project_id if project_name provided
        project_id = None
        if project_name:
            projects = db.search_projects_by_name(project_name, include_fuzzy=False)
            if projects:
                project_id = projects[0]['id']

        tasks = db.search_tasks_by_title(task_name, project_id, include_fuzzy=True)
        if not tasks:
            return {"success": False, "error": f"No task matching '{task_name}'"}

        # Check if we have fuzzy matches
        if tasks[0].get('is_fuzzy_match'):
            if len(tasks) == 1 and tasks[0]['match_confidence'] >= 0.5:
                return {
                    "success": True,
                    "task": tasks[0],
                    "fuzzy_match": True,
                    "message": f"No exact match for '{task_name}'. Did you mean '{tasks[0]['title']}'? (confidence: {int(tasks[0]['match_confidence']*100)}%)"
                }
            return {
                "success": True,
                "needs_disambiguation": True,
                "fuzzy_match": True,
                "matches": tasks,
                "message": f"No exact match for '{task_name}'. Did you mean one of these?\n" +
                          "\n".join([f"• {t['title']} ({int(t['match_confidence']*100)}% match)" for t in tasks])
            }

        if len(tasks) == 1:
            return {"success": True, "task": tasks[0]}
        return {
            "success": True,
            "needs_disambiguation": True,
            "matches": tasks,
            "message": f"Found {len(tasks)} tasks matching '{task_name}'"
        }

    return {"success": False, "error": "Provide task_id or task_name"}


@tool
def update_task_status(task_id: int, status: str, updater_slack_id: str) -> dict:
    """Update task status.

    Args:
        task_id: Task ID
        status: New status (todo, in_progress, done, blocked)
        updater_slack_id: Slack ID of person updating

    Returns:
        Updated task info
    """
    db = get_db()
    user = db.get_user_by_slack_id(updater_slack_id)
    if not user:
        return {"success": False, "error": "User not found"}

    task = db.get_task(task_id)
    if not task:
        return {"success": False, "error": f"Task {task_id} not found"}

    db.update_task_status(task_id, status, user['id'])

    return {
        "success": True,
        "task_id": task_id,
        "old_status": task['status'],
        "new_status": status
    }


@tool
def assign_task(task_id: int, assignee_name: str, assigner_slack_id: str) -> dict:
    """Assign or reassign a task to someone.

    Args:
        task_id: Task ID
        assignee_name: Name of person to assign to
        assigner_slack_id: Slack ID of person assigning

    Returns:
        Assignment result
    """
    db = get_db()
    assigner = db.get_user_by_slack_id(assigner_slack_id)
    if not assigner:
        return {"success": False, "error": "Assigner not found"}

    assignees = db.search_user_by_name(assignee_name)
    if not assignees:
        return {"success": False, "error": f"User '{assignee_name}' not found"}

    task = db.get_task(task_id)
    if not task:
        return {"success": False, "error": f"Task {task_id} not found"}

    db.assign_task(task_id, assignees[0]['id'], assigner['id'])

    return {
        "success": True,
        "task_id": task_id,
        "assigned_to": assignees[0]['name']
    }


@tool
def set_task_priority(task_id: int, priority: str, updater_slack_id: str) -> dict:
    """Set task priority.

    Args:
        task_id: Task ID
        priority: Priority level (low, medium, high)
        updater_slack_id: Slack ID of person updating

    Returns:
        Update result
    """
    db = get_db()
    user = db.get_user_by_slack_id(updater_slack_id)
    if not user:
        return {"success": False, "error": "User not found"}

    task = db.get_task(task_id)
    if not task:
        return {"success": False, "error": f"Task {task_id} not found"}

    db.update_task(task_id, user['id'], priority=priority)

    return {
        "success": True,
        "task_id": task_id,
        "priority": priority
    }


@tool
def get_task_timeline(task_id: int) -> dict:
    """Get task timeline/history.

    Args:
        task_id: Task ID

    Returns:
        Task with timeline entries
    """
    db = get_db()
    task = db.get_task(task_id)
    if not task:
        return {"success": False, "error": f"Task {task_id} not found"}

    timeline = db.get_task_timeline(task_id)
    return {
        "success": True,
        "task": task,
        "timeline": timeline
    }


# ==================== BIRTHDAY & OCCASION TOOLS ====================

@tool
def get_birthdays_today() -> dict:
    """Get users whose birthday is today.

    Returns:
        List of users with birthday today
    """
    db = get_db()
    birthdays = db.get_users_with_birthday_today()
    return {"success": True, "birthdays": birthdays, "count": len(birthdays)}


@tool
def get_upcoming_birthdays(days: int = 30) -> dict:
    """Get upcoming birthdays within specified days.

    Args:
        days: Number of days to look ahead (default 30)

    Returns:
        List of upcoming birthdays
    """
    db = get_db()
    upcoming = db.get_upcoming_birthdays(days)
    return {"success": True, "birthdays": upcoming, "count": len(upcoming)}


@tool
def get_upcoming_occasions(days: int = 60) -> dict:
    """Get upcoming festivals and occasions.

    Args:
        days: Number of days to look ahead (default 60)

    Returns:
        List of upcoming occasions
    """
    db = get_db()
    occasions = db.get_upcoming_occasions(days)
    return {"success": True, "occasions": occasions, "count": len(occasions)}


@tool
def get_occasions_today() -> dict:
    """Get occasions/festivals happening today.

    Returns:
        List of today's occasions
    """
    db = get_db()
    occasions = db.get_occasions_today()
    return {"success": True, "occasions": occasions, "count": len(occasions)}


# ==================== GAME TOOLS ====================

@tool
def get_leaderboard(limit: int = 10) -> dict:
    """Get game leaderboard.

    Args:
        limit: Number of top players to return

    Returns:
        Leaderboard entries
    """
    db = get_db()
    leaders = db.get_leaderboard(limit)
    return {"success": True, "leaderboard": leaders}


@tool
def get_game_questions(game_type: str, difficulty: str = None,
                       count: int = 5) -> dict:
    """Get random game questions.

    Args:
        game_type: Type of game (trivia_tournament, word_chain, etc.)
        difficulty: Difficulty level (easy, medium, hard)
        count: Number of questions

    Returns:
        List of questions
    """
    db = get_db()
    questions = db.get_game_questions(game_type, difficulty, limit=count)
    return {"success": True, "questions": questions}


# ==================== LEARNING & SKILL TOOLS ====================

@tool
def learn_skill(name: str, description: str, trigger_phrases: str,
                instructions: str, teacher_slack_id: str,
                skill_type: str = "workflow", agent: str = "all",
                example_input: str = None, example_output: str = None) -> dict:
    """Teach the agent a new skill or capability.

    Args:
        name: Unique name for this skill (e.g., "weekly_standup_summary")
        description: What this skill does
        trigger_phrases: Comma-separated phrases that trigger this skill
        instructions: Step-by-step instructions for the agent to follow
        teacher_slack_id: Slack ID of user teaching this skill
        skill_type: Type of skill - 'workflow', 'response', 'tool', 'shortcut'
        agent: Which agent should use this - 'hr', 'product', 'all'
        example_input: Example of how to invoke this skill
        example_output: Example of expected response

    Returns:
        Created skill info
    """
    db = get_db()

    # Get teacher user
    teacher = db.get_user_by_slack_id(teacher_slack_id)
    teacher_id = teacher['id'] if teacher else None

    # Parse trigger phrases
    triggers = [t.strip() for t in trigger_phrases.split(',') if t.strip()]

    if not triggers:
        return {"success": False, "error": "At least one trigger phrase is required"}

    # Check if skill name already exists
    existing = db.get_skill(name=name)
    if existing:
        return {"success": False, "error": f"Skill '{name}' already exists. Use a different name."}

    try:
        skill_id = db.create_skill(
            name=name,
            description=description,
            trigger_phrases=triggers,
            skill_type=skill_type,
            instructions=instructions,
            taught_by=teacher_id,
            example_input=example_input,
            example_output=example_output,
            agent=agent
        )

        return {
            "success": True,
            "skill_id": skill_id,
            "name": name,
            "triggers": triggers,
            "message": f"Skill '{name}' learned successfully! I'll use it when someone says: {', '.join(triggers)}"
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@tool
def list_skills(agent: str = None) -> dict:
    """List all learned skills.

    Args:
        agent: Filter by agent ('hr', 'product', or None for all)

    Returns:
        List of skills
    """
    db = get_db()
    skills = db.get_all_skills(agent=agent)

    skill_list = []
    for s in skills:
        skill_list.append({
            "id": s['id'],
            "name": s['name'],
            "description": s['description'],
            "triggers": s['trigger_phrases'],
            "type": s['skill_type'],
            "agent": s['agent'],
            "usage_count": s['usage_count'],
            "success_rate": f"{(s['success_count']/s['usage_count']*100):.0f}%" if s['usage_count'] > 0 else "N/A"
        })

    return {"success": True, "skills": skill_list, "count": len(skill_list)}


@tool
def get_skill_details(skill_name: str) -> dict:
    """Get detailed information about a skill.

    Args:
        skill_name: Name of the skill

    Returns:
        Skill details
    """
    db = get_db()
    skill = db.get_skill(name=skill_name)

    if not skill:
        # Try fuzzy search
        skills = db.search_skills(skill_name)
        if skills:
            return {
                "success": True,
                "fuzzy_match": True,
                "message": f"Skill '{skill_name}' not found. Did you mean one of these?",
                "suggestions": [s['name'] for s in skills[:3]]
            }
        return {"success": False, "error": f"Skill '{skill_name}' not found"}

    return {"success": True, "skill": skill}


@tool
def find_skill_for_message(message: str, agent: str = None) -> dict:
    """Find a learned skill that matches the given message.

    Args:
        message: User's message to match against skills
        agent: Which agent is looking ('hr' or 'product')

    Returns:
        Matching skill or None
    """
    db = get_db()
    skill = db.find_matching_skill(message, agent)

    if skill:
        return {
            "success": True,
            "skill_found": True,
            "skill": skill,
            "message": f"Found matching skill: {skill['name']}"
        }

    return {
        "success": True,
        "skill_found": False,
        "message": "No matching skill found for this message"
    }


@tool
def execute_skill(skill_name: str, user_slack_id: str, input_text: str = None) -> dict:
    """Execute a learned skill and log the result.

    Args:
        skill_name: Name of skill to execute
        user_slack_id: Slack ID of user invoking the skill
        input_text: Input/context for the skill

    Returns:
        Skill instructions for the agent to follow
    """
    db = get_db()

    skill = db.get_skill(name=skill_name)
    if not skill:
        return {"success": False, "error": f"Skill '{skill_name}' not found"}

    user = db.get_user_by_slack_id(user_slack_id)
    user_id = user['id'] if user else None

    # Return the instructions for the agent to execute
    return {
        "success": True,
        "skill_id": skill['id'],
        "skill_name": skill['name'],
        "instructions": skill['instructions'],
        "skill_type": skill['skill_type'],
        "example_output": skill.get('example_output'),
        "message": f"Executing skill '{skill_name}'. Follow these instructions:\n{skill['instructions']}"
    }


@tool
def delete_skill(skill_name: str, requester_slack_id: str) -> dict:
    """Delete a learned skill (admin/manager only).

    Args:
        skill_name: Name of skill to delete
        requester_slack_id: Slack ID of person requesting deletion

    Returns:
        Success status
    """
    db = get_db()

    # Check permissions
    user = db.get_user_by_slack_id(requester_slack_id)
    if not user or user.get('role') not in ('admin', 'manager'):
        return {"success": False, "error": "Only admins and managers can delete skills"}

    skill = db.get_skill(name=skill_name)
    if not skill:
        return {"success": False, "error": f"Skill '{skill_name}' not found"}

    db.delete_skill(skill['id'])
    return {"success": True, "message": f"Skill '{skill_name}' has been deleted"}


@tool
def record_user_feedback(user_slack_id: str, original_message: str,
                        agent_response: str, feedback_type: str,
                        rating: int = None, feedback_text: str = None,
                        correction: str = None) -> dict:
    """Record user feedback on an agent response for learning.

    Args:
        user_slack_id: User providing feedback
        original_message: The original message that was responded to
        agent_response: The agent's response
        feedback_type: 'helpful', 'not_helpful', 'incorrect', 'suggestion'
        rating: Optional 1-5 rating
        feedback_text: Optional detailed feedback
        correction: If response was wrong, what should it have been?

    Returns:
        Feedback recorded confirmation
    """
    db = get_db()

    user = db.get_user_by_slack_id(user_slack_id)
    if not user:
        return {"success": False, "error": "User not found"}

    feedback_id = db.record_feedback(
        user_id=user['id'],
        message_text=original_message,
        response_text=agent_response,
        feedback_type=feedback_type,
        rating=rating,
        feedback_text=feedback_text,
        correction_text=correction
    )

    response = {
        "success": True,
        "feedback_id": feedback_id,
        "message": "Thank you for your feedback! "
    }

    if correction:
        response["message"] += "I've learned from your correction and will do better next time."
    elif feedback_type == 'helpful':
        response["message"] += "I'm glad I could help!"
    elif feedback_type == 'not_helpful':
        response["message"] += "I'll try to improve."

    return response


@tool
def list_capabilities(agent: str = None) -> dict:
    """List all capabilities - both built-in and user-taught skills.

    Args:
        agent: Filter by agent ('hr', 'product', or None for all)

    Returns:
        Comprehensive list of all capabilities
    """
    db = get_db()

    # Built-in capabilities
    builtin_capabilities = {
        "superman": {
            "name": "Superman",
            "role": "Coordinator",
            "capabilities": [
                "Route requests to the right specialist",
                "Handle greetings and general queries",
                "Coordinate between agents",
                "Provide help and guidance"
            ]
        },
        "hr": {
            "name": "Wonder Woman",
            "role": "HR & Engagement",
            "capabilities": [
                "Birthday Management - Track, set, and celebrate birthdays",
                "Festival Wishes - Send wishes for festivals and occasions",
                "Team Games - Trivia, word chain, emoji challenge",
                "Leaderboard - Track game scores and rankings",
                "Upcoming Events - Show upcoming birthdays and occasions",
                "User Profiles - Manage user information"
            ]
        },
        "product": {
            "name": "Batman",
            "role": "Projects & Tasks",
            "capabilities": [
                "Project Creation - Create projects with phases",
                "Project Dashboard - View progress and statistics",
                "Phase Management - Track project phases (Kanban/Scrum)",
                "Task Creation - Create and assign tasks",
                "Task Updates - Change status, priority, assignee",
                "Task Timeline - View task history and changes",
                "Smart Search - Find projects and tasks by name",
                "Team Workload - View project team assignments"
            ]
        },
        "scheduler": {
            "name": "The Flash",
            "role": "Scheduling & Reminders",
            "capabilities": [
                "Reminders - Set one-time reminders (\"remind me in 30 min\")",
                "Alarms - Set alarms with notifications",
                "Recurring Reminders - Daily, weekly, weekday schedules",
                "Standup Reminders - Set up team standup notifications",
                "Channel Notifications - Send scheduled messages to channels",
                "Reminder Management - List, view, and cancel reminders"
            ]
        },
        "shared": {
            "name": "Shared Capabilities",
            "role": "Available to all agents",
            "capabilities": [
                "Skill Learning - Learn new skills from users",
                "Feedback Collection - Improve from user feedback",
                "Agent Collaboration - Hand off between agents",
                "Fuzzy Search - Suggest similar matches",
                "Context Memory - Remember conversation context"
            ]
        }
    }

    # Get user-taught skills
    learned_skills = db.get_all_skills(agent=agent)

    skills_by_agent = {"hr": [], "product": [], "all": []}
    for skill in learned_skills:
        agent_key = skill.get('agent', 'all')
        if agent_key not in skills_by_agent:
            agent_key = 'all'
        skills_by_agent[agent_key].append({
            "name": skill['name'],
            "description": skill['description'],
            "triggers": skill['trigger_phrases'],
            "type": skill['skill_type'],
            "usage_count": skill['usage_count']
        })

    # Get custom agents
    custom_agents = db.get_all_custom_agents(include_system=False, active_only=True)
    custom_agent_list = []
    for ca in custom_agents:
        custom_agent_list.append({
            "name": ca['name'],
            "display_name": ca['display_name'],
            "description": ca['description'],
            "keywords": ca['routing_keywords'][:5],
            "icon": ca.get('icon', '🤖')
        })

    # Filter by agent if specified
    result_builtin = {}
    if agent:
        if agent in builtin_capabilities:
            result_builtin[agent] = builtin_capabilities[agent]
        result_builtin["shared"] = builtin_capabilities["shared"]
    else:
        result_builtin = builtin_capabilities

    return {
        "success": True,
        "builtin_capabilities": result_builtin,
        "custom_agents": custom_agent_list,
        "learned_skills": {
            "hr_skills": skills_by_agent.get("hr", []),
            "product_skills": skills_by_agent.get("product", []),
            "shared_skills": skills_by_agent.get("all", [])
        },
        "total_learned_skills": len(learned_skills),
        "total_custom_agents": len(custom_agents),
        "summary": {
            "total_builtin": sum(len(c["capabilities"]) for c in builtin_capabilities.values()),
            "total_learned": len(learned_skills),
            "total_custom_agents": len(custom_agents)
        }
    }


@tool
def get_learning_insights(agent: str = None, days: int = 30) -> dict:
    """Get insights from learned experiences and feedback.

    Args:
        agent: Filter by agent
        days: Number of days to look back

    Returns:
        Learning insights and statistics
    """
    db = get_db()

    feedback_stats = db.get_feedback_stats(agent=agent, days=days)
    successful_patterns = db.get_successful_patterns(agent=agent, limit=5)
    all_skills = db.get_all_skills(agent=agent)

    return {
        "success": True,
        "feedback_stats": feedback_stats,
        "successful_patterns": [
            {"message": p['user_message'][:50], "learned_action": p.get('learned_action')}
            for p in successful_patterns
        ],
        "total_skills": len(all_skills),
        "most_used_skills": [
            {"name": s['name'], "uses": s['usage_count']}
            for s in sorted(all_skills, key=lambda x: x['usage_count'], reverse=True)[:5]
        ]
    }


# ==================== SCHEDULER TOOLS (The Flash) ====================

@tool
def create_reminder(creator_slack_id: str, message: str, remind_at: str,
                   target_slack_id: str = None, target_channel: str = None,
                   reminder_type: str = "reminder",
                   recurrence: str = None) -> dict:
    """Create a reminder or alarm for a specific time.

    Args:
        creator_slack_id: Slack ID of user creating the reminder
        message: The reminder message to send
        remind_at: When to send - accepts natural formats like:
                  - "2024-01-15 09:00" (specific datetime)
                  - "in 30 minutes" (relative time)
                  - "tomorrow at 9am" (natural language - converted by agent)
        target_slack_id: Send to specific user (defaults to creator)
        target_channel: Send to a channel instead of user
        reminder_type: 'reminder', 'alarm', or 'standup'
        recurrence: None for one-time, or 'daily', 'weekly', 'weekdays', 'monthly'

    Returns:
        Created reminder info
    """
    db = get_db()

    creator = db.get_user_by_slack_id(creator_slack_id)
    if not creator:
        return {"success": False, "error": "User not found"}

    # Determine target
    if target_channel:
        target_type = 'channel'
        target_id = target_channel
    elif target_slack_id:
        target_type = 'user'
        target_id = target_slack_id
    else:
        target_type = 'user'
        target_id = creator_slack_id

    # Parse relative time if needed
    scheduled_time = remind_at
    try:
        # Check if it's a relative time like "in 30 minutes"
        if remind_at.lower().startswith("in "):
            from datetime import datetime, timedelta
            parts = remind_at.lower().replace("in ", "").strip().split()
            amount = int(parts[0])
            unit = parts[1] if len(parts) > 1 else "minutes"

            if "minute" in unit:
                delta = timedelta(minutes=amount)
            elif "hour" in unit:
                delta = timedelta(hours=amount)
            elif "day" in unit:
                delta = timedelta(days=amount)
            else:
                delta = timedelta(minutes=amount)

            scheduled_time = (datetime.now() + delta).strftime('%Y-%m-%d %H:%M:%S')
        elif len(remind_at) == 16:  # Format: 2024-01-15 09:00
            scheduled_time = remind_at + ":00"
    except Exception:
        pass  # Keep original format

    try:
        reminder_id = db.create_reminder(
            created_by=creator['id'],
            message=message,
            scheduled_time=scheduled_time,
            target_type=target_type,
            target_id=target_id,
            reminder_type=reminder_type,
            recurrence_pattern=recurrence
        )

        target_desc = f"channel {target_channel}" if target_channel else (
            f"user <@{target_slack_id}>" if target_slack_id and target_slack_id != creator_slack_id
            else "you"
        )

        recurrence_desc = f" (repeating {recurrence})" if recurrence else ""

        return {
            "success": True,
            "reminder_id": reminder_id,
            "message": message,
            "scheduled_time": scheduled_time,
            "target": target_desc,
            "recurrence": recurrence,
            "response": f"Reminder #{reminder_id} set for {scheduled_time} to {target_desc}{recurrence_desc}"
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@tool
def list_reminders(slack_id: str, include_past: bool = False) -> dict:
    """List all reminders created by a user.

    Args:
        slack_id: User's Slack ID
        include_past: Include already-sent reminders

    Returns:
        List of reminders
    """
    db = get_db()

    user = db.get_user_by_slack_id(slack_id)
    if not user:
        return {"success": False, "error": "User not found"}

    reminders = db.get_user_reminders(user['id'], include_past)

    formatted = []
    for r in reminders:
        formatted.append({
            "id": r['id'],
            "message": r['message'][:50] + "..." if len(r['message']) > 50 else r['message'],
            "scheduled_time": r['scheduled_time'],
            "target_type": r['target_type'],
            "status": r['status'],
            "recurrence": r['recurrence_pattern']
        })

    return {
        "success": True,
        "reminders": formatted,
        "count": len(formatted)
    }


@tool
def cancel_reminder(reminder_id: int, slack_id: str) -> dict:
    """Cancel a scheduled reminder.

    Args:
        reminder_id: ID of reminder to cancel
        slack_id: Slack ID of user (must be creator)

    Returns:
        Success status
    """
    db = get_db()

    user = db.get_user_by_slack_id(slack_id)
    if not user:
        return {"success": False, "error": "User not found"}

    success = db.cancel_reminder(reminder_id, user['id'])
    if success:
        return {
            "success": True,
            "message": f"Reminder #{reminder_id} has been cancelled"
        }
    return {
        "success": False,
        "error": "Reminder not found or you don't have permission to cancel it"
    }


@tool
def get_reminder_details(reminder_id: int) -> dict:
    """Get details of a specific reminder.

    Args:
        reminder_id: ID of reminder

    Returns:
        Reminder details
    """
    db = get_db()
    reminder = db.get_reminder(reminder_id)

    if not reminder:
        return {"success": False, "error": f"Reminder #{reminder_id} not found"}

    return {
        "success": True,
        "reminder": {
            "id": reminder['id'],
            "message": reminder['message'],
            "scheduled_time": reminder['scheduled_time'],
            "target_type": reminder['target_type'],
            "target_id": reminder['target_id'],
            "reminder_type": reminder['reminder_type'],
            "status": reminder['status'],
            "recurrence": reminder['recurrence_pattern'],
            "created_by": reminder['creator_name'],
            "send_count": reminder['send_count']
        }
    }


@tool
def get_upcoming_reminders(hours: int = 24) -> dict:
    """Get all reminders scheduled within the next N hours.

    Args:
        hours: Number of hours to look ahead (default 24)

    Returns:
        List of upcoming reminders
    """
    db = get_db()
    reminders = db.get_upcoming_reminders(hours)

    formatted = []
    for r in reminders:
        formatted.append({
            "id": r['id'],
            "message": r['message'][:50] + "..." if len(r['message']) > 50 else r['message'],
            "scheduled_time": r['scheduled_time'],
            "target_type": r['target_type'],
            "created_by": r['creator_name'],
            "recurrence": r['recurrence_pattern']
        })

    return {
        "success": True,
        "reminders": formatted,
        "count": len(formatted),
        "hours_ahead": hours
    }


@tool
def set_standup_reminder(slack_id: str, standup_time: str, channel: str = None,
                        message: str = None, days: str = "weekdays") -> dict:
    """Set up a recurring standup reminder.

    Args:
        slack_id: User's Slack ID
        standup_time: Time for standup in HH:MM format (24-hour)
        channel: Channel to post in (optional, defaults to DM)
        message: Custom standup message (optional)
        days: When to send - 'daily', 'weekdays', 'weekly'

    Returns:
        Created standup reminder info
    """
    db = get_db()

    user = db.get_user_by_slack_id(slack_id)
    if not user:
        return {"success": False, "error": "User not found"}

    # Build scheduled time for today/tomorrow
    from datetime import datetime
    today = datetime.now()
    time_parts = standup_time.split(":")
    hour = int(time_parts[0])
    minute = int(time_parts[1]) if len(time_parts) > 1 else 0

    scheduled = today.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if scheduled <= today:
        scheduled = scheduled + timedelta(days=1)

    default_message = message or f"Time for standup! What's your status update?"

    target_type = 'channel' if channel else 'user'
    target_id = channel if channel else slack_id

    reminder_id = db.create_reminder(
        created_by=user['id'],
        message=default_message,
        scheduled_time=scheduled.strftime('%Y-%m-%d %H:%M:%S'),
        target_type=target_type,
        target_id=target_id,
        reminder_type='standup',
        recurrence_pattern=days
    )

    return {
        "success": True,
        "reminder_id": reminder_id,
        "standup_time": standup_time,
        "recurrence": days,
        "target": channel if channel else "you (DM)",
        "message": f"Standup reminder set for {standup_time} ({days})"
    }


# ==================== ALL TOOLS LIST ====================

# Messaging tools - available to all agents
MESSAGING_TOOLS = [
    send_user_message,
    send_notification,
]

# Scheduler tools for The Flash
SCHEDULER_TOOLS = [
    create_reminder,
    list_reminders,
    cancel_reminder,
    get_reminder_details,
    get_upcoming_reminders,
    set_standup_reminder,
    # Messaging tools
    send_user_message,
    send_notification,
    # Learning tools
    learn_skill,
    list_skills,
    list_capabilities,
    find_skill_for_message,
    execute_skill,
    record_user_feedback,
]

# Learning tools available to all agents
LEARNING_TOOLS = [
    learn_skill,
    list_skills,
    list_capabilities,
    get_skill_details,
    find_skill_for_message,
    execute_skill,
    delete_skill,
    record_user_feedback,
    get_learning_insights,
]

HR_TOOLS = [
    get_user_info,
    search_user,
    set_user_birthday,
    get_birthdays_today,
    get_upcoming_birthdays,
    get_upcoming_occasions,
    get_occasions_today,
    get_leaderboard,
    get_game_questions,
    # Messaging tools
    send_user_message,
    send_notification,
    # Learning tools
    learn_skill,
    list_skills,
    list_capabilities,
    find_skill_for_message,
    execute_skill,
    record_user_feedback,
]

PRODUCT_TOOLS = [
    get_user_info,
    search_user,
    create_project,
    list_projects,
    get_project,
    get_project_stats,
    get_project_phases,
    create_task,
    get_user_tasks,
    get_task,
    update_task_status,
    assign_task,
    set_task_priority,
    get_task_timeline,
    # Messaging tools
    send_user_message,
    send_notification,
    # Learning tools
    learn_skill,
    list_skills,
    list_capabilities,
    find_skill_for_message,
    execute_skill,
    record_user_feedback,
]

# Combine tools, removing duplicates by name
_tool_names_seen = set()
ALL_TOOLS = []
for tool in HR_TOOLS + PRODUCT_TOOLS + LEARNING_TOOLS + SCHEDULER_TOOLS + MESSAGING_TOOLS:
    if tool.name not in _tool_names_seen:
        ALL_TOOLS.append(tool)
        _tool_names_seen.add(tool.name)
