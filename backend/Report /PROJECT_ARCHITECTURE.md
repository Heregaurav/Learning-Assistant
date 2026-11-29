# Curiosity: Complete System Architecture, HLD, LLD, Database Design, and Interview Handbook

This document is grounded in the repository as it exists today. It records only what is directly supported by the source code and configuration files in this project.

## 1) Scope and verification status

### Implemented and verified
- React + TypeScript frontend served by Vite: `frontend/package.json`, `frontend/src/App.tsx`, `frontend/src/main.tsx`
- FastAPI backend: `backend/main.py`
- SQLAlchemy/PostgreSQL schema: `backend/orm_models.py`, `backend/database.py`
- AI provider abstraction: `backend/llm.py`
- Adaptive path and mastery logic: `backend/adaptive.py`, `backend/mastery.py`
- Classroom, curriculum, stream, classwork, and analytics flows in `backend/main.py`
- Google authentication and guest-auth flows in `backend/main.py`
- Session and CSRF middleware in `backend/main.py`
- Document processing pipeline in `backend/document_processor/`

### Partially implemented
- A Mongo-like compatibility layer over the relational schema exists via `backend/persistence.py`, but it is a compatibility strategy, not a full document-database backend.
- Classroom analytics and graph generation are implemented, but they are not presented as a mature, distributed analytics stack.
- Background job processing is not evidenced as a real asynchronous worker system.

### Proposed or future design ideas
- Clear service boundaries for separate deployment units are not present in the codebase yet.
- Production-grade queueing, rate limiting, observability, and multi-region deployment are not present as implemented infrastructure.

### Unknown
- Real production hosting, load balancer details, CDN configuration, and operational metrics beyond local/dev setup and Vercel config.
- Actual user traffic, concurrency, or failure rates under production load.

---

## 2) High-level design (HLD)

### 2.1 Overall architecture

```mermaid
flowchart LR
    User[Browser user] --> FE[React + TypeScript frontend\nfrontend/src/App.tsx]
    FE --> API[FastAPI backend\nbackend/main.py]
    API --> AUTH[Auth + session middleware\nGoogle / guest + CSRF]
    API --> LLM[AI provider adapter\nbackend/llm.py]
    API --> DOC[Document processing\nbackend/document_processor/]
    API --> DB[(PostgreSQL\nSQLAlchemy + orm_models.py)]
    API --> ADAPT[Adaptive path + mastery\nbackend/adaptive.py + backend/mastery.py]
    API --> EVAL[Assessment evaluation\nbackend/evaluation.py + backend/assessment.py]
    FE --> G[Google identity provider]
    FE --> Vercel[Vercel / static hosting config\nfrontend/vercel.json]
    API --> PG[Database connection pool\nSQLAlchemy engine]

    classDef backend fill:#eef9ff,stroke:#4a90e2;
    classDef frontend fill:#f8f3ff,stroke:#8e44ad;
    classDef data fill:#eefaf1,stroke:#2e7d32;
    class FE frontend;
    class API,AUTH,LLM,DOC,ADAPT,EVAL backend;
    class DB,PG data;
```

### Component explanations

#### User and browser
- The end user interacts with a Vite React app that renders the authenticated shell and route-based pages.
- The browser handles cookies, origin checks, and session restoration.
- Verified in `frontend/src/App.tsx` and `frontend/src/lib/api.ts`.

#### Frontend application
- The client is a SPA built with React, TypeScript, and Vite.
- `App.tsx` owns global auth session checks, route registration, theme video shell, and navigation.
- Routing uses `BrowserRouter` and `Route`/`NavLink` from `react-router-dom`.
- Key pages include Learn, History, ClassroomDetail, AdminUsers, etc.

#### Backend application
- `backend/main.py` is the main API entry point.
- It contains app creation, middleware, route handlers, validation, auth checks, and business logic.
- The backend exposes many endpoints: learning, auth, classroom management, analytics, and classwork.

#### Authentication subsystem
- `google_auth` verifies Google ID tokens using the Google OAuth library and stores a server-side session.
- Guest mode creates `guest_<uuid>` user IDs and associated session records.
- Session cookies are set with `HttpOnly`, `SameSite`, and secure setting logic in `session_cookie_settings()`.
- CSRF validation is enforced in `csrf_middleware` for mutating requests.

#### AI / LLM subsystem
- `backend/llm.py` defines provider configuration for Groq, Gemini, and OpenRouter.
- It creates an OpenAI-compatible client per provider and normalizes generated JSON output.
- This is a strategy-like abstraction: provider selection is configurable, while the rest of the app interacts through the same functions.

#### Document processing subsystem
- `backend/document_processor/service.py` and `backend/document_processor/parser.py` handle uploaded documents.
- The service normalizes text and builds LLM context from the document.
- OCR and parsing are involved for scanned or unsupported formats.

#### Persistence and database layer
- `backend/database.py` defines the SQLAlchemy engine, session factory, and request-scoped database session management.
- `backend/orm_models.py` declares the relational schema.
- `backend/persistence.py` provides Mongo-like collection semantics over relational SQLAlchemy tables; this is a compatibility layer rather than a separate database engine.

#### Learning intelligence and evaluation
- `backend/adaptive.py` computes topic states such as `locked`, `available`, `practice`, `revision_needed`, and `completed`.
- `backend/mastery.py` summarizes evidence into mastery scores and coverage states.
- `backend/assessment.py` and `backend/evaluation.py` grade quiz answers and written responses.

### Architectural style classification

This is best classified as a modular monolith.

Why:
- All application logic lives in one backend service and one main app entry point.
- It is structured into modules by concern, not by separate deployment units.
- The codebase has clear domain modules: auth, AI, classroom, document processing, evaluation, adaptive intelligence.

Why not microservices:
- There is no separate API gateway, service registry, cross-service auth, or queue-driven decomposition.
- The app is not separated by runtime boundaries or independent deployable services.

Trade-offs:
- Benefits: lower operational overhead, simpler debugging, easier data consistency, faster implementation.
- Costs: less independent scaling, harder long-term isolation of domain changes, eventual complexity if the monolith grows substantially.

### When a service split would become necessary
- If AI generation, classroom analytics, and curriculum authoring grow into distinct operational workloads.
- If the application requires independent scaling, isolated failure domains, or separate deployment pipelines.
- If the compatibility layer and ORM complexity become a larger long-term maintenance burden.

---

## 3) Component-level architecture

```mermaid
flowchart TB
    subgraph Frontend
        App[App shell and route manager\nApp.tsx]
        Pages[Pages and views\nLearn, ClassroomDetail, Profile, etc.]
        APIClient[Shared API client\napi.ts]
        Validate[Runtime validation\nvalidate.ts]
    end

    subgraph Backend
        Middleware[CSRF and origin middleware]
        Auth[Auth handlers\nGoogle, guest, session]
        Learn[Learning handlers\nlearn, learn_document, learn_stream]
        Classroom[Classroom handlers and curriculum logic]
        Analytics[Mastery and analytics]
        Eval[Assessment and evaluation]
        LLM[LLM provider adapter]
        Doc[Document pipeline]
        DB[SQLAlchemy + persisted data]
    end

    App --> Pages
    Pages --> APIClient
    APIClient --> Middleware
    Middleware --> Auth
    Middleware --> Learn
    Middleware --> Classroom
    Learn --> LLM
    Learn --> Doc
    Classroom --> Analytics
    Classroom --> DB
    Learn --> DB
    Analytics --> DB
    Eval --> DB
    LLM --> External[Groq / Gemini / OpenRouter]
    Doc --> External
```

### Frontend responsibilities
- Auth shell and route registration: `App.tsx`
- Shared API client and CSRF handling: `frontend/src/lib/api.ts`
- Data validation before rendering: `frontend/src/lib/validate.ts`
- Classroom graph and UI: `frontend/src/components/ClassroomKnowledgeGraph.tsx`
- Page-level features: `frontend/src/pages/*`

### Backend responsibilities
- `main.py` orchestrates the service and all major route handlers.
- `backend/models.py` validates request payloads and generated lesson schemas.
- `backend/database.py` manages DB sessions.
- `backend/persistence.py` translates document-like access patterns into SQLAlchemy logic.

### Failure scenarios by subsystem
- LLM provider failure: returned as LLM errors and mapped to HTTP codes in `main.py`
- DB failure: SQLAlchemy error handler returns 503 (database_unavailable)
- Auth failure: invalid/expired sessions rejected by `current_user` and middleware checks
- Document parse failure: `EmptyDocumentError` and `UnsupportedDocumentError` handled in the upload flow

---

## 4) Complete request lifecycle

```mermaid
sequenceDiagram
    participant U as User
    participant B as Browser
    participant FE as React frontend
    participant API as FastAPI backend
    participant MW as CSRF / Auth middleware
    participant S as Service logic
    participant DB as PostgreSQL
    participant AI as LLM provider

    U->>B: Enter topic or upload file
    B->>FE: UI interaction
    FE->>API: REST JSON or multipart request
    API->>MW: Request enters middleware
    MW->>MW: Check origin and CSRF
    MW->>API: Continue if valid
    API->>S: Route handler logic
    S->>AI: Generate lesson or curriculum
    AI-->>S: Structured JSON
    S->>DB: Insert session, topic, evidence, classroom state
    DB-->>S: Write confirmation
    S-->>API: Serialized response payload
    API-->>FE: JSON or streaming event
    FE-->>B: Update lesson, profile, analytics, or classroom UI
    B-->>U: Render the updated state
```

### Request lifecycle details

#### Request formation
- Browser requests are created through `frontend/src/lib/api.ts`.
- Requests include `credentials: "include"` so cookies are sent.
- CSRF tokens are attached as the `X-CSRF-Token` header for state-changing requests.

#### Origin and cookie rules
- The backend defines allowed origins in `FRONTEND_ORIGINS` and optional regex.
- The middleware checks `Origin` or `Referer` and rejects disallowed origins.
- Cookies are set for `curiosity_session` and are `HttpOnly`.

#### Authentication and authorization
- `current_user` resolves the current user from the cookie session.
- `require_role` and classroom-specific access checks enforce user privileges.
- Roles used: `ADMIN`, `FACULTY`, `STUDENT`.

#### Request validation
- Pydantic models in `backend/models.py` validate request bodies, field constraints, and relationships.
- The backend also checks classroom context pairing (for example, `classroomId` and `curriculumTopicId` must be supplied together).

#### Business logic and data access
- Learning requests call `generate_lesson()` or `generate_curriculum()`.
- Classroom workflows call functions like `create_classroom`, `publish_classroom_curriculum`, and `classroom_progress`.
- Read and write flows interact with the database through `db.*` compatibility access or SQLAlchemy sessions.

#### Error responses
- `err()` builds HTTP exceptions with `detail` payloads such as `auth_required`, `forbidden`, `invalid_assessment`, and `database_unavailable`.
- Global SQLAlchemy handlers convert backend database issues into 503 responses.

---

## 5) Backend LLD

### 5.1 Entry points and modules

#### `backend/main.py`
This is the primary entry point and the place where the app is initialized:
- `app = FastAPI(title="AI Learning Assistant")`
- middleware registration
- route definitions for all major flows
- global exception handlers
- auth/session checks

#### `backend/database.py`
This sets up the SQLAlchemy engine and request-scoped database session lifecycle:
- `get_engine()`
- `session_factory()`
- `current_session()`
- `session_scope()`
- `get_db_session()`

#### `backend/persistence.py`
This is the compatibility layer that emulates Mongo-like document access over relational tables:
- `_model_for_session()`
- `_prepare_doc()`
- `_row_doc()`
- `db` object behavior for create/read/update/delete-like operations

#### `backend/orm_models.py`
This contains the actual database model definitions for:
- `User`
- `AuthSession`
- `Topic`
- `LearningSession`
- `TopicSession`
- `Classroom`
- `ClassroomMember`
- `CurriculumModule`
- `CurriculumTopic`
- `TopicPrerequisite`
- `ConceptPrerequisite`
- `ClassroomAssessment`
- `ClassroomSubmission`
- `ClassroomPost`
- `ClassroomReply`
- `LearningEvent`
- `LearningPath`
- `AdaptiveTask`

#### `backend/models.py`
Defines request/response validation using Pydantic:
- `Lesson`
- `LearnIn`
- `CompleteIn`
- `GoogleAuthIn`
- classroom and curriculum input schemas

#### `backend/llm.py`
Contains the provider abstraction and normalization logic:
- `LLMError`
- `client(provider)`
- `generate_lesson()`
- `refine_lesson()`
- `generate_retest_quiz()`
- `generate_curriculum()`

#### `backend/document_processor/`
Contains the document parsing and extraction pipeline:
- `service.py` orchestrates processing
- `parser.py` parses input file formats
- `chunker.py` segments text for LLM context

### Important backend functions and route groups

#### Authentication and session
- `verify_google_credential()`
- `google_auth()`
- `create_guest_session()`
- `logout()`
- `auth_session()`
- `csrf_middleware()`

#### Learning flow
- `learn()`
- `learn_document()`
- `learn_stream()`
- `complete()`
- `retest()`
- `refine()`
- `profile()`
- `topics()`
- `topic()`
- `graph()`

#### Classroom and curriculum flow
- `generate_classroom_curriculum_route()`
- `apply_classroom_curriculum_draft_route()`
- `create_classroom_route()`
- `update_classroom_route()`
- `join_classroom_route()`
- `list_classrooms_route()`
- `get_classroom_curriculum_route()`
- `publish_classroom_curriculum_route()`
- `classroom_progress_route()`
- `classroom_analytics_route()`
- `classroom_graph_route()`

#### Assesments and stream
- `create_classroom_assessment_route()`
- `submit_classroom_assessment_route()`
- `list_classroom_submissions_route()`
- `grade_classroom_submission_route()`
- `evaluate_classroom_submission_route()`
- `classroom_stream_route()`
- `create_classroom_post_route()`
- `create_classroom_reply_route()`

### Dependency patterns in the backend
- The backend is function-oriented rather than framework-heavy DI-based.
- Route functions directly call helper functions and use `Depends(current_user)` for authenticated context.
- DB state is obtained through `db.<collection>` compatibility access and the request-scoped SQLAlchemy session.
- The AI layer is injected by configuration rather than by a formal service container.

### Concurrency and async risk
- The app uses FastAPI and some `async` middleware, but most business logic is synchronous Python code.
- AI calls and document processing may be slow; the stream route uses `StreamingResponse` to push partial status updates.
- Database operations rely on SQLAlchemy session management and commit/rollback behavior.
- Potential concurrency issues include duplicate submission handling, race conditions in classroom actions, and concurrent updates to classroom membership or publishing state.

---

## 6) Frontend LLD

### Route and page structure
The app shell is defined in `frontend/src/App.tsx` and includes these primary routes:
- `/` — Learn experience
- `/classrooms` — classroom list
- `/classrooms/:classroomId` — detailed classroom experience
- `/session/:id` — saved session
- `/history` — session history
- `/profile` — overview of user progress
- `/admin/users` — admin user management

### State ownership
- Global auth state is held in `App.tsx` via `useState<User | null>`.
- Guest sign-in and Google sign-in both transition the same user state.
- The app also keeps theme and video-mode UI state locally.

### API client implementation
`frontend/src/lib/api.ts` defines:
- `req()` to do HTTP calls with CSRF and credentials
- `googleAuth()` and `createGuestSession()`
- `getAuthSession()` and `logout()`
- route-specific helper functions for classroom, topic, and profile operations
- central `ApiError` handling

### Data fetching and UI states
- The frontend uses fetch-based requests with timeout handling.
- `ApiError` normalizes backend and network failures.
- Shared UI states like loading and empty states are in `frontend/src/components/States.tsx`.

### Authentication state flow
1. `App.tsx` calls `getAuthSession()` on first load.
2. If session is valid, the authenticated shell renders.
3. For guests, `createGuestSession()` takes over.
4. For Google auth, `GoogleSignIn` initializes Google Identity Services and calls `googleAuth()`.

### Performance notes
- The app uses a static/dark cinematic shell with a background video.
- Route views are rendered as SPA pages, not server-rendered HTML.
- There is no clear evidence of global state management libraries like Redux/Zustand; the code uses local state and component props.

---

## 7) Design patterns actually present

### Middleware pattern
The backend uses HTTP middleware to enforce cross-cutting behavior across routes:
- origin validation
- session-aware CSRF enforcement
- clearing expired cookies
- rollback on failed responses

This is a clear middleware/chain-of-responsibility pattern.

### Adapter pattern
The AI layer implements provider selection behind a common abstraction in `backend/llm.py`.
- Different providers are configured through `PROVIDERS`
- `client(provider)` selects the correct OpenAI-compatible client
- The rest of the backend calls the same interface regardless of provider

### Repository-like abstraction
`backend/persistence.py` wraps lower-level SQLAlchemy operations so the rest of the code can use Mongo-like patterns such as `find_one()`, `update_one()`, and collection lookups.
This simplifies migration and makes legacy data-access code easier to keep working.

### Validation pattern
Pydantic models in `backend/models.py` enforce constraints before the route logic runs.
This reduces invalid request payloads and centralizes schema rules.

### Strategy pattern
The project chooses providers and validation flows through config-driven logic. There is a pattern of selecting behavior based on a runtime setting, such as provider choice, classroom access mode, or auth mode.

---

## 8) SOLID and maintainability analysis

### Single responsibility
The design follows SRP reasonably well at the module level:
- `backend/llm.py` handles AI provider integration.
- `backend/adaptive.py` handles decisioning logic.
- `backend/mastery.py` handles evidence summarization.
- `backend/document_processor/service.py` handles document extraction.

However, `backend/main.py` is large and does a lot of work, which is a maintainability risk.

### Open/closed principle
The provider selection layer is open to extension; adding a new provider is mostly a matter of adding config and logic in `backend/llm.py`.

### Liskov substitution
The adapter pattern is mostly consistent because provider-specific functions follow the same interface contract, even if the underlying provider differs.

### Interface segregation
The project does not use a full dependency-injection container or strongly isolated interfaces. This is more “convention over formal interface” than formal ISP implementation.

### Dependency inversion
There is some inversion in the AI layer: the app depends on an abstract provider interface instead of directly binding to a single vendor implementation.

### Real maintainability issues
- `backend/main.py` is a huge file, so cohesion is good at a high level but responsibility is spread across many route handlers.
- The compatibility layer reduces simplicity in the long term by mixing relational and document semantics.
- Classroom and learning logic are tightly coupled to the route layer in a lot of cases.

---

## 9) Database architecture

### 9.1 Database selection
The project uses PostgreSQL as the primary database and SQLAlchemy as the ORM layer.

Why it fits this application:
- The system stores user records, classroom membership, assignments, session state, and curriculum structures with relational integrity.
- It also stores JSON-heavy lesson and evaluation artifacts that need flexibility without abandoning relational correctness.
- The schema includes foreign keys, unique constraints, and indexes for ownership and membership relationships.

Why not MongoDB alone:
- The app is built around ownership, classroom membership, curriculum dependencies, and progress tracking, which map naturally to relational joins and constraints.
- MongoDB would be more natural for a simpler document model, but the project creates explicit relations and validation around those entities.

Why not MySQL alone:
- MySQL could also fit, but the codebase explicitly uses PostgreSQL features, SQLAlchemy patterns, and JSONB semantics.

### 9.2 ER diagram

```mermaid
erDiagram
    USER ||--o{ AUTH_SESSION : has
    USER ||--o{ TOPIC : owns
    USER ||--o{ LEARNING_SESSION : creates
    USER ||--o{ CLASSROOM_MEMBER : joins
    USER ||--o{ CLASSROOM_ASSESSMENT : creates
    USER ||--o{ CLASSROOM_SUBMISSION : submits
    USER ||--o{ CLASSROOM_POST : writes

    CLASSROOM ||--o{ CLASSROOM_MEMBER : members
    CLASSROOM ||--o{ CURRICULUM_MODULE : contains
    CLASSROOM ||--o{ CURRICULUM_TOPIC : contains
    CLASSROOM ||--o{ CLASSROOM_ASSESSMENT : has
    CLASSROOM ||--o{ CLASSROOM_POST : contains
    CLASSROOM ||--o{ LEARNING_EVENT : tracks

    CURRICULUM_MODULE ||--o{ CURRICULUM_TOPIC : contains
    CURRICULUM_TOPIC ||--o{ TOPIC_PREREQUISITE : has
    CURRICULUM_TOPIC ||--o{ CONCEPT_PREREQUISITE : has
    CURRICULUM_TOPIC ||--o{ CLASSROOM_ASSESSMENT : linked
    CURRICULUM_TOPIC ||--o{ LEARNING_SESSION : class context

    TOPIC ||--o{ TOPIC_SESSION : linked
    LEARNING_SESSION ||--o{ LEARNING_EVENT : source
    LEARNING_SESSION ||--o{ CLASSROOM_SUBMISSION : may submit

    USER {
      string id PK
      string name
      string email
      string picture
      string role
      json stats
    }

    AUTH_SESSION {
      string id PK
      string user_id FK
      datetime created_at
      datetime expires_at
      string csrf_token_hash
    }

    TOPIC {
      string id PK
      string userId FK
      string name
      json keyConcepts
      json progress
      int retestsUsed
    }

    LEARNING_SESSION {
      string id PK
      string userId FK
      string topicId
      string topic
      string source
      json input
      json learningContent
      json evaluation
      json answers
      string classroomId FK
      string curriculumTopicId
      datetime createdAt
    }

    CLASSROOM {
      string id PK
      string name
      string subject
      string section
      string semester
      string ownerId FK
      json facultyIds
      string joinCode
      string status
      string curriculumStatus
    }

    CURRICULUM_MODULE {
      string id PK
      string classroomId FK
      string title
      int position
    }

    CURRICULUM_TOPIC {
      string id PK
      string classroomId FK
      string moduleId FK
      string title
      json learningObjectives
      json prerequisiteRefs
      json concepts
      json materials
      bool published
    }

    CLASSROOM_ASSESSMENT {
      string id PK
      string classroomId FK
      string topicId FK
      string title
      string kind
      float maxMarks
      bool published
    }

    CLASSROOM_SUBMISSION {
      string id PK
      string classroomId FK
      string assessmentId FK
      string studentId FK
      string answer
      string status
      float score
    }

    CLASSROOM_POST {
      string id PK
      string classroomId FK
      string userId FK
      string kind
      string body
    }

    LEARNING_EVENT {
      string id PK
      string classroomId FK
      string topicId
      string userId
      json concepts
      json questionResults
      json conceptResults
      string activityType
      string evaluationStatus
      float masteryScore
    }
```

### 9.3 Major entities and responsibilities

#### `users`
Stores signed-in user identity, role, and aggregate stats. This is the anchor for authentication and authorization.

#### `auth_sessions`
Stores server-side session records and hashed CSRF tokens. The cookie only contains the session identifier.

#### `topics`
Represents a personal topic. It is identified by a topic key plus user-specific ID logic via `user_topic_id()`.

#### `learning_sessions`
Stores a generated lesson session, including content, evaluation, answers, question results, and optionally classroom context.

#### `topic_sessions`
Associates topic IDs with session IDs for historical tracking.

#### `classrooms`
Contains classroom metadata, ownership, facilitator IDs, and join-code information.

#### `classroom_members`
Stores membership and role assignment for each classroom member.

#### `curriculum_modules`
Stores module ordering and metadata.

#### `curriculum_topics`
Stores official classroom topic content, prerequisites, concepts, learning objectives, and published state.

#### `topic_prerequisites` and `concept_prerequisites`
Represent dependency edges between topics and underlying concepts, used for curriculum gating and learning sequencing.

#### `classroom_assessments`
Stores assignment-like classroom workloads and relevant grading metadata.

#### `classroom_submissions`
Stores each student submission and grading state.

#### `learning_events`
Stores evidence emitted after practice or quiz completion. This is the main input for mastery and adaptive path logic.

#### `learning_paths` and `adaptive_tasks`
Track derived learning state and revision tasks.

### 9.4 Query and write patterns

Key patterns observed in the code:
- `db.sessions.find_one(...)` for session retrieval and auth.
- `db.topics.update_one(...)` for updating topic progress.
- `db.learning_events.update_one(...)` for storing assessment evidence.
- `select(TopicSession.topicId, TopicSession.sessionId)...` in profile queries.
- classroom queries rely on relationship and membership checks with `require_classroom_editor()` and similar helper logic.

### 9.5 Constraints and indexes
The schema includes:
- unique constraints such as `uq_topics_id_user`, `uq_learning_session_id_user`, `uq_classroom_member`, `uq_curriculum_topic_id_class`
- foreign key constraints across classroom, curriculum, and assessment flows
- indexes on user/classroom topic access patterns and session time ordering

This supports lookup patterns such as:
- user session history
- classroom topic progression
- student progress changes
- classroom analytics grouping by membership

---

## 10) Authentication and security analysis

### Mechanisms implemented
- Google login: `verify_google_credential()` in `backend/main.py`
- Guest login: `create_guest_session()`
- Session cookie: `curiosity_session`
- CSRF validation: `csrf_middleware()` and `X-CSRF-Token`
- Origin enforcement: `_origin_allowed()`
- Role enforcement: `require_role()`, `require_classroom_editor()`

### Security strengths in the codebase
- `HttpOnly` cookie prevents JS access to session identifiers.
- `SameSite` and `Secure` settings are environment-aware.
- Origin validation blocks unauthorized request sources.
- Admin action checks are enforced by role and classroom ownership logic.
- The database stores only hashed CSRF values rather than raw token data.

### Security limitations evident in the repo
- There is no end-to-end rate limiting visible in the code.
- No explicit secret rotation or secret manager abstraction is evident.
- No production-grade audit trail for all admin actions is implemented.
- The app relies on environment-configured credentials and manual deployment hygiene, not infrastructure-managed secret rotation.

---

## 11) Infrastructure and deployment

### Evidenced infrastructure
- Frontend build and dev config under `frontend/package.json` and `frontend/vite.config.ts`
- Vercel config in `frontend/vercel.json`
- Python backend run via `uvicorn` and `.venv`
- PostgreSQL via `DATABASE_URL` and `MIGRATION_DATABASE_URL`
- AI provider keys via environment variables

### What is not evidenced
- Kubernetes, Terraform, Docker, ECS, or similar infrastructure as code files.
- Reverse proxy or API gateway configuration.
- CI/CD pipeline definition.
- Load balancer, CDN, or network topology beyond frontend hosting configuration hints.

### Deployment interpretation
This project is currently best understood as a local/dev-first or small deployment environment rather than a large-scale, production-hardened cloud architecture.

---

## 12) Important implementation notes for interviews

### Most important things to say confidently
- The system is a modular monolith with a single FastAPI backend and a React frontend.
- The app is structured around a learning loop: generate content, validate it, assess the learner, store evidence, then adapt the next learning step.
- The database is relational but not purely document-oriented; structured identity and ownership data live alongside JSONB-rich learning artifacts.
- Auth is session-based and cookie-backed, with CSRF checks for mutating requests.
- The platform uses AI-provider abstraction to produce lesson content and curriculum drafts.
- Mastery and adaptive state are based on learning-event evidence rather than static metadata alone.

### Claims to avoid
- Do not claim microservices or a managed queue infrastructure if the repo does not implement them.
- Do not say the AI system guarantees content accuracy; the repo validates structure and shapes but not truth.
- Do not describe the app as production-scale or highly distributed without evidence.

---

## 13) Interview-focused summary

If I had to describe the system in one sentence: Curiosity is a modular monolith that combines a React front end, a FastAPI back end, a PostgreSQL-based relational schema, AI-generated educational content, and evidence-driven learning logic to create a classroom-aware learning platform.

The most defensible architectural story is not that the app is a huge distributed platform; it is that it is a practical, product-focused learning system that uses clear module boundaries, structured persistence, and adaptive logic to turn learning interactions into durable state.
