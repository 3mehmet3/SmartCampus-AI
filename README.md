# SmartCampus AI

SmartCampus AI is an energy-management system for a school building. A deterministic rule engine makes every device decision; an LLM (via OpenRouter) only explains those decisions, and the system keeps working without it.

## Status

Phases follow [docs/requirements.md](docs/requirements.md):

- **Phase 1** (offline simulation) and **Phase 2** (AI loop on the command line) are done.
- **Phase 3** (database, API, dashboard) is done and tested against PostgreSQL 16 without Docker. The Docker image has not been built yet.
- **Phase 4** (real room) is optional.

## How to run the Phase 3 demo

Start from an empty database. A database seeded before Phase 3 still holds the old sample classrooms (B-201…), and the dashboard would list them next to the four model rooms.

```sh
cp .env.example .env              # set INGEST_API_KEY to any long random string;
                                  # OPENROUTER_API_KEY is optional (templates without it)
docker compose down -v            # drop the old database volume: start empty
docker compose up -d --build      # postgres:16 and the API; compose passes INGEST_API_KEY
docker compose exec api alembic upgrade head
docker compose exec api python -m scripts.seed      # 4 rooms, 6 devices, 16 sensors, 4 rules
cd backend && python3.12 -m venv .venv && .venv/bin/pip install -e ".[dev]"
INGEST_API_KEY=<same key> .venv/bin/python -m simulator http --speed 60
```

On Windows (PowerShell), the last two lines are:

```powershell
cd backend; py -3.12 -m venv .venv; .venv\Scripts\pip install -e ".[dev]"
$env:INGEST_API_KEY = "<same key>"; .venv\Scripts\python -m simulator http --speed 60
```

`$env:` sets the variable for the current PowerShell window only; `copy .env.example .env` replaces `cp`.

Open http://localhost:8000/ for the dashboard. It refreshes every 3 s and shows:

- the four rooms with occupancy, light and fan state
- the latest decisions, each with "Neden?" for an explanation
- suggestion cards with Onayla and Reddet
- the manual vs smart comparison

`--speed 60` plays one simulated minute per second. `--speed 0` sends the whole day at once.

With the maket instead of the simulator: Docker Desktop cannot reach the phone hotspot, so run a forwarder on the Mac and point the API at it (`ESP32_URL=http://host.docker.internal:8081` in `.env`):

```sh
python3 backend/scripts/esp32_forward.py --target 172.20.10.2:80 --port 8081
```

On the maket's `/wifi` page, set the backend address to the Mac's hotspot IP (`http://<ip>:8000`) and the device key to `INGEST_API_KEY`. See [firmware/Akilli_Bina_YZ/README.md](firmware/Akilli_Bina_YZ/README.md).

Without Docker, against a local PostgreSQL:

1. Put `DATABASE_URL` and `INGEST_API_KEY` in `backend/.env`. Settings read `.env` from the working directory.
2. Run from `backend/`:

```sh
alembic upgrade head && python -m scripts.seed
uvicorn app.main:app --port 8000
INGEST_API_KEY=<same key> python -m simulator http --speed 60
```

On Windows (PowerShell, from `backend\`; Windows PowerShell 5.1 has no `&&`, use `;`):

```powershell
.venv\Scripts\alembic upgrade head; .venv\Scripts\python -m scripts.seed
.venv\Scripts\python -m uvicorn app.main:app --port 8000
$env:INGEST_API_KEY = "<same key>"; .venv\Scripts\python -m simulator http --speed 60
```

Run uvicorn and the simulator in two separate windows.

Offline (no database, from `backend/`):

```sh
python -m simulator run --mode smart        # also --mode manual; writes runs/<scenario>-<mode>-<seed>/
python -m simulator story                   # runs, LLM suggestions with e/h, before/after table
python -m simulator revert <id>             # undo an approved suggestion from the story
```

On Windows, use `.venv\Scripts\python` in place of `python` (for example `.venv\Scripts\python -m simulator story`). For a real LLM in `story`, set the key first: `$env:OPENROUTER_API_KEY = "<key>"`.

Tests (from `backend/`):

- `python -m pytest tests/unit` needs no database.
- `python -m pytest tests/integration` needs PostgreSQL on localhost:5432 with user `smartcampus`, and creates `smartcampus_test` itself.
- No test calls a real LLM.
- On Windows: `.venv\Scripts\python -m pytest tests\unit` and `.venv\Scripts\python -m pytest tests\integration`.

## Folder map

```
backend/smartcore/       pure core: occupancy, rule engine, params, menu, rule changes, metrics, campus.json
backend/advisor/         OpenRouter client, validators, Turkish templates, explain and suggest
backend/simulator/       scenario, offline run, story and revert, HTTP mode, CLI
backend/app/main.py      FastAPI app, routers and the dashboard at /
backend/app/core/        settings (pydantic-settings) and async DB engine
backend/app/api/v1/      health, ingest, rooms/decisions/metrics/comparison, LLM and rule changes
backend/app/services/    automation (snapshot, engine, logging), ingest, metrics, advisor
backend/app/static/      single-page dashboard
backend/app/models/      SQLAlchemy models: 12 tables plus rule_changes
backend/migrations/      Alembic: initial schema, then fan/mode/rule_changes
backend/scripts/seed.py  idempotent seed from smartcore/campus.json
backend/tests/           unit (no DB) and integration (real PostgreSQL)
docs/                    requirements, implementation plan, architecture, journal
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
