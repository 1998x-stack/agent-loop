#!/bin/bash
# Agent Loop Console — container entrypoint
set -e

# Set defaults
export IAUTO_BASE_URL="${IAUTO_BASE_URL:-https://iagent.iauto.com/v1}"
export IAUTO_MODEL="${IAUTO_MODEL:-iagent/standard}"
export CONSOLE_PORT="${CONSOLE_PORT:-8080}"

# Auto-configure opencode provider
mkdir -p ~/.config/opencode

if [ ! -f ~/.config/opencode/opencode.jsonc ]; then
  cat > ~/.config/opencode/opencode.jsonc << 'OPENCODE_CONFIG'
{
  "permission": {
    "external_directory": {
      "/tasks/*": "allow"
    }
  },
  "provider": {
    "agent-loop": {
      "name": "Agent Loop (IAgent)",
      "options": {
        "baseURL": "{env:IAUTO_BASE_URL}",
        "apiKey": "{env:IAUTO_API_KEY}"
      },
      "models": {
        "standard": {
          "id": "iagent/standard",
          "name": "IAgent Standard"
        }
      }
    }
  }
}
OPENCODE_CONFIG
  echo "[entrypoint] opencode provider configured: agent-loop"
else
  echo "[entrypoint] opencode config already exists, skipping"
fi

# Ensure /tasks directory exists
mkdir -p /tasks

# Start server
echo "[entrypoint] Starting Agent Loop Console on port ${CONSOLE_PORT}"
cd /app/backend
exec uvicorn app.main:create_app \
  --factory \
  --host 0.0.0.0 \
  --port "${CONSOLE_PORT}" \
  --workers 1 \
  --log-level info
