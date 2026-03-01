# Learnova — AI-Powered Learning Platform

Upload your course PDFs and let AI generate flashcards, summaries, adaptive exams, and a knowledge graph — all in one workspace.

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Frontend | Next.js 16, TypeScript, Tailwind CSS |
| Backend | FastAPI, Python 3.11+ |
| Database | PostgreSQL (async via SQLAlchemy + asyncpg) |
| Migrations | Alembic |
| AI / LLM | Ollama (local) or OpenAI API |
| Embeddings | Local transformer model or OpenAI |

---

## Prerequisites

- **Python 3.11+**
- **Node.js 18+** and **npm**
- **PostgreSQL** running locally (or a remote URL)
- **Git**
- *(Optional)* **Ollama** for local LLM — https://ollama.com

---

## 1 — Clone the Repository

```bash
git clone https://github.com/lebron79/Learnova.git
cd Learnova
```

---

## 2 — Backend Setup

### 2.1 Create and activate a virtual environment

```bash
cd backend
python -m venv venv

# Windows
venv\Scripts\activate

# macOS / Linux
source venv/bin/activate
```

### 2.2 Install dependencies

```bash
pip install -r requirements.txt
```

### 2.3 Configure environment variables

Copy the example file and fill in your values:

```bash
cp .env.example .env
```

Edit `backend/.env`:

```env
# PostgreSQL
DATABASE_URL=postgresql+asyncpg://USER:PASSWORD@localhost:5432/learnova
DATABASE_URL_SYNC=postgresql+psycopg2://USER:PASSWORD@localhost:5432/learnova

# Auth
SECRET_KEY=your-secret-key-here          # any long random string
ACCESS_TOKEN_EXPIRE_MINUTES=60
REFRESH_TOKEN_EXPIRE_DAYS=7

# LLM — pick one:
OLLAMA_BASE_URL=http://localhost:11434    # local Ollama
# OPENAI_API_KEY=sk-...                  # or OpenAI
```

### 2.4 Create the database and run migrations

```bash
# Make sure PostgreSQL is running and the database exists:
# psql -U postgres -c "CREATE DATABASE learnova;"

python -m alembic upgrade head
```

### 2.5 Start the backend server

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

API is available at: http://localhost:8000  
Interactive docs: http://localhost:8000/docs

---

## 3 — Frontend Setup

Open a new terminal:

```bash
cd frontend
npm install
```

### 3.1 Configure environment variables

Create `frontend/.env.local`:

```env
NEXT_PUBLIC_API_URL=http://localhost:8000
```

### 3.2 Start the frontend dev server

```bash
npm run dev
```

App is available at: http://localhost:3000

---

## 4 — Running with Ollama (local LLM)

1. Install Ollama: https://ollama.com/download
2. Pull a model (e.g. Llama 3):
   ```bash
   ollama pull llama3
   ```
3. Make sure Ollama is running (`ollama serve`)
4. Set `OLLAMA_BASE_URL=http://localhost:11434` in `backend/.env`

---

## 5 — Project Structure

```
Learnova/
├── backend/
│   ├── app/
│   │   ├── models/        # SQLAlchemy ORM models
│   │   ├── routers/       # FastAPI route handlers
│   │   ├── schemas/       # Pydantic request/response schemas
│   │   ├── services/      # Business logic (LLM, OCR, grading…)
│   │   ├── core/          # Auth, dependencies, security
│   │   ├── config.py      # Settings from .env
│   │   └── main.py        # FastAPI app entry point
│   ├── alembic/           # Database migrations
│   ├── requirements.txt
│   └── .env.example
└── frontend/
    ├── src/
    │   ├── app/           # Next.js App Router pages
    │   ├── components/    # Reusable UI components
    │   ├── lib/           # API client, utilities
    │   └── types/         # TypeScript interfaces
    ├── package.json
    └── tailwind.config.ts
```

---

## 6 — Key Features

- **Upload PDFs** — automatic OCR, chunking and embedding
- **Semantic Search** — natural language search across all documents
- **Knowledge Graph** — interactive visual concept network
- **Flashcards** — AI-generated, difficulty-aware flip cards
- **Summaries** — chapter-by-chapter AI summaries with key points
- **Question Bank** — MCQ and short-answer questions per concept
- **Exam Engine** — timed exams with auto-grading and score breakdown
- **Avatar Picker** — personalise your profile with online icon avatars

---

## 7 — Useful Commands

```bash
# Apply new migrations
python -m alembic upgrade head

# Roll back last migration
python -m alembic downgrade -1

# Check current DB revision
python -m alembic current

# Build frontend for production
cd frontend && npm run build
```

---

## 8 — Environment Variables Reference

| Variable | Required | Description |
|----------|----------|-------------|
| `DATABASE_URL` | ✅ | Async PostgreSQL URL |
| `DATABASE_URL_SYNC` | ✅ | Sync PostgreSQL URL (Alembic) |
| `SECRET_KEY` | ✅ | JWT signing key |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | ✅ | Access token TTL |
| `REFRESH_TOKEN_EXPIRE_DAYS` | ✅ | Refresh token TTL |
| `OLLAMA_BASE_URL` | one of | Ollama server URL |
| `OPENAI_API_KEY` | one of | OpenAI API key |
| `NEXT_PUBLIC_API_URL` | ✅ (frontend) | Backend base URL |
