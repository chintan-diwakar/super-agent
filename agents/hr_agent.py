"""HR Agent for handling birthdays, occasions, and team games."""

import json
import logging
import random
import re
from datetime import datetime, timedelta
from typing import Optional

from .base_agent import BaseAgent

logger = logging.getLogger(__name__)

# Trivia questions for team games
TRIVIA_QUESTIONS = [
    {"q": "What does HTML stand for?", "a": "HyperText Markup Language", "options": ["HyperText Markup Language", "High Tech Modern Language", "Home Tool Markup Language"]},
    {"q": "Which planet is known as the Red Planet?", "a": "Mars", "options": ["Mars", "Venus", "Jupiter"]},
    {"q": "What year was the first iPhone released?", "a": "2007", "options": ["2005", "2007", "2009"]},
    {"q": "What is the capital of Japan?", "a": "Tokyo", "options": ["Tokyo", "Osaka", "Kyoto"]},
    {"q": "Who painted the Mona Lisa?", "a": "Leonardo da Vinci", "options": ["Leonardo da Vinci", "Michelangelo", "Raphael"]},
]

WOULD_YOU_RATHER = [
    {"a": "Have the ability to fly", "b": "Have the ability to be invisible"},
    {"a": "Always be 10 minutes late", "b": "Always be 20 minutes early"},
    {"a": "Work from home forever", "b": "Work from a beach office"},
    {"a": "Have unlimited coffee", "b": "Have unlimited pizza"},
    {"a": "Know all programming languages", "b": "Know all spoken languages"},
]

EMOJI_GAMES = [
    {"emojis": "🦁👑", "answer": "The Lion King"},
    {"emojis": "🕷️🧑", "answer": "Spider-Man"},
    {"emojis": "⭐🔫", "answer": "Star Wars"},
    {"emojis": "🧊❄️👸", "answer": "Frozen"},
    {"emojis": "🏠⬆️🎈", "answer": "Up"},
    {"emojis": "🦇🧑", "answer": "Batman"},
    {"emojis": "🧙‍♂️💍", "answer": "Lord of the Rings"},
    {"emojis": "🚢❄️💔", "answer": "Titanic"},
    {"emojis": "🦖🌴", "answer": "Jurassic Park"},
    {"emojis": "👻👻👻", "answer": "Ghostbusters"},
    {"emojis": "🤖❤️", "answer": "Wall-E"},
    {"emojis": "🦈", "answer": "Jaws"},
]

# Modern game types
GAME_TYPES = [
    {"id": "trivia_tournament", "name": "🧠 Trivia Tournament", "desc": "Multi-round trivia with leaderboard"},
    {"id": "word_chain", "name": "🔤 Word Chain", "desc": "Words starting with the last letter"},
    {"id": "emoji_challenge", "name": "🎬 Emoji Challenge", "desc": "Guess movies from emojis"},
    {"id": "this_or_that", "name": "🤔 This or That", "desc": "Quick choices - see how team thinks"},
    {"id": "speed_typing", "name": "⌨️ Speed Typing", "desc": "Type fast and accurately"},
    {"id": "code_golf", "name": "💻 Code Golf", "desc": "Shortest code wins (tech teams)"},
]


class HRAgent(BaseAgent):
    """Agent for handling HR-related activities like birthdays, occasions, and games."""

    def get_system_prompt(self) -> str:
        return """You are an HR assistant that helps with team engagement activities.

Your capabilities:
1. Manage birthday wishes and reminders
2. Send wishes for Indian festivals and special occasions
3. Organize fun team games
4. Set/update user birthdays

IMPORTANT: Today's date is {today}.

CONTEXT AWARENESS:
- Use conversation history to understand follow-up questions
- If user says "it", "that", "this one", refer to the last mentioned item
- Remember what was discussed in previous messages

When parsing requests, respond with valid JSON:
{{
  "action": "check_birthdays" | "set_birthday" | "list_occasions" | "wish_occasion" |
            "start_game" | "list_games" | "upcoming_birthdays" | "help" | "clarify",
  "data": {{
    "birthday": "YYYY-MM-DD",
    "user_name": "name to search",
    "game_type": "trivia" | "would_you_rather" | "emoji_game",
    "occasion_name": "occasion name"
  }},
  "message": "Optional clarification message"
}}

Examples:
- "whose birthday is today" -> action: check_birthdays
- "set my birthday to June 15" -> action: set_birthday, birthday: "1990-06-15"
- "upcoming festivals" -> action: list_occasions
- "let's play a game" -> action: start_game
- "upcoming birthdays" -> action: upcoming_birthdays"""

    async def process(self, message: str, user_info: dict,
                      context: dict = None) -> dict:
        """Process HR-related messages with conversation context."""
        try:
            today = datetime.now().strftime("%Y-%m-%d")
            system_prompt = self.get_system_prompt().format(today=today)

            user_id = user_info.get('slack_id', 'unknown')

            # Use the base agent's OpenAI call with memory
            response_text = self.call_openai(
                user_id=user_id,
                system_prompt=system_prompt,
                user_message=message,
                user_info=user_info
            )

            parsed = self._parse_response(response_text)

            action = parsed.get('action', 'help')
            data = parsed.get('data', {})

            # Store current action in context
            self.set_context(user_id, 'current_action', action)

            if action == 'clarify':
                return self._clarify_response(parsed.get('message'))

            elif action == 'check_birthdays':
                return await self._handle_check_birthdays()

            elif action == 'upcoming_birthdays':
                return await self._handle_upcoming_birthdays()

            elif action == 'set_birthday':
                return await self._handle_set_birthday(data, user_info)

            elif action == 'list_occasions':
                return await self._handle_list_occasions()

            elif action == 'wish_occasion':
                return await self._handle_wish_occasion(data)

            elif action == 'start_game' or action == 'list_games':
                return await self._handle_start_game(data)

            else:
                return self._get_help_response()

        except Exception as e:
            logger.error(f"Error processing HR message: {e}")
            return self.build_error_response(str(e))

    def _parse_response(self, response: str) -> dict:
        """Parse JSON response from OpenAI."""
        try:
            json_match = re.search(r'\{.*\}', response, re.DOTALL)
            if json_match:
                return json.loads(json_match.group())
        except json.JSONDecodeError:
            pass

        # Fallback keyword detection
        response_lower = response.lower()
        if 'birthday' in response_lower and 'today' in response_lower:
            return {'action': 'check_birthdays', 'data': {}}
        elif 'birthday' in response_lower and ('upcoming' in response_lower or 'next' in response_lower):
            return {'action': 'upcoming_birthdays', 'data': {}}
        elif 'birthday' in response_lower and 'set' in response_lower:
            return {'action': 'set_birthday', 'data': {}}
        elif 'occasion' in response_lower or 'festival' in response_lower:
            return {'action': 'list_occasions', 'data': {}}
        elif 'game' in response_lower or 'play' in response_lower:
            return {'action': 'start_game', 'data': {}}

        return {'action': 'help', 'data': {}}

    def _clarify_response(self, message: str) -> dict:
        return {
            "text": message or "Could you please clarify?",
            "blocks": [{
                "type": "section",
                "text": {"type": "mrkdwn", "text": f":question: {message or 'Could you please clarify your request?'}"}
            }]
        }

    async def _handle_check_birthdays(self) -> dict:
        """Check for birthdays today."""
        birthdays_today = self.db.get_users_with_birthday_today()

        if not birthdays_today:
            return {
                "text": "No birthdays today",
                "blocks": [{
                    "type": "section",
                    "text": {"type": "mrkdwn", "text": ":calendar: No birthdays today! Check upcoming birthdays with 'upcoming birthdays'."}
                }]
            }

        blocks = [
            {"type": "header", "text": {"type": "plain_text", "text": "🎂 Birthdays Today!", "emoji": True}},
            {"type": "divider"}
        ]

        for user in birthdays_today:
            blocks.append({
                "type": "section",
                "text": {"type": "mrkdwn", "text": f"🎉 *Happy Birthday {user['name']}!* 🎈🎁\n\nWishing you a fantastic day filled with joy!"}
            })

            if not self.db.has_been_wished_this_year(user['id']):
                self.db.log_birthday_wish(user['id'], wish_message="Auto birthday wish")

        return {"text": f"{len(birthdays_today)} birthday(s) today!", "blocks": blocks}

    async def _handle_upcoming_birthdays(self) -> dict:
        """Show upcoming birthdays in next 30 days."""
        upcoming = self.db.get_upcoming_birthdays(days=30)

        if not upcoming:
            return {
                "text": "No upcoming birthdays",
                "blocks": [{
                    "type": "section",
                    "text": {"type": "mrkdwn", "text": ":calendar: No birthdays in the next 30 days."}
                }]
            }

        blocks = [
            {"type": "header", "text": {"type": "plain_text", "text": "🎂 Upcoming Birthdays", "emoji": True}},
            {"type": "divider"}
        ]

        for user in upcoming[:10]:
            days = int(user.get('days_until', 0))
            birthday = datetime.strptime(user['birthday'], '%Y-%m-%d')
            date_str = birthday.strftime('%B %d')

            if days == 0:
                when = "Today! 🎉"
            elif days == 1:
                when = "Tomorrow"
            else:
                when = f"In {days} days"

            blocks.append({
                "type": "section",
                "text": {"type": "mrkdwn", "text": f"🎈 *{user['name']}* - {date_str} ({when})"}
            })

        return {"text": f"{len(upcoming)} upcoming birthdays", "blocks": blocks}

    async def _handle_set_birthday(self, data: dict, user_info: dict) -> dict:
        """Set user's birthday."""
        birthday = data.get('birthday')

        if not birthday:
            return {
                "text": "Please provide your birthday",
                "blocks": [{
                    "type": "section",
                    "text": {"type": "mrkdwn", "text": ":calendar: Please tell me your birthday.\n\nExample: _Set my birthday to June 15, 1995_"}
                }]
            }

        user = self.db.get_user_by_slack_id(user_info['slack_id'])
        if not user:
            return self.build_error_response("User not found in the system.")

        try:
            if len(birthday) == 5:  # MM-DD format
                birthday = f"1990-{birthday}"
            bday = datetime.strptime(birthday, '%Y-%m-%d')
            birthday_str = bday.strftime('%Y-%m-%d')
        except ValueError:
            return self.build_error_response("Invalid date format. Please use YYYY-MM-DD or Month Day format.")

        self.db.update_user_birthday(user['id'], birthday_str)

        return {
            "text": f"Birthday set to {birthday_str}",
            "blocks": [
                {"type": "section", "text": {"type": "mrkdwn",
                    "text": f":white_check_mark: Your birthday has been set to *{bday.strftime('%B %d')}*!\n\nYou'll receive birthday wishes on your special day! 🎂"}}
            ]
        }

    async def _handle_list_occasions(self) -> dict:
        """List upcoming Indian occasions/festivals."""
        upcoming = self.db.get_upcoming_occasions(days=60)
        all_occasions = self.db.get_all_occasions()

        blocks = [
            {"type": "header", "text": {"type": "plain_text", "text": "🎉 Upcoming Festivals & Occasions", "emoji": True}},
            {"type": "divider"}
        ]

        if upcoming:
            blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": "*Coming up soon:*"}})
            for occ in upcoming[:5]:
                days = int(occ.get('days_until', 0))
                occ_date = datetime.strptime(occ['date'], '%Y-%m-%d')

                if days == 0:
                    when = "Today! 🎊"
                elif days == 1:
                    when = "Tomorrow"
                else:
                    when = f"In {days} days"

                blocks.append({
                    "type": "section",
                    "text": {"type": "mrkdwn", "text": f"🪔 *{occ['name']}* - {occ_date.strftime('%B %d')} ({when})"}
                })
        else:
            blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": "_No festivals in the next 60 days_"}})

        blocks.append({"type": "divider"})
        blocks.append({"type": "context", "elements": [{"type": "mrkdwn", "text": f"Total {len(all_occasions)} occasions tracked"}]})

        return {"text": "Upcoming occasions", "blocks": blocks}

    async def _handle_wish_occasion(self, data: dict) -> dict:
        """Send wishes for an occasion."""
        occasions = self.db.get_occasions_today()

        if occasions:
            occ = occasions[0]
            wish = occ.get('wish_template', f"Happy {occ['name']}!")
            return {
                "text": wish,
                "blocks": [
                    {"type": "section", "text": {"type": "mrkdwn", "text": f"🎉 *{occ['name']}*\n\n{wish}"}}
                ]
            }

        return {
            "text": "No occasion today",
            "blocks": [{"type": "section", "text": {"type": "mrkdwn", "text": ":calendar: No special occasion today. Check 'upcoming festivals' for what's coming!"}}]
        }

    async def _handle_start_game(self, data: dict) -> dict:
        """Start a fun team game."""
        game_type = data.get('game_type')

        # If no specific game requested, show game menu
        if not game_type:
            blocks = [
                {"type": "header", "text": {"type": "plain_text", "text": "⚡ Super Agent Game Arena!", "emoji": True}},
                {"type": "divider"},
                {"type": "section", "text": {"type": "mrkdwn",
                    "text": "*🦸 Welcome to the Arena! Choose your battle:*\n\n"
                           "🧠 *Trivia Tournament* - Test your super-knowledge!\n"
                           "_Summon: 'play trivia'_\n\n"
                           "🔤 *Word Chain* - Unleash your word powers!\n"
                           "_Summon: 'play word chain'_\n\n"
                           "🎬 *Emoji Challenge* - Decode movie powers!\n"
                           "_Summon: 'play emoji game'_\n\n"
                           "🤔 *This or That* - Mind-reading challenge!\n"
                           "_Summon: 'play this or that'_\n\n"
                           "⌨️ *Speed Typing* - Lightning fingers!\n"
                           "_Summon: 'play speed typing'_"}},
                {"type": "divider"},
                {"type": "context", "elements": [{"type": "mrkdwn",
                    "text": "🏆 _Check `/leaderboard` to see the Hall of Champions!_"}]}
            ]
            return {"text": "Enter the Arena! 🦸", "blocks": blocks}

        # Quick single-round games
        if game_type in ['trivia', 'trivia_tournament']:
            q = random.choice(TRIVIA_QUESTIONS)
            options = q['options'].copy()
            random.shuffle(options)

            blocks = [
                {"type": "header", "text": {"type": "plain_text", "text": "🧠 Trivia Challenge!", "emoji": True}},
                {"type": "divider"},
                {"type": "section", "text": {"type": "mrkdwn", "text": f"*Question:*\n{q['q']}"}},
                {"type": "section", "text": {"type": "mrkdwn",
                    "text": "\n".join([f"*{chr(65+i)}.* {opt}" for i, opt in enumerate(options)])}},
                {"type": "divider"},
                {"type": "context", "elements": [{"type": "mrkdwn",
                    "text": f"⏱️ 30 seconds | Reply with A, B, or C | ||Answer: {q['a']}||"}]}
            ]

        elif game_type == 'would_you_rather' or game_type == 'this_or_that':
            wyr = random.choice(WOULD_YOU_RATHER)
            blocks = [
                {"type": "header", "text": {"type": "plain_text", "text": "🤔 This or That?", "emoji": True}},
                {"type": "divider"},
                {"type": "section", "text": {"type": "mrkdwn",
                    "text": f"*🅰️ Option A:*\n{wyr['a']}\n\n*🅱️ Option B:*\n{wyr['b']}"}},
                {"type": "divider"},
                {"type": "section", "text": {"type": "mrkdwn",
                    "text": "*How to play:*\nReact with 🅰️ or 🅱️ to vote!\nSee how your team thinks alike!"}},
                {"type": "context", "elements": [{"type": "mrkdwn",
                    "text": "💡 The majority choice will be revealed after voting!"}]}
            ]

        elif game_type == 'emoji_game' or game_type == 'emoji_challenge':
            eg = random.choice(EMOJI_GAMES)
            blocks = [
                {"type": "header", "text": {"type": "plain_text", "text": "🎬 Emoji Movie Challenge!", "emoji": True}},
                {"type": "divider"},
                {"type": "section", "text": {"type": "mrkdwn",
                    "text": f"*What movie is this?*\n\n# {eg['emojis']}"}},
                {"type": "divider"},
                {"type": "section", "text": {"type": "mrkdwn",
                    "text": "*How to play:*\nType your answer! First correct answer wins! 🏆"}},
                {"type": "context", "elements": [{"type": "mrkdwn",
                    "text": f"⏱️ 60 seconds | 🎯 10 points | ||{eg['answer']}||"}]}
            ]

        elif game_type == 'word_chain':
            start_words = ['PYTHON', 'ALGORITHM', 'JAVASCRIPT', 'DATABASE', 'NETWORK']
            word = random.choice(start_words)
            blocks = [
                {"type": "header", "text": {"type": "plain_text", "text": "🔤 Word Chain!", "emoji": True}},
                {"type": "divider"},
                {"type": "section", "text": {"type": "mrkdwn",
                    "text": f"*Starting Word:*\n# {word}\n\n"
                           f"Reply with a word that starts with *{word[-1]}*!"}},
                {"type": "section", "text": {"type": "mrkdwn",
                    "text": "*Rules:*\n"
                           "• Word must start with the last letter of previous word\n"
                           "• No repeating words\n"
                           "• Tech/programming words get bonus points! 💻"}},
                {"type": "context", "elements": [{"type": "mrkdwn",
                    "text": "⏱️ 60 seconds per word | 🎯 5 points each | 🔥 Streak bonus!"}]}
            ]

        elif game_type == 'speed_typing':
            phrases = [
                "The quick brown fox jumps over the lazy dog",
                "Hello World from Python programming",
                "console.log('Hello, World!');",
                "SELECT * FROM users WHERE active = true;",
                "def fibonacci(n): return n if n < 2 else fibonacci(n-1) + fibonacci(n-2)"
            ]
            phrase = random.choice(phrases)
            blocks = [
                {"type": "header", "text": {"type": "plain_text", "text": "⌨️ Speed Typing Race!", "emoji": True}},
                {"type": "divider"},
                {"type": "section", "text": {"type": "mrkdwn",
                    "text": "*Type this as fast as you can:*"}},
                {"type": "section", "text": {"type": "mrkdwn",
                    "text": f"```{phrase}```"}},
                {"type": "divider"},
                {"type": "section", "text": {"type": "mrkdwn",
                    "text": "*Scoring:*\n"
                           "• Speed matters! Fastest wins! 🏃\n"
                           "• Accuracy bonus: +5 points for 100% accuracy\n"
                           "• Typos: -1 point per error"}},
                {"type": "context", "elements": [{"type": "mrkdwn",
                    "text": "⏱️ Race starts NOW! | Copy the text exactly!"}]}
            ]

        else:
            # Default to trivia
            q = random.choice(TRIVIA_QUESTIONS)
            options = q['options'].copy()
            random.shuffle(options)

            blocks = [
                {"type": "header", "text": {"type": "plain_text", "text": "🎯 Quick Trivia!", "emoji": True}},
                {"type": "divider"},
                {"type": "section", "text": {"type": "mrkdwn", "text": f"*Question:*\n{q['q']}"}},
                {"type": "section", "text": {"type": "mrkdwn",
                    "text": "\n".join([f"*{chr(65+i)}.* {opt}" for i, opt in enumerate(options)])}},
                {"type": "context", "elements": [{"type": "mrkdwn",
                    "text": f"||Answer: {q['a']}|| (Select text to reveal)"}]}
            ]

        return {"text": "Game time! 🎮", "blocks": blocks}

    def _get_help_response(self) -> dict:
        """Return help message for HR agent."""
        return {
            "text": "Super Agent - Celebration Powers",
            "blocks": [
                {"type": "header", "text": {"type": "plain_text", "text": "⚡ Super Agent - Celebration Powers!", "emoji": True}},
                {"type": "divider"},
                {"type": "section", "text": {"type": "mrkdwn",
                    "text": "*🦸 Let me activate my celebration superpowers!*"}},
                {"type": "section", "text": {"type": "mrkdwn",
                    "text": "*🎂 Birthday Detection Powers:*\n"
                           "• _Set my birthday to June 15_ - Register in the hero database\n"
                           "• _Whose birthday is today?_ - Activate birthday radar\n"
                           "• _Show upcoming birthdays_ - Scan the timeline\n\n"
                           "*🪔 Festival Force:*\n"
                           "• _Show upcoming festivals_ - Celebration scanner activated\n"
                           "• _List Indian occasions_ - Cultural calendar vision\n\n"
                           "*🎮 Game Arena Powers:*\n"
                           "• _Let's play a game_ - Enter the arena!\n"
                           "• _Play trivia_ - Test your super-knowledge\n"
                           "• _Play word chain_ - Unleash word powers\n"
                           "• _/leaderboard_ - Hall of Champions\n\n"
                           "*🏆 Rankings:* Earn points, climb ranks from Rookie → Legend!"
                }}
            ]
        }
