"""Background task scheduler for notifications and reminders."""

import schedule
import threading
import time
import logging
import random
from datetime import datetime, timedelta
from typing import Callable

logger = logging.getLogger(__name__)


class Scheduler:
    """Background task scheduler for sending notifications."""

    def __init__(self, db, slack_client, standup_time: str = "09:00",
                 reminder_time: str = "08:00"):
        self.db = db
        self.slack_client = slack_client
        self.standup_time = standup_time
        self.reminder_time = reminder_time
        self._running = False
        self._thread = None

    def start(self):
        """Start the scheduler in a background thread."""
        if self._running:
            logger.warning("Scheduler already running")
            return

        # Schedule daily standup
        schedule.every().day.at(self.standup_time).do(self._send_daily_standup)
        logger.info(f"Scheduled daily standup at {self.standup_time}")

        # Schedule birthday check
        schedule.every().day.at("09:00").do(self._send_birthday_wishes)
        logger.info("Scheduled birthday wishes at 09:00")

        # Schedule occasion check
        schedule.every().day.at("09:30").do(self._send_occasion_wishes)
        logger.info("Scheduled occasion wishes at 09:30")

        # Schedule deadline reminders
        schedule.every().day.at(self.reminder_time).do(self._send_deadline_reminders)
        logger.info(f"Scheduled deadline reminders at {self.reminder_time}")

        # Schedule task followups
        schedule.every().day.at("10:00").do(self._send_task_followups)
        logger.info("Scheduled task followups at 10:00")

        # Schedule team game (every 15 days)
        schedule.every(15).days.at("15:00").do(self._trigger_team_game)
        logger.info("Scheduled team game every 15 days at 15:00")

        # Schedule weekly summary (Friday 5 PM)
        schedule.every().friday.at("17:00").do(self._send_weekly_summary)
        logger.info("Scheduled weekly summary for Friday at 17:00")

        # Schedule user-created reminders check (every minute)
        schedule.every(1).minutes.do(self._process_user_reminders)
        logger.info("Scheduled user reminders check every minute")

        self._running = True
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        logger.info("Scheduler started")

    def stop(self):
        """Stop the scheduler."""
        self._running = False
        schedule.clear()
        logger.info("Scheduler stopped")

    def _run(self):
        """Run the scheduler loop."""
        while self._running:
            schedule.run_pending()
            time.sleep(60)

    def _send_birthday_wishes(self):
        """Send birthday wishes to users with birthday today."""
        try:
            logger.info("Checking for birthdays...")
            birthdays = self.db.get_users_with_birthday_today()

            for user in birthdays:
                if self.db.has_been_wished_this_year(user['id']):
                    continue

                blocks = [
                    {"type": "header", "text": {"type": "plain_text",
                        "text": "🎂 Happy Birthday!", "emoji": True}},
                    {"type": "section", "text": {"type": "mrkdwn",
                        "text": f"🎉 *Happy Birthday {user['name']}!* 🎈\n\n"
                               f"Wishing you a fantastic day filled with joy and happiness! 🎁✨"}},
                    {"type": "context", "elements": [{"type": "mrkdwn",
                        "text": "From your team at STYLABS 💜"}]}
                ]

                self._send_dm(user['slack_id'], blocks)
                self.db.log_birthday_wish(user['id'], wish_message="Auto birthday wish")

            logger.info(f"Sent birthday wishes to {len(birthdays)} users")
        except Exception as e:
            logger.error(f"Error sending birthday wishes: {e}")

    def _send_occasion_wishes(self):
        """Send wishes for today's occasions/festivals."""
        try:
            logger.info("Checking for occasions...")
            occasions = self.db.get_occasions_today()

            if not occasions:
                return

            users = self.db.get_all_users()

            for occasion in occasions:
                wish = occasion.get('wish_template', f"Happy {occasion['name']}!")

                blocks = [
                    {"type": "header", "text": {"type": "plain_text",
                        "text": f"🎉 {occasion['name']}", "emoji": True}},
                    {"type": "section", "text": {"type": "mrkdwn",
                        "text": wish}},
                    {"type": "context", "elements": [{"type": "mrkdwn",
                        "text": occasion.get('description', '')}]}
                ]

                for user in users:
                    self._send_dm(user['slack_id'], blocks)

            logger.info(f"Sent occasion wishes for {len(occasions)} occasions")
        except Exception as e:
            logger.error(f"Error sending occasion wishes: {e}")

    def _send_daily_standup(self):
        """Send daily task summary to all users."""
        try:
            logger.info("Sending daily standup messages...")
            users = self.db.get_all_users()

            for user in users:
                tasks = self.db.get_user_tasks(user['id'])
                active_tasks = [t for t in tasks if t['status'] != 'done']

                if not active_tasks:
                    continue

                blocks = self._build_standup_blocks(user['name'], active_tasks)
                self._send_dm(user['slack_id'], blocks)

            logger.info(f"Sent standup to {len(users)} users")
        except Exception as e:
            logger.error(f"Error sending daily standup: {e}")

    def _send_deadline_reminders(self):
        """Send reminders for tasks due today or tomorrow."""
        try:
            logger.info("Checking for deadline reminders...")
            due_tasks = self.db.get_tasks_due_soon(days=1)

            user_tasks = {}
            for task in due_tasks:
                slack_id = task['assignee_slack_id']
                if slack_id not in user_tasks:
                    user_tasks[slack_id] = []
                user_tasks[slack_id].append(task)

            for slack_id, tasks in user_tasks.items():
                blocks = self._build_reminder_blocks(tasks)
                self._send_dm(slack_id, blocks)

            logger.info(f"Sent reminders for {len(due_tasks)} tasks")
        except Exception as e:
            logger.error(f"Error sending deadline reminders: {e}")

    def _send_task_followups(self):
        """Send followup reminders for tasks."""
        try:
            logger.info("Checking for task followups...")
            tasks = self.db.get_tasks_needing_followup()

            for task in tasks:
                # Notify assignee
                blocks = [
                    {"type": "header", "text": {"type": "plain_text",
                        "text": "🔔 Task Followup", "emoji": True}},
                    {"type": "section", "text": {"type": "mrkdwn",
                        "text": f"*TASK-{task['id']}*: {task['title']}\n"
                               f"Status: {task['status'].replace('_', ' ').title()}\n\n"
                               f"_This is a scheduled followup. How's the progress?_"}},
                    {"type": "context", "elements": [{"type": "mrkdwn",
                        "text": "Reply with task update or 'mark task X as done'"}]}
                ]
                self._send_dm(task['assignee_slack_id'], blocks)

                # Notify creator if different
                if task['creator_slack_id'] != task['assignee_slack_id']:
                    creator_blocks = [
                        {"type": "header", "text": {"type": "plain_text",
                            "text": "🔔 Task Followup", "emoji": True}},
                        {"type": "section", "text": {"type": "mrkdwn",
                            "text": f"*TASK-{task['id']}*: {task['title']}\n"
                                   f"Assigned to: {task['assignee_name']}\n"
                                   f"Status: {task['status'].replace('_', ' ').title()}"}}
                    ]
                    self._send_dm(task['creator_slack_id'], creator_blocks)

                # Update next followup date
                self.db.update_task_next_followup(task['id'])

            logger.info(f"Sent followups for {len(tasks)} tasks")
        except Exception as e:
            logger.error(f"Error sending task followups: {e}")

    def _trigger_team_game(self):
        """Trigger a fun team game."""
        try:
            logger.info("Triggering team game...")

            # Check if it's been at least 15 days
            days_since = self.db.days_since_last_game()
            if days_since < 14:
                logger.info(f"Only {days_since} days since last game, skipping")
                return

            game = self.db.get_random_game()
            if not game:
                logger.info("No games available")
                return

            # Send to all users
            users = self.db.get_all_users()

            blocks = [
                {"type": "header", "text": {"type": "plain_text",
                    "text": f"🎮 Game Time: {game['name']}", "emoji": True}},
                {"type": "section", "text": {"type": "mrkdwn",
                    "text": f"{game.get('description', 'Time for a fun team activity!')}\n\n"
                           f"_Say 'play game' to participate!_"}}
            ]

            for user in users:
                self._send_dm(user['slack_id'], blocks)

            logger.info(f"Triggered team game: {game['name']}")
        except Exception as e:
            logger.error(f"Error triggering team game: {e}")

    def _process_user_reminders(self):
        """Process and send user-created reminders that are due."""
        try:
            # Get all pending reminders that should be sent now
            reminders = self.db.get_pending_reminders()

            if not reminders:
                return

            logger.info(f"Processing {len(reminders)} pending reminders...")

            for reminder in reminders:
                try:
                    self._send_reminder(reminder)

                    # Handle recurring reminders
                    if reminder.get('recurrence_pattern'):
                        next_time = self.db.reschedule_recurring_reminder(reminder['id'])
                        if next_time:
                            logger.info(f"Rescheduled recurring reminder #{reminder['id']} for {next_time}")
                        else:
                            # Recurrence ended or invalid
                            self.db.update_reminder_status(reminder['id'], 'sent')
                    else:
                        # One-time reminder - mark as sent
                        self.db.update_reminder_status(reminder['id'], 'sent')

                except Exception as e:
                    logger.error(f"Error sending reminder #{reminder['id']}: {e}")
                    self.db.log_reminder_delivery(
                        reminder['id'],
                        reminder.get('target_id', 'unknown'),
                        'failed',
                        str(e)
                    )

            logger.info(f"Processed {len(reminders)} reminders")

        except Exception as e:
            logger.error(f"Error processing user reminders: {e}")

    def _send_reminder(self, reminder: dict):
        """Send a single reminder to its target."""
        target_type = reminder['target_type']
        target_id = reminder['target_id']
        message = reminder['message']
        reminder_type = reminder.get('reminder_type', 'reminder')

        # Build notification blocks
        emoji = {'reminder': '⏰', 'alarm': '🔔', 'standup': '📋'}.get(reminder_type, '⏰')
        type_label = reminder_type.title()

        blocks = [
            {"type": "header", "text": {"type": "plain_text",
                "text": f"{emoji} {type_label}", "emoji": True}},
            {"type": "section", "text": {"type": "mrkdwn",
                "text": message}},
            {"type": "context", "elements": [{"type": "mrkdwn",
                "text": f"_Set by {reminder.get('creator_name', 'Unknown')}_"}]}
        ]

        if target_type == 'user':
            # Send DM to specific user
            self._send_dm(target_id, blocks)
            self.db.log_reminder_delivery(reminder['id'], target_id, 'success')
            logger.info(f"Sent reminder #{reminder['id']} to user {target_id}")

        elif target_type == 'channel':
            # Send to channel
            try:
                self.slack_client.chat_postMessage(
                    channel=target_id,
                    blocks=blocks,
                    text=f"{emoji} {type_label}: {message[:100]}"
                )
                self.db.log_reminder_delivery(reminder['id'], target_id, 'success')
                logger.info(f"Sent reminder #{reminder['id']} to channel {target_id}")
            except Exception as e:
                logger.error(f"Error sending to channel {target_id}: {e}")
                self.db.log_reminder_delivery(reminder['id'], target_id, 'failed', str(e))

        elif target_type == 'all':
            # Send to all users
            users = self.db.get_all_users()
            for user in users:
                try:
                    self._send_dm(user['slack_id'], blocks)
                    self.db.log_reminder_delivery(reminder['id'], user['slack_id'], 'success')
                except Exception as e:
                    logger.error(f"Error sending to user {user['slack_id']}: {e}")
                    self.db.log_reminder_delivery(reminder['id'], user['slack_id'], 'failed', str(e))
            logger.info(f"Sent reminder #{reminder['id']} to all {len(users)} users")

    def _send_weekly_summary(self):
        """Send weekly summary to all users."""
        try:
            logger.info("Sending weekly summary...")
            users = self.db.get_all_users()

            for user in users:
                tasks = self.db.get_user_tasks(user['id'], include_created=True)
                completed = sum(1 for t in tasks if t['status'] == 'done')
                total = len(tasks)

                # Get projects
                projects = self.db.get_user_projects(user['id'])

                blocks = self._build_weekly_summary_blocks(
                    user['name'], completed, total - completed, len(projects)
                )
                self._send_dm(user['slack_id'], blocks)

            logger.info("Weekly summary sent")
        except Exception as e:
            logger.error(f"Error sending weekly summary: {e}")

    def _send_dm(self, slack_id: str, blocks: list):
        """Send a direct message to a user."""
        try:
            self.slack_client.chat_postMessage(
                channel=slack_id,
                blocks=blocks,
                text="You have a notification"
            )
        except Exception as e:
            logger.error(f"Error sending DM to {slack_id}: {e}")

    def _build_standup_blocks(self, name: str, tasks: list) -> list:
        """Build Slack blocks for daily standup."""
        today = datetime.now().strftime("%A, %B %d")

        blocks = [
            {"type": "header", "text": {"type": "plain_text",
                "text": f"☀️ Good morning, {name.split()[0]}!", "emoji": True}},
            {"type": "section", "text": {"type": "mrkdwn",
                "text": f"*Here's your task summary for {today}:*"}},
            {"type": "divider"}
        ]

        high_priority = [t for t in tasks if t['priority'] == 'high']
        other_tasks = [t for t in tasks if t['priority'] != 'high']

        if high_priority:
            blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": "*🔴 High Priority:*"}})
            for task in high_priority:
                due_text = f" (Due: {task['due_date']})" if task.get('due_date') else ""
                blocks.append({"type": "section", "text": {"type": "mrkdwn",
                    "text": f"• TASK-{task['id']}: {task['title']}{due_text}"}})

        if other_tasks:
            blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": "*📋 Other Tasks:*"}})
            for task in other_tasks[:5]:
                blocks.append({"type": "section", "text": {"type": "mrkdwn",
                    "text": f"• TASK-{task['id']}: {task['title']}"}})

        blocks.append({"type": "context", "elements": [{"type": "mrkdwn",
            "text": "Type 'my tasks' for full details | 'mark task X done' to complete"}]})

        return blocks

    def _build_reminder_blocks(self, tasks: list) -> list:
        """Build Slack blocks for deadline reminder."""
        blocks = [
            {"type": "header", "text": {"type": "plain_text",
                "text": "⏰ Deadline Reminder", "emoji": True}},
            {"type": "section", "text": {"type": "mrkdwn",
                "text": "The following tasks are due soon:"}},
            {"type": "divider"}
        ]

        for task in tasks:
            priority_emoji = {'high': '🔴', 'medium': '🟡', 'low': '🟢'}.get(task['priority'], '⚪')
            blocks.append({"type": "section", "text": {"type": "mrkdwn",
                "text": f"{priority_emoji} *TASK-{task['id']}*: {task['title']}\n"
                       f"Due: {task['due_date']} | Status: {task['status'].replace('_', ' ').title()}"}})

        return blocks

    def _build_weekly_summary_blocks(self, name: str, completed: int,
                                      remaining: int, projects: int) -> list:
        """Build Slack blocks for weekly summary."""
        blocks = [
            {"type": "header", "text": {"type": "plain_text",
                "text": "📊 Weekly Summary", "emoji": True}},
            {"type": "section", "text": {"type": "mrkdwn",
                "text": f"Great work this week, {name.split()[0]}!"}},
            {"type": "divider"},
            {"type": "section", "fields": [
                {"type": "mrkdwn", "text": f"*Tasks Completed:*\n✅ {completed}"},
                {"type": "mrkdwn", "text": f"*Tasks Remaining:*\n📋 {remaining}"},
                {"type": "mrkdwn", "text": f"*Active Projects:*\n📁 {projects}"}
            ]},
            {"type": "context", "elements": [{"type": "mrkdwn",
                "text": "Have a great weekend! 👋"}]}
        ]

        return blocks
