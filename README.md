# SmartCampus AI

SmartCampus AI is an energy-management system for a school building with three classrooms: it compares schedule-driven device control with occupancy-driven control. A deterministic rule engine makes every device decision; an LLM (via OpenRouter) only explains decisions and analyzes energy use, and the system keeps working without it. This repository currently implements Phase 1 (project skeleton, health endpoint, Docker) and Phase 2 (full 12-table PostgreSQL schema, Alembic migration, seed data) of [docs/architecture.md](docs/architecture.md).

## How to run

```sh
cp .env.example .env            # fill in values; .env is never committed
docker compose up -d --build    # starts postgres:16 and the API
docker compose exec api alembic upgrade head   # create the schema
docker compose exec api python -m scripts.seed # 3 classrooms + devices + sensors + rules
curl http://localhost:8000/api/v1/health       # {"status":"ok","db":"ok"}
```

Interactive API docs: http://localhost:8000/docs

### Tests

Tests need a running PostgreSQL (the compose `db` service is enough) and run against a separate `smartcampus_test` database that they create themselves:

```sh
cd backend
python3.12 -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/pytest
.venv/bin/ruff check .          # lint
```

## Folder map

```
backend/app/main.py      FastAPI app and lifespan
backend/app/core/        settings (pydantic-settings) and async DB engine
backend/app/api/v1/      routers; only /health exists in Phase 1-2
backend/app/models/      SQLAlchemy models for the 12 tables
backend/migrations/      Alembic (async template), single initial migration
backend/scripts/seed.py  idempotent seed data
backend/tests/           unit (no DB) and integration (real PostgreSQL)
docs/                    architecture report and documentation references
```

## Design decisions

- **Fully async stack** (asyncpg + SQLAlchemy `AsyncSession`): the later phases add WebSocket, a scheduler and 30-second LLM calls, and mixing sync and async blocks the server — see [architecture.md §2, "Async mi, sync mi?"](docs/architecture.md#2-önerilen-teknoloji-yığını).
- **PostgreSQL in tests too, never SQLite**: the schema leans on partial indexes, `TIMESTAMPTZ` and CHECK constraints that another dialect would silently skip — see [§2, PostgreSQL row](docs/architecture.md#2-önerilen-teknoloji-yığını).
- **VARCHAR + CHECK instead of PG ENUM**: changing a value list is a plain Alembic migration instead of an ENUM alteration — see [§5.3](docs/architecture.md#53-tablo-tanımları-postgresql-ddl) and the tradeoff table in [§13.2](docs/architecture.md#132-tradeofflar).
- **Current state as cache, history in separate tables**: `devices.desired_state` / `sensors.last_value` are caches of `device_state_history` / `sensor_readings`, updated in the same transaction — see [§5.8](docs/architecture.md#58-bilinçli-tekrar-denormalizasyon).
- **Idempotency in the schema**: `UNIQUE (sensor_id, measured_at)` makes re-sent sensor packets a no-op, and a partial unique index allows exactly one open occupancy period per classroom — see [§5.4](docs/architecture.md#54-veriler-nasıl-saklanır) and [§5.3](docs/architecture.md#53-tablo-tanımları-postgresql-ddl).
- **Single uvicorn worker**: the Phase 5 scheduler and WebSocket broadcast live in-process; two workers would evaluate every rule twice — see [§10.2](docs/architecture.md#102-güvenilirlik).
- **The app starts without an LLM key**: `OPENROUTER_API_KEY` is an optional `SecretStr`; decisions never depend on the LLM — see [§8.3](docs/architecture.md#83-environment-variables) and [§7.10](docs/architecture.md#710-otomasyon-kararı-ve-llm-önerisi-kesin-olarak-ayrıdır).
- **Seeded rule parameters are examples**: R01–R03, R05–R07 carry the starting parameters from [§7.4](docs/architecture.md#74-başlangıç-kural-seti); they live in `automation_rules.params` so tuning them is data, not code. Power ratings and capacities in the seed are sample assumptions for the report.
