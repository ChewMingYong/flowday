# FlowDay

**A free, open-source, AI-powered project management tool — a local alternative to Monday.com.**

FlowDay lets teams create workspaces, manage boards, track tasks across Kanban and List views, set deadlines and priorities, and use a built-in local AI assistant to generate tasks, convert SOPs into boards, suggest priorities, summarize project status, and break tasks into subtasks.

**No subscription. No cloud. No data leaves your machine.** All AI features run on a local [Ollama](https://ollama.com) model.

---

## Features

- **Workspaces & Boards** — organize projects into workspaces, each containing multiple Kanban boards
- **Kanban & List views** — drag-and-drop task cards between columns, or browse tasks in a sortable table
- **Task details** — priority, deadline, assignee, tags, and comments
- **Dashboard** — task counts, status/priority breakdown charts, recent activity feed, and overdue tasks
- **AI Assistant** (powered by a local LLM via Ollama):
  - **Quick Add** — describe a task in plain English and AI fills in title, priority, deadline, etc.
  - **SOP to Tasks** — paste a procedure or checklist and AI converts it into a list of tasks
  - **Priority Suggestions** — AI reviews a board and suggests priority changes with reasoning
  - **Board Summary** — AI generates a written status summary of a board
  - **Generate Subtasks** — AI breaks a task down into a checklist of subtasks

---

## Tech Stack

- **Backend**: FastAPI, SQLModel, SQLite
- **Frontend**: Next.js (App Router), React, Tailwind CSS, Recharts, `@hello-pangea/dnd`
- **AI**: [Ollama](https://ollama.com) running `llama3.1:8b` locally

---

## Prerequisites

- [Python 3.10+](https://www.python.org/)
- [Node.js 18+](https://nodejs.org/) and npm
- [Ollama](https://ollama.com) installed, with the `llama3.1:8b` model pulled:
  ```
  ollama pull llama3.1:8b
  ```

---

## Setup

### 1. Backend

From the project root:

```bash
cd backend

# Create and activate a virtual environment (conda example)
conda create -n flowday python=3.10
conda activate flowday

# Install dependencies
pip install -r ../requirements.txt
```

Copy `.env.example` to `.env` in the project root and adjust if needed (defaults work out of the box):

```bash
cp ../.env.example ../.env
```

Start the API server:

```bash
uvicorn main:app --reload --port 8000
```

The backend will create `flowday.db` (SQLite) automatically on first run, and is available at `http://localhost:8000`.

### 2. Frontend

In a separate terminal:

```bash
cd frontend
npm install
npm run dev
```

The app is available at `http://localhost:3000`.

### 3. Ollama

Make sure Ollama is running and the model is available:

```bash
ollama serve
ollama pull llama3.1:8b
```

The backend connects to Ollama at `http://localhost:11434` by default (configurable via `OLLAMA_BASE_URL` in `.env`).

---

## Configuration

Environment variables (see `.env.example`):

| Variable | Default | Description |
|---|---|---|
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Ollama API endpoint |
| `LLM_MODEL` | `llama3.1:8b` | Model used for all AI features |
| `DATABASE_URL` | `./flowday.db` | SQLite database path |
| `FRONTEND_URL` | `http://localhost:3000` | Allowed CORS origin for the frontend |

---

## Project Structure

```
flowday/
├── backend/          # FastAPI app, SQLModel models, routers, AI engine
├── frontend/         # Next.js app, components, API client
├── requirements.txt  # Python dependencies
└── .env.example      # Environment variable template
```

---

## License

MIT
