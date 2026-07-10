#!/usr/bin/env bash
set -euo pipefail

# Auto-run loop until all features pass
# Usage: ./loop/auto.sh

MAX_ITERATIONS="${MAX_ITERATIONS:-100}"

# Validate dependencies
if ! command -v python3 &>/dev/null && ! command -v python &>/dev/null; then
    echo "Error: python3 (or python) is required but not found in PATH" >&2
    exit 1
fi
PYTHON="$(command -v python3 || command -v python)"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR/.."

check_remaining() {
    "$PYTHON" -c "
import json, sys
with open('feature_list.json') as f:
    data = json.load(f)
pending = [f['id'] for f in data['features'] if not f['passes']]
if pending:
    print(f'{len(pending)} remaining: {\" \".join(pending[:5])}{\"...\" if len(pending)>5 else \"\"}')
    sys.exit(1)
else:
    print('ALL DONE')
    sys.exit(0)
"
}

echo "============================================"
echo " Auto-Loop: running until all features pass"
echo " Max iterations: $MAX_ITERATIONS"
echo "============================================"
echo ""

ITERATION=1
while [ "$ITERATION" -le "$MAX_ITERATIONS" ]; do
    echo "--- Iteration $ITERATION ---"

    if check_remaining; then
        # All features pass — done
        break
    fi

    echo ""
    if ./loop/run.sh; then
        echo ""
    else
        rc=$?
        echo ""
        echo "Error: run.sh exited with code $rc at iteration $ITERATION" >&2
        exit $rc
    fi

    ITERATION=$((ITERATION + 1))
done

if [ "$ITERATION" -gt "$MAX_ITERATIONS" ]; then
    echo ""
    echo "============================================"
    echo " Reached max iterations ($MAX_ITERATIONS)."
    echo " Some features may still be pending."
    echo "============================================"
    exit 2
fi

echo ""
echo "============================================"
echo " All features passing. Project complete!"
echo "============================================"
