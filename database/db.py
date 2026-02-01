"""Database connection and query management."""

import sqlite3
import logging
from datetime import datetime, date, timedelta
from pathlib import Path
from typing import Optional
from contextlib import contextmanager

logger = logging.getLogger(__name__)


class Database:
    """SQLite database manager with connection pooling."""

    def __init__(self, db_path: str):
        self.db_path = db_path
        self._ensure_directory()

    def _ensure_directory(self):
        """Ensure the database directory exists."""
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def get_connection(self):
        """Context manager for database connections."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception as e:
            conn.rollback()
            logger.error(f"Database error: {e}")
            raise
        finally:
            conn.close()

    def init_schema(self):
        """Initialize database schema from schema.sql."""
        schema_path = Path(__file__).parent / 'schema.sql'
        with open(schema_path, 'r') as f:
            schema = f.read()

        with self.get_connection() as conn:
            conn.executescript(schema)
        logger.info("Database schema initialized")

    # ==================== USER OPERATIONS ====================

    def get_user_by_slack_id(self, slack_id: str) -> Optional[dict]:
        """Get user by Slack ID."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                "SELECT * FROM users WHERE slack_id = ?",
                (slack_id,)
            )
            row = cursor.fetchone()
            return dict(row) if row else None

    def get_user_by_id(self, user_id: int) -> Optional[dict]:
        """Get user by database ID."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                "SELECT * FROM users WHERE id = ?",
                (user_id,)
            )
            row = cursor.fetchone()
            return dict(row) if row else None

    def create_user(self, slack_id: str, name: str, email: str = None,
                    role: str = 'employee', manager_id: int = None,
                    birthday: str = None, department: str = None,
                    onboarding_completed: bool = False) -> int:
        """Create a new user and return their ID."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                """INSERT INTO users (slack_id, name, email, role, manager_id, birthday, department, onboarding_completed)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (slack_id, name, email, role, manager_id, birthday, department, onboarding_completed)
            )
            return cursor.lastrowid

    def start_onboarding(self, slack_id: str, name: str, email: str = None) -> int:
        """Start onboarding for a new user (creates user with step 0)."""
        existing = self.get_user_by_slack_id(slack_id)
        if existing:
            return existing['id']

        with self.get_connection() as conn:
            cursor = conn.execute(
                """INSERT INTO users (slack_id, name, email, onboarding_step, onboarding_completed)
                   VALUES (?, ?, ?, 0, 0)""",
                (slack_id, name, email)
            )
            return cursor.lastrowid

    def update_onboarding_step(self, user_id: int, step: int, **kwargs):
        """Update user's onboarding step and any additional fields."""
        allowed_fields = {'name', 'birthday', 'role', 'department', 'timezone', 'manager_id'}
        updates = {k: v for k, v in kwargs.items() if k in allowed_fields and v is not None}
        updates['onboarding_step'] = step

        set_clause = ', '.join(f"{k} = ?" for k in updates.keys())

        with self.get_connection() as conn:
            conn.execute(
                f"UPDATE users SET {set_clause} WHERE id = ?",
                (*updates.values(), user_id)
            )

    def complete_onboarding(self, user_id: int):
        """Mark user's onboarding as complete."""
        with self.get_connection() as conn:
            conn.execute(
                "UPDATE users SET onboarding_completed = 1, onboarding_step = -1 WHERE id = ?",
                (user_id,)
            )

    def is_onboarding_complete(self, slack_id: str) -> bool:
        """Check if user has completed onboarding."""
        user = self.get_user_by_slack_id(slack_id)
        if not user:
            return False
        return user.get('onboarding_completed', 0) == 1

    def get_onboarding_step(self, slack_id: str) -> int:
        """Get user's current onboarding step (-1 if complete, None if not started)."""
        user = self.get_user_by_slack_id(slack_id)
        if not user:
            return None
        if user.get('onboarding_completed'):
            return -1
        return user.get('onboarding_step', 0)

    def get_all_departments(self) -> list[str]:
        """Get list of unique departments."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                "SELECT DISTINCT department FROM users WHERE department IS NOT NULL ORDER BY department"
            )
            return [row['department'] for row in cursor.fetchall()]

    def get_all_users(self) -> list[dict]:
        """Get all users."""
        with self.get_connection() as conn:
            cursor = conn.execute("SELECT * FROM users")
            return [dict(row) for row in cursor.fetchall()]

    def update_user_birthday(self, user_id: int, birthday: str):
        """Update user's birthday."""
        with self.get_connection() as conn:
            conn.execute(
                "UPDATE users SET birthday = ? WHERE id = ?",
                (birthday, user_id)
            )

    def get_users_with_birthday_today(self) -> list[dict]:
        """Get users whose birthday is today."""
        today = datetime.now().strftime('%m-%d')
        with self.get_connection() as conn:
            cursor = conn.execute(
                """SELECT * FROM users
                   WHERE strftime('%m-%d', birthday) = ?""",
                (today,)
            )
            return [dict(row) for row in cursor.fetchall()]

    def get_upcoming_birthdays(self, days: int = 7) -> list[dict]:
        """Get birthdays in the next N days."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                """SELECT * FROM (
                       SELECT *,
                       CASE
                           WHEN strftime('%m-%d', birthday) >= strftime('%m-%d', 'now')
                           THEN julianday(strftime('%Y', 'now') || '-' || strftime('%m-%d', birthday)) - julianday('now')
                           ELSE julianday(strftime('%Y', 'now', '+1 year') || '-' || strftime('%m-%d', birthday)) - julianday('now')
                       END as days_until
                       FROM users
                       WHERE birthday IS NOT NULL
                   ) WHERE days_until >= 0 AND days_until <= ?
                   ORDER BY days_until""",
                (days,)
            )
            return [dict(row) for row in cursor.fetchall()]

    def search_user_by_name(self, name: str) -> list[dict]:
        """Search users by name (partial match)."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                "SELECT * FROM users WHERE LOWER(name) LIKE LOWER(?)",
                (f"%{name}%",)
            )
            return [dict(row) for row in cursor.fetchall()]

    # ==================== OCCASION OPERATIONS ====================

    def create_occasion(self, name: str, date: str, description: str = None,
                        wish_template: str = None, is_recurring: bool = True) -> int:
        """Create a new occasion."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                """INSERT INTO occasions (name, date, description, wish_template, is_recurring)
                   VALUES (?, ?, ?, ?, ?)""",
                (name, date, description, wish_template, is_recurring)
            )
            return cursor.lastrowid

    def get_occasions_today(self) -> list[dict]:
        """Get occasions for today."""
        today = datetime.now().strftime('%m-%d')
        with self.get_connection() as conn:
            cursor = conn.execute(
                """SELECT * FROM occasions
                   WHERE strftime('%m-%d', date) = ?""",
                (today,)
            )
            return [dict(row) for row in cursor.fetchall()]

    def get_upcoming_occasions(self, days: int = 7) -> list[dict]:
        """Get upcoming occasions in the next N days."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                """SELECT * FROM (
                       SELECT *,
                       CASE
                           WHEN strftime('%m-%d', date) >= strftime('%m-%d', 'now')
                           THEN julianday(strftime('%Y', 'now') || '-' || strftime('%m-%d', date)) - julianday('now')
                           ELSE julianday(strftime('%Y', 'now', '+1 year') || '-' || strftime('%m-%d', date)) - julianday('now')
                       END as days_until
                       FROM occasions
                       WHERE is_recurring = 1
                   ) WHERE days_until >= 0 AND days_until <= ?
                   ORDER BY days_until""",
                (days,)
            )
            return [dict(row) for row in cursor.fetchall()]

    def get_all_occasions(self) -> list[dict]:
        """Get all occasions."""
        with self.get_connection() as conn:
            cursor = conn.execute("SELECT * FROM occasions ORDER BY date")
            return [dict(row) for row in cursor.fetchall()]

    # ==================== BIRTHDAY WISHES ====================

    def log_birthday_wish(self, user_id: int, wished_by: int = None,
                          wish_message: str = None) -> int:
        """Log a birthday wish."""
        year = datetime.now().year
        with self.get_connection() as conn:
            cursor = conn.execute(
                """INSERT INTO birthday_wishes (user_id, wished_by, wish_message, year)
                   VALUES (?, ?, ?, ?)""",
                (user_id, wished_by, wish_message, year)
            )
            return cursor.lastrowid

    def has_been_wished_this_year(self, user_id: int) -> bool:
        """Check if user has been wished this year."""
        year = datetime.now().year
        with self.get_connection() as conn:
            cursor = conn.execute(
                """SELECT COUNT(*) FROM birthday_wishes
                   WHERE user_id = ? AND year = ?""",
                (user_id, year)
            )
            return cursor.fetchone()[0] > 0

    # ==================== PROJECT OPERATIONS ====================

    def create_project(self, name: str, owner_id: int, description: str = None,
                       start_date: str = None, end_date: str = None) -> int:
        """Create a new project."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                """INSERT INTO projects (name, description, owner_id, start_date, end_date)
                   VALUES (?, ?, ?, ?, ?)""",
                (name, description, owner_id, start_date, end_date)
            )
            project_id = cursor.lastrowid

            # Add owner as a member
            conn.execute(
                """INSERT INTO project_members (project_id, user_id, role)
                   VALUES (?, ?, 'owner')""",
                (project_id, owner_id)
            )
            return project_id

    def get_project(self, project_id: int) -> Optional[dict]:
        """Get project by ID."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                """SELECT p.*, u.name as owner_name, u.slack_id as owner_slack_id
                   FROM projects p
                   JOIN users u ON p.owner_id = u.id
                   WHERE p.id = ?""",
                (project_id,)
            )
            row = cursor.fetchone()
            return dict(row) if row else None

    def get_project_by_name(self, name: str) -> Optional[dict]:
        """Get project by name (case-insensitive partial match)."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                """SELECT p.*, u.name as owner_name
                   FROM projects p
                   JOIN users u ON p.owner_id = u.id
                   WHERE LOWER(p.name) LIKE LOWER(?)
                   ORDER BY p.created_at DESC LIMIT 1""",
                (f"%{name}%",)
            )
            row = cursor.fetchone()
            return dict(row) if row else None

    def get_user_projects(self, user_id: int) -> list[dict]:
        """Get projects where user is a member."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                """SELECT p.*, pm.role as member_role, u.name as owner_name,
                   (SELECT COUNT(*) FROM tasks WHERE project_id = p.id) as task_count,
                   (SELECT COUNT(*) FROM tasks WHERE project_id = p.id AND status = 'done') as done_count
                   FROM projects p
                   JOIN project_members pm ON p.id = pm.project_id
                   JOIN users u ON p.owner_id = u.id
                   WHERE pm.user_id = ? AND p.status = 'active'
                   ORDER BY p.updated_at DESC""",
                (user_id,)
            )
            return [dict(row) for row in cursor.fetchall()]

    def get_all_projects(self, status: str = 'active') -> list[dict]:
        """Get all projects with optional status filter."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                """SELECT p.*, u.name as owner_name,
                   (SELECT COUNT(*) FROM tasks WHERE project_id = p.id) as task_count,
                   (SELECT COUNT(*) FROM tasks WHERE project_id = p.id AND status = 'done') as done_count
                   FROM projects p
                   JOIN users u ON p.owner_id = u.id
                   WHERE p.status = ?
                   ORDER BY p.updated_at DESC""",
                (status,)
            )
            return [dict(row) for row in cursor.fetchall()]

    def update_project(self, project_id: int, **kwargs):
        """Update project fields."""
        allowed_fields = {'name', 'description', 'status', 'start_date', 'end_date'}
        updates = {k: v for k, v in kwargs.items() if k in allowed_fields}

        if not updates:
            return

        updates['updated_at'] = datetime.now()
        set_clause = ', '.join(f"{k} = ?" for k in updates.keys())

        with self.get_connection() as conn:
            conn.execute(
                f"UPDATE projects SET {set_clause} WHERE id = ?",
                (*updates.values(), project_id)
            )

    def add_project_member(self, project_id: int, user_id: int, role: str = 'member'):
        """Add a member to a project."""
        with self.get_connection() as conn:
            conn.execute(
                """INSERT OR REPLACE INTO project_members (project_id, user_id, role)
                   VALUES (?, ?, ?)""",
                (project_id, user_id, role)
            )

    def remove_project_member(self, project_id: int, user_id: int):
        """Remove a member from a project."""
        with self.get_connection() as conn:
            conn.execute(
                "DELETE FROM project_members WHERE project_id = ? AND user_id = ?",
                (project_id, user_id)
            )

    def get_project_members(self, project_id: int) -> list[dict]:
        """Get all members of a project."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                """SELECT pm.*, u.name, u.slack_id, u.email
                   FROM project_members pm
                   JOIN users u ON pm.user_id = u.id
                   WHERE pm.project_id = ?
                   ORDER BY pm.role, u.name""",
                (project_id,)
            )
            return [dict(row) for row in cursor.fetchall()]

    def get_project_tasks(self, project_id: int, status: str = None) -> list[dict]:
        """Get all tasks for a project."""
        with self.get_connection() as conn:
            query = """SELECT t.*,
                       creator.name as creator_name,
                       assignee.name as assignee_name, assignee.slack_id as assignee_slack_id
                       FROM tasks t
                       JOIN users creator ON t.created_by = creator.id
                       JOIN users assignee ON t.assigned_to = assignee.id
                       WHERE t.project_id = ?"""
            params = [project_id]

            if status:
                query += " AND t.status = ?"
                params.append(status)

            query += " ORDER BY CASE t.priority WHEN 'high' THEN 1 WHEN 'medium' THEN 2 ELSE 3 END, t.due_date"

            cursor = conn.execute(query, params)
            return [dict(row) for row in cursor.fetchall()]

    def is_project_member(self, project_id: int, user_id: int) -> bool:
        """Check if user is a member of the project."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                "SELECT 1 FROM project_members WHERE project_id = ? AND user_id = ?",
                (project_id, user_id)
            )
            return cursor.fetchone() is not None

    # ==================== TEAM GAMES ====================

    def create_game(self, name: str, game_type: str, description: str = None) -> int:
        """Create a new game."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                """INSERT INTO team_games (name, description, game_type)
                   VALUES (?, ?, ?)""",
                (name, description, game_type)
            )
            return cursor.lastrowid

    def get_active_games(self) -> list[dict]:
        """Get all active games."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                "SELECT * FROM team_games WHERE is_active = 1"
            )
            return [dict(row) for row in cursor.fetchall()]

    def get_random_game(self) -> Optional[dict]:
        """Get a random active game."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                "SELECT * FROM team_games WHERE is_active = 1 ORDER BY RANDOM() LIMIT 1"
            )
            row = cursor.fetchone()
            return dict(row) if row else None

    def create_game_session(self, game_id: int, channel_id: str) -> int:
        """Create a new game session."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                """INSERT INTO game_sessions (game_id, channel_id)
                   VALUES (?, ?)""",
                (game_id, channel_id)
            )
            return cursor.lastrowid

    def update_game_score(self, session_id: int, user_id: int, score: int):
        """Update or create game score for user in session."""
        with self.get_connection() as conn:
            # Check if score exists
            cursor = conn.execute(
                """SELECT id FROM game_scores
                   WHERE session_id = ? AND user_id = ?""",
                (session_id, user_id)
            )
            existing = cursor.fetchone()

            if existing:
                conn.execute(
                    """UPDATE game_scores SET score = score + ?
                       WHERE session_id = ? AND user_id = ?""",
                    (score, session_id, user_id)
                )
            else:
                conn.execute(
                    """INSERT INTO game_scores (session_id, user_id, score)
                       VALUES (?, ?, ?)""",
                    (session_id, user_id, score)
                )

    def get_last_game_session(self) -> Optional[dict]:
        """Get the most recent game session."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                """SELECT gs.*, tg.name as game_name
                   FROM game_sessions gs
                   JOIN team_games tg ON gs.game_id = tg.id
                   ORDER BY gs.started_at DESC LIMIT 1"""
            )
            row = cursor.fetchone()
            return dict(row) if row else None

    def days_since_last_game(self) -> int:
        """Get days since last game session."""
        session = self.get_last_game_session()
        if not session:
            return 999
        started = datetime.strptime(session['started_at'], '%Y-%m-%d %H:%M:%S')
        return (datetime.now() - started).days

    # ==================== TASK OPERATIONS ====================

    def create_task(self, title: str, created_by: int, assigned_to: int,
                    description: str = None, priority: str = 'medium',
                    due_date: str = None, start_date: str = None,
                    estimated_hours: float = None,
                    followup_frequency: str = 'none',
                    project_id: int = None) -> int:
        """Create a new task and return its ID."""
        with self.get_connection() as conn:
            # Calculate next followup date
            next_followup = None
            if followup_frequency == 'daily':
                next_followup = (datetime.now() + timedelta(days=1)).strftime('%Y-%m-%d')
            elif followup_frequency == 'weekly':
                next_followup = (datetime.now() + timedelta(days=7)).strftime('%Y-%m-%d')

            cursor = conn.execute(
                """INSERT INTO tasks (title, description, project_id, created_by, assigned_to,
                   priority, due_date, start_date, estimated_hours,
                   followup_frequency, next_followup_date)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (title, description, project_id, created_by, assigned_to, priority,
                 due_date, start_date, estimated_hours, followup_frequency, next_followup)
            )
            task_id = cursor.lastrowid

            # Log timeline entry
            self._add_timeline_entry(conn, task_id, created_by, 'created',
                                     None, title, f"Task created and assigned")
            return task_id

    def get_task(self, task_id: int) -> Optional[dict]:
        """Get a task by ID with creator and assignee info."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                """SELECT t.*,
                   creator.name as creator_name, creator.slack_id as creator_slack_id,
                   assignee.name as assignee_name, assignee.slack_id as assignee_slack_id
                   FROM tasks t
                   JOIN users creator ON t.created_by = creator.id
                   JOIN users assignee ON t.assigned_to = assignee.id
                   WHERE t.id = ?""",
                (task_id,)
            )
            row = cursor.fetchone()
            return dict(row) if row else None

    def get_user_tasks(self, user_id: int, status: str = None,
                       priority: str = None, include_created: bool = False) -> list[dict]:
        """Get tasks for a user (assigned or created by them)."""
        with self.get_connection() as conn:
            if include_created:
                query = """SELECT t.*,
                           creator.name as creator_name,
                           assignee.name as assignee_name
                           FROM tasks t
                           JOIN users creator ON t.created_by = creator.id
                           JOIN users assignee ON t.assigned_to = assignee.id
                           WHERE (t.assigned_to = ? OR t.created_by = ?)"""
                params = [user_id, user_id]
            else:
                query = """SELECT t.*,
                           creator.name as creator_name,
                           assignee.name as assignee_name
                           FROM tasks t
                           JOIN users creator ON t.created_by = creator.id
                           JOIN users assignee ON t.assigned_to = assignee.id
                           WHERE t.assigned_to = ?"""
                params = [user_id]

            if status:
                query += " AND t.status = ?"
                params.append(status)

            if priority:
                query += " AND t.priority = ?"
                params.append(priority)

            query += " ORDER BY CASE t.priority WHEN 'high' THEN 1 WHEN 'medium' THEN 2 ELSE 3 END, t.due_date"

            cursor = conn.execute(query, params)
            return [dict(row) for row in cursor.fetchall()]

    def get_tasks_created_by(self, user_id: int) -> list[dict]:
        """Get tasks created by a user (assigned to others)."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                """SELECT t.*,
                   assignee.name as assignee_name, assignee.slack_id as assignee_slack_id
                   FROM tasks t
                   JOIN users assignee ON t.assigned_to = assignee.id
                   WHERE t.created_by = ? AND t.assigned_to != ?
                   ORDER BY t.due_date""",
                (user_id, user_id)
            )
            return [dict(row) for row in cursor.fetchall()]

    def update_task_status(self, task_id: int, status: str, user_id: int):
        """Update task status with timeline logging."""
        with self.get_connection() as conn:
            # Get old status
            cursor = conn.execute("SELECT status FROM tasks WHERE id = ?", (task_id,))
            old_status = cursor.fetchone()['status']

            conn.execute(
                """UPDATE tasks SET status = ?, updated_at = ? WHERE id = ?""",
                (status, datetime.now(), task_id)
            )

            self._add_timeline_entry(conn, task_id, user_id, 'status_changed',
                                     old_status, status)

    def assign_task(self, task_id: int, new_assignee_id: int, assigned_by: int):
        """Reassign task to another user."""
        with self.get_connection() as conn:
            # Get old assignee
            cursor = conn.execute("SELECT assigned_to FROM tasks WHERE id = ?", (task_id,))
            old_assignee = cursor.fetchone()['assigned_to']

            conn.execute(
                """UPDATE tasks SET assigned_to = ?, updated_at = ? WHERE id = ?""",
                (new_assignee_id, datetime.now(), task_id)
            )

            # Get names for timeline
            cursor = conn.execute("SELECT name FROM users WHERE id = ?", (old_assignee,))
            old_name = cursor.fetchone()['name']
            cursor = conn.execute("SELECT name FROM users WHERE id = ?", (new_assignee_id,))
            new_name = cursor.fetchone()['name']

            self._add_timeline_entry(conn, task_id, assigned_by, 'assigned',
                                     old_name, new_name)

    def update_task(self, task_id: int, user_id: int, **kwargs):
        """Update task fields with timeline logging."""
        allowed_fields = {'title', 'description', 'status', 'priority', 'due_date',
                          'start_date', 'estimated_hours', 'actual_hours',
                          'followup_frequency', 'next_followup_date'}
        updates = {k: v for k, v in kwargs.items() if k in allowed_fields}

        if not updates:
            return

        updates['updated_at'] = datetime.now()
        set_clause = ', '.join(f"{k} = ?" for k in updates.keys())

        with self.get_connection() as conn:
            conn.execute(
                f"UPDATE tasks SET {set_clause} WHERE id = ?",
                (*updates.values(), task_id)
            )

            # Log timeline for significant changes
            for field, value in kwargs.items():
                if field in ('status', 'priority', 'due_date', 'assigned_to'):
                    self._add_timeline_entry(conn, task_id, user_id,
                                             f'{field}_changed', None, str(value))

    def _add_timeline_entry(self, conn, task_id: int, user_id: int, action: str,
                            old_value: str = None, new_value: str = None,
                            comment: str = None):
        """Add a timeline entry for a task."""
        conn.execute(
            """INSERT INTO task_timeline (task_id, user_id, action, old_value, new_value, comment)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (task_id, user_id, action, old_value, new_value, comment)
        )

    def add_task_comment(self, task_id: int, user_id: int, comment: str):
        """Add a comment to task timeline."""
        with self.get_connection() as conn:
            self._add_timeline_entry(conn, task_id, user_id, 'comment', comment=comment)

    def get_task_timeline(self, task_id: int) -> list[dict]:
        """Get timeline/history for a task."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                """SELECT tt.*, u.name as user_name
                   FROM task_timeline tt
                   JOIN users u ON tt.user_id = u.id
                   WHERE tt.task_id = ?
                   ORDER BY tt.created_at DESC""",
                (task_id,)
            )
            return [dict(row) for row in cursor.fetchall()]

    # ==================== TASK FOLLOWUPS ====================

    def create_followup(self, task_id: int, user_id: int, followup_date: str,
                        message: str = None) -> int:
        """Create a followup for a task."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                """INSERT INTO task_followups (task_id, user_id, followup_date, message)
                   VALUES (?, ?, ?, ?)""",
                (task_id, user_id, followup_date, message)
            )
            return cursor.lastrowid

    def get_pending_followups(self, date: str = None) -> list[dict]:
        """Get pending followups for a date (default today)."""
        if not date:
            date = datetime.now().strftime('%Y-%m-%d')
        with self.get_connection() as conn:
            cursor = conn.execute(
                """SELECT tf.*, t.title as task_title, t.status as task_status,
                   u.name as user_name, u.slack_id as user_slack_id
                   FROM task_followups tf
                   JOIN tasks t ON tf.task_id = t.id
                   JOIN users u ON tf.user_id = u.id
                   WHERE tf.followup_date <= ? AND tf.status = 'pending'
                   ORDER BY tf.followup_date""",
                (date,)
            )
            return [dict(row) for row in cursor.fetchall()]

    def get_tasks_needing_followup(self) -> list[dict]:
        """Get tasks that need followup today."""
        today = datetime.now().strftime('%Y-%m-%d')
        with self.get_connection() as conn:
            cursor = conn.execute(
                """SELECT t.*,
                   assignee.name as assignee_name, assignee.slack_id as assignee_slack_id,
                   creator.name as creator_name, creator.slack_id as creator_slack_id
                   FROM tasks t
                   JOIN users assignee ON t.assigned_to = assignee.id
                   JOIN users creator ON t.created_by = creator.id
                   WHERE t.next_followup_date <= ? AND t.status NOT IN ('done')
                   ORDER BY t.next_followup_date""",
                (today,)
            )
            return [dict(row) for row in cursor.fetchall()]

    def update_followup_status(self, followup_id: int, status: str):
        """Update followup status."""
        with self.get_connection() as conn:
            conn.execute(
                "UPDATE task_followups SET status = ? WHERE id = ?",
                (status, followup_id)
            )

    def update_task_next_followup(self, task_id: int):
        """Update the next followup date based on frequency."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                "SELECT followup_frequency FROM tasks WHERE id = ?",
                (task_id,)
            )
            freq = cursor.fetchone()['followup_frequency']

            next_date = None
            if freq == 'daily':
                next_date = (datetime.now() + timedelta(days=1)).strftime('%Y-%m-%d')
            elif freq == 'weekly':
                next_date = (datetime.now() + timedelta(days=7)).strftime('%Y-%m-%d')

            if next_date:
                conn.execute(
                    "UPDATE tasks SET next_followup_date = ? WHERE id = ?",
                    (next_date, task_id)
                )

    def get_tasks_due_soon(self, days: int = 1) -> list[dict]:
        """Get tasks due within the specified number of days."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                """SELECT t.*,
                   assignee.name as assignee_name, assignee.slack_id as assignee_slack_id
                   FROM tasks t
                   JOIN users assignee ON t.assigned_to = assignee.id
                   WHERE t.due_date <= date('now', '+' || ? || ' days')
                   AND t.status NOT IN ('done')
                   ORDER BY t.due_date""",
                (days,)
            )
            return [dict(row) for row in cursor.fetchall()]

    # ==================== INTERACTION LOGGING ====================

    def log_interaction(self, user_id: int, message: str, agent: str = None,
                        response: str = None):
        """Log a user interaction."""
        if not user_id:
            return
        with self.get_connection() as conn:
            conn.execute(
                """INSERT INTO interactions (user_id, message, agent, response)
                   VALUES (?, ?, ?, ?)""",
                (user_id, message, agent, response)
            )

    # ==================== SEARCH & DISAMBIGUATION ====================

    def _calculate_similarity(self, s1: str, s2: str) -> float:
        """Calculate word-based similarity between two strings (0.0 to 1.0)."""
        s1_lower = s1.lower()
        s2_lower = s2.lower()

        # Exact match
        if s1_lower == s2_lower:
            return 1.0

        # Substring match
        if s1_lower in s2_lower or s2_lower in s1_lower:
            return 0.9

        # Word-based similarity
        words1 = set(s1_lower.split())
        words2 = set(s2_lower.split())

        if not words1 or not words2:
            return 0.0

        # Jaccard similarity of words
        intersection = len(words1 & words2)
        union = len(words1 | words2)

        if union == 0:
            return 0.0

        word_similarity = intersection / union

        # Boost if any word is a partial match
        partial_boost = 0.0
        for w1 in words1:
            for w2 in words2:
                if w1 in w2 or w2 in w1:
                    partial_boost = max(partial_boost, 0.2)

        return min(word_similarity + partial_boost, 1.0)

    def search_projects_by_name(self, name: str, include_fuzzy: bool = True) -> list[dict]:
        """Search projects by name with fuzzy matching support.

        First tries exact/partial LIKE match. If no results and include_fuzzy=True,
        returns similar projects with confidence scores.
        """
        with self.get_connection() as conn:
            # First try exact/partial match
            cursor = conn.execute(
                """SELECT p.*, u.name as owner_name,
                   (SELECT COUNT(*) FROM tasks WHERE project_id = p.id) as task_count,
                   (SELECT COUNT(*) FROM tasks WHERE project_id = p.id AND status = 'done') as done_count
                   FROM projects p
                   JOIN users u ON p.owner_id = u.id
                   WHERE LOWER(p.name) LIKE LOWER(?)
                   ORDER BY p.updated_at DESC""",
                (f"%{name}%",)
            )
            results = [dict(row) for row in cursor.fetchall()]

            if results:
                # Add confidence score of 1.0 for direct matches
                for r in results:
                    r['match_confidence'] = 1.0
                return results

            # No direct match - try fuzzy search if enabled
            if not include_fuzzy:
                return []

            # Get all projects and calculate similarity
            cursor = conn.execute(
                """SELECT p.*, u.name as owner_name,
                   (SELECT COUNT(*) FROM tasks WHERE project_id = p.id) as task_count,
                   (SELECT COUNT(*) FROM tasks WHERE project_id = p.id AND status = 'done') as done_count
                   FROM projects p
                   JOIN users u ON p.owner_id = u.id
                   ORDER BY p.updated_at DESC"""
            )
            all_projects = [dict(row) for row in cursor.fetchall()]

            # Calculate similarity scores
            fuzzy_matches = []
            for project in all_projects:
                similarity = self._calculate_similarity(name, project['name'])
                if similarity >= 0.3:  # Threshold for suggesting
                    project['match_confidence'] = round(similarity, 2)
                    project['is_fuzzy_match'] = True
                    fuzzy_matches.append(project)

            # Sort by similarity (highest first)
            fuzzy_matches.sort(key=lambda x: x['match_confidence'], reverse=True)

            return fuzzy_matches[:3]  # Return top 3 fuzzy matches

    def search_tasks_by_title(self, title: str, project_id: int = None, include_fuzzy: bool = True) -> list[dict]:
        """Search tasks by title with fuzzy matching support."""
        with self.get_connection() as conn:
            # First try exact/partial match
            query = """SELECT t.*,
                       creator.name as creator_name,
                       assignee.name as assignee_name,
                       p.name as project_name
                       FROM tasks t
                       JOIN users creator ON t.created_by = creator.id
                       JOIN users assignee ON t.assigned_to = assignee.id
                       LEFT JOIN projects p ON t.project_id = p.id
                       WHERE LOWER(t.title) LIKE LOWER(?)"""
            params = [f"%{title}%"]

            if project_id:
                query += " AND t.project_id = ?"
                params.append(project_id)

            query += " ORDER BY t.updated_at DESC"

            cursor = conn.execute(query, params)
            results = [dict(row) for row in cursor.fetchall()]

            if results:
                for r in results:
                    r['match_confidence'] = 1.0
                return results

            # No direct match - try fuzzy search
            if not include_fuzzy:
                return []

            # Get all tasks (with optional project filter) and calculate similarity
            fuzzy_query = """SELECT t.*,
                       creator.name as creator_name,
                       assignee.name as assignee_name,
                       p.name as project_name
                       FROM tasks t
                       JOIN users creator ON t.created_by = creator.id
                       JOIN users assignee ON t.assigned_to = assignee.id
                       LEFT JOIN projects p ON t.project_id = p.id"""

            fuzzy_params = []
            if project_id:
                fuzzy_query += " WHERE t.project_id = ?"
                fuzzy_params.append(project_id)

            fuzzy_query += " ORDER BY t.updated_at DESC LIMIT 50"  # Limit for performance

            cursor = conn.execute(fuzzy_query, fuzzy_params)
            all_tasks = [dict(row) for row in cursor.fetchall()]

            fuzzy_matches = []
            for task in all_tasks:
                similarity = self._calculate_similarity(title, task['title'])
                if similarity >= 0.3:
                    task['match_confidence'] = round(similarity, 2)
                    task['is_fuzzy_match'] = True
                    fuzzy_matches.append(task)

            fuzzy_matches.sort(key=lambda x: x['match_confidence'], reverse=True)
            return fuzzy_matches[:5]

    def get_tasks_in_project_by_name(self, project_name: str) -> list[dict]:
        """Get all tasks in a project by project name."""
        project = self.get_project_by_name(project_name)
        if not project:
            return []
        return self.get_project_tasks(project['id'])

    # ==================== PROJECT STATISTICS ====================

    def get_project_stats(self, project_id: int) -> dict:
        """Get detailed project statistics for percentage tracking."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                """SELECT
                   COUNT(*) as total_tasks,
                   SUM(CASE WHEN status = 'todo' THEN 1 ELSE 0 END) as todo_count,
                   SUM(CASE WHEN status = 'in_progress' THEN 1 ELSE 0 END) as in_progress_count,
                   SUM(CASE WHEN status = 'done' THEN 1 ELSE 0 END) as done_count,
                   SUM(CASE WHEN status = 'blocked' THEN 1 ELSE 0 END) as blocked_count,
                   SUM(CASE WHEN priority = 'high' THEN 1 ELSE 0 END) as high_priority_count,
                   SUM(CASE WHEN priority = 'high' AND status != 'done' THEN 1 ELSE 0 END) as high_priority_pending,
                   MIN(due_date) as earliest_due,
                   MAX(due_date) as latest_due,
                   SUM(estimated_hours) as total_estimated_hours,
                   SUM(actual_hours) as total_actual_hours
                   FROM tasks WHERE project_id = ?""",
                (project_id,)
            )
            row = cursor.fetchone()
            return dict(row) if row else {}

    def get_project_completion_estimate(self, project_id: int) -> Optional[str]:
        """Estimate project completion date based on last task due date."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                """SELECT MAX(due_date) as estimated_completion
                   FROM tasks WHERE project_id = ? AND status != 'done'""",
                (project_id,)
            )
            row = cursor.fetchone()
            return row['estimated_completion'] if row and row['estimated_completion'] else None

    # ==================== USER ONBOARDING ====================

    def onboard_user(self, slack_id: str, name: str, email: str = None,
                     role: str = None, manager_id: int = None,
                     birthday: str = None) -> dict:
        """Onboard a new user or update existing user."""
        existing = self.get_user_by_slack_id(slack_id)
        if existing:
            # Update existing user - only update fields that are provided
            updates = []
            params = []

            if name:
                updates.append("name = ?")
                params.append(name)
            if email:
                updates.append("email = ?")
                params.append(email)
            if role:
                updates.append("role = ?")
                params.append(role)
            if manager_id is not None:
                updates.append("manager_id = ?")
                params.append(manager_id)
            if birthday:
                updates.append("birthday = ?")
                params.append(birthday)

            if updates:
                params.append(slack_id)
                with self.get_connection() as conn:
                    conn.execute(
                        f"UPDATE users SET {', '.join(updates)} WHERE slack_id = ?",
                        params
                    )
            return {"id": existing['id'], "action": "updated", "name": name}
        else:
            # New user - default role to employee if not specified
            user_id = self.create_user(slack_id, name, email, role or 'employee', manager_id, birthday)
            return {"id": user_id, "action": "created", "name": name}

    def get_managers(self) -> list[dict]:
        """Get all users who are managers."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                "SELECT * FROM users WHERE role IN ('manager', 'admin') ORDER BY name"
            )
            return [dict(row) for row in cursor.fetchall()]

    # ==================== CHANNEL MANAGEMENT ====================

    def add_bot_channel(self, channel_id: str, channel_name: str,
                       channel_type: str) -> int:
        """Add a channel for bot to post in."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                """INSERT OR REPLACE INTO bot_channels (channel_id, channel_name, channel_type)
                   VALUES (?, ?, ?)""",
                (channel_id, channel_name, channel_type)
            )
            return cursor.lastrowid

    def get_channel_by_type(self, channel_type: str) -> Optional[dict]:
        """Get channel by type (announcements, birthdays, etc.)."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                "SELECT * FROM bot_channels WHERE channel_type = ? AND is_active = 1",
                (channel_type,)
            )
            row = cursor.fetchone()
            return dict(row) if row else None

    def get_all_bot_channels(self) -> list[dict]:
        """Get all bot channels."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                "SELECT * FROM bot_channels WHERE is_active = 1 ORDER BY channel_type"
            )
            return [dict(row) for row in cursor.fetchall()]

    def remove_bot_channel(self, channel_id: str):
        """Deactivate a bot channel."""
        with self.get_connection() as conn:
            conn.execute(
                "UPDATE bot_channels SET is_active = 0 WHERE channel_id = ?",
                (channel_id,)
            )

    # ==================== MESSAGE ROUTING ====================

    def get_routing_rule(self, message_type: str) -> Optional[dict]:
        """Get routing rule for a message type."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                """SELECT * FROM routing_rules
                   WHERE message_type = ? AND is_active = 1""",
                (message_type,)
            )
            row = cursor.fetchone()
            return dict(row) if row else None

    def get_all_routing_rules(self) -> list[dict]:
        """Get all routing rules."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                "SELECT * FROM routing_rules WHERE is_active = 1 ORDER BY priority"
            )
            return [dict(row) for row in cursor.fetchall()]

    def update_routing_rule(self, message_type: str, destination: str,
                           channel_type: str = None):
        """Update a routing rule."""
        with self.get_connection() as conn:
            conn.execute(
                """UPDATE routing_rules SET destination = ?, channel_type = ?
                   WHERE message_type = ?""",
                (destination, channel_type, message_type)
            )

    # ==================== USER PREFERENCES ====================

    def set_user_preference(self, user_id: int, key: str, value: str,
                           learned_from: str = 'explicit', confidence: float = 1.0):
        """Set a user preference."""
        with self.get_connection() as conn:
            conn.execute(
                """INSERT OR REPLACE INTO user_preferences
                   (user_id, preference_key, preference_value, learned_from, confidence, updated_at)
                   VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)""",
                (user_id, key, value, learned_from, confidence)
            )

    def get_user_preference(self, user_id: int, key: str) -> Optional[str]:
        """Get a user preference."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                """SELECT preference_value FROM user_preferences
                   WHERE user_id = ? AND preference_key = ?""",
                (user_id, key)
            )
            row = cursor.fetchone()
            return row['preference_value'] if row else None

    def get_all_user_preferences(self, user_id: int) -> dict:
        """Get all preferences for a user."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                "SELECT preference_key, preference_value FROM user_preferences WHERE user_id = ?",
                (user_id,)
            )
            return {row['preference_key']: row['preference_value'] for row in cursor.fetchall()}

    def learn_preference(self, user_id: int, key: str, value: str, confidence: float = 0.5):
        """Learn/update a preference from user behavior (inferred)."""
        existing = self.get_user_preference(user_id, key)
        if existing:
            # Increase confidence if same value, decrease if different
            with self.get_connection() as conn:
                if existing == value:
                    conn.execute(
                        """UPDATE user_preferences
                           SET confidence = MIN(confidence + 0.1, 1.0), updated_at = CURRENT_TIMESTAMP
                           WHERE user_id = ? AND preference_key = ?""",
                        (user_id, key)
                    )
                else:
                    # New value with low confidence
                    conn.execute(
                        """UPDATE user_preferences
                           SET preference_value = ?, confidence = ?, learned_from = 'inferred',
                               updated_at = CURRENT_TIMESTAMP
                           WHERE user_id = ? AND preference_key = ? AND confidence < ?""",
                        (value, confidence, user_id, key, confidence)
                    )
        else:
            self.set_user_preference(user_id, key, value, 'inferred', confidence)

    # ==================== PROJECT PHASES ====================

    def get_phase_templates(self, template_name: str = 'software') -> list[dict]:
        """Get phase templates for a project type."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                """SELECT * FROM phase_templates
                   WHERE template_name = ? ORDER BY phase_order""",
                (template_name,)
            )
            return [dict(row) for row in cursor.fetchall()]

    def create_project_with_phases(self, name: str, owner_id: int, template: str = 'software',
                                   description: str = None, start_date: str = None,
                                   methodology: str = 'kanban') -> dict:
        """Create a project with phases from a template."""
        with self.get_connection() as conn:
            # Create project
            cursor = conn.execute(
                """INSERT INTO projects (name, description, owner_id, start_date, methodology)
                   VALUES (?, ?, ?, ?, ?)""",
                (name, description, owner_id, start_date or date.today().isoformat(), methodology)
            )
            project_id = cursor.lastrowid

            # Add owner as member
            conn.execute(
                """INSERT INTO project_members (project_id, user_id, role)
                   VALUES (?, ?, 'owner')""",
                (project_id, owner_id)
            )

            # Create phases from template
            templates = self.get_phase_templates(template)
            phase_start = datetime.strptime(start_date, '%Y-%m-%d') if start_date else datetime.now()
            phases = []

            for t in templates:
                phase_end = phase_start + timedelta(days=t['default_duration_days'])
                cursor = conn.execute(
                    """INSERT INTO project_phases
                       (project_id, name, phase_order, start_date, end_date, color)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (project_id, t['phase_name'], t['phase_order'],
                     phase_start.strftime('%Y-%m-%d'), phase_end.strftime('%Y-%m-%d'), t['color'])
                )
                phases.append({
                    'id': cursor.lastrowid,
                    'name': t['phase_name'],
                    'order': t['phase_order'],
                    'start_date': phase_start.strftime('%Y-%m-%d'),
                    'end_date': phase_end.strftime('%Y-%m-%d'),
                    'color': t['color']
                })
                phase_start = phase_end

            # Set first phase as current
            if phases:
                conn.execute(
                    "UPDATE projects SET current_phase_id = ? WHERE id = ?",
                    (phases[0]['id'], project_id)
                )

            # Update project end date
            if phases:
                conn.execute(
                    "UPDATE projects SET end_date = ? WHERE id = ?",
                    (phases[-1]['end_date'], project_id)
                )

            return {
                'project_id': project_id,
                'name': name,
                'phases': phases,
                'end_date': phases[-1]['end_date'] if phases else None
            }

    def get_project_phases(self, project_id: int) -> list[dict]:
        """Get all phases for a project."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                """SELECT pp.*,
                   (SELECT COUNT(*) FROM tasks WHERE phase_id = pp.id) as task_count,
                   (SELECT COUNT(*) FROM tasks WHERE phase_id = pp.id AND status = 'done') as done_count
                   FROM project_phases pp
                   WHERE pp.project_id = ?
                   ORDER BY pp.phase_order""",
                (project_id,)
            )
            return [dict(row) for row in cursor.fetchall()]

    def get_phase(self, phase_id: int) -> Optional[dict]:
        """Get a specific phase."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                "SELECT * FROM project_phases WHERE id = ?", (phase_id,)
            )
            row = cursor.fetchone()
            return dict(row) if row else None

    def update_phase_status(self, phase_id: int, status: str):
        """Update phase status."""
        with self.get_connection() as conn:
            updates = {"status": status}
            if status == 'in_progress':
                updates['actual_start_date'] = date.today().isoformat()
            elif status == 'completed':
                updates['actual_end_date'] = date.today().isoformat()

            set_clause = ', '.join(f"{k} = ?" for k in updates.keys())
            conn.execute(
                f"UPDATE project_phases SET {set_clause} WHERE id = ?",
                (*updates.values(), phase_id)
            )

    def advance_project_phase(self, project_id: int) -> Optional[dict]:
        """Move project to the next phase."""
        phases = self.get_project_phases(project_id)
        current_phase_idx = None

        with self.get_connection() as conn:
            cursor = conn.execute(
                "SELECT current_phase_id FROM projects WHERE id = ?", (project_id,)
            )
            current_phase_id = cursor.fetchone()['current_phase_id']

            for i, phase in enumerate(phases):
                if phase['id'] == current_phase_id:
                    current_phase_idx = i
                    break

            if current_phase_idx is not None and current_phase_idx < len(phases) - 1:
                # Complete current phase
                self.update_phase_status(current_phase_id, 'completed')

                # Start next phase
                next_phase = phases[current_phase_idx + 1]
                self.update_phase_status(next_phase['id'], 'in_progress')

                conn.execute(
                    "UPDATE projects SET current_phase_id = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                    (next_phase['id'], project_id)
                )
                return next_phase

        return None

    def get_tasks_by_phase(self, phase_id: int) -> list[dict]:
        """Get all tasks in a phase."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                """SELECT t.*,
                   creator.name as creator_name,
                   assignee.name as assignee_name
                   FROM tasks t
                   JOIN users creator ON t.created_by = creator.id
                   JOIN users assignee ON t.assigned_to = assignee.id
                   WHERE t.phase_id = ?
                   ORDER BY t.priority DESC, t.due_date""",
                (phase_id,)
            )
            return [dict(row) for row in cursor.fetchall()]

    def add_task_to_phase(self, task_id: int, phase_id: int):
        """Add/move a task to a phase."""
        with self.get_connection() as conn:
            conn.execute(
                "UPDATE tasks SET phase_id = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (phase_id, task_id)
            )

    # ==================== PROJECT KNOWLEDGE ====================

    def add_project_knowledge(self, project_id: int, knowledge_type: str,
                             title: str, content: str, tags: list = None,
                             created_by: int = None) -> int:
        """Add knowledge/learning to a project."""
        import json
        with self.get_connection() as conn:
            cursor = conn.execute(
                """INSERT INTO project_knowledge
                   (project_id, knowledge_type, title, content, tags, created_by)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (project_id, knowledge_type, title, content,
                 json.dumps(tags) if tags else None, created_by)
            )
            return cursor.lastrowid

    def get_project_knowledge(self, project_id: int, knowledge_type: str = None) -> list[dict]:
        """Get knowledge items for a project."""
        import json
        with self.get_connection() as conn:
            if knowledge_type:
                cursor = conn.execute(
                    """SELECT pk.*, u.name as author_name
                       FROM project_knowledge pk
                       LEFT JOIN users u ON pk.created_by = u.id
                       WHERE pk.project_id = ? AND pk.knowledge_type = ?
                       ORDER BY pk.created_at DESC""",
                    (project_id, knowledge_type)
                )
            else:
                cursor = conn.execute(
                    """SELECT pk.*, u.name as author_name
                       FROM project_knowledge pk
                       LEFT JOIN users u ON pk.created_by = u.id
                       WHERE pk.project_id = ?
                       ORDER BY pk.created_at DESC""",
                    (project_id,)
                )
            results = []
            for row in cursor.fetchall():
                item = dict(row)
                if item.get('tags'):
                    item['tags'] = json.loads(item['tags'])
                results.append(item)
            return results

    # ==================== ENHANCED GAMES ====================

    def get_game_questions(self, game_type: str, difficulty: str = None,
                          category: str = None, limit: int = 10) -> list[dict]:
        """Get random questions for a game."""
        import json
        with self.get_connection() as conn:
            query = "SELECT * FROM game_questions WHERE game_type = ?"
            params = [game_type]

            if difficulty:
                query += " AND difficulty = ?"
                params.append(difficulty)
            if category:
                query += " AND category = ?"
                params.append(category)

            query += " ORDER BY RANDOM() LIMIT ?"
            params.append(limit)

            cursor = conn.execute(query, params)
            results = []
            for row in cursor.fetchall():
                item = dict(row)
                if item.get('wrong_answers'):
                    item['wrong_answers'] = json.loads(item['wrong_answers'])
                results.append(item)
            return results

    def get_leaderboard(self, limit: int = 10) -> list[dict]:
        """Get top players from leaderboard."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                """SELECT gl.*, u.name, u.slack_id
                   FROM game_leaderboard gl
                   JOIN users u ON gl.user_id = u.id
                   ORDER BY gl.total_points DESC
                   LIMIT ?""",
                (limit,)
            )
            return [dict(row) for row in cursor.fetchall()]

    def update_leaderboard(self, user_id: int, points: int, won: bool = False):
        """Update user's leaderboard stats."""
        with self.get_connection() as conn:
            # Check if user exists in leaderboard
            cursor = conn.execute(
                "SELECT * FROM game_leaderboard WHERE user_id = ?", (user_id,)
            )
            existing = cursor.fetchone()

            if existing:
                new_streak = existing['current_streak'] + 1 if won else 0
                best_streak = max(existing['best_streak'], new_streak)
                new_rank = self._calculate_rank(existing['total_points'] + points)

                conn.execute(
                    """UPDATE game_leaderboard SET
                       total_games = total_games + 1,
                       games_won = games_won + ?,
                       total_points = total_points + ?,
                       current_streak = ?,
                       best_streak = ?,
                       rank_title = ?,
                       updated_at = CURRENT_TIMESTAMP
                       WHERE user_id = ?""",
                    (1 if won else 0, points, new_streak, best_streak, new_rank, user_id)
                )
            else:
                rank = self._calculate_rank(points)
                conn.execute(
                    """INSERT INTO game_leaderboard
                       (user_id, total_games, games_won, total_points, current_streak, best_streak, rank_title)
                       VALUES (?, 1, ?, ?, ?, ?, ?)""",
                    (user_id, 1 if won else 0, points, 1 if won else 0, 1 if won else 0, rank)
                )

    def _calculate_rank(self, total_points: int) -> str:
        """Calculate rank title based on total points."""
        if total_points >= 10000:
            return "Legend"
        elif total_points >= 5000:
            return "Champion"
        elif total_points >= 2000:
            return "Pro"
        elif total_points >= 500:
            return "Player"
        else:
            return "Rookie"

    def create_game_session(self, game_id: int, channel_id: str,
                           total_rounds: int = 5) -> int:
        """Create a new game session."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                """INSERT INTO game_sessions (game_id, channel_id, total_rounds, status)
                   VALUES (?, ?, ?, 'waiting')""",
                (game_id, channel_id, total_rounds)
            )
            return cursor.lastrowid

    def join_game_session(self, session_id: int, user_id: int, team_name: str = None):
        """Add a player to a game session."""
        with self.get_connection() as conn:
            conn.execute(
                """INSERT OR IGNORE INTO game_scores (session_id, user_id, team_name)
                   VALUES (?, ?, ?)""",
                (session_id, user_id, team_name)
            )

    def get_session_players(self, session_id: int) -> list[dict]:
        """Get all players in a game session."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                """SELECT gs.*, u.name, u.slack_id
                   FROM game_scores gs
                   JOIN users u ON gs.user_id = u.id
                   WHERE gs.session_id = ?
                   ORDER BY gs.score DESC""",
                (session_id,)
            )
            return [dict(row) for row in cursor.fetchall()]

    def add_game_question(self, game_type: str, question: str, correct_answer: str,
                         wrong_answers: list = None, category: str = 'general',
                         difficulty: str = 'medium', points: int = 10) -> int:
        """Add a new question to the pool."""
        import json
        with self.get_connection() as conn:
            cursor = conn.execute(
                """INSERT INTO game_questions
                   (game_type, category, difficulty, question, correct_answer, wrong_answers, points)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (game_type, category, difficulty, question, correct_answer,
                 json.dumps(wrong_answers) if wrong_answers else None, points)
            )
            return cursor.lastrowid

    # ==================== AGENT LEARNING SYSTEM ====================

    def create_skill(self, name: str, description: str, trigger_phrases: list,
                    skill_type: str, instructions: str, taught_by: int = None,
                    example_input: str = None, example_output: str = None,
                    parameters: dict = None, agent: str = 'all') -> int:
        """Create a new learned skill.

        Args:
            name: Unique skill name
            description: What this skill does
            trigger_phrases: List of phrases that trigger this skill
            skill_type: 'workflow', 'response', 'tool', 'shortcut'
            instructions: Natural language instructions for the agent
            taught_by: User ID who taught this skill
            example_input: Example invocation
            example_output: Example response
            parameters: JSON schema of parameters
            agent: Which agent can use this ('hr', 'product', 'all')

        Returns:
            Skill ID
        """
        import json
        with self.get_connection() as conn:
            cursor = conn.execute(
                """INSERT INTO agent_skills
                   (name, description, trigger_phrases, skill_type, instructions,
                    example_input, example_output, parameters, agent, taught_by)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (name, description, json.dumps(trigger_phrases), skill_type,
                 instructions, example_input, example_output,
                 json.dumps(parameters) if parameters else None, agent, taught_by)
            )
            return cursor.lastrowid

    def get_skill(self, skill_id: int = None, name: str = None) -> Optional[dict]:
        """Get a skill by ID or name."""
        import json
        with self.get_connection() as conn:
            if skill_id:
                cursor = conn.execute(
                    "SELECT * FROM agent_skills WHERE id = ? AND is_active = 1",
                    (skill_id,)
                )
            elif name:
                cursor = conn.execute(
                    "SELECT * FROM agent_skills WHERE LOWER(name) = LOWER(?) AND is_active = 1",
                    (name,)
                )
            else:
                return None

            row = cursor.fetchone()
            if row:
                skill = dict(row)
                skill['trigger_phrases'] = json.loads(skill['trigger_phrases'])
                if skill['parameters']:
                    skill['parameters'] = json.loads(skill['parameters'])
                return skill
            return None

    def search_skills(self, query: str, agent: str = None) -> list[dict]:
        """Search for skills matching a query."""
        import json
        with self.get_connection() as conn:
            # Search in name, description, and trigger_phrases
            sql = """SELECT * FROM agent_skills
                     WHERE is_active = 1 AND (
                         LOWER(name) LIKE LOWER(?) OR
                         LOWER(description) LIKE LOWER(?) OR
                         LOWER(trigger_phrases) LIKE LOWER(?)
                     )"""
            params = [f"%{query}%", f"%{query}%", f"%{query}%"]

            if agent:
                sql += " AND (agent = ? OR agent = 'all')"
                params.append(agent)

            sql += " ORDER BY usage_count DESC LIMIT 10"

            cursor = conn.execute(sql, params)
            skills = []
            for row in cursor.fetchall():
                skill = dict(row)
                skill['trigger_phrases'] = json.loads(skill['trigger_phrases'])
                if skill['parameters']:
                    skill['parameters'] = json.loads(skill['parameters'])
                skills.append(skill)
            return skills

    def find_matching_skill(self, message: str, agent: str = None) -> Optional[dict]:
        """Find a skill that matches the given message."""
        import json
        with self.get_connection() as conn:
            cursor = conn.execute(
                "SELECT * FROM agent_skills WHERE is_active = 1"
            )
            message_lower = message.lower()

            best_match = None
            best_score = 0

            for row in cursor.fetchall():
                skill = dict(row)
                triggers = json.loads(skill['trigger_phrases'])

                # Check if any trigger phrase matches
                for trigger in triggers:
                    trigger_lower = trigger.lower()
                    if trigger_lower in message_lower:
                        # Calculate match score
                        score = len(trigger_lower) / len(message_lower)
                        if score > best_score:
                            # Check agent compatibility
                            if agent is None or skill['agent'] == 'all' or skill['agent'] == agent:
                                best_score = score
                                skill['trigger_phrases'] = triggers
                                if skill['parameters']:
                                    skill['parameters'] = json.loads(skill['parameters'])
                                best_match = skill

            return best_match if best_score > 0.2 else None

    def get_all_skills(self, agent: str = None, active_only: bool = True) -> list[dict]:
        """Get all skills, optionally filtered by agent."""
        import json
        with self.get_connection() as conn:
            sql = "SELECT * FROM agent_skills"
            params = []

            conditions = []
            if active_only:
                conditions.append("is_active = 1")
            if agent:
                conditions.append("(agent = ? OR agent = 'all')")
                params.append(agent)

            if conditions:
                sql += " WHERE " + " AND ".join(conditions)

            sql += " ORDER BY usage_count DESC"

            cursor = conn.execute(sql, params)
            skills = []
            for row in cursor.fetchall():
                skill = dict(row)
                skill['trigger_phrases'] = json.loads(skill['trigger_phrases'])
                if skill['parameters']:
                    skill['parameters'] = json.loads(skill['parameters'])
                skills.append(skill)
            return skills

    def update_skill_usage(self, skill_id: int, was_successful: bool = True):
        """Update skill usage statistics."""
        with self.get_connection() as conn:
            if was_successful:
                conn.execute(
                    """UPDATE agent_skills
                       SET usage_count = usage_count + 1,
                           success_count = success_count + 1,
                           updated_at = CURRENT_TIMESTAMP
                       WHERE id = ?""",
                    (skill_id,)
                )
            else:
                conn.execute(
                    """UPDATE agent_skills
                       SET usage_count = usage_count + 1,
                           updated_at = CURRENT_TIMESTAMP
                       WHERE id = ?""",
                    (skill_id,)
                )

    def delete_skill(self, skill_id: int):
        """Soft delete a skill."""
        with self.get_connection() as conn:
            conn.execute(
                "UPDATE agent_skills SET is_active = 0, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (skill_id,)
            )

    def log_skill_execution(self, skill_id: int, user_id: int, input_text: str,
                           output_text: str, was_successful: bool,
                           execution_time_ms: int = None, error_message: str = None) -> int:
        """Log a skill execution."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                """INSERT INTO skill_execution_log
                   (skill_id, user_id, input_text, output_text, was_successful,
                    execution_time_ms, error_message)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (skill_id, user_id, input_text, output_text, was_successful,
                 execution_time_ms, error_message)
            )
            return cursor.lastrowid

    # ==================== EXPERIENCE LEARNING ====================

    def record_experience(self, pattern_type: str, user_message: str,
                         agent_response: str, agent: str = None,
                         intent: str = None, outcome: str = 'neutral',
                         user_feedback: str = None, context: dict = None,
                         learned_action: str = None, user_id: int = None,
                         confidence: float = 0.5) -> int:
        """Record a learning experience from an interaction.

        Args:
            pattern_type: 'success', 'failure', 'preference', 'correction'
            user_message: What the user said
            agent_response: How the agent responded
            agent: Which agent handled this
            intent: Detected intent
            outcome: 'positive', 'negative', 'neutral'
            user_feedback: Any feedback from user
            context: Additional context data
            learned_action: What to do differently
            user_id: User involved
            confidence: Confidence in this learning (0-1)

        Returns:
            Experience ID
        """
        import json
        with self.get_connection() as conn:
            cursor = conn.execute(
                """INSERT INTO agent_experiences
                   (pattern_type, user_message, agent_response, agent, intent,
                    outcome, user_feedback, context, learned_action, user_id, confidence)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (pattern_type, user_message, agent_response, agent, intent,
                 outcome, user_feedback, json.dumps(context) if context else None,
                 learned_action, user_id, confidence)
            )
            return cursor.lastrowid

    def find_similar_experiences(self, message: str, agent: str = None,
                                 outcome: str = None, limit: int = 5) -> list[dict]:
        """Find experiences similar to the given message."""
        import json
        with self.get_connection() as conn:
            # Use word-based similarity
            words = set(message.lower().split())

            sql = "SELECT * FROM agent_experiences WHERE confidence >= 0.5"
            params = []

            if agent:
                sql += " AND (agent = ? OR agent IS NULL)"
                params.append(agent)

            if outcome:
                sql += " AND outcome = ?"
                params.append(outcome)

            sql += " ORDER BY created_at DESC LIMIT 100"

            cursor = conn.execute(sql, params)

            # Score by word overlap
            scored = []
            for row in cursor.fetchall():
                exp = dict(row)
                exp_words = set(exp['user_message'].lower().split())
                overlap = len(words & exp_words)
                if overlap > 0:
                    score = overlap / max(len(words), len(exp_words))
                    exp['similarity_score'] = score
                    if exp['context']:
                        exp['context'] = json.loads(exp['context'])
                    scored.append(exp)

            # Sort by similarity and return top matches
            scored.sort(key=lambda x: x['similarity_score'], reverse=True)
            return scored[:limit]

    def get_successful_patterns(self, agent: str = None, limit: int = 20) -> list[dict]:
        """Get successful interaction patterns for learning."""
        import json
        with self.get_connection() as conn:
            sql = """SELECT * FROM agent_experiences
                     WHERE outcome = 'positive' AND confidence >= 0.6"""
            params = []

            if agent:
                sql += " AND (agent = ? OR agent IS NULL)"
                params.append(agent)

            sql += " ORDER BY times_applied DESC, confidence DESC LIMIT ?"
            params.append(limit)

            cursor = conn.execute(sql, params)
            experiences = []
            for row in cursor.fetchall():
                exp = dict(row)
                if exp['context']:
                    exp['context'] = json.loads(exp['context'])
                experiences.append(exp)
            return experiences

    def update_experience_confidence(self, experience_id: int, new_confidence: float,
                                     increment_applied: bool = False):
        """Update confidence score for an experience."""
        with self.get_connection() as conn:
            if increment_applied:
                conn.execute(
                    """UPDATE agent_experiences
                       SET confidence = ?, times_applied = times_applied + 1
                       WHERE id = ?""",
                    (new_confidence, experience_id)
                )
            else:
                conn.execute(
                    "UPDATE agent_experiences SET confidence = ? WHERE id = ?",
                    (new_confidence, experience_id)
                )

    # ==================== FEEDBACK COLLECTION ====================

    def record_feedback(self, user_id: int, message_text: str, response_text: str,
                       agent: str = None, rating: int = None,
                       feedback_type: str = None, feedback_text: str = None,
                       correction_text: str = None) -> int:
        """Record user feedback on a response.

        Args:
            user_id: User providing feedback
            message_text: Original user message
            response_text: Agent's response
            agent: Which agent responded
            rating: 1-5 rating
            feedback_type: 'helpful', 'not_helpful', 'incorrect', 'suggestion'
            feedback_text: Detailed feedback
            correction_text: What the correct response should have been

        Returns:
            Feedback ID
        """
        with self.get_connection() as conn:
            cursor = conn.execute(
                """INSERT INTO agent_feedback
                   (user_id, message_text, response_text, agent, rating,
                    feedback_type, feedback_text, was_corrected, correction_text)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (user_id, message_text, response_text, agent, rating,
                 feedback_type, feedback_text, correction_text is not None, correction_text)
            )

            # If this was a correction, create a learning experience
            if correction_text:
                self.record_experience(
                    pattern_type='correction',
                    user_message=message_text,
                    agent_response=correction_text,  # The CORRECT response
                    agent=agent,
                    outcome='positive',
                    user_feedback=feedback_text,
                    learned_action=f"User corrected: original response was wrong. Use this instead.",
                    user_id=user_id,
                    confidence=0.9  # High confidence for user corrections
                )

            return cursor.lastrowid

    def get_feedback_stats(self, agent: str = None, days: int = 30) -> dict:
        """Get feedback statistics for analysis."""
        with self.get_connection() as conn:
            sql = """SELECT
                     COUNT(*) as total_feedback,
                     AVG(rating) as avg_rating,
                     SUM(CASE WHEN feedback_type = 'helpful' THEN 1 ELSE 0 END) as helpful_count,
                     SUM(CASE WHEN feedback_type = 'not_helpful' THEN 1 ELSE 0 END) as not_helpful_count,
                     SUM(CASE WHEN feedback_type = 'incorrect' THEN 1 ELSE 0 END) as incorrect_count,
                     SUM(CASE WHEN was_corrected = 1 THEN 1 ELSE 0 END) as corrections_count
                     FROM agent_feedback
                     WHERE created_at >= datetime('now', ?)"""
            params = [f"-{days} days"]

            if agent:
                sql += " AND agent = ?"
                params.append(agent)

            cursor = conn.execute(sql, params)
            row = cursor.fetchone()
            return dict(row) if row else {}

    # ==================== SCHEDULED REMINDERS (The Flash) ====================

    def create_reminder(self, created_by: int, message: str, scheduled_time: str,
                       target_type: str = 'user', target_id: str = None,
                       reminder_type: str = 'reminder', timezone: str = 'UTC',
                       recurrence_pattern: str = None, recurrence_end_date: str = None,
                       metadata: dict = None) -> int:
        """Create a new scheduled reminder.

        Args:
            created_by: User ID of creator
            message: Reminder message
            scheduled_time: When to send (ISO format datetime)
            target_type: 'user', 'channel', or 'all'
            target_id: Slack user ID or channel ID
            reminder_type: 'reminder', 'alarm', 'standup', 'recurring'
            timezone: User's timezone
            recurrence_pattern: 'daily', 'weekly', 'weekdays', 'monthly', or None
            recurrence_end_date: When recurring reminders end
            metadata: Additional JSON data

        Returns:
            Reminder ID
        """
        import json
        with self.get_connection() as conn:
            cursor = conn.execute(
                """INSERT INTO scheduled_reminders
                   (created_by, target_type, target_id, message, reminder_type,
                    scheduled_time, timezone, recurrence_pattern, recurrence_end_date, metadata)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (created_by, target_type, target_id, message, reminder_type,
                 scheduled_time, timezone, recurrence_pattern, recurrence_end_date,
                 json.dumps(metadata) if metadata else None)
            )
            return cursor.lastrowid

    def get_reminder(self, reminder_id: int) -> Optional[dict]:
        """Get a reminder by ID."""
        import json
        with self.get_connection() as conn:
            cursor = conn.execute(
                """SELECT sr.*, u.name as creator_name, u.slack_id as creator_slack_id
                   FROM scheduled_reminders sr
                   JOIN users u ON sr.created_by = u.id
                   WHERE sr.id = ?""",
                (reminder_id,)
            )
            row = cursor.fetchone()
            if row:
                reminder = dict(row)
                if reminder.get('metadata'):
                    reminder['metadata'] = json.loads(reminder['metadata'])
                return reminder
            return None

    def get_pending_reminders(self, before_time: str = None) -> list[dict]:
        """Get all pending reminders that should be sent.

        Args:
            before_time: Get reminders scheduled before this time (ISO format)
                        Defaults to current time

        Returns:
            List of pending reminders
        """
        import json
        if not before_time:
            before_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

        with self.get_connection() as conn:
            cursor = conn.execute(
                """SELECT sr.*, u.name as creator_name, u.slack_id as creator_slack_id
                   FROM scheduled_reminders sr
                   JOIN users u ON sr.created_by = u.id
                   WHERE sr.status = 'pending'
                   AND sr.scheduled_time <= ?
                   ORDER BY sr.scheduled_time""",
                (before_time,)
            )
            reminders = []
            for row in cursor.fetchall():
                reminder = dict(row)
                if reminder.get('metadata'):
                    reminder['metadata'] = json.loads(reminder['metadata'])
                reminders.append(reminder)
            return reminders

    def get_user_reminders(self, user_id: int, include_past: bool = False) -> list[dict]:
        """Get all reminders created by a user.

        Args:
            user_id: User ID
            include_past: Include already-sent reminders

        Returns:
            List of reminders
        """
        import json
        with self.get_connection() as conn:
            if include_past:
                cursor = conn.execute(
                    """SELECT * FROM scheduled_reminders
                       WHERE created_by = ?
                       ORDER BY scheduled_time DESC""",
                    (user_id,)
                )
            else:
                cursor = conn.execute(
                    """SELECT * FROM scheduled_reminders
                       WHERE created_by = ? AND status IN ('pending')
                       ORDER BY scheduled_time""",
                    (user_id,)
                )
            reminders = []
            for row in cursor.fetchall():
                reminder = dict(row)
                if reminder.get('metadata'):
                    reminder['metadata'] = json.loads(reminder['metadata'])
                reminders.append(reminder)
            return reminders

    def update_reminder_status(self, reminder_id: int, status: str):
        """Update reminder status."""
        with self.get_connection() as conn:
            updates = {'status': status, 'updated_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
            if status == 'sent':
                updates['last_sent_at'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

            set_clause = ', '.join(f"{k} = ?" for k in updates.keys())
            conn.execute(
                f"UPDATE scheduled_reminders SET {set_clause}, send_count = send_count + 1 WHERE id = ?",
                (*updates.values(), reminder_id)
            )

    def cancel_reminder(self, reminder_id: int, user_id: int) -> bool:
        """Cancel a reminder (only by creator).

        Returns:
            True if cancelled, False if not authorized
        """
        with self.get_connection() as conn:
            # Check ownership
            cursor = conn.execute(
                "SELECT created_by FROM scheduled_reminders WHERE id = ?",
                (reminder_id,)
            )
            row = cursor.fetchone()
            if not row or row['created_by'] != user_id:
                return False

            conn.execute(
                """UPDATE scheduled_reminders
                   SET status = 'cancelled', updated_at = ?
                   WHERE id = ?""",
                (datetime.now().strftime('%Y-%m-%d %H:%M:%S'), reminder_id)
            )
            return True

    def reschedule_recurring_reminder(self, reminder_id: int):
        """Reschedule a recurring reminder for its next occurrence."""
        reminder = self.get_reminder(reminder_id)
        if not reminder or not reminder.get('recurrence_pattern'):
            return None

        pattern = reminder['recurrence_pattern']
        current_time = datetime.strptime(reminder['scheduled_time'], '%Y-%m-%d %H:%M:%S')

        # Calculate next occurrence
        if pattern == 'daily':
            next_time = current_time + timedelta(days=1)
        elif pattern == 'weekly':
            next_time = current_time + timedelta(weeks=1)
        elif pattern == 'weekdays':
            next_time = current_time + timedelta(days=1)
            # Skip weekends
            while next_time.weekday() >= 5:  # Saturday = 5, Sunday = 6
                next_time += timedelta(days=1)
        elif pattern == 'monthly':
            # Add one month (approximate)
            next_time = current_time + timedelta(days=30)
        else:
            return None

        # Check if past end date
        if reminder.get('recurrence_end_date'):
            end_date = datetime.strptime(reminder['recurrence_end_date'], '%Y-%m-%d')
            if next_time.date() > end_date.date():
                return None

        # Update scheduled time and reset status
        with self.get_connection() as conn:
            conn.execute(
                """UPDATE scheduled_reminders
                   SET scheduled_time = ?, status = 'pending', updated_at = ?
                   WHERE id = ?""",
                (next_time.strftime('%Y-%m-%d %H:%M:%S'),
                 datetime.now().strftime('%Y-%m-%d %H:%M:%S'), reminder_id)
            )
            return next_time.strftime('%Y-%m-%d %H:%M:%S')

    def log_reminder_delivery(self, reminder_id: int, delivered_to: str,
                             status: str = 'success', error_message: str = None):
        """Log a reminder delivery attempt."""
        with self.get_connection() as conn:
            conn.execute(
                """INSERT INTO reminder_delivery_log
                   (reminder_id, delivered_to, delivery_status, error_message)
                   VALUES (?, ?, ?, ?)""",
                (reminder_id, delivered_to, status, error_message)
            )

    def get_reminders_for_target(self, target_type: str, target_id: str = None,
                                 status: str = 'pending') -> list[dict]:
        """Get reminders for a specific target (user or channel)."""
        import json
        with self.get_connection() as conn:
            if target_id:
                cursor = conn.execute(
                    """SELECT sr.*, u.name as creator_name
                       FROM scheduled_reminders sr
                       JOIN users u ON sr.created_by = u.id
                       WHERE sr.target_type = ? AND sr.target_id = ? AND sr.status = ?
                       ORDER BY sr.scheduled_time""",
                    (target_type, target_id, status)
                )
            else:
                cursor = conn.execute(
                    """SELECT sr.*, u.name as creator_name
                       FROM scheduled_reminders sr
                       JOIN users u ON sr.created_by = u.id
                       WHERE sr.target_type = ? AND sr.status = ?
                       ORDER BY sr.scheduled_time""",
                    (target_type, status)
                )
            reminders = []
            for row in cursor.fetchall():
                reminder = dict(row)
                if reminder.get('metadata'):
                    reminder['metadata'] = json.loads(reminder['metadata'])
                reminders.append(reminder)
            return reminders

    def get_upcoming_reminders(self, hours: int = 24) -> list[dict]:
        """Get reminders scheduled within the next N hours."""
        import json
        future_time = (datetime.now() + timedelta(hours=hours)).strftime('%Y-%m-%d %H:%M:%S')
        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

        with self.get_connection() as conn:
            cursor = conn.execute(
                """SELECT sr.*, u.name as creator_name, u.slack_id as creator_slack_id
                   FROM scheduled_reminders sr
                   JOIN users u ON sr.created_by = u.id
                   WHERE sr.status = 'pending'
                   AND sr.scheduled_time >= ?
                   AND sr.scheduled_time <= ?
                   ORDER BY sr.scheduled_time""",
                (now, future_time)
            )
            reminders = []
            for row in cursor.fetchall():
                reminder = dict(row)
                if reminder.get('metadata'):
                    reminder['metadata'] = json.loads(reminder['metadata'])
                reminders.append(reminder)
            return reminders

    # ==================== CUSTOM AGENTS ====================

    def create_custom_agent(self, name: str, display_name: str, description: str,
                           system_prompt: str, routing_keywords: list,
                           routing_description: str = None,
                           tool_categories: list = None, custom_tools: list = None,
                           icon: str = '🤖', can_handoff_to: list = None,
                           created_by: int = None) -> int:
        """Create a new custom agent.

        Args:
            name: Internal unique name (lowercase, no spaces)
            display_name: Display name for the agent
            description: What this agent does
            system_prompt: The agent's system prompt/personality
            routing_keywords: List of keywords that route to this agent
            routing_description: Human-readable description for supervisor
            tool_categories: List of tool categories: 'hr', 'product', 'scheduler', 'learning'
            custom_tools: List of custom tool names
            icon: Emoji icon
            can_handoff_to: List of agent names this can hand off to
            created_by: User ID of creator

        Returns:
            Agent ID
        """
        import json
        with self.get_connection() as conn:
            cursor = conn.execute(
                """INSERT INTO custom_agents
                   (name, display_name, description, system_prompt, routing_keywords,
                    routing_description, tool_categories, custom_tools, icon,
                    can_handoff_to, created_by)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (name.lower().replace(' ', '_'),
                 display_name,
                 description,
                 system_prompt,
                 json.dumps(routing_keywords),
                 routing_description or f"Route to {display_name} for: {', '.join(routing_keywords[:3])}",
                 json.dumps(tool_categories or ['learning']),
                 json.dumps(custom_tools) if custom_tools else None,
                 icon,
                 json.dumps(can_handoff_to) if can_handoff_to else None,
                 created_by)
            )
            return cursor.lastrowid

    def get_custom_agent(self, agent_id: int = None, name: str = None) -> Optional[dict]:
        """Get a custom agent by ID or name."""
        import json
        with self.get_connection() as conn:
            if agent_id:
                cursor = conn.execute(
                    "SELECT * FROM custom_agents WHERE id = ?", (agent_id,)
                )
            elif name:
                cursor = conn.execute(
                    "SELECT * FROM custom_agents WHERE LOWER(name) = LOWER(?)", (name,)
                )
            else:
                return None

            row = cursor.fetchone()
            if row:
                agent = dict(row)
                agent['routing_keywords'] = json.loads(agent['routing_keywords'])
                agent['tool_categories'] = json.loads(agent['tool_categories'])
                if agent.get('custom_tools'):
                    agent['custom_tools'] = json.loads(agent['custom_tools'])
                if agent.get('can_handoff_to'):
                    agent['can_handoff_to'] = json.loads(agent['can_handoff_to'])
                return agent
            return None

    def get_all_custom_agents(self, include_system: bool = False,
                              active_only: bool = True) -> list[dict]:
        """Get all custom agents."""
        import json
        with self.get_connection() as conn:
            conditions = []
            if active_only:
                conditions.append("is_active = 1")
            if not include_system:
                conditions.append("is_system = 0")

            sql = "SELECT * FROM custom_agents"
            if conditions:
                sql += " WHERE " + " AND ".join(conditions)
            sql += " ORDER BY display_name"

            cursor = conn.execute(sql)
            agents = []
            for row in cursor.fetchall():
                agent = dict(row)
                agent['routing_keywords'] = json.loads(agent['routing_keywords'])
                agent['tool_categories'] = json.loads(agent['tool_categories'])
                if agent.get('custom_tools'):
                    agent['custom_tools'] = json.loads(agent['custom_tools'])
                if agent.get('can_handoff_to'):
                    agent['can_handoff_to'] = json.loads(agent['can_handoff_to'])
                agents.append(agent)
            return agents

    def update_custom_agent(self, agent_id: int, **kwargs) -> bool:
        """Update a custom agent's fields."""
        import json
        allowed_fields = {'display_name', 'description', 'system_prompt',
                         'routing_keywords', 'routing_description', 'tool_categories',
                         'custom_tools', 'icon', 'can_handoff_to', 'is_active'}

        updates = {}
        for k, v in kwargs.items():
            if k in allowed_fields:
                if isinstance(v, (list, dict)):
                    updates[k] = json.dumps(v)
                else:
                    updates[k] = v

        if not updates:
            return False

        updates['updated_at'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        set_clause = ', '.join(f"{k} = ?" for k in updates.keys())

        with self.get_connection() as conn:
            conn.execute(
                f"UPDATE custom_agents SET {set_clause} WHERE id = ? AND is_system = 0",
                (*updates.values(), agent_id)
            )
            return True

    def delete_custom_agent(self, agent_id: int) -> bool:
        """Soft delete a custom agent (not system agents)."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                """UPDATE custom_agents SET is_active = 0, updated_at = ?
                   WHERE id = ? AND is_system = 0""",
                (datetime.now().strftime('%Y-%m-%d %H:%M:%S'), agent_id)
            )
            return cursor.rowcount > 0

    def find_agent_for_message(self, message: str) -> Optional[dict]:
        """Find a custom agent that matches the message keywords."""
        import json
        message_lower = message.lower()
        agents = self.get_all_custom_agents(include_system=False, active_only=True)

        best_match = None
        best_score = 0

        for agent in agents:
            keywords = agent.get('routing_keywords', [])
            score = 0
            for keyword in keywords:
                if keyword.lower() in message_lower:
                    # Weight by keyword length (longer = more specific)
                    score += len(keyword)

            if score > best_score:
                best_score = score
                best_match = agent

        return best_match if best_score > 0 else None

    def get_agent_routing_info(self) -> list[dict]:
        """Get routing info for all active agents (for supervisor prompt)."""
        agents = self.get_all_custom_agents(include_system=False, active_only=True)
        return [
            {
                'name': a['name'],
                'display_name': a['display_name'],
                'description': a['routing_description'] or a['description'],
                'keywords': a['routing_keywords']
            }
            for a in agents
        ]

    def log_agent_interaction(self, agent_name: str, user_id: int, user_message: str,
                             agent_response: str = None, tools_used: list = None,
                             success: bool = True, response_time_ms: int = None):
        """Log an agent interaction for analytics."""
        import json
        with self.get_connection() as conn:
            conn.execute(
                """INSERT INTO agent_interactions
                   (agent_name, user_id, user_message, agent_response, tools_used,
                    success, response_time_ms)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (agent_name, user_id, user_message, agent_response,
                 json.dumps(tools_used) if tools_used else None, success, response_time_ms)
            )

    # ==================== AGENT TOOLS ====================

    def create_agent_tool(self, name: str, description: str, implementation: str,
                         parameters: dict = None, agent_id: int = None,
                         created_by: int = None) -> int:
        """Create a custom tool for an agent."""
        import json
        with self.get_connection() as conn:
            cursor = conn.execute(
                """INSERT INTO agent_tools
                   (name, description, parameters, implementation, agent_id, created_by)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (name, description, json.dumps(parameters) if parameters else None,
                 implementation, agent_id, created_by)
            )
            return cursor.lastrowid

    def get_agent_tools(self, agent_id: int = None) -> list[dict]:
        """Get tools for an agent (or all tools if agent_id is None)."""
        import json
        with self.get_connection() as conn:
            if agent_id:
                cursor = conn.execute(
                    """SELECT * FROM agent_tools
                       WHERE (agent_id = ? OR agent_id IS NULL) AND is_active = 1""",
                    (agent_id,)
                )
            else:
                cursor = conn.execute(
                    "SELECT * FROM agent_tools WHERE is_active = 1"
                )

            tools = []
            for row in cursor.fetchall():
                tool = dict(row)
                if tool.get('parameters'):
                    tool['parameters'] = json.loads(tool['parameters'])
                tools.append(tool)
            return tools
