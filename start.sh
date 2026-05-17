#!/bin/bash

# ==============================================================================
# LEXGUARD — ONE COMMAND STARTUP
# ==============================================================================

set -e

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
BOLD='\033[1m'
NC='\033[0m'

log()   { echo -e "${CYAN}[LEXGUARD]${NC} $1"; }
ok()    { echo -e "${GREEN}[✓]${NC} $1"; }
warn()  { echo -e "${YELLOW}[!]${NC} $1"; }
error() { echo -e "${RED}[✗]${NC} $1"; exit 1; }

echo -e "${BOLD}"
echo "  ██╗     ███████╗██╗  ██╗ ██████╗ ██╗   ██╗ █████╗ ██████╗ ██████╗ "
echo "  ██║     ██╔════╝╚██╗██╔╝██╔════╝ ██║   ██║██╔══██╗██╔══██╗██╔══██╗"
echo "  ██║     █████╗   ╚███╔╝ ██║  ███╗██║   ██║███████║██████╔╝██║  ██║"
echo "  ██║     ██╔══╝   ██╔██╗ ██║   ██║██║   ██║██╔══██║██╔══██╗██║  ██║"
echo "  ███████╗███████╗██╔╝ ██╗╚██████╔╝╚██████╔╝██║  ██║██║  ██║██████╔╝"
echo "  ╚══════╝╚══════╝╚═╝  ╚═╝ ╚═════╝  ╚═════╝ ╚═╝  ╚═╝╚═╝  ╚═╝╚═════╝ "
echo -e "${NC}"
echo -e "${BOLD}  AI-Powered Contract Intelligence Platform${NC}"
echo "  ─────────────────────────────────────────"
echo "  Two free APIs: Groq (LLM) + Google AI Studio (embeddings/OCR)"
echo ""

# ------------------------------------------------------------------------------
# STEP 1 — Check .env exists and required keys are set
# ------------------------------------------------------------------------------
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
BACKEND_DIR="$SCRIPT_DIR"
FRONTEND_DIR="$SCRIPT_DIR/frontend"

if [ ! -f "$BACKEND_DIR/.env" ]; then
  error ".env not found — copy .env.example and fill in GROQ_API_KEY + GOOGLE_AI_STUDIO_API_KEY"
fi

# Source the .env file
set -a
source "$BACKEND_DIR/.env"
set +a

# Validate GROQ_API_KEY
if [[ -z "$GROQ_API_KEY" ]] || [[ "$GROQ_API_KEY" == *"your"* ]] || [[ "$GROQ_API_KEY" == *"here"* ]]; then
  error "GROQ_API_KEY not set in .env — get your free key at https://console.groq.com"
fi
ok "GROQ_API_KEY loaded (model: ${GROQ_BASE_MODEL:-llama-3.3-70b-versatile})"

# Validate GOOGLE_AI_STUDIO_API_KEY
if [[ -z "$GOOGLE_AI_STUDIO_API_KEY" ]] || [[ "$GOOGLE_AI_STUDIO_API_KEY" == *"your"* ]] || [[ "$GOOGLE_AI_STUDIO_API_KEY" == *"here"* ]]; then
  error "GOOGLE_AI_STUDIO_API_KEY not set in .env — get your free key at https://aistudio.google.com"
fi
ok "GOOGLE_AI_STUDIO_API_KEY loaded (embedding: ${GEMINI_EMBEDDING_MODEL:-models/text-embedding-004})"

# ------------------------------------------------------------------------------
# STEP 2 — Create required local directories
# ------------------------------------------------------------------------------
log "Creating local data directories..."
mkdir -p "$BACKEND_DIR/uploads"
mkdir -p "$BACKEND_DIR/data"
mkdir -p "$BACKEND_DIR/logs"
ok "Directories ready: ./uploads  ./data  ./logs"

# ------------------------------------------------------------------------------
# STEP 3 — Detect OS
# ------------------------------------------------------------------------------
OS="$(uname -s)"
log "Detected OS: $OS"

start_service() {
  SERVICE=$1
  if [[ "$OS" == "Darwin" ]]; then
    brew services start "$SERVICE" 2>/dev/null || warn "$SERVICE may already be running"
  else
    sudo service "$SERVICE" start 2>/dev/null || warn "$SERVICE may already be running"
  fi
}

# ------------------------------------------------------------------------------
# STEP 4 — Start infrastructure services
# ------------------------------------------------------------------------------
log "Starting PostgreSQL..."
start_service postgresql
sleep 2
ok "PostgreSQL started"

log "Starting Redis..."
start_service redis-server 2>/dev/null || start_service redis 2>/dev/null
sleep 1
redis-cli ping > /dev/null 2>&1 && ok "Redis started" || warn "Redis ping failed — check manually"

log "Starting RabbitMQ..."
start_service rabbitmq-server
sleep 3
ok "RabbitMQ started"

# ------------------------------------------------------------------------------
# STEP 5 — Create DB if not exists
# ------------------------------------------------------------------------------
log "Checking database..."
DB_EXISTS=$(psql -U postgres -tAc "SELECT 1 FROM pg_database WHERE datname='${DB_NAME:-lexguard_dev}'" 2>/dev/null || echo "0")

if [ "$DB_EXISTS" != "1" ]; then
  log "Creating database and user..."
  psql -U postgres <<-EOSQL
    DO \$\$ BEGIN
      IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = '${DB_USER:-lexguard_user}') THEN
        CREATE USER ${DB_USER:-lexguard_user} WITH PASSWORD '${DB_PASSWORD:-lexguard_password}';
      END IF;
    END \$\$;
    CREATE DATABASE ${DB_NAME:-lexguard_dev} OWNER ${DB_USER:-lexguard_user};
EOSQL
  ok "Database created"
else
  ok "Database exists"
fi

# ------------------------------------------------------------------------------
# STEP 6 — Python virtualenv + dependencies
# ------------------------------------------------------------------------------
cd "$BACKEND_DIR"

if [ ! -d ".venv" ] && [ ! -d "venv" ]; then
  log "Creating Python virtual environment..."
  python3 -m venv .venv
  ok ".venv created"
fi

VENV_DIR=".venv"
[ -d "venv" ] && VENV_DIR="venv"
source "$VENV_DIR/bin/activate"

log "Installing Python dependencies..."
pip install -q --upgrade pip
pip install -q groq google-generativeai Pillow pdf2image
pip install -q -r requirements.txt
ok "Python dependencies installed"

# ------------------------------------------------------------------------------
# STEP 7 — Alembic migrations
# ------------------------------------------------------------------------------
log "Running database migrations..."
alembic upgrade head
ok "Migrations complete"

# ------------------------------------------------------------------------------
# STEP 8 — Seed DB (only if users table empty)
# ------------------------------------------------------------------------------
SEEDED=$(psql -U "${DB_USER:-lexguard_user}" -d "${DB_NAME:-lexguard_dev}" -tAc "SELECT COUNT(*) FROM users" 2>/dev/null || echo "0")
if [ "$SEEDED" -eq "0" ] 2>/dev/null; then
  log "Seeding database with demo data..."
  PYTHONIOENCODING=utf-8 python scripts/seed.py
  ok "Database seeded"
else
  ok "Database already seeded (${SEEDED} users)"
fi

# ------------------------------------------------------------------------------
# STEP 9 — Frontend dependencies
# ------------------------------------------------------------------------------
if [ -d "$FRONTEND_DIR" ]; then
  cd "$FRONTEND_DIR"
  if [ ! -d "node_modules" ]; then
    log "Installing frontend dependencies..."
    npm install --silent
    ok "Frontend dependencies installed"
  else
    ok "node_modules exists"
  fi
fi

# ------------------------------------------------------------------------------
# STEP 10 — Launch all processes
# ------------------------------------------------------------------------------
cd "$BACKEND_DIR"
source "$VENV_DIR/bin/activate"

LOGDIR="$BACKEND_DIR/logs"

log "Starting FastAPI server..."
uvicorn app.main:app --reload --host 0.0.0.0 --port "${API_SERVER_PORT:-8000}" > "$LOGDIR/api.log" 2>&1 &
API_PID=$!
sleep 2
ok "FastAPI running (PID $API_PID) → http://localhost:${API_SERVER_PORT:-8000}"

log "Starting Celery worker..."
celery -A app.core.celery_app worker --loglevel=info > "$LOGDIR/celery.log" 2>&1 &
CELERY_PID=$!
sleep 2
ok "Celery worker running (PID $CELERY_PID)"

log "Starting Flower monitor..."
celery -A app.core.celery_app flower --port=5555 > "$LOGDIR/flower.log" 2>&1 &
FLOWER_PID=$!
sleep 1
ok "Flower running (PID $FLOWER_PID) → http://localhost:5555"

if [ -d "$FRONTEND_DIR" ]; then
  log "Starting Next.js frontend..."
  cd "$FRONTEND_DIR"
  npm run dev > "$LOGDIR/frontend.log" 2>&1 &
  FRONTEND_PID=$!
  sleep 3
  ok "Frontend running (PID $FRONTEND_PID) → http://localhost:3000"
fi

# ------------------------------------------------------------------------------
# STEP 11 — Save PIDs for stop script
# ------------------------------------------------------------------------------
cat > "$BACKEND_DIR/.pids" <<EOF
API_PID=$API_PID
CELERY_PID=$CELERY_PID
FLOWER_PID=${FLOWER_PID:-}
FRONTEND_PID=${FRONTEND_PID:-}
EOF

# ------------------------------------------------------------------------------
# DONE
# ------------------------------------------------------------------------------
echo ""
echo -e "${BOLD}  ─────────────────────────────────────────${NC}"
echo -e "${GREEN}${BOLD}  LEXGUARD IS RUNNING${NC}"
echo -e "${BOLD}  ─────────────────────────────────────────${NC}"
echo ""
echo -e "  ${CYAN}Frontend   ${NC}→  http://localhost:3000"
echo -e "  ${CYAN}API Docs   ${NC}→  http://localhost:${API_SERVER_PORT:-8000}/docs"
echo -e "  ${CYAN}API Health ${NC}→  http://localhost:${API_SERVER_PORT:-8000}/health"
echo -e "  ${CYAN}Tasks      ${NC}→  http://localhost:5555"
echo ""
echo -e "  ${YELLOW}Logs   → $LOGDIR/${NC}"
echo -e "  ${YELLOW}Stop   → bash stop.sh${NC}"
echo ""
echo -e "  ${BOLD}LLM:        ${NC}Groq / ${GROQ_BASE_MODEL:-llama-3.3-70b-versatile}"
echo -e "  ${BOLD}Embeddings: ${NC}Google ${GEMINI_EMBEDDING_MODEL:-models/text-embedding-004}"
echo -e "  ${BOLD}OCR:        ${NC}Gemini Vision / ${GEMINI_VISION_MODEL:-gemini-1.5-flash}"
echo -e "  ${BOLD}Storage:    ${NC}Local filesystem (${LOCAL_UPLOAD_DIR:-./uploads})"
echo -e "  ${BOLD}Vectors:    ${NC}numpy + SQLite (${LOCAL_VECTOR_DB_PATH:-./data/vectors.db})"
echo -e "  ${BOLD}Auth:       ${NC}HS256 JWT (self-signed)"
echo ""
echo -e "  ${YELLOW}Groq rate limit: 6000 tokens/min — pace bulk uploads accordingly${NC}"
echo ""

# Keep script alive, stream API log
trap "bash $(dirname "$0")/stop.sh" INT
log "Streaming API logs (Ctrl+C to stop all services)..."
tail -f "$LOGDIR/api.log"
