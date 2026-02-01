"""Modern Team Game Engine with tournaments, teams, and leaderboards."""

import json
import logging
import random
from datetime import datetime
from typing import Optional

logger = logging.getLogger(__name__)


class GameEngine:
    """Engine for running modern team games."""

    def __init__(self, db, slack_client):
        self.db = db
        self.slack_client = slack_client
        self.active_sessions = {}  # session_id: GameSession

    def get_available_games(self) -> list[dict]:
        """Get list of available game types."""
        return [
            {
                "id": "trivia_tournament",
                "name": "🧠 Trivia Tournament",
                "description": "Test your knowledge across categories! Compete for the fastest correct answer.",
                "min_players": 2,
                "duration": "10-15 min"
            },
            {
                "id": "word_chain",
                "name": "🔤 Word Chain",
                "description": "Each player must say a word starting with the last letter of the previous word.",
                "min_players": 2,
                "duration": "5-10 min"
            },
            {
                "id": "team_quiz",
                "name": "👥 Team Quiz Battle",
                "description": "Split into teams and compete! Team with most points wins.",
                "min_players": 4,
                "duration": "15-20 min"
            },
            {
                "id": "story_builder",
                "name": "📖 Collaborative Story",
                "description": "Build a story together! Each person adds one sentence.",
                "min_players": 3,
                "duration": "10-15 min"
            },
            {
                "id": "emoji_challenge",
                "name": "🎬 Emoji Challenge",
                "description": "Guess movies, songs, or phrases from emoji clues!",
                "min_players": 2,
                "duration": "10 min"
            },
            {
                "id": "speed_typing",
                "name": "⌨️ Speed Typing Race",
                "description": "Type the given phrase as fast as possible! Accuracy matters.",
                "min_players": 2,
                "duration": "5 min"
            },
            {
                "id": "this_or_that",
                "name": "🤔 This or That",
                "description": "Quick-fire choices! See how your team thinks alike.",
                "min_players": 2,
                "duration": "5-10 min"
            },
            {
                "id": "code_golf",
                "name": "💻 Code Golf (Tech Teams)",
                "description": "Solve coding puzzles in the fewest characters!",
                "min_players": 2,
                "duration": "15-20 min"
            }
        ]

    def start_game(self, game_type: str, channel_id: str, host_user_id: int) -> dict:
        """Start a new game session."""
        games = {g['id']: g for g in self.get_available_games()}
        if game_type not in games:
            return {"error": f"Unknown game type: {game_type}"}

        game_info = games[game_type]

        # Create session in database
        # First get or create a game record
        session_id = self.db.create_game_session(
            game_id=1,  # We'll use game_type in the session logic
            channel_id=channel_id,
            total_rounds=5
        )

        # Create session object
        session = GameSession(
            session_id=session_id,
            game_type=game_type,
            channel_id=channel_id,
            host_id=host_user_id,
            db=self.db
        )

        self.active_sessions[session_id] = session

        # Add host as first player
        self.db.join_game_session(session_id, host_user_id)

        return {
            "session_id": session_id,
            "game": game_info,
            "blocks": self._build_game_lobby_blocks(session_id, game_info)
        }

    def join_game(self, session_id: int, user_id: int, team_name: str = None) -> dict:
        """Join an existing game session."""
        if session_id not in self.active_sessions:
            return {"error": "Game session not found or expired"}

        session = self.active_sessions[session_id]
        self.db.join_game_session(session_id, user_id, team_name)
        session.add_player(user_id, team_name)

        return {"success": True, "players": session.get_player_count()}

    def start_round(self, session_id: int) -> dict:
        """Start the next round of a game."""
        if session_id not in self.active_sessions:
            return {"error": "Game session not found"}

        session = self.active_sessions[session_id]
        return session.next_round()

    def submit_answer(self, session_id: int, user_id: int, answer: str) -> dict:
        """Submit an answer for the current round."""
        if session_id not in self.active_sessions:
            return {"error": "Game session not found"}

        session = self.active_sessions[session_id]
        return session.submit_answer(user_id, answer)

    def end_game(self, session_id: int) -> dict:
        """End a game and calculate final scores."""
        if session_id not in self.active_sessions:
            return {"error": "Game session not found"}

        session = self.active_sessions[session_id]
        results = session.end_game()

        # Update leaderboard
        for player_id, score in results['scores'].items():
            is_winner = player_id == results.get('winner_id')
            self.db.update_leaderboard(player_id, score, is_winner)

        # Clean up
        del self.active_sessions[session_id]

        return results

    def _build_game_lobby_blocks(self, session_id: int, game_info: dict) -> list:
        """Build Slack blocks for game lobby."""
        return [
            {"type": "header", "text": {"type": "plain_text",
                "text": f"{game_info['name']}", "emoji": True}},
            {"type": "divider"},
            {"type": "section", "text": {"type": "mrkdwn",
                "text": f"*{game_info['description']}*\n\n"
                       f"⏱️ Duration: {game_info['duration']}\n"
                       f"👥 Min Players: {game_info['min_players']}"}},
            {"type": "divider"},
            {"type": "section", "text": {"type": "mrkdwn",
                "text": "*🎮 Game Lobby*\n_Waiting for players to join..._"}},
            {"type": "actions", "elements": [
                {"type": "button", "text": {"type": "plain_text", "text": "🎮 Join Game"},
                 "action_id": f"join_game_{session_id}", "style": "primary"},
                {"type": "button", "text": {"type": "plain_text", "text": "🚀 Start Game"},
                 "action_id": f"start_game_{session_id}"}
            ]},
            {"type": "context", "elements": [{"type": "mrkdwn",
                "text": f"Session ID: {session_id} | Say 'join game' to participate"}]}
        ]


class GameSession:
    """Represents an active game session."""

    def __init__(self, session_id: int, game_type: str, channel_id: str,
                 host_id: int, db):
        self.session_id = session_id
        self.game_type = game_type
        self.channel_id = channel_id
        self.host_id = host_id
        self.db = db
        self.players = {}  # user_id: {score, team, answers}
        self.current_round = 0
        self.total_rounds = 5
        self.current_question = None
        self.round_start_time = None
        self.status = 'waiting'

    def add_player(self, user_id: int, team_name: str = None):
        """Add a player to the session."""
        if user_id not in self.players:
            self.players[user_id] = {
                'score': 0,
                'team': team_name,
                'correct_answers': 0,
                'streak': 0
            }

    def get_player_count(self) -> int:
        return len(self.players)

    def next_round(self) -> dict:
        """Start the next round."""
        self.current_round += 1
        self.status = 'playing'
        self.round_start_time = datetime.now()

        if self.game_type == 'trivia_tournament':
            return self._trivia_round()
        elif self.game_type == 'emoji_challenge':
            return self._emoji_round()
        elif self.game_type == 'this_or_that':
            return self._this_or_that_round()
        elif self.game_type == 'word_chain':
            return self._word_chain_round()
        else:
            return self._trivia_round()  # Default

    def _trivia_round(self) -> dict:
        """Generate a trivia question round."""
        questions = self.db.get_game_questions('trivia_tournament', limit=1)
        if not questions:
            # Fallback questions
            questions = [{
                'question': 'What programming language is known for its snake logo?',
                'correct_answer': 'Python',
                'wrong_answers': ['Java', 'Ruby', 'Go'],
                'points': 10
            }]

        q = questions[0]
        self.current_question = q

        # Shuffle answers
        all_answers = [q['correct_answer']] + (q.get('wrong_answers') or [])
        random.shuffle(all_answers)

        blocks = [
            {"type": "header", "text": {"type": "plain_text",
                "text": f"❓ Round {self.current_round}/{self.total_rounds}", "emoji": True}},
            {"type": "section", "text": {"type": "mrkdwn",
                "text": f"*{q['question']}*"}},
            {"type": "divider"}
        ]

        for i, ans in enumerate(all_answers):
            letter = chr(65 + i)  # A, B, C, D
            blocks.append({"type": "section", "text": {"type": "mrkdwn",
                "text": f"*{letter}.* {ans}"}})

        blocks.append({"type": "context", "elements": [{"type": "mrkdwn",
            "text": f"⏱️ 30 seconds | 💰 {q.get('points', 10)} points | Reply with A, B, C, or D"}]})

        return {
            "round": self.current_round,
            "blocks": blocks,
            "answers": {chr(65 + i): ans for i, ans in enumerate(all_answers)},
            "correct": q['correct_answer']
        }

    def _emoji_round(self) -> dict:
        """Generate an emoji challenge round."""
        challenges = [
            {"emojis": "🦁👑", "answer": "The Lion King"},
            {"emojis": "🕷️🧑", "answer": "Spider-Man"},
            {"emojis": "⭐🔫", "answer": "Star Wars"},
            {"emojis": "🧊❄️👸", "answer": "Frozen"},
            {"emojis": "🏠⬆️🎈", "answer": "Up"},
            {"emojis": "🦇🧑", "answer": "Batman"},
            {"emojis": "🧙‍♂️💍", "answer": "Lord of the Rings"},
            {"emojis": "🚢❄️💔", "answer": "Titanic"},
            {"emojis": "🦖🌴", "answer": "Jurassic Park"},
            {"emojis": "👻👻👻", "answer": "Ghostbusters"}
        ]

        challenge = random.choice(challenges)
        self.current_question = {'correct_answer': challenge['answer']}

        blocks = [
            {"type": "header", "text": {"type": "plain_text",
                "text": f"🎬 Round {self.current_round}/{self.total_rounds} - Guess the Movie!", "emoji": True}},
            {"type": "section", "text": {"type": "mrkdwn",
                "text": f"*{challenge['emojis']}*"}},
            {"type": "context", "elements": [{"type": "mrkdwn",
                "text": "⏱️ 30 seconds | Type your answer!"}]}
        ]

        return {
            "round": self.current_round,
            "blocks": blocks,
            "correct": challenge['answer']
        }

    def _this_or_that_round(self) -> dict:
        """Generate a This or That round."""
        choices = [
            {"a": "Work from home forever", "b": "Work from a beach office"},
            {"a": "Have unlimited coffee", "b": "Have unlimited pizza"},
            {"a": "Know all programming languages", "b": "Know all spoken languages"},
            {"a": "Always be 10 minutes early", "b": "Always be 10 minutes late"},
            {"a": "No meetings ever", "b": "No emails ever"},
            {"a": "Debug code for eternity", "b": "Write documentation for eternity"},
            {"a": "Only use a mouse", "b": "Only use a keyboard"},
            {"a": "Merge conflicts daily", "b": "Production bugs weekly"}
        ]

        choice = random.choice(choices)
        self.current_question = choice

        blocks = [
            {"type": "header", "text": {"type": "plain_text",
                "text": f"🤔 Round {self.current_round}/{self.total_rounds} - This or That?", "emoji": True}},
            {"type": "section", "text": {"type": "mrkdwn",
                "text": f"*🅰️ {choice['a']}*\n\nor\n\n*🅱️ {choice['b']}*"}},
            {"type": "context", "elements": [{"type": "mrkdwn",
                "text": "React with 🅰️ or 🅱️ to vote! | See how your team thinks!"}]}
        ]

        return {
            "round": self.current_round,
            "blocks": blocks,
            "type": "poll"
        }

    def _word_chain_round(self) -> dict:
        """Start a word chain round."""
        start_words = ['PYTHON', 'ALGORITHM', 'JAVASCRIPT', 'DATABASE', 'NETWORK', 'SYSTEM']
        word = random.choice(start_words)
        self.current_question = {'last_word': word, 'used_words': [word]}

        blocks = [
            {"type": "header", "text": {"type": "plain_text",
                "text": f"🔤 Word Chain - Round {self.current_round}", "emoji": True}},
            {"type": "section", "text": {"type": "mrkdwn",
                "text": f"*Starting word: {word}*\n\n"
                       "Reply with a word that starts with the last letter!\n"
                       "Example: PYTHON → NETWORK → KEYBOARD..."}},
            {"type": "context", "elements": [{"type": "mrkdwn",
                "text": "⏱️ 60 seconds | No repeats! | Tech words get bonus points!"}]}
        ]

        return {
            "round": self.current_round,
            "blocks": blocks,
            "last_letter": word[-1]
        }

    def submit_answer(self, user_id: int, answer: str) -> dict:
        """Process a player's answer."""
        if user_id not in self.players:
            return {"error": "You're not in this game! Say 'join game' first."}

        if not self.current_question:
            return {"error": "No active question"}

        player = self.players[user_id]
        response_time = (datetime.now() - self.round_start_time).total_seconds()

        # Check answer based on game type
        correct = False
        points = 0
        correct_answer = self.current_question.get('correct_answer', '')

        if self.game_type in ['trivia_tournament', 'emoji_challenge']:
            # For trivia, check A/B/C/D or the actual answer
            if answer.upper() in ['A', 'B', 'C', 'D']:
                # Would need to map this to actual answer
                pass
            correct = answer.lower().strip() == correct_answer.lower().strip()

        elif self.game_type == 'word_chain':
            last_letter = self.current_question.get('last_word', '')[-1].upper()
            used = self.current_question.get('used_words', [])

            if answer.upper().startswith(last_letter) and answer.upper() not in used:
                correct = True
                self.current_question['last_word'] = answer.upper()
                self.current_question['used_words'].append(answer.upper())

        if correct:
            # Calculate points with speed bonus
            base_points = 10
            speed_bonus = max(0, int((30 - response_time) / 3))  # Bonus for fast answers
            streak_bonus = player['streak'] * 2
            points = base_points + speed_bonus + streak_bonus

            player['score'] += points
            player['correct_answers'] += 1
            player['streak'] += 1

            return {
                "correct": True,
                "points": points,
                "total_score": player['score'],
                "streak": player['streak'],
                "message": f"✅ Correct! +{points} points (Speed: +{speed_bonus}, Streak: +{streak_bonus})"
            }
        else:
            player['streak'] = 0
            return {
                "correct": False,
                "correct_answer": correct_answer,
                "message": f"❌ Not quite! The answer was: {correct_answer}"
            }

    def end_game(self) -> dict:
        """End the game and calculate final results."""
        self.status = 'completed'

        # Sort players by score
        sorted_players = sorted(
            self.players.items(),
            key=lambda x: x[1]['score'],
            reverse=True
        )

        winner_id = sorted_players[0][0] if sorted_players else None
        scores = {uid: data['score'] for uid, data in self.players.items()}

        return {
            "winner_id": winner_id,
            "scores": scores,
            "rankings": sorted_players,
            "total_rounds": self.current_round
        }


# Pre-built game content
TRIVIA_CATEGORIES = {
    'tech': [
        {"q": "What does API stand for?", "a": "Application Programming Interface",
         "wrong": ["Advanced Programming Interface", "Application Process Integration"]},
        {"q": "Which company owns GitHub?", "a": "Microsoft",
         "wrong": ["Google", "Amazon", "Facebook"]},
        {"q": "What year was Python first released?", "a": "1991",
         "wrong": ["1989", "1995", "2000"]},
        {"q": "What does SQL stand for?", "a": "Structured Query Language",
         "wrong": ["Simple Query Language", "Standard Query Logic"]},
        {"q": "Which is NOT a JavaScript framework?", "a": "Django",
         "wrong": ["React", "Vue", "Angular"]},
    ],
    'general': [
        {"q": "What planet is known as the Red Planet?", "a": "Mars",
         "wrong": ["Venus", "Jupiter", "Saturn"]},
        {"q": "Who painted the Mona Lisa?", "a": "Leonardo da Vinci",
         "wrong": ["Michelangelo", "Raphael", "Picasso"]},
        {"q": "What is the capital of Australia?", "a": "Canberra",
         "wrong": ["Sydney", "Melbourne", "Brisbane"]},
    ],
    'fun': [
        {"q": "What is the most popular programming language in 2024?", "a": "Python",
         "wrong": ["JavaScript", "Java", "C++"]},
        {"q": "How many cups of coffee does the average developer drink daily?", "a": "3",
         "wrong": ["1", "5", "7"]},
    ]
}
