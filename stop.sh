#!/bin/bash

# ==============================================================================
# LEXGUARD — STOP ALL SERVICES
# ==============================================================================

RED='\033[0;31m'
GREEN='\033[0;32m'
CYAN='\033[0;36m'
NC='\033[0m'

ok()  { echo -e "${GREEN}[✓]${NC} $1"; }
log() { echo -e "${CYAN}[LEXGUARD]${NC} $1"; }

BACKEND_DIR="$(cd "$(dirname "$0")/backend" && pwd)"
PIDS_FILE="$BACKEND_DIR/.pids"

log "Stopping LexGuard services..."

if [ -f "$PIDS_FILE" ]; then
  source "$PIDS_FILE"
  for PID in $API_PID $CELERY_PID $FLOWER_PID $FRONTEND_PID; do
    if kill -0 "$PID" 2>/dev/null; then
      kill "$PID" && ok "Stopped PID $PID"
    fi
  done
  rm "$PIDS_FILE"
else
  # Fallback: kill by process name
  pkill -f "uvicorn app.main:app" 2>/dev/null && ok "Stopped FastAPI"
  pkill -f "celery.*worker" 2>/dev/null && ok "Stopped Celery"
  pkill -f "celery.*flower" 2>/dev/null && ok "Stopped Flower"
  pkill -f "next dev" 2>/dev/null && ok "Stopped Next.js"
fi

echo ""
echo -e "${GREEN}All LexGuard services stopped.${NC}"
