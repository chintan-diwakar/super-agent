"""Agent modules for the multi-agent Slack bot."""

from .base_agent import BaseAgent
from .hr_agent import HRAgent
from .product_agent import ProductAgent

__all__ = ['BaseAgent', 'HRAgent', 'ProductAgent']
