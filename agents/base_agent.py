"""Base agent class for all AI agents with conversation memory."""

import logging
from abc import ABC, abstractmethod
from collections import defaultdict
from datetime import datetime
from typing import Any, Optional

from openai import OpenAI

logger = logging.getLogger(__name__)


class ConversationMemory:
    """Manages conversation history for context-aware responses."""

    def __init__(self, max_messages: int = 20):
        self.max_messages = max_messages
        # In-memory storage: {user_id: [messages]}
        self._history = defaultdict(list)
        # User context: {user_id: {key: value}}
        self._user_context = defaultdict(dict)

    def add_message(self, user_id: str, role: str, content: str, metadata: dict = None):
        """Add a message to the conversation history."""
        message = {
            "role": role,
            "content": content,
            "timestamp": datetime.now().isoformat(),
            "metadata": metadata or {}
        }
        self._history[user_id].append(message)

        # Trim to max messages
        if len(self._history[user_id]) > self.max_messages:
            self._history[user_id] = self._history[user_id][-self.max_messages:]

    def get_messages(self, user_id: str, limit: int = None) -> list:
        """Get conversation history for a user."""
        messages = self._history.get(user_id, [])
        if limit:
            messages = messages[-limit:]
        # Return only role and content for OpenAI format
        return [{"role": m["role"], "content": m["content"]} for m in messages]

    def get_recent_context(self, user_id: str, num_exchanges: int = 5) -> list:
        """Get recent conversation context (last N exchanges)."""
        return self.get_messages(user_id, limit=num_exchanges * 2)

    def set_user_context(self, user_id: str, key: str, value: Any):
        """Store user-specific context (e.g., last task ID, current project)."""
        self._user_context[user_id][key] = value

    def get_user_context(self, user_id: str, key: str, default: Any = None) -> Any:
        """Get user-specific context."""
        return self._user_context[user_id].get(key, default)

    def clear_history(self, user_id: str):
        """Clear conversation history for a user."""
        self._history[user_id] = []
        self._user_context[user_id] = {}

    def get_context_summary(self, user_id: str) -> str:
        """Get a summary of the user's context for the system prompt."""
        ctx = self._user_context.get(user_id, {})
        if not ctx:
            return ""

        parts = []
        if ctx.get('last_task_id'):
            parts.append(f"Last referenced task: TASK-{ctx['last_task_id']}")
        if ctx.get('last_project_id'):
            parts.append(f"Last referenced project: PROJECT-{ctx['last_project_id']}")
        if ctx.get('current_action'):
            parts.append(f"Current action: {ctx['current_action']}")

        return "\n".join(parts) if parts else ""


# Global conversation memory instance
memory = ConversationMemory(max_messages=20)


class BaseAgent(ABC):
    """Abstract base class for AI agents."""

    def __init__(self, db, openai_client: OpenAI, model: str):
        """
        Initialize the base agent.

        Args:
            db: Database instance
            openai_client: OpenAI API client
            model: Model name to use (e.g., 'gpt-4o')
        """
        self.db = db
        self.openai = openai_client
        self.model = model
        self.memory = memory  # Shared memory across agents

    @abstractmethod
    def get_system_prompt(self) -> str:
        """Return the agent-specific system prompt."""
        pass

    @abstractmethod
    async def process(self, message: str, user_info: dict,
                      context: dict = None) -> dict:
        """Process a user message and return a response."""
        pass

    def build_messages_with_context(self, user_id: str, system_prompt: str,
                                     current_message: str, user_info: dict = None) -> list:
        """Build OpenAI messages array with conversation context."""
        messages = []

        # Add system prompt with context
        context_summary = self.memory.get_context_summary(user_id)
        if context_summary:
            system_prompt = f"{system_prompt}\n\nUser Context:\n{context_summary}"

        if user_info:
            user_context = f"\nCurrent user: {user_info.get('name', 'Unknown')} (ID: {user_id})"
            system_prompt += user_context

        messages.append({"role": "system", "content": system_prompt})

        # Add conversation history
        history = self.memory.get_recent_context(user_id, num_exchanges=5)
        messages.extend(history)

        # Add current message
        messages.append({"role": "user", "content": current_message})

        return messages

    def save_exchange(self, user_id: str, user_message: str, assistant_response: str,
                      metadata: dict = None):
        """Save a conversation exchange to memory."""
        self.memory.add_message(user_id, "user", user_message, metadata)
        self.memory.add_message(user_id, "assistant", assistant_response, metadata)

    def set_context(self, user_id: str, key: str, value: Any):
        """Set user context (e.g., last task ID)."""
        self.memory.set_user_context(user_id, key, value)

    def get_context(self, user_id: str, key: str, default: Any = None) -> Any:
        """Get user context."""
        return self.memory.get_user_context(user_id, key, default)

    def call_openai(self, user_id: str, system_prompt: str, user_message: str,
                    user_info: dict = None, save_to_memory: bool = True) -> str:
        """
        Call OpenAI API with conversation context.

        Args:
            user_id: User's Slack ID
            system_prompt: System prompt for the agent
            user_message: Current user message
            user_info: User information dict
            save_to_memory: Whether to save this exchange to memory

        Returns:
            OpenAI's response text
        """
        messages = self.build_messages_with_context(
            user_id, system_prompt, user_message, user_info
        )

        try:
            response = self.openai.chat.completions.create(
                model=self.model,
                messages=messages,
                max_tokens=1024,
                temperature=0.3
            )
            assistant_response = response.choices[0].message.content

            if save_to_memory:
                self.save_exchange(user_id, user_message, assistant_response)

            return assistant_response
        except Exception as e:
            logger.error(f"Error calling OpenAI API: {e}")
            raise

    def build_error_response(self, error_message: str) -> dict:
        """Build a standardized error response."""
        return {
            "text": f"Even superheroes face challenges: {error_message}",
            "blocks": [
                {
                    "type": "section",
                    "text": {
                        "type": "mrkdwn",
                        "text": f"⚠️ *Even Super Agent faces challenges!*\n\n{error_message}"
                    }
                },
                {
                    "type": "context",
                    "elements": [{
                        "type": "mrkdwn",
                        "text": "🦸 _My powers are recharging... Try again or summon support!_"
                    }]
                }
            ]
        }

    def build_success_response(self, title: str, fields: list[tuple],
                                footer: str = None, actions: list = None) -> dict:
        """Build a standardized success response with Block Kit."""
        blocks = [
            {
                "type": "header",
                "text": {
                    "type": "plain_text",
                    "text": title,
                    "emoji": True
                }
            },
            {"type": "divider"}
        ]

        for i in range(0, len(fields), 2):
            section_fields = []
            for label, value in fields[i:i+2]:
                section_fields.append({
                    "type": "mrkdwn",
                    "text": f"*{label}:*\n{value}"
                })

            blocks.append({
                "type": "section",
                "fields": section_fields
            })

        if footer:
            blocks.append({
                "type": "context",
                "elements": [{
                    "type": "mrkdwn",
                    "text": footer
                }]
            })

        if actions:
            blocks.append({
                "type": "actions",
                "elements": actions
            })

        text_parts = [title]
        for label, value in fields:
            text_parts.append(f"{label}: {value}")
        if footer:
            text_parts.append(footer)

        return {
            "text": " | ".join(text_parts),
            "blocks": blocks
        }
