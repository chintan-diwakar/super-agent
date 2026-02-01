"""Message routing utility for DM vs Channel decisions."""

import logging
from typing import Optional

logger = logging.getLogger(__name__)


class MessageRouter:
    """Routes messages to appropriate destinations (DM, channel, or both)."""

    def __init__(self, db, slack_client):
        self.db = db
        self.slack_client = slack_client

    def route_message(self, message_type: str, content: dict,
                     target_users: list = None) -> dict:
        """
        Route a message based on its type.

        Args:
            message_type: Type of message (birthday, task_assigned, announcement, etc.)
            content: Dict with 'text' and optionally 'blocks'
            target_users: List of user dicts with 'slack_id' for DM routing

        Returns:
            Dict with 'sent_dm', 'sent_channel', 'channel_id' status
        """
        result = {'sent_dm': [], 'sent_channel': None, 'errors': []}

        # Get routing rule
        rule = self.db.get_routing_rule(message_type)
        if not rule:
            # Default to DM
            rule = {'destination': 'dm', 'channel_type': None}

        destination = rule['destination']
        channel_type = rule.get('channel_type')

        # Send to channel if needed
        if destination in ('channel', 'both') and channel_type:
            channel = self.db.get_channel_by_type(channel_type)
            if channel:
                success = self._send_to_channel(channel['channel_id'], content)
                if success:
                    result['sent_channel'] = channel['channel_id']
                else:
                    result['errors'].append(f"Failed to send to channel {channel_type}")
            else:
                logger.warning(f"No channel configured for type: {channel_type}")

        # Send DMs if needed
        if destination in ('dm', 'both') and target_users:
            for user in target_users:
                slack_id = user.get('slack_id')
                if slack_id:
                    success = self._send_dm(slack_id, content)
                    if success:
                        result['sent_dm'].append(slack_id)
                    else:
                        result['errors'].append(f"Failed to DM {slack_id}")

        return result

    def _send_to_channel(self, channel_id: str, content: dict) -> bool:
        """Send message to a channel."""
        try:
            self.slack_client.chat_postMessage(
                channel=channel_id,
                blocks=content.get('blocks'),
                text=content.get('text', 'Notification')
            )
            logger.info(f"Message sent to channel: {channel_id}")
            return True
        except Exception as e:
            logger.error(f"Error sending to channel {channel_id}: {e}")
            return False

    def _send_dm(self, slack_id: str, content: dict) -> bool:
        """Send direct message to a user."""
        try:
            self.slack_client.chat_postMessage(
                channel=slack_id,
                blocks=content.get('blocks'),
                text=content.get('text', 'Notification')
            )
            logger.info(f"DM sent to: {slack_id}")
            return True
        except Exception as e:
            logger.error(f"Error sending DM to {slack_id}: {e}")
            return False

    # ==================== Convenience Methods ====================

    def send_birthday_wish(self, user: dict, wish_blocks: list, wish_text: str):
        """Send birthday wish (DM + channel based on config)."""
        return self.route_message(
            'birthday',
            {'blocks': wish_blocks, 'text': wish_text},
            [user]
        )

    def send_task_assignment(self, assignee: dict, task_blocks: list, task_text: str):
        """Notify user of task assignment (usually DM only)."""
        return self.route_message(
            'task_assigned',
            {'blocks': task_blocks, 'text': task_text},
            [assignee]
        )

    def send_task_completion(self, creator: dict, task_blocks: list, task_text: str):
        """Notify task creator of completion."""
        return self.route_message(
            'task_completed',
            {'blocks': task_blocks, 'text': task_text},
            [creator]
        )

    def send_followup_reminder(self, user: dict, reminder_blocks: list, reminder_text: str):
        """Send followup reminder."""
        return self.route_message(
            'task_followup',
            {'blocks': reminder_blocks, 'text': reminder_text},
            [user]
        )

    def send_announcement(self, announcement_blocks: list, announcement_text: str):
        """Send announcement to announcement channel."""
        return self.route_message(
            'announcement',
            {'blocks': announcement_blocks, 'text': announcement_text},
            None
        )

    def send_game_invitation(self, users: list, game_blocks: list, game_text: str):
        """Send game invitation (channel + optionally DM)."""
        return self.route_message(
            'game',
            {'blocks': game_blocks, 'text': game_text},
            users
        )

    def send_project_update(self, project_members: list, update_blocks: list, update_text: str):
        """Send project update to channel and/or members."""
        return self.route_message(
            'project_update',
            {'blocks': update_blocks, 'text': update_text},
            project_members
        )

    def send_weekly_summary(self, user: dict, summary_blocks: list, summary_text: str):
        """Send weekly summary (DM only)."""
        return self.route_message(
            'weekly_summary',
            {'blocks': summary_blocks, 'text': summary_text},
            [user]
        )


class NotificationBuilder:
    """Helper to build notification messages."""

    @staticmethod
    def task_assigned_notification(task: dict, assigner_name: str) -> dict:
        """Build task assignment notification."""
        priority_emoji = {'high': '🔴', 'medium': '🟡', 'low': '🟢'}.get(task['priority'], '⚪')

        blocks = [
            {"type": "header", "text": {"type": "plain_text",
                "text": "📋 New Task Assigned", "emoji": True}},
            {"type": "section", "text": {"type": "mrkdwn",
                "text": f"*TASK-{task['id']}*: {task['title']}\n"
                       f"{priority_emoji} Priority: {task['priority'].title()}\n"
                       f"Assigned by: {assigner_name}"}},
        ]

        if task.get('due_date'):
            blocks.append({"type": "section", "text": {"type": "mrkdwn",
                "text": f"📅 Due: {task['due_date']}"}})

        if task.get('description'):
            blocks.append({"type": "section", "text": {"type": "mrkdwn",
                "text": f"_{task['description'][:200]}_"}})

        blocks.append({"type": "context", "elements": [{"type": "mrkdwn",
            "text": "Reply 'my tasks' to see all your tasks"}]})

        return {
            'blocks': blocks,
            'text': f"New task assigned: {task['title']}"
        }

    @staticmethod
    def task_completed_notification(task: dict, completer_name: str) -> dict:
        """Build task completion notification for creator."""
        blocks = [
            {"type": "header", "text": {"type": "plain_text",
                "text": "✅ Task Completed!", "emoji": True}},
            {"type": "section", "text": {"type": "mrkdwn",
                "text": f"*TASK-{task['id']}*: {task['title']}\n"
                       f"Completed by: {completer_name}"}}
        ]

        return {
            'blocks': blocks,
            'text': f"Task completed: {task['title']}"
        }

    @staticmethod
    def announcement(title: str, message: str, footer: str = None) -> dict:
        """Build an announcement message."""
        blocks = [
            {"type": "header", "text": {"type": "plain_text",
                "text": f"📢 {title}", "emoji": True}},
            {"type": "divider"},
            {"type": "section", "text": {"type": "mrkdwn", "text": message}}
        ]

        if footer:
            blocks.append({"type": "context", "elements": [{"type": "mrkdwn", "text": footer}]})

        return {
            'blocks': blocks,
            'text': f"Announcement: {title}"
        }

    @staticmethod
    def project_milestone(project: dict, milestone: str, progress_pct: int) -> dict:
        """Build project milestone notification."""
        filled = int(progress_pct / 5)
        progress_bar = '🟩' * filled + '⬜' * (20 - filled)

        blocks = [
            {"type": "header", "text": {"type": "plain_text",
                "text": f"🎯 Project Milestone: {project['name']}", "emoji": True}},
            {"type": "section", "text": {"type": "mrkdwn",
                "text": f"*{milestone}*\n\n"
                       f"Progress: {progress_bar} {progress_pct}%"}}
        ]

        return {
            'blocks': blocks,
            'text': f"Project milestone: {project['name']} - {milestone}"
        }
