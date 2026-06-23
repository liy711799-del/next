# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

**ATOMS** (All-element Tool Orchestration Modeling System) is an AI-native industrial modeling platform. It combines all-element modeling theory with agent-driven design principles to automate industrial data transformation into production-grade assets.

This is a **monorepo** with three core components:
- **Backend** (FastAPI, Python 3.10+)
- **Frontend** (React 18, TypeScript, Vite)
- **Gateway** (FastAPI, authentication & Pod orchestration)

## Architecture

### High-Level Flow
```
Frontend (http://localhost:5173) 
  → Gateway (http://localhost:8080, if using production mode)
     → Agent Pods (per-project Docker containers)
        → Backend services (auth, runs, workspace)
```

### Development Mode vs Production Mode

**Development (make dev)**:
- Direct Backend connection at `http://localhost:8001`
- No Gateway, no Docker
- Frontend at `http://localhost:5173` (Vite dev server)
- Any username/password works for login (dev shim)
- Best for local iteration

**Production (make up + make frontend-dev)**:
- Gateway at `http://localhost:8080` with JWT auth
- Backend runs in Docker containers (one per project = Agent Pod)
- Pod lifecycle management (auto-create on access, auto-destroy after 10min idle)
- Requires admin user creation before login

### Key Components

**Backend** (`backend/app/`):
- `main.py` - FastAPI application, all API routes
- `agentbase/` - Agent execution engine & tool system
- `workspace/` - Skills (behaviors/knowledge), project templates
- `context/` - Long context management (progressive loading, compression)
- `llm/` - LLM interface & profiles (OpenAI-compatible)
- `db/` - SQLite data store for users, projects, runs
- `dev_shim.py` - Dev-mode auth bypass (any login accepted)

**Frontend** (`frontend/src/`):
- `components/` - Reusable React components
- `pages/` - Page-level components (routing via React Router)
- `api/` - HTTP client utilities
- Uses Tailwind CSS for styling, Vite for bundling

**Gateway** (`gateway/app/`):
- `main.py` - FastAPI routes (auth, project management, proxy)
- `pod_manager/` - Docker/K8s pod orchestration
- `heartbeat.py` - SSE connection tracking for idle detection
- `lifecycle.py` - Garbage collection (pod auto-cleanup)

## Common Development Commands

```bash
# Install all dependencies
make install              # → uv sync (backend) + npm install (frontend)
make install-backend      # → uv sync only
make install-frontend     # → npm install only (if needed separately)

# Start development (recommended for iteration)
make dev                  # Runs backend at :8001 (hot-reload off by default)
make dev-backend          # Backend only, with live reload if ATOMS_BACKEND_RELOAD=1
  # → ATOMS_BACKEND_RELOAD=1 make dev-backend  (enable auto-reload)

# Frontend (run in separate terminal, from repo root)
cd frontend && npm run dev   # Vite dev server at :5173, proxies to :8001

# Production stack (with Docker & Gateway)
make setup                # Build backend Docker image & create network
make up                   # Start gateway at :8080
make frontend-dev         # Frontend dev server, proxies to :8080
make down                 # Stop all services
make logs                 # View gateway logs
make ps                   # Show running pods

# Testing
cd frontend && npm test       # Run frontend tests (Vitest)
cd gateway && pytest tests/   # Run gateway tests
pytest backend/tests/         # Run backend tests (if any)

# Linting
cd frontend && npm run lint   # ESLint + TypeScript checks
cd backend && ruff check .    # Python linting (if ruff installed)
```

## Backend Entry Points

- **Development**: `backend/run.py` (used by `make dev-backend`)
  - Starts uvicorn with reload watching `backend/app/` only
  - Excludes `.runs/*` and `backend/data/` to prevent reload spam
  - Listens on `http://localhost:8001` by default
  - API docs at `http://localhost:8001/docs`

- **Production**: `gateway/run.py` (starts the Gateway)
  - Handles auth, user management, project routing
  - Creates & destroys Agent Pods on demand
  - Listens on `http://localhost:8080`

## Frontend Entry Points

- `frontend/src/main.tsx` - React app root
- `frontend/vite.config.ts` - Vite configuration (includes proxy to backend at `:8001` in dev)
- `frontend/package.json` - npm scripts and dependencies

## Environment Setup

1. **Prerequisites**: Python 3.10+, Node.js 18+, `uv` package manager
2. **Configuration**: Copy `.env.example` to `.env` and set:
   - `LLM_PROFILES_JSON` / `LLM_DEFAULT_PROFILE_ID` - main agent LLM (OpenAI-compatible, required)
   - `VISION_*` - multimodal model for the `AnalyzeImage` tool (`VISION_BASE_URL/MODEL/API_KEY`)
   - `SEARCH_*` - search-augmented model for `WebSearch` via the dashscope SDK (`SEARCH_MODEL/API_KEY`;
     model must support web search, e.g. `qwen-flash`/`qwen-plus`/`deepseek-v4-flash`)
   - `IMAGE_GEN_*` - Wan 2.7 image gen/edit for `GenerateImage` (`IMAGE_GEN_MODEL/API_KEY/TIMEOUT_S`)
   - `AGENT_PARALLEL_TOOL_CALLS` (default true) / `AGENT_MAX_PARALLEL_TOOLS` (default 8) - tool parallelism
   - `JWT_SECRET` - Auth token secret (set for production)
   - `ATOMS_DATA_ROOT` - Data directory for projects/runs (defaults to `./.atoms_data`)

3. **Database**: SQLite, auto-created at `ATOMS_DATA_ROOT/auth.db`

## Login & Users

**Dev Mode** (`make dev`):
- Auth is bypassed via `dev_shim.py`
- Any username/password accepted
- No user creation needed

**Production Mode** (`make up`):
- Requires JWT authentication
- Create admin user: `python backend/scripts/create_admin_user.py --username admin --password <password>`
- Manage users at `http://localhost:8080/api/admin/users` (admin only)

## Project Data Structure

Projects are stored in `backend/data/projects/<project_id>/`:
- `project.json` - Project metadata
- `runs/` - Run histories (one JSON per run)
- `.runs/` - In-flight run artifacts (agent temp files, ignored by hot-reload)

When using the Gateway, pod data persists after pod shutdown (cleanup deletes the pod container, not the data).

## Key Design Patterns

**Single-Loop Agent Paradigm**: Agents execute via a Single Loop (not multi-agent orchestration):
- Plan → Execute → Observe → Reflect → repeat
- Defined in `backend/app/agentbase/`

**Skills as Knowledge**: Business logic lives as markdown Skills in `backend/app/workspace/`
- Non-engineers can update system behavior by editing Skills
- Skills are loaded on-demand into agent context

**Context Engineering**:
- Long contexts managed with progressive loading (bring in relevant docs as needed)
- Compression mechanisms to fit long histories in token budgets

**Tool System**: Tools are atomic, orthogonal, and composable.
- Schemas registered in `backend/app/agentbase/tools/registry.py` (`system_tools()`); execution dispatched
  in `tools/runtime.py` (`_execute_inner`, one `if name == ...` branch per tool).
- Every schema carries `x_parallel_safe`; an import-time invariant
  (`assert_system_tools_have_parallel_metadata`) enforces it.

Current tool matrix:
- **Perception (read-only, parallel-safe)**: `ListDir`, `Glob` (find files by name/path glob),
  `ReadFile` (UTF-8 text only),
  `ReadDocument` (PDF/Word/Excel/PPT/CSV/HTML → Markdown via `markitdown`),
  `Grep` (content search, bounded: size/line/timeout caps), `CheckPlan`,
  `AnalyzeImage` (vision/OCR), `WebSearch` (search-augmented LLM → answer + traceable `sources`)
- **Mutation (Propose Mode, HITL approval, serial)**: `WriteFile`, `SearchReplace`, `DeleteFile`, `RestoreFile`, `PermanentDeleteFile`, `Bash`
- **Generation**: `GenerateImage` (Wan 2.7 text-to-image / edit / multi-output, parallel-safe; writes to `lab/diagrams/`)
- **Plan governance**: `CreatePlan` / `UpdatePlan` / `FinishPlan` (steps must be fine-grained,
  executable, and verifiable — each with an evidence-based `done_criteria`)
- **System**: `CompactContext`, `TriggerWorkflow`

**Tool Parallelism**: The runner (`runner.py`) passes `parallel_tool_calls` to the LLM so the model can
emit multiple tool_calls per turn; `_partition_tool_batches` groups consecutive parallel-safe calls and
runs them via `asyncio.gather` (capped by `AGENT_MAX_PARALLEL_TOOLS`). Independent reads/searches/image
ops run concurrently; mutation/approval tools stay serial. Same-path `GenerateImage` calls are forced
serial. Disable with `AGENT_PARALLEL_TOOL_CALLS=false` if a provider rejects the param.

## Important Notes

### SSE & Streaming
- Frontend uses EventSource for SSE (no Authorization header possible)
- Backend stream endpoints accept `token` as query parameter instead
- Example: `/api/projects/{project_id}/runs/{run_id}/stream?since_seq=0&token=<JWT>`

### Hot Reload Behavior
- Backend reload is **OFF by default** (`ATOMS_BACKEND_RELOAD=0` in Makefile)
  - This prevents double-execution and SSE reconnects during development
  - Enable with: `ATOMS_BACKEND_RELOAD=1 make dev-backend` if you want live reload
- Frontend uses Vite HMR (hot module reload) - always on in dev
- Reload excludes `.runs/*` and `backend/data/` to prevent spurious reloads

### LLM Profiles
- Profiles are **global** (shared by all users, set in `.env`)
- System does NOT distinguish cloud vs. local—requests go to the configured profile
- Errors from LLM are returned as-is to the user

### Production Deployment
- Gateway handles multi-user isolation via JWT + per-project Pods
- Backend in prod mode should NOT be exposed directly (only through Gateway)
- Pod cleanup requires monitoring SSE heartbeats (see `gateway/heartbeat.py`)

## Documentation

- `docs/dev/` - Developer guides (setup, architecture, protocol, testing) and per-area notes
  (`docs/dev/agent/`, `docs/dev/backend/`, `docs/dev/frontend/`)
- `docs/research/next_gen_concept/` - Core abstractions & the Single-Loop agent paradigm
- `docs/research/atoms_core/` - Architecture overview, Context/Memory, tools, Skills, HITL
- `docs/research/全要素框架/` - All-element modeling theory & whitepaper
- `docs/design/` - Gateway / pod-isolation design notes

## Monorepo Structure

```
.
├── backend/                 # FastAPI backend (Python)
│   ├── app/
│   │   ├── main.py         # FastAPI app
│   │   ├── agentbase/      # Agent engine
│   │   ├── workspace/      # Skills & templates
│   │   ├── context/        # Context management
│   │   ├── llm/            # LLM integration
│   │   ├── db/             # Data store
│   │   └── dev_shim.py     # Dev auth bypass
│   ├── run.py              # Dev server entry
│   ├── tests/              # Backend tests
│   └── scripts/            # Utilities (e.g. create_admin_user.py)
│
├── frontend/               # React frontend (TypeScript)
│   ├── src/
│   │   ├── components/     # React components
│   │   ├── pages/          # Page components
│   │   ├── api/            # HTTP client
│   │   └── main.tsx        # App root
│   └── vite.config.ts      # Vite + proxy config
│
├── gateway/                # Orchestration & auth
│   ├── app/
│   │   ├── main.py         # Gateway routes
│   │   ├── pod_manager/    # Pod orchestration
│   │   ├── heartbeat.py    # SSE tracking
│   │   └── lifecycle.py    # Pod cleanup
│   ├── run.py              # Production entry
│   └── tests/              # Gateway tests
│
├── docs/                   # Architecture & theory docs
│
├── Makefile                # Development commands
├── pyproject.toml          # Python config
├── .env.example            # Environment template
└── docker-compose.*.yml    # Docker for production mode
```

## Testing Strategy

**Frontend** (Vitest):
```bash
cd frontend && npm test
```

**Backend/Gateway** (pytest):
```bash
cd gateway && pytest tests/unit/           # Unit tests (no Docker)
cd gateway && pytest tests/integration/    # Integration tests (requires Docker)
pytest backend/tests/test_auth_isolation.py  # Backend auth tests
```

**Manual E2E**:
- Start dev stack: `make dev` + `cd frontend && npm run dev`
- Navigate to `http://localhost:5173` and test workflows
- Check `http://localhost:8001/docs` for backend API docs
