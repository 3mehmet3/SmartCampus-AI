# SmartCampus AI

SmartCampus AI is an energy-management system for a school building. A deterministic rule engine makes every device decision; an LLM (via OpenRouter) only explains those decisions, and the system keeps working without it.

## Status

Phase 1–2 of [docs/architecture.md](docs/architecture.md) are done: project skeleton, 12-table PostgreSQL schema, Alembic migration, idempotent seed, tests.

## How to run

```sh
cp .env.example .env            # fill in values; .env is never committed
docker compose up -d --build    # starts postgres:16 and the API
docker compose exec api alembic upgrade head   # create the schema
docker compose exec api python -m scripts.seed # classrooms + devices + sensors + rules
curl http://localhost:8000/api/v1/health       # {"status":"ok","db":"ok"}
cd backend && python3.12 -m venv .venv && .venv/bin/pip install -e ".[dev]" && .venv/bin/python -m pytest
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
simulate.py              early prototype: schedule-vs-occupancy kWh comparison
data/                    classroom fixtures used by simulate.py
```

## Design decisions

- **Fully async stack** (asyncpg + SQLAlchemy `AsyncSession`), since later phases add WebSocket, a scheduler and slow LLM calls — [§2](docs/architecture.md#2-önerilen-teknoloji-yığını).
- **PostgreSQL in tests too, never SQLite**: partial indexes, `TIMESTAMPTZ` and CHECK constraints would be silently skipped elsewhere — [§2](docs/architecture.md#2-önerilen-teknoloji-yığını).
- **VARCHAR + CHECK instead of PG ENUM**: changing a value list stays a plain migration — [§5.3](docs/architecture.md#53-tablo-tanımları-postgresql-ddl).
- **Current state as cache, history in separate tables**, updated in the same transaction — [§5.8](docs/architecture.md#58-bilinçli-tekrar-denormalizasyon).
- **Idempotency in the schema**: unique sensor readings and one open occupancy period per classroom — [§5.4](docs/architecture.md#54-veriler-nasıl-saklanır).
- **The app starts without an LLM key**: decisions never depend on the LLM — [§7.10](docs/architecture.md#710-otomasyon-kararı-ve-llm-önerisi-kesin-olarak-ayrıdır).

## Early prototype

`simulate.py` (10 Nov) was the first schedule-vs-occupancy kWh comparison and still runs standalone: `python3 simulate.py`.
