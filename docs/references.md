# References

Official documentation used while building Phase 1–2. Every link was opened and verified on 2026-11-18.

## FastAPI
- [Lifespan Events](https://fastapi.tiangolo.com/advanced/events/) — the `lifespan` context manager in `app/main.py` (fail-fast settings check, engine disposal on shutdown).

## SQLAlchemy 2.0
- [Asynchronous I/O (asyncio)](https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html) — `create_async_engine`, `async_sessionmaker` and `AsyncSession` usage in `app/core/db.py`.
- [Table Configuration with Declarative](https://docs.sqlalchemy.org/en/20/orm/declarative_tables.html) — `Mapped[...]` / `mapped_column()` models, `__table_args__` for CHECK constraints and indexes, `type_annotation_map` for TIMESTAMPTZ.

## Alembic
- [Auto Generating Migrations](https://alembic.sqlalchemy.org/en/latest/autogenerate.html) — `target_metadata` wiring, what autogenerate does and does not detect, and `alembic check` used to prove the migration matches the models.
- [Cookbook](https://alembic.sqlalchemy.org/en/latest/cookbook.html) — background for running Alembic with asyncio (the `alembic init -t async` template used here).

## asyncpg
- [asyncpg Documentation](https://magicstack.github.io/asyncpg/current/) — the PostgreSQL driver behind SQLAlchemy's async engine; used directly in `tests/conftest.py` to create the test database.

## pydantic-settings
- [Settings Management](https://pydantic.dev/docs/validation/latest/concepts/pydantic_settings/) — `BaseSettings`, `.env` file loading and `SecretStr` for `OPENROUTER_API_KEY` in `app/core/config.py`.

## PostgreSQL 16
- [Constraints](https://www.postgresql.org/docs/16/ddl-constraints.html) — CHECK, UNIQUE and foreign-key `ON DELETE` semantics used throughout the schema.
- [Partial Indexes](https://www.postgresql.org/docs/16/indexes-partial.html) — the partial unique index that enforces one open occupancy period, and the partial indexes on overrides and the LLM cache.
- [CREATE TABLE](https://www.postgresql.org/docs/16/sql-createtable.html) — `GENERATED ALWAYS AS IDENTITY` primary keys and table-level constraint syntax.

## Docker
- [Control startup and shutdown order in Compose](https://docs.docker.com/compose/how-tos/startup-order/) — `depends_on` with `condition: service_healthy` and the `pg_isready` healthcheck in `docker-compose.yml`.
- [postgres — Docker Official Image](https://hub.docker.com/_/postgres) — `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` environment variables and data volume path.

## pytest
- [How to use fixtures](https://docs.pytest.org/en/stable/how-to/fixtures.html) — session-scoped autouse fixture that migrates the test database once, and the rollback-only session fixture.
- [pytest-asyncio](https://pytest-asyncio.readthedocs.io/en/latest/) — running coroutine tests (`asyncio_mode = auto` in `pyproject.toml`).
