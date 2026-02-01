"""Database module for the multi-agent Slack bot."""

from .db import Database
from .seed_data import seed_database

__all__ = ['Database', 'seed_database']
