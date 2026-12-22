# InsureAssist AI

**Insurance Claims & Policy Intelligence Copilot**

InsureAssist AI is a full-stack, multi-tenant insurance operations platform that combines deterministic claims management, hybrid Retrieval-Augmented Generation (RAG) over policy PDFs, and an advisory LangGraph claims investigation agent.

---

## Table of Contents

- [Live Demo](#live-demo)
- [Key Features](#key-features)
- [System Architecture](#system-architecture)
- [Technology Stack](#technology-stack)
- [How It Works](#how-it-works)
- [Security](#security)
- [Project Structure](#project-structure)
- [Local Development Setup](#local-development-setup)
- [Environment Variables](#environment-variables)
- [Deployment](#deployment)
- [Testing](#testing)
- [Demo Workflow](#demo-workflow)
- [Limitations and Future Improvements](#limitations-and-future-improvements)
- [Contributing](#contributing)
- [License](#license)

---

## Live Demo

- **Frontend:** https://insureassist-ai-frontend.onrender.com
- **Backend API:** https://insureassist-ai-api.onrender.com
- **Readiness Check:** `GET https://insureassist-ai-api.onrender.com/api/v1/health/ready`

> **Note:** Both services run on Render's free tier. After periods of inactivity, the first request may experience a cold-start delay (~30–60 seconds) while the container spins up.

---

## Key Features

- **Multi-User Authentication & Recovery**: Registration, login, Argon2id password hashing, 15-minute HS256 JWT access tokens, 7-day `HttpOnly` refresh cookies with rotation and reuse detection, and single-use password reset tokens.
- **Customer, Policy & Claim Management**: Full CRUD/status workflows for customers, policies (`motor`, `health`, `home`, `life`), claims, and claim documents.
- **Policy PDF Ingestion**: Extracts text and page metadata from uploaded policy PDFs, persists original binaries in PostgreSQL `BYTEA` (`policy_document_blobs`), and indexes 384-dimensional FastEmbed embeddings into `pgvector`.
- **Hybrid RAG Policy Assistant**: Combines semantic cosine-similarity search (`pgvector` / `ChromaDB`) and `BM25` keyword retrieval via Reciprocal Rank Fusion (RRF), returning grounded answers with source document, page, section, and version citations.
- **LangGraph Claims Investigation**: Orchestrates deterministic business tools (claim/policy/customer lookups, required/submitted/missing document checks) with grounded policy retrieval and Groq LLM analysis to produce structured, advisory-only investigation reports and idempotent human-review escalations.
- **Strict Tenant Isolation**: `Customer.user_id` serves as the single ownership root across all SQL queries, document downloads/deletions, vector/BM25 retrieval, LangChain tools, and LangGraph execution.

---

## System Architecture

```mermaid
flowchart LR
    U[Browser / React 18 SPA] -->|HTTPS + Bearer JWT + HttpOnly Cookie| API[FastAPI Backend]
    API -->|SQLAlchemy 2.0 + psycopg| DB[(Neon PostgreSQL + pgvector)]
    API -->|Embeddings| FE[FastEmbed ONNX 384-dim]
    API -->|LLM Inference| GROQ[Groq API]
    API -->|Password Reset| SMTP[Transactional SMTP / Brevo]
```

- **Frontend (`frontend/`)**: React 18, TypeScript, Vite, Tailwind CSS, React Router, Axios (in-memory JWT + single-flight `401` refresh interceptor).
- **Backend (`app/`)**: FastAPI modular monolith (`api/v1/endpoints`, `services`, `repositories`, `models`, `schemas`, `ai`).
- **Database**: PostgreSQL 18 with `pgvector` (`policy_chunks` / `policy_chunks_v2`), `BYTEA` PDF blob storage (`policy_document_blobs`), and Alembic migrations.

---

## Technology Stack

| Layer | Technologies |
|---|---|
| **Frontend** | React 18, TypeScript, Vite 6, Tailwind CSS, React Router, Axios, Lucide React, Recharts, Vitest, Playwright |
| **Backend** | Python 3.11, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, Uvicorn |
| **Database & Vector Store** | PostgreSQL 18, `pgvector` (`Vector(384)` + HNSW cosine index), ChromaDB (local fallback) |
| **AI & Retrieval** | FastEmbed (`sentence-transformers/all-MiniLM-L6-v2`), `rank-bm25`, Reciprocal Rank Fusion (RRF), LangChain, LangGraph, Groq (`openai/gpt-oss-20b`) |
| **Security & Email** | `argon2-cffi`, `PyJWT`, SHA-256 hashed refresh/reset tokens, SMTP (`smtplib`) |
| **Hosting** | Render (Docker Web Service + Static Site), Neon PostgreSQL |

---

## How It Works

### 1. Policy Ingestion & Hybrid RAG

```mermaid
flowchart TD
    PDF[Policy PDF Upload] --> EXT[Page Text Extraction & Chunking]
    EXT --> BLOB[(PostgreSQL BYTEA Blob)]
    EXT --> EMB[FastEmbed ONNX 384-dim]
    EMB --> VEC[(pgvector policy_chunks_v2)]
    Q[User Policy Question] --> AUTH[Resolve Allowed Policy IDs for user_id]
    AUTH --> SEM[Semantic Search]
    AUTH --> BM25[BM25 Keyword Search]
    SEM --> RRF[Reciprocal Rank Fusion]
    BM25 --> RRF
    RRF --> LLM[Groq LLM + Citations]
```

### 2. LangGraph Claims Investigation

1. **Ownership Validation**: `POST /api/v1/claims/{claim_id}/investigate` verifies `Claim -> Policy -> Customer.user_id == current_user.id` before invoking `build_investigation_graph`.
2. **Deterministic Facts & Document Checklist**: Retrieves customer, policy, claim, and submitted claim documents to compute required, submitted, and missing documents.
3. **Policy Evidence & Advisory Analysis**: Runs tenant-scoped hybrid retrieval and Groq structured analysis, creating an idempotent `Escalation` when human review is required.

---

## Security

- **Password Hashing**: Argon2id (`argon2-cffi`).
- **Access Tokens**: Short-lived HS256 JWTs (15 minutes) stored **only in memory** on the frontend (never `localStorage` or `sessionStorage`).
- **Refresh Tokens**: 7-day `HttpOnly` cookies (`insureassist_refresh_token`, `Path=/api/v1/auth`), stored as SHA-256 hashes in `refresh_tokens`, rotated atomically with PostgreSQL `SELECT ... FOR UPDATE` and family-wide revocation on reuse detection.
- **CSRF & CORS**: `/auth/refresh` and `/auth/logout` require `X-Requested-With: XMLHttpRequest` and validate `Origin` against the explicit `CORS_ORIGINS` allowlist.
- **Password Recovery**: Single-use SHA-256 hashed tokens (`password_reset_tokens`, 30-minute expiry); resetting a password revokes all active refresh tokens for that user.
- **Tenant Isolation**: `Customer.user_id` is enforced at the SQLAlchemy query level, in vector/BM25 pre-filters, and in all LangChain/LangGraph tools.
- **Rate Limiting**: Per-IP sliding-window middleware (`RATE_LIMIT_PER_MINUTE`) on `/api/v1/*`.

---

## Project Structure

```text
InsureAssistAI/
├── app/
│   ├── ai/
│   │   ├── graph/          # LangGraph investigation workflow
│   │   ├── ingestion/      # PDF extraction, chunking, FastEmbed embeddings
│   │   ├── llm/            # Groq provider
│   │   ├── retrieval/      # PgVectorStore, ChromaVectorStore, HybridRetriever (RRF)
│   │   └── tools/          # Business tools & LangChain StructuredTool adapters
│   ├── api/v1/endpoints/   # auth, chat, claims, customers, documents, escalations, health, policies
│   ├── core/               # config, database, auth, security
│   ├── models/             # SQLAlchemy 2.0 models (User, RefreshToken, PasswordResetToken, Customer, ...)
│   ├── repositories/       # Query-level ownership-filtered repositories
│   ├── schemas/            # Pydantic v2 request/response schemas
│   ├── services/           # Business, RAG, storage, and email services
│   └── tests/              # Unit, integration, and security isolation tests
├── frontend/
│   ├── e2e/                # Playwright E2E tests
│   └── src/
│       ├── api/            # Axios client with single-flight 401 refresh
│       ├── components/     # Layout, ProtectedRoute, reusable UI library
│       ├── context/        # AuthContext
│       └── pages/          # 10 workspace pages + Login, Register, Forgot/Reset Password
├── migrations/             # Alembic migrations (head: c3d4e5f6a7b8)
├── scripts/                # bootstrap_owner.py, seeding, and reindexing utilities
├── Dockerfile
├── render.yaml
└── requirements.txt
```

---

## Local Development Setup

### Prerequisites
- Python 3.11+
- Node.js 18+ and npm
- PostgreSQL 18 with `pgvector` (or Docker `pgvector/pgvector:pg18`)

### 1. Clone & Configure Environment
```bash
git clone https://github.com/Ujjwal226/InsureAssistAI.git
cd InsureAssistAI
cp .env.example .env
```

### 2. Backend Setup
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 3. Database Migrations & Bootstrap
```powershell
.\venv\Scripts\alembic.exe upgrade head
.\venv\Scripts\python.exe scripts\bootstrap_owner.py
```

### 4. Start Backend & Frontend
```powershell
# Terminal 1 — Backend (http://127.0.0.1:8000)
.\venv\Scripts\uvicorn.exe app.main:app --reload --port 8000

# Terminal 2 — Frontend (http://127.0.0.1:5173)
cd frontend
npm ci
npm run dev
```

---

## Environment Variables

| Variable | Purpose | Required |
|---|---|---|
| `DATABASE_URL` | PostgreSQL connection string (`postgresql://...`) | Yes |
| `GROQ_API_KEY` | Groq API key for LLM inference | Yes |
| `JWT_SECRET` | Signing key for HS256 JWTs (≥ 32 bytes in production) | Yes |
| `API_KEY` | Service/startup secret (validated in production) | Yes |
| `CORS_ORIGINS` | Comma-separated allowed frontend origins | Yes (Prod) |
| `APP_ENV` | `development` or `production` | Yes |
| `VECTOR_BACKEND` | `pgvector` or `chroma` | Yes |
| `ACTIVE_EMBEDDING_TABLE` | `policy_chunks_v2` (FastEmbed) or `policy_chunks` | Yes |
| `DOCUMENT_STORAGE_BACKEND` | `postgres` (BYTEA) or `local` | Yes |
| `REFRESH_COOKIE_SAMESITE` | `lax` (local) or `none` (cross-site Render) | Prod (`none`) |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL` | Transactional SMTP (e.g., Brevo) for password reset | Prod |
| `FRONTEND_URL` | Frontend origin used in password-reset links | Prod |
| `VITE_API_BASE_URL` | Frontend build-time backend API URL (`/api/v1`) | Frontend |

---

## Deployment

- **Render (`render.yaml`)**:
  - `insureassist-ai-api`: Docker web service (`Dockerfile`, `EXPOSE 10000`, `healthCheckPath: /api/v1/health/ready`, `REFRESH_COOKIE_SAMESITE=none`).
  - `insureassist-ai-frontend`: Static site (`frontend/dist`) with `/* -> /index.html` SPA rewrite.
- **Database**: Neon PostgreSQL with `pgvector` enabled; run `alembic upgrade head` against Neon before deploying new schema revisions.
- **Docker**: Used for the Render backend runtime and local isolated PostgreSQL testing; end users access the deployed web app directly via browser without Docker.

---

## Testing

```powershell
# Backend tests (requires isolated TEST_DATABASE_URL, never Neon production)
.\venv\Scripts\pytest.exe -q

# Frontend unit & component tests (Vitest)
cd frontend; npm test

# Frontend production build
cd frontend; npm run build

# Frontend Playwright E2E tests (requires local backend + frontend running)
cd frontend; npm run test:e2e
```

---

## Demo Workflow

1. **Register & Sign In** on `/register` and `/login` (using synthetic test credentials).
2. **Create Customer & Policy** under **Customers** and **Policies**.
3. **Upload Policy PDF** under **Documents** (e.g. `data/policies/motor_policy_v1.pdf`).
4. **Query Policy Assistant** (`/assistant`) to ask coverage/deductible questions and inspect page-level citations.
5. **Create & Investigate Claim** (`/claims` → `/investigate`) to view deterministic missing-document checks, grounded policy evidence, and human-review escalations.

---

## Limitations and Future Improvements

- **Advisory-Only**: InsureAssist AI is decision-support only; it does **not** approve, reject, or settle claims.
- **Retrieval Quality**: Answer accuracy depends on the quality and completeness of uploaded policy PDFs.
- **Rate Limiter**: Uses in-memory per-process buckets (`_rate_buckets`), which reset on Render free-tier restarts.

---

## Contributing

1. Fork the repository and create a feature branch.
2. Run backend (`pytest`), frontend (`npm test`), and build (`npm run build`) checks before opening a pull request.

---

## License

No `LICENSE` file has been specified in this repository.
