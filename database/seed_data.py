"""Sample data loader for development and testing."""

import logging
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)

# Sample users - Replace slack_id with real Slack IDs
SAMPLE_USERS = [
    {
        "slack_id": "U026Y6BAGQ4",
        "name": "Chintan Diwakar",
        "email": "chintan@stylabs.com",
        "role": "manager",
        "manager_id": None,
        "birthday": "1995-06-15"
    },
    {
        "slack_id": "U02MANAGER",
        "name": "Sarah Manager",
        "email": "sarah@company.com",
        "role": "manager",
        "manager_id": None,
        "birthday": "1990-03-22"
    },
    {
        "slack_id": "U03EMPLOYEE",
        "name": "Rahul Kumar",
        "email": "rahul@company.com",
        "role": "employee",
        "manager_id": 1,
        "birthday": "1998-11-08"
    }
]

# Indian occasions/festivals
INDIAN_OCCASIONS = [
    {"name": "Republic Day", "date": "2026-01-26", "description": "National holiday celebrating the constitution",
     "wish_template": "Happy Republic Day! Jai Hind! 🇮🇳"},
    {"name": "Holi", "date": "2026-03-14", "description": "Festival of Colors",
     "wish_template": "Wishing you a colorful and joyful Holi! 🎨🌈"},
    {"name": "Independence Day", "date": "2026-08-15", "description": "National Independence Day",
     "wish_template": "Happy Independence Day! Jai Hind! 🇮🇳🎉"},
    {"name": "Ganesh Chaturthi", "date": "2026-08-27", "description": "Festival celebrating Lord Ganesha",
     "wish_template": "Happy Ganesh Chaturthi! Ganpati Bappa Morya! 🙏"},
    {"name": "Dussehra", "date": "2026-10-02", "description": "Victory of good over evil",
     "wish_template": "Happy Dussehra! May good always triumph over evil! ✨"},
    {"name": "Diwali", "date": "2026-10-20", "description": "Festival of Lights",
     "wish_template": "Happy Diwali! May this festival of lights bring joy and prosperity! 🪔✨"},
    {"name": "Christmas", "date": "2026-12-25", "description": "Christmas Day",
     "wish_template": "Merry Christmas! Wishing you joy and happiness! 🎄🎅"},
    {"name": "New Year", "date": "2026-01-01", "description": "New Year's Day",
     "wish_template": "Happy New Year! Wishing you a wonderful year ahead! 🎉🥳"},
]

# Team games
TEAM_GAMES = [
    {"name": "Trivia Tuesday", "game_type": "trivia",
     "description": "Fun trivia questions about tech, movies, and general knowledge"},
    {"name": "Would You Rather", "game_type": "would_you_rather",
     "description": "Fun choices between two scenarios"},
    {"name": "Emoji Guessing", "game_type": "word_game",
     "description": "Guess the movie/phrase from emojis"},
    {"name": "Quick Poll", "game_type": "poll",
     "description": "Fun team polls and opinions"},
    {"name": "Two Truths One Lie", "game_type": "quiz",
     "description": "Guess which statement is the lie"},
]

# Sample projects
def get_sample_projects():
    return [
        {
            "name": "Website Redesign",
            "description": "Complete redesign of company website with modern UI/UX",
            "owner_id": 1,
            "start_date": datetime.now().strftime('%Y-%m-%d'),
            "end_date": (datetime.now() + timedelta(days=60)).strftime('%Y-%m-%d')
        },
        {
            "name": "Mobile App MVP",
            "description": "Develop MVP for the mobile application",
            "owner_id": 1,
            "start_date": datetime.now().strftime('%Y-%m-%d'),
            "end_date": (datetime.now() + timedelta(days=90)).strftime('%Y-%m-%d')
        }
    ]

# Sample tasks with relative dates
def get_sample_tasks():
    today = datetime.now().date()
    return [
        {
            "title": "Design homepage mockup",
            "description": "Create Figma mockup for new homepage design",
            "created_by": 1,
            "assigned_to": 1,
            "project_id": 1,
            "status": "in_progress",
            "priority": "high",
            "due_date": (today + timedelta(days=3)).isoformat(),
            "followup_frequency": "daily"
        },
        {
            "title": "Set up CI/CD pipeline",
            "description": "Configure GitHub Actions for automated deployment",
            "created_by": 1,
            "assigned_to": 1,
            "project_id": 1,
            "status": "todo",
            "priority": "medium",
            "due_date": (today + timedelta(days=7)).isoformat(),
            "followup_frequency": "weekly"
        },
        {
            "title": "Review API documentation",
            "description": "Review and update API docs for v2 endpoints",
            "created_by": 1,
            "assigned_to": 1,
            "project_id": None,  # Individual task
            "status": "todo",
            "priority": "low",
            "due_date": (today + timedelta(days=14)).isoformat(),
            "followup_frequency": "none"
        }
    ]


def seed_database(db):
    """Seed the database with sample data."""
    # Check if data already exists
    existing_users = db.get_all_users()
    if existing_users:
        logger.info("Database already contains data, skipping seed")
        return

    logger.info("Seeding database with sample data...")

    # Create users
    user_ids = {}
    for i, user in enumerate(SAMPLE_USERS):
        user_id = db.create_user(
            slack_id=user["slack_id"],
            name=user["name"],
            email=user["email"],
            role=user["role"],
            manager_id=None,  # Set later
            birthday=user.get("birthday")
        )
        user_ids[i + 1] = user_id
        logger.info(f"Created user: {user['name']} (ID: {user_id})")

    # Update manager_id for employees
    with db.get_connection() as conn:
        for i, user in enumerate(SAMPLE_USERS):
            if user.get("manager_id"):
                conn.execute(
                    "UPDATE users SET manager_id = ? WHERE id = ?",
                    (user_ids[user["manager_id"]], user_ids[i + 1])
                )

    # Create occasions
    for occasion in INDIAN_OCCASIONS:
        db.create_occasion(
            name=occasion["name"],
            date=occasion["date"],
            description=occasion["description"],
            wish_template=occasion["wish_template"]
        )
    logger.info(f"Created {len(INDIAN_OCCASIONS)} occasions")

    # Create team games
    for game in TEAM_GAMES:
        db.create_game(
            name=game["name"],
            game_type=game["game_type"],
            description=game["description"]
        )
    logger.info(f"Created {len(TEAM_GAMES)} team games")

    # Create projects
    project_ids = {}
    for i, project in enumerate(get_sample_projects()):
        project_id = db.create_project(
            name=project["name"],
            description=project["description"],
            owner_id=user_ids[project["owner_id"]],
            start_date=project["start_date"],
            end_date=project["end_date"]
        )
        project_ids[i + 1] = project_id
        logger.info(f"Created project: {project['name']} (ID: {project_id})")

    # Create tasks
    for task in get_sample_tasks():
        project_id = project_ids.get(task["project_id"]) if task.get("project_id") else None
        task_id = db.create_task(
            title=task["title"],
            description=task["description"],
            created_by=user_ids[task["created_by"]],
            assigned_to=user_ids[task["assigned_to"]],
            project_id=project_id,
            priority=task["priority"],
            due_date=task["due_date"],
            followup_frequency=task.get("followup_frequency", "none")
        )
        if task["status"] != "todo":
            db.update_task_status(task_id, task["status"], user_ids[task["created_by"]])
        logger.info(f"Created task: {task['title']} (ID: {task_id})")

    logger.info("Database seeding complete!")


def update_slack_ids(db, slack_id_mapping: dict):
    """Update sample user Slack IDs with real ones."""
    with db.get_connection() as conn:
        for old_id, new_id in slack_id_mapping.items():
            conn.execute(
                "UPDATE users SET slack_id = ? WHERE slack_id = ?",
                (new_id, old_id)
            )
            logger.info(f"Updated Slack ID: {old_id} -> {new_id}")
