# Curiosity

Curiosity is an AI-powered learning platform designed around a learning loop: generate content, validate it, assess the learner, store progress, and recommend refinement.

## Architecture overview

```mermaid
flowchart LR
    U[User Browser] --> FE[React + Vite Frontend]
    FE --> API[FastAPI Backend]
    API --> AUTH[Google Auth + Session Cookies + CSRF]
    API --> LLM[AI Providers\nGroq / Gemini / OpenRouter]
    API --> DB[(PostgreSQL + SQLAlchemy)]
    API --> DOC[Document Parser + Chunker]
    API --> CURR[Adaptive Learning + Mastery Logic]
    DB --> M[Users / Sessions / Topics / Classrooms / Assessments]
    CURR --> DB
    LLM --> API
    DOC --> API
```

## Core system design

### Frontend layer
- React + Vite app for the student and classroom experience
- Handles lesson generation, quizzes, flashcards, history, profile, and classroom views
- Calls the backend through a shared API client

### API layer
- FastAPI application in `backend/main.py`
- Owns auth, topic generation, retests, scoring, classroom workflows, and profile endpoints
- Validates payloads and enforces session ownership and role-based access

### AI orchestration layer
- Provider abstraction in `backend/llm.py`
- Converts model output into structured lesson data
- Normalizes and validates AI responses before storing or rendering them

### Data layer
- PostgreSQL is the system of record
- SQLAlchemy models in `backend/orm_models.py` define the schema
- DB session lifecycle is managed in `backend/database.py`
- A custom compatibility layer in `backend/persistence.py` preserves Mongo-like collection semantics over a relational storage model

### Learning intelligence layer
- Adaptive learning and revision logic in `backend/adaptive.py`
- Mastery and evidence aggregation in `backend/mastery.py`
- Tracks learner strengths and weaknesses to drive retests and revision tasks

### Document processing layer
- Upload and parse study documents before instruction generation
- Chunking and extraction are handled before the content is sent to the model

## Learning flow

```mermaid
sequenceDiagram
    participant User
    participant Frontend
    participant API
    participant LLM
    participant DB

    User->>Frontend: Enters topic or uploads document
    Frontend->>API: POST /learn or /learn_document
    API->>API: Validate session and user
    API->>LLM: Generate lesson payload
    LLM-->>API: Structured lesson JSON
    API->>API: Normalize and validate output
    API->>DB: Save session, topic, and progress data
    API-->>Frontend: Lesson response
    Frontend-->>User: Render explanation, flashcards, and quiz
```

## Technology stack

- Frontend: React, TypeScript, Vite
- Backend: Python, FastAPI, Pydantic, SQLAlchemy
- Database: PostgreSQL
- Auth: Google OAuth + server-side session cookies
- AI: Groq, Gemini, OpenRouter-compatible providers

## Repository structure

```text
backend/
  main.py
  llm.py
  models.py
  database.py
  orm_models.py
  persistence.py
  adaptive.py
  mastery.py
  document_processor/

frontend/
  src/
  package.json
  vite.config.ts
```

## Interview preparation

This project is documented in a source-backed interview handbook at [INTERVIEW_REVISION.md](backend/Report%20/INTERVIEW_REVISION.md) and a full system design document at [PROJECT_ARCHITECTURE.md](backend/Report%20/PROJECT_ARCHITECTURE.md). Together they cover the actual implementation in the repository across architecture, backend logic, database design, and interview follow-up questions.

## Run locally

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

### Curriculum agent credentials

The classroom curriculum agent uses its own LangChain model client. Its key is deliberately separate from `GROQ_API_KEY`, `GEMINI_API_KEY`, `OPENROUTER_API_KEY`, and `LLM_API_KEY` used by the existing lesson-generation features.

Set these in `backend/.env`:

- `CURRICULUM_AGENT_API_KEY` (**required**): API key for the agent's OpenAI-compatible chat-model endpoint. For OpenAI, use a key with access to the configured model.
- `CURRICULUM_AGENT_MODEL` (optional; defaults to `gpt-4.1-mini`): model supporting structured outputs.
- `CURRICULUM_AGENT_BASE_URL` (optional): API-compatible endpoint; leave blank for OpenAI.
- `YOUTUBE_API_KEY` (optional; required for video discovery): Google YouTube Data API v3 key. The curriculum-agent LLM plans focused searches and evaluates results; this key lets the agent retrieve real, embeddable YouTube videos rather than inventing URLs. Without it, curriculum generation continues without video recommendations.
- `LANGCHAIN_API_KEY` (optional): LangSmith tracing key. Tracing is disabled unless `LANGCHAIN_TRACING_V2=true`.

The agent currently accepts text prompts and PDF, DOCX, PPTX, TXT, and Markdown source documents, reusing Curiosity's document parser and PDF OCR. Image, audio, and video uploads are not currently processed by the curriculum agent. The application still requires its usual `DATABASE_URL` and authentication configuration.

Example:

```dotenv
CURRICULUM_AGENT_API_KEY=your-agent-provider-key
CURRICULUM_AGENT_MODEL=gpt-4.1-mini
CURRICULUM_AGENT_BASE_URL=
YOUTUBE_API_KEY=your-youtube-data-api-key
LANGCHAIN_TRACING_V2=false
LANGCHAIN_API_KEY=
```

```bash
cd frontend
npm install
npm run dev
```

## Deploy the backend to Render (free)

The backend can be deployed as a Docker web service using the root `render.yaml` blueprint:

1. Push this repository to GitHub and create a new **Blueprint** in Render from that repository.
2. Before deploying, provide these environment variables when prompted (or in the service's **Environment** settings):
   - `DATABASE_URL`: the pooled PostgreSQL connection URL for runtime traffic.
   - `MIGRATION_DATABASE_URL`: the direct PostgreSQL connection URL for schema migrations.
   - `FRONTEND_ORIGINS`: the exact deployed frontend origin, such as `https://your-app.vercel.app` (no trailing slash).
   - `GOOGLE_CLIENT_ID`: the OAuth client ID configured for the frontend.
3. Add the AI provider credentials required by the features you use. For example, lesson generation may need `GROQ_API_KEY`, `GEMINI_API_KEY`, or `OPENROUTER_API_KEY`; the curriculum agent uses `CURRICULUM_AGENT_API_KEY`. Video discovery also requires `YOUTUBE_API_KEY`.
4. After the Render service is healthy, copy its URL into the Vercel project's `VITE_API_BASE_URL` environment variable and redeploy the frontend.

The container applies Alembic migrations before starting the API. Render's free service has an ephemeral filesystem and may spin down when idle. **Uploaded classroom materials are stored on that filesystem and can be lost when the service restarts or is redeployed.** PostgreSQL data is stored separately and is unaffected. No persistent disk is configured.

## Why this architecture matters

This project is not just a simple  chatbot. It is a system designed to turn AI-generated content into durable educational state. The architecture keeps the app reliable by separating:

- the user interface
- the API layer
- AI provider integration
- storage and relational state
- mastery and adaptive recommendation logic

That makes the platform behave like a learning system rather than a one-off prompt response.
