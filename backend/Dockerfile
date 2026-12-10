FROM python:3.12-slim

WORKDIR /app

COPY pyproject.toml ./
COPY app ./app
COPY smartcore ./smartcore
COPY advisor ./advisor
COPY simulator ./simulator
RUN pip install --no-cache-dir .

COPY alembic.ini ./
COPY migrations ./migrations
COPY scripts ./scripts

EXPOSE 8000

# Single worker: the Phase 5 scheduler and WS broadcast are in-process (architecture.md §10.2)
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
