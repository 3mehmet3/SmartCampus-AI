"""SmartCampus AI backend entry point."""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.v1 import health, ingest
from app.core.config import get_settings
from app.core.db import dispose_engine


@asynccontextmanager
async def lifespan(app: FastAPI):
    get_settings()  # fail fast with a clear message if DATABASE_URL is missing
    yield
    await dispose_engine()


app = FastAPI(title="SmartCampus AI", version="0.1.0", lifespan=lifespan)
app.include_router(health.router, prefix="/api/v1")
app.include_router(ingest.router, prefix="/api/v1")
