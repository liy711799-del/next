# Atoms Gateway - Complete Architecture

Gateway with authentication, routing, and project-level Pod isolation.

## Architecture Overview

```
Frontend → Gateway (8080) → Agent Pods (per project)
             ↓
         Handles:
         1. Authentication (/api/auth/*)
         2. Admin (/api/admin/*)
         3. Project CRUD (/api/projects)
         4. Pod Management (create/destroy)
         5. Proxy to Pods (/api/projects/{id}/*)
```

## Features

### ✅ Global Service Layer (from backend)
- **Authentication**: JWT login, user management
- **Authorization**: Project ownership verification
- **Admin**: User management (admin role required)

### ✅ Pod Management
- **On-Demand Creation**: Pods created when project accessed
- **Docker/K8s Support**: Pluggable deployment modes
- **Resource Limits**: Configurable CPU/memory per pod
- **Health Monitoring**: Readiness checks before routing

### ✅ Lifecycle Management
- **SSE Heartbeat**: Connection tracking for idle detection
- **Idle Timeout**: 10-minute inactivity triggers cleanup
- **Graceful Shutdown**: 30-second cooling period
- **Auto Recovery**: Cancel cleanup on new request

## Quick Start

### 1. Install Dependencies

```bash
cd gateway
pip install -r requirements.txt
pip install -r requirements-dev.txt  # For testing
```

### 2. Configure

Create `.env` in repo root:

```bash
# Auth (shared with backend)
JWT_SECRET=your-secret-key-change-in-production
ATOMS_DATA_ROOT=.atoms_data

# Gateway deployment
DEPLOYMENT_MODE=docker
DOCKER_NETWORK=atoms-network
AGENT_IMAGE=atoms-backend:latest
DATA_ROOT=.atoms_data

# Pod resources
POD_MEMORY_LIMIT=4g
POD_CPU_LIMIT=2

# Lifecycle
IDLE_TIMEOUT=600
COOLING_PERIOD=30
GC_INTERVAL=60
MAX_PODS=100
```

### 3. Build Backend Image (for Agent Pods)

```bash
cd ../backend
docker build -t atoms-backend:latest .
```

### 4. Create Docker Network

```bash
docker network create atoms-network
```

### 5. Start Gateway

```bash
cd ../gateway
./start.sh
```

Gateway will listen on http://localhost:8080

## Testing

### Unit Tests

```bash
pytest tests/unit/ -v
```

Tests:
- `test_heartbeat.py` - SSE heartbeat tracking
- `test_lifecycle.py` - Pod lifecycle state machine
- `test_k8s_manager.py` - K8s pod manager

### Integration Tests

```bash
pytest tests/integration/ -v
```

Tests:
- `test_docker_manager.py` - Docker pod creation/destruction
- `test_proxy.py` - HTTP/SSE proxy functionality
- `test_graceful_shutdown.py` - Cleanup on shutdown

### End-to-End Tests

```bash
cd tests/e2e
docker-compose -f docker-compose.test.yml up --abort-on-container-exit
```

Full workflow test:
- Gateway startup
- Pod creation on first request
- Request proxying
- Idle timeout and cleanup

### Manual Testing

```bash
# 1. Health check
curl http://localhost:8080/health

# 2. Login
TOKEN=$(curl -X POST http://localhost:8080/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username":"admin","password":"admin"}' \
  | jq -r '.access_token')

# 3. List projects
curl http://localhost:8080/api/projects \
  -H "Authorization: Bearer $TOKEN"

# 4. Create project (triggers pod creation)
curl -X POST http://localhost:8080/api/projects \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"name":"Test Project"}'

# 5. Check pod created
docker ps | grep atoms-agent

# 6. Access project (through Gateway to Pod)
curl http://localhost:8080/api/projects/proj_xxx/runs \
  -H "Authorization: Bearer $TOKEN"
```

## API Routes

### Global Routes (Gateway handles directly)

**Authentication**:
- `POST /api/auth/login` - User login
- `GET /api/auth/me` - Current user info

**Admin** (requires admin role):
- `GET /api/admin/users` - List all users
- `POST /api/admin/users` - Create user
- `PATCH /api/admin/users/{id}` - Update user status/role

**Projects**:
- `GET /api/projects` - List user's projects
- `POST /api/projects` - Create project
- `PATCH /api/projects/{id}` - Update project name
- `DELETE /api/projects/{id}` - Delete project + destroy pod

### Proxied Routes (forwarded to Agent Pods)

All `/api/projects/{id}/*` requests except above:
- `/api/projects/{id}/runs/*` - Run operations
- `/api/projects/{id}/files/*` - File operations
- `/api/projects/{id}/workspace/*` - Workspace operations

## Pod Lifecycle

```
State Machine:

DORMANT (pod doesn't exist)
   ↓ first request
STARTING (creating pod, ~10-30s)
   ↓ health check passed
ACTIVE (serving requests)
   ↓ all SSE disconnected + 10min idle
COOLING (30sec grace period)
   ↓ cooling period ended
DORMANT (pod destroyed, data persisted)

Special transitions:
- COOLING → ACTIVE: new request cancels cleanup
- STARTING timeout → DORMANT: creation failed
```

## Architecture Details

### Code Organization

```
gateway/
├── app/
│   ├── main.py              # Main app (494 lines)
│   │   ├── Auth routes (copied from backend)
│   │   ├── Project routes (copied from backend)  
│   │   └── Proxy + Pod management (integrated)
│   │
│   ├── config.py            # Pod management config
│   ├── settings.py          # Auth config (for backend imports)
│   ├── models.py            # API models
│   ├── router.py            # URL routing utilities
│   │
│   ├── auth.py              # JWT utils (from backend)
│   ├── deps.py              # FastAPI deps (from backend)
│   │
│   ├── heartbeat.py         # SSE tracking (178 lines)
│   ├── lifecycle.py         # GC controller (168 lines)
│   │
│   ├── pod_manager/
│   │   ├── base.py          # Abstract interface (120 lines)
│   │   ├── docker.py        # Docker impl (402 lines)
│   │   └── k8s.py           # K8s impl (TODO)
│   │
│   └── db/
│       ├── user_store.py    # User DB (from backend)
│       └── migrate.py       # Schema migrations (from backend)
│
├── tests/                   # Complete test suite
│   ├── unit/               # Heartbeat, lifecycle, k8s
│   ├── integration/        # Docker, proxy, shutdown
│   └── e2e/                # Full workflow
│
├── Dockerfile              # Gateway image
├── requirements.txt        # Dependencies
├── requirements-dev.txt    # Test dependencies
├── pytest.ini             # Test configuration
├── run.py                 # Production entrypoint
└── start.sh               # Dev startup script
```

### Key Design Decisions

1. **No Shared Library**: Auth code copied from backend (migration-guide-v2)
2. **Backend Imports**: Temporary import of backend db_store
   - TODO Phase 4: Create separate project index DB
3. **Pod = Backend Container**: Agent Pods run backend code
4. **Trust Model**: Pods trust Gateway's validation (no JWT in pods)

## Deployment

### Docker Compose (Development)

```bash
cd gateway
docker-compose up -d

# Or using project's docker-compose
cd ..
docker-compose -f docker-compose.yml up gateway
```

### Kubernetes (Production)

```bash
helm install atoms-gateway ./helm/ \
  --set gateway.image.tag=v1.0.0 \
  --set agent.image.tag=v1.0.0
```

See `../helm/` for Kubernetes deployment configuration.

## Monitoring

### Health Check

```bash
curl http://localhost:8080/health
```

Response:
```json
{
  "status": "ok",
  "service": "gateway",
  "deployment_mode": "docker",
  "pods": {
    "total": 3,
    "active": 2,
    "starting": 1,
    "cooling": 0
  }
}
```

### Pod Status

```bash
# Docker mode
docker ps | grep atoms-agent

# Check specific pod
docker logs atoms-agent-proj_xxx
```

### Logs

```bash
# Gateway logs
tail -f gateway.log

# Structured JSON logging
jq . < gateway.log
```

## Troubleshooting

### Pod creation fails

```bash
# Check Docker socket access
ls -la /var/run/docker.sock

# Check backend image exists
docker images | grep atoms-backend

# Check network
docker network inspect atoms-network
```

### SSE streams not working

- Verify browser keeps connection open
- Check Gateway logs for "SSE connected"
- Ensure nginx/reverse proxy doesn't buffer SSE

### Pods not cleaning up

```bash
# Check GC controller running
curl http://localhost:8080/health

# Verify lifecycle config
echo $IDLE_TIMEOUT $COOLING_PERIOD

# Manually clean
docker stop $(docker ps -q --filter "name=atoms-agent-")
```

## Migration Status

### ✅ Phase 1: Gateway with Auth (COMPLETE)
- Auth routes copied from backend
- Project management copied from backend
- User DB reused (auth.db)

### ✅ Phase 2: Pod Management (COMPLETE)
- Pod lifecycle management
- Docker/K8s pod managers
- SSE heartbeat tracking
- Idle detection and cleanup

### ⏳ Phase 3: Backend Simplification (TODO)
After Gateway is stable:
- Remove auth routes from backend
- Backend trusts X-User-Id header
- Backend only handles project operations

### ⏳ Phase 4: Production Deployment (TODO)
- Complete test coverage
- Performance tuning
- Security hardening
- Monitoring/alerting

## Development

### Run Tests

```bash
# Unit tests only
pytest tests/unit/

# Integration tests (requires Docker)
pytest tests/integration/

# All tests
pytest
```

### Code Style

```bash
# Format with ruff
ruff format app/

# Lint
ruff check app/

# Type check
pyright app/
```

## Security Notes

1. **JWT Secret**: Change `JWT_SECRET` in production
2. **Internal Token**: Set `INTERNAL_SECRET` for backend verification
3. **Network Isolation**: Pods in private Docker network
4. **No JWT in Pods**: Pods don't see user JWT tokens

## Performance

- **Cold Start**: First project access takes 10-30s (pod creation)
- **Warm Access**: <100ms for active pods
- **Cleanup**: Pods destroyed after 10min idle
- **Concurrency**: Max 100 pods by default (configurable)

---

For detailed design, see:
- `docs/design/gateway-layered-design.md`
- `docs/design/project-pod-isolation_v2.md`
