# Agent Loop Console

A Docker-deployed web console for running AI-powered coding loops. Create a task, describe your project, and let the agent iteratively scope features then implement them one by one — with a real-time dashboard to track progress.

## Quick Start

```bash
git clone https://github.com/1998x-stack/agent-loop-console.git
cd agent-loop-console

# Create .env with your API key
echo 'IAUTO_API_KEY=sk-your-key' > .env

docker-compose up -d
# Open http://localhost:8080
```

## How It Works

1. **Create a task** — give it a name and write a brief project description
2. **Run init** — the Initializer Agent analyzes your description, creates a feature list (`feature_list.json`), a dev environment smoke test (`init.sh`), and a progress log
3. **Execute** — click **Loop Once** to implement one feature, or **Loop Until Done** to run continuously. Each iteration an Execute Agent picks the highest-priority unfinished feature, implements it, verifies it end-to-end, and marks it passing
4. **Dashboard** — watch real-time progress: feature status, session timeline, file tree, and live agent output

## Task Lifecycle

```
chatting → init → execute → done
```

| Status | What happens |
|--------|--------------|
| `chatting` | User writes project description, uploads assets, edits prompts |
| `init` | Initializer Agent scopes the project and creates the feature list |
| `execute` | Execute Agent implements one feature per loop iteration |
| `done` | All features pass — project is complete |

## Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `IAUTO_API_KEY` | Yes | — | API key for the AI provider |
| `IAUTO_BASE_URL` | No | `https://iagent.iauto.com/v1` | API base URL |
| `IAUTO_MODEL` | No | `iagent/standard` | Model ID |
| `CONSOLE_PORT` | No | `8080` | Container port |

## Development

### Backend (Python 3.12 + FastAPI)

```bash
cd backend
pip install -r requirements.txt
uvicorn app.main:create_app --factory --host 0.0.0.0 --port 8080 --reload
python -m pytest tests/ -v
```

### Frontend (React 18 + TypeScript + Vite)

```bash
cd frontend
npm install
npm run dev       # Dev server on :5173, proxies /api to :8080
npm run build     # Production build
```

### Docker

```bash
docker build -t agent-loop-console .
docker run -d -p 8080:8080 -e IAUTO_API_KEY=sk-xxx -v tasks_data:/tasks agent-loop-console
```

## Tech Stack

| Layer | Technology |
|-------|------------|
| Backend | Python 3.12, FastAPI, aiosqlite |
| Frontend | React 18, TypeScript, Vite |
| Real-time | Server-Sent Events (SSE) |
| AI Runtime | opencode CLI (subprocess) |
| Deployment | Single Docker container |
