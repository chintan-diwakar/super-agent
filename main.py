#!/usr/bin/env python3
"""
Super Agent - Multi-Agent Slack Bot MVP

A Slack bot powered by LangGraph with AI superhero agents for
HR (celebrations, games) and Product (projects, tasks) management.

All messages route through LangGraph for intelligent orchestration!

Usage:
    python main.py [--init-db] [--seed] [--no-scheduler]

Options:
    --init-db      Initialize the database schema
    --seed         Seed the database with sample data
    --no-scheduler Disable the background scheduler
"""

import argparse
import logging
import signal
import sys
from pathlib import Path

from config import Config
from database import Database, seed_database
from gateway import SlackGateway
from utils import Scheduler

# Configure logging
logging.basicConfig(
    level=logging.DEBUG if Config.DEBUG else logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler('bot.log') if not Config.DEBUG else logging.NullHandler()
    ]
)
logger = logging.getLogger(__name__)


def validate_config():
    """Validate required configuration."""
    missing = Config.validate()
    if missing:
        logger.error(f"Missing required configuration: {', '.join(missing)}")
        logger.error("Please check your .env file")
        sys.exit(1)


def init_database(db: Database, seed: bool = False):
    """Initialize database schema and optionally seed with sample data."""
    logger.info("Initializing database...")
    db.init_schema()

    if seed:
        logger.info("Seeding database with sample data...")
        seed_database(db)


def setup_signal_handlers(gateway: SlackGateway, scheduler: Scheduler = None):
    """Setup graceful shutdown handlers."""
    def signal_handler(signum, frame):
        logger.info("Received shutdown signal, cleaning up...")

        if scheduler:
            scheduler.stop()

        logger.info("Shutdown complete")
        sys.exit(0)

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)


def main():
    """Main entry point for the application."""
    parser = argparse.ArgumentParser(description='Multi-Agent Slack Bot')
    parser.add_argument('--init-db', action='store_true',
                        help='Initialize the database schema')
    parser.add_argument('--seed', action='store_true',
                        help='Seed the database with sample data')
    parser.add_argument('--no-scheduler', action='store_true',
                        help='Disable the background scheduler')
    parser.add_argument('--http', action='store_true',
                        help='Use HTTP mode instead of Socket Mode')
    args = parser.parse_args()

    # Validate configuration
    validate_config()

    # Ensure data directory exists
    Path(Config.DATABASE_PATH).parent.mkdir(parents=True, exist_ok=True)

    # Initialize database
    db = Database(Config.DATABASE_PATH)

    if args.init_db or args.seed:
        init_database(db, seed=args.seed)
        if not args.seed:
            logger.info("Database initialized. Use --seed to add sample data.")
            return
        logger.info("Database initialized with sample data.")
        if args.init_db and not args.seed:
            return

    # Check if database has tables
    try:
        db.get_all_users()
    except Exception:
        logger.warning("Database not initialized. Run with --init-db to create tables.")
        init_database(db, seed=True)

    # Initialize Slack gateway
    logger.info("Initializing Slack gateway...")
    gateway = SlackGateway(Config, db)

    # Initialize scheduler
    scheduler = None
    if not args.no_scheduler:
        logger.info("Initializing background scheduler...")
        # Need to access the slack client from gateway
        from slack_sdk import WebClient
        slack_client = WebClient(token=Config.SLACK_BOT_TOKEN)
        scheduler = Scheduler(
            db=db,
            slack_client=slack_client,
            standup_time=Config.STANDUP_TIME,
            reminder_time=Config.REMINDER_TIME
        )
        scheduler.start()

    # Setup signal handlers
    setup_signal_handlers(gateway, scheduler)

    # Start the bot
    logger.info("=" * 60)
    logger.info("SUPER AGENT - Powered by LangGraph")
    logger.info("=" * 60)
    logger.info(f"Database: {Config.DATABASE_PATH}")
    logger.info(f"OpenAI Model: {Config.OPENAI_MODEL}")
    logger.info(f"Debug Mode: {Config.DEBUG}")
    logger.info(f"Scheduler: {'Disabled' if args.no_scheduler else 'Enabled'}")
    logger.info("=" * 60)
    logger.info("Agents:")
    logger.info("  Superman (Supervisor) - Routing & coordination")
    logger.info("  Wonder Woman (HR) - Birthdays, games, engagement")
    logger.info("  Batman (Product) - Projects, tasks, dashboards")
    logger.info("  The Flash (Scheduler) - Reminders, alarms, scheduling")
    logger.info("Features:")
    logger.info("  ChromaDB Vector Store - Semantic memory")
    logger.info("  Agent Collaboration - Cross-agent handoffs")
    logger.info("  Skill Learning - User-taught capabilities")
    logger.info("  Custom Agents - Create agents on the fly")
    logger.info("=" * 60)
    logger.info("Super Agent is ready!")

    try:
        gateway.start(use_socket_mode=not args.http)
    except KeyboardInterrupt:
        logger.info("Shutting down...")
        if scheduler:
            scheduler.stop()


if __name__ == "__main__":
    main()
