-- Users table
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slack_id TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    email TEXT,
    role TEXT NOT NULL DEFAULT 'employee',
    manager_id INTEGER,
    birthday DATE,
    department TEXT,
    timezone TEXT DEFAULT 'Asia/Kolkata',
    onboarding_completed BOOLEAN DEFAULT 0,
    onboarding_step INTEGER DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (manager_id) REFERENCES users(id)
);

-- Projects table (enhanced with phases support)
CREATE TABLE IF NOT EXISTS projects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    description TEXT,
    owner_id INTEGER NOT NULL,
    status TEXT DEFAULT 'active',  -- 'active', 'on_hold', 'completed', 'archived'
    current_phase_id INTEGER,
    start_date DATE,
    end_date DATE,
    methodology TEXT DEFAULT 'kanban',  -- 'kanban', 'scrum', 'waterfall'
    sprint_duration INTEGER DEFAULT 14,  -- days per sprint if scrum
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (owner_id) REFERENCES users(id)
);

-- Project Phases (Jira-like workflow)
CREATE TABLE IF NOT EXISTS project_phases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    description TEXT,
    phase_order INTEGER NOT NULL,  -- Order in the workflow
    status TEXT DEFAULT 'pending',  -- 'pending', 'in_progress', 'completed'
    start_date DATE,
    end_date DATE,
    actual_start_date DATE,
    actual_end_date DATE,
    color TEXT DEFAULT '#3498db',  -- For dashboard display
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (project_id) REFERENCES projects(id)
);

-- Default phase templates
CREATE TABLE IF NOT EXISTS phase_templates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    template_name TEXT NOT NULL,  -- 'software', 'marketing', 'design', etc.
    phase_name TEXT NOT NULL,
    phase_order INTEGER NOT NULL,
    default_duration_days INTEGER DEFAULT 7,
    color TEXT DEFAULT '#3498db'
);

-- Insert default phase templates
INSERT OR IGNORE INTO phase_templates (template_name, phase_name, phase_order, default_duration_days, color) VALUES
    ('software', 'Planning', 1, 7, '#9b59b6'),
    ('software', 'Design', 2, 14, '#3498db'),
    ('software', 'Development', 3, 21, '#2ecc71'),
    ('software', 'Testing', 4, 14, '#f39c12'),
    ('software', 'Review', 5, 7, '#e74c3c'),
    ('software', 'Deployment', 6, 3, '#1abc9c'),
    ('marketing', 'Research', 1, 7, '#9b59b6'),
    ('marketing', 'Strategy', 2, 7, '#3498db'),
    ('marketing', 'Content Creation', 3, 14, '#2ecc71'),
    ('marketing', 'Review & Approval', 4, 7, '#f39c12'),
    ('marketing', 'Launch', 5, 3, '#e74c3c'),
    ('design', 'Discovery', 1, 7, '#9b59b6'),
    ('design', 'Wireframing', 2, 7, '#3498db'),
    ('design', 'Visual Design', 3, 14, '#2ecc71'),
    ('design', 'Prototyping', 4, 7, '#f39c12'),
    ('design', 'Handoff', 5, 3, '#1abc9c');

-- Project Sprints (for Scrum methodology)
CREATE TABLE IF NOT EXISTS project_sprints (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL,
    sprint_number INTEGER NOT NULL,
    name TEXT,
    goal TEXT,
    start_date DATE NOT NULL,
    end_date DATE NOT NULL,
    status TEXT DEFAULT 'planned',  -- 'planned', 'active', 'completed'
    velocity INTEGER,  -- Story points completed
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (project_id) REFERENCES projects(id)
);

-- Project Knowledge Base (for vector learning)
CREATE TABLE IF NOT EXISTS project_knowledge (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL,
    knowledge_type TEXT NOT NULL,  -- 'decision', 'blocker', 'lesson', 'requirement', 'note'
    title TEXT NOT NULL,
    content TEXT NOT NULL,
    tags TEXT,  -- JSON array of tags
    created_by INTEGER,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (project_id) REFERENCES projects(id),
    FOREIGN KEY (created_by) REFERENCES users(id)
);

-- Project members
CREATE TABLE IF NOT EXISTS project_members (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    role TEXT DEFAULT 'member',  -- 'owner', 'lead', 'member'
    added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (project_id) REFERENCES projects(id),
    FOREIGN KEY (user_id) REFERENCES users(id),
    UNIQUE(project_id, user_id)
);

-- Indian Occasions/Events table
CREATE TABLE IF NOT EXISTS occasions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    date DATE NOT NULL,
    description TEXT,
    wish_template TEXT,
    is_recurring BOOLEAN DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Birthday wishes tracking
CREATE TABLE IF NOT EXISTS birthday_wishes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    wished_by INTEGER,
    wish_message TEXT,
    year INTEGER NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id),
    FOREIGN KEY (wished_by) REFERENCES users(id)
);

-- Occasion wishes tracking
CREATE TABLE IF NOT EXISTS occasion_wishes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    occasion_id INTEGER NOT NULL,
    channel_id TEXT,
    wish_message TEXT,
    year INTEGER NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (occasion_id) REFERENCES occasions(id)
);

-- Team Games table (enhanced)
CREATE TABLE IF NOT EXISTS team_games (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    description TEXT,
    game_type TEXT NOT NULL,  -- 'trivia_tournament', 'word_chain', 'team_quiz', 'debate', 'story_builder', 'code_golf', 'design_challenge'
    difficulty TEXT DEFAULT 'medium',  -- 'easy', 'medium', 'hard'
    min_players INTEGER DEFAULT 2,
    max_players INTEGER DEFAULT 20,
    duration_minutes INTEGER DEFAULT 15,
    points_per_correct INTEGER DEFAULT 10,
    bonus_points INTEGER DEFAULT 5,
    is_active BOOLEAN DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Game sessions (enhanced with rounds)
CREATE TABLE IF NOT EXISTS game_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id INTEGER NOT NULL,
    channel_id TEXT NOT NULL,
    status TEXT DEFAULT 'waiting',  -- 'waiting', 'active', 'paused', 'completed'
    current_round INTEGER DEFAULT 0,
    total_rounds INTEGER DEFAULT 5,
    started_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    ended_at TIMESTAMP,
    winner_id INTEGER,
    winning_team TEXT,  -- For team games
    FOREIGN KEY (game_id) REFERENCES team_games(id),
    FOREIGN KEY (winner_id) REFERENCES users(id)
);

-- Game participation/scores (enhanced)
CREATE TABLE IF NOT EXISTS game_scores (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    team_name TEXT,  -- For team-based games
    score INTEGER DEFAULT 0,
    correct_answers INTEGER DEFAULT 0,
    streak INTEGER DEFAULT 0,  -- Current winning streak
    best_streak INTEGER DEFAULT 0,
    response_time_ms INTEGER,  -- Average response time
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (session_id) REFERENCES game_sessions(id),
    FOREIGN KEY (user_id) REFERENCES users(id)
);

-- Game questions/challenges pool
CREATE TABLE IF NOT EXISTS game_questions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_type TEXT NOT NULL,
    category TEXT,  -- 'tech', 'general', 'company', 'fun'
    difficulty TEXT DEFAULT 'medium',
    question TEXT NOT NULL,
    correct_answer TEXT NOT NULL,
    wrong_answers TEXT,  -- JSON array
    explanation TEXT,
    points INTEGER DEFAULT 10,
    time_limit_seconds INTEGER DEFAULT 30,
    times_used INTEGER DEFAULT 0,
    times_correct INTEGER DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Leaderboard (all-time stats)
CREATE TABLE IF NOT EXISTS game_leaderboard (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL UNIQUE,
    total_games INTEGER DEFAULT 0,
    games_won INTEGER DEFAULT 0,
    total_points INTEGER DEFAULT 0,
    current_streak INTEGER DEFAULT 0,
    best_streak INTEGER DEFAULT 0,
    achievements TEXT,  -- JSON array of achievement IDs
    rank_title TEXT DEFAULT 'Rookie',  -- 'Rookie', 'Player', 'Pro', 'Champion', 'Legend'
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id)
);

-- Insert sample game questions
INSERT OR IGNORE INTO game_questions (game_type, category, difficulty, question, correct_answer, wrong_answers, points) VALUES
    ('trivia_tournament', 'tech', 'easy', 'What does CSS stand for?', 'Cascading Style Sheets', '["Computer Style Sheets", "Creative Style System", "Coded Style Sheets"]', 10),
    ('trivia_tournament', 'tech', 'medium', 'Which company developed TypeScript?', 'Microsoft', '["Google", "Facebook", "Apple"]', 15),
    ('trivia_tournament', 'tech', 'hard', 'What year was Git first released?', '2005', '["2003", "2007", "2010"]', 20),
    ('trivia_tournament', 'general', 'easy', 'What is the capital of France?', 'Paris', '["London", "Berlin", "Madrid"]', 10),
    ('trivia_tournament', 'general', 'medium', 'Who wrote "1984"?', 'George Orwell', '["Aldous Huxley", "Ray Bradbury", "H.G. Wells"]', 15),
    ('word_chain', 'fun', 'easy', 'Start word: PYTHON', 'PYTHON', '[]', 5),
    ('word_chain', 'fun', 'medium', 'Start word: ALGORITHM', 'ALGORITHM', '[]', 10),
    ('team_quiz', 'tech', 'medium', 'What is the time complexity of binary search?', 'O(log n)', '["O(n)", "O(n²)", "O(1)"]', 15),
    ('team_quiz', 'company', 'easy', 'What year was your company founded?', 'CUSTOM', '[]', 10);

-- Tasks table (with project and phase support)
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    description TEXT,
    project_id INTEGER,  -- NULL for individual tasks
    phase_id INTEGER,    -- Which phase this task belongs to
    sprint_id INTEGER,   -- Which sprint (for Scrum)
    created_by INTEGER NOT NULL,
    assigned_to INTEGER NOT NULL,
    status TEXT DEFAULT 'todo',  -- 'todo', 'in_progress', 'review', 'done', 'blocked'
    priority TEXT DEFAULT 'medium',  -- 'low', 'medium', 'high', 'critical'
    task_type TEXT DEFAULT 'task',  -- 'task', 'bug', 'feature', 'improvement', 'epic'
    story_points INTEGER,  -- For estimation
    due_date DATE,
    start_date DATE,
    estimated_hours REAL,
    actual_hours REAL,
    next_followup_date DATE,
    followup_frequency TEXT DEFAULT 'none',  -- 'none', 'daily', 'weekly', 'custom'
    parent_task_id INTEGER,  -- For subtasks
    tags TEXT,  -- JSON array of tags
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (project_id) REFERENCES projects(id),
    FOREIGN KEY (phase_id) REFERENCES project_phases(id),
    FOREIGN KEY (sprint_id) REFERENCES project_sprints(id),
    FOREIGN KEY (created_by) REFERENCES users(id),
    FOREIGN KEY (assigned_to) REFERENCES users(id),
    FOREIGN KEY (parent_task_id) REFERENCES tasks(id)
);

-- Task timeline/history
CREATE TABLE IF NOT EXISTS task_timeline (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    action TEXT NOT NULL,  -- 'created', 'assigned', 'status_changed', 'comment', 'followup'
    old_value TEXT,
    new_value TEXT,
    comment TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (task_id) REFERENCES tasks(id),
    FOREIGN KEY (user_id) REFERENCES users(id)
);

-- Task followups
CREATE TABLE IF NOT EXISTS task_followups (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    followup_date DATE NOT NULL,
    message TEXT,
    status TEXT DEFAULT 'pending',  -- 'pending', 'sent', 'acknowledged'
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (task_id) REFERENCES tasks(id),
    FOREIGN KEY (user_id) REFERENCES users(id)
);

-- Interaction history
CREATE TABLE IF NOT EXISTS interactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    message TEXT NOT NULL,
    agent TEXT,
    response TEXT,
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id)
);

-- Bot Channels (for announcements, team updates, etc.)
CREATE TABLE IF NOT EXISTS bot_channels (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    channel_id TEXT UNIQUE NOT NULL,
    channel_name TEXT NOT NULL,
    channel_type TEXT NOT NULL,  -- 'announcements', 'birthdays', 'games', 'tasks', 'general'
    is_active BOOLEAN DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- User Preferences (learned over time)
CREATE TABLE IF NOT EXISTS user_preferences (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    preference_key TEXT NOT NULL,
    preference_value TEXT,
    learned_from TEXT,  -- 'explicit' or 'inferred'
    confidence REAL DEFAULT 1.0,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id),
    UNIQUE(user_id, preference_key)
);

-- Vector Embeddings for semantic search
CREATE TABLE IF NOT EXISTS embeddings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    entity_type TEXT NOT NULL,  -- 'task', 'project', 'interaction', 'user_pattern'
    entity_id INTEGER,
    content TEXT NOT NULL,
    embedding BLOB,  -- Serialized vector
    metadata TEXT,   -- JSON metadata
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Message Routing Rules
CREATE TABLE IF NOT EXISTS routing_rules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    message_type TEXT NOT NULL,  -- 'birthday', 'task_update', 'announcement', 'game', 'followup'
    destination TEXT NOT NULL,   -- 'dm', 'channel', 'both'
    channel_type TEXT,           -- Which channel type if destination is 'channel' or 'both'
    priority INTEGER DEFAULT 5,
    is_active BOOLEAN DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Insert default routing rules
INSERT OR IGNORE INTO routing_rules (message_type, destination, channel_type, priority) VALUES
    ('birthday', 'both', 'birthdays', 1),
    ('task_assigned', 'dm', NULL, 2),
    ('task_completed', 'dm', NULL, 3),
    ('task_followup', 'dm', NULL, 4),
    ('announcement', 'channel', 'announcements', 1),
    ('game', 'channel', 'games', 5),
    ('weekly_summary', 'dm', NULL, 5),
    ('project_update', 'channel', 'tasks', 3);

-- ==================== AGENT LEARNING SYSTEM ====================

-- Learned Skills/Tools - User-taught capabilities
CREATE TABLE IF NOT EXISTS agent_skills (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    description TEXT NOT NULL,
    trigger_phrases TEXT NOT NULL,  -- JSON array of phrases that trigger this skill
    skill_type TEXT NOT NULL,       -- 'workflow', 'response', 'tool', 'shortcut'
    instructions TEXT NOT NULL,     -- What the agent should do (natural language)
    example_input TEXT,             -- Example of how to invoke
    example_output TEXT,            -- Example response
    parameters TEXT,                -- JSON schema of parameters if any
    agent TEXT DEFAULT 'all',       -- 'hr', 'product', 'all'
    taught_by INTEGER,              -- User who taught this skill
    usage_count INTEGER DEFAULT 0,
    success_count INTEGER DEFAULT 0,
    is_active BOOLEAN DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (taught_by) REFERENCES users(id)
);

-- Agent Experiences - Learned patterns from interactions
CREATE TABLE IF NOT EXISTS agent_experiences (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pattern_type TEXT NOT NULL,     -- 'success', 'failure', 'preference', 'correction'
    user_message TEXT NOT NULL,
    agent_response TEXT NOT NULL,
    agent TEXT,                     -- Which agent handled this
    intent TEXT,                    -- Detected intent
    outcome TEXT,                   -- 'positive', 'negative', 'neutral'
    user_feedback TEXT,             -- User's feedback if any
    context TEXT,                   -- JSON context data
    learned_action TEXT,            -- What to do differently next time
    user_id INTEGER,
    confidence REAL DEFAULT 0.5,    -- How confident are we in this learning
    times_applied INTEGER DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id)
);

-- User Feedback on Responses - For continuous improvement
CREATE TABLE IF NOT EXISTS agent_feedback (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    message_text TEXT NOT NULL,
    response_text TEXT NOT NULL,
    agent TEXT,
    rating INTEGER,                 -- 1-5 stars or thumbs up/down
    feedback_type TEXT,             -- 'helpful', 'not_helpful', 'incorrect', 'suggestion'
    feedback_text TEXT,             -- Optional detailed feedback
    was_corrected BOOLEAN DEFAULT 0,
    correction_text TEXT,           -- What the correct response should have been
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id)
);

-- Skill Execution Log - Track skill usage
CREATE TABLE IF NOT EXISTS skill_execution_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    skill_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    input_text TEXT,
    output_text TEXT,
    was_successful BOOLEAN,
    execution_time_ms INTEGER,
    error_message TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (skill_id) REFERENCES agent_skills(id),
    FOREIGN KEY (user_id) REFERENCES users(id)
);

-- Create indexes
CREATE INDEX IF NOT EXISTS idx_agent_skills_name ON agent_skills(name);
CREATE INDEX IF NOT EXISTS idx_agent_skills_type ON agent_skills(skill_type);
CREATE INDEX IF NOT EXISTS idx_agent_skills_agent ON agent_skills(agent);
CREATE INDEX IF NOT EXISTS idx_agent_experiences_pattern ON agent_experiences(pattern_type);
CREATE INDEX IF NOT EXISTS idx_agent_experiences_outcome ON agent_experiences(outcome);
CREATE INDEX IF NOT EXISTS idx_agent_feedback_user ON agent_feedback(user_id);
CREATE INDEX IF NOT EXISTS idx_skill_execution_skill ON skill_execution_log(skill_id);

-- ==================== SCHEDULED REMINDERS (The Flash) ====================

-- User-created reminders and alarms
CREATE TABLE IF NOT EXISTS scheduled_reminders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_by INTEGER NOT NULL,              -- User who created the reminder
    target_type TEXT NOT NULL,                -- 'user', 'channel', 'all'
    target_id TEXT,                           -- Slack user ID or channel ID (NULL for 'all')
    message TEXT NOT NULL,                    -- Reminder message
    reminder_type TEXT NOT NULL DEFAULT 'reminder',  -- 'reminder', 'alarm', 'standup', 'recurring'
    scheduled_time TIMESTAMP NOT NULL,        -- When to send
    timezone TEXT DEFAULT 'UTC',              -- User's timezone
    recurrence_pattern TEXT,                  -- NULL for one-time, 'daily', 'weekly', 'weekdays', 'monthly', or cron
    recurrence_end_date DATE,                 -- When recurring reminders stop
    status TEXT DEFAULT 'pending',            -- 'pending', 'sent', 'cancelled', 'failed'
    last_sent_at TIMESTAMP,                   -- When last sent (for recurring)
    send_count INTEGER DEFAULT 0,             -- How many times sent
    metadata TEXT,                            -- JSON for additional data
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (created_by) REFERENCES users(id)
);

-- Reminder delivery log
CREATE TABLE IF NOT EXISTS reminder_delivery_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    reminder_id INTEGER NOT NULL,
    delivered_to TEXT NOT NULL,               -- Slack ID of recipient
    delivery_status TEXT NOT NULL,            -- 'success', 'failed'
    error_message TEXT,
    delivered_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (reminder_id) REFERENCES scheduled_reminders(id)
);

-- Indexes for reminders
CREATE INDEX IF NOT EXISTS idx_reminders_scheduled_time ON scheduled_reminders(scheduled_time);
CREATE INDEX IF NOT EXISTS idx_reminders_status ON scheduled_reminders(status);
CREATE INDEX IF NOT EXISTS idx_reminders_created_by ON scheduled_reminders(created_by);
CREATE INDEX IF NOT EXISTS idx_reminders_type ON scheduled_reminders(reminder_type);
CREATE INDEX IF NOT EXISTS idx_reminder_log_reminder ON reminder_delivery_log(reminder_id);

-- ==================== DYNAMIC AGENTS ====================

-- Custom agent definitions (user-created agents)
CREATE TABLE IF NOT EXISTS custom_agents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT UNIQUE NOT NULL,                -- Internal name (e.g., 'aquaman', 'green_lantern')
    display_name TEXT NOT NULL,               -- Display name (e.g., 'Aquaman', 'Green Lantern')
    description TEXT NOT NULL,                -- What this agent does
    system_prompt TEXT NOT NULL,              -- The agent's system prompt/personality
    routing_keywords TEXT NOT NULL,           -- JSON array of keywords for routing
    routing_description TEXT,                 -- Human-readable routing description for supervisor
    tool_categories TEXT DEFAULT '["learning"]',  -- JSON array: 'hr', 'product', 'scheduler', 'learning', 'custom'
    custom_tools TEXT,                        -- JSON array of custom tool names (from agent_tools table)
    icon TEXT DEFAULT '🤖',                   -- Emoji icon for the agent
    color TEXT DEFAULT '#3498db',             -- Color for UI
    is_active BOOLEAN DEFAULT 1,
    is_system BOOLEAN DEFAULT 0,              -- True for built-in agents (Superman, Batman, etc.)
    can_handoff_to TEXT,                      -- JSON array of agent names this can hand off to
    created_by INTEGER,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (created_by) REFERENCES users(id)
);

-- Custom tools that can be assigned to agents
CREATE TABLE IF NOT EXISTS agent_tools (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT UNIQUE NOT NULL,                -- Tool name (e.g., 'fetch_weather')
    description TEXT NOT NULL,                -- What the tool does
    parameters TEXT,                          -- JSON schema of parameters
    implementation TEXT NOT NULL,             -- How to execute: 'skill:<skill_name>', 'api:<endpoint>', 'code:<function>'
    return_type TEXT DEFAULT 'dict',          -- Expected return type
    agent_id INTEGER,                         -- NULL means available to all, otherwise specific agent
    is_active BOOLEAN DEFAULT 1,
    created_by INTEGER,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (agent_id) REFERENCES custom_agents(id),
    FOREIGN KEY (created_by) REFERENCES users(id)
);

-- Agent interaction log (for learning/analytics)
CREATE TABLE IF NOT EXISTS agent_interactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    agent_name TEXT NOT NULL,
    user_id INTEGER,
    user_message TEXT NOT NULL,
    agent_response TEXT,
    tools_used TEXT,                          -- JSON array of tools used
    success BOOLEAN DEFAULT 1,
    response_time_ms INTEGER,
    feedback_rating INTEGER,                  -- 1-5 rating if provided
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id)
);

-- Indexes for dynamic agents
CREATE INDEX IF NOT EXISTS idx_custom_agents_name ON custom_agents(name);
CREATE INDEX IF NOT EXISTS idx_custom_agents_active ON custom_agents(is_active);
CREATE INDEX IF NOT EXISTS idx_agent_tools_agent ON agent_tools(agent_id);
CREATE INDEX IF NOT EXISTS idx_agent_interactions_agent ON agent_interactions(agent_name);

-- Insert built-in agents as system agents (for reference, actual logic is hardcoded)
INSERT OR IGNORE INTO custom_agents (name, display_name, description, system_prompt, routing_keywords, routing_description, tool_categories, icon, is_system) VALUES
    ('superman', 'Superman', 'Supervisor and coordinator', 'You are Superman, the coordinator...', '["help", "hi", "hello", "capabilities"]', 'Greetings, help, and general queries', '["learning"]', '🦸‍♂️', 1),
    ('wonder_woman', 'Wonder Woman', 'HR and engagement specialist', 'You are Wonder Woman...', '["birthday", "celebration", "game", "leaderboard", "occasion", "festival"]', 'Birthdays, celebrations, games, festivals', '["hr", "learning"]', '🦸‍♀️', 1),
    ('batman', 'Batman', 'Projects and tasks specialist', 'You are Batman...', '["task", "project", "dashboard", "assign", "priority", "deadline"]', 'Projects, tasks, assignments, deadlines', '["product", "learning"]', '🦇', 1),
    ('flash', 'The Flash', 'Scheduling and reminders specialist', 'You are The Flash...', '["remind", "alarm", "schedule", "standup", "notification", "timer"]', 'Reminders, alarms, scheduling, notifications', '["scheduler", "learning"]', '⚡', 1);

CREATE INDEX IF NOT EXISTS idx_bot_channels_type ON bot_channels(channel_type);
CREATE INDEX IF NOT EXISTS idx_user_preferences_user ON user_preferences(user_id);
CREATE INDEX IF NOT EXISTS idx_embeddings_type ON embeddings(entity_type);
CREATE INDEX IF NOT EXISTS idx_users_slack_id ON users(slack_id);
CREATE INDEX IF NOT EXISTS idx_project_phases_project ON project_phases(project_id);
CREATE INDEX IF NOT EXISTS idx_project_sprints_project ON project_sprints(project_id);
CREATE INDEX IF NOT EXISTS idx_project_knowledge_project ON project_knowledge(project_id);
CREATE INDEX IF NOT EXISTS idx_tasks_phase ON tasks(phase_id);
CREATE INDEX IF NOT EXISTS idx_tasks_sprint ON tasks(sprint_id);
CREATE INDEX IF NOT EXISTS idx_game_questions_type ON game_questions(game_type);
CREATE INDEX IF NOT EXISTS idx_game_leaderboard_points ON game_leaderboard(total_points DESC);
CREATE INDEX IF NOT EXISTS idx_users_birthday ON users(birthday);
CREATE INDEX IF NOT EXISTS idx_projects_owner ON projects(owner_id);
CREATE INDEX IF NOT EXISTS idx_projects_status ON projects(status);
CREATE INDEX IF NOT EXISTS idx_project_members_project ON project_members(project_id);
CREATE INDEX IF NOT EXISTS idx_project_members_user ON project_members(user_id);
CREATE INDEX IF NOT EXISTS idx_occasions_date ON occasions(date);
CREATE INDEX IF NOT EXISTS idx_tasks_project ON tasks(project_id);
CREATE INDEX IF NOT EXISTS idx_tasks_assigned_to ON tasks(assigned_to);
CREATE INDEX IF NOT EXISTS idx_tasks_created_by ON tasks(created_by);
CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status);
CREATE INDEX IF NOT EXISTS idx_tasks_due_date ON tasks(due_date);
CREATE INDEX IF NOT EXISTS idx_tasks_followup ON tasks(next_followup_date);
CREATE INDEX IF NOT EXISTS idx_task_timeline_task_id ON task_timeline(task_id);
CREATE INDEX IF NOT EXISTS idx_task_followups_date ON task_followups(followup_date);
