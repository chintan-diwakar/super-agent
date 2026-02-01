"""Configuration management for the multi-agent Slack bot."""

import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    """Application configuration loaded from environment variables."""

    # Slack
    SLACK_BOT_TOKEN = os.getenv('SLACK_BOT_TOKEN')
    SLACK_SIGNING_SECRET = os.getenv('SLACK_SIGNING_SECRET')
    SLACK_APP_TOKEN = os.getenv('SLACK_APP_TOKEN')

    # OpenAI
    OPENAI_API_KEY = os.getenv('OPENAI_API_KEY')
    OPENAI_MODEL = os.getenv('OPENAI_MODEL', 'gpt-4o')

    # Database
    DATABASE_PATH = os.getenv('DATABASE_PATH', 'data/agents.db')

    # Scheduling
    STANDUP_TIME = "09:00"
    REMINDER_TIME = "08:00"
    WEEKLY_SUMMARY_TIME = "17:00"
    WEEKLY_SUMMARY_DAY = "friday"

    # App Settings
    DEBUG = os.getenv('DEBUG', 'False').lower() == 'true'

    @classmethod
    def validate(cls) -> list[str]:
        """Validate required configuration. Returns list of missing configs."""
        missing = []

        if not cls.SLACK_BOT_TOKEN:
            missing.append('SLACK_BOT_TOKEN')
        if not cls.SLACK_SIGNING_SECRET:
            missing.append('SLACK_SIGNING_SECRET')
        if not cls.OPENAI_API_KEY:
            missing.append('OPENAI_API_KEY')

        return missing
