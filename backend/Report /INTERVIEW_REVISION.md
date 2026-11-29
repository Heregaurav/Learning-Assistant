# Curiosity: Interview Revision Guide

This document is grounded in the current repository implementation, not in generic SaaS patterns. It is intended as a source-backed interview handbook for the Curiosity platform.

## 1) Strong 2-minute project explanation

"I built Curiosity as an AI-powered learning platform that turns a user’s topic, notes, or uploaded document into a structured lesson, quiz, flashcard set, and revision path. The product has two main flows: personal learning and classroom learning. In the personal flow, the frontend calls the FastAPI backend, the backend uses an LLM provider abstraction in `backend/llm.py`, validates the model output, and stores the generated lesson and assessment history in PostgreSQL. In the classroom flow, faculty create modules and topics, publish a curriculum, and students learn along that path while the backend records evidence and calculates mastery and next actions.

The main design choice was to keep a single backend as the source of truth while separating domain concerns: request handling, auth, AI orchestration, document parsing, adaptive path logic, and classroom analytics are each isolated in different modules. The app uses Google sign-in or guest mode, session cookies with CSRF checks, and a relational schema with SQLAlchemy that still exposes a Mongo-like compatibility layer for legacy collection semantics. The biggest architectural trade-off is simplicity and speed of delivery versus the harder migration path if we wanted to fully replatform into a service-oriented system."

## 2) Detailed 5-minute walkthrough

### What I built
I implemented a learning assistant that handles topic generation, quiz generation, flashcard generation, handwritten answer evaluation, classroom curriculum management, adaptive revision, and analytics. The main evidence of that is in the FastAPI app in `backend/main.py`, the React app in `frontend/src/App.tsx`, and the domain logic in `backend/adaptive.py`, `backend/mastery.py`, and `backend/evaluation.py`.

### How it works
1. User enters a topic or uploads a document.
2. The React client sends the request to the backend through a central API wrapper in `frontend/src/lib/api.ts`.
3. The backend validates auth, CSRF, and request origin and then calls a provider abstraction in `backend/llm.py`.
4. The LLM returns a structured JSON lesson payload; the system normalizes it and validates shape and correctness constraints.
5. The generated lesson is saved with the learning session, answer history, and topic evidence in the PostgreSQL schema defined by `backend/orm_models.py`.
6. The same backend can also generate classroom curriculum topics, publish them, and then use mastery and evidence data to determine whether a topic is available, locked, revision-needed, or complete.

### Why this design was chosen
This project is explicitly designed to be a learning system, not just a chatbot. The backend separates AI generation from persistence, evaluation, and adaptive recommendations. That keeps the app understandable and lets the system compare student performance over time instead of treating each interaction as independent.

The most important design constraint was balancing rapid prototyping with reliable educational state. The project stores structured lesson and assessment content as JSONB in PostgreSQL while keeping the relational model for membership, curriculum, and evidence. That gives enough flexibility for learning artifacts without losing relational integrity for ownership and access checks.

### Key files to remember
- `backend/main.py` — API routes, auth, middleware, classroom logic
- `backend/llm.py` — provider integration and JSON normalization
- `backend/persistence.py` — Mongo-like compatibility layer over relational tables
- `backend/orm_models.py` — relational schema definition
- `backend/adaptive.py` — adaptive path decisions
- `backend/mastery.py` — mastery/coverage summarization
- `backend/evaluation.py` — written-answer evaluation
- `frontend/src/lib/api.ts` — client-side request orchestration
- `frontend/src/App.tsx` — routing and auth shell

## 3) End-to-end architecture

```mermaid
flowchart LR
    U[User Browser] --> FE[React + Vite Frontend]
    FE --> API[FastAPI Backend]
    API --> AUTH[Google or Guest Auth + CSRF]
    API --> LLM[Groq / Gemini / OpenRouter]
    API --> DOC[Document parse + chunk + OCR]
    API --> PG[(PostgreSQL)]
    API --> ADAPT[Adaptive Path + Mastery Logic]
    PG --> E[Users, Sessions, Topics, Classrooms, Assessments]
    ADAPT --> PG
    LLM --> API
    DOC --> API
```

### Actual implementation fact
The backend is not a microservice fleet. It is a modular monolith: the routes live in `backend/main.py`, and the surrounding modules handle specific concerns. That is a practical architecture for a codebase that still wants to evolve quickly without cross-service orchestration.

### Request lifecycle
1. Browser loads the app and calls `getAuthSession()` from `frontend/src/lib/api.ts`.
2. Mutating requests include a CSRF token from the session cookie and a custom header.
3. `csrf_middleware` in `backend/main.py` rejects requests with disallowed origins or missing/invalid CSRF headers.
4. The route calls a domain function such as `generate_lesson()` or `build_adaptive_path()`.
5. The backend persists the result into relational tables using SQLAlchemy and a compatibility layer that mimics Mongo document semantics.
6. The frontend updates the lesson, profile, classroom analytics, and progress UI based on the returned JSON.

### What is stateful vs. stateless
- The backend is mostly stateless in request execution, but it stores user and learning state in PostgreSQL.
- Session identity lives in a server-side cookie and a session record.
- The client holds CSRF state and browser-generated guest IDs.
- The learning graph and mastery state are computed from persisted events rather than held as a separate distributed state cache.

## 4) Architecture decisions and interview rationale

### Decision 1: FastAPI over a heavier framework
What I built: I used FastAPI for the API surface and request validation.
How implemented: `backend/main.py` wires the app, auth middleware, and routes; Pydantic models in `backend/models.py` validate payloads.
Why: The project needs structured JSON, quick endpoint development, and a clean path to interactive docs at `/docs`.
Trade-off: It is simple and productive, but it does not give a large distributed-system runtime or strong multi-service boundary enforcement.

### Decision 2: PostgreSQL as source of truth with Mongo-like compatibility
What I built: I used PostgreSQL with SQLAlchemy models and a custom compatibility layer.
How implemented: `backend/orm_models.py` defines tables like `users`, `learning_sessions`, `curriculum_topics`, `classroom_assessments`, and `learning_events`; `backend/persistence.py` wraps relational access so code can still use Mongo-like collection calls such as `db.users.find_one(...)` or `db.sessions.update_one(...)`.
Why: The product combines relational integrity and JSON-heavy learning artifacts. It keeps ownership, membership, curriculum, and assessment tables normalized while allowing lesson content and generated outputs to be stored as JSONB.
Trade-off: This reduces migration friction from a prior Mongo design, but it creates a conceptual mismatch between relational and document semantics that must be carefully maintained.

### Decision 3: Google auth plus guest mode
What I built: I implemented both Google OAuth and guest identity flows.
How implemented: The Google credential is verified in `verify_google_credential()`, a session cookie is set, and the app enforces origin/CSRF checks in the middleware.
Why: The app needs quick guest access for experimentation while still supporting real account persistence and classroom role management.
Trade-off: Guest mode is lightweight but less trustworthy for long-term identity and cross-device continuity than a full account-backed system.

### Decision 4: AI provider abstraction
What I built: I wrapped Groq, Gemini, and OpenRouter behind a common OpenAI-compatible client abstraction.
How implemented: `backend/llm.py` defines provider config, model validation, prompt templates, and normalization functions.
Why: The project needed the ability to switch providers without reworking the lesson-generation flow.
Trade-off: This is flexible, but provider behavior and response quality can still differ in ways the code must normalize.

### Decision 5: Adaptive mastery logic driven by evidence
What I built: I implemented `build_adaptive_path()` and `summarize_evidence()` to determine whether a topic is locked, available, practice, revision-needed, or completed.
How implemented: `backend/adaptive.py` and `backend/mastery.py` filter learning events, compute scores, and derive weak question IDs and next actions.
Why: The product is designed to learn from learner performance, not just show a single static lesson.
Trade-off: It is deterministic and explainable, but it is not a production-grade recommender system with experimentation or larger-scale personalization.

### Decision 6: Classroom authoring and publishing model
What I built: I implemented a curriculum flow where faculty create modules and topics, then publish them to students.
How implemented: `classroom` endpoints in `backend/main.py` manage curricula, student membership, progress tracking, and published topic access.
Why: This turns the platform from a generic tutor into a classroom management and learning workflow.
Trade-off: It is useful but currently assumes a relatively centralized teacher-owned curriculum, not a fully collaborative curriculum platform.

## 5) Workflow analysis: the 5 most important user flows

### Workflow 1: Personal topic learning
User action → Frontend → API request → middleware → LLM → database → response

- User types a topic or uploads a document.
- `frontend/src/lib/api.ts` sends the request to `/api/learn` or `/api/learn/document`.
- The middleware checks origin, session, and CSRF.
- `generate_lesson()` in `backend/llm.py` constructs the prompt and asks the selected provider for structured JSON.
- The result is normalized, validated, and saved in relational tables as a learning session and topic record.
- The frontend renders explanation, flashcards, quiz, and revision controls.

Failure scenarios: provider downtime, bad model JSON, auth mismatch, invalid file type, and database write errors. The app handles many by returning API error codes like `llm_failed`, `database_unavailable`, and `bad_schema`.

### Workflow 2: Google sign-in and session restore
User action → Google login → backend verification → cookie and role assignment → frontend session restore

- Frontend sends the Google credential to `/api/auth/google`.
- The backend verifies `claims["sub"]` and validates issuer/audience.
- It creates or updates a user and a session record.
- It sets the `curiosity_session` cookie and returns a CSRF token.
- The frontend restores auth on reload using `/api/auth/session`.

This is a secure pattern for a browser app because it avoids storing the session in JavaScript and uses the cookie for server-side ownership checks.

### Workflow 3: Classroom curriculum publication
Faculty creates modules and topics → publish curriculum → students see published topics → adaptive path is computed

- Curriculum authoring routes create modules and topics.
- Faculty publish the curriculum through a classroom-specific endpoint.
- Student progress is then measured against published topics.
- `build_adaptive_path()` derives the next action based on mastery and prerequisite logic.

This is important because the classroom flow is not a static catalog; it is an evidence-driven learning path.

### Workflow 4: Quiz completion and revision tasks
Quiz result → storage in learning events → mastery update → revision task generation → retest

- Completed quizzes generate question-level results and weak questions.
- `revision_task_specs()` identifies missed concepts or insufficient evidence.
- `adaptive.py` marks topic state as `revision_needed` or `practice`.
- `build_student_progress()` aggregates data into classroom analytics and student progress views.

### Workflow 5: Classroom assessment submission and grading
Student submits assignment → assessment stored → AI or faculty evaluation → update mastery signals

- The assignment is recorded as a classroom submission.
- The evaluation pipeline in `backend/evaluation.py` and classroom grade routes update assessment status.
- The resulting evidence feeds student progress dashboards and the classroom graph.

## 6) 15 important engineering decisions and justifications

1. Use a single FastAPI app instead of a microservice fleet.
2. Use PostgreSQL as the durable source of truth instead of a pure document database.
3. Preserve a Mongo-like API surface over relational tables for migration compatibility.
4. Use session cookies with CSRF enforcement instead of JWT in the browser.
5. Use Google OAuth plus guest-mode fallback instead of forcing only one login flow.
6. Encode AI provider choice as a config-driven abstraction rather than hardcoding a single vendor.
7. Validate model output with strict JSON normalization before saving it.
8. Store generated lesson data in JSONB because the content is semi-structured and frequently read as a complete object.
9. Treat classroom curriculum as the source of truth for classroom learning.
10. Build adaptive state from historical evidence, not static metadata alone.
11. Separate mastery aggregation from recommendation logic to keep debugging easier.
12. Use role-based access checks for faculty and admin actions.
13. Keep the frontend as a Vite SPA with a shared API client rather than create a heavier app shell.
14. Use a simple dark UI and responsive navigation as a product decision rather than a generic design system.
15. Keep the development environment configuration in `.env` files and environment variables instead of embedding secrets in the code.

## 7) Interview questions with strong answers

### Question 1: What problem does Curiosity solve?
Interview-ready answer: "It turns a student’s learning goal into a structured educational loop: generate content, validate it, assess understanding, remember what happened, and recommend what to revisit. The product is not just a chatbot; it is a learning system that tracks evidence and adapts the next step."

Likely follow-up: "How do you know the student has actually learned something?"
Strong follow-up answer: "Because the backend records evidence through quiz results, question-level outcomes, mastery summaries, and classroom-topic coverage. `mastery.py` and `adaptive.py` derive state from those events rather than from a single interaction."

### Question 2: Why did you choose FastAPI?
Interview-ready answer: "Because the app’s main contract is structured JSON over HTTP, and FastAPI gives me fast API development, type validation, and a nice `/docs` interface while keeping the project easy to reason about. In this repo, that is especially useful because the backend is doing auth, AI orchestration, classroom logic, and analytics in one place."

Likely follow-up: "Why not use Flask or Node?”
Strong follow-up answer: "A lightweight Python service is a good fit because the system already uses SQLAlchemy and Python-based AI provider libraries. The codebase is not built around a Node event loop or a large JS ecosystem; the Python stack and provider client patterns are the main forcing function."

### Question 3: Why is the persistence layer unusual?
Interview-ready answer: "The project has a relational schema in `backend/orm_models.py`, but it preserves Mongo-like collection semantics through `backend/persistence.py`. That reflects a migration and compatibility strategy: the code avoids rewriting every data access call while still moving the underlying system to PostgreSQL."

Likely follow-up: "Is that a good long-term architecture?"
Strong follow-up answer: "It is pragmatic for migration and a good fit for an existing product, but it is not the cleanest long-term design. If I were scaling this aggressively, I would likely converge on a single explicit schema and remove the compatibility layer to reduce hidden behavior and confusion."

### Question 4: Why use session cookies rather than JWTs in the browser?
Interview-ready answer: "The app needs a server-side session to enforce ownership, validate CSRF, and revoke access cleanly. The cookie is HttpOnly, the server stores the session, and the frontend only keeps the CSRF token for state-changing requests. That reduces the risk of exposing session data to JavaScript while still allowing a simple browser-based flow."

Likely follow-up: "How do you protect against CSRF?"
Strong follow-up answer: "The middleware in `backend/main.py` checks origin or referer and requires a session-scoped CSRF header on mutating requests, excluding sign-in and logout flows. That is a standard browser-friendly approach for a cookie-backed session model."

### Question 5: Why use PostgreSQL for lesson content and classroom data?
Interview-ready answer: "Because the app needs transactional integrity for user ownership, membership, curriculum state, assessment submissions, and classroom visibility, while also storing structured lesson JSON. PostgreSQL handles both: the relational tables manage identity and access, and JSONB stores the generated lesson payloads and evaluation artifacts flexibly."

### Question 6: How do you decide whether a topic is mastered or needs revision?
Interview-ready answer: "The backend filters valid learning events, computes mastery summaries, and matches them against thresholds in `backend/mastery.py` and `backend/adaptive.py`. A topic can become `locked`, `available`, `practice`, `revision_needed`, or `completed` based on prerequisite status, coverage, and evidence quality."

### Question 7: What is the biggest risk in the AI layer?
Interview-ready answer: "The core risk is not just provider availability; it is output validity and factual drift. The code does not assume the model is correct. It normalizes and validates JSON, checks required keys, and still relies on human or evaluation logic for quality."

### Question 8: What are the biggest limitations of the current implementation?
Interview-ready answer: "The most important limitations are operational simplicity, not deeper product depth. There is no queueing system, no background worker architecture, no real production observability pipeline, and no strongly separated service boundaries. The app is viable as a modular monolith, but it would be harder to scale or operate reliably under heavy concurrent demand without more infrastructure and a cleaner data model."

## 8) 10 toughest follow-up questions

### 1. What happens if the AI provider is rate-limited?
Answer: The provider-facing functions in `backend/llm.py` raise an `LLMError`, and `backend/main.py` maps provider errors into API responses like 502 or 504. In practical terms, the app fails gracefully but does not yet have a retry queue or fallback strategy in the codebase.

### 2. What happens if the database goes down?
Answer: The app has a SQLAlchemy exception handler returning a 503 with a `database_unavailable` code. That protects the user-facing API but does not include full circuit breaking, retry logic, or a degraded mode for content generation.

### 3. What happens under heavy concurrent load?
Answer: The current DB engine uses pooling and `pool_pre_ping`, which is a good start. However, the app does not show queue-based asynchronous processing or separate worker pools for long-running generation; the current design is still easiest to scale by vertical scaling and careful endpoint logic, not by deep distributed architecture.

### 4. Why not use JWT for sessions?
Answer: Because the app wants a server-side session with revocation, session expiry, and origin-aware CSRF enforcement. A browser cookie model underpins much of the auth logic and is simpler to reason about in this codebase.

### 5. How would you prevent duplicate processing?
Answer: I would add idempotency keys for generation requests and deduplicate on a per-session or per-topic operation key. This project currently relies on request uniqueness and app-level logic, not a formal idempotency contract.

### 6. How would you redesign this if it needed 10,000 daily active users?
Answer: I would separate the AI generation path into a worker queue, add asynchronous processing, move request-heavy tasks off the API thread, and split analytics and curriculum logic into separate read-optimized services. The current architecture is not yet built for that scale.

### 7. How would you improve classroom analytics?
Answer: I would add a stronger materialized view or data warehouse layer for aggregated mastery, class-level trends, and concept-level analysis. The current logic is computed at request time and is a reasonable MVP but likely becomes expensive as the number of events grows.

### 8. What would you change for a stronger security posture?
Answer: I would add rate limiting, explicit secret rotation support, stricter environment isolation, log redaction, and a clearer audit model for admin actions. The current code has strong web session controls, but it does not yet implement a full production security stack.

### 9. How do you handle bad model output?
Answer: It normalizes and enforces a strict schema; if the model response is invalid, it either repairs or rejects it. That is robust for MVP quality assurance but not a substitute for a full agent validation pipeline or fact-checking layer.

### 10. Why not fully replace the compatibility layer with a pure relational model now?
Answer: Earlier system assumptions and migration constraints likely justified the compatibility wrapper. But long-term, a clean relational model would reduce ambiguity and make the codebase easier to operate and reason about.

## 9) Technology comparisons

### FastAPI vs Flask
- FastAPI: simpler request validation, Pydantic models, async-friendly, good for structured JSON and docs.
- Flask: simpler for very small apps, but less structured in a project with this amount of validation and API complexity.
- Fit here: FastAPI is a better match for a codebase with schema validation and many endpoints.

### PostgreSQL vs MongoDB
- PostgreSQL: stronger relational integrity, easier access control, consistent analytics, good fit for ownership, membership, and curriculum.
- MongoDB: flexible document storage, easier for ad hoc schema evolution, but harder to reason about for joins and access-control patterns.
- Fit here: the project mixes both needs, which is why PostgreSQL is the durable backend and a Mongo-like compatibility layer remains for transitional access patterns.

### Cookie sessions vs JWT in browser
- Cookie sessions: server-controlled, revocable, easier to combine with CSRF, good for app sessions.
- JWT: stateless and portable, but harder to revoke naturally and more complex to secure in browser apps without careful token storage rules.
- Fit here: server-side session cookies are a better match for the current app.

### Local monolith vs microservices
- Monolith: faster to iterate, simpler to debug, fewer network boundaries, lower operational complexity.
- Microservices: scale and fault isolation advantages, but much higher coordination and deployment cost.
- Fit here: the repo strongly suggests a modular monolith, not a microservice deployment.

## 10) Major implementation limitations

- The platform is not yet built around explicit asynchronous job processing for long-running AI generation.
- The compatibility layer between Mongo semantics and PostgreSQL may hide schema complexity over time.
- The LLM output is constrained by JSON schema normalization but still does not guarantee factual correctness.
- The app stores session/auth and role logic centrally, which is simple but not deeply multi-tenant or enterprise partitioned.
- There is no evidence in the repo of a mature observability stack, load-balancing layer, or deployment pipeline beyond environment-based configuration and Vercel frontend hosting configuration.
- Curriculum and learning evidence are deterministic and explainable, but they are not a large-scale personalized recommendation engine.

## 11) Scalability improvement roadmap

### Near-term improvements
1. Add explicit idempotency keys to generation endpoints.
2. Add a queue-based worker for AI lesson generation and heavy classroom tasks.
3. Introduce rate limiting and structured request logging.
4. Add more explicit metrics for provider latency, failure rate, and DB query latency.

### Medium-term improvements
1. Split analytics and recommendation logic into dedicated read model or materialized summary tables.
2. Move long-running AI generation and evaluation offline.
3. Add a stronger cache layer for classroom progress and topic recommendation queries.
4. Standardize the relational schema and remove compatibility shims once migration work is complete.

### Long-term improvements
1. Split into independent service boundaries for auth, learning generation, and classroom analytics.
2. Add stronger deployment isolation and automated release workflows.
3. Add experiment-driven evaluation for the learning model and user experience.
4. Consider multi-region and failover architecture if classroom scale grows significantly.

## 12) Important facts and file references to remember

- Main API and middleware: `backend/main.py`
- Role and auth rules: `backend/main.py` and `backend/models.py`
- SQLAlchemy schema: `backend/orm_models.py`
- Mongo-like compatibility layer: `backend/persistence.py`
- AI provider abstraction: `backend/llm.py`
- Adaptive topic state logic: `backend/adaptive.py`
- Mastery and summary logic: `backend/mastery.py`
- Assessment grading: `backend/assessment.py` and `backend/evaluation.py`
- Frontend app shell: `frontend/src/App.tsx`
- Frontend API wrapper: `frontend/src/lib/api.ts`
- Frontend validation: `frontend/src/lib/validate.ts`
- Classroom graph: `frontend/src/components/ClassroomKnowledgeGraph.tsx`

## 13) Claims to avoid in interviews

- Do not claim this is a production-scale microservices platform unless the codebase has evidence for it.
- Do not say the app is “fully secure” or “production-hardened” without qualifiers.
- Do not describe the database as pure Mongo if the repo clearly uses PostgreSQL with SQLAlchemy.
- Do not claim the AI layer is factually reliable; schema validation is a guardrail, not correctness.
- Do not describe generaive learning tasks as guaranteed safe or deterministic; they are operationally constrained but still probabilistic.

## 14) Final interviewer summary

If I had to summarize the architecture in one sentence, I would say: "Curiosity is a modular monolith that combines a React frontend, a FastAPI backend, a relational PostgreSQL data model with Mongo-like compatibility, and AI-generated education workflows that produce stateful learning evidence, classroom curriculum progression, and adaptive recommendations."

That is the strongest truthful summary of the current repository: practical, explainable, and dynamic enough for a good engineering interview without pretending the project is a bigger production system than the code actually supports.
