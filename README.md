# FastAPI Template: Production-Ready Project Structure with Settings, Database, Auth, Tests and Docker

A **production-ready FastAPI template** for building REST APIs in Python: a clean project structure, typed settings with pydantic-settings, SQLAlchemy 2 models with Alembic migrations, JWT authentication with Argon2 password hashing, per-user authorization, pagination, health checks, structured JSON logging, request IDs, a 23-test pytest suite, Ruff linting, and a multi-stage Docker image built with uv. Clone it, rename the `items` resource to your domain, and you have a backend that is ready to deploy. It is for Python developers who know the FastAPI basics and want sensible production defaults without a heavy framework on top.

> Last reviewed: December 2026 (FastAPI 0.165, Pydantic 2.14, SQLAlchemy 2.1, Alembic 1.20, Python 3.11+). All tests pass, Ruff reports no issues, and the server was smoke-tested end to end (migrations, register, login, authenticated request). The Docker image was not built during review; see [Verification status](#verification-status).

## Table of Contents

- [Features](#features)
- [Quick start](#quick-start)
- [Project structure](#project-structure)
- [How a request flows](#how-a-request-flows)
- [Configuration](#configuration)
- [API endpoints](#api-endpoints)
- [Database and migrations](#database-and-migrations)
- [Authentication and authorization](#authentication-and-authorization)
- [Testing](#testing)
- [Docker and deployment](#docker-and-deployment)
- [Production checklist](#production-checklist)
- [Design decisions](#design-decisions)
- [Adding a new resource](#adding-a-new-resource)
- [Common extensions](#common-extensions)
- [FastAPI compared with other Python API frameworks](#fastapi-compared-with-other-python-api-frameworks)
- [Troubleshooting](#troubleshooting)
- [FAQ](#faq)
- [Where to go next](#where-to-go-next)
- [Verification status](#verification-status)
- [Contributing](#contributing)
- [More free resources](#more-free-resources)

---

## Features

| Area | What you get |
| --- | --- |
| Structure | App factory (`create_app`), routers per resource, services for data access, schemas separate from models |
| Settings | `pydantic-settings` with `.env` support, `SecretStr` for secrets, production safety checks that refuse to start with a default secret or SQLite |
| Database | SQLAlchemy 2 typed ORM (`Mapped`, `mapped_column`), naming conventions for constraints, connection pre-ping |
| Migrations | Alembic wired to the app settings and models; initial migration included and tested |
| Auth | Registration, OAuth2 password flow (works with the Swagger UI "Authorize" button), JWT access tokens (PyJWT), Argon2 hashing (pwdlib) |
| Authorization | Users only see their own items; superusers see everything; "not found" for other users' resources so ids do not leak |
| API design | PATCH with partial updates, pagination with total count, search, validation limits on every input |
| Operations | `/health/live` and `/health/ready`, JSON logs, `X-Request-ID` propagation, generic 500 responses |
| Security defaults | No docs in production, explicit CORS allow-list, timing-safe login for unknown users, password hash never serialized |
| Tooling | uv for dependencies and lockfile, Ruff for linting and formatting, pytest with isolated SQLite databases |
| Docker | Multi-stage image with uv, non-root user, health check, migrations on start; Compose file with PostgreSQL |

## Quick start

Requirements: Python 3.11 or newer and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/Ralpberry-Labs/fastapi-template.git my-api
cd my-api
cp .env.example .env            # edit values as needed
uv sync                         # creates .venv and installs locked dependencies
uv run alembic upgrade head     # creates the tables (SQLite by default)
uv run fastapi dev app/main.py  # http://127.0.0.1:8000/docs
```

Try it:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/auth/register \
  -H 'Content-Type: application/json' \
  -d '{"email": "me@example.com", "password": "a-long-password"}'

TOKEN=$(curl -s -X POST http://127.0.0.1:8000/api/v1/auth/token \
  -d 'username=me@example.com&password=a-long-password' | python3 -c 'import json,sys; print(json.load(sys.stdin)["access_token"])')

curl -X POST http://127.0.0.1:8000/api/v1/items \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"title": "My first item"}'
```

With Docker and PostgreSQL instead:

```bash
cp .env.example .env
# set SECRET_KEY to the output of: openssl rand -hex 32
docker compose up --build       # API on http://localhost:8000
```

Without uv, a plain virtual environment works too:

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install 'fastapi[standard]' 'pydantic[email]' pydantic-settings sqlalchemy alembic 'psycopg[binary]' pyjwt 'pwdlib[argon2]' pytest httpx ruff
```

(uv is recommended because `uv.lock` pins the exact versions that were tested.)

---

## Project structure

```text
.
├── app/
│   ├── main.py               # create_app(): lifespan, middleware, error handler, routers
│   ├── core/
│   │   ├── config.py         # Settings (pydantic-settings) + production checks
│   │   ├── security.py       # password hashing, JWT create/decode
│   │   └── logging.py        # JSON log formatter
│   ├── db/
│   │   ├── base.py           # DeclarativeBase with constraint naming conventions
│   │   └── session.py        # engine + session factory
│   ├── models/               # SQLAlchemy ORM models (database shape)
│   │   ├── user.py
│   │   └── item.py
│   ├── schemas/              # Pydantic models (API shape: input and output)
│   │   ├── user.py
│   │   ├── item.py
│   │   └── token.py
│   ├── services/             # data access and business rules, no HTTP here
│   │   ├── users.py
│   │   └── items.py
│   └── api/
│       ├── deps.py           # SessionDep, SettingsDep, CurrentUser, SuperUser
│       ├── router.py         # includes all route modules
│       └── routes/
│           ├── health.py
│           ├── auth.py
│           ├── users.py
│           └── items.py
├── alembic/                  # migrations (env.py reads app settings)
├── tests/                    # pytest suite, one SQLite file per test
├── Dockerfile                # multi-stage build with uv, non-root runtime
├── compose.yaml              # API + PostgreSQL for local production-like runs
├── pyproject.toml            # dependencies, Ruff and pytest config
├── uv.lock                   # exact dependency versions
└── .env.example
```

**Why three layers (routes, services, models)?** Routes handle HTTP concerns (status codes, auth dependencies, request parsing). Services hold queries and rules and can be reused by background jobs, CLI commands and tests without HTTP. Models and schemas are separate because the database shape and the API shape change for different reasons; keeping them apart means a new column never leaks into a response by accident.

## How a request flows

```text
HTTP request
  -> request_context middleware (request id, timing, log line)
  -> CORS middleware (if CORS_ORIGINS is set)
  -> router: /api/v1/items
  -> dependencies: get_db (session) -> get_current_user (JWT -> User)
  -> route function: validates body with a Pydantic schema
  -> service function: SQLAlchemy query scoped to the user
  -> response_model (ItemPublic) filters the output fields
HTTP response (+ X-Request-ID header)
```

Dependencies are declared once as `Annotated` aliases in `app/api/deps.py`, so route signatures read like plain type hints:

```python
@router.get("/{item_id}", response_model=ItemPublic)
def read_item(item_id: int, user: CurrentUser, db: SessionDep):
    item = items.get_for_user(db, user, item_id)
    if item is None:
        raise NOT_FOUND
    return item
```

---

## Configuration

All settings come from environment variables (case-insensitive) or `.env`. Defaults are safe for local development only.

| Variable | Default | Notes |
| --- | --- | --- |
| `ENVIRONMENT` | `local` | `local`, `test`, `staging` or `production`. Staging and production enable safety checks |
| `PROJECT_NAME` | `FastAPI Template` | Shown in the OpenAPI docs |
| `API_PREFIX` | `/api/v1` | Prefix for all routes (also update `tokenUrl` in `deps.py` if you change it) |
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR` |
| `SECRET_KEY` | placeholder | **Required** outside local/test: at least 32 random characters (`openssl rand -hex 32`) |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `30` | 1 to 1440 |
| `JWT_ALGORITHM` | `HS256` | Use RS256/ES256 with `pyjwt[crypto]` if other services must verify tokens with a public key |
| `DATABASE_URL` | `sqlite:///./app.db` | e.g. `postgresql+psycopg://user:pass@host:5432/db`; SQLite is refused in staging/production |
| `CORS_ORIGINS` | empty | Comma-separated origins; empty disables CORS |
| `FIRST_SUPERUSER_EMAIL` / `FIRST_SUPERUSER_PASSWORD` | unset | Creates an admin on startup if both are set (idempotent) |
| `WEB_CONCURRENCY` | `2` | Number of worker processes in the Docker image |

`Settings.validate_for_production()` runs inside `create_app()`. A misconfigured deployment fails at startup with a clear message, rather than running with a guessable signing key.

## API endpoints

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| GET | `/api/v1/health/live` | none | Process is running |
| GET | `/api/v1/health/ready` | none | Database reachable (503 if not) |
| POST | `/api/v1/auth/register` | none | Create an account (409 if the email exists) |
| POST | `/api/v1/auth/token` | none | OAuth2 password form (`username` = email); returns a bearer token |
| GET | `/api/v1/users/me` | user | Current user |
| PATCH | `/api/v1/users/me` | user | Update name or password |
| GET | `/api/v1/users` | superuser | List users (`limit`, `offset`) |
| GET | `/api/v1/items` | user | List own items (all for superusers); `limit` 1 to 100, `offset`, `q` title search |
| POST | `/api/v1/items` | user | Create |
| GET | `/api/v1/items/{id}` | owner or superuser | Read |
| PATCH | `/api/v1/items/{id}` | owner or superuser | Partial update |
| DELETE | `/api/v1/items/{id}` | owner or superuser | Delete (204) |

Interactive docs: `/docs` (Swagger UI) and the schema at `/api/v1/openapi.json`, both disabled when `ENVIRONMENT=production`.

Status codes used: 200, 201 (created), 204 (deleted), 401 (missing or invalid token), 403 (authenticated but not allowed), 404 (not found or not yours), 409 (duplicate), 422 (validation), 503 (not ready), 500 (generic, details only in logs).

---

## Database and migrations

### Day-to-day commands

```bash
uv run alembic upgrade head                          # apply all migrations
uv run alembic revision --autogenerate -m "add tags" # generate a migration from model changes
uv run alembic downgrade -1                          # roll back one migration
uv run alembic history                               # list migrations
uv run alembic upgrade head --sql                    # print SQL instead of running it (for DBA review)
```

**Always review autogenerated migrations.** Autogenerate does not detect everything (for example some type changes, renames, which look like drop + add, and server defaults) and can drop data if you rename a column. The [Alembic autogenerate docs](https://alembic.sqlalchemy.org/en/latest/autogenerate.html) list what it can and cannot detect.

### Why naming conventions?

`app/db/base.py` sets a naming convention for indexes, unique constraints and foreign keys. Without it, databases invent names that differ between environments, and later migrations that drop a constraint fail on one database and not another.

### SQLite vs PostgreSQL

| | SQLite | PostgreSQL |
| --- | --- | --- |
| Setup | None (a file) | Server or container |
| Good for | Tests, demos, single-user tools | Anything with concurrent writes, production |
| Template behavior | Default locally; batch mode used for migrations | Default in Compose; required in staging/production |

### Async SQLAlchemy?

This template uses **synchronous** SQLAlchemy sessions on purpose: FastAPI runs sync dependencies and routes in a thread pool, the code is simpler, and most CRUD APIs are limited by the database rather than by threads. Switch to async (`create_async_engine`, `AsyncSession`, `asyncpg` or psycopg's async mode) when you have many slow I/O calls per request or very high concurrency. The [SQLAlchemy asyncio guide](https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html) covers the API; the main changes are `async def` routes, `await session.execute(...)`, and eager loading instead of lazy loading.

---

## Authentication and authorization

### Flow

1. `POST /auth/register` hashes the password with Argon2 (`pwdlib`) and stores the hash.
2. `POST /auth/token` checks the password and returns a signed JWT with `sub` (user id), `iat`, `exp` and `type: "access"`.
3. Protected routes depend on `CurrentUser`, which decodes the token with a fixed algorithm list, requires `exp` and `sub`, checks the token type, loads the user and rejects inactive accounts.

### Security details worth keeping

| Detail | Where | Why |
| --- | --- | --- |
| `algorithms=[settings.jwt_algorithm]` | `security.py` | Never let the token choose its algorithm |
| Required `exp` and `sub` claims | `security.py` | Tokens without expiry are rejected |
| Dummy hash check for unknown emails | `services/users.py` | Login takes similar time whether or not the account exists |
| Same error for wrong email and wrong password | `routes/auth.py` | Does not reveal which emails are registered |
| 404 for other users' items | `services/items.py` | Does not reveal which ids exist |
| Authorization inside the query | `services/items.py` | A forgotten check in a route cannot leak data |
| `response_model` on every route | `routes/*` | Output filtered to the public schema; `hashed_password` can never be returned |
| `SecretStr` for secrets | `config.py` | Secrets are masked in logs and reprs |

### Tokens: what this template does not do (yet)

- **Refresh tokens and revocation:** access tokens are short-lived (30 minutes by default) and cannot be revoked before expiry. For logout-everywhere or long sessions, add refresh tokens stored server-side (a table with token id, user, expiry, revoked flag) and rotate them on use.
- **Browser sessions:** for a first-party web app on the same site, an `HttpOnly`, `Secure`, `SameSite` cookie session is often simpler and safer than storing JWTs in JavaScript. Keep bearer tokens for mobile apps and third-party API clients.
- **Rate limiting:** add it on `/auth/token` and `/auth/register` (see [Common extensions](#common-extensions)).

Background reading: the [OWASP Password Storage Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html) and the [OWASP API Security Top 10](https://owasp.org/API-Security/).

---

## Testing

```bash
uv run pytest            # 23 tests, about 3 seconds
uv run ruff check .      # lint
uv run ruff format .     # format
```

How the tests are set up (`tests/conftest.py`):

- Each test gets **its own SQLite file** in pytest's `tmp_path`, so tests are isolated and can run in any order.
- `create_app(settings)` receives test settings directly; no environment variables or `.env` are read (`_env_file=None`).
- `with TestClient(app)` runs the lifespan, so startup logic (like creating the first superuser) is exercised too.
- A helper `register_and_login()` returns ready-to-use auth headers.

What is covered:

| File | Covers |
| --- | --- |
| `test_health.py` | Liveness, readiness with the database, request id header, OpenAPI availability |
| `test_auth.py` | Registration and normalization, duplicates, validation, wrong password, unknown user, invalid and expired tokens, tokens signed with another key, password change |
| `test_items.py` | Full CRUD, PATCH semantics, cross-user isolation (read, update, delete, list), superuser visibility, pagination and search, validation limits |
| `test_users_admin.py` | Admin-only listing |
| `test_config.py` | Production safety checks, CORS parsing, secret masking |
| `test_migrations.py` | `alembic upgrade head` produces exactly the model's tables and columns; `downgrade base` removes them |

Testing against PostgreSQL in CI: run the same suite with `DATABASE_URL` pointing at a PostgreSQL service container and change the `settings` fixture to read it. SQLite catches most logic bugs; PostgreSQL catches dialect differences (case sensitivity, JSON, concurrency).

---

## Docker and deployment

The `Dockerfile` has two stages:

1. **builder:** copies uv from its official image, installs locked dependencies into `/app/.venv` (cached layer keyed on `uv.lock`), then installs the project.
2. **runtime:** a clean `python:3.13-slim` with only the virtualenv and code, running as a non-root `app` user, with a `HEALTHCHECK` against `/api/v1/health/live`.

On start the container runs `alembic upgrade head` and then `fastapi run` (Uvicorn) with `--proxy-headers` and `WEB_CONCURRENCY` workers.

```bash
docker build -t my-api .
docker run --rm -p 8000:8000 \
  -e SECRET_KEY="$(openssl rand -hex 32)" \
  -e DATABASE_URL="postgresql+psycopg://user:pass@db-host:5432/app" \
  my-api
```

### Where to deploy

| Option | Notes |
| --- | --- |
| Any container platform (managed container services, Kubernetes, a VM with Docker) | Use the image as is; point readiness probes at `/api/v1/health/ready` and liveness at `/api/v1/health/live` |
| Platform-as-a-service with Dockerfile support | Set env vars in the dashboard; the platform's managed PostgreSQL provides `DATABASE_URL` (convert `postgres://` to `postgresql+psycopg://`) |
| Serverless containers | Keep `WEB_CONCURRENCY=1` and use a connection pooler, since many instances each open their own pool |

### Running migrations safely

Running `alembic upgrade head` in the container command is convenient for single-instance deployments. With several replicas starting at once, run migrations as a separate one-off job (a release phase, a Kubernetes Job, or a CI step) before rolling out new containers, and write backward-compatible migrations (add columns first, remove them in a later release).

### Workers and scaling

- One Uvicorn worker per CPU core is a reasonable starting point; tune with `WEB_CONCURRENCY`.
- On Kubernetes, prefer **one worker per container** and scale with replicas, so the orchestrator handles restarts and load.
- Keep `pool_size + max_overflow` per process times processes below your database's connection limit, or put PgBouncer in front.

---

## Production checklist

- [ ] `ENVIRONMENT=production` and a random `SECRET_KEY` (the app refuses to start otherwise)
- [ ] PostgreSQL (or another server database), with backups and point-in-time recovery
- [ ] Migrations run once per deploy, reviewed before merge
- [ ] HTTPS terminated at a load balancer or reverse proxy; `--proxy-headers` restricted to it (`FORWARDED_ALLOW_IPS`)
- [ ] `CORS_ORIGINS` set to exact front-end origins (never `*` with credentials)
- [ ] Rate limits on login and registration
- [ ] Logs shipped to a central system; alerts on 5xx rate and readiness failures
- [ ] Error tracking and tracing (Sentry, OpenTelemetry)
- [ ] Request body size limits at the proxy
- [ ] Dependency updates and vulnerability scanning on a schedule (`uv lock --upgrade`, then run the tests)
- [ ] Container image scanned and rebuilt regularly for base image patches
- [ ] Load test the endpoints that matter before launch

---

## Design decisions

| Choice | Alternatives | Why this one |
| --- | --- | --- |
| SQLAlchemy 2 ORM | SQLModel, raw SQL, Tortoise ORM | The most widely used Python ORM; typed `Mapped[]` columns; full control over queries. SQLModel is a good alternative if you want one class for model and schema |
| Separate Pydantic schemas | Returning ORM objects directly | Explicit API contract; no accidental field leaks |
| Sync sessions | Async sessions | Simpler, enough for most CRUD APIs; see [Async SQLAlchemy?](#async-sqlalchemy) |
| JWT bearer tokens | Server-side sessions, opaque tokens | Stateless, easy for mobile and API clients; short expiry limits risk |
| Argon2 via pwdlib | bcrypt via passlib | Argon2 is the modern recommendation; pwdlib is what the FastAPI security tutorial uses today |
| App factory | Module-level app only | Tests create apps with different settings without monkeypatching |
| uv + lockfile | pip + requirements.txt, Poetry | Fast, reproducible installs; one tool for venvs, Python versions and locking |
| `fastapi run` (Uvicorn) | Gunicorn with Uvicorn workers | Uvicorn's own `--workers` is sufficient; fewer moving parts |

## Adding a new resource

Example: `projects`.

1. **Model:** `app/models/project.py` with a `Project(Base)` class; import it in `app/models/__init__.py`.
2. **Migration:** `uv run alembic revision --autogenerate -m "add projects"`, review the file, `uv run alembic upgrade head`.
3. **Schemas:** `ProjectCreate`, `ProjectUpdate`, `ProjectPublic` in `app/schemas/project.py`.
4. **Service:** `app/services/projects.py` with queries scoped to the user (copy `items.py`).
5. **Routes:** `app/api/routes/projects.py`, then `api_router.include_router(projects.router)` in `app/api/router.py`.
6. **Tests:** copy `tests/test_items.py` and adapt, especially the cross-user isolation test.

## Common extensions

| Need | Suggested approach |
| --- | --- |
| Rate limiting | [SlowAPI](https://slowapi.readthedocs.io/) for single instances; a Redis-backed limiter or your API gateway for multiple |
| Background jobs | `BackgroundTasks` for small fire-and-forget work; a task queue (Celery, Dramatiq, arq) for retries and scheduling |
| Error tracking | [Sentry's FastAPI integration](https://docs.sentry.io/platforms/python/integrations/fastapi/) |
| Tracing and metrics | [OpenTelemetry for Python](https://opentelemetry.io/docs/languages/python/) with the FastAPI instrumentation |
| Email verification and password reset | Signed, single-use tokens with short expiry; send through a transactional email provider |
| File uploads | `UploadFile` with size limits; store in object storage, keep only the key in the database |
| Caching | HTTP caching headers for public GETs; Redis for computed results |
| Multi-tenancy | Add `tenant_id` to models and scope every query, the same way `owner_id` is scoped here |

---

## FastAPI compared with other Python API frameworks

| Framework | Style | Strengths | Choose it when |
| --- | --- | --- | --- |
| **FastAPI** | Type hints + Pydantic, async-capable | Automatic validation and OpenAPI docs, dependency injection, large ecosystem | JSON APIs, microservices, ML model serving |
| [Django REST framework](https://www.django-rest-framework.org/) | Batteries-included on Django | ORM, admin, auth, migrations built in | Data-heavy apps that benefit from Django's admin and conventions |
| [Flask](https://flask.palletsprojects.com/) | Minimal micro-framework | Simple, flexible, huge extension list | Small services or teams already using Flask |
| [Litestar](https://litestar.dev/) | Type-driven ASGI framework | Fast, built-in DTOs, plugins, class-based controllers | You want FastAPI-like ergonomics with more built-in structure |

## Troubleshooting

| Problem | Fix |
| --- | --- |
| `RuntimeError: Unsafe configuration: SECRET_KEY ...` | Set a random `SECRET_KEY` (32+ chars) or use `ENVIRONMENT=local` for development |
| `no such table: users` | Run `uv run alembic upgrade head` |
| 401 on every request in Swagger UI | Click **Authorize**, enter email as username and the password; tokens expire after 30 minutes |
| CORS errors in the browser | Add the exact front-end origin (scheme + host + port) to `CORS_ORIGINS` |
| `psycopg.OperationalError` in Docker | The database is not ready or the URL host is wrong; in Compose use the service name `db` |
| Autogenerate created an empty migration | The model is not imported in `app/models/__init__.py` |
| Tests read my local `.env` | Settings in tests use `_env_file=None`; make sure new settings fixtures do too |

## FAQ

**Is FastAPI production-ready?**
Yes. It runs on Starlette and Pydantic and is widely deployed. Production readiness depends on what you add around it: configuration, migrations, auth, logging, health checks and tests. That is what this template provides.

**Should I use async def or def for routes?**
Use `def` when you call blocking libraries (like the sync SQLAlchemy session here); FastAPI runs them in a thread pool. Use `async def` only when everything you await is async. Calling blocking code inside `async def` blocks the event loop and hurts every request.

**Why not SQLModel?**
SQLModel is a fine choice and reduces duplication between models and schemas. This template keeps SQLAlchemy models and Pydantic schemas separate to make the API contract explicit and to use the full SQLAlchemy feature set without an extra layer.

**How do I add social login (Google, GitHub)?**
Use an OAuth/OIDC client library to complete the provider flow, then find or create the user by verified email and issue the same access token. Or delegate auth entirely to a hosted identity provider and verify its tokens in `get_current_user`.

**Where should the JWT be stored in a browser app?**
Prefer an `HttpOnly` cookie set by the API (not readable by JavaScript) over `localStorage`, combined with `SameSite` and CSRF protection for state-changing requests.

**How do I version the API?**
The `/api/v1` prefix is set by `API_PREFIX`. For a breaking change, mount a second router under `/api/v2` and keep v1 until clients migrate.

**Can I deploy this on serverless functions?**
It is designed for long-running containers. On serverless, set one worker, use a pooled database connection (a pooler or a serverless-friendly driver), and move migrations to a separate step.

**How do I generate a typed client for my front end?**
Download `/api/v1/openapi.json` and feed it to an OpenAPI client generator for your language. Keep `response_model` and clear operation names on routes so the generated client is pleasant to use.

## Where to go next

1. Read the official FastAPI tutorial chapters on [bigger applications](https://fastapi.tiangolo.com/tutorial/bigger-applications/), [settings](https://fastapi.tiangolo.com/advanced/settings/), [lifespan events](https://fastapi.tiangolo.com/advanced/events/), [testing](https://fastapi.tiangolo.com/tutorial/testing/) and [OAuth2 with JWT](https://fastapi.tiangolo.com/tutorial/security/oauth2-jwt/).
2. Understand [async and concurrency in FastAPI](https://fastapi.tiangolo.com/async/) before switching to async database access.
3. Work through the [SQLAlchemy 2 ORM quick start](https://docs.sqlalchemy.org/en/20/orm/quickstart.html) and the [Alembic tutorial](https://alembic.sqlalchemy.org/en/latest/tutorial.html).
4. Learn [pydantic-settings](https://docs.pydantic.dev/latest/concepts/pydantic_settings/) and the [Twelve-Factor App config rule](https://12factor.net/config).
5. Read the [FastAPI Docker deployment guide](https://fastapi.tiangolo.com/deployment/docker/) and the [uv documentation](https://docs.astral.sh/uv/).
6. Harden the API with the [OWASP API Security Top 10](https://owasp.org/API-Security/).

## Verification status

| Check | Result |
| --- | --- |
| `pytest` (23 tests) on Python 3.13 | Pass |
| `ruff check` and `ruff format --check` | Pass |
| `uv lock --check` | Lockfile up to date |
| Local server smoke test: `alembic upgrade head`, `fastapi run`, register, login, `/users/me`, readiness | Pass |
| Docker image build and Compose with PostgreSQL | Not run during review (no Docker daemon available); the Dockerfile follows uv's documented Docker pattern |

## Contributing

PRs are welcome. Keep entries accurate and the template small: every addition should be something most production APIs need, include tests, and keep `uv run pytest` and `uv run ruff check .` passing. Larger optional features (async database, refresh tokens, background workers) are good candidates for documented recipes rather than defaults.

If this helped you, a star helps others find it.

## More free resources
Part of the [Ralpberry Labs](https://github.com/Ralpberry-Labs) open-source collection. See also [Top 100 Open Source](https://github.com/Ralpberry-Labs/top-100-oss).
