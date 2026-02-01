# Super Agent - Multi-Agent Slack Bot

A powerful Slack bot powered by **LangGraph** with AI superhero agents for workplace automation. Each agent specializes in different domains and can collaborate to handle complex requests.

## Features

### AI Agents (Justice League)

| Agent | Role | Capabilities |
|-------|------|--------------|
| **Superman** | Supervisor | Routes requests, coordinates agents, handles greetings |
| **Wonder Woman** | HR & Engagement | Birthdays, celebrations, team games, leaderboards |
| **Batman** | Projects & Tasks | Project management, task tracking, dashboards |
| **The Flash** | Scheduling | Reminders, alarms, recurring schedules |
| **Custom Agents** | User-defined | Create your own specialized agents |

### Core Capabilities

- **Intelligent Routing**: Messages automatically routed to the right specialist agent
- **Conversation Memory**: Maintains context across messages using LangGraph checkpointing
- **Agent Collaboration**: Agents can hand off requests to each other
- **Skill Learning**: Teach the bot new skills with `/learn` command
- **Custom Agents**: Create specialized agents on the fly with `/create-agent`
- **Channel-Aware Reminders**: Reminders set in channels are delivered to that channel
- **User Onboarding**: Interactive step-by-step onboarding with buttons
- **Proactive Messaging**: Agents can send messages to users/channels

### Slash Commands

| Command | Description |
|---------|-------------|
| `/help` | Complete guide to all features |
| `/tasks` | View your tasks |
| `/projects` | List projects |
| `/dashboard` | Project dashboard with analytics |
| `/birthday` | Birthday management |
| `/game` | Start a team game |
| `/leaderboard` | Game rankings |
| `/capabilities` | View all bot capabilities and learned skills |
| `/learn` | Teach new skills to the bot |
| `/create-agent` | Create a custom agent |
| `/list-agents` | View all agents |
| `/edit-agent` | Modify a custom agent |
| `/delete-agent` | Remove a custom agent |
| `/onboard` | User onboarding |
| `/onboard-project` | Create project with phases |
| `/channel` | Configure bot channels (admin) |
| `/announce` | Post announcements (admin) |

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                      Slack Gateway                          │
│                   (Socket Mode / HTTP)                      │
└─────────────────────┬───────────────────────────────────────┘
                      │
                      ▼
┌─────────────────────────────────────────────────────────────┐
│                   LangGraph Workflow                        │
│  ┌──────────────────────────────────────────────────────┐  │
│  │                  Superman (Supervisor)                │  │
│  │         Intelligent Routing + Follow-up Detection     │  │
│  └──────────┬──────────┬──────────┬──────────┬─────────┘  │
│             │          │          │          │             │
│             ▼          ▼          ▼          ▼             │
│  ┌──────────────┐ ┌──────────┐ ┌────────┐ ┌──────────┐    │
│  │ Wonder Woman │ │  Batman  │ │  Flash │ │  Custom  │    │
│  │     (HR)     │ │(Product) │ │(Sched) │ │  Agents  │    │
│  └──────────────┘ └──────────┘ └────────┘ └──────────┘    │
│             │          │          │          │             │
│             └──────────┴──────────┴──────────┘             │
│                        │                                    │
│                        ▼                                    │
│  ┌──────────────────────────────────────────────────────┐  │
│  │                   Tool Nodes                          │  │
│  │  HR | Product | Scheduler | Messaging | Learning      │  │
│  └──────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
                      │
                      ▼
┌─────────────────────────────────────────────────────────────┐
│                     SQLite Database                         │
│   Users | Projects | Tasks | Skills | Reminders | Agents   │
└─────────────────────────────────────────────────────────────┘
```

## Tech Stack

- **Python 3.11+**
- **LangGraph** - Agent orchestration with state management & memory
- **LangChain** - LLM integration and tool binding
- **OpenAI GPT-4o** - Language model
- **Slack Bolt** - Slack integration (Socket Mode)
- **SQLite** - Persistent storage
- **ChromaDB** - Vector store for semantic search (optional)

## Installation

### Prerequisites

- Python 3.11 or higher
- Slack workspace with admin access
- OpenAI API key

### 1. Clone the Repository

```bash
git clone https://github.com/stylabs/super-agent.git
cd super-agent
```

### 2. Create Virtual Environment

```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure Environment

Create a `.env` file in the project root:

```env
# Slack Configuration
SLACK_BOT_TOKEN=xoxb-your-bot-token
SLACK_APP_TOKEN=xapp-your-app-token
SLACK_SIGNING_SECRET=your-signing-secret

# OpenAI Configuration
OPENAI_API_KEY=your-openai-api-key
OPENAI_MODEL=gpt-4o

# Database
DATABASE_PATH=data/agents.db

# Optional
DEBUG=false
STANDUP_TIME=10:00
REMINDER_TIME=09:00
```

### 5. Slack App Setup

1. Go to [api.slack.com/apps](https://api.slack.com/apps)
2. Create a new app and configure:

**Bot Token Scopes:**
- `app_mentions:read`
- `chat:write`
- `commands`
- `im:history`
- `im:read`
- `im:write`
- `users:read`
- `users:read.email`

**Event Subscriptions:**
- `app_mention`
- `message.im`

**Slash Commands:** All commands listed above

3. Enable Socket Mode and create App-Level Token
4. Install to your workspace

### 6. Initialize Database

```bash
python main.py --init-db --seed
```

### 7. Run the Bot

```bash
python main.py
```

## Usage Examples

### Project Management (Batman)

```
User: create project Website Redesign
Bot: ✅ Created project "Website Redesign" [PROJECT-1] with software template...

User: create task Review homepage design, high priority, due tomorrow
Bot: ✅ Task created: "Review homepage design" [TASK-1]
     Assigned to: You | Priority: High | Due: Tomorrow
```

### Reminders (The Flash)

```
User: remind me in 30 minutes to check the deployment
Bot: ⏰ Reminder #1 set for 11:30 AM - "check the deployment"

User: set a daily standup reminder at 10am
Bot: ✅ Daily standup reminder set for 10:00 AM

# In a channel:
User: @SuperBot remind me in 1 hour about the meeting
Bot: ⏰ Reminder set - will notify this channel at 12:00 PM
```

### HR & Games (Wonder Woman)

```
User: set my birthday to June 15
Bot: 🎂 Birthday saved! We'll celebrate on June 15!

User: let's play trivia
Bot: 🎮 Let's play! Here's your question...
```

### Teaching Skills

```
/learn name:quick_task triggers:qt,quick task do:Create a task with high priority due today

User: qt Review the PR
Bot: ✅ Task created: "Review the PR" - High Priority - Due Today
```

### Custom Agents

```
/create-agent name:support display:Support Bot keywords:help,issue,bug desc:Handles support tickets

User: I have a bug in the login page
Bot: [Support Bot handles the request]
```

### Proactive Messaging

Agents can send messages to users:
```
# Agent sends notification to a user
Bot → John: 📋 Reminder: Your task "Fix login bug" is due tomorrow!
```

## Project Structure

```
multi-agent-mvp/
├── main.py                 # Application entry point
├── config.py               # Configuration management
├── requirements.txt        # Python dependencies
├── .env                    # Environment variables (create this)
├── README.md               # This file
│
├── database/
│   ├── __init__.py
│   ├── db.py              # Database operations
│   ├── schema.sql         # Database schema
│   └── seed_data.py       # Sample data
│
├── gateway/
│   ├── __init__.py
│   └── slack_gateway.py   # Slack handlers & onboarding
│
├── graph/
│   ├── __init__.py
│   ├── state.py           # LangGraph state definitions
│   ├── graph.py           # Graph workflow & memory
│   ├── agents.py          # Agent nodes and prompts
│   ├── tools.py           # LangChain tools
│   └── vector_store.py    # ChromaDB integration
│
├── utils/
│   ├── __init__.py
│   └── scheduler.py       # Background scheduler
│
└── data/
    └── agents.db          # SQLite database
```

## Key Features Explained

### Conversation Memory
- Uses LangGraph's MemorySaver checkpointer
- Maintains context within conversations
- Follow-up messages understand previous context
- Example: "yes, create it" works after discussing a project

### Intelligent Routing
- Keyword-based routing for fast response
- LLM-based routing for ambiguous requests
- Follow-up detection routes to the same agent
- Custom agent matching by keywords

### User Onboarding
- Interactive step-by-step flow with buttons
- Collects: Birthday (day/month), Role, Department
- All features blocked until onboarding complete
- No typing required - just click buttons

### Skill Learning
- Teach new skills with trigger phrases
- Skills executed automatically when triggered
- Assign skills to specific agents (HR, Product, etc.)

## Configuration Options

| Variable | Description | Default |
|----------|-------------|---------|
| `SLACK_BOT_TOKEN` | Slack bot OAuth token | Required |
| `SLACK_APP_TOKEN` | Slack app-level token | Required |
| `SLACK_SIGNING_SECRET` | Slack signing secret | Required |
| `OPENAI_API_KEY` | OpenAI API key | Required |
| `OPENAI_MODEL` | OpenAI model | `gpt-4o` |
| `DATABASE_PATH` | SQLite database path | `data/agents.db` |
| `DEBUG` | Enable debug logging | `false` |

## Troubleshooting

### Bot not responding
1. Check Socket Mode is enabled
2. Verify event subscriptions
3. Check logs for errors

### Database issues
```bash
rm data/agents.db
python main.py --init-db --seed
```

### Reset user for testing
```bash
sqlite3 data/agents.db "DELETE FROM users;"
```

## License

MIT License

## Built With

- [LangGraph](https://github.com/langchain-ai/langgraph) - Agent orchestration
- [LangChain](https://github.com/langchain-ai/langchain) - LLM framework
- [OpenAI](https://openai.com/) - GPT-4o model
- [Slack Bolt](https://slack.dev/bolt-python/) - Slack SDK
