"""Intent detection from user messages."""

import re
from typing import Literal

IntentType = Literal[
    # HR intents
    'birthday_check', 'birthday_set', 'birthday_upcoming',
    'occasion_list', 'game_start',
    # Task/Project intents
    'project_create', 'project_list', 'project_view', 'project_overview',
    'task_list', 'task_create', 'task_update', 'task_done', 'task_assign',
    'task_priority', 'task_followup', 'task_timeline',
    # General
    'help', 'greeting', 'unknown'
]

AgentType = Literal['hr', 'product', 'unknown']

# Intent patterns
INTENT_PATTERNS = {
    # HR - Birthday intents
    'birthday_check': [
        r'\bbirthday\b.*\btoday\b',
        r'\bwhose\b.*\bbirthday\b',
        r'\bany\b.*\bbirthday\b',
    ],
    'birthday_upcoming': [
        r'\bupcoming\b.*\bbirthday\b',
        r'\bbirthday\b.*\b(next|upcoming|soon)\b',
    ],
    'birthday_set': [
        r'\bset\b.*\bbirthday\b',
        r'\bmy\b.*\bbirthday\b.*\bis\b',
        r'\bbirthday\b.*\b(is|on)\b.*\b\d',
    ],

    # HR - Occasion intents
    'occasion_list': [
        r'\b(festival|occasion|holiday)\b',
        r'\bupcoming\b.*\b(event|festival)\b',
        r'\bindian\b.*\b(holiday|festival)\b',
    ],

    # HR - Game intents
    'game_start': [
        r'\bplay\b.*\bgame\b',
        r'\bstart\b.*\bgame\b',
        r'\btrivia\b',
        r'\bwould\s+you\s+rather\b',
        r'\bteam\s+game\b',
    ],

    # Project intents
    'project_create': [
        r'\bcreate\b.*\bproject\b',
        r'\bnew\b.*\bproject\b',
        r'\badd\b.*\bproject\b',
    ],
    'project_list': [
        r'\b(list|show|my)\b.*\bprojects?\b',
        r'\bprojects?\b.*\b(list|all)\b',
    ],
    'project_view': [
        r'\bview\b.*\bproject\b',
        r'\bshow\b.*\bproject\b',
        r'\bproject\b.*\bdetails?\b',
    ],
    'project_overview': [
        r'\bproject\b.*\boverview\b',
        r'\boverview\b.*\bproject\b',
        r'\bwho\b.*\bworking\b.*\bproject\b',
        r'\bteam\b.*\bworkload\b',
    ],

    # Task intents
    'task_done': [
        r'\bmark\b.*\b(done|complete|finished)\b',
        r'\bcomplete\b.*\btask\b',
        r'\bfinish\b.*\btask\b',
    ],
    'task_assign': [
        r'\bassign\b.*\btask\b',
        r'\btask\b.*\bassign\b.*\bto\b',
        r'\bgive\b.*\btask\b.*\bto\b',
    ],
    'task_priority': [
        r'\bset\b.*\bpriority\b',
        r'\bpriority\b.*\b(high|medium|low)\b',
        r'\b(high|medium|low)\b.*\bpriority\b',
    ],
    'task_followup': [
        r'\bfollowup\b',
        r'\bfollow\s*up\b',
        r'\breminder\b.*\btask\b',
    ],
    'task_timeline': [
        r'\btimeline\b',
        r'\bhistory\b.*\btask\b',
        r'\btask\b.*\bhistory\b',
    ],
    'task_update': [
        r'\bupdate\b.*\btask\b',
        r'\bchange\b.*\btask\b',
        r'\bset\b.*\bstatus\b',
        r'\bin\s+progress\b',
    ],
    'task_create': [
        r'\bcreate\b.*\btask\b',
        r'\bnew\b.*\btask\b',
        r'\badd\b.*\btask\b',
        r'\btask\s*:\s*',
    ],
    'task_list': [
        r'\b(my|show|list|view|what)\b.*\btasks?\b',
        r'\btasks?\b.*\b(list|today|due)\b',
        r'\bwhat\b.*\b(do i|working|assigned)\b',
        r'\btasks?\s+i\s+assigned\b',
    ],

    # General intents
    'help': [
        r'\bhelp\b',
        r'\bwhat can you\b',
        r'\bhow do i\b',
    ],
    'greeting': [
        r'^(hi|hello|hey|good morning|good afternoon|good evening)\b',
    ],
}

# Agent detection patterns
AGENT_PATTERNS = {
    'hr': [
        r'\bbirthday\b', r'\bfestival\b', r'\boccasion\b', r'\bholiday\b',
        r'\bgame\b', r'\btrivia\b', r'\bplay\b', r'\bwish\b',
        r'\bcelebrat\b', r'\bdiwali\b', r'\bholi\b',
    ],
    'product': [
        r'\btasks?\b', r'\bprojects?\b', r'\bdeadline\b', r'\bpriority\b',
        r'\bassign\b', r'\bstatus\b', r'\bcreate\b', r'\bmark\b',
        r'\bfollowup\b', r'\btimeline\b', r'\bworkload\b',
        r'\bdue\b', r'\bsprint\b', r'\bprogress\b',
    ],
}


def detect_intent(message: str) -> IntentType:
    """Detect user intent from message."""
    message_lower = message.lower().strip()

    for intent, patterns in INTENT_PATTERNS.items():
        for pattern in patterns:
            if re.search(pattern, message_lower, re.IGNORECASE):
                return intent

    return 'unknown'


def detect_agent(message: str) -> AgentType:
    """Detect which agent should handle the message."""
    message_lower = message.lower().strip()

    hr_score = sum(
        1 for pattern in AGENT_PATTERNS['hr']
        if re.search(pattern, message_lower, re.IGNORECASE)
    )

    product_score = sum(
        1 for pattern in AGENT_PATTERNS['product']
        if re.search(pattern, message_lower, re.IGNORECASE)
    )

    if hr_score > product_score:
        return 'hr'
    elif product_score > hr_score:
        return 'product'

    # Use intent to decide
    intent = detect_intent(message)

    if intent.startswith('birthday_') or intent.startswith('occasion_') or intent.startswith('game_'):
        return 'hr'
    elif intent.startswith('task_') or intent.startswith('project_'):
        return 'product'

    return 'unknown'


def extract_task_id(message: str) -> int | None:
    """Extract task ID from message."""
    patterns = [r'task[- ]?(\d+)', r'#(\d+)']
    for pattern in patterns:
        match = re.search(pattern, message, re.IGNORECASE)
        if match:
            return int(match.group(1))
    return None


def extract_project_id(message: str) -> int | None:
    """Extract project ID from message."""
    patterns = [r'project[- ]?(\d+)', r'proj[- ]?(\d+)']
    for pattern in patterns:
        match = re.search(pattern, message, re.IGNORECASE)
        if match:
            return int(match.group(1))
    return None


def extract_leave_id(message: str) -> int | None:
    """Extract leave request ID from message (legacy)."""
    patterns = [r'leave[- ]?(\d+)', r'request[- ]?#?(\d+)']
    for pattern in patterns:
        match = re.search(pattern, message, re.IGNORECASE)
        if match:
            return int(match.group(1))
    return None
