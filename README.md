# LexGuard

> **AI-powered legal document intelligence platform.**
> Upload contracts, extract clauses automatically, score risk with GPT-4o, and query your documents in plain English.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                          CLIENT LAYER                               │
│   Next.js 14 (App Router) · TypeScript · Tailwind CSS              │
│   /dashboard  /documents/[id]  WebSocket real-time updates         │
└────────────────────────┬────────────────────────────────────────────┘
                         │ HTTPS / WSS
┌────────────────────────▼────────────────────────────────────────────┐
│                        API LAYER (FastAPI)                          │
│                                                                     │
│  POST /upload  →  S3 stream  →  DB(queued)  →  RabbitMQ publish   │
│  GET  /analysis            WebSocket /ws/{document_id}             │
│  POST /chat   →  SSE stream (GPT-4o + clause context)             │
│  GET  /admin/audit-logs    POST /admin/policy-rules               │
│                                                                     │
│  Auth: Auth0 JWT (RS256)   Rate-limit: Redis sliding window       │
└───────┬────────────────────────────────┬────────────────────────────┘
        │ asyncpg                        │ aio-pika
┌───────▼──────────┐         ┌───────────▼──────────────────────────┐
│   PostgreSQL 16  │         │            RabbitMQ 3.13             │
│                  │         │   Queue: lexguard_documents           │
│  organizations   │         └──────────────┬───────────────────────┘
│  users           │                        │ AMQP
│  documents       │         ┌──────────────▼───────────────────────┐
│  clauses         │         │         CELERY WORKER                │
│  audit_logs      │         │                                      │
└───────▲──────────┘         │  process_document()                  │
        │ SQLAlchemy          │    ├─ S3 download                   │
        │ (sync write)        │    ├─ OCR (AWS Textract)            │
        │                     │    ├─ Text extract (pdfplumber/docx) │
        └─────────────────────│    └─ chunk_text() → parser        │
                              │                                      │
                              │  run_inference()                     │
                              │    ├─ classify_clause() [GPT-4o]    │
                              │    ├─ hardcoded_rules()              │
                              │    ├─ embed_texts() [Ada-3-small]   │
                              │    ├─ Pinecone upsert               │
                              │    ├─ PostgreSQL persist            │
                              │    └─ WebSocket broadcast           │
                              └──────────────────────────────────────┘

External services:
  AWS S3          — document storage
  AWS Textract    — OCR for scanned PDFs / images
  OpenAI GPT-4o   — clause classification + chat
  OpenAI Ada      — text-embedding-3-small embeddings
  Pinecone        — vector store for clause similarity search
  Auth0           — JWT authentication + RBAC
  Redis           — rate limiting + Celery result backend
  Flower UI       — http://localhost:5555 (Celery monitoring)
  RabbitMQ UI     — http://localhost:15672 (queue monitoring)
```

---

## Prerequisites

| Tool | Version |
|---|---|
| Docker Desktop | ≥ 24 |
| Docker Compose | ≥ 2.20 |
| Python | 3.11+ (for local dev only) |
| Node.js | 18+ (for frontend) |
| npm | 9+ |

---

## Quick Start

### 1. Clone & configure

```bash
git clone https://github.com/your-org/lexguard.git
cd lexguard

# Copy the env template and fill in your credentials
cp .env.example .env
# Edit .env — add Auth0, OpenAI, Pinecone, AWS keys
```

### 2. Start all services

```bash
docker compose up --build -d
```

Services started:
| Service | URL |
|---|---|
| FastAPI | http://localhost:8000 |
| API Docs (Swagger) | http://localhost:8000/docs |
| API Docs (Redoc) | http://localhost:8000/redoc |
| Flower (Celery) | http://localhost:5555 |
| RabbitMQ UI | http://localhost:15672 |
| Postgres | localhost:5432 |
| Redis | localhost:6379 |

### 3. Run database migrations

```bash
docker compose exec fastapi alembic upgrade head
```

### 4. Seed demo data

```bash
docker compose exec fastapi python scripts/seed.py
```

Outputs an org ID, admin user, and viewer user with their Auth0 sub values.

### 5. Start the frontend

```bash
cd frontend
cp .env.local.example .env.local   # or edit .env.local directly
npm install
npm run dev
# → http://localhost:3000
```

---

## Local Development (without Docker)

```bash
# Backend
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements.txt

# Start Postgres, Redis, and RabbitMQ separately:
docker compose up postgres redis rabbitmq -d

# Run FastAPI dev server
uvicorn app.main:app --reload --port 8000

# Run Celery worker (separate terminal)
celery -A app.workers.celery_app worker --loglevel=info --concurrency=2

# Run Flower (separate terminal)
celery -A app.workers.celery_app flower --port=5555
```

---

## Running Tests

```bash
pip install pytest pytest-asyncio httpx
pytest tests/ -v
```

---

## Key Environment Variables

| Variable | Description |
|---|---|
| `OPENAI_API_KEY` | GPT-4o + embedding access |
| `PINECONE_API_KEY` | Vector store for clause similarity |
| `AUTH0_DOMAIN` | Auth0 tenant domain |
| `AWS_ACCESS_KEY_ID` | S3 + Textract credentials |
| `S3_BUCKET_NAME` | Document storage bucket |
| `CELERY_BROKER_URL` | RabbitMQ AMQP URL |
| `REDIS_URL` | Redis for rate limiting + results |
| `FLOWER_USER` / `FLOWER_PASSWORD` | Flower UI basic auth |

See `.env.example` for the complete list with descriptions.

---

## API Reference

| Method | Path | Auth | Description |
|---|---|---|---|
| `POST` | `/api/v1/documents/upload` | Bearer | Upload PDF/DOCX/TXT/PNG/JPEG |
| `GET` | `/api/v1/documents/{id}/analysis` | Bearer | Full analysis with clauses |
| `POST` | `/api/v1/documents/{id}/chat` | Bearer | SSE chat stream |
| `WS` | `/ws/{document_id}?token=` | JWT query | Real-time status events |
| `GET` | `/api/v1/admin/organizations` | Admin | List all orgs |
| `GET` | `/api/v1/admin/audit-logs` | Admin | Paginated audit trail |
| `POST` | `/api/v1/admin/policy-rules` | Admin | Create rule override |
| `GET` | `/health` | None | Health check |

---

## Document Processing Pipeline

```
Upload → S3 → RabbitMQ → Celery Worker
                              │
                    ┌─────────▼─────────┐
                    │  Text Extraction   │
                    │  pdfplumber/docx   │
                    │  AWS Textract OCR  │
                    └─────────┬─────────┘
                              │
                    ┌─────────▼─────────┐
                    │  Structural Parse  │
                    │  chunk_text()      │
                    └─────────┬─────────┘
                              │
                    ┌─────────▼─────────┐
                    │  GPT-4o Classify   │
                    │  + Hardcoded Rules │
                    │  + Embedding       │
                    └─────────┬─────────┘
                              │
                    ┌─────────▼─────────┐
                    │  Pinecone Upsert   │
                    │  Postgres Persist  │
                    │  WS Broadcast      │
                    └───────────────────┘
```

---

## Project Structure

```
lexguard/
├── app/
│   ├── api/v1/
│   │   ├── documents.py      # Upload + analysis endpoints
│   │   ├── chat.py           # SSE chat endpoint
│   │   ├── admin.py          # Admin-only routes
│   │   └── ws.py             # WebSocket endpoint
│   ├── auth/                 # Auth0 JWT validation
│   ├── core/
│   │   ├── audit.py          # Audit log writer
│   │   ├── rate_limiter.py   # Redis sliding window
│   │   ├── pinecone_client.py
│   │   ├── queue.py          # RabbitMQ publisher
│   │   ├── s3.py             # AWS S3 wrapper
│   │   └── websocket_manager.py
│   ├── db/
│   │   ├── base.py           # SQLAlchemy engine + session
│   │   └── models.py         # ORM models
│   ├── llm/
│   │   ├── classifier.py     # GPT-4o clause classifier
│   │   ├── embeddings.py     # OpenAI batch embeddings
│   │   ├── hardcoded_rules.py
│   │   └── rag_benchmark.py  # Phase 2 benchmark stub
│   ├── workers/
│   │   ├── celery_app.py
│   │   ├── inference.py      # Full inference pipeline
│   │   ├── ocr.py            # AWS Textract
│   │   ├── parser.py         # Text chunker
│   │   └── tasks.py          # process_document task
│   ├── config.py
│   └── main.py
├── frontend/                 # Next.js 14 App Router
│   ├── app/
│   ├── components/
│   └── lib/
├── scripts/
│   └── seed.py
├── Dockerfile
├── docker-compose.yml
├── .env.example
└── requirements.txt
```

---

## License

Proprietary — LexGuard © 2025. All rights reserved.
